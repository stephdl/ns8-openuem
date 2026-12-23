#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import io
import json
import os
import pathlib
import runpy

import pytest

import agent

STEPS = pathlib.Path(__file__).resolve().parents[3] / "imageroot/actions/configure-module"
PASSWORD = "Sup3r.Secret-Pass"


@pytest.fixture
def step(om, rdb, monkeypatch, capsys):
    """Run a validation step with the request on stdin. Return (exit code or None, stdout)."""
    calls = {"status": [], "weight": []}
    monkeypatch.setattr(agent, "set_status", calls["status"].append)
    monkeypatch.setattr(agent, "set_weight", lambda name, weight: calls["weight"].append((name, weight)))
    monkeypatch.setattr(agent, "redis_connect", lambda **kwargs: rdb)

    def run(name, request):
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(request)))
        code = None
        try:
            runpy.run_path(str(STEPS / name), run_name="__main__")
        except SystemExit as stop:
            code = stop.code
        captured = capsys.readouterr()
        assert captured.err == ""
        run.status = calls["status"]
        run.weight = calls["weight"]
        return code, captured.out

    return run


def errors_of(out):
    return json.loads(out)


# 02validate_port

def port_error(port, error):
    return [{"field": "nats_port", "parameter": "nats_port", "value": port, "error": error}]


def test_port_step_has_weight_zero(step):
    step("02validate_port", {"host": "h"})
    assert step.weight == [("02validate_port", 0)]


def test_no_port_in_the_request_is_valid(step):
    assert step("02validate_port", {"host": "h"}) == (0, "")
    assert step.status == []


def test_unchanged_port_is_valid_even_in_the_allocator_range(step, monkeypatch):
    monkeypatch.setenv("NATS_PORT", "30000")
    assert step("02validate_port", {"nats_port": 30000}) == (0, "")


@pytest.mark.parametrize("port", [20000, 25000, 45000])
def test_port_in_the_allocator_range(step, port):
    code, out = step("02validate_port", {"nats_port": port})
    assert code == 3
    assert errors_of(out) == port_error(port, "port_in_allocator_range")
    assert step.status == ["validation-failed"]


@pytest.mark.parametrize("port", [19999, 45001])
def test_port_next_to_the_allocator_range_is_valid(step, port):
    assert step("02validate_port", {"nats_port": port}) == (None, "")


def test_port_of_another_module(step, rdb):
    rdb.add("openuem2", NATS_PORT="4500", ENROLL_PORT="4501")
    assert step("02validate_port", {"nats_port": 4500}) == (3, json.dumps(port_error(4500, "port_used_by_module")))
    assert step("02validate_port", {"nats_port": 4501})[0] == 3


def test_port_of_a_module_on_another_node_is_valid(step, rdb):
    rdb.add("openuem2", NODE_ID="2", NATS_PORT="4500")
    assert step("02validate_port", {"nats_port": 4500}) == (None, "")


def test_port_of_the_rustdesk_block_from_the_request(step):
    request = {"nats_port": 11118, "rustdesk_enabled": True, "rustdesk_port": 11116}
    code, out = step("02validate_port", request)
    assert code == 3
    assert errors_of(out) == port_error(11118, "port_in_rustdesk_block")


def test_port_of_the_rustdesk_block_from_the_saved_settings(step, monkeypatch):
    monkeypatch.setenv("RUSTDESK_ENABLED", "1")
    monkeypatch.setenv("RUSTDESK_PORT", "11116")
    code, out = step("02validate_port", {"nats_port": 11115})
    assert code == 3
    assert errors_of(out) == port_error(11115, "port_in_rustdesk_block")


def test_request_turns_rustdesk_off_over_the_saved_settings(step, monkeypatch):
    monkeypatch.setenv("RUSTDESK_ENABLED", "1")
    monkeypatch.setenv("RUSTDESK_PORT", "11116")
    assert step("02validate_port", {"nats_port": 11115, "rustdesk_enabled": False}) == (None, "")


def test_port_next_to_the_rustdesk_block_is_valid(step):
    request = {"rustdesk_enabled": True, "rustdesk_port": 11116}
    assert step("02validate_port", {"nats_port": 11114, **request}) == (None, "")
    assert step("02validate_port", {"nats_port": 11120, **request}) == (None, "")


def test_port_in_use_on_the_node(step, ss):
    ss.tcp.add(5000)
    code, out = step("02validate_port", {"nats_port": 5000})
    assert code == 3
    assert errors_of(out) == port_error(5000, "port_in_use")


def test_port_in_use_by_our_own_enrollment_server_is_valid(step, ss, monkeypatch):
    ss.tcp.add(5000)
    monkeypatch.setenv("ENROLL_PORT", "5000")
    assert step("02validate_port", {"nats_port": 5000}) == (None, "")


def test_another_port_in_use_is_still_refused_with_an_enrollment_port(step, ss, monkeypatch):
    ss.tcp.add(5001)
    monkeypatch.setenv("ENROLL_PORT", "5000")
    assert step("02validate_port", {"nats_port": 5001})[0] == 3


def test_free_port_is_valid_and_prints_nothing(step):
    assert step("02validate_port", {"nats_port": 4433}) == (None, "")
    assert step.status == []


def test_port_step_reports_one_error_at_a_time(step, rdb, ss):
    rdb.add("openuem2", NATS_PORT="30000")
    ss.tcp.add(30000)
    code, out = step("02validate_port", {"nats_port": 30000})
    assert code == 3
    assert errors_of(out) == port_error(30000, "port_in_allocator_range")


def test_port_step_does_not_print_the_password(step, rdb):
    rdb.add("openuem2", NATS_PORT="4500")
    code, out = step("02validate_port", {"nats_port": 4500, "admin_password": PASSWORD})
    assert code == 3
    assert PASSWORD not in out


# 03validate_settings

VALID = {"host": "openuem.example.com", "admin_password": "Abcdefgh1.xy", "org_name": "Acme", "org_country": "IT"}


def entry(field, error, value=""):
    return {"field": field, "parameter": field, "value": value, "error": error}


def refused(step, request, *expected):
    code, out = step("03validate_settings", request)
    assert code == 4
    assert errors_of(out) == list(expected)
    assert step.status == ["validation-failed"]
    return out


def test_settings_step_has_weight_zero(step):
    step("03validate_settings", VALID)
    assert step.weight == [("03validate_settings", 0)]


def test_valid_settings_print_nothing(step):
    assert step("03validate_settings", VALID) == (None, "")
    assert step.status == []


def test_host_is_required(step):
    refused(step, {**VALID, "host": ""}, entry("host", "host_required"))


def test_saved_host_is_used_when_the_request_has_none(step, monkeypatch):
    monkeypatch.setenv("TRAEFIK_HOST", "saved.example.com")
    request = {key: value for key, value in VALID.items() if key != "host"}
    assert step("03validate_settings", request) == (None, "")


def test_no_host_at_all_is_refused(step):
    request = {key: value for key, value in VALID.items() if key != "host"}
    refused(step, request, entry("host", "host_required"))


@pytest.mark.parametrize("password, name", [
    ("Abcdefgh1.x", "password_length"),
    ("a" * 65, "password_length"),
    ("Abcdefgh1. xy", "password_characters"),
    ("abcdefgh1.xy", "password_classes"),
])
def test_password_error_never_echoes_the_password(step, password, name):
    out = refused(step, {**VALID, "admin_password": password}, entry("admin_password", name))
    assert password not in out


def test_password_is_required_for_a_new_module(step):
    request = {key: value for key, value in VALID.items() if key != "admin_password"}
    refused(step, request, entry("admin_password", "admin_password_required"))


def test_empty_password_is_required_too(step):
    refused(step, {**VALID, "admin_password": ""}, entry("admin_password", "admin_password_required"))


def test_saved_password_makes_it_optional(step, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD_SET", "1")
    request = {key: value for key, value in VALID.items() if key != "admin_password"}
    assert step("03validate_settings", request) == (None, "")


def test_other_value_of_the_saved_flag_does_not_count(step, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD_SET", "0")
    request = {key: value for key, value in VALID.items() if key != "admin_password"}
    assert step("03validate_settings", request)[0] == 4


def test_pending_password_makes_it_optional(step, om):
    os.makedirs("secrets")
    with open(om.ADMIN_PENDING, "w") as f:
        f.write("pending")
    request = {key: value for key, value in VALID.items() if key != "admin_password"}
    assert step("03validate_settings", request) == (None, "")


def test_saved_password_does_not_excuse_a_bad_new_one(step, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD_SET", "1")
    refused(step, {**VALID, "admin_password": "short"}, entry("admin_password", "password_length"))


def test_organization_name_is_required(step):
    refused(step, {**VALID, "org_name": "   "}, entry("org_name", "org_name_required"))


def test_empty_organization_name_is_required_too(step):
    refused(step, {**VALID, "org_name": ""}, entry("org_name", "org_name_required"))


def test_default_organization_name_is_valid(step):
    request = {key: value for key, value in VALID.items() if key != "org_name"}
    assert step("03validate_settings", request) == (None, "")


def test_organization_country_is_required(step):
    refused(step, {**VALID, "org_country": ""}, entry("org_country", "org_country_required"))


def test_saved_country_is_used_when_the_request_has_none(step, monkeypatch):
    monkeypatch.setenv("ORG_COUNTRY", "FR")
    request = {key: value for key, value in VALID.items() if key != "org_country"}
    assert step("03validate_settings", request) == (None, "")


FIELDS = ["org_name", "org_country", "org_province", "org_locality", "org_address"]
FORBIDDEN = list(',"\'\\=+<>;#') + ["\x00", "\n", "\x1f", "\x7f"]


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("char", FORBIDDEN)
def test_forbidden_character_in_a_field(step, field, char):
    value = "Ab" + char + "cd"
    refused(step, {**VALID, field: value}, entry(field, "forbidden_characters", value))


@pytest.mark.parametrize("field", FIELDS)
def test_usual_characters_are_valid_in_a_field(step, field):
    assert step("03validate_settings", {**VALID, field: "Via Roma 12 e-a. (Sud) & Co/é"}) == (None, "")


def test_forbidden_character_is_found_after_the_strip(step):
    refused(step, {**VALID, "org_name": " A,B "}, entry("org_name", "forbidden_characters", "A,B"))


def test_all_errors_come_together_in_a_fixed_order(step):
    request = {"host": "", "admin_password": PASSWORD[:4], "org_name": "", "org_country": "",
               "org_province": "a,b", "org_locality": "c;d", "org_address": "e#f"}
    out = refused(step, request,
                  entry("host", "host_required"),
                  entry("admin_password", "password_length"),
                  entry("org_name", "org_name_required"),
                  entry("org_country", "org_country_required"),
                  entry("org_province", "forbidden_characters", "a,b"),
                  entry("org_locality", "forbidden_characters", "c;d"),
                  entry("org_address", "forbidden_characters", "e#f"))
    assert PASSWORD[:4] not in out


def test_password_with_a_forbidden_character_is_not_echoed_among_other_errors(step):
    password = 'Pw"\'=;#,x1.A'
    out = refused(step, {**VALID, "admin_password": password, "org_name": "a,b"},
                  entry("admin_password", "password_characters"),
                  entry("org_name", "forbidden_characters", "a,b"))
    assert password not in out
