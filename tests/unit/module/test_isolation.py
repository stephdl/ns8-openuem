#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""A call that a test did not fake must fail it, even where the module catches every Exception."""

import os
import pathlib
import socket
import subprocess
import urllib.request

import pytest

STUBS = pathlib.Path(__file__).resolve().parents[1] / "stubs"


def swallow(call):
    try:
        call()
    except Exception:
        pass


def test_stub_replaces_the_agent_library(agent_stub):
    assert pathlib.Path(agent_stub.__file__).is_relative_to(STUBS)


def test_agent_call_not_faked(om):
    # routes_allowed asks Traefik through the agent library
    with pytest.raises(pytest.fail.Exception, match="agent call not faked"):
        swallow(om.routes_allowed)


def test_unknown_agent_name_not_faked(agent_stub):
    # The stub does not define these, and a plain AttributeError would be swallowed
    with pytest.raises(pytest.fail.Exception, match="agent call not faked"):
        swallow(lambda: agent_stub.unset_env("X"))
    with pytest.raises(pytest.fail.Exception, match="agent call not faked"):
        swallow(lambda: agent_stub.tasks.run("module/x", "action"))
    with pytest.raises(pytest.fail.Exception, match="agent call not faked"):
        swallow(lambda: agent_stub.tasks.other())


def test_assert_exp_exits_like_the_core(agent_stub):
    agent_stub.assert_exp(True)
    with pytest.raises(SystemExit) as exc:
        swallow(lambda: agent_stub.assert_exp(False, "bad"))
    assert exc.value.code == 2


def test_dunder_names_stay_attribute_errors(agent_stub):
    assert not hasattr(agent_stub, "__wrapped__")
    assert not hasattr(agent_stub.tasks, "__wrapped__")


def test_command_not_faked(om):
    # agents_count catches the errors of a failing database, not the failure of the test
    with pytest.raises(pytest.fail.Exception, match="command not faked"):
        swallow(om.agents_count)
    with pytest.raises(pytest.fail.Exception, match="command not faked"):
        swallow(lambda: subprocess.Popen(["true"]))


def test_command_not_faked_without_the_fixture():
    with pytest.raises(pytest.fail.Exception, match="command not faked"):
        swallow(lambda: subprocess.run(["true"]))


def test_ss_fake_refuses_other_arguments(om):
    with pytest.raises(pytest.fail.Exception, match="command not faked"):
        swallow(lambda: subprocess.run(["ss", "-tln"], capture_output=True, text=True))


def test_network_not_faked():
    with pytest.raises(pytest.fail.Exception, match="not faked"):
        swallow(lambda: socket.create_connection(("127.0.0.1", 9)))
    with pytest.raises(pytest.fail.Exception, match="not faked"):
        swallow(lambda: socket.socket().connect(("127.0.0.1", 9)))
    with pytest.raises(pytest.fail.Exception, match="not faked"):
        swallow(lambda: socket.getaddrinfo("example.com", 80))
    with pytest.raises(pytest.fail.Exception, match="not faked"):
        swallow(lambda: socket.socket().connect_ex(("127.0.0.1", 9)))
    with pytest.raises(pytest.fail.Exception, match="not faked"):
        swallow(lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("127.0.0.1", 9)))


def test_shell_and_http_not_faked():
    with pytest.raises(pytest.fail.Exception, match="not faked"):
        swallow(lambda: os.system("true"))
    with pytest.raises(pytest.fail.Exception, match="not faked"):
        swallow(lambda: urllib.request.urlopen("http://127.0.0.1:9/"))
