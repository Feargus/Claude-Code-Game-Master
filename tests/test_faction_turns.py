"""The referee of a faction turn (lib/faction_turns.py): one action per faction, all checked,
rolled against the state at the start of the turn, and every change applied together. Who
decides them, and what is recorded: test_faction_decisions.py."""

import json
from pathlib import Path

import pytest

from lib import faction_rules as fr
from lib import faction_turns as ft
from lib import world_rules as wr
from lib.factions import FactionManager, load, presence
from lib.json_ops import JsonOperations
from tests.campaign_helpers import bare_factions, site_here

CAMPAIGN = "tithonus"


class Dice:
    """Dice that roll what they are told, in order."""
    def __init__(self, *rolls):
        self.rolls = list(rolls)

    def randint(self, low, high):
        return self.rolls.pop(0)


@pytest.fixture
def ops(tithonus):
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN))
    bare_factions(ops.world_state_dir)
    m = FactionManager(ops)
    m.create("Meridian Group", "A security firm.", aliases=["Meridian"])
    m.set_presence(_here(ops), ["Meridian=2", "concord=3"])
    return ops


def _here(ops):
    return site_here(ops.world_state_dir)


def play(ops, actions, dice):
    """These actions as one turn: checked, rolled and carried out."""
    results = ft.resolve(ops, ft.check(ops, actions), dice)
    ft.carry_out(ops, results)
    return results


def _power(ops, fid, name):
    return fr.power(ops, fid)[name]


@pytest.mark.parametrize("margin, push, strike, seize", [
    (-3, 0, None, None), (-2, 1, None, None), (-1, 1, None, None), (0, 1, 1, 1),
    (2, 1, 2, 1), (3, 2, 2, 2), (4, 2, 3, 2),
])
def test_the_bands(margin, push, strike, seize):
    assert ft.band(margin, ft.PUSH) == push
    assert ft.band(margin, ft.STRIKE) == strike
    assert ft.band(margin, ft.SEIZE) == seize


def test_build_up_and_reinforce(ops):
    play(ops, [
        {"faction": "Meridian", "action": "build", "power": "Covert"},
        {"faction": "concord", "action": "reinforce", "power": "Political", "at": _here(ops)}], Dice(6, 5))
    assert _power(ops, "meridian-group", "Covert") == 6            # 3 + 3 on a 6
    assert presence(ops, _here(ops))["concord"] == 5                 # 3 + 2 on a 5


def test_everything_is_judged_from_the_start_of_the_turn(ops):
    """Meridian builds Military while the Concord pushes it: the push rolls against
    Meridian's Military before the build (3), not after."""
    results = ft.resolve(ops, ft.check(ops, [
        {"faction": "Meridian", "action": "build", "power": "Military"},
        {"faction": "concord", "action": "push", "power": "Military", "rival": "Meridian",
         "at": _here(ops)},
    ]), Dice(6, 4, 4))
    push = results[1]
    assert push["against"] == 3 and push["margin"] == 0 and push["effect"] == 1
    ft.carry_out(ops, results)
    assert _power(ops, "meridian-group", "Military") == 6
    assert presence(ops, _here(ops))["meridian-group"] == 1


def test_an_action_at_a_room_counts_at_its_site(ops, tithonus):
    """Presence is the site's: a push and a reinforcement in two rooms of one site change
    the site's presence, which every room of it has."""
    from lib.location_manager import LocationManager
    site = _here(ops)
    for room in ("Loading Dock", "Office"):
        LocationManager(tithonus).add_location(f"{site}#{room}", "at the back", f"The {room}.")
    play(ops, [
        {"faction": "Meridian", "action": "push", "power": "Military", "rival": "concord",
         "at": f"{site}#Loading Dock"},
        {"faction": "tenured", "action": "reinforce", "power": "Military", "at": f"{site}#Office"}],
        Dice(6, 1, 5))                                              # margin +5: -2; a 5: +2
    assert presence(ops, site) == {"meridian-group": 2, "concord": 1, "tenured": 2}
    places = ops.load_json("locations.json")
    assert [k for k in places if "#" in k and "presence" in places[k]] == []


def test_a_strike_costs_and_hits_hard(ops):
    wr.change(ops, "Military", "Meridian", by=4)                    # 7 against 3
    play(ops, [
        {"faction": "Meridian", "action": "strike", "power": "Military", "rival": "concord",
         "at": _here(ops)}], Dice(3, 3))                             # margin +4: -3
    assert presence(ops, _here(ops))["concord"] == 0
    assert _power(ops, "meridian-group", "Military") == 5           # cost 2


def test_a_failed_complex_action_costs_more(ops):
    play(ops, [
        {"faction": "Meridian", "action": "strike", "power": "Military", "rival": "concord",
         "at": _here(ops)}], Dice(1, 6))
    assert _power(ops, "meridian-group", "Military") == 0           # 3 - 3
    assert presence(ops, _here(ops))["concord"] == 3


def test_seize_takes_a_place_or_an_asset(ops):
    """An asset is seized somewhere, but it isn't the place: presence there stays."""
    FactionManager(ops).asset("concord", "The Voting Bench", "Decides who may speak.")
    play(ops, [
        {"faction": "Meridian", "action": "seize", "power": "Covert", "rival": "concord",
         "asset": "the voting bench", "at": _here(ops)}], Dice(4, 4))
    assert [a["name"] for a in load(ops)["meridian-group"]["assets"]] == ["The Voting Bench"]
    assert "assets" not in load(ops)["concord"]
    assert presence(ops, _here(ops)) == {"meridian-group": 2, "concord": 3}


def test_two_after_the_same_prize(ops):
    """Neither knows of the other: the better margin gets it."""
    first, second = ft.resolve(ops, ft.check(ops, [TAKE, dict(TAKE, faction="concord")]), Dice(3, 1, 6, 1))
    assert (first["effect"], second["effect"]) == (None, 1)


def _plan(tithonus, segments=3, consequence=None, plot="Hostile Takeover"):
    from lib.plot_manager import PlotManager
    from lib.threat_clocks import ThreatClockManager
    PlotManager(tithonus).add(plot, "own every guard post", owner="Meridian")
    ThreatClockManager(tithonus).add_clock("Takeover", segments, advance_on="event",
                                            plots=[plot], text="the buy-out",
                                            consequence=consequence)


TAKE = {"faction": "Meridian", "action": "take", "power": "Covert", "who": "Pell Mardi"}


def _rich(ops):
    """Covert enough for several complex actions in a row (each costs 2 or 3)."""
    wr.change(ops, "Covert", "faction:meridian-group", by=3, cause="a test")   # 6


def _clock(tithonus):
    return json.loads((Path(tithonus) / "campaigns" / CAMPAIGN / "threat-clocks.json")
                      .read_text())["Takeover"]["current"]


def test_a_complex_action_for_the_plot_moves_its_plan_clock_and_portents(ops, tithonus):
    from lib.consequence_manager import ConsequenceManager
    _plan(tithonus)
    cid = ConsequenceManager(tithonus).add_consequence(
        "Rumour: Meridian is hiring.", "y", trigger_type="on_clock", match="Takeover:1",
        offscreen=True)
    [r] = play(ops, [TAKE], Dice(6, 1))                             # 6+3 against 1+2
    assert _clock(tithonus) == 1 and [c["id"] for c in r["clock_after"]["fired"]] == [cid]


def test_a_failed_action_or_one_not_for_the_plot_moves_nothing(ops, tithonus):
    _plan(tithonus)
    _rich(ops)
    play(ops, [TAKE], Dice(1, 6))
    play(ops, [dict(TAKE, plot="none")], Dice(6, 1))
    assert _clock(tithonus) == 0


def test_a_full_plan_clock_fires_the_plans_success(ops, tithonus):
    _plan(tithonus, segments=1, consequence="Meridian owns every guard post")
    [r] = play(ops, [TAKE], Dice(6, 1))
    assert [c["consequence"] for c in r["clock_after"]["fired"]] == ["Meridian owns every guard post"]


def test_which_plot_an_action_is_for(ops, tithonus):
    _rich(ops)
    [r] = ft.check(ops, [TAKE])
    assert (r["plot"], r["clock"]) == (None, None)                   # no plot of its own
    from lib.plot_manager import PlotManager
    PlotManager(tithonus).add("Hostile Takeover", "y", owner="Meridian")
    [r] = ft.check(ops, [TAKE])
    assert (r["plot"], r["clock"]) == ("Hostile Takeover", None)
    PlotManager(tithonus).add("Second Front", "z", owner="Meridian")
    with pytest.raises(ft.TurnError, match="which plot is it for"):
        ft.check(ops, [TAKE])
    assert ft.check(ops, [dict(TAKE, plot="Second Front")])[0]["plot"] == "Second Front"


@pytest.mark.parametrize("action, words", [
    ({"faction": "Meridian", "action": "dance"}, "the action is one of"),
    ({"faction": "Meridian", "action": "build", "power": "Charm"}, "\"power\" is one of"),
    ({"faction": "Meridian", "action": "push", "power": "Military", "at": "x"}, "name the rival"),
    ({"faction": "Meridian", "action": "push", "power": "Military", "rival": "Meridian",
      "at": "x"}, "not its own rival"),
    ({"faction": "concord", "action": "push", "power": "Military", "rival": "tenured",
      "at": "@here"}, "tenured has no presence"),
    ({"faction": "Meridian", "action": "build", "power": "Covert", "plot": "x"},
     "only a complex action moves a plot"),
    ({"faction": "Meridian", "action": "seize", "power": "Covert", "rival": "concord",
      "asset": "The Moon"}, "has no asset"),
    ({"faction": "Meridian", "action": "spy", "power": "Covert", "rival": "concord",
      "at": "Nowhere Hall"}, "\"at\" names the place"),
])
def test_what_a_turn_refuses(ops, action, words):
    action = {k: (_here(ops) if v == "@here" else v) for k, v in action.items()}
    with pytest.raises(ft.TurnError, match=words):
        ft.check(ops, [action])


def test_one_action_per_faction_and_nothing_changes_on_a_problem(ops):
    with pytest.raises(ft.TurnError, match="acts twice") as error:
        ft.check(ops, [{"faction": "Meridian", "action": "build", "power": "Covert"},
                       {"faction": "meridian", "action": "build", "power": "Military"}])
    assert "Nothing was changed" in str(error.value)


def test_a_complex_action_needs_the_power_to_pay(ops):
    wr.change(ops, "Covert", "Meridian", by=-2)
    with pytest.raises(ft.TurnError, match="costs 2 Covert power"):
        ft.check(ops, [{"faction": "Meridian", "action": "spy", "power": "Covert", "rival": "concord"}])


def test_take_needs_no_rival(ops, tithonus):
    results = ft.resolve(ops, ft.check(ops, [
        {"faction": "Meridian", "action": "take", "power": "Covert", "who": "Pell Mardi"}]), Dice(3, 4))
    assert results[0]["against"] == 2 and results[0]["margin"] == 0 and results[0]["effect"] == 1


def test_campaigns_behind_a_symlink(tithonus, tmp_path):
    """world-state/campaigns may be a link to a folder elsewhere (the campaigns kept
    in their own repository): the active campaign is still found, so a complex
    action moves its plan clock instead of saying "not the active campaign"."""
    from lib.plot_manager import PlotManager
    from lib.rule_effects import _base
    from lib.threat_clocks import ThreatClockManager
    elsewhere = tmp_path / "elsewhere" / "campaigns"
    elsewhere.parent.mkdir()
    (Path(tithonus) / "campaigns").rename(elsewhere)
    (Path(tithonus) / "campaigns").symlink_to(elsewhere)
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN))
    assert _base(ops) == str(Path(tithonus).absolute())
    bare_factions(ops.world_state_dir)

    FactionManager(ops).create("Meridian Group", "A security firm.", aliases=["Meridian"])
    PlotManager(tithonus).add("Hostile Takeover", "own every guard post", owner="Meridian")
    ThreatClockManager(tithonus).add_clock("Takeover", 3, advance_on="event",
                                            plots=["Hostile Takeover"], text="the buy-out")
    play(ops, [TAKE], Dice(6, 1))
    assert ops.load_json("threat-clocks.json")["Takeover"]["current"] == 1
