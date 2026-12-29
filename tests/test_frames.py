"""Things that have a body (lib/frames.py): a build of zones with boxes, and what each zone needs. A
person's body (test_body.py) is one case of the same."""

import json

import pytest

import body
import frames
from body import BodyError
from brief import Brief
from json_ops import JsonOperations
from session_manager import SessionManager
from skill_contest import build_parser, run_contest
from tests.campaign_helpers import move_to, refused
from tests.test_body import FLESH
from tests.test_skill_contest import (  # noqa: F401  (the fixture)
    ScriptedDice,
    campaign,
)

HERON = ("hull:8", "engine:4:hull", "wheelhouse:4:engine", "hold:3")


@pytest.fixture
def ops(campaign):  # noqa: F811
    return JsonOperations(str(campaign))


def _run(*words, rng=FLESH):
    return body.run(body.build_parser().parse_args(list(words)), rng)


def _heron(ops):
    frames.build(ops, "Night Heron", HERON, "a smuggler's launch")
    return frames.known(ops)["Night Heron"]


# ---------- how bad it is, for any number of boxes ----------

@pytest.mark.parametrize("boxes, states", [
    (4, [0, 1, 2, 3, 4]), (1, [0, 4]), (2, [0, 3, 4]), (3, [0, 1, 3, 4]), (8, [0, 1, 1, 1, 2, 2, 2, 3, 4])])
def test_from_half_on_it_is_injured_and_with_one_box_left_critical(boxes, states):
    assert [body.state(wounds, boxes) for wounds in range(boxes + 1)] == states


def test_what_needs_a_lost_zone_is_out_with_it_and_a_person_needs_three():
    sheet = {"body": {"build": frames.built(HERON)}}
    body.body(sheet)["engine"]["wounds"] = 4
    assert body.out(sheet) == ["engine", "wheelhouse"]
    body.body(sheet)["hull"]["wounds"] = 8
    assert body.out(sheet) == ["hull", "engine", "wheelhouse"]     # nothing needs the hold, and it needs nothing
    person = {}
    body.body(person)["left_arm"]["wounds"] = 4
    assert body.out(person) == ["left_arm"]
    body.body(person)["groin"]["wounds"] = 4
    assert set(body.out(person)) == set(body.ZONES)


# ---------- building one ----------

def test_a_thing_is_built_and_built_anew(ops):
    first = _run("build", "Night Heron", *HERON, "--note", "a smuggler's launch")
    assert first.startswith("[SUCCESS] Night Heron has a body\n\nhull       ○○○○○○○○\nengine     ○○○○ (needs hull)\n")
    _run("hit", "engine", "3", "--of", "night heron")
    _run("build", "Night Heron", "hull:8", "engine:2:hull", "guns:3:hull,engine")
    zones = frames.known(ops)["Night Heron"]["body"]["zones"]
    assert {zone: part["wounds"] for zone, part in zones.items()} == {"hull": 0, "engine": 2, "guns": 0}
    assert _run("list") == "Night Heron (a smuggler's launch): engine destroyed; out with it: guns"


@pytest.mark.parametrize("name, zones, message", [
    ("Night Heron", ["hull"], "<zone>:<boxes>"), ("Night Heron", ["hull:none"], "<zone>:<boxes>"),
    ("Night Heron", ["hull:8", "engine:4:keel"], "engine needs keel, which is no other zone"),
    ("Dekker", ["hull:8"], "is a person"), ("The boat that Dekker bought from his uncle last year", ["hull:8"], "name is")])
def test_what_cant_be_built(ops, name, zones, message):
    assert message in refused(_run, "build", name, *zones)
    assert not frames.known(ops)


def test_an_unknown_name_says_which_things_there_are(ops):
    _heron(ops)
    assert "gm-body.sh build" in refused(_run, "show", "--of", "The Gull") and "Night Heron" in refused(_run, "show", "--of", "The Gull")


# ---------- hits and repairs ----------

def test_hits_go_through_the_plating_and_say_what_falls_out(ops):
    _heron(ops)
    _run("armor", "Deck plating", "engine:1", "--dr", "1", "--of", "Night Heron")
    said = _run("hit", "engine", "6", "--of", "Night Heron")
    assert said.splitlines()[:3] == ["[SUCCESS] Night Heron: DR stopped 1 wound", "  Deck plating absorbed a wound on the engine, its last "
                                     "there: it protects nothing there until it is repaired", "  engine: hit 1 of 4, scratched, no effect"]
    assert "  engine: hit 2 of 4, damaged: disadvantage for whoever uses it\n  engine: hit 3 of 4, failing, hardly usable" in said
    assert "  engine: hit 4 of 4, destroyed\n  out with it, since they need it: wheelhouse\n" in said
    assert "engine     ▮ ✖: destroyed\nwheelhouse ○○○○: out, without engine\nhold       ○○○" in said
    assert "it is repaired" in refused(_run, "treat", "engine", "--of", "Night Heron")
    assert _run("repair", "engine", "--of", "Night Heron").startswith(
        "[SUCCESS] Night Heron: engine repaired\n  working again with it: wheelhouse")


def test_what_is_built_in_has_boxes_of_its_own(ops):
    _heron(ops)
    _run("cyberware", "Searchlight", "wheelhouse", "1", "--effect", "finds what hides", "--of", "Night Heron")
    assert "built in: Searchlight (wheelhouse, 1/1, working, finds what hides)" in _run("show", "--of", "Night Heron")


def test_it_is_a_wreck_when_nothing_works_any_more(ops):
    frames.build(ops, "Harrow", ["frame:3", "engine:2:frame"])
    assert "[DO] Harrow is a wreck" not in _run("hit", "engine", "2", "--of", "Harrow")
    assert "[DO] Harrow is a wreck" in _run("hit", "frame", "3", "--of", "Harrow")


def test_an_attack_is_aimed_at_a_zone_of_it(ops):
    _heron(ops)
    shot = ("--active", "Fearghas", "Long guns", "DFT", "AGI", "ITU", "--reactive-dc", "15", "forty metres of water",
            "--weapon", "Hunting rifle", "--of", "Night Heron")

    def lines(*words):
        return run_contest(build_parser().parse_args([*shot, *words]), ScriptedDice(8, 8, 5))["lines"]     # 23, a quality of 8
    assert lines("--aim", "engine", "--to-hit", "-4", "a small hatch") == [
        '[DO] It hits: 2 wounds to the engine (Hunting rifle): bash tools/gm-body.sh hit engine 2 --of "Night Heron"']
    assert "to the hull" in lines()[0]                             # where it is hit when nobody aims
    assert "Unknown zone 'head'. Use one of: hull, engine" in refused(lines, "--aim", "head")
    person = build_parser().parse_args([*shot[:-1], "Dekker"])
    assert "is a person" in refused(run_contest, person, ScriptedDice(8, 8, 5))


# ---------- where the GM sees it ----------

def test_a_place_and_a_vehicle_of_that_name_show_it(tithonus):
    ops = JsonOperations(f"{tithonus}/campaigns/tithonus")
    place = next(iter(ops.load_json("locations.json"))).partition("#")[0]
    move_to(tithonus, place)
    sheet = ops.load_json("character.json")
    sheet["possessions"]["vehicles"] = ["Harrow: an old motorbike"]
    ops.save_json("character.json", sheet)
    frames.build(ops, place, ["walls:12", "gate:4:walls"])
    frames.build(ops, "Harrow", ["frame:3", "engine:2:frame"])
    things = json.loads(json.dumps(frames.known(ops)))
    things[place]["body"]["zones"]["gate"]["wounds"] = 4
    ops.save_json("frames.json", things)
    brief = Brief(SessionManager(tithonus)).text()
    assert f"Its state: {place}: gate destroyed (its body: gm-body.sh show --of \"{place}\")" in brief
    assert "Harrow: whole (its body: gm-body.sh show --of \"Harrow\")" in brief


def test_a_things_body_is_no_persons(ops):
    _heron(ops)
    with pytest.raises(BodyError):
        body.zone_key("head", frames.known(ops)["Night Heron"])
    assert body.zone_key("Left arm") == "left_arm"
