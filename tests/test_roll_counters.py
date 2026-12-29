"""What a roll moves by itself (lib/roll_counters.py): a contest over several rolls, and what a try takes."""

import json

import pytest

import world_rules as wr
from consequence_manager import ConsequenceManager
from json_ops import JsonOperations
from skill_contest import build_parser, run_contest
from tests.campaign_helpers import refused
from tests.test_skill_contest import (  # noqa: F401  (the fixture)
    ScriptedDice,
    _log_blocks,
    campaign,
)

FLEE = ("--active", "Fearghas", "Acrobatics", "AGI", "AGI", "ITU", "--reactive-dc", "24", "the roofs", "--part-of", "Roof chase")
ENDS = ("--won", "over the canal and gone", "--lost", "cornered on the last roof")
MANA = {"name": "Mana", "block": "counter", "held_by": ["player", "npc"], "range": [0, 10], "start": 5,
        "summary": "What the gift still has to give.", "when": "Every spell takes some.",
        "results": [{"from": 0, "to": 0, "text": "Burned out."}]}
CORRUPTION = {"name": "Corruption", "block": "counter", "held_by": "player", "range": [0, 3], "start": 2,
              "summary": "What the gift does to whoever uses it.", "when": "+1 for a forbidden spell.",
              "results": [{"from": 3, "text": "It looks back."}]}
AIR = {"name": "Air", "block": "counter", "held_by": "world", "range": [0, 5], "start": 5,
       "summary": "What there is to breathe.", "when": "Exertion takes it."}


@pytest.fixture
def ops(campaign):  # noqa: F811
    path = campaign / "character.json"
    sheet = json.loads(path.read_text())
    sheet["stats"]["skills"] |= {"Acrobatics": 4, "Awareness": 0}
    path.write_text(json.dumps(sheet))
    return JsonOperations(str(campaign))


def _roll(total, *words):
    """A roll in which the character's three dice, two d12 and a d10, show `total` (3 to 34). On the
    roofs, 20 is a quality of 0."""
    dice = [1, 1, 1]
    for i, sides in enumerate((12, 12, 10)):
        dice[i] += min(sides - 1, total - sum(dice))
    return run_contest(build_parser().parse_args(list(words)), ScriptedDice(*dice))


def _running(ops):
    return {r["name"]: wr.entry(ops, r, "world")["value"] for r in wr.own_rules(ops) if r.get("contest")}


# ---------- a contest over several rolls ----------

def test_the_qualities_add_up_until_one_side_is_far_enough_ahead(ops, campaign):  # noqa: F811
    assert _roll(26, *FLEE, *ENDS)["lines"] == ["[NOTE] Roof chase: +0 → +6, not decided yet (won at +10, lost at -10)"]
    assert _roll(11, *FLEE)["lines"] == ["[NOTE] Roof chase: +6 → -3, not decided yet (won at +10, lost at -10)"]
    assert _running(ops) == {"Roof chase": -3}
    assert _roll(33, *FLEE)["lines"] == ["[DO] Roof chase is won: over the canal and gone"]
    assert _running(ops) == {} and "Roof chase" not in str(wr.load_state(ops))
    assert _log_blocks(campaign)[-1]["part_of"] == {"name": "Roof chase", "before": -3, "after": 10, "over": "won"}


def test_the_first_roll_never_decides_it(ops):
    assert _roll(5, *FLEE, *ENDS)["lines"] == ["[NOTE] Roof chase: +0 → -9, not decided yet (won at +10, lost at -10)"]
    assert _roll(19, *FLEE)["lines"] == ["[NOTE] Roof chase: -9 → -9, not decided yet (won at +10, lost at -10)"]    # luck: -1
    assert _roll(15, *FLEE)["lines"] == ["[DO] Roof chase is lost: cornered on the last roof"]
    assert _roll(34, *FLEE, *ENDS)["lines"] == ["[NOTE] Roof chase: +0 → +9, not decided yet (won at +10, lost at -10)"]
    assert _roll(21, *FLEE)["lines"] == ["[DO] Roof chase is won: over the canal and gone"]


def test_it_is_counted_from_the_characters_side(ops):
    hunted = ("--reactive", "Fearghas", "Awareness", "AGI", "AGI", "ITU", "--part-of", "Hunt")
    _roll(26, "--active-dc", "20", "the hounds", *hunted, "--won", "they lose the scent", "--lost", "they have him")
    assert _running(ops) == {"Hunt": 6}                            # the hounds failed by 6
    npcs = ops.load_json("npcs.json")
    npcs["Dekker"]["status"] = {"party_member": True}
    ops.save_json("npcs.json", npcs)
    run_contest(build_parser().parse_args(["--active-dc", "12", "the hounds", "--reactive", "Dekker", "Evasion", "AGI", "ITU",
                                           "NRV", "--part-of", "Hunt"]), ScriptedDice(4, 4, 6))
    assert _running(ops) == {"Hunt": 9}                            # a companion's roll counts for them: 15 against 12


def test_luck_holds_the_character_up_at_the_end_and_not_at_a_single_lost_roll(ops):
    def luck():
        return ops.load_json("character.json")["stats"]["luck"]["current"]
    first = _roll(19, *FLEE, *ENDS)
    assert (first["quality"], first["lucky"], luck()) == (-1, False, 3)
    last = _roll(11, *FLEE)                                        # -1 and -9: lost by a single point
    assert (last["quality"], last["lucky"], luck()) == (-8, True, 2)
    assert _running(ops) == {"Roof chase": -9}


def test_what_waits_for_a_value_happens_on_the_way_or_goes_with_the_contest(ops, campaign):  # noqa: F811
    _roll(18, *FLEE, *ENDS)
    waiting = ConsequenceManager()
    drone = waiting.add_consequence("A drone comes over the roofs", trigger_type="on_rule", match="Roof chase:-5")
    bridge = waiting.add_consequence("The bridge goes up", trigger_type="on_rule", match="Roof chase:5")
    assert drone in _roll(14, *FLEE)["lines"][1]                   # -2 and -6
    _roll(5, *FLEE)
    left = json.loads((campaign / "consequences.json").read_text())
    assert [c["id"] for c in left["active"]] == [drone] and [c["id"] for c in left["removed"]] == [bridge]


def test_a_contest_begins_with_both_ends_and_has_a_name_of_its_own(ops, campaign):  # noqa: F811
    wr.define(ops, [AIR])
    from_dekker = (*FLEE[:6], "--reactive", "Dekker", "Evasion", "AGI", "ITU", "NRV", *FLEE[9:])
    assert "--won" in refused(_roll, 20, *FLEE) and "--lost" in refused(_roll, 20, *from_dekker, "--won", "gone")
    assert "one of the world's rules" in refused(_roll, 20, *FLEE[:-1], "Air", *ENDS)
    assert "--part-of" in refused(_roll, 20, *FLEE[:-2], *ENDS)
    assert not (campaign / "skill-contest.log").exists() and _running(ops) == {}
    assert "5 at least, not 4" in refused(_roll, 20, *FLEE, *ENDS, "--threshold", "4")
    assert "--part-of" in refused(_roll, 20, *FLEE[:-2], "--threshold", "20")
    _roll(22, *FLEE, *ENDS)
    assert "running already" in refused(_roll, 20, *FLEE, *ENDS) and "settled" in refused(_roll, 20, *FLEE, "--threshold", "20")
    assert '"Roof chase"' in refused(_roll, 20, *FLEE[:-1], "Rof chase")      # a slip names the one that runs


def test_one_can_be_longer(ops):
    assert _roll(34, *FLEE, *ENDS, "--threshold", "20")["lines"] == [
        "[NOTE] Roof chase: +0 → +14, not decided yet (won at +20, lost at -20)"]
    assert _running(ops) == {"Roof chase": 14}
    assert _roll(26, *FLEE)["lines"] == ["[DO] Roof chase is won: over the canal and gone"]


def test_against_a_thing_what_is_done_stays_done(ops, campaign):  # noqa: F811
    """Without --lost: a hole into a vault. A lost roll brings nothing forward, and luck helps as in any roll."""
    drill = (*FLEE[:-1], "The vault")
    assert _roll(27, *drill, "--won", "a hole for an arm", "--threshold", "15")["lines"] == ["[NOTE] The vault: 0 → 7 of 15, not done yet"]
    assert "7 of 15 (a hole for an arm), and what is done stays done" in wr.brief_lines(ops)[0]
    assert _roll(5, *drill)["lines"] == ["[NOTE] The vault: still 7 of 15, not done yet"]
    near = _roll(19, *drill)
    assert (near["quality"], near["lucky"]) == (0, True)           # a single lost roll, by a hair
    assert _roll(28, *drill)["lines"] == ["[DO] The vault is done: a hole for an arm"]
    assert _running(ops) == {} and _log_blocks(campaign)[-1]["part_of"]["over"] == "won"
    assert _roll(34, *drill, "--won", "a hole for an arm")["lines"] == ["[NOTE] The vault: 0 → 9 of 10, not done yet"]   # never the first


def test_the_brief_shows_one_that_isnt_decided_yet(ops):
    _roll(26, *FLEE, *ENDS)
    assert wr.brief_lines(ops) == [
        "Roof chase, a contest over several rolls that isn't decided yet: +6. At +10 it is won (over the canal and gone), at "
        "-10 lost (cornered on the last roof). Its next roll takes --part-of \"Roof chase\" (gm-skills)"]
    assert wr.summary(ops, "world") == "Roof chase 6/10 (hidden)"             # so the reply's last line leaves it out


# ---------- what a try takes ----------

SPELL = ("--active", "Fearghas", "Awareness", "AGI", "AGI", "ITU", "--reactive-dc", "20", "a locked mind")


def test_the_price_is_gone_whatever_comes_of_the_roll(ops, campaign):  # noqa: F811
    wr.define(ops, [MANA, CORRUPTION])
    lost = _roll(5, *SPELL, "--active-cost", "Mana", "-3", "--active-cost", "corruption", "+1")
    assert lost["lines"][:2] == ["Mana (Fearghas): 5 → 2", "Corruption (Fearghas): 2 → 3"]
    assert "It looks back." in lost["lines"][2]
    assert _log_blocks(campaign)[-1]["costs"] == [{"rule": "Mana", "holder": "player", "by": -3},
                                                  {"rule": "Corruption", "holder": "player", "by": 1}]
    assert "there isn't enough" in refused(_roll, 30, *SPELL, "--active-cost", "Mana", "-3")
    assert len(_log_blocks(campaign)) == 1                         # nothing was rolled
    assert "Burned out." in str(_roll(30, *SPELL, "--active-cost", "Mana", "-2")["lines"])
    assert _roll(30, *SPELL, "--active-cost", "Corruption", "+1")["lines"]    # what grows stops at its end


def test_whoever_pays_holds_the_counter_or_the_world_does(ops):
    wr.define(ops, [MANA, CORRUPTION, AIR])
    ward = ("--active", "Fearghas", "Awareness", "AGI", "AGI", "ITU", "--reactive", "Dekker", "Evasion", "AGI", "ITU", "NRV")
    both = run_contest(build_parser().parse_args([*ward, "--active-cost", "Mana", "-1", "--reactive-cost", "Mana", "-4",
                                                  "--reactive-cost", "Air", "-1"]), ScriptedDice(*[5] * 6))
    assert both["lines"] == ["Mana (Fearghas): 5 → 4", "Mana (Dekker): 5 → 1", "Air (the world): 5 → 4"]
    assert "held by the player" in refused(_roll, 20, *ward, "--reactive-cost", "Corruption", "+1")
    assert "nobody who could pay" in refused(_roll, 20, *SPELL, "--reactive-cost", "Mana", "-1")
    assert "-3" in refused(_roll, 20, *SPELL, "--active-cost", "Mana", "3")
