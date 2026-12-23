#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import os
import stat

import pytest

SAVED = {
    "ORG_NAME": "Saved Org",
    "ORG_COUNTRY": "IT",
    "ORG_PROVINCE": "Pesaro",
    "ORG_LOCALITY": "Pesaro",
    "ORG_ADDRESS": "Via Saved 1",
    "TRAEFIK_HOST": "saved.example.com",
}
REQUEST = {
    "org_name": "New Org",
    "org_country": "FR",
    "org_province": "Paris",
    "org_locality": "Paris 9",
    "org_address": "Rue Nouvelle 2",
}
# request field, key of the certificate field
FIELDS = [("org_name", "ORG_NAME"), ("org_country", "ORG_COUNTRY"), ("org_province", "ORG_PROVINCE"),
          ("org_locality", "ORG_LOCALITY"), ("org_address", "ORG_ADDRESS")]


@pytest.mark.parametrize("value", ["Abcdefgh1.xy", "Aa1." + "x" * 60, "abcDEF123,,,,", "Ab1_Ab1_Ab1_", "Zz9~Zz9~Zz9~"])
def test_password_accepted(om, value):
    assert om.password_error(value) is None


def test_password_length_limits(om):
    assert om.password_error("Abcdefgh1.x") == "password_length"
    assert om.password_error("Abcdefgh1.xy") is None
    assert om.password_error("Aa1." + "x" * 60) is None
    assert om.password_error("Aa1." + "x" * 61) == "password_length"
    assert om.password_error("") == "password_length"


def test_password_length_comes_before_the_other_rules(om):
    assert om.password_error("a b") == "password_length"
    assert om.password_error("a" * 65 + " ") == "password_length"


@pytest.mark.parametrize("char", [" ", "!", "#", "$", "&", "*", "/", "\\", "(", "'", '"', "é", "\t", "\u00a0", "\x00"])
def test_password_forbidden_character(om, char):
    assert om.password_error("Abcdefgh1." + char + "xy") == "password_characters"


def test_password_line_break_in_the_middle(om):
    assert om.password_error("Abcdefgh1.\nxy") == "password_characters"


def test_password_characters_come_before_the_classes(om):
    assert om.password_error("abcdefghijk l") == "password_characters"


@pytest.mark.parametrize("value", ["abcdefgh1.xy", "ABCDEFGH1.XY", "Abcdefghij.xy", "Abcdefgh1234", "ABCDEFGHIJKL"])
def test_password_missing_class(om, value):
    assert om.password_error(value) == "password_classes"


@pytest.mark.parametrize("symbol", list(".,_+:@%^=~-"))
def test_password_each_symbol_counts(om, symbol):
    assert om.password_error("Abcdefgh1" + symbol + "xy") is None
    assert om.password_error("Abcdefgh1" + symbol * 3) is None


def test_cert_values_defaults(om):
    assert om.cert_values() == {"ORG_NAME": "OpenUEM", "ORG_COUNTRY": "", "ORG_PROVINCE": "", "ORG_LOCALITY": "",
                                "ORG_ADDRESS": "", "TRAEFIK_HOST": ""}
    assert om.cert_values({}, {}) == om.cert_values()


def test_cert_values_read_the_environment_by_default(om, monkeypatch):
    for key, value in SAVED.items():
        monkeypatch.setenv(key, value)
    assert om.cert_values() == SAVED
    assert om.cert_values({}) == SAVED


def test_cert_values_request_replaces_every_saved_value(om):
    values = om.cert_values({**REQUEST, "host": "new.example.com"}, SAVED)
    assert values == {"ORG_NAME": "New Org", "ORG_COUNTRY": "FR", "ORG_PROVINCE": "Paris",
                      "ORG_LOCALITY": "Paris 9", "ORG_ADDRESS": "Rue Nouvelle 2", "TRAEFIK_HOST": "new.example.com"}


@pytest.mark.parametrize("field, key", FIELDS)
def test_cert_values_missing_field_keeps_the_saved_value(om, field, key):
    data = {name: value for name, value in REQUEST.items() if name != field}
    values = om.cert_values(data, SAVED)
    assert values[key] == SAVED[key]
    for other_field, other_key in FIELDS:
        if other_field != field:
            assert values[other_key] == REQUEST[other_field]
    assert values["TRAEFIK_HOST"] == "saved.example.com"


@pytest.mark.parametrize("field, key", FIELDS)
def test_cert_values_missing_field_keeps_the_saved_value_from_the_process(om, monkeypatch, field, key):
    for name, value in SAVED.items():
        monkeypatch.setenv(name, value)
    assert om.cert_values({"host": "new.example.com"})[key] == SAVED[key]


def test_cert_values_without_any_certificate_field_keeps_them_all(om):
    values = om.cert_values({"host": "new.example.com", "lets_encrypt": True, "nats_port": 4433}, SAVED)
    assert values == {**SAVED, "TRAEFIK_HOST": "new.example.com"}


def test_cert_values_unknown_request_fields_are_ignored(om):
    assert set(om.cert_values({"nats_port": 4433, "other": "x"}, {})) == {
        "ORG_NAME", "ORG_COUNTRY", "ORG_PROVINCE", "ORG_LOCALITY", "ORG_ADDRESS", "TRAEFIK_HOST"}


def test_cert_values_strips_spaces(om):
    values = om.cert_values({"org_name": "  New Org \n", "org_address": "\tRue 2 "}, SAVED)
    assert values["ORG_NAME"] == "New Org"
    assert values["ORG_ADDRESS"] == "Rue 2"


def test_cert_values_empty_request_value_clears_an_optional_field(om):
    assert om.cert_values({"org_address": ""}, SAVED)["ORG_ADDRESS"] == ""
    assert om.cert_values({"org_address": "   "}, SAVED)["ORG_ADDRESS"] == ""


def test_cert_values_saved_empty_value_is_not_replaced_by_the_default(om):
    assert om.cert_values({}, {"ORG_NAME": ""})["ORG_NAME"] == ""


def test_cert_values_default_name_when_nothing_is_saved(om):
    assert om.cert_values({"org_country": "IT"}, {})["ORG_NAME"] == "OpenUEM"


def test_cert_values_host_from_the_request_or_the_saved_one(om):
    assert om.cert_values({"host": "new.example.com"}, SAVED)["TRAEFIK_HOST"] == "new.example.com"
    assert om.cert_values({"org_name": "X"}, SAVED)["TRAEFIK_HOST"] == "saved.example.com"
    assert om.cert_values({"org_name": "X"}, {})["TRAEFIK_HOST"] == ""


def test_cert_values_does_not_read_the_process_when_given_an_environment(om, monkeypatch):
    monkeypatch.setenv("ORG_NAME", "From Process")
    monkeypatch.setenv("TRAEFIK_HOST", "process.example.com")
    values = om.cert_values({}, {})
    assert values["ORG_NAME"] == "OpenUEM"
    assert values["TRAEFIK_HOST"] == ""


@pytest.mark.parametrize("value, host, expected", [
    ("example.org", "console.example.com", "example.org"),
    ("  Example.ORG \n", "console.example.com", "example.org"),
    ("", "console.example.com", "example.com"),
    ("   ", "console.example.com", "example.com"),
    ("", "a.b.example.com", "b.example.com"),
    ("", "localhost", "localhost"),
    ("", "", ""),
])
def test_agents_domain(om, value, host, expected):
    assert om.agents_domain(value, host) == expected


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def test_write_private_new_file(om, umask022):
    assert om.write_private("secret.env", "A=1\n") is True
    assert open("secret.env").read() == "A=1\n"
    assert mode("secret.env") == 0o600
    assert not os.path.exists("secret.env.tmp")


def test_write_private_given_mode_ignores_the_umask(om, umask022):
    os.umask(0o077)
    om.write_private("public.cer", "pem", 0o644)
    assert mode("public.cer") == 0o644


def test_write_private_creates_the_folder_private(om, umask022):
    assert om.write_private("secrets/file.env", "x") is True
    assert mode("secrets") == 0o700
    assert open("secrets/file.env").read() == "x"


def test_write_private_unchanged_content_returns_false(om):
    om.write_private("file", "same")
    before = os.stat("file").st_ino
    assert om.write_private("file", "same") is False
    assert os.stat("file").st_ino == before
    assert not os.path.exists("file.tmp")


def test_write_private_unchanged_content_fixes_the_mode(om):
    om.write_private("file", "same")
    os.chmod("file", 0o666)
    assert om.write_private("file", "same") is False
    assert mode("file") == 0o600


def test_write_private_changed_content_replaces_the_file(om):
    om.write_private("file", "old")
    assert om.write_private("file", "new") is True
    assert open("file").read() == "new"
    assert mode("file") == 0o600
    assert not os.path.exists("file.tmp")


def test_write_private_changed_content_applies_the_new_mode(om):
    om.write_private("file", "old")
    om.write_private("file", "new", 0o644)
    assert mode("file") == 0o644


def test_write_private_a_longer_old_file_leaves_nothing_behind(om):
    om.write_private("file", "a long old content")
    om.write_private("file", "new")
    assert open("file", "rb").read() == b"new"


def test_write_private_not_the_same_text_but_a_prefix(om):
    om.write_private("file", "abc")
    assert om.write_private("file", "abcd") is True
    assert om.write_private("file", "abc") is True
    assert open("file").read() == "abc"
