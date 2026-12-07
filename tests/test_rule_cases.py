"""A world rule's cases (lib/world_rules.py): situations from the world and how the rule
is judged in them. Written with the player when the rule is made, shown under its When,
kept when the rule is defined again."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib import world_rules as wr
from lib.json_ops import JsonOperations

ROOT = Path(__file__).resolve().parent.parent
CAMPAIGN = "dungeon-crawler-carl"
CASES = [{"case": "Noor reseals one cracked gland", "then": "no change: a symptom"},
         {"case": "A crew replaces the valve bank feeding the Crown's doors", "then": "+1"}]
SEALS = {"name": "Seals", "block": "counter", "held_by": "world", "range": [0, 5], "start": 3,
         "summary": "The station's doors, hatches, valves and hull.",
         "when": "+1 for a real repair, -1 for a hiccup.", "cases": CASES,
         "results": [{"from": 0, "to": 3, "text": "Sticky: doors seal on their own."},
                     {"from": 4, "text": "Sound."}]}
PLAY = {"case": "Noor cut the line to the pavilion", "then": "no change",
        "status": "improvised", "game_time": "2189-06-15T15:20"}
BANNED = {"case": "Noor tapes a hatch shut", "then": "+1", "status": "banned"}


def _ops(dcc_world):
    return JsonOperations(str(Path(dcc_world) / "campaigns" / CAMPAIGN))


def _without_cases(rule):
    return {k: v for k, v in rule.items() if k != "cases"}


def test_cases_are_tidied_and_shown_under_the_when(dcc_world):
    ops = _ops(dcc_world)
    wr.define(ops, [{**SEALS, "cases": [{"case": "  Noor reseals one   cracked gland ",
                                         "then": "no change: a symptom"}, CASES[1]]}])
    rule = wr.find_rule(ops, "Seals")
    assert rule["cases"] == CASES                    # the player's: no status written
    lines = wr.rule_lines(ops, rule)
    when = lines.index("  When: +1 for a real repair, -1 for a hiccup.")
    assert lines[when + 1:when + 3] == [
        "  Case: Noor reseals one cracked gland → no change: a symptom",
        "  Case: A crew replaces the valve bank feeding the Crown's doors → +1"]
    assert "  Now, the world: 3 (from 0 to 3: Sticky: doors seal on their own.)" in lines


@pytest.mark.parametrize("cases, why", [
    ("one gland", "must be a list"),
    ([{"case": "One gland"}], 'case 1 needs "case"'),
    ([{"case": "One gland", "then": "no change", "who": "me"}], "unknown field 'who' in case 1"),
    ([{"case": "One gland", "then": "no change", "status": "maybe"}], "'status' is one of"),
])
def test_a_wrong_case_is_refused(dcc_world, cases, why):
    with pytest.raises(wr.RulesError, match=why):
        wr.define(_ops(dcc_world), [{**SEALS, "cases": cases}])


def test_defined_again_a_rule_keeps_its_cases_from_play(dcc_world):
    """Left out, every case stays; given, they replace the player's, and the GM's from
    play and the banned ones stay."""
    ops = _ops(dcc_world)
    wr.define(ops, [{**SEALS, "cases": CASES + [PLAY, BANNED]}])
    wr.define(ops, [{**_without_cases(SEALS), "when": "Repairs and hiccups."}])
    assert wr.find_rule(ops, "Seals")["cases"] == CASES + [PLAY, BANNED]
    wr.define(ops, [{**SEALS, "cases": [CASES[1]]}])
    rule = wr.find_rule(ops, "Seals")
    assert rule["cases"] == [CASES[1], PLAY, BANNED]
    assert wr.case_lines(rule)[1:] == [
        "  Case from play (2189-06-15): Noor cut the line to the pavilion → no change",
        "  Banned (never judge so): Noor tapes a hatch shut → +1"]


def test_a_rule_defined_without_cases_is_a_check(dcc_world):
    standing = {"name": "Standing", "block": "counter", "held_by": "faction", "range": [-5, 5],
                "summary": "How a faction regards the character.", "when": "Help or harm."}
    r = subprocess.run(["bash", str(ROOT / "tools" / "gm-rule.sh"), "define"],
                       input=json.dumps([_without_cases(SEALS), standing]), capture_output=True,
                       text=True, env=dict(os.environ, GM_WORLD_STATE_BASE=dcc_world))
    assert r.returncode == 0, r.stderr
    checks = [line for line in r.stdout.splitlines() if line.startswith("[CHECK]")]
    assert len(checks) == 1 and checks[0].startswith("[CHECK] Seals has no cases")   # not Standing
