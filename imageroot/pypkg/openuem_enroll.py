#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Enrollment of the agents. The admin declares each computer first. Its commands hold a single use token:
# the script trades it at https://<host>/enroll/<token> for a certificate signed for this computer only.
# Standard library only: bin/openuem-enroll-server imports this file outside the agent environment.

import base64
import contextlib
import fcntl
import hashlib
import io
import json
import os
import re
import secrets as pysecrets
import shutil
import ssl
import socket
import subprocess
import tarfile
import tempfile
import time
import openuem_module as om

# renovate: datasource=github-releases depName=open-uem/openuem-agent
AGENT_VERSION = "0.11.0"
SCRIPTS = "https://raw.githubusercontent.com/stephdl/ns8-openuem"
# Backed up: the serials match the certificates table of the database
COMPUTERS_FILE = "computers.json"
# Not backed up: a restored or cloned instance must not accept the tokens of the source
TOKENS_FILE = "secrets/enroll-tokens.json"
LOCK_FILE = TOKENS_FILE + ".lock"
TOKEN_TTL = 24 * 3600
HOSTNAME = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9-]{0,62})(\.[A-Za-z0-9]([A-Za-z0-9-]{0,62}))*$")
# NATS maps a client to its permissions by the subject: every agent certificate needs this name
AGENT_CERT_NAME = "OpenUEM Agent"
# RFC 5280 revocation reasons
REASON_UNSPECIFIED = 0
REASON_SUPERSEDED = 4
REASON_CESSATION = 5
# Public files of the bundle: source in state/certificates, name expected by the agent
PUBLIC_FILES = {
    "ca.cer": "ca/ca.cer",
    "sftp.cer": "console/sftp.cer",
}


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return None


class Store:
    """Computers and tokens, read and written under one lock. Only token digests are stored."""

    def __init__(self):
        # A corrupt file fails here: saving an empty list would lose the serials to revoke
        self.computers = _load(COMPUTERS_FILE) or []
        now = time.time()
        try:
            tokens = _load(TOKENS_FILE) or {}
        except ValueError:
            tokens = {}
        # Tokens of the old shared enrollment have no computer: they are dropped
        self.tokens = {k: v for k, v in tokens.items() if v.get("computer") and v["expires"] > now}

    def save(self):
        om.write_private(COMPUTERS_FILE, json.dumps(self.computers, indent=1) + "\n")
        om.write_private(TOKENS_FILE, json.dumps(self.tokens))

    def get(self, computer_id):
        return next((c for c in self.computers if c["id"] == computer_id), None)

    def token_expires(self, computer_id):
        """Expiry of the pending token of the computer, None without one."""
        return next((t["expires"] for t in self.tokens.values() if t["computer"] == computer_id), None)

    def drop_tokens(self, computer_id):
        self.tokens = {k: v for k, v in self.tokens.items() if v["computer"] != computer_id}

    def new_token(self, computer_id):
        """A single use token for the computer. It replaces the pending one."""
        self.drop_tokens(computer_id)
        token = pysecrets.token_urlsafe(32)
        expires = int(time.time()) + TOKEN_TTL
        self.tokens[_digest(token)] = {"expires": expires, "computer": computer_id}
        return token, expires


@contextlib.contextmanager
def store():
    os.makedirs(os.path.dirname(LOCK_FILE), mode=0o700, exist_ok=True)
    with open(LOCK_FILE, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = Store()
        yield data
        data.save()


def hostname_key(name):
    """The agent reports a short name or a full one: compare the first label only."""
    return name.strip().lower().split(".", 1)[0]


def new_computer(data, hostname, description):
    computer = {"id": pysecrets.token_hex(8), "hostname": hostname, "description": description,
                "created": int(time.time()), "serial": None, "enrolled": None, "revoked": None}
    data.computers.append(computer)
    return computer


def state(data, computer):
    # An enrolled computer stays enrolled while new commands wait: it can still be revoked
    if computer.get("serial"):
        return "enrolled"
    if data.token_expires(computer["id"]):
        return "pending"
    if computer.get("revoked"):
        return "revoked"
    return "expired"


def token_valid(token):
    """True when the token can still be used. It spends nothing."""
    with store() as data:
        return _digest(token) in data.tokens


def take_token(token):
    """Spend the token. Return the computer it was made for, None when it is unknown or expired."""
    with store() as data:
        entry = data.tokens.pop(_digest(token), None)
        if not entry:
            return None
        computer = data.get(entry["computer"])
        return (computer, entry) if computer else None


def give_back(token, entry):
    """Put a spent token back after a failure, so the script can try again."""
    with store() as data:
        if data.get(entry["computer"]) and not data.token_expires(entry["computer"]):
            data.tokens[_digest(token)] = entry


def sign_certificate(env, computer):
    """Sign a new agent certificate with the CA, saved in the database like the upstream ones.

    Return (cer, key, serial). The cert-manager image does the work, so the subject and the
    extensions are the same as the certificates of the console.
    """
    image = env["OPENUEM_CERT_MANAGER_IMAGE"]
    pod = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "openuem.pod-id")
    out = tempfile.mkdtemp(prefix=".sign-", dir=".")
    # The database URL holds a password: it stays in the env file, the shell expands it in the container
    script = ('exec /bin/openuem-cert-manager client-cert --name "$CERT_NAME" --type agent --dst /out'
              ' --org "$ORGNAME" --country "$COUNTRY" --province "$ORGPROVINCE" --locality "$ORGLOCALITY"'
              ' --address "$ORGADDRESS" --years-valid 2 --filename agent --ocsp "$OCSP"'
              ' --description "$DESCRIPTION" --cacert /ca/ca.cer --cakey /ca/ca.key --dburl "$DATABASE_URL"')
    values = {
        "CERT_NAME": AGENT_CERT_NAME,
        **{name: env.get(key, om.CERT_DEFAULTS[key]) for name, key in (
            ("ORGNAME", "ORG_NAME"), ("COUNTRY", "ORG_COUNTRY"), ("ORGPROVINCE", "ORG_PROVINCE"),
            ("ORGLOCALITY", "ORG_LOCALITY"), ("ORGADDRESS", "ORG_ADDRESS"))},
        "OCSP": f"http://{env['TRAEFIK_HOST']}/ocsp",
        "DESCRIPTION": f"{computer['hostname']} enrolled from NS8",
    }
    cmd = ["podman", "run", "--rm", "--pod-id-file", pod, "--env-file", om.OPENUEM_ENV,
           "--volume", os.path.abspath(os.path.join(om.CERTS_DIR, "ca")) + ":/ca:ro,z",
           "--volume", os.path.abspath(out) + ":/out:z", "--entrypoint", "/bin/sh"]
    for key, value in values.items():
        cmd += ["--env", f"{key}={value}"]
    try:
        proc = subprocess.run(cmd + [image, "-c", script], capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            last = (proc.stderr.strip().splitlines() or [""])[-1]
            raise RuntimeError(f"cert-manager failed: {last}")
        with open(os.path.join(out, "agent.cer"), "rb") as f:
            cer = f.read()
        with open(os.path.join(out, "agent.key"), "rb") as f:
            key = f.read()
    finally:
        shutil.rmtree(out, ignore_errors=True)
    serial = subprocess.run(["openssl", "x509", "-noout", "-serial"], input=cer, capture_output=True,
                            check=True).stdout.decode().strip().split("=", 1)[1]
    # The database keeps the serial as a bigint: the upstream code reads it with Int64()
    return cer, key, str(int(serial, 16))


def revoke_serial(serial, reason, info):
    """Add the serial to the revocations table. The OCSP responder then answers revoked."""
    om.psql("INSERT INTO revocations (serial, reason, info, expiry, revoked)"
            " VALUES (:'serial'::bigint, :'reason'::bigint, :'info',"
            " (SELECT expiry FROM certificates WHERE serial = :'serial'::bigint), now())"
            " ON CONFLICT (serial) DO NOTHING;",
            {"serial": str(serial), "reason": str(reason), "info": info})


def revoke_stale(computer):
    """Revoke the old serials whose revocation failed before. Call it under the store lock."""
    left = []
    for serial in computer.get("stale_serials", []):
        try:
            revoke_serial(serial, REASON_SUPERSEDED, f"{computer['hostname']} enrolled again")
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as ex:
            om.log(f"cannot revoke the old certificate {serial} of {computer['hostname']}: {ex}")
            left.append(serial)
    if left:
        computer["stale_serials"] = left
    else:
        computer.pop("stale_serials", None)
    return not left


def restart_nats():
    """NATS checks a certificate only when the client connects: a restart closes every connection.

    The other agents reconnect at once, the revoked one is refused. Only nats-app restarts:
    a plain restart goes up its Requires= and restarts the whole pod.
    """
    subprocess.run(["systemctl", "--user", "--no-block", "--job-mode=ignore-dependencies",
                    "try-restart", "nats-app.service"], check=False)


def cancel_serial(computer, serial):
    """Revoke a certificate signed for a computer removed or revoked meanwhile. Call it under the store lock."""
    try:
        revoke_serial(serial, REASON_CESSATION, "computer removed or revoked during enrollment")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as ex:
        om.log(f"cannot revoke the certificate {serial} of a computer removed or revoked meanwhile: {ex}")
        if computer:
            # Retried by the next revoke or enrollment of this computer
            computer.setdefault("stale_serials", []).append(serial)


def enroll(token, env):
    """Trade a token for the files of the agent. None when the token is refused.

    The token is spent first, so two requests with the same token cannot both get a certificate.
    """
    # Read first: a missing file must fail before the token is spent
    files = read_public_files()
    taken = take_token(token)
    if not taken:
        return None
    computer, entry = taken
    taken_at = int(time.time())
    try:
        cer, key, serial = sign_certificate(env, computer)
    except Exception:
        give_back(token, entry)
        raise
    with store() as data:
        current = data.get(computer["id"])
        # Removed or revoked while the certificate was signed: the new one must not work
        cancelled = not current or (current.get("revoked") or 0) >= taken_at
        if cancelled:
            cancel_serial(current, serial)
            return None
        old = current.get("serial")
        if old and old != serial:
            # Kept until revoked, so a failure here is retried later instead of forgotten
            current.setdefault("stale_serials", []).append(old)
        current.update(serial=serial, enrolled=int(time.time()), revoked=None)
        # No NATS restart here: the computer connects in a few seconds with the new certificate
        revoke_stale(current)
    files["agent.cer"] = cer
    files["agent.key"] = key
    return files


def forget_certificates():
    """The CA is created again: the certificates of the computers and the pending tokens are void."""
    with store() as data:
        for computer in data.computers:
            computer.update(serial=None, enrolled=None)
        data.tokens = {}


def nats_server(env):
    return f"{env['TRAEFIK_HOST']}:{env['NATS_PORT']}"


def read_public_files():
    files = {}
    for name, path in PUBLIC_FILES.items():
        with open(os.path.join(om.CERTS_DIR, path), "rb") as f:
            files[name] = f.read()
    return files


def bundle_tar(env, files):
    """Certificates plus the NATS address and the agent version, for enroll.sh."""
    files = dict(files)
    files["server"] = (nats_server(env) + "\n").encode()
    files["version"] = (AGENT_VERSION + "\n").encode()
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tar:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            info.mode = 0o600 if name.endswith(".key") else 0o644
            tar.addfile(info, io.BytesIO(content))
    return raw.getvalue()


def bundle_json(env, files):
    """The same content for enroll.ps1: PowerShell reads JSON natively, not tar."""
    encoded = {name: base64.b64encode(content).decode() for name, content in files.items()}
    return json.dumps({"server": nats_server(env), "version": AGENT_VERSION, "files": encoded}).encode()


def script_ref():
    try:
        with open(os.path.join(os.path.dirname(__file__), "git-ref")) as f:
            return f.read().strip() or "main"
    except FileNotFoundError:
        return "main"


def https_pins(host):
    """Pins of the certificate Traefik serves for host: SPKI for curl, SHA-256 of the DER for PowerShell.

    None when Traefik serves a certificate the clients already trust, as with Let's Encrypt.
    """
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection(("127.0.0.1", 443), timeout=10) as sock:
            with ctx.wrap_socket(sock, server_hostname=host):
                return None
    except ssl.SSLError:
        pass
    ctx = ssl._create_unverified_context()
    with socket.create_connection(("127.0.0.1", 443), timeout=10) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            der = tls.getpeercert(binary_form=True)
    spki = subprocess.run(["openssl", "x509", "-inform", "der", "-pubkey", "-noout"], input=der,
                          capture_output=True, check=True).stdout
    spki_der = subprocess.run(["openssl", "pkey", "-pubin", "-outform", "der"], input=spki,
                              capture_output=True, check=True).stdout
    return {
        "spki": "sha256//" + base64.b64encode(hashlib.sha256(spki_der).digest()).decode(),
        "cert": hashlib.sha256(der).hexdigest().upper(),
    }


def enrollment(computer, token, expires, pins):
    """The install commands of a computer. They hold its token: show them once.

    pins comes from https_pins(), called before the token is saved: if it fails, nothing is stored.
    """
    host = os.environ["TRAEFIK_HOST"]
    ref = script_ref()
    shell = (f"curl -fsSL {SCRIPTS}/{ref}/scripts/enroll.sh"
             f" | OPENUEM_TOKEN='{token}' sh -s -- --server {host}")
    ps_args = f"-Server '{host}'"
    if pins:
        shell += f" --pin '{pins['spki']}'"
        ps_args += f" -CertHash '{pins['cert']}'"
    if os.environ.get("RUSTDESK_ENABLED") == "1":
        shell += " --rustdesk"
        ps_args += " -RustDesk"
    # TLS 1.2 before irm: Windows PowerShell 5.1 may still default to TLS 1.0, which GitHub refuses
    powershell = (f"& {{ [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072;"
                  f" $env:OPENUEM_TOKEN='{token}'; try {{ & ([scriptblock]::Create((irm {SCRIPTS}/{ref}/scripts/enroll.ps1)))"
                  f" {ps_args} }} finally {{ Remove-Item Env:OPENUEM_TOKEN -EA SilentlyContinue }} }}")
    return {
        "id": computer["id"],
        "hostname": computer["hostname"],
        "nats_server": nats_server(os.environ),
        "agent_version": AGENT_VERSION,
        "expires": expires,
        "shell": shell,
        "powershell": powershell,
    }
