"""Off-screen developments (/gm world): a fact each, plus optional follow-ups.

A development is something that happened, recorded as a fact. It may also set
something in motion: a consequence with a real trigger, and/or a threat clock.
The tick is all-or-nothing, warns past an advisory cap, and rolls back whole.
"""

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from lib.world_tick import WorldTick, WorldTickError

CAMPAIGN = "tithonus"


def _load(world, name):
    p = Path(world) / "campaigns" / CAMPAIGN / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _active(world):
    return _load(world, "consequences.json").get("active", [])


def _fact_texts(world):
    return [f["fact"] for f in _load(world, "facts.json") if isinstance(f, dict)]


DEVS = [
    {"fact": "Meridian has posted foreclosure notices across Level 40."},
    {"fact": "Dekker has hired a tracker who hunts the grey sleeve.",
     "consequence": {"text": "The tracker finds Fearghas",
                     "triggers": [{"type": "on_location", "match": "The Mirror Arrays"}]},
     "clock": {"name": "Tracker", "text": "The tracker closes in", "segments": 3, "on": "event",
               "consequence": "The tracker finds Fearghas"}},
    {"fact": "Auntie Ro kept her stall shut for a day."},
]


def test_every_development_becomes_a_fact(tithonus):
    applied = WorldTick(tithonus).apply(DEVS)
    assert [a["text"] for a in applied] == [d["fact"] for d in DEVS]
    assert set(_fact_texts(tithonus)) >= {d["fact"] for d in DEVS}
    assert all(a["fact"].startswith("f") for a in applied)


def test_follow_ups_are_set_up(tithonus):
    applied = WorldTick(tithonus).apply(DEVS)
    tracker = applied[1]
    con = next(c for c in _active(tithonus) if c["id"] == tracker["consequence"])
    assert con["triggers"] == [{"type": "on_location", "match": "location:The Mirror Arrays"}]
    assert tracker["clock"] == "Tracker"
    assert "Tracker" in _load(tithonus, "threat-clocks.json")
    assert "consequence" not in applied[0] and "clock" not in applied[0]


def test_a_consequence_without_triggers_is_refused_and_nothing_kept(tithonus):
    before_facts = _fact_texts(tithonus)
    before_active = len(_active(tithonus))
    bad = DEVS[:1] + [{"fact": "x", "consequence": {"text": "something, sometime"}}]
    with pytest.raises(WorldTickError, match="needs \"triggers\""):
        WorldTick(tithonus).apply(bad)
    assert _fact_texts(tithonus) == before_facts
    assert len(_active(tithonus)) == before_active


def test_a_development_without_a_fact_is_refused(tithonus):
    with pytest.raises(WorldTickError, match="needs a \"fact\""):
        WorldTick(tithonus).apply([{"consequence": {"text": "x", "triggers": []}}])


def test_a_field_there_is_not_is_refused(tithonus):
    before = _fact_texts(tithonus)
    with pytest.raises(WorldTickError, match="unknown field.s. where, who .it has fact, holders, about"):
        WorldTick(tithonus).apply([{"fact": "It rained.", "who": ["street"], "where": "here"}])
    assert _fact_texts(tithonus) == before


def test_a_refused_trigger_undoes_the_whole_tick(tithonus):
    """Validation passes, but add_consequence refuses the trigger: earlier parts are undone."""
    before_facts = _fact_texts(tithonus)
    bad = DEVS[:2] + [{"fact": "y", "consequence": {
        "text": "z", "triggers": [{"type": "on_time", "match": "2189-10-27"}]}}]
    with pytest.raises(WorldTickError):
        WorldTick(tithonus).apply(bad)
    assert _fact_texts(tithonus) == before_facts
    assert "Tracker" not in _load(tithonus, "threat-clocks.json")


def test_cap_is_advisory(tithonus):
    devs = [{"fact": f"development {i}"} for i in range(5)]
    wt = WorldTick(tithonus)
    applied = wt.apply(devs, cap=3)
    assert len(applied) == 5
    assert [a["text"] for a in wt.last_overflow] == ["development 3", "development 4"]


def test_rollback_removes_facts_consequences_and_clocks(tithonus):
    before_facts = _fact_texts(tithonus)
    before_active = len(_active(tithonus))
    wt = WorldTick(tithonus)
    wt.apply(DEVS)
    assert wt.history()
    assert wt.rollback_last() is True
    assert _fact_texts(tithonus) == before_facts
    assert len(_active(tithonus)) == before_active
    assert "Tracker" not in _load(tithonus, "threat-clocks.json")


def test_rollback_without_a_tick_is_safe(tithonus):
    assert WorldTick(tithonus).rollback_last() is False


def test_the_check_leaves_out_the_ticks_own_consequences(tithonus):
    wt = WorldTick(tithonus)
    applied = wt.apply([{"fact": "someone talks to the warden", "consequence": {
        "text": "own", "triggers": [{"type": "on_fact", "match": "someone talks to the warden"}]}}])
    assert not any(applied[0]["consequence"][:4] in line for line in wt.check(applied))


def _cli(world, *args):
    root = Path(__file__).resolve().parent.parent
    return subprocess.run(["bash", str(root / "tools" / "gm-session.sh"), *args], capture_output=True,
                          text=True, env=dict(os.environ, GM_WORLD_STATE_BASE=str(world)))


def test_cli_apply_log_and_rollback(tithonus):
    r = _cli(tithonus, "world-tick", json.dumps([{"fact": "a rumor spreads"}]))
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[0].startswith("[SUCCESS] Applied f")
    first, text = _cli(tithonus, "world-tick-log").stdout.splitlines()[-2:]
    assert re.search(r": f\d+$", first) and text == "  a rumor spreads"
    r = _cli(tithonus, "world-tick-rollback")
    assert r.stdout == "[SUCCESS] Rolled back the last world tick\n"


def test_cli_says_what_it_made_in_one_line(tithonus):
    r = _cli(tithonus, "world-tick", json.dumps([{"fact": f"Development number {n}."} for n in range(1, 5)]))
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    assert lines[0].startswith("[SUCCESS] Applied f") and lines[0].count("; ") == 3
    assert lines[1].startswith("[NOTE] More than the cap of 3: f") and lines[1].endswith(" too")


def test_cli_refusal_says_nothing_was_kept(tithonus):
    r = _cli(tithonus, "world-tick", json.dumps([{"consequence": {"text": "x"}}]))
    assert r.returncode == 1
    assert "Nothing from this tick was kept" in r.stderr
