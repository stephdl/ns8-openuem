#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Enrollment of the agents. Every agent shares the same certificate and key. The command shown in the UI
# holds only a short-lived token: the script trades it for the certificates at https://<host>/enroll/<token>.
# Standard library only: bin/openuem-enroll-server imports this file outside the agent environment.

import base64
import contextlib
import fcntl
import hashlib
import io
import json
import os
import ssl
import socket
import subprocess
import tarfile
import time
import secrets as pysecrets
import openuem_module as om

# renovate: datasource=github-releases depName=open-uem/openuem-agent
AGENT_VERSION = "0.11.0"
SCRIPTS = "https://raw.githubusercontent.com/stephdl/ns8-openuem"
TOKENS_FILE = "secrets/enroll-tokens.json"
TOKEN_TTL = 24 * 3600
DEFAULT_MAX_USES = 10
# Source file in state/certificates, name expected by the agent
FILES = {
    "ca.cer": "ca/ca.cer",
    "sftp.cer": "console/sftp.cer",
    "agent.cer": "agents/agent.cer",
    "agent.key": "agents/agent.key",
}


# Tokens --------------------------------------------------------------------


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


@contextlib.contextmanager
def _tokens():
    """Yield the token table under an exclusive lock. Only token digests are stored."""
    with open(TOKENS_FILE + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(TOKENS_FILE) as f:
                table = json.load(f)
        except (FileNotFoundError, ValueError):
            table = {}
        now = time.time()
        table = {k: v for k, v in table.items() if v["expires"] > now and v["uses"] > 0}
        yield table
        om.write_private(TOKENS_FILE, json.dumps(table))


def create_token(max_uses=DEFAULT_MAX_USES, ttl=TOKEN_TTL):
    token = pysecrets.token_urlsafe(32)
    expires = int(time.time()) + ttl
    with _tokens() as table:
        table[_digest(token)] = {"expires": expires, "uses": max_uses}
    return token, expires


def use_token(token):
    """Spend one use of the token. False when it is unknown, expired or used up."""
    with _tokens() as table:
        entry = table.get(_digest(token))
        if not entry:
            return False
        entry["uses"] -= 1
    return True


def token_valid(token):
    """True when the token can still be used. It spends nothing."""
    with _tokens() as table:
        return _digest(token) in table


# Bundle served to the scripts ----------------------------------------------


def nats_server(env):
    return f"{env['TRAEFIK_HOST']}:{env['NATS_PORT']}"


def read_files():
    files = {}
    for name, path in FILES.items():
        with open(os.path.join(om.CERTS_DIR, path), "rb") as f:
            files[name] = f.read()
    return files


def bundle_tar(env):
    """Certificates plus the NATS address and the agent version, for enroll.sh."""
    files = read_files()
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


def bundle_json(env):
    """The same content for enroll.ps1: PowerShell reads JSON natively, not tar."""
    files = {name: base64.b64encode(content).decode() for name, content in read_files().items()}
    return json.dumps({"server": nats_server(env), "version": AGENT_VERSION, "files": files}).encode()


# Commands shown in the UI --------------------------------------------------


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


def enrollment(max_uses=DEFAULT_MAX_USES):
    host = os.environ["TRAEFIK_HOST"]
    pins = https_pins(host)
    token, expires = create_token(max_uses)
    ref = script_ref()
    shell = (f"curl -fsSL {SCRIPTS}/{ref}/scripts/enroll.sh"
             f" | OPENUEM_TOKEN='{token}' sh -s -- --server {host}")
    ps_args = f"-Server '{host}'"
    if pins:
        shell += f" --pin '{pins['spki']}'"
        ps_args += f" -CertHash '{pins['cert']}'"
    # TLS 1.2 before irm: Windows PowerShell 5.1 may still default to TLS 1.0, which GitHub refuses
    powershell = (f"& {{ [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072;"
                  f" $env:OPENUEM_TOKEN='{token}'; try {{ & ([scriptblock]::Create((irm {SCRIPTS}/{ref}/scripts/enroll.ps1)))"
                  f" {ps_args} }} finally {{ Remove-Item Env:OPENUEM_TOKEN -EA SilentlyContinue }} }}")
    return {
        "nats_server": nats_server(os.environ),
        "agent_version": AGENT_VERSION,
        "expires": expires,
        "max_uses": max_uses,
        "shell": shell,
        "powershell": powershell,
    }
