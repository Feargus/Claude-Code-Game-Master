"""Tests for bible-confirm-gate: a freshly drafted world isn't playable until approved."""

import json
from pathlib import Path

from lib.world_bible import WorldBible


def _bible_path(dcc_world):
    return Path(dcc_world) / "campaigns" / "dungeon-crawler-carl" / "world-bible.json"


def test_a_bible_without_the_flag_counts_as_confirmed(dcc_world):
    # The hand-authored DCC bible has no `confirmed` flag -> treated as confirmed.
    assert WorldBible(dcc_world).is_confirmed() is True


def test_freshly_drafted_world_is_gated(dcc_world):
    p = _bible_path(dcc_world)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["confirmed"] = False  # simulate a fresh auto-draft
    p.write_text(json.dumps(data), encoding="utf-8")
    wb = WorldBible(dcc_world)
    assert wb.is_confirmed() is False


def test_confirm_makes_it_confirmed(dcc_world):
    p = _bible_path(dcc_world)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["confirmed"] = False
    p.write_text(json.dumps(data), encoding="utf-8")

    wb = WorldBible(dcc_world)
    assert wb.confirm() is True
    assert WorldBible(dcc_world).is_confirmed() is True  # reload -> confirmed persisted


def test_review_summary_presents_the_draft(dcc_world):
    s = WorldBible(dcc_world).review_summary()
    assert s["name"] == "Dungeon Crawler Carl"
    assert s["voice_style"] and s["factions"] and s["rules"] == []
    assert "narration" in s                       # the person and tense, for approval
    from lib import world_rules
    from lib.json_ops import JsonOperations
    ops = JsonOperations(str(Path(dcc_world) / "campaigns" / "dungeon-crawler-carl"))
    world_rules.define(ops, [{"name": "Viewers", "block": "counter", "held_by": "player",
                              "range": [0, 10], "summary": "The audience.", "when": "Spectacle."}])
    assert WorldBible(dcc_world).review_summary()["rules"] == ["Viewers"]
