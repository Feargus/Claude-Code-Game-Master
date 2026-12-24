"""A future fact: a consequence whose own text becomes a fact when it fires.

The GM commits to it when the consequence is made; until it fires it is no fact
(nobody knows it, nothing reads it as having happened), and then the script
records it, with the fields it was given.
"""

import json
import os
import shlex
import subprocess
from datetime import datetime
from pathlib import Path

from lib.consequence_manager import ConsequenceManager
from lib.note_manager import NoteManager
from lib.threat_clocks import ThreatClockManager
from lib.time_manager import TimeManager

CAMPAIGN = "tithonus"
ROOT = Path(__file__).resolve().parent.parent
PARTY = ["player", "npc:Inspector Maren Solt"]  # who is there in the test campaign
HERE = "location:The Helix Wards#Tank Hall"


def _facts(world):
    return json.loads((Path(world) / "campaigns" / CAMPAIGN / "facts.json").read_text(encoding="utf-8"))


def _fact(world, fid):
    return next(f for f in _facts(world) if f.get("id") == fid)


def _new(world, before):
    return [f for f in _facts(world) if f.get("id") not in before]


def test_a_future_fact_is_no_fact_until_it_fires(tithonus):
    truth = NoteManager(tithonus).add_fact("The Heirs plan to flood the lower decks",
                                            holders=["faction:heirs"])
    cm = ConsequenceManager(tithonus)
    before = {f["id"] for f in _facts(tithonus)}
    cid = cm.add_consequence("The floor is closed for cleaning", "y", effects=[
        {"type": "fact", "holders": ["street"], "truth": "wrong", "version_of": truth}])
    assert _new(tithonus, before) == []
    hit = cm.fire(cid)
    [made] = _new(tithonus, before)
    assert made["fact"] == "The floor is closed for cleaning"
    assert (made["holders"], made["truth"], made["version_of"]) == (["street"], "wrong", truth)
    assert "at" not in made                                  # nobody here knows it
    assert hit["effects_done"] == [f"recorded as {made['id']}, known to: street"]


def test_who_knows_it_when_nothing_is_given(tithonus):
    """In the scene: whoever is there when it fires, and it happened here. Off-screen:
    nobody, and nowhere."""
    cm = ConsequenceManager(tithonus)
    before = {f["id"] for f in _facts(tithonus)}
    cm.fire(cm.add_consequence("The ceiling gives way", "y", effects=[{"type": "fact"}]))
    [here] = _new(tithonus, before)
    assert here["holders"] == PARTY and here["at"] == HERE
    before = {f["id"] for f in _facts(tithonus)}
    cm.fire(cm.add_consequence("The Heirs change their minds", "y", offscreen=True,
                               effects=[{"type": "fact"}]))
    [away] = _new(tithonus, before)
    assert away["holders"] == [] and "at" not in away


def test_one_nobody_knows_names_who_it_is_about(tithonus):
    """Fired off-screen with no holders, it names the people it is about: whoever
    did it knows it."""
    cm = ConsequenceManager(tithonus)
    before = {f["id"] for f in _facts(tithonus)}
    hit = cm.fire(cm.add_consequence("Pell burns the map", "y", offscreen=True,
                                     effects=[{"type": "fact"}]))
    [away] = _new(tithonus, before)
    assert hit["effects_done"][1] == (
        f"{away['id']} is known to nobody, though it is about npc:Pell Mardi: whoever did it "
        f"or saw it knows it. If they do: bash tools/gm-note.sh tell {away['id']} \"npc:Pell Mardi\"")


def test_its_plots_go_with_it(tithonus):
    from lib.plot_manager import PlotManager
    PlotManager(tithonus).add("The Flood", "Flood the lower decks before the crews reach them.")
    cm = ConsequenceManager(tithonus)
    before = {f["id"] for f in _facts(tithonus)}
    cm.fire(cm.add_consequence("The pumps start", "y", plots=["The Flood"],
                               effects=[{"type": "fact", "holders": ["street"]}]))
    [made] = _new(tithonus, before)
    assert made["plots"] == ["The Flood"]


def test_bad_fields_are_refused(tithonus):
    cm = ConsequenceManager(tithonus)
    truth = NoteManager(tithonus).add_fact("The crate was empty")
    for bad in ({"type": "fact", "holders": ["street"], "secret": True},
                {"type": "fact", "holders": ["npc:Nobody"]},
                {"type": "fact", "truth": "maybe"},
                {"type": "fact", "version_of": truth},
                {"type": "fact", "truth": "wrong", "version_of": "f9999"},
                {"type": "fact", "at": "Nowhere Known"}):
        assert cm.add_consequence("x", "y", effects=[bad]) == "", bad


def test_a_clock_brings_it(tithonus):
    tcm = ThreatClockManager(tithonus)
    tcm.add_clock("Flood", 2, advance_on="event")
    cm = ConsequenceManager(tithonus)
    cm.add_consequence("Water seeps under the doors", trigger_type="on_clock", match="Flood:1",
                       effects=[{"type": "fact", "holders": ["street"]}])
    before = {f["id"] for f in _facts(tithonus)}
    fired = tcm.advance("Flood")["fired"]
    [made] = _new(tithonus, before)
    assert made["fact"] == "Water seeps under the doors" and made["holders"] == ["street"]
    assert fired[0]["effects_done"] == [f"recorded as {made['id']}, known to: street"]


def test_the_command(tithonus):
    env = dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus))

    def run(*words):
        return subprocess.run(["bash", str(ROOT / "tools" / "gm-consequence.sh"), *words],
                              capture_output=True, text=True, env=env)
    alone = run("add", "The floor is closed", "--trigger-type", "on_time", "--match", "night",
                "--holders", "street")
    assert alone.returncode == 1 and "give --fact too" in alone.stderr
    made = run("add", "The floor is closed", "--trigger-type", "on_time", "--match", "night",
               "--fact", "--holders", "street")
    assert made.returncode == 0, made.stderr
    listed = run("list").stdout
    assert "when it fires, becomes a fact, known to street" in listed


def test_a_fact_dated_ahead_is_refused_with_the_commands_that_keep_it(tithonus, capsys):
    """`when` is when a fact happened, so a time ahead is refused. The refusal gives the
    two commands that keep it until then, and they work as they are written."""
    TimeManager(tithonus).set_time(datetime(2189, 10, 26, 16, 40))
    before = {f["id"] for f in _facts(tithonus)}
    text = "Marchbank agreed to come down"
    assert NoteManager(tithonus).add_fact(text, when="2189-10-26 17:30") == ""
    refusal = capsys.readouterr().err
    env = dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus))
    for command in ('tools/gm-clock.sh add "<name>" 1 --due "2189-10-26 17:30"',
                    'tools/gm-consequence.sh add "<the fact>" --trigger-type on_clock '
                    '--match "<name>" --fact --holders <id>'):
        assert f"bash {command}" in refusal
        words = shlex.split(command.replace("<name>", "Marchbank").replace("<the fact>", text)
                            .replace("<id>", "npc:Marchbank"))
        made = subprocess.run(["bash", str(ROOT / words[0]), *words[1:]],
                              capture_output=True, text=True, env=env)
        assert made.returncode == 0, made.stderr
    assert _new(tithonus, before) == []                     # no fact until its time comes
    TimeManager(tithonus).set_time(datetime(2189, 10, 26, 17, 30))
    [made] = _new(tithonus, before)
    assert (made["fact"], made["holders"]) == (text, ["npc:Ottilie Marchbank"])
    assert made["game_time"] == "2189-10-26T17:30"
