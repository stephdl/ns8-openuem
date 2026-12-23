#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import datetime
import os
import stat

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

HOST = "openuem.example.com"
NOW = datetime.datetime.now(datetime.timezone.utc)


def pem_key(key):
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())


def make_ca(name="Test CA", key_id=True):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
               .serial_number(x509.random_serial_number())
               .not_valid_before(NOW - datetime.timedelta(days=1)).not_valid_after(NOW + datetime.timedelta(days=3650))
               .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True))
    if key_id:
        builder = builder.add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
    return builder.sign(key, hashes.SHA256()), key


def put_ca(ca):
    cert, key = ca
    os.makedirs("certificates/ca", exist_ok=True)
    with open("certificates/ca/ca.cer", "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    with open("certificates/ca/ca.key", "wb") as f:
        f.write(pem_key(key))


def read_cert():
    with open("enroll/tls.cer", "rb") as f:
        return x509.load_pem_x509_certificate(f.read())


def read_files():
    with open("enroll/tls.cer", "rb") as f, open("enroll/tls.key", "rb") as k:
        return f.read(), k.read()


@pytest.fixture
def ca(om, umask022):
    made = make_ca()
    put_ca(made)
    return made


def test_first_call_writes_a_certificate_signed_by_the_ca(om, ca):
    assert om.write_enroll_tls(HOST) is True
    cert = read_cert()
    cert.verify_directly_issued_by(ca[0])
    assert cert.issuer == ca[0].subject
    assert cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value == HOST
    names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert names.get_values_for_type(x509.DNSName) == [HOST]


def test_certificate_is_a_server_certificate_of_about_825_days(om, ca):
    om.write_enroll_tls(HOST)
    cert = read_cert()
    assert cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca is False
    usage = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert list(usage) == [ExtendedKeyUsageOID.SERVER_AUTH]
    days = (cert.not_valid_after_utc - datetime.datetime.now(datetime.timezone.utc)).days
    assert 824 <= days <= 825


def test_certificate_carries_the_key_id_of_the_ca(om, ca):
    om.write_enroll_tls(HOST)
    ski = ca[0].extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value
    aki = read_cert().extensions.get_extension_for_class(x509.AuthorityKeyIdentifier).value
    assert aki.key_identifier == ski.digest


def test_ca_without_key_id_works(om, umask022):
    bare = make_ca(key_id=False)
    put_ca(bare)
    assert om.write_enroll_tls(HOST) is True
    cert = read_cert()
    cert.verify_directly_issued_by(bare[0])
    with pytest.raises(x509.ExtensionNotFound):
        cert.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier)
    assert om.write_enroll_tls(HOST) is False


def test_key_matches_the_certificate(om, ca):
    om.write_enroll_tls(HOST)
    _, key_pem = read_files()
    key = serialization.load_pem_private_key(key_pem, password=None)
    assert key.public_key().public_numbers() == read_cert().public_key().public_numbers()


def test_private_key_is_readable_by_the_owner_only(om, ca):
    om.write_enroll_tls(HOST)
    assert stat.S_IMODE(os.stat("enroll/tls.key").st_mode) == 0o600
    assert stat.S_IMODE(os.stat("enroll/tls.cer").st_mode) == 0o644


def test_second_call_keeps_the_files(om, ca):
    om.write_enroll_tls(HOST)
    before = read_files()
    assert om.write_enroll_tls(HOST) is False
    assert read_files() == before


def test_another_host_gives_a_new_certificate(om, ca):
    om.write_enroll_tls(HOST)
    before = read_files()
    assert om.write_enroll_tls("other.example.com") is True
    assert read_files() != before
    names = read_cert().extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert names.get_values_for_type(x509.DNSName) == ["other.example.com"]


def test_another_ca_gives_a_new_certificate(om, ca):
    om.write_enroll_tls(HOST)
    before = read_files()
    new_ca = make_ca("New CA")
    put_ca(new_ca)
    assert om.write_enroll_tls(HOST) is True
    assert read_files() != before
    read_cert().verify_directly_issued_by(new_ca[0])


def test_another_ca_with_the_same_name_gives_a_new_certificate(om, ca):
    om.write_enroll_tls(HOST)
    new_ca = make_ca("Test CA")
    put_ca(new_ca)
    assert om.write_enroll_tls(HOST) is True
    read_cert().verify_directly_issued_by(new_ca[0])


def test_another_ca_without_key_id_gives_a_new_certificate(om, umask022):
    # No key id on either side: only the signature tells the two CAs apart
    put_ca(make_ca("Test CA", key_id=False))
    om.write_enroll_tls(HOST)
    new_ca = make_ca("Test CA", key_id=False)
    put_ca(new_ca)
    assert om.write_enroll_tls(HOST) is True
    read_cert().verify_directly_issued_by(new_ca[0])


def test_key_that_does_not_match_gives_a_new_pair(om, ca):
    om.write_enroll_tls(HOST)
    cert_before, _ = read_files()
    stranger = ec.generate_private_key(ec.SECP256R1())
    with open("enroll/tls.key", "wb") as f:
        f.write(pem_key(stranger))
    assert om.write_enroll_tls(HOST) is True
    cert_after, key_pem = read_files()
    assert cert_after != cert_before
    key = serialization.load_pem_private_key(key_pem, password=None)
    assert key.public_key().public_numbers() == read_cert().public_key().public_numbers()
    assert key.public_key().public_numbers() != stranger.public_key().public_numbers()


def test_missing_key_gives_a_new_pair(om, ca):
    om.write_enroll_tls(HOST)
    os.unlink("enroll/tls.key")
    assert om.write_enroll_tls(HOST) is True
    assert os.path.exists("enroll/tls.key")


def test_unreadable_certificate_gives_a_new_pair(om, ca):
    om.write_enroll_tls(HOST)
    with open("enroll/tls.cer", "w") as f:
        f.write("not a certificate")
    assert om.write_enroll_tls(HOST) is True
    read_cert().verify_directly_issued_by(ca[0])


def test_certificate_with_another_key_id_gives_a_new_one(om, ca):
    om.write_enroll_tls(HOST)
    # A certificate whose AKI is not the one of the CA, signed by the CA itself
    old = read_cert()
    builder = (x509.CertificateBuilder().subject_name(old.subject).issuer_name(ca[0].subject)
               .public_key(old.public_key()).serial_number(7)
               .not_valid_before(NOW).not_valid_after(NOW + datetime.timedelta(days=825))
               .add_extension(x509.SubjectAlternativeName([x509.DNSName(HOST)]), critical=False)
               .add_extension(x509.AuthorityKeyIdentifier(b"\x01" * 20, None, None), critical=False))
    with open("enroll/tls.cer", "wb") as f:
        f.write(builder.sign(ca[1], hashes.SHA256()).public_bytes(serialization.Encoding.PEM))
    assert om.write_enroll_tls(HOST) is True
    ski = ca[0].extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value
    assert read_cert().extensions.get_extension_for_class(x509.AuthorityKeyIdentifier).value.key_identifier == ski.digest


def aged_pair(ca, days_left):
    """A matching pair for HOST, signed by ca, that expires in days_left days."""
    key = ec.generate_private_key(ec.SECP256R1())
    ski = ca[0].extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value
    cert = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, HOST)]))
            .issuer_name(ca[0].subject).public_key(key.public_key()).serial_number(7)
            .not_valid_before(NOW - datetime.timedelta(days=700))
            .not_valid_after(NOW + datetime.timedelta(days=days_left, hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(HOST)]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ski), critical=False)
            .sign(ca[1], hashes.SHA256()))
    os.makedirs("enroll", exist_ok=True)
    with open("enroll/tls.cer", "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    with open("enroll/tls.key", "wb") as f:
        f.write(pem_key(key))
    return cert


def test_certificate_with_61_days_left_is_kept(om, ca):
    aged_pair(ca, 61)
    before = read_files()
    assert om.write_enroll_tls(HOST) is False
    assert read_files() == before


def test_certificate_with_less_than_60_days_left_is_renewed(om, ca):
    aged_pair(ca, 59)
    before = read_files()
    assert om.write_enroll_tls(HOST) is True
    assert read_files() != before
    assert (read_cert().not_valid_after_utc - datetime.datetime.now(datetime.timezone.utc)).days >= 824


def test_a_new_pair_replaces_both_files_together(om, ca):
    aged_pair(ca, 10)
    om.write_enroll_tls(HOST)
    cert_pem, key_pem = read_files()
    key = serialization.load_pem_private_key(key_pem, password=None)
    cert = x509.load_pem_x509_certificate(cert_pem)
    assert key.public_key().public_numbers() == cert.public_key().public_numbers()
