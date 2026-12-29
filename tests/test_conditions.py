"""Conditions (lib/conditions.py): anybody can have one, the rolls count it, and each ends."""

import json
from datetime import datetime

import pytest

import conditions
from brief import Brief
from combat_manager import CombatManager
from conditions import ConditionError, complete, made
from json_ops import JsonOperations
from mind import mind
from session_manager import SessionManager
from sheet import ATTRIBUTES, check
from skill_contest import build_parser, run_contest
from tests.campaign_helpers import put_in_scene, refused
from tests.sheets import player
from tests.test_skill_contest import (  # noqa: F401  (the fixture)
    ScriptedDice,
    _log_blocks,
    campaign,
)
from time_manager import TimeManager, parse_duration

AWARE = ("--active", "Fearghas", "Awareness", "DFT", "AGI", "ITU", "--reactive-dc", "20", "a noise")


@pytest.fixture
def ops(campaign):  # noqa: F811
    (campaign / "campaign-overview.json").write_text(json.dumps({"game_time": "2187-10-26T22:00"}))
    return JsonOperations(str(campaign))


def _roll(dice, *words):
    return run_contest(build_parser().parse_args(list(words)), ScriptedDice(*dice))


def _have(ops, whose=None):
    return [c["name"] for c in conditions._whose(ops, whose)[3].get("conditions") or []]


# ---------- the table ----------

def test_the_ready_made_ones_are_read_from_the_skill():
    table = conditions.ready()
    assert table["exhausted"] == {"name": "Exhausted", "dis": ["ANY"], "note": "nods off wherever it is warm and quiet",
                                  "until": "they have slept"}
    assert table["dazed"] == {"name": "Dazed", "dis": ["LOG", "ITU"], "once": True}
    assert table["wired"]["adv"] == ["ITU"] and "dis" not in table["wired"]
    assert "dis" not in table["prone"] and "cover" in table["prone"]["note"]
    for c in table.values():                                       # whoever edits the table hears of a slip here
        assert (c.get("dis") or c.get("adv") or c.get("note")) and any(c.get(k) for k in conditions.ENDS), c
        assert set(c.get("dis", []) + c.get("adv", [])) <= {*ATTRIBUTES, "ANY"} and (not c.get("lasts") or parse_duration(c["lasts"]))


def test_what_is_given_takes_the_place_of_what_the_table_says():
    assert complete(made("drunk", lasts="1h"))["lasts"] == "1h" and complete(made("drunk", lasts="1h"))["dis"] == ["LOG", "AGI"]
    fear = complete(made("Drugged", dis=["nrv"], until="the antidote"))
    assert fear["dis"] == ["NRV"] and fear["until"] == "the antidote" and "lasts" not in fear
    assert complete(made("Marked", note="dogs growl at them")) == {"name": "Marked", "note": "dogs growl at them"}


# ---------- in a roll ----------

def test_every_roll_that_uses_the_attribute_counts_it(ops, campaign):  # noqa: F811
    conditions.add(ops, complete(made("Dazed", until="morning")))  # disadvantage on LOG and ITU
    conditions.add(ops, complete(made("Sure-footed", adv=["AGI"], lasts="1h")))
    roll = _roll((7, 3, 9, 8, 2), *AWARE)                          # DFT 7; AGI 3 or 9; ITU 8 or 2
    assert roll["active_total"] == 7 + 9 + 2 - 3
    assert roll["lines"] == ["[NOTE] Counted by itself: Fearghas Dazed (disadvantage on ITU, until morning); "
                             "Fearghas Sure-footed (advantage on AGI)"]
    side = _log_blocks(campaign)[-1]["active"]
    assert side["disadvantages"] == [{"attribute": "ITU", "label": "Dazed"}] and side["advantages"] == [{"attribute": "AGI", "label": "Sure-footed"}]


def test_one_on_every_roll_counts_on_the_anchor_and_none_counts_twice(ops):
    conditions.add(ops, complete(made("Exhausted")))
    assert "Exhausted (disadvantage on ITU, until they have slept)" in _roll((5, 5, 5, 5), *AWARE)["lines"][0]
    passed = _roll((5, 5, 5, 5), *AWARE, "--active-dis", "ITU", "exhausted, two nights now")     # the GM has said it already
    assert not passed["lines"]


def test_what_lasts_for_one_roll_is_gone_after_it(ops):
    conditions.add(ops, complete(made("Dazed")), "Dekker")
    away = ("--active", "Fearghas", "Awareness", "DFT", "AGI", "ITU", "--reactive", "Dekker", "Evasion", "AGI", "NRV", "NRV")
    assert not _roll((5,) * 6, *away)["lines"] and _have(ops, "Dekker") == ["Dazed"]         # nothing in it that it hampers
    hit = _roll((5,) * 7, *away[:-2], "ITU", "NRV")
    assert hit["lines"] == ["[NOTE] Counted by itself: Dekker Dazed (disadvantage on ITU, over now)"]
    assert _have(ops, "Dekker") == []


def test_one_of_several_alike_has_its_own(ops, campaign):  # noqa: F811
    fight = CombatManager(str(campaign.parent.parent))
    fight.start()
    fight.add_combatant("roach 1", sheet="cockroach")
    fight.add_combatant("roach 2", sheet="cockroach")
    conditions.add(ops, complete(made("Held")), "Roach 2")
    hunt = ("--active", "Fearghas", "Awareness", "DFT", "AGI", "ITU", "--reactive", "roach 1", "Evasion", "AGI", "AGI", "ITU")
    assert not _roll((5, 5, 5, 5, 5, 4), *hunt)["lines"]
    held = _roll((5, 5, 5, 9, 9, 2, 4), *hunt[:7], "roach 2", *hunt[8:])
    assert held["reactive_total"] == 2 + 9 + 4 + 3 and held["lines"][0].startswith("[NOTE] Counted by itself: roach 2 Held")
    assert "roach 2: ○ (Held (disadvantage on AGI; can't get away; until they break free" in "\n".join(fight.fighter_lines())
    fight.add_combatant("cockroach", sheet="cockroach")            # the only one called like its kind
    conditions.add(ops, complete(made("Held")), "cockroach")
    assert "cockroach Held" in _roll((5, 5, 5, 9, 9, 2, 4), *hunt[:7], "cockroach", *hunt[8:])["lines"][0]


# ---------- the end of it ----------

def test_time_ends_it(ops, campaign):  # noqa: F811
    conditions.add(ops, complete(made("Drunk", lasts="2h")))
    conditions.add(ops, complete(made("Drunk", lasts="2h")), "Dekker")
    conditions.add(ops, complete(made("Exhausted")))
    late = datetime(2187, 10, 27, 0, 0)
    assert [c["name"] for c in conditions.on(ops.load_json("character.json"), late)] == ["Exhausted"]     # it counts no more
    put_in_scene(campaign, "Dekker")
    clock = TimeManager(str(campaign.parent.parent))
    clock.advance(90)
    assert _have(ops) == ["Drunk", "Exhausted"]
    clock.advance(60)
    assert _have(ops) == ["Exhausted"] and _have(ops, "Dekker") == []
    assert clock.moments[-1]["healed"] == ["Drunk is over", "Dekker: Drunk is over"]


def test_a_condition_says_what_it_does_and_what_ends_it(ops):
    from types import SimpleNamespace

    def add(name, **given):
        conditions._cmd_add(ops, SimpleNamespace(**{"condition": name, "whose": None, "dis": None, "adv": None, "note": None,
                                                    "once": False, "lasts": None, "until": None, **given}))
    assert "what does it do" in refused(add, "Marked", until="dawn")
    assert "What ends" in refused(add, "Marked", dis=["NRV"])
    assert "Unknown attribute 'NERVE'" in refused(add, "Marked", dis=["NERVE"], until="dawn")
    assert "Can't read the duration" in refused(add, "Drunk", lasts="a while")
    assert _have(ops) == []
    add("drunk")
    assert conditions.on(ops.load_json("character.json"), None)[0]["ends_at"] == "2187-10-27T02:00"
    with pytest.raises(ConditionError, match='no condition "Cursed". They have: Drunk'):
        conditions.remove(ops, "Cursed")
    assert conditions.remove(ops, "DRUNK") == ("Fearghas", "Drunk") and _have(ops) == []


def test_a_new_characters_sheet_has_none_as_a_plain_word():
    assert "gm-condition.sh add" in refused(check, player("Bo", status={"conditions": ["tired"]}), "player")


# ---------- who is told ----------

def test_the_gm_reads_what_it_does_and_the_actor_how_it_feels(tithonus, monkeypatch):
    ops = JsonOperations(f"{tithonus}/campaigns/tithonus")
    solt = "Inspector Maren Solt"
    conditions.add(ops, complete(made("Drunk", lasts="1h")), solt)
    conditions.add(ops, complete(made("Exhausted")))
    brief = Brief(SessionManager(tithonus)).text()
    assert "Conditions: Exhausted (disadvantage on every roll; nods off wherever it is warm and quiet; until they have slept)" in brief
    assert "conditions: Drunk (disadvantage on LOG, AGI; says more than they meant to; until 2189-06-23 01:41)" in brief
    said = mind(ops, solt)
    assert "How you are: Drunk (says more than they meant to)" in said and "disadvantage" not in said
