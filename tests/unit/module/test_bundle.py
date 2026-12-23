#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import base64
import io
import json
import re
import stat
import tarfile

ENV = {"TRAEFIK_HOST": "ns8.example.org", "NATS_PORT": "4433"}
FILES = {"ca.cer": b"CA-PEM", "sftp.cer": b"SFTP-PEM", "agent.cer": b"CER1001", "agent.key": b"KEY1001"}


def read_tar(raw):
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        return {m.name: (tar.extractfile(m).read(), stat.S_IMODE(m.mode)) for m in tar.getmembers()}


def test_tar_has_the_files_and_the_two_values(oe):
    members = read_tar(oe.bundle_tar(ENV, FILES))
    assert sorted(members) == ["agent.cer", "agent.key", "ca.cer", "server", "sftp.cer", "version"]
    for name, content in FILES.items():
        assert members[name][0] == content
    assert members["server"][0] == b"ns8.example.org:4433\n"


def test_tar_version(oe):
    version = read_tar(oe.bundle_tar(ENV, FILES))["version"][0]
    assert version == oe.AGENT_VERSION.encode() + b"\n"
    assert re.fullmatch(rb"\d+\.\d+\.\d+\n", version)


def test_tar_key_is_private(oe):
    members = read_tar(oe.bundle_tar(ENV, FILES))
    assert members["agent.key"][1] == 0o600
    for name in ("agent.cer", "ca.cer", "sftp.cer", "server", "version"):
        assert members[name][1] == 0o644


def test_tar_leaves_the_files_alone(oe):
    files = dict(FILES)
    oe.bundle_tar(ENV, files)
    assert files == FILES


def test_json_has_the_files_and_the_two_values(oe):
    bundle = json.loads(oe.bundle_json(ENV, FILES))
    assert sorted(bundle) == ["files", "server", "version"]
    assert bundle["server"] == "ns8.example.org:4433"
    assert bundle["version"] == oe.AGENT_VERSION
    assert {name: base64.b64decode(value) for name, value in bundle["files"].items()} == FILES
    assert bundle["files"]["agent.cer"] == "Q0VSMTAwMQ=="


def test_tar_and_json_hold_the_same_files(oe):
    members = read_tar(oe.bundle_tar(ENV, FILES))
    bundle = json.loads(oe.bundle_json(ENV, FILES))
    in_json = {name: base64.b64decode(value) for name, value in bundle["files"].items()}
    in_tar = {name: member[0] for name, member in members.items() if name not in ("server", "version")}
    assert in_tar == in_json
    assert members["server"][0].decode() == bundle["server"] + "\n"
    assert members["version"][0].decode() == bundle["version"] + "\n"
