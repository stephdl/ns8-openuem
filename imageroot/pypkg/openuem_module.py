#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Helpers shared by the actions, events and bin/ scripts. The working directory is state/.

import base64
import datetime
import json
import os
import re
import secrets as pysecrets
import string
import subprocess
import sys
import tempfile

OPENUEM_ENV = "secrets/openuem.env"
CONSOLE_ENV = "secrets/console.env"
POSTGRES_ENV = "secrets/postgres.env"
DEX_ENV = "secrets/dex.env"
# Written by configure-module, removed by openuem-apply-config once the console stores the hash
ADMIN_PENDING = "secrets/admin-password.pending"
CERTS_DIR = "certificates"
# Created when a value read by the systemd units changed: bin/openuem-restart restarts the pod
RESTART_NEEDED = "restart-needed"
NATS_DIR = "nats"
DEX_DIR = "dex"
DB_CONTAINER = "postgres-app"
DB_NAME = DB_USER = "openuem"
DEFAULT_NATS_PORT = 4433
ALLOCATOR_RANGE = (20000, 45000)
# hbbs listens on P-1, P, P+2 TCP and P UDP, hbbr on P+1 and P+3. The block stays below the allocator range.
RUSTDESK_DIR = "rustdesk"
DEFAULT_RUSTDESK_PORT = 11116
RUSTDESK_PORT_RANGE = (1025, ALLOCATOR_RANGE[0] - 4)
PASSWORD_ALLOWED = re.compile(r"^[A-Za-z0-9.,_+:@%^=~-]+$")
# Fields written into every certificate: they cannot change once agents are enrolled
CERT_FIELDS = {
    "org_name": "ORG_NAME",
    "org_country": "ORG_COUNTRY",
    "org_province": "ORG_PROVINCE",
    "org_locality": "ORG_LOCALITY",
    "org_address": "ORG_ADDRESS",
}
CERT_DEFAULTS = {"ORG_NAME": "OpenUEM", "ORG_COUNTRY": "", "ORG_PROVINCE": "", "ORG_LOCALITY": "", "ORG_ADDRESS": ""}


def log(*args):
    print(*args, file=sys.stderr)


def write_private(path, text, mode=0o600):
    """Write a file atomically. Return True when the content changed."""
    try:
        with open(path) as f:
            if f.read() == text:
                os.chmod(path, mode)
                return False
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path) or ".", mode=0o700, exist_ok=True)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)
    return True


def read_env(path):
    values = {}
    try:
        with open(path) as f:
            for line in f:
                if "=" in line:
                    key, value = line.rstrip("\n").split("=", 1)
                    values[key] = value
    except FileNotFoundError:
        pass
    return values


def write_env(path, values):
    return write_private(path, "".join(f"{k}={v}\n" for k, v in values.items()))


def generate_password(length=32):
    # Letters and digits only: the value goes into a database URL without escaping
    alphabet = string.ascii_letters + string.digits
    return "".join(pysecrets.choice(alphabet) for _ in range(length))


def password_error(value):
    """Return the name of the broken rule, or None. The UI checks the same rules."""
    if not 12 <= len(value) <= 64:
        return "password_length"
    if not PASSWORD_ALLOWED.match(value):
        return "password_characters"
    for pattern in ("[A-Z]", "[a-z]", "[0-9]", "[.,_+:@%^=~-]"):
        if not re.search(pattern, value):
            return "password_classes"
    return None


def argon2id_hash(password):
    """PHC string with the default parameters of github.com/alexedwards/argon2id, used by the console."""
    from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

    def b64(raw):
        return base64.b64encode(raw).decode().rstrip("=")

    salt = os.urandom(16)
    key = Argon2id(salt=salt, length=32, iterations=1, lanes=2, memory_cost=65536).derive(password.encode())
    return f"$argon2id$v=19$m=65536,t=1,p=2${b64(salt)}${b64(key)}"


def configure_request():
    """Read the configure-module request. A page that saves only its own fields keeps the saved host."""
    data = json.load(sys.stdin)
    data.setdefault("host", os.environ.get("TRAEFIK_HOST", ""))
    return data


def agents_domain(value, host):
    """DNS domain of the computers: the given value, else the host without its first label."""
    return value.strip().lower() or host.split(".", 1)[-1]


def cert_values(data=None, env=None):
    """The certificate fields of a request, the saved value for each missing field."""
    env = os.environ if env is None else env
    values = {key: env.get(key, default) for key, default in CERT_DEFAULTS.items()}
    values["TRAEFIK_HOST"] = env.get("TRAEFIK_HOST", "")
    if data:
        for field, key in CERT_FIELDS.items():
            if field in data:
                values[key] = data[field].strip()
        values["TRAEFIK_HOST"] = data.get("host", values["TRAEFIK_HOST"])
    return values


CERTS_SIGNATURE = "certs-signature.json"


def read_cert_signature():
    """The certificate fields of the existing certificates, {} when unknown."""
    try:
        with open(CERTS_SIGNATURE) as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {}


def write_cert_signature(values):
    write_private(CERTS_SIGNATURE, json.dumps(values, sort_keys=True) + "\n", 0o644)


def certs_exist():
    return os.path.exists(os.path.join(CERTS_DIR, "ca", "ca.cer"))


def podman_exec(container, args, stdin=None, env=None, check=True, timeout=120):
    """Run a command in a container of the pod. Secret values go through an env file, never argv."""
    cmd = ["podman", "exec", "-i"]
    envfile = None
    if env:
        fd, envfile = tempfile.mkstemp(prefix=".exec-", suffix=".env", dir=".")
        with os.fdopen(fd, "w") as f:
            f.write("".join(f"{k}={v}\n" for k, v in env.items()))
        cmd += ["--env-file", envfile]
    try:
        proc = subprocess.run(cmd + [container] + args, input=stdin, capture_output=True, text=True, timeout=timeout)
    finally:
        if envfile:
            os.unlink(envfile)
    if check and proc.returncode != 0:
        # Only the first line: the LINE context of psql repeats the query with its secret values
        first = (proc.stderr.strip().splitlines() or [""])[0]
        raise RuntimeError(f"{args[0]} failed in {container}: {first}")
    return proc


def psql(sql, variables=None, check=True):
    """Run SQL with psql variables. Values go through the environment, the SQL reads them with :'name'."""
    variables = variables or {}
    script = "".join(f"\\getenv {name} PSQL_{name.upper()}\n" for name in variables) + sql
    env = {f"PSQL_{name.upper()}": value for name, value in variables.items()}
    proc = podman_exec(DB_CONTAINER, ["psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1",
                                      "-U", DB_USER, "-d", DB_NAME], stdin=script, env=env, check=check)
    return proc.stdout.strip()


def db_ready():
    return podman_exec(DB_CONTAINER, ["pg_isready", "-q", "-h", "127.0.0.1", "-U", DB_USER],
                       check=False, timeout=15).returncode == 0


def agents_count():
    """Number of enrolled agents, None when the database cannot answer."""
    try:
        if not db_ready():
            return None
        out = psql("SELECT count(*) FROM agents;")
        return int(out or 0)
    except (RuntimeError, ValueError, subprocess.TimeoutExpired, FileNotFoundError):
        return None


def saved_agents_count():
    """The count read at the last apply: the database is down when the module is stopped."""
    try:
        return int(os.environ.get("AGENTS_COUNT", "0"))
    except ValueError:
        return 0


def port_listening(port):
    out = subprocess.run(["ss", "-Htln", f"sport = :{port}"], capture_output=True, text=True).stdout
    return bool(out.strip())


def ports_taken(rdb, module_id, node_id):
    """Return {port: module} for the NATS ports of the other OpenUEM modules on this node."""
    taken = {}
    for key in rdb.scan_iter("module/*/environment"):
        other = key.split("/")[1]
        if other == module_id:
            continue
        env_node, env_port = rdb.hmget(key, "NODE_ID", "NATS_PORT")
        if env_node == str(node_id) and env_port and env_port.isdigit():
            taken[int(env_port)] = other
    return taken


def port_used_by_other_module(rdb, port, module_id, node_id):
    return ports_taken(rdb, module_id, node_id).get(int(port))


def free_port(rdb, start=DEFAULT_NATS_PORT):
    taken = ports_taken(rdb, os.environ["MODULE_ID"], os.environ["NODE_ID"])
    port = start
    while port in taken or port_listening(port):
        port += 1
    return port


def rustdesk_ports(port):
    """TCP ports of the RustDesk block of base port P. P is also the UDP port."""
    return list(range(port - 1, port + 4))


def bound_ports():
    """TCP ports listening and UDP ports bound on the node, from one ss call."""
    tcp, udp = set(), set()
    out = subprocess.run(["ss", "-Htuln"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        fields = line.split()
        if len(fields) >= 5 and fields[4].rsplit(":", 1)[-1].isdigit():
            (tcp if fields[0] == "tcp" else udp).add(int(fields[4].rsplit(":", 1)[-1]))
    return tcp, udp


def rustdesk_ports_taken(rdb, module_id, node_id):
    """Ports of the RustDesk blocks and the NATS ports of the other OpenUEM modules on this node."""
    taken = set(ports_taken(rdb, module_id, node_id))
    for key in rdb.scan_iter("module/*/environment"):
        if key.split("/")[1] == module_id:
            continue
        env_node, enabled, port = rdb.hmget(key, "NODE_ID", "RUSTDESK_ENABLED", "RUSTDESK_PORT")
        if env_node == str(node_id) and enabled == "1" and port and port.isdigit():
            taken.update(rustdesk_ports(int(port)))
    return taken


def free_rustdesk_ports(rdb, nats_port, ports, own_port=None):
    """The base ports of the list whose block is free: not used by this module, another OpenUEM module
    or a process. own_port is the base port of our running RustDesk server: its ports are not busy.
    """
    taken = rustdesk_ports_taken(rdb, os.environ["MODULE_ID"], os.environ["NODE_ID"])
    taken.add(int(nats_port))
    tcp, udp = bound_ports()
    if own_port:
        tcp -= set(rustdesk_ports(own_port))
        udp.discard(own_port)
    for port in ports:
        block = set(rustdesk_ports(port))
        if not block & taken and not block & tcp and port not in udp:
            yield port


def rustdesk_block_free(rdb, port, nats_port, own_port=None):
    return next(free_rustdesk_ports(rdb, nats_port, [port], own_port), None) is not None


def free_rustdesk_port(rdb, nats_port, start=DEFAULT_RUSTDESK_PORT, own_port=None):
    """The first free block from start, by steps of 5 ports. None when the range is full."""
    candidates = range(max(start, RUSTDESK_PORT_RANGE[0]), RUSTDESK_PORT_RANGE[1] + 1, 5)
    return next(free_rustdesk_ports(rdb, nats_port, candidates, own_port), None)


def rustdesk_key():
    try:
        with open(os.path.join(RUSTDESK_DIR, "id_ed25519.pub")) as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def write_rustdesk_keys():
    """Create the key pair of hbbs once. An admin may have typed the public key in their own RustDesk client.

    The console 0.12.0 puts the key in a rustdesk:// link without escaping, and the client reads
    "+" as a space (open-uem/openuem-console#508): only a public key without "+" is kept.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    pub_path = os.path.join(RUSTDESK_DIR, "id_ed25519.pub")
    priv_path = os.path.join(RUSTDESK_DIR, "id_ed25519")
    if os.path.exists(pub_path) and os.path.exists(priv_path):
        return False
    while True:
        key = Ed25519PrivateKey.generate()
        pub = key.public_key().public_bytes_raw()
        pub64 = base64.b64encode(pub).decode()
        if "+" not in pub64:
            break
    # hbbs reads the libsodium secret key: the seed followed by the public key
    write_private(priv_path, base64.b64encode(key.private_bytes_raw() + pub).decode())
    write_private(pub_path, pub64)
    return True


def own_route(suffix=""):
    """Return a route of this instance, {} when it has none, None when Traefik does not answer.

    agent.get_route() returns {} in both cases, so a slow Traefik would look like a missing route.
    """
    import agent
    response = agent.tasks.run(agent_id=agent.resolve_agent_id("traefik@node"), action="get-route",
                               data={"instance": os.environ["MODULE_ID"] + suffix},
                               extra={"isNotificationHidden": True})
    if response["exit_code"] != 0:
        return None
    return response["output"] or {}


def is_unrouted_clone(route):
    """True when this instance has no route and another instance routes its host, as after a clone.

    Its agents table is a copy: those agents talk to the source, so the certificate lock does not apply.
    """
    import agent
    return route == {} and agent.http_route_in_use(domain=os.environ.get("TRAEFIK_HOST", ""))


def routes_allowed():
    """False when this instance has no route and another instance routes the host, as after a clone."""
    import agent
    route = own_route()
    agent.assert_exp(route is not None, "Traefik did not answer, the routes were not updated")
    if not route and agent.http_route_in_use(domain=os.environ["TRAEFIK_HOST"]):
        print(agent.SD_WARNING + f"host {os.environ['TRAEFIK_HOST']} is routed to another instance, "
              f"routes of {os.environ['MODULE_ID']} not created", file=sys.stderr)
        return False
    return True


def write_dex_tls(host):
    """Self-signed certificate of Dex for the host name. The console trusts it to reach the issuer.

    Inside the pod the host name leads to Dex itself, so the sign-in works without Let's Encrypt.
    Return True when a new certificate was written.
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    cer = os.path.join(DEX_DIR, "tls.cer")
    try:
        with open(cer, "rb") as f:
            current = x509.load_pem_x509_certificate(f.read())
        names = current.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        left = current.not_valid_after_utc - datetime.datetime.now(datetime.timezone.utc)
        trusted = os.path.exists(os.path.join(DEX_DIR, "trust", "dex.pem"))
        if names.get_values_for_type(x509.DNSName) == [host] and left.days > 60 and trusted:
            return False
    except (FileNotFoundError, ValueError, x509.ExtensionNotFound):
        pass
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(days=825))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .sign(key, hashes.SHA256()))
    os.makedirs(DEX_DIR, exist_ok=True)
    # Dex runs as an unprivileged user in its container: the key must be readable by it
    write_private(os.path.join(DEX_DIR, "tls.key"), key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode(), 0o644)
    pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    write_private(cer, pem, 0o644)
    # The console reads its extra trusted certificates from this folder
    write_private(os.path.join(DEX_DIR, "trust", "dex.pem"), pem, 0o644)
    return True


# Non-secret settings that restore and clone copy from the source environment
RESTORED_ENV = ["TRAEFIK_HOST", "TRAEFIK_LETS_ENCRYPT", "NATS_PORT", "USER_DOMAIN", "ACCESS_GROUP", "MAIL_FROM",
                "AGENTS_DOMAIN", "ADMIN_PASSWORD_SET", "AGENTS_COUNT", "TZ", "RUSTDESK_ENABLED", "RUSTDESK_PORT"] + list(CERT_FIELDS.values())


def request_from_env(env):
    """The configure-module request that applies a copied environment again."""
    from agent.ldapproxy import Ldapproxy
    data = {
        "host": env.get("TRAEFIK_HOST", ""),
        "lets_encrypt": env.get("TRAEFIK_LETS_ENCRYPT") == "True",
        "nats_port": int(env.get("NATS_PORT") or DEFAULT_NATS_PORT),
        "user_domain": env.get("USER_DOMAIN", ""),
        "access_group": env.get("ACCESS_GROUP", ""),
        "mail_from": env.get("MAIL_FROM", ""),
        "agents_domain": env.get("AGENTS_DOMAIN", ""),
        "rustdesk_enabled": env.get("RUSTDESK_ENABLED") == "1",
    }
    if env.get("RUSTDESK_PORT", "").isdigit():
        data["rustdesk_port"] = int(env["RUSTDESK_PORT"])
    for field, key in CERT_FIELDS.items():
        data[field] = env.get(key, CERT_DEFAULTS[key])
    if data["user_domain"] and not Ldapproxy().get_domain(data["user_domain"]):
        # Local login keeps working: the admin picks a domain of this cluster later
        log(f"user domain {data['user_domain']} does not exist in this cluster, single sign-on is off")
        data["user_domain"] = data["access_group"] = ""
    return data


def move_rustdesk_block(data, rdb):
    """A restore or a clone keeps its RustDesk block when it is free, else takes the next free one.

    The console sends the server address to the computer at each session, so a new port breaks nothing.
    """
    port = data.get("rustdesk_port")
    if not data.get("rustdesk_enabled") or not port or rustdesk_block_free(rdb, port, data["nats_port"]):
        return
    new = free_rustdesk_port(rdb, data["nats_port"], port + 5) or free_rustdesk_port(rdb, data["nats_port"])
    if new is None:
        log(f"RustDesk ports {port - 1}-{port + 3} are in use and no block is free: RustDesk is off")
        data["rustdesk_enabled"] = False
    else:
        log(f"RustDesk ports {port - 1}-{port + 3} are in use: RustDesk moves to {new - 1}-{new + 3}")
        data["rustdesk_port"] = new


def group_exists(domain, group):
    """True or False, None when the directory cannot answer. domain comes from Ldapproxy().get_domain()."""
    from ldap3 import Connection, Server
    from ldap3.utils.conv import escape_filter_chars
    gclass = "(objectClass=posixGroup)" if domain["schema"] == "rfc2307" else "(objectClass=group)"
    try:
        conn = Connection(Server(domain["host"], port=int(domain["port"]), connect_timeout=5),
                          domain["bind_dn"], domain["bind_password"], auto_bind=True, receive_timeout=10)
        conn.search(domain["base_dn"], f"(&{gclass}(cn={escape_filter_chars(group)}))", attributes=["cn"])
        return bool(conn.entries)
    except Exception as ex:
        log(f"cannot search the group {group}: {ex}")
        return None
