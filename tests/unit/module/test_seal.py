#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import base64
import datetime
import io
import json
import pathlib
import runpy

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import dsa, ec, ed25519, padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509.oid import NameOID

import agent
import openuem_seal

PAYLOAD = {"token": "tok-123", "expires": 1700000000, "name": "pc é"}
INVALID = [{"field": "public_key", "parameter": "public_key", "value": "", "error": "invalid_public_key"}]


def der_b64(public_key):
    der = public_key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(der).decode()


# Generating a key is slow: one of each for the whole session
@pytest.fixture(scope="session")
def rsa_key():
    return rsa.generate_private_key(65537, 2048)


@pytest.fixture(scope="session")
def other_rsa_key():
    return rsa.generate_private_key(65537, 2048)


@pytest.fixture(scope="session")
def small_rsa_key():
    return rsa.generate_private_key(65537, 1024)


@pytest.fixture(scope="session")
def ec_key():
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(scope="session")
def dsa_key():
    return dsa.generate_private_key(2048)


@pytest.fixture(scope="session")
def ed25519_key():
    return ed25519.Ed25519PrivateKey.generate()


@pytest.fixture
def statuses(monkeypatch):
    seen = []
    monkeypatch.setattr(agent, "set_status", seen.append)
    return seen


def browser_open(sealed, private_key):
    """What the browser does: unwrap the AES key with RSA-OAEP SHA-256, then decrypt with AES-GCM."""
    parts = sealed["sealed"]
    aes_key = private_key.decrypt(
        base64.b64decode(parts["key"]),
        padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    plain = AESGCM(aes_key).decrypt(base64.b64decode(parts["iv"]), base64.b64decode(parts["data"]), None)
    return json.loads(plain)


def test_sealed_payload_opens_with_the_key(rsa_key):
    key = openuem_seal.load_public_key(der_b64(rsa_key.public_key()))
    assert browser_open(openuem_seal.seal(PAYLOAD, key), rsa_key) == PAYLOAD


def test_sealed_output_has_only_the_three_parts(rsa_key):
    sealed = openuem_seal.seal(PAYLOAD, rsa_key.public_key())
    assert list(sealed) == ["sealed"]
    assert sorted(sealed["sealed"]) == ["data", "iv", "key"]
    assert len(base64.b64decode(sealed["sealed"]["iv"])) == 12
    assert len(base64.b64decode(sealed["sealed"]["key"])) == 256


def test_sealed_output_does_not_hold_the_payload_in_clear(rsa_key):
    text = json.dumps(openuem_seal.seal(PAYLOAD, rsa_key.public_key()))
    assert "tok-123" not in text
    assert "tok-123" not in base64.b64decode(json.loads(text)["sealed"]["data"]).decode("latin-1")


def test_another_key_does_not_open(rsa_key, other_rsa_key):
    sealed = openuem_seal.seal(PAYLOAD, rsa_key.public_key())
    with pytest.raises(ValueError):
        browser_open(sealed, other_rsa_key)


def test_each_seal_uses_a_new_aes_key_and_iv(rsa_key):
    first = openuem_seal.seal(PAYLOAD, rsa_key.public_key())["sealed"]
    second = openuem_seal.seal(PAYLOAD, rsa_key.public_key())["sealed"]
    assert first["iv"] != second["iv"]
    assert first["key"] != second["key"]
    assert first["data"] != second["data"]


def test_a_changed_ciphertext_does_not_open(rsa_key):
    sealed = openuem_seal.seal(PAYLOAD, rsa_key.public_key())
    data = bytearray(base64.b64decode(sealed["sealed"]["data"]))
    data[0] ^= 1
    sealed["sealed"]["data"] = base64.b64encode(bytes(data)).decode()
    with pytest.raises(Exception):
        browser_open(sealed, rsa_key)


def test_without_key_the_payload_is_returned_as_is():
    assert openuem_seal.load_public_key(None) is None
    assert openuem_seal.seal(PAYLOAD, None) is PAYLOAD


def test_key_of_2048_bits_is_loaded(rsa_key):
    key = openuem_seal.load_public_key(der_b64(rsa_key.public_key()))
    assert key.key_size == 2048


def test_key_of_4096_bits_is_loaded():
    big = rsa.generate_private_key(65537, 4096)
    assert openuem_seal.load_public_key(der_b64(big.public_key())).key_size == 4096


def refused(public_key, capsys, statuses):
    with pytest.raises(SystemExit) as stop:
        openuem_seal.load_public_key(public_key)
    assert stop.value.code == 2
    assert json.loads(capsys.readouterr().out) == INVALID
    assert statuses == ["validation-failed"]


def test_small_key_is_refused(small_rsa_key, capsys, statuses):
    refused(der_b64(small_rsa_key.public_key()), capsys, statuses)


def test_key_of_another_type_is_refused(ec_key, capsys, statuses):
    refused(der_b64(ec_key.public_key()), capsys, statuses)


def test_dsa_key_of_2048_bits_is_refused(dsa_key, capsys, statuses):
    # Big enough for the size check: only the type check refuses it
    assert dsa_key.key_size == 2048
    refused(der_b64(dsa_key.public_key()), capsys, statuses)


def test_ed25519_key_is_refused(ed25519_key, capsys, statuses):
    refused(der_b64(ed25519_key.public_key()), capsys, statuses)


def test_bad_base64_is_refused(capsys, statuses):
    refused("not base64 !!", capsys, statuses)


def test_random_bytes_are_refused(capsys, statuses):
    refused(base64.b64encode(bytes(range(64))).decode(), capsys, statuses)


def test_empty_key_is_refused(capsys, statuses):
    refused("", capsys, statuses)


def test_key_that_is_not_text_is_refused(capsys, statuses):
    refused(12345, capsys, statuses)


def test_pem_instead_of_der_is_refused(rsa_key, capsys, statuses):
    pem = rsa_key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    refused(base64.b64encode(pem).decode(), capsys, statuses)


ACTIONS = pathlib.Path(__file__).resolve().parents[3] / "imageroot/actions"
STATE_FILES = ["computers.json", "secrets/enroll-tokens.json"]


@pytest.fixture
def real_ca(oe):
    """A real CA certificate: a step that goes too far fails on something else than the key."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test CA")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=30))
            .sign(key, hashes.SHA256()))
    with open("certificates/ca/ca.cer", "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))


def snapshot():
    return {path: pathlib.Path(path).read_bytes() for path in STATE_FILES}


@pytest.mark.parametrize("script, request_extra", [
    ("add-computer/20add", {"hostname": "pc2"}),
    ("reissue-computer/20reissue", {}),
])
@pytest.mark.parametrize("bad_key", ["small", "garbage"])
def test_step_with_a_bad_public_key_changes_nothing(oe, real_ca, statuses, capsys, monkeypatch, small_rsa_key,
                                                    script, request_extra, bad_key):
    with oe.store() as data:
        computer = oe.new_computer(data, "pc1", "")
        data.new_token(computer["id"])
    before = snapshot()
    public_key = der_b64(small_rsa_key.public_key()) if bad_key == "small" else "not base64 !!"
    request = {"id": computer["id"], "public_key": public_key, **request_extra}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(request)))
    with pytest.raises(SystemExit) as stop:
        runpy.run_path(str(ACTIONS / script), run_name="__main__")
    assert stop.value.code == 2
    assert json.loads(capsys.readouterr().out) == INVALID
    assert statuses == ["validation-failed"]
    assert snapshot() == before
