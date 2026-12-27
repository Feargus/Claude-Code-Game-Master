"""Plots (lib/plot_manager.py): a short key as the id; owner, goal and kind;
where it stands; who and what it involves; an outcome when it ends. Facts,
consequences, clocks and glossary entries point at their plots, and some links
are inherited. Open plots are sorted most pressing first."""

import json
import re
from pathlib import Path

import pytest

from consequence_manager import ConsequenceManager
from note_manager import NoteManager
from plot_manager import PlotError, PlotManager, check_key, plot_order
from tests.campaign_helpers import refused
from threat_clocks import ThreatClockManager

CAMP = "tithonus"


def _load(world, name):
    return json.loads((Path(world) / "campaigns" / CAMP / name).read_text(encoding="utf-8"))


@pytest.fixture
def world(tithonus):
    (Path(tithonus) / "campaigns" / CAMP / "plots.json").write_text("{}")
    return tithonus


def test_a_plot_has_a_short_key_and_the_new_fields(world):
    pm = PlotManager(world)
    key = pm.add(" The  Descent ", "keep his crew alive",
                 owner="Pell Mardi", kind="main",
                 involves=["Mother Oduya", "The Well"], stands="The timer runs.")
    assert key == "The Descent"
    p = _load(world, "plots.json")["The Descent"]
    assert p["owner"] == "npc:Pell Mardi" and p["goal"] == "keep his crew alive"
    assert p["involves"] == ["npc:Mother Oduya", "location:The Well"]
    assert p["status"] == "open" and p["stands"] == "The timer runs." and p["kind"] == "main"
    for raw, why in (("The Long and Winding Road Down", "name is short"), ("Plot: two", "name is short"),
                     ("the descent", "already"), ("Descent", "close to the plot")):
        with pytest.raises(PlotError, match=why):
            pm.add(raw, "x")
    with pytest.raises(PlotError, match="kind is one of"):
        pm.add("Rats", "x", kind="threat")
    with pytest.raises(PlotError, match="No npc"):
        pm.add("Rats", "x", involves=["Nobody Here"])
    assert pm.add("Descent", "another plot", another=True) == "Descent"
    with pytest.raises(PlotError, match="--goal"):
        pm.add("Rats", " ")                                  # every plot has a goal
    assert check_key("Eleventh Question") == "Eleventh Question"


def test_where_it_stands_who_it_involves_and_how_it_ends(world):
    pm = PlotManager(world)
    pm.add("The Descent", "Down the stairs.")
    pm.add("Pell Mardi's Debt", "Pell owes the Air Bank.", kind="background")
    assert pm.set_stands("the descent", "Solt found the stairs.") == ("The Descent", "")
    assert pm.involve("The Descent", ["Inspector Maren Solt", "The Orrery"]) == ["npc:Inspector Maren Solt", "location:The Orrery"]
    assert pm.involve("The Descent", remove=["Inspector Maren Solt"]) == ["location:The Orrery"]
    with pytest.raises(PlotError, match="outcome"):
        pm.end("The Descent", "completed", "")
    pm.end("Pell Mardi's Debt", "completed", "Paid in teeth.", next_plot="The Descent")
    plots = _load(world, "plots.json")
    assert plots["Pell Mardi's Debt"]["status"] == "completed"
    assert plots["Pell Mardi's Debt"]["outcome"] == "Paid in teeth."
    assert plots["The Descent"]["follows"] == "Pell Mardi's Debt"
    with pytest.raises(PlotError, match="completed"):
        pm.set_stands("Pell Mardi's Debt", "x")
    assert plot_order(pm.json_ops) == ["The Descent"]


def test_links_are_stored_on_the_side_where_they_are_made(world):
    """Facts, consequences, clocks and glossary entries point at their plots;
    some inherit them."""
    import glossary
    pm = PlotManager(world)
    pm.add("The Descent", "Down the stairs.", involves=["Mother Oduya"])
    notes = NoteManager(world)
    fid = notes.add_fact("The stairs are rigged.", plots=["the descent"],
                         nowhere=True)
    assert notes._entry(_load(world, "facts.json"), fid)["plots"] == ["The Descent"]
    assert [f["id"] for f in notes.find(plot="The Descent")] == [fid]
    other = notes.add_fact("Oduya hissed at the stairs.", nowhere=True)
    assert notes.set_plots(other, add=["The Descent"]) == ["The Descent"]
    refused(notes.add_fact, "x", plots=["No Such Plot"], nowhere=True)

    cm = ConsequenceManager(world)
    cid = cm.add_consequence("The stairs collapse", "someone kicks the rig", trigger_type="on_fact",
                             match="someone kicks the rig", plots=["The Descent"],
                             effects=[{"type": "start_clock", "name": "Collapse", "segments": 2,
                                       "on": "event", "consequence": "The floor goes"}])
    trigger = notes.add_fact("Solt kicked the rig.", nowhere=True)
    cm.fire(cid, by_fact=trigger)
    clocks = ThreatClockManager(world)
    assert clocks.get_clocks()["Collapse"]["plots"] == ["The Descent"]        # from the consequence
    assert notes._entry(_load(world, "facts.json"), trigger)["plots"] == ["The Descent"]
    clocks.advance("Collapse", 2)
    full = [c for c in _load(world, "consequences.json")["active"]
            if any(t["match"].startswith("clock:Collapse:") for t in c.get("triggers", []))]
    assert full and full[0]["plots"] == ["The Descent"]                        # from the clock
    assert glossary.add(notes.json_ops, "the rig", "A tripwire of chain.", ["The Descent"]) == "the rig"
    assert glossary.glossary(notes.json_ops)["the rig"]["plots"] == ["The Descent"]
    assert "Collapse" in pm.show("The Descent") and "Solt kicked the rig." in pm.show("The Descent")


def test_open_plots_are_sorted_most_pressing_first(world):
    """A fired consequence first, then the current place or someone in the scene,
    then the soonest clock, then the newest fact, then the kind."""
    pm = PlotManager(world)
    here = _load(world, "campaign-overview.json")["player_position"]["current_location"]
    pm.add("Background Noise", "x", kind="background")
    pm.add("Quiet Main", "x", kind="main")
    pm.add("Clocked", "x", kind="mystery")
    pm.add("Right Here", "x", kind="background", involves=[here])
    pm.add("Fired", "x", kind="background")
    from time_manager import TimeManager, parse_time
    TimeManager(world).set_time(parse_time("2189-10-26 04:00"))
    ThreatClockManager(world).add_clock("Soon", 4, due_in_minutes=60, plots=["Clocked"])
    cm = ConsequenceManager(world)
    cid = cm.add_consequence("It happens", "now", trigger_type="on_fact", match="now",
                             plots=["Fired"])
    cm.fire(cid, reason="it happened")
    assert plot_order(pm.json_ops) == ["Fired", "Right Here", "Clocked", "Quiet Main",
                                       "Background Noise"]


def test_plot_is_the_field_everywhere(world):
    """The command line says --plot; so do a beat's facts, the opening's and the
    world tick's developments ("plot": a name or a list). "plots" is the same field."""
    from world_tick import WorldTick
    notes = NoteManager(world)
    PlotManager(world).add("The Descent", "Down the stairs.")
    [fid] = notes.beat([{"fact": "The stairs creak.", "plot": "The Descent"}])
    assert notes._entry(_load(world, "facts.json"), fid)["plots"] == ["The Descent"]
    [both] = notes.beat([{"fact": "The stairs groan.", "plots": ["The Descent"], "plot": "The Descent"}])
    WorldTick(world).record([{"fact": "Far off, a door.", "plots": ["The Descent"]}])
    facts = _load(world, "facts.json")
    for fid in (both, facts[-1]["id"]):
        assert notes._entry(facts, fid)["plots"] == ["The Descent"]


def test_the_brief_is_ordered_by_plot(world):
    """Under each plot: its clocks, and what the character doesn't know of it, with
    who does (a consequence a clock fires is not listed: the clock fires it); LATEST
    names a fact shown above by id."""
    from session_manager import SessionManager
    notes = NoteManager(world)
    PlotManager(world).add("The Descent", "Down the stairs.", stands="The timer runs.")
    ThreatClockManager(world).add_clock("Collapse", 3, advance_on="event", plots=["The Descent"],
                                        text="The stairs wear thin",
                                        consequence="The whole stairwell falls")
    ConsequenceManager(world).add_consequence("The stairs give way", "Collapse:2",
                                              triggers=[{"type": "on_clock", "match": "Collapse:2"}],
                                              plots=["The Descent"])
    secret = notes.add_fact("Pell rigged the stairs.", holders=["npc:Pell Mardi"],
                            plots=["The Descent"])
    brief = SessionManager(world).get_full_context()
    block = brief.split("The Descent (main): The timer runs.")[1].split("\n---")[0]
    assert re.search(r"clock Collapse at 0/3\n    When full \(c\d+\): The whole stairwell falls\.", block)
    assert "The stairs wear thin" not in block           # what it is about is the plot's
    assert "The stairs give way" not in block
    assert f"{secret} Pell rigged the stairs. (Pell Mardi knows)" in block
    latest = brief.split("--- LATEST")[1]
    assert f"newer, above: {secret}" in latest and "rigged" not in latest   # named, not printed again


def test_an_owners_plot_with_nothing_to_move_it_says_so(world):
    import os
    import subprocess
    root = Path(__file__).resolve().parent.parent
    env = dict(os.environ, GM_WORLD_STATE_BASE=str(world))

    def add(*words):
        return subprocess.run(["bash", str(root / "tools/gm-plot.sh"), "add", *words],
                              capture_output=True, text=True, env=env).stdout
    out = add("The Heist", "--goal", "rob the vault", "--owner", "player")
    assert "[NOTE] Nothing moves The Heist yet" in out and '--plot "The Heist"' in out
    assert "--on event for a faction's plan" in out and "--due-in <when> for anyone else's" in out
    assert "[NOTE] Nothing moves" not in add("The Rot", "--goal", "find what spreads the rot")


def test_an_ending_names_what_still_waits_in_the_plot(world):
    """Its clocks with the signs on their way and what they bring, the consequences that wait for
    something else, and what fired and isn't resolved; none of another plot's. `show` lists the same."""
    import os
    import subprocess
    root = Path(__file__).resolve().parent.parent
    pm, clocks, cm = PlotManager(world), ThreatClockManager(world), ConsequenceManager(world)
    pm.add("The Descent", "get the crew up the stairs")
    pm.add("Lamp Oil", "find lamp oil")
    clocks.add_clock("Collapse", 3, advance_on="event", consequence="The stairwell falls", plots=["The Descent"])
    sign = cm.add_consequence("The stairs creak", trigger_type="on_clock", match="Collapse:2", plots=["The Descent"])
    dusk = cm.add_consequence("The lamps go out", trigger_type="on_time", match="dusk", plots=["The Descent"])
    cm.add_consequence("The oil seller packs up", trigger_type="on_time", match="dusk", plots=["Lamp Oil"])
    played = cm.add_consequence("Pell shouts", "someone falls", plots=["The Descent"])
    cm.fire(played, reason="someone fell")

    def plot(*words):
        return subprocess.run(["bash", str(root / "tools/gm-plot.sh"), *words], capture_output=True, text=True,
                              check=True, env=dict(os.environ, GM_WORLD_STATE_BASE=str(world))).stdout
    falls = next(c["id"] for c in _load(world, "consequences.json")["active"]
                 if c["consequence"] == "The stairwell falls")
    waiting = ["  clock Collapse at 0/3",
               f"    At 2/3 ({sign}): The stairs creak.",
               f"    When full ({falls}): The stairwell falls.",
               f"  {dusk} waits for: it is dusk (19:00–20:59)",
               "    Then: The lamps go out.",
               f"  {played} fired and isn't resolved: Pell shouts."]
    shown = plot("show", "The Descent")
    assert "\n".join(["still waiting:", *waiting]) in shown
    out = plot("complete", "The Descent", "All of them are up.").splitlines()
    assert out[2].startswith("[CHECK] Still waiting in it") and out[3:9] == waiting
    assert "gm-consequence.sh edit <id>" in out[9] and "gm-consequence.sh resolve <id>" in out[10]
    assert 'gm-clock.sh remove "<clock>"' in out[10] and len(out) == 11


def test_stands_shows_the_goal_and_an_ending_the_achievement(world):
    """Where a plot stands is written beside its goal, so a goal reached or lost
    ends the plot; an ending names the award, if the character brought it about."""
    import os
    import subprocess
    root = Path(__file__).resolve().parent.parent
    env = dict(os.environ, GM_WORLD_STATE_BASE=str(world))

    def plot(*words):
        return subprocess.run(["bash", str(root / "tools/gm-plot.sh"), *words],
                              capture_output=True, text=True, env=env)
    assert plot("add", "Nausicaa", "--goal", "find Nausicaa before her hunters do.").returncode == 0
    out = plot("stands", "Nausicaa", "Rook found her in the Drain.").stdout
    assert out.splitlines()[1] == (
        '[CHECK] Its goal: find Nausicaa before her hunters do. If it is reached or lost: '
        'bash tools/gm-plot.sh complete|fail "Nausicaa" "<what came of it>" --next '
        '"<the plot that replaces it, added first>"')
    out = plot("complete", "Nausicaa", "Found alive among the Children.").stdout
    assert out.splitlines() == [
        "[SUCCESS] Nausicaa completed",
        '[CHECK] If the character brought this about, it is an achievement: '
        'bash tools/gm-player.sh award --size large --reason "<what>"']
