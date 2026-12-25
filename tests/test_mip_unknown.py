"""A MIP code with no decoder keeps what it carried.

3K added BAH and BCA to the wire.  The scanner already framed them -- it
keys on the shape of a MIP header, not on a list of codes -- so they
reached the client the day they appeared, were counted, and had their
payload thrown away.  A count proves a code exists and gives no way to
learn what it means, which is the one thing needed to write its decoder.

The payloads in the asserts below are invented, deliberately.  Nothing here
claims to know 3K's field order; these tests check that whatever arrives is
kept and shown, so the real format can be read off a real session.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mud import codes, commands  # noqa: E402
from mud.scanner import Scanner  # noqa: E402
from mud.state import UNKNOWN_SAMPLES, World  # noqa: E402
from mud.telnet import TelnetFilter  # noqa: E402


def stub(world):
    return type("S", (), {"world": world})()


def mip(body: str) -> bytes:
    return f"#K%12345{len(body):03d}{body}".encode("latin-1")


# --- keeping what arrived ----------------------------------------------------

def test_an_unknown_code_keeps_its_payload():
    world = World()
    world.apply("BAH", "4172~A dusty crossroads~n~s~e~w")
    assert world.unknown_codes["BAH"] == 1
    assert world.unknown_data["BAH"] == ["4172~A dusty crossroads~n~s~e~w"]


def test_repeats_do_not_crowd_out_the_sample():
    """BCA arrives every ~2s in a fight; a sample of one frame repeated is
    worth nothing, and the frames that differ are the informative ones."""
    world = World()
    for _ in range(50):
        world.apply("BCA", "812445~790000~830000~24")
    world.apply("BCA", "812512~790000~830000~24")
    assert world.unknown_codes["BCA"] == 51
    assert world.unknown_data["BCA"] == ["812445~790000~830000~24",
                                         "812512~790000~830000~24"]


def test_the_sample_is_capped():
    world = World()
    for i in range(UNKNOWN_SAMPLES + 5):
        world.apply("BCA", f"{i}~790000~830000~24")
    assert len(world.unknown_data["BCA"]) == UNKNOWN_SAMPLES
    # the first ones seen, not the last: the earliest frames are the ones
    # that arrived before anything else in the session could confuse them
    assert world.unknown_data["BCA"][0] == "0~790000~830000~24"


def test_an_unknown_composite_tag_keeps_its_value():
    """FFF tags go the same way.  N -- the round counter -- was undocumented
    everywhere and only became readable once a capture showed its value."""
    world = World()
    world.apply("FFF", "A~312~Q~77")
    assert world.player.hp == 312
    assert world.unknown_data["FFF:Q"] == ["77"]


def test_the_whole_path_keeps_it():
    """Socket bytes through telnet and the scanner, not just World.apply."""
    tel, scan, world = TelnetFilter(), Scanner(), World()
    clean, _reply, _marks, _subs = tel.feed(mip("BAH4172~A dusty crossroads~n~e"))
    for event in scan.feed(clean):
        if hasattr(event, "code"):
            world.apply(event.code, event.data)
    assert world.unknown_data["BAH"] == ["4172~A dusty crossroads~n~e"]


# --- what /mip prints --------------------------------------------------------

def test_announced_codes_are_listed_before_they_arrive():
    """'Announced and not seen' separates a MUD that is not sending it from
    a client that is not reading it -- so it is worth printing."""
    out = "\n".join(commands._mip_report(stub(World())))
    for code in codes.ANNOUNCED:
        assert code in out
    assert "not seen yet this session" in out


def test_the_report_shows_what_arrived():
    world = World()
    world.apply("BAH", "4172~A dusty crossroads~n~s~e~w")
    world.apply("BCA", "812445~790000~830000~24")
    out = "\n".join(commands._mip_report(stub(world)))
    assert "4172~A dusty crossroads~n~s~e~w" in out
    assert "812445~790000~830000~24" in out
    assert "not seen yet this session" not in out


def test_codes_nobody_announced_are_reported_separately():
    world = World()
    world.apply("ZZZ", "whatever~this~is")
    out = "\n".join(commands._mip_report(stub(world)))
    assert "Other codes with no decoder:" in out
    assert "ZZZ" in out and "whatever~this~is" in out


def test_nothing_is_parsed_from_the_announcement_alone():
    """The field order came from prose, not from the wire.  Until a real
    session settles it, these must stay undecoded -- four numbers in the
    wrong order still look like four numbers."""
    for code in ("BAH", "BCA"):
        assert code not in codes.SIMPLE
        assert code not in codes.GAUGE_LABELS
        assert code not in codes.KNOWN_UNHANDLED
    world = World()
    world.apply("BCA", "812445~790000~830000~24")
    assert getattr(world.player, "xp", None) is None


def test_the_verb_is_wired_up():
    """The report is only useful if /mip reaches it."""
    world = World()
    world.apply("BAH", "4172~A dusty crossroads~n~s~e~w")
    said: list[str] = []
    assert commands.handle("/mip", stub(world), None, said.append) is True
    assert "4172~A dusty crossroads~n~s~e~w" in "\n".join(said)
