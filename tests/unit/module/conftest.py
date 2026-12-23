#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import fnmatch
import os
import pathlib
import socket
import subprocess
import sys
import types
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tests/unit/stubs"), str(ROOT / "imageroot/pypkg")]

import agent  # noqa: E402
import openuem_enroll  # noqa: E402
import openuem_module  # noqa: E402

# Variables of a configured module that the library reads
MODULE_VARIABLES = ["NATS_PORT", "ENROLL_PORT", "RUSTDESK_ENABLED", "RUSTDESK_PORT", "TRAEFIK_HOST", "AGENTS_COUNT",
                    "ORG_NAME", "ORG_COUNTRY", "ORG_PROVINCE", "ORG_LOCALITY", "ORG_ADDRESS"]


def not_faked(*args, **kwargs):
    pytest.fail(f"not faked by this test: {args} {kwargs}")


@pytest.fixture(autouse=True)
def guards(monkeypatch):
    """No real command and no real network call, whatever the fixtures of a test."""
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail(f"command not faked by this test: {args}"))
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: pytest.fail(f"command not faked by this test: {args}"))
    monkeypatch.setattr(os, "system", not_faked)
    monkeypatch.setattr(urllib.request, "urlopen", not_faked)
    monkeypatch.setattr(socket.socket, "connect", not_faked)
    monkeypatch.setattr(socket.socket, "connect_ex", not_faked)
    monkeypatch.setattr(socket.socket, "sendto", not_faked)
    monkeypatch.setattr(socket, "create_connection", not_faked)
    monkeypatch.setattr(socket, "getaddrinfo", not_faked)


@pytest.fixture
def agent_stub():
    return agent


class FakeRedis:
    """The two calls of the library: scan_iter and hmget on the environment hashes."""

    def __init__(self):
        self.hashes = {}

    def add(self, module_id, **env):
        """Another module of the node 1, unless NODE_ID says otherwise (None for a hash without it)."""
        self.hashes[f"module/{module_id}/environment"] = {"NODE_ID": "1", **env}

    def scan_iter(self, pattern):
        yield from [key for key in self.hashes if fnmatch.fnmatch(key, pattern)]

    def hmget(self, key, *fields):
        return [self.hashes[key].get(field) for field in fields]


class FakeSs:
    """The two ss commands of the library, with the output format of iproute2."""

    def __init__(self):
        self.tcp = set()
        self.tcp6 = set()
        self.udp = set()
        self.udp6 = set()
        self.raw = []

    def lines(self):
        out = [f"tcp   LISTEN 0      4096         0.0.0.0:{p}      0.0.0.0:*" for p in sorted(self.tcp)]
        out += [f"tcp   LISTEN 0      128             [::]:{p}         [::]:*" for p in sorted(self.tcp6)]
        out += [f"udp   UNCONN 0      0            0.0.0.0:{p}      0.0.0.0:*" for p in sorted(self.udp)]
        out += [f"udp   UNCONN 0      0               [::]:{p}         [::]:*" for p in sorted(self.udp6)]
        return out + self.raw

    def run(self, cmd, **kwargs):
        if cmd[:1] == ["ss"] and kwargs != {"capture_output": True, "text": True}:
            pytest.fail(f"ss called with other arguments: {kwargs}")
        if cmd == ["ss", "-Htuln"]:
            stdout = "\n".join(self.lines()) + "\n"
        elif len(cmd) == 3 and cmd[:2] == ["ss", "-Htln"] and cmd[2].startswith("sport = :"):
            port = int(cmd[2].removeprefix("sport = :"))
            stdout = f"LISTEN 0      4096         0.0.0.0:{port}      0.0.0.0:*\n" if port in self.tcp | self.tcp6 else ""
        else:
            pytest.fail(f"command not faked by this test: {cmd}")
        return subprocess.CompletedProcess(cmd, 0, stdout, "")


@pytest.fixture
def ss(monkeypatch):
    fake = FakeSs()
    monkeypatch.setattr(subprocess, "run", fake.run)
    return fake


@pytest.fixture
def rdb():
    return FakeRedis()


@pytest.fixture
def om(tmp_path, monkeypatch, ss):
    """The module library in an empty state directory, as the module openuem1 of the node 1."""
    for key in MODULE_VARIABLES:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("MODULE_ID", "openuem1")
    monkeypatch.setenv("NODE_ID", "1")
    # Every path of the module is relative to its state directory
    monkeypatch.chdir(tmp_path)
    return openuem_module


@pytest.fixture
def umask022():
    previous = os.umask(0o022)
    yield
    os.umask(previous)


class FakeClock:
    def __init__(self):
        self.now = 1_700_000_000

    def time(self):
        return self.now


class FakeSigner:
    """sign_certificate: the signature runs in a container of OpenUEM. hook runs while it signs."""

    def __init__(self):
        self.calls = []
        self.next_serial = 1001
        self.error = None
        self.hook = None

    def __call__(self, env, computer):
        self.calls.append((env, computer["id"]))
        if self.hook:
            self.hook()
        if self.error:
            raise self.error
        serial = self.next_serial
        self.next_serial += 1
        return f"CER{serial}".encode(), f"KEY{serial}".encode(), str(serial)


class FakePsql:
    """om.psql, for the revocations only. A serial that fails raises, like a database that is down."""

    def __init__(self):
        self.attempts = []
        self.revoked = []
        self.down = False
        self.failing = set()
        self.error = RuntimeError("database down")

    def __call__(self, sql, variables=None, check=True):
        if "INSERT INTO revocations" not in sql:
            pytest.fail(f"SQL not faked by this test: {sql}")
        # With check=False a failed revocation would look like a success
        if not check:
            pytest.fail("revocation must not hide a database error")
        self.attempts.append(variables)
        if self.down or variables["serial"] in self.failing:
            raise self.error
        self.revoked.append(variables)
        return ""


@pytest.fixture
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(openuem_enroll, "time", types.SimpleNamespace(time=fake.time))
    return fake


@pytest.fixture
def signer(monkeypatch):
    fake = FakeSigner()
    monkeypatch.setattr(openuem_enroll, "sign_certificate", fake)
    return fake


@pytest.fixture
def psql(om, monkeypatch):
    fake = FakePsql()
    monkeypatch.setattr(om, "psql", fake)
    return fake


@pytest.fixture
def oe(om, clock, signer, psql, umask022):
    """The enrollment library in the empty state directory, with the CA files of a created console."""
    for path, content in (("certificates/ca/ca.cer", b"CA-PEM"), ("certificates/console/sftp.cer", b"SFTP-PEM")):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content)
    return openuem_enroll
