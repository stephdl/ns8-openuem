#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import fcntl
import json
import os
import subprocess

import pytest

ENV = {"TRAEFIK_HOST": "ns8.example.org", "NATS_PORT": "4433"}
CESSATION = "5"
SUPERSEDED = "4"


def declare(oe, hostname="pc1"):
    """The admin adds a computer and gets its token."""
    with oe.store() as data:
        computer = oe.new_computer(data, hostname, "")
        token, _ = data.new_token(computer["id"])
    return computer["id"], token


def computer_of(oe, computer_id):
    return oe.Store().get(computer_id)


def lock_is_free(oe):
    with open(oe.LOCK_FILE, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


@pytest.fixture
def pc(oe):
    """A declared computer: its id and its token."""
    return declare(oe)


def test_enroll_returns_the_files(oe, pc, signer, clock):
    computer_id, token = pc
    clock.now += 10
    files = oe.enroll(token, ENV)
    assert files == {"ca.cer": b"CA-PEM", "sftp.cer": b"SFTP-PEM", "agent.cer": b"CER1001", "agent.key": b"KEY1001"}
    assert signer.calls == [(ENV, computer_id)]
    computer = computer_of(oe, computer_id)
    assert computer["serial"] == "1001"
    assert computer["enrolled"] == 1_700_000_010
    assert computer["revoked"] is None
    assert "stale_serials" not in computer


def test_token_works_once(oe, pc, signer, psql):
    computer_id, token = pc
    assert oe.enroll(token, ENV) is not None
    assert oe.enroll(token, ENV) is None
    assert signer.calls == [(ENV, computer_id)]
    assert oe.token_valid(token) is False
    assert psql.attempts == []


def test_unknown_token_gets_nothing(oe, pc, signer):
    assert oe.enroll("not-a-token", ENV) is None
    assert signer.calls == []
    assert oe.token_valid(pc[1]) is True


def test_expired_token_gets_nothing(oe, pc, signer, clock):
    clock.now += 24 * 3600 + 1
    assert oe.enroll(pc[1], ENV) is None
    assert signer.calls == []


def test_token_of_a_removed_computer_gets_nothing(oe, pc, signer):
    with oe.store() as data:
        data.computers.clear()
    assert oe.enroll(pc[1], ENV) is None
    assert signer.calls == []


def test_missing_public_file_fails_before_the_token_is_spent(oe, pc, signer):
    os.remove("certificates/ca/ca.cer")
    with pytest.raises(FileNotFoundError):
        oe.enroll(pc[1], ENV)
    assert signer.calls == []
    assert oe.token_valid(pc[1]) is True


@pytest.mark.parametrize("error", [RuntimeError("cert-manager failed"), OSError("no podman"),
                                   subprocess.TimeoutExpired("podman", 120), ValueError("odd")])
def test_token_comes_back_after_a_failed_signature(oe, pc, signer, error):
    signer.error = error
    with pytest.raises(type(error)):
        oe.enroll(pc[1], ENV)
    assert oe.token_valid(pc[1]) is True
    assert computer_of(oe, pc[0])["serial"] is None
    assert lock_is_free(oe)
    signer.error = None
    assert oe.enroll(pc[1], ENV)["agent.cer"] == b"CER1001"


def test_token_does_not_come_back_when_a_newer_one_exists(oe, pc, signer):
    computer_id, token = pc
    newer = []

    def admin_makes_new_commands():
        with oe.store() as data:
            newer.append(data.new_token(computer_id)[0])

    signer.hook = admin_makes_new_commands
    signer.error = RuntimeError("cert-manager failed")
    with pytest.raises(RuntimeError):
        oe.enroll(token, ENV)
    assert oe.token_valid(token) is False
    assert oe.token_valid(newer[0]) is True
    assert len(oe.Store().tokens) == 1


def test_token_does_not_come_back_for_a_removed_computer(oe, pc, signer):
    def admin_removes_the_computer():
        with oe.store() as data:
            data.computers.clear()

    signer.hook = admin_removes_the_computer
    signer.error = RuntimeError("cert-manager failed")
    with pytest.raises(RuntimeError):
        oe.enroll(pc[1], ENV)
    assert oe.Store().tokens == {}


def test_signature_runs_without_the_lock(oe, pc, signer):
    seen = []
    signer.hook = lambda: seen.append(lock_is_free(oe))
    oe.enroll(pc[1], ENV)
    assert seen == [True]


def test_computer_removed_during_the_signature(oe, pc, signer, psql):
    def admin_removes_the_computer():
        with oe.store() as data:
            data.computers.clear()

    signer.hook = admin_removes_the_computer
    assert oe.enroll(pc[1], ENV) is None
    assert psql.revoked == [{"serial": "1001", "reason": CESSATION,
                             "info": "computer removed or revoked during enrollment"}]
    assert oe.Store().computers == []
    assert lock_is_free(oe)


def test_computer_revoked_during_the_signature(oe, pc, signer, psql, clock):
    def admin_revokes_the_computer():
        with oe.store() as data:
            data.get(pc[0])["revoked"] = clock.now

    signer.hook = admin_revokes_the_computer
    assert oe.enroll(pc[1], ENV) is None
    assert [call["serial"] for call in psql.revoked] == ["1001"]
    assert psql.revoked[0]["reason"] == CESSATION
    computer = computer_of(oe, pc[0])
    assert computer["serial"] is None
    assert computer["enrolled"] is None
    assert computer["revoked"] == 1_700_000_000
    assert lock_is_free(oe)


@pytest.mark.parametrize("revoked", [1_699_999_000, 1_699_999_999])
def test_computer_revoked_before_the_token_is_enrolled_again(oe, signer, psql, revoked):
    # Revoked, then given new commands: the revocation is older than the token taken
    with oe.store() as data:
        computer = oe.new_computer(data, "pc1", "")
        computer["revoked"] = revoked
        token, _ = data.new_token(computer["id"])
    assert oe.enroll(token, ENV)["agent.cer"] == b"CER1001"
    assert psql.attempts == []
    assert computer_of(oe, computer["id"])["revoked"] is None


def test_cancelled_enrollment_with_the_database_down_keeps_the_serial(oe, pc, signer, psql, clock):
    def admin_revokes_the_computer():
        with oe.store() as data:
            data.get(pc[0])["revoked"] = clock.now

    signer.hook = admin_revokes_the_computer
    psql.down = True
    assert oe.enroll(pc[1], ENV) is None
    assert computer_of(oe, pc[0])["stale_serials"] == ["1001"]
    psql.down = False
    with oe.store() as data:
        assert oe.revoke_stale(data.get(pc[0])) is True
    assert [call["serial"] for call in psql.revoked] == ["1001"]
    assert "stale_serials" not in computer_of(oe, pc[0])


def test_cancelled_enrollment_adds_to_the_serials_to_keep(oe, pc, signer, psql, clock):
    with oe.store() as data:
        data.get(pc[0])["stale_serials"] = ["900"]

    def admin_revokes_the_computer():
        with oe.store() as data:
            data.get(pc[0])["revoked"] = clock.now

    signer.hook = admin_revokes_the_computer
    psql.down = True
    assert oe.enroll(pc[1], ENV) is None
    assert computer_of(oe, pc[0])["stale_serials"] == ["900", "1001"]


def test_cancelled_enrollment_of_a_removed_computer_with_the_database_down(oe, pc, signer, psql):
    def admin_removes_the_computer():
        with oe.store() as data:
            data.computers.clear()

    signer.hook = admin_removes_the_computer
    psql.down = True
    assert oe.enroll(pc[1], ENV) is None
    assert oe.Store().computers == []
    assert lock_is_free(oe)


def test_second_enrollment_revokes_the_old_certificate(oe, pc, signer, psql):
    assert oe.enroll(pc[1], ENV)["agent.cer"] == b"CER1001"
    assert psql.attempts == []
    with oe.store() as data:
        token, _ = data.new_token(pc[0])
    assert oe.enroll(token, ENV)["agent.cer"] == b"CER1002"
    assert psql.revoked == [{"serial": "1001", "reason": SUPERSEDED, "info": "pc1 enrolled again"}]
    computer = computer_of(oe, pc[0])
    assert computer["serial"] == "1002"
    assert "stale_serials" not in computer


def test_second_enrollment_with_the_same_serial_revokes_nothing(oe, pc, signer, psql):
    oe.enroll(pc[1], ENV)
    with oe.store() as data:
        token, _ = data.new_token(pc[0])
    signer.next_serial = 1001
    oe.enroll(token, ENV)
    assert psql.attempts == []
    assert computer_of(oe, pc[0])["serial"] == "1001"


@pytest.mark.parametrize("error", [RuntimeError("psql failed"), OSError("no podman"),
                                   subprocess.TimeoutExpired("podman", 15)])
def test_database_down_keeps_the_old_serial_for_a_retry(oe, pc, signer, psql, error):
    oe.enroll(pc[1], ENV)
    with oe.store() as data:
        token, _ = data.new_token(pc[0])
    psql.down = True
    psql.error = error
    assert oe.enroll(token, ENV)["agent.cer"] == b"CER1002"
    computer = computer_of(oe, pc[0])
    assert computer["serial"] == "1002"
    assert computer["stale_serials"] == ["1001"]
    assert psql.revoked == []
    assert lock_is_free(oe)

    psql.down = False
    with oe.store() as data:
        assert oe.revoke_stale(data.get(pc[0])) is True
    assert psql.revoked == [{"serial": "1001", "reason": SUPERSEDED, "info": "pc1 enrolled again"}]
    assert "stale_serials" not in computer_of(oe, pc[0])


def test_two_enrollments_with_the_database_down_keep_both_old_serials(oe, pc, signer, psql):
    oe.enroll(pc[1], ENV)
    psql.down = True
    for _ in range(2):
        with oe.store() as data:
            token, _ = data.new_token(pc[0])
        assert oe.enroll(token, ENV) is not None
    computer = computer_of(oe, pc[0])
    assert computer["serial"] == "1003"
    assert computer["stale_serials"] == ["1001", "1002"]
    psql.down = False
    with oe.store() as data:
        assert oe.revoke_stale(data.get(pc[0])) is True
    assert [call["serial"] for call in psql.revoked] == ["1001", "1002"]


def test_enrollment_adds_to_the_serials_already_kept(oe, pc, signer, psql):
    oe.enroll(pc[1], ENV)
    with oe.store() as data:
        data.get(pc[0])["stale_serials"] = ["900"]
        token, _ = data.new_token(pc[0])
    psql.down = True
    assert oe.enroll(token, ENV) is not None
    assert computer_of(oe, pc[0])["stale_serials"] == ["900", "1001"]


def test_revoke_stale_keeps_only_the_serials_that_fail(oe, psql):
    # The database fails at the second call, then at the first
    computer = {"hostname": "pc1", "stale_serials": ["11", "12", "13"]}
    psql.failing = {"12"}
    assert oe.revoke_stale(computer) is False
    assert computer["stale_serials"] == ["12"]
    assert [call["serial"] for call in psql.revoked] == ["11", "13"]
    psql.failing = {"11"}
    computer["stale_serials"] = ["11", "12"]
    assert oe.revoke_stale(computer) is False
    assert computer["stale_serials"] == ["11"]
    assert [call["serial"] for call in psql.revoked] == ["11", "13", "12"]


def test_revoke_stale_without_serials(oe, psql):
    computer = {"hostname": "pc1"}
    assert oe.revoke_stale(computer) is True
    assert computer == {"hostname": "pc1"}
    assert psql.attempts == []


def test_enroll_retries_the_stale_serials(oe, pc, signer, psql):
    with oe.store() as data:
        data.get(pc[0])["stale_serials"] = ["900"]
    assert oe.enroll(pc[1], ENV) is not None
    assert psql.revoked == [{"serial": "900", "reason": SUPERSEDED, "info": "pc1 enrolled again"}]
    assert "stale_serials" not in computer_of(oe, pc[0])


def test_enroll_leaves_the_lock_free(oe, pc):
    assert oe.enroll(pc[1], ENV) is not None
    assert lock_is_free(oe)
    assert oe.enroll(pc[1], ENV) is None
    assert lock_is_free(oe)
    assert json.load(open(oe.COMPUTERS_FILE))[0]["serial"] == "1001"
