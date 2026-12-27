"""The story begins (gm-session.sh begin): all that is missing at once, what the agents add last of all, and
then the first scene. Until then nobody is there to learn anything."""

import json
import os
import subprocess
from pathlib import Path

import pytest

import cast
import news
import weave
from begin import BeginError, begin, begun, missing, not_yet
from faction_plan import write
from factions import FactionManager
from json_ops import JsonOperations
from location_manager import LocationManager
from note_manager import NoteManager
from npc_manager import NPCManager
from plot_manager import PlotManager
from session_manager import SessionManager
from tests.campaign_helpers import refused
from tests.sheets import player
from threat_clocks import ThreatClockManager
from time_manager import TimeManager, parse_time
from travel import Trip

ROOT = Path(__file__).resolve().parent.parent
PLAN = {"name": "Ferry Rights", "goal": "Every ferry pays the Court.", "plan": "It buys up the ferrymen's debts.", "steps": 2,
        "signs": [{"after": 1, "fact": "A draper buys old debts.", "truth": "partial"}], "then": "Every ferry pays the Court."}
CATS = {"private": [{"who": "Wanda Pell", "fact": "Wanda Pell crochets blankets for the harbour cats.", "at": "Pell's Kitchen",
                     "noticed": [{"fact": "The cats at the north quay sleep on wool.", "holders": "street"}]}], "ties": []}
NEWS = {"channels": [{"name": "the Wire", "how": "on in every bar"}], "items": [{"on": "the Wire", "text": "Rain until Friday."}]}


@pytest.fixture
def empty(tmp_path):
    """A campaign as gm-campaign.sh create makes it."""
    from campaign_manager import CampaignManager
    (tmp_path / "world-state" / "campaigns").mkdir(parents=True)
    ws = str(tmp_path / "world-state")
    manager = CampaignManager(ws)
    manager.set_active(manager.create("Brine").name)
    return ws


@pytest.fixture
def made(empty):
    """The same with all that the GM makes, in the order of /new-game."""
    ops = _ops(empty)
    FactionManager(ops).create("The Tallow Court", "Lenders.", fid="tallow")
    FactionManager(ops).create("The Watch", "What the port has for police.", fid="watch")
    FactionManager(ops).tie("tallow", "watch", "bought cheaply")
    places = LocationManager(empty)
    places.add_location("Cooper's Bend", "the north quay", "")
    write(ops, "tallow", PLAN)
    write(ops, "watch", {**PLAN, "name": "One Gate", "goal": "One gate to the harbour."})
    ops.save_json("character.json", player("Mara"))
    TimeManager(empty).set_time(parse_time("2084-11-15 15:00"))
    places.add_location("Pell's Kitchen", "on the quay", "Six stools and a steaming pot.", exits=[("Cooper's Bend", "a green door")])
    NPCManager(empty).create_npc("Wanda Pell", "runs the kitchen", "fond", locations=["Pell's Kitchen"], aliases=["Wanda"])
    PlotManager(empty).add("The Rent", "Wanda keeps her kitchen", kind="main", stands="A notice hangs on the green door.")
    ThreatClockManager(empty).add_clock("Eviction", 4, plots=["The Rent"], consequence="The kitchen is boarded up.")
    return empty


@pytest.fixture
def world(made):
    """And with what the agents add: everything it takes."""
    ops = _ops(made)
    cast.give(ops, CATS)
    news.write(ops, NEWS)
    weave.weave(ops, {"crossings": []})
    return made


def _ops(ws):
    return JsonOperations(str(Path(ws) / "campaigns" / "brine"))


def _files(ws):
    return {p.name: p.read_bytes() for p in (Path(ws) / "campaigns" / "brine").iterdir() if p.is_file()}


def _tool(ws, tool, *words):
    done = subprocess.run(["bash", str(ROOT / "tools" / tool), *words], capture_output=True, text=True,
                          env=dict(os.environ, GM_WORLD_STATE_BASE=str(ws)))
    return done.returncode, done.stdout, done.stderr


def _run(ws, *words):
    return _tool(ws, "gm-session.sh", *words)


def test_an_empty_campaign_lacks_everything_at_once(empty):
    said = refused(begin, SessionManager(empty), "The Slip", ["Nobody"])
    for part in ("the character: /create-character", "when it starts: bash tools/gm-time.sh set", "the main plot, the character's trouble",
                 "the place: No location 'The Slip'", "who is there: No npc 'Nobody'"):
        assert part in said
    assert not begun(_ops(empty))


@pytest.mark.parametrize("name, gone, said", [
    ("character.json", lambda d: {}, "the character: /create-character"),
    ("campaign-overview.json", lambda d: {k: v for k, v in d.items() if k != "game_time"}, "when it starts"),
    ("plots.json", lambda d: {k: v for k, v in d.items() if k != "One Gate"}, 'what The Watch is after: ask the agent `faction`, "You decide for The Watch."'),
    ("plots.json", lambda d: {k: v for k, v in d.items() if k != "The Rent"}, "the main plot, the character's trouble"),
    ("plots.json", lambda d: {**d, "The Rent": {**d["The Rent"], "stands": ""}}, 'where "The Rent" stands now'),
    ("threat-clocks.json", lambda d: {k: v for k, v in d.items() if k != "Eviction"}, 'the opponent\'s clock, which runs whatever'),
    ("locations.json", lambda d: {**d, "Pell's Kitchen": {**d["Pell's Kitchen"], "description": ""}}, "the place: Pell's Kitchen has no description"),
    ("locations.json", lambda d: {**d, "Pell's Kitchen": {**d["Pell's Kitchen"], "connections": []}}, "a way out of Pell's Kitchen"),
    ("npcs.json", lambda d: {**d, "Wanda Pell": {**d["Wanda Pell"], "status": {"state": "dead"}}}, "who is there: Wanda Pell is dead.")])
def test_each_thing_it_takes_is_missed_and_nothing_changes(world, name, gone, said):
    ops = _ops(world)
    ops.save_json(name, gone(ops.load_json(name)))
    before = _files(world)
    with pytest.raises(BeginError) as error:
        begin(SessionManager(world), "Pell's Kitchen", ["Wanda"])
    lines = str(error.value).splitlines()
    assert lines[0] == "The story can't begin yet. Still missing:" and len(lines) == 2 and said in lines[1]
    assert _files(world) == before


def test_the_agents_come_last(made):
    """They go by everything else, so they are missed only once all of that is there."""
    ops = _ops(made)
    said = refused(begin, SessionManager(made), "Pell's Kitchen", ["Nobody"])
    assert "Nobody" in said and "secret-keeper" not in said
    lines = refused(begin, SessionManager(made), "Pell's Kitchen", ["Wanda"]).splitlines()
    assert [line.split("ask the agent ")[1] for line in lines[1:4]] == [
        '`secret-keeper`, "Give the cast what is theirs."', '`newsmonger`, "Write the news."',
        '`plot-weaver`, "Weave the plots. The story begins at Pell\'s Kitchen."']
    assert lines[4:] == ["  Ask all the agents in one message, and wait."] and not begun(ops)
    assert "`newsmonger`" in "\n".join(not_yet(ops))
    cast.give(ops, CATS)
    news.write(ops, NEWS)
    assert len(missing(ops)) == 1 and "plot-weaver" in missing(ops)[0]
    weave.weave(ops, {"crossings": []})
    NPCManager(made).create_npc("Bo Lund", "a customer", nowhere=True, aliases=["Bo"])     # who comes later is asked for later
    begin(SessionManager(made), "Pell's Kitchen", ["Wanda", "Bo"])
    assert begun(ops)


def test_the_story_begins(world):
    ops = _ops(world)
    assert missing(ops) == [] and not_yet(ops)[1] == "[DO] The story hasn't begun yet; everything is there."
    assert begin(SessionManager(world), "pell's kitchen", ["Wanda"]) == "Pell's Kitchen"
    overview = ops.load_json("campaign-overview.json")
    assert overview["opened"] == overview["game_time"] == "2084-11-15T15:00"
    assert overview["player_position"]["current_location"] == "Pell's Kitchen"
    newest = int(ops.load_json("facts.json")[-1]["id"][1:])
    assert overview["scene"] == {"location": "Pell's Kitchen", "present": ["Wanda Pell"], "after": newest}
    assert begun(ops) and not_yet(ops) == []
    assert "The story has begun already" in refused(begin, SessionManager(world), "Pell's Kitchen", [])


def test_until_then_nobody_learns_anything_by_itself(world):
    """A fact without a word on who knows it: before, nobody; afterwards, those who are there."""
    notes, ops = NoteManager(world), _ops(world)
    holders = lambda fid: next(f for f in ops.load_json("facts.json") if f["id"] == fid)["holders"]  # noqa: E731
    secret = notes.add_fact("The draper is the harbour master's cousin.")
    one, two = notes.beat([{"fact": "Wanda is two years behind."}, {"fact": "Mara grew up here.", "holders": ["player"]}])
    assert [holders(f) for f in (secret, one, two)] == [[], [], ["player"]]
    begin(SessionManager(world), "Pell's Kitchen", ["Wanda"])
    assert holders(notes.add_fact("Mara read the notice.")) == ["player", "npc:Wanda Pell"]


def test_how_they_stand_before_it_is_where_they_rest(world):
    """A Relation and a Standing set while the campaign is made don't fade by themselves; what is set later does."""
    import regard
    import rule_time
    import world_rules
    from tests.test_standing import STANDING
    ops = _ops(world)
    world_rules.define(ops, [STANDING])
    rests = lambda rule, holder: rule_time.rate_of(  # noqa: E731
        found := world_rules.find_rule(ops, rule), world_rules.entry(ops, found, holder)).get("toward")
    for words in (["Relation", "tallow+watch", "-3"], ["Standing", "faction:watch", "2"], ["Military", "faction:watch", "6"]):
        said = _tool(world, "gm-rule.sh", "set", *words)[1]
        assert ("it rests there too" in said) == (words[0] != "Military"), said
    assert (rests("Relation", "pair:tallow+watch"), rests("Standing", "faction:watch"), rests("Military", "faction:watch")) == (-3, 2, 3)
    assert "how The Watch, who knows something of the character, regards them: ask the agent `faction`" in missing(ops)[0]
    regard.write(ops, "watch", {"by": 1, "line": "Mara is the late sergeant's girl."})
    assert rests("Standing", "faction:watch") == 3 and not missing(ops)
    begin(SessionManager(world), "Pell's Kitchen", [])
    assert "rests" not in _tool(world, "gm-rule.sh", "set", "Relation", "tallow+watch", "1")[1]
    assert rests("Relation", "pair:tallow+watch") == -3


def test_there_is_no_way_into_the_story_but_this(world):
    assert "The story hasn't begun yet: bash tools/gm-session.sh begin" in refused(Trip, world, "Pell's Kitchen")
    begin(SessionManager(world), "Pell's Kitchen", [])
    LocationManager(world).set_description("Cooper's Bend", "Ferries and mud.")
    assert Trip(world, "Cooper's Bend").start == "Pell's Kitchen"


def test_the_command(world):
    code, out, err = _run(world, "begin", "Pell's Kitchen", "Nobody")
    assert (code, out) == (1, "") and err.startswith("[ERROR] The story can't begin yet. Still missing:\n  - who is there: No npc 'Nobody'")
    assert "The story hasn't begun yet; everything is there." in _run(world, "context")[1]
    code, out, err = _run(world, "begin", "Pell's Kitchen", "Wanda")
    assert (code, err) == (0, "") and out.startswith("[SUCCESS] The story begins at Pell's Kitchen: 15:00 (Afternoon)")
    assert "  The Rent: A notice hangs on the green door.\n" in out and "\nWanda Pell (runs the kitchen):" in out
    assert "[CHECK] The Tallow Court and The Watch have a tie but no Relation" in out
    assert "[DO]" not in out and "hasn't begun" not in _run(world, "context")[1]


def test_what_waits_at_the_place_goes_off_as_it_begins(world):
    from consequence_manager import ConsequenceManager
    ConsequenceManager(world).add_consequence("The notice falls off the door.", trigger_type="on_location", match="Pell's Kitchen")
    assert "[FIRED]" in _run(world, "begin", "Pell's Kitchen")[1]


def test_a_world_without_factions_begins_too(world):
    ops = _ops(world)
    (Path(world) / "campaigns" / "brine" / "factions.json").unlink()
    ops.save_json("plots.json", {k: p for k, p in ops.load_json("plots.json").items() if k == "The Rent"})
    ops.save_json("campaign-overview.json", {k: v for k, v in ops.load_json("campaign-overview.json").items() if k != "woven"})
    assert missing(ops) == []                                                   # one plot alone crosses nothing
    assert json.loads((Path(world) / "campaigns" / "brine" / "plots.json").read_text())["The Rent"]["kind"] == "main"
