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
from lib.session_manager import SessionManager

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


def test_of_the_cases_from_play_the_brief_shows_the_newest_three(dcc_world):
    """The player's cases and the banned ones are all there; of the GM's own the newest
    three, and the command that shows the rest."""
    ops = _ops(dcc_world)
    wr.define(ops, [{**SEALS, "cases": CASES + [BANNED]}])
    for n in range(1, 4):
        wr.add_case(ops, "Seals", f"Repair {n}", "+1")
    brief = SessionManager(dcc_world).get_full_context()
    assert all(c["case"] in brief for c in CASES + [BANNED])
    assert "Repair 1 → +1" in brief and "more from play" not in brief
    for n in range(4, 6):
        wr.add_case(ops, "Seals", f"Repair {n}", "+1")
    brief = SessionManager(dcc_world).get_full_context()
    assert [n for n in range(1, 6) if f"Repair {n} → +1" in brief] == [3, 4, 5]
    assert '\n  + 2 more from play: gm-rule.sh cases "Seals"\n' in brief
    assert all(c["case"] in brief for c in CASES + [BANNED])
    shown = "\n".join(wr.rule_lines(ops, wr.find_rule(ops, "Seals")))
    assert "Repair 1 → +1" in shown and "more from play" not in shown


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


def _run(world, *words, given=None, embedder="off"):
    return subprocess.run(["bash", str(ROOT / "tools" / "gm-rule.sh"), *words], input=given,
                          capture_output=True, text=True,
                          env=dict(os.environ, GM_WORLD_STATE_BASE=world, GM_EMBEDDER=embedder))


def test_a_case_from_play_and_the_players_word_on_it(dcc_world):
    """A judgment in play is kept as a case from play; the player's word makes it the
    rule's own, bans it or removes it."""
    ops = _ops(dcc_world)
    wr.define(ops, [SEALS])
    r = _run(dcc_world, "case", "Seals", "Noor cuts the old line to the pavilion door",
             "no change: one branch of three")
    assert r.returncode == 0 and r.stdout == "[SUCCESS] Seals: case 3 from play\n", r.stderr
    case = wr.find_rule(ops, "Seals")["cases"][2]
    assert case["status"] == "improvised" and case["then"] == "no change: one branch of three"
    again = _run(dcc_world, "case", "Seals", "noor cuts the old line to the pavilion door", "+1")
    assert again.returncode == 1 and "has this case already (3)" in again.stderr
    listed = _run(dcc_world, "cases").stdout
    assert listed.startswith("Seals:\n  1. Case: Noor reseals one cracked gland → no change")
    assert "  3. Case from play" in listed
    assert _run(dcc_world, "case", "Seals", "3", "--confirm").returncode == 0
    assert _run(dcc_world, "case", "Seals", "1", "--ban").returncode == 0
    assert _run(dcc_world, "case", "Seals", "2", "--remove").returncode == 0
    cases = wr.find_rule(ops, "Seals")["cases"]
    assert [c.get("status", "canon") for c in cases] == ["banned", "canon"]
    assert [c["case"] for c in cases] == [CASES[0]["case"], "Noor cuts the old line to the pavilion door"]
    wrong = _run(dcc_world, "case", "Seals", "7", "--ban")
    assert wrong.returncode == 1 and "Seals has 2 case(s)" in wrong.stderr


def test_a_change_for_what_happened_is_a_case_from_play(dcc_world):
    """--for keeps what happened, with the change, as a case of the rule (and for whom,
    when others hold the rule too); rules.log gives it as the cause. A set is a
    correction: no case."""
    ops = _ops(dcc_world)
    grudge = {"name": "Grudge", "block": "counter", "held_by": "faction", "range": [0, 5],
              "summary": "What a faction holds against the character.", "when": "Slights."}
    wr.define(ops, [SEALS, grudge])
    r = _run(dcc_world, "change", "Seals", "+1", "--for", "A crew replaces the valve bank under the Orrery")
    assert r.returncode == 0, r.stderr
    assert "[NOTE] Seals: case 3 from play: A crew replaces the valve bank under the Orrery → +1" in r.stdout
    assert wr.find_rule(ops, "Seals")["cases"][2]["then"] == "+1"
    log = (Path(dcc_world) / "campaigns" / CAMPAIGN / "rules.log").read_text(encoding="utf-8")
    assert "by command: A crew replaces the valve bank under the Orrery" in log
    r = _run(dcc_world, "change", "Grudge", "The Crawlers", "+2", "--for", "Tandy burns their banner")
    assert "→ +2 for The Crawlers" in r.stdout, r.stdout + r.stderr
    wrong = _run(dcc_world, "set", "Seals", "2", "--for", "a mistake")
    assert wrong.returncode == 1 and "a set is a correction" in wrong.stderr
    curfew = {"name": "Curfew", "block": "states", "held_by": "world", "start": "off",
              "summary": "Whether the streets are shut at night.", "when": "An order.",
              "states": {"off": {"text": "Streets open.", "moves": {"on": "an order"}},
                         "on": {"text": "Streets shut.", "moves": {"off": "an order"}}}}
    wr.define(ops, [curfew])
    r = _run(dcc_world, "move", "Curfew", "on", "--for", "Riots in the Keel")
    assert "[NOTE] Curfew: case 1 from play: Riots in the Keel → on" in r.stdout, r.stdout + r.stderr


def test_the_cases_closest_to_what_happened(dcc_world):
    """cases --like ranks every rule's cases by meaning; without semantic recall it is
    refused."""
    wr.define(_ops(dcc_world), [SEALS])
    r = _run(dcc_world, "cases", "--like", "Noor reseals a cracked gland in the chase",
             embedder="fake")
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    assert lines[0].startswith("Cases ranked by meaning, best first")
    assert lines[1].endswith("Seals 1. Case: Noor reseals one cracked gland → no change: a symptom")
    off = _run(dcc_world, "cases", "--like", "a gland")
    assert off.returncode == 1 and "[ERROR]" in off.stderr
    from lib.embedding_store import texts
    assert texts(Path(dcc_world) / "campaigns" / CAMPAIGN)["case:Seals:2"] == CASES[1]["case"]


def test_a_new_fact_that_reads_like_a_case_names_it(dcc_world, monkeypatch, capsys):
    """Recall compares a new fact with the cases written for each rule (what happens in
    them) and names the closest from CASE_NOTE, with how it is judged and the command;
    the log keeps the best score, for tuning."""
    from lib.note_manager import NoteManager
    monkeypatch.setenv("GM_EMBEDDER", "fake")
    wr.define(_ops(dcc_world), [SEALS])
    capsys.readouterr()
    notes = NoteManager(dcc_world)
    fid = notes.add_fact("A crew replaces the valve bank feeding the Crown's doors tonight.",
                         holders=["player"], nowhere=True)
    printed = capsys.readouterr().out
    assert f"[CHECK] {fid} reads like a case of Seals (" in printed
    assert "Case: A crew replaces the valve bank feeding the Crown's doors → +1" in printed
    assert ('  If it changes Seals: bash tools/gm-rule.sh change "Seals" +N|-N '
            '--for "<what happened>"') in printed
    log = (Path(dcc_world) / "campaigns" / CAMPAIGN / "recall-check.log").read_text(encoding="utf-8")
    assert f"{fid} case Seals:2 " in log
    notes.add_fact("Rain fell on the quiet market.", holders=["player"], nowhere=True)
    assert "reads like a case" not in capsys.readouterr().out


def test_a_case_from_play_is_not_named_after_a_fact(dcc_world, monkeypatch, capsys):
    """A case kept from play is one of the story's own events, and whatever happens around
    the same people and places reads like it: a new fact is compared only with the cases
    written for a rule, also once the player has confirmed the one from play. A question
    still finds it."""
    from lib.note_manager import NoteManager
    monkeypatch.setenv("GM_EMBEDDER", "fake")
    ops = _ops(dcc_world)
    wr.define(ops, [{**SEALS, "cases": CASES + [PLAY]}])
    notes = NoteManager(dcc_world)
    for status in ("improvised", "canon"):
        if status == "canon":
            wr.set_case_status(ops, "Seals", 3, status)
        assert wr.find_rule(ops, "Seals")["cases"][2].get("status", "canon") == status
        capsys.readouterr()
        notes.add_fact(f"Noor cut the line to the pavilion ({status}).", holders=["player"],
                       nowhere=True)
        assert "reads like a case" not in capsys.readouterr().out
    log = (Path(dcc_world) / "campaigns" / CAMPAIGN / "recall-check.log").read_text(encoding="utf-8")
    assert " case Seals:3 " not in log
    asked = _run(dcc_world, "cases", "--like", "Noor cut the line to the pavilion", embedder="fake")
    assert "Seals 3. Case: Noor cut the line to the pavilion → no change" in asked.stdout, asked.stderr
