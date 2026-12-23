"""The world's own rules in play: the brief shows them where they stand,
the cards show a person's or a place's values, `gm-player.sh show` the character's (the
header's: test_header.py)."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib import world_rules as wr
from lib.json_ops import JsonOperations
from lib.session_manager import SessionManager

ROOT = Path(__file__).resolve().parent.parent
LONG = ("Lost time: under stress or asleep, something else drives the body for minutes; "
        "narrate only what the character finds when they come back, " * 4).strip()
RULES = [
    {"name": "Bleed", "block": "counter", "held_by": "player", "range": [0, 6],
     "summary": "How much of other people's work has leaked into your head.",
     "when": "After every Lease roll.", "notes": "A dry night lowers it by 1.",
     "results": [{"from": 2, "text": "Intrusions."}, {"from": 4, "text": LONG}]},
    {"name": "Patience", "block": "counter", "held_by": "faction", "known": False,
     "range": [0, 5], "start": 5, "summary": "What a faction will still put up with.",
     "when": "-1 for each slight.", "results": [{"from": 0, "to": 1, "text": "Warnings."}]},
    {"name": "Heat", "block": "counter", "held_by": ["location", "npc"], "range": [0, 10],
     "summary": "Attention from the law.", "when": "+2 for a fight there.",
     "results": [{"from": 3, "text": "Patrols pass by more often."}]},
    {"name": "Sea level", "block": "counter", "held_by": "world", "range": [0, 10],
     "start": 2, "summary": "How far the sea has risen.", "when": "Storms.", "results": []},
]


@pytest.fixture
def ops(dcc_world):
    ops = JsonOperations(str(Path(dcc_world) / "campaigns" / "dungeon-crawler-carl"))
    wr.define(ops, RULES)
    wr.set_plain(ops, ["Credits are gold pieces."])
    return ops


def _brief(dcc_world) -> str:
    return SessionManager(dcc_world).get_full_context()


def _rules_section(brief: str) -> str:
    rest = brief.split("--- YOUR WORLD'S RULES (follow exactly) ---", 1)[1]
    return rest.split("\n--- ", 1)[0]


def test_the_brief_shows_the_rules_once(dcc_world, ops):
    wr.change(ops, "Bleed", by=4)
    wr.change(ops, "Patience", "faction:crawlers", by=-4)
    wr.change(ops, "Heat", "Carl", by=3)
    brief = _brief(dcc_world)
    assert brief.count("YOUR WORLD'S RULES") == 1 and "SIGNATURE SYSTEMS" not in brief
    section = _rules_section(brief)
    assert section.startswith("\n- Credits are gold pieces.\nBleed (counter 0–6, held by the player)")
    assert LONG in section                                            # never cut
    assert "Notes: A dry night lowers it by 1." in section
    assert 'Command: gm-rule.sh change "Bleed" +N|-N' in section
    assert f"Now, Tandy: 4 (from 2: Intrusions.; from 4: {LONG})" in section   # what it means now
    assert "Now, The Crawlers: 1 (from 0 to 1: Warnings.) " + wr.HIDDEN in section
    assert "Now, the world" not in section                  # 2 does nothing: no line (has_effect)
    assert "Carl" not in section                                       # people: on their cards
    assert 'values of people and places are on their cards (all: gm-rule.sh show "Heat")' in section


AIR = {"name": "Air", "block": "counter", "held_by": "world", "range": [0, 5], "start": 4,
       "summary": "The station's air.", "when": "A repair or a fire.",
       "results": [{"from": 4, "text": "Sound."}, {"from": 0, "to": 3, "text": "Stale."},
                   {"from": 0, "to": 2, "text": "Thin."}, {"from": 0, "to": 1, "text": "Choking."},
                   {"from": 0, "to": 0, "text": "Failing."}]}


def test_of_a_counters_results_the_brief_shows_what_is_on_and_what_is_next(dcc_world, ops):
    """What is on stands with the value; then the next result each way, and the command
    that shows the rest (gm-rule.sh show has them all)."""
    wr.define(ops, [AIR])
    air = _rules_section(_brief(dcc_world)).split("\nAir (", 1)[1]
    assert "\n  Next, from 0 to 3: Stale.\n  + 3 more: gm-rule.sh show \"Air\"\n  Command:" in air
    assert "Now, the world: 4 (from 4: Sound.)" in air and air.count("Sound.") == 1
    assert "Thin." not in air
    wr.change(ops, "Air", to=1)
    air = _rules_section(_brief(dcc_world)).split("\nAir (", 1)[1]
    assert "\n  Next, from 4: Sound.\n  Next, at 0: Failing.\n  Command:" in air    # all shown
    assert "(from 0 to 3: Stale.; from 0 to 2: Thin.; from 0 to 1: Choking.)" in air
    assert "\n  from 0 to 2: Thin.\n" in "\n".join(wr.rule_lines(ops, wr.find_rule(ops, "Air")))


def test_what_is_next_is_worked_out_for_every_holder(dcc_world, ops):
    """A faction, a person or a place that has no value yet begins at the start; a result
    that is on for someone shown isn't said twice."""
    assert "\n  Next, from 3: Patrols pass by more often.\n" in _rules_section(_brief(dcc_world))
    assert "\n  Next, from 0 to 1: Warnings.\n" in _rules_section(_brief(dcc_world))
    wr.change(ops, "Patience", "faction:crawlers", by=-4)
    section = _rules_section(_brief(dcc_world))
    assert "Now, The Crawlers: 1 (from 0 to 1: Warnings.)" in section
    assert section.count("Warnings.") == 1


def test_a_result_that_stays_on_says_when_it_goes_off(dcc_world, ops):
    wr.define(ops, [{"name": "Panic", "block": "counter", "held_by": "player", "range": [0, 10],
                     "summary": "Fear.", "when": "A fright.",
                     "results": [{"from": 6, "off_at": 2, "text": "Panicking."}]}])
    assert "Next, from 6 (off only at 2): Panicking." in _rules_section(_brief(dcc_world))
    wr.change(ops, "Panic", to=6)
    wr.change(ops, "Panic", to=4)
    assert "Now, Tandy: 4 (from 6, off only at 2: Panicking.)" in _rules_section(_brief(dcc_world))


def test_the_cards_show_a_holders_values(dcc_world, ops):
    from lib.cards import Cards
    wr.change(ops, "Heat", "Carl", by=4)
    wr.change(ops, "Heat", "Bone Garden", by=1)
    cards = Cards(ops)
    person = "\n".join(cards.npc_card("Carl"))
    assert "  rule: Heat 4 (counter 0–10): from 3: Patrols pass by more often." in person
    place = "\n".join(cards.location_card("Bone Garden"))
    assert "Rule here: Heat 1 (counter 0–10): no result" in place
    assert "rule:" not in "\n".join(cards.npc_card("Mordecai"))       # no value, no line


def test_the_player_summary(dcc_world, ops):
    wr.change(ops, "Bleed", by=3)
    env = dict(os.environ, GM_WORLD_STATE_BASE=dcc_world)
    shown = subprocess.run(["bash", str(ROOT / "tools" / "gm-player.sh"), "show"],
                           capture_output=True, text=True, env=env)
    assert "| Bleed 3/6" in shown.stdout, shown.stdout + shown.stderr
    assert "vital" not in subprocess.run(["bash", str(ROOT / "tools" / "gm-player.sh")],
                                         capture_output=True, text=True, env=env).stdout


def test_every_example_in_the_skill_is_a_rule_define_accepts(dcc_world):
    """The gm-rules skill teaches by example: each full rule in it must be accepted,
    so the skill and the code can't drift apart. Rules the examples only name (an
    effect's target, a roll's add) get a stand-in counter."""
    import re
    text = (ROOT / ".claude" / "skills" / "gm-rules" / "SKILL.md").read_text()
    examples = [json.loads(b) for b in re.findall(r"```json\n(\{.*?\})\n```", text, re.S)]
    # "Every rule" shows only the shared fields of Bleed; the counter's Bleed, later, is whole
    examples = list({e["name"]: e for e in examples if "block" in e}.values())
    assert len(examples) >= 10
    named = {e["name"] for e in examples}
    wanted = {e.get("add") for e in examples if e.get("add")}
    for e in examples:
        results = e.get("results") or []
        outcomes = (list(results.values()) if isinstance(results, dict) else list(results))
        outcomes += list((e.get("states") or {}).values()) + list(e.get("regions") or [])
        for outcome in outcomes:
            for effect in (outcome.get("effects") or []) + (outcome.get("when_off") or []):
                wanted |= {effect.get("change"), effect.get("rate_of")} - {None}
    stand_ins = [{"name": n, "block": "counter", "range": [-3, 10], "start": 0,
                  "held_by": ["player", "npc", "faction", "location", "world"],
                  "rate": {"by": 1, "every": "1d"}, "summary": "A stand-in.", "when": "Never."}
                 for n in sorted(wanted - named, key=str.lower)
                 if n.lower() not in {x.lower() for x in named}]
    ops = JsonOperations(str(Path(dcc_world) / "campaigns" / "dungeon-crawler-carl"))
    done = wr.define(ops, stand_ins + examples)
    assert len(done) == len(stand_ins) + len(examples)


def test_an_error_from_any_block_is_a_clean_error_line(dcc_world):
    """gm-rule.sh runs world_rules.py as a script, and the block modules raise the same
    RulesError (rule_errors.py): every refusal is one [ERROR] line, never a traceback,
    for every block."""
    blocks = [
        {"name": "The Job", "block": "bag", "held_by": "world", "summary": "s.", "when": "w.",
         "tokens": {"clean": 1}, "results": {"clean": {"text": "x"}}},
        {"name": "Alert", "block": "states", "held_by": "world", "summary": "s.", "when": "w.",
         "start": "asleep", "states": {"asleep": {"text": "x"}, "awake": {"text": "y"}}},
        {"name": "Downtime", "block": "budget", "held_by": "world", "summary": "s.", "when": "w.",
         "amount": 2, "parts": {"rest": {"text": "x"}}},
        {"name": "Price", "block": "roll", "held_by": "world", "summary": "s.", "when": "w.",
         "dice": "1d6", "results": [{"text": "x"}]},
        {"name": "Mood", "block": "plane", "held_by": "world", "summary": "s.", "when": "w.",
         "axes": {"Up": [0, 3], "Warm": [0, 3]}, "regions": [{"name": "Fine", "where": "Up >= 0", "text": "x"}]},
    ]
    ops = JsonOperations(str(Path(dcc_world) / "campaigns" / "dungeon-crawler-carl"))
    wr.define(ops, blocks)
    env = dict(os.environ, GM_WORLD_STATE_BASE=dcc_world)
    for words in (["take", "The Job", "clean", "5"], ["move", "Alert", "world", "awake"],
                  ["split", "Downtime", "rest=1"], ["roll", "Price", "--with", "luck"],
                  ["change", "Mood", "+1"], ["change", "Price", "+1"]):
        out = subprocess.run(["bash", str(ROOT / "tools" / "gm-rule.sh"), *words],
                             capture_output=True, text=True, env=env)
        assert out.returncode == 1 and out.stderr.startswith("[ERROR] "), (words, out.stderr)
        assert "Traceback" not in out.stderr, words
