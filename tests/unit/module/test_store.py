#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import fcntl
import json
import os
import stat

import pytest

# sha256 of the strings "tok-fixed", "abc", "expired" and "legacy"
DIGEST_FIXED = "d570f9a9bb107e112b488e7471db0524a279337b424984098144314596e19c32"
DIGEST_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
DIGEST_EXPIRED = "fa64ea1e82e1206f828ab2a02917c7e92accb98e3b95881a1b4ad52b914b66e3"
DIGEST_LEGACY = "c49fea7425fa7f8699897a97c159c6690267d9003bb78c53fafa8fc15c325d84"


def write(path, content):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        f.write(content)


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def lock_is_free(oe):
    with open(oe.LOCK_FILE, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


def lock_state(oe):
    """What a second open file sees: held exclusively, or not. A shared lock does not count."""
    with open(oe.LOCK_FILE, "a") as other:
        try:
            fcntl.flock(other, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return "exclusive"
    return "free"


def test_empty_state(oe):
    data = oe.Store()
    assert data.computers == []
    assert data.tokens == {}


def test_expired_token_dropped(oe, clock):
    write(oe.COMPUTERS_FILE, "[]")
    write(oe.TOKENS_FILE, json.dumps({
        DIGEST_EXPIRED: {"expires": clock.now - 1, "computer": "c1"},
        DIGEST_ABC: {"expires": clock.now + 1, "computer": "c1"},
    }))
    assert oe.Store().tokens == {DIGEST_ABC: {"expires": clock.now + 1, "computer": "c1"}}


def test_token_expiring_now_dropped(oe, clock):
    write(oe.TOKENS_FILE, json.dumps({DIGEST_ABC: {"expires": clock.now, "computer": "c1"}}))
    assert oe.Store().tokens == {}


def test_token_without_computer_dropped(oe, clock):
    # The old shared enrollment had no computer
    write(oe.TOKENS_FILE, json.dumps({
        DIGEST_LEGACY: {"expires": clock.now + 100},
        DIGEST_EXPIRED: {"expires": clock.now + 100, "computer": None},
        DIGEST_ABC: {"expires": clock.now + 100, "computer": "c1"},
    }))
    assert list(oe.Store().tokens) == [DIGEST_ABC]


@pytest.mark.parametrize("content", ["", "{not json", "[1, 2"])
def test_broken_tokens_file_is_empty(oe, content):
    write(oe.COMPUTERS_FILE, json.dumps([{"id": "c1"}]))
    write(oe.TOKENS_FILE, content)
    data = oe.Store()
    assert data.tokens == {}
    assert data.computers == [{"id": "c1"}]


@pytest.mark.parametrize("content", ["{not json", ""])
def test_broken_computers_file_stops_and_stays(oe, content):
    write(oe.COMPUTERS_FILE, content)
    tokens = json.dumps({DIGEST_ABC: {"expires": 2_000_000_000, "computer": "c1"}})
    write(oe.TOKENS_FILE, tokens)
    with pytest.raises(ValueError):
        with oe.store():
            pytest.fail("the store must not open on a broken computers file")
    assert open(oe.COMPUTERS_FILE).read() == content
    assert open(oe.TOKENS_FILE).read() == tokens
    assert lock_is_free(oe)


def test_only_digests_on_disk(oe, monkeypatch):
    monkeypatch.setattr(oe.pysecrets, "token_urlsafe", lambda n: "tok-fixed")
    with oe.store() as data:
        computer = oe.new_computer(data, "pc1", "")
        token, expires = data.new_token(computer["id"])
    assert token == "tok-fixed"
    assert expires == 1_700_000_000 + 24 * 3600
    for path in (oe.TOKENS_FILE, oe.COMPUTERS_FILE):
        assert "tok-fixed" not in open(path).read()
    assert json.load(open(oe.TOKENS_FILE)) == {DIGEST_FIXED: {"expires": expires, "computer": computer["id"]}}


def test_files_are_private(oe):
    with oe.store() as data:
        data.computers.append({"id": "c1"})
    assert mode(oe.COMPUTERS_FILE) == 0o600
    assert mode(oe.TOKENS_FILE) == 0o600
    assert mode(os.path.dirname(oe.TOKENS_FILE)) == 0o700


def test_store_reads_and_saves_under_the_exclusive_lock(oe, monkeypatch):
    seen = []
    init, save = oe.Store.__init__, oe.Store.save

    def watched_init(self):
        seen.append(("read", lock_state(oe)))
        init(self)

    def watched_save(self):
        seen.append(("save", lock_state(oe)))
        save(self)

    monkeypatch.setattr(oe.Store, "__init__", watched_init)
    monkeypatch.setattr(oe.Store, "save", watched_save)
    with oe.store():
        seen.append(("body", lock_state(oe)))
    assert seen == [("read", "exclusive"), ("body", "exclusive"), ("save", "exclusive")]
    assert lock_state(oe) == "free"


def test_store_saves_on_exit(oe):
    with oe.store() as data:
        computer = oe.new_computer(data, "pc1", "desk")
    saved = json.load(open(oe.COMPUTERS_FILE))
    assert saved == [{"id": computer["id"], "hostname": "pc1", "description": "desk", "created": 1_700_000_000,
                      "serial": None, "enrolled": None, "revoked": None}]
    assert lock_is_free(oe)


def test_store_does_not_save_when_the_block_fails(oe):
    with oe.store() as data:
        data.computers.append({"id": "c1"})
    with pytest.raises(KeyError):
        with oe.store() as data:
            data.computers.clear()
            raise KeyError("boom")
    assert json.load(open(oe.COMPUTERS_FILE)) == [{"id": "c1"}]
    assert lock_is_free(oe)


def test_new_token_replaces_the_pending_one(oe):
    with oe.store() as data:
        first = oe.new_computer(data, "pc1", "")
        other = oe.new_computer(data, "pc2", "")
        old, _ = data.new_token(first["id"])
        keep, _ = data.new_token(other["id"])
        new, _ = data.new_token(first["id"])
    assert sorted(v["computer"] for v in oe.Store().tokens.values()) == sorted([first["id"], other["id"]])
    assert oe.token_valid(new) is True
    assert oe.token_valid(keep) is True
    assert oe.token_valid(old) is False


def test_token_expires(oe, clock):
    with oe.store() as data:
        computer = oe.new_computer(data, "pc1", "")
        assert data.token_expires(computer["id"]) is None
        _, expires = data.new_token(computer["id"])
        assert expires == clock.now + 86400
        assert data.token_expires(computer["id"]) == clock.now + 86400


def test_state_enrolled(oe):
    data = oe.Store()
    computer = {"id": "c1", "serial": "1001", "revoked": None}
    assert oe.state(data, computer) == "enrolled"
    # New commands for an enrolled computer do not hide it: it can still be revoked
    data.tokens = {DIGEST_ABC: {"expires": 2_000_000_000, "computer": "c1"}}
    assert oe.state(data, computer) == "enrolled"


def test_state_pending(oe):
    data = oe.Store()
    data.tokens = {DIGEST_ABC: {"expires": 2_000_000_000, "computer": "c1"}}
    assert oe.state(data, {"id": "c1", "serial": None, "revoked": None}) == "pending"
    # A computer revoked and given new commands waits again
    assert oe.state(data, {"id": "c1", "serial": None, "revoked": 1_699_999_000}) == "pending"


def test_state_revoked(oe):
    assert oe.state(oe.Store(), {"id": "c1", "serial": None, "revoked": 1_699_999_000}) == "revoked"


def test_state_expired(oe):
    assert oe.state(oe.Store(), {"id": "c1", "serial": None, "revoked": None}) == "expired"
    # A computer from an older file has no keys at all
    assert oe.state(oe.Store(), {"id": "c1"}) == "expired"


def test_state_expired_after_the_token_ttl(oe, clock):
    with oe.store() as data:
        computer = oe.new_computer(data, "pc1", "")
        data.new_token(computer["id"])
    assert oe.state(oe.Store(), computer) == "pending"
    clock.now += 24 * 3600
    assert oe.state(oe.Store(), computer) == "expired"
