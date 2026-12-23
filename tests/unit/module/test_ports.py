#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import pytest


def taken(om, rdb, module_id="openuem1", node_id="1"):
    return om.ports_taken(rdb, module_id, node_id)


def test_nothing_taken_on_an_empty_node(om, rdb):
    assert taken(om, rdb) == {}


def test_other_instance_on_the_node(om, rdb):
    rdb.add("openuem2", NATS_PORT="4433", ENROLL_PORT="4434")
    assert taken(om, rdb) == {4433: "openuem2", 4434: "openuem2"}


def test_two_other_instances(om, rdb):
    rdb.add("openuem2", NATS_PORT="4433", ENROLL_PORT="4434")
    rdb.add("openuem3", NATS_PORT="4435", ENROLL_PORT="4436")
    assert taken(om, rdb) == {4433: "openuem2", 4434: "openuem2", 4435: "openuem3", 4436: "openuem3"}


def test_stopped_instance_still_takes_its_ports(om, rdb, ss):
    # Nothing listens: a stopped module takes its ports back when it starts
    rdb.add("openuem2", NATS_PORT="4433", ENROLL_PORT="4434", RUSTDESK_ENABLED="1", RUSTDESK_PORT="11116")
    assert ss.lines() == []
    assert taken(om, rdb) == {4433: "openuem2", 4434: "openuem2", 11115: "openuem2", 11116: "openuem2",
                              11117: "openuem2", 11118: "openuem2", 11119: "openuem2"}


def test_instance_of_another_node_is_ignored(om, rdb):
    rdb.add("openuem2", NODE_ID="2", NATS_PORT="4433", ENROLL_PORT="4434", RUSTDESK_ENABLED="1", RUSTDESK_PORT="11116")
    assert taken(om, rdb) == {}


def test_hash_without_a_node_is_ignored(om, rdb):
    rdb.add("openuem2", NODE_ID=None, NATS_PORT="4433")
    assert taken(om, rdb) == {}


def test_node_given_as_a_number(om, rdb):
    rdb.add("openuem2", NATS_PORT="4433")
    assert taken(om, rdb, node_id=1) == {4433: "openuem2"}


def test_our_own_ports_are_ignored(om, rdb):
    rdb.add("openuem1", NATS_PORT="4433", ENROLL_PORT="4434", RUSTDESK_ENABLED="1", RUSTDESK_PORT="11116")
    assert taken(om, rdb) == {}


def test_other_keys_of_a_module_are_ignored(om, rdb):
    rdb.hashes["module/openuem2/roles"] = {"NODE_ID": "1", "NATS_PORT": "4433"}
    assert taken(om, rdb) == {}


def test_rustdesk_block_of_another_instance(om, rdb):
    rdb.add("openuem2", RUSTDESK_ENABLED="1", RUSTDESK_PORT="11116")
    assert taken(om, rdb) == {port: "openuem2" for port in (11115, 11116, 11117, 11118, 11119)}


@pytest.mark.parametrize("enabled", ["0", "", None, "true"])
def test_rustdesk_off_takes_no_block(om, rdb, enabled):
    rdb.add("openuem2", NATS_PORT="4433", RUSTDESK_ENABLED=enabled, RUSTDESK_PORT="11116")
    assert taken(om, rdb) == {4433: "openuem2"}


@pytest.mark.parametrize("port", ["", None, "abc", "-11116", "111.16"])
def test_rustdesk_on_without_a_usable_port(om, rdb, port):
    rdb.add("openuem2", NATS_PORT="4433", RUSTDESK_ENABLED="1", RUSTDESK_PORT=port)
    assert taken(om, rdb) == {4433: "openuem2"}


@pytest.mark.parametrize("value", ["", None, "abc", "-4433", "44.33", "4433/tcp"])
def test_ports_that_are_not_numbers_are_ignored(om, rdb, value):
    rdb.add("openuem2", NATS_PORT=value, ENROLL_PORT="4434")
    rdb.add("openuem3", NATS_PORT="4435", ENROLL_PORT=value)
    assert taken(om, rdb) == {4434: "openuem2", 4435: "openuem3"}


@pytest.mark.parametrize("env, expected", [
    ({"ENROLL_PORT": "4434", "NATS_PORT": "4433"}, True),
    ({"ENROLL_PORT": "4434"}, True),
    ({}, False),
    ({"ENROLL_PORT": ""}, False),
    ({"ENROLL_PORT": "abc"}, False),
    ({"ENROLL_PORT": "-4434"}, False),
    ({"ENROLL_PORT": "4433", "NATS_PORT": "4433"}, False),
    # The rustdesk block of the base port 11116 is 11115 to 11119
    ({"ENROLL_PORT": "11114", "RUSTDESK_ENABLED": "1", "RUSTDESK_PORT": "11116"}, True),
    ({"ENROLL_PORT": "11115", "RUSTDESK_ENABLED": "1", "RUSTDESK_PORT": "11116"}, False),
    ({"ENROLL_PORT": "11116", "RUSTDESK_ENABLED": "1", "RUSTDESK_PORT": "11116"}, False),
    ({"ENROLL_PORT": "11117", "RUSTDESK_ENABLED": "1", "RUSTDESK_PORT": "11116"}, False),
    ({"ENROLL_PORT": "11118", "RUSTDESK_ENABLED": "1", "RUSTDESK_PORT": "11116"}, False),
    ({"ENROLL_PORT": "11119", "RUSTDESK_ENABLED": "1", "RUSTDESK_PORT": "11116"}, False),
    ({"ENROLL_PORT": "11120", "RUSTDESK_ENABLED": "1", "RUSTDESK_PORT": "11116"}, True),
    ({"ENROLL_PORT": "11116", "RUSTDESK_ENABLED": "0", "RUSTDESK_PORT": "11116"}, True),
    ({"ENROLL_PORT": "11116", "RUSTDESK_PORT": "11116"}, True),
    ({"ENROLL_PORT": "11116", "RUSTDESK_ENABLED": "1"}, True),
    ({"ENROLL_PORT": "11116", "RUSTDESK_ENABLED": "1", "RUSTDESK_PORT": "abc"}, True),
])
def test_enroll_port_valid(om, env, expected):
    assert om.enroll_port_valid(env) is expected


def test_free_port_starts_at_the_nats_default(om, rdb):
    assert om.free_port(rdb) == 4433


def test_free_port_skips_a_port_of_another_instance(om, rdb):
    rdb.add("openuem2", NATS_PORT="4433")
    assert om.free_port(rdb) == 4434


def test_free_port_skips_a_stopped_instance_and_its_enrollment_port(om, rdb, ss):
    rdb.add("openuem2", NATS_PORT="4433", ENROLL_PORT="4434")
    assert ss.lines() == []
    assert om.free_port(rdb) == 4435


def test_free_port_skips_a_busy_port(om, rdb, ss):
    ss.tcp.add(4433)
    ss.tcp6.add(4434)
    assert om.free_port(rdb) == 4435


def test_free_port_ignores_an_udp_port(om, rdb, ss):
    ss.udp.add(4433)
    assert om.free_port(rdb) == 4433


def test_free_port_ignores_our_own_ports(om, rdb):
    rdb.add("openuem1", NATS_PORT="4433")
    assert om.free_port(rdb) == 4433


def test_free_port_ignores_another_node(om, rdb):
    rdb.add("openuem2", NODE_ID="2", NATS_PORT="4433")
    assert om.free_port(rdb) == 4433


def test_free_port_from_a_given_start(om, rdb):
    rdb.add("openuem2", RUSTDESK_ENABLED="1", RUSTDESK_PORT="11116")
    assert om.free_port(rdb, 11114) == 11114
    assert om.free_port(rdb, 11115) == 11120


def test_free_enroll_port_default(om, rdb, agent_stub, monkeypatch):
    calls = []
    monkeypatch.setattr(agent_stub, "assert_exp", lambda *args: calls.append(args))
    assert om.free_enroll_port(rdb, 4433) == 4434
    assert calls == [(True, "no free enrollment port below 20000")]


@pytest.fixture
def enroll(om, rdb, agent_stub, monkeypatch):
    """free_enroll_port with the check of the agent library faked: it fails like the real one."""
    def assert_exp(condition, message):
        if not condition:
            raise RuntimeError(message)

    monkeypatch.setattr(agent_stub, "assert_exp", assert_exp)
    return lambda *args: om.free_enroll_port(rdb, *args)


def test_free_enroll_port_skips_our_nats_port(enroll):
    assert enroll(4434) == 4435
    assert enroll("4434") == 4435


def test_free_enroll_port_skips_the_ports_of_another_instance(om, rdb, enroll):
    rdb.add("openuem2", NATS_PORT="4434")
    rdb.add("openuem3", ENROLL_PORT="4435")
    assert enroll(4433) == 4436


def test_free_enroll_port_skips_a_stopped_instance(om, rdb, enroll, ss):
    rdb.add("openuem2", NATS_PORT="4434", ENROLL_PORT="4435")
    assert ss.lines() == []
    assert enroll(4433) == 4436


def test_free_enroll_port_skips_a_busy_port(enroll, ss):
    ss.tcp.add(4434)
    ss.tcp6.add(4435)
    assert enroll(4433) == 4436


def test_free_enroll_port_skips_our_rustdesk_block(enroll):
    # The block of the base port 4436 is 4435 to 4439
    assert enroll(4433, 4436) == 4434
    assert enroll(4433, 4435) == 4439
    assert enroll(4433, 4437) == 4434
    assert enroll(4433, "4435") == 4439


def test_free_enroll_port_without_rustdesk(enroll):
    assert enroll(4433, None) == 4434


def test_free_enroll_port_skips_the_rustdesk_block_of_another_instance(om, rdb, enroll):
    rdb.add("openuem2", RUSTDESK_ENABLED="1", RUSTDESK_PORT="4436")
    assert enroll(4433) == 4434
    rdb.add("openuem3", RUSTDESK_ENABLED="1", RUSTDESK_PORT="4435")
    # Together the blocks cover 4434 to 4439
    assert enroll(4433) == 4440


def test_free_enroll_port_ignores_our_own_saved_port(om, rdb, enroll):
    rdb.add("openuem1", NATS_PORT="4433", ENROLL_PORT="4434")
    assert enroll(4433) == 4434


def test_free_enroll_port_ignores_another_node(om, rdb, enroll):
    rdb.add("openuem2", NODE_ID="2", NATS_PORT="4434", ENROLL_PORT="4435")
    assert enroll(4433) == 4434


def test_free_enroll_port_last_port_below_the_allocator_range(enroll, ss):
    ss.tcp.update(range(4434, 19999))
    assert enroll(4433) == 19999


def test_free_enroll_port_stops_at_20000(enroll, ss):
    ss.tcp.update(range(4434, 20000))
    with pytest.raises(RuntimeError, match="no free enrollment port below 20000"):
        enroll(4433)


def test_bound_ports_none(om):
    assert om.bound_ports() == (set(), set())


def test_bound_ports_ipv4_ipv6_and_udp(om, ss):
    ss.tcp.update([22, 4433])
    ss.tcp6.update([80, 22])
    ss.udp.add(11116)
    ss.udp6.add(5353)
    ss.raw += [
        "tcp   LISTEN 0      4096               *:443            *:*",
        "udp   UNCONN 0      0      127.0.0.53%lo:53        0.0.0.0:*",
    ]
    tcp, udp = om.bound_ports()
    assert tcp == {22, 80, 443, 4433}
    assert udp == {53, 5353, 11116}


def test_bound_ports_keeps_tcp_and_udp_apart(om, ss):
    ss.tcp.add(11116)
    ss.udp.add(11117)
    assert om.bound_ports() == ({11116}, {11117})


def test_bound_ports_skips_a_line_without_a_port(om, ss):
    ss.raw += ["tcp   LISTEN 0      4096      0.0.0.0:*      0.0.0.0:*", "tcp LISTEN"]
    assert om.bound_ports() == (set(), set())


def blocks(om, rdb, ports, nats_port=4433, own_port=None):
    return list(om.free_rustdesk_ports(rdb, nats_port, ports, own_port))


def test_all_blocks_free(om, rdb):
    assert blocks(om, rdb, [11116, 11121, 11126]) == [11116, 11121, 11126]
    assert blocks(om, rdb, []) == []


def test_block_of_another_instance_is_busy(om, rdb):
    rdb.add("openuem2", RUSTDESK_ENABLED="1", RUSTDESK_PORT="11116")
    # 11120 starts at 11119, the last port of the block of 11116
    assert blocks(om, rdb, [11111, 11116, 11120, 11121]) == [11111, 11121]


def test_block_of_a_stopped_instance_is_busy(om, rdb, ss):
    rdb.add("openuem2", RUSTDESK_ENABLED="1", RUSTDESK_PORT="11116")
    assert ss.lines() == []
    assert blocks(om, rdb, [11116, 11121]) == [11121]


def test_block_of_another_node_is_free(om, rdb):
    rdb.add("openuem2", NODE_ID="2", RUSTDESK_ENABLED="1", RUSTDESK_PORT="11116")
    assert blocks(om, rdb, [11116]) == [11116]


def test_block_of_an_instance_with_rustdesk_off_is_free(om, rdb):
    rdb.add("openuem2", RUSTDESK_ENABLED="0", RUSTDESK_PORT="11116")
    assert blocks(om, rdb, [11116]) == [11116]


def test_nats_and_enroll_ports_of_another_instance_are_busy(om, rdb):
    rdb.add("openuem2", NATS_PORT="11118", ENROLL_PORT="11122")
    assert blocks(om, rdb, [11116, 11121, 11126]) == [11126]


def test_our_nats_port_is_busy(om, rdb):
    assert blocks(om, rdb, [11116, 11121], nats_port=11117) == [11121]
    assert blocks(om, rdb, [11116, 11121], nats_port="11117") == [11121]


def test_listening_port_makes_the_block_busy(om, rdb, ss):
    ss.tcp6.add(11118)
    assert blocks(om, rdb, [11116, 11121]) == [11121]


def test_udp_is_checked_on_the_base_port_only(om, rdb, ss):
    ss.udp.add(11116)
    ss.udp6.add(11122)
    assert blocks(om, rdb, [11116, 11121, 11126]) == [11121, 11126]


def test_our_running_block_is_not_busy(om, rdb, ss):
    ss.tcp.update([11115, 11116, 11117, 11119])
    ss.tcp6.add(11118)
    ss.udp.add(11116)
    assert blocks(om, rdb, [11116, 11121]) == [11121]
    assert blocks(om, rdb, [11116, 11121], own_port=11116) == [11116, 11121]


def test_our_running_block_does_not_free_the_ports_around_it(om, rdb, ss):
    ss.tcp.update([11115, 11116, 11117, 11118, 11119, 11120])
    ss.udp.add(11116)
    assert blocks(om, rdb, [11116, 11121], own_port=11116) == [11116]


def test_our_running_block_does_not_free_a_block_of_another_instance(om, rdb, ss):
    rdb.add("openuem2", RUSTDESK_ENABLED="1", RUSTDESK_PORT="11116")
    ss.tcp.update([11115, 11116, 11117, 11118, 11119])
    assert blocks(om, rdb, [11116], own_port=11116) == []


def test_our_own_enrollment_port_is_not_busy(om, rdb, ss, monkeypatch):
    ss.tcp.add(11117)
    assert blocks(om, rdb, [11116]) == []
    monkeypatch.setenv("ENROLL_PORT", "11117")
    assert blocks(om, rdb, [11116]) == [11116]


def test_our_enrollment_port_does_not_free_another_listener(om, rdb, ss, monkeypatch):
    ss.tcp.update([11117, 11118])
    monkeypatch.setenv("ENROLL_PORT", "11117")
    assert blocks(om, rdb, [11116]) == []


def test_enrollment_port_that_is_not_a_number_frees_nothing(om, rdb, ss, monkeypatch):
    ss.tcp.add(11117)
    monkeypatch.setenv("ENROLL_PORT", "abc")
    assert blocks(om, rdb, [11116]) == []


def test_first_free_block_default_start(om, rdb):
    assert om.free_rustdesk_port(rdb, 4433) == 11116


def test_first_free_block_goes_by_steps_of_five(om, rdb, ss):
    ss.tcp.add(1024)
    assert om.free_rustdesk_port(rdb, 4433, 1025) == 1030
    rdb.add("openuem2", RUSTDESK_ENABLED="1", RUSTDESK_PORT="11116")
    assert om.free_rustdesk_port(rdb, 4433) == 11121


def test_first_free_block_never_starts_below_the_range(om, rdb):
    assert om.free_rustdesk_port(rdb, 4433, 0) == 1025


def test_first_free_block_keeps_our_running_block(om, rdb, ss):
    ss.tcp.update(range(11115, 11120))
    ss.udp.add(11116)
    assert om.free_rustdesk_port(rdb, 4433) == 11121
    assert om.free_rustdesk_port(rdb, 4433, own_port=11116) == 11116


def test_last_block_of_the_range(om, rdb, ss):
    # The block of 19996 ends at 19999: the allocator range starts at 20000
    ss.tcp.update(range(11115, 19995))
    assert om.free_rustdesk_port(rdb, 4433) == 19996


def test_start_after_the_range(om, rdb):
    assert om.free_rustdesk_port(rdb, 4433, 19997) is None


def test_full_range_gives_none(om, rdb, ss):
    ss.tcp.update(range(1024, 20000))
    assert om.free_rustdesk_port(rdb, 4433) is None


def test_full_range_by_udp_gives_none(om, rdb, ss):
    ss.udp.update(range(1025, 20000))
    assert om.free_rustdesk_port(rdb, 4433) is None


def test_public_ports_without_rustdesk(om):
    assert om.public_ports({"NATS_PORT": "4433", "ENROLL_PORT": "4434"}) == ["4433/tcp", "4434/tcp"]
    env = {"NATS_PORT": "4433", "ENROLL_PORT": "4434", "RUSTDESK_ENABLED": "0", "RUSTDESK_PORT": "11116"}
    assert om.public_ports(env) == ["4433/tcp", "4434/tcp"]


def test_public_ports_with_rustdesk(om):
    env = {"NATS_PORT": "4433", "ENROLL_PORT": "4434", "RUSTDESK_ENABLED": "1", "RUSTDESK_PORT": "11116"}
    assert om.public_ports(env) == ["4433/tcp", "4434/tcp", "11115/tcp", "11116/tcp", "11117/tcp", "11118/tcp",
                                    "11119/tcp", "11116/udp"]
