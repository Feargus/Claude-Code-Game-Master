"""The antagonist (lib/antagonist.py): never more than one, only for a reason on record, and
asked for the next step whenever one has played out."""

import subprocess
from pathlib import Path

import pytest

from lib import aims, antagonist
from lib.cards import Cards
from lib.json_ops import JsonOperations
from lib.mind import mind
from lib.note_manager import NoteManager
from lib.plot_manager import PlotError, PlotManager
from lib.session_manager import SessionManager
from tests.campaign_helpers import no_plots, put_in_scene, still

ROOT = Path(__file__).resolve().parent.parent
FEYRE, YUSRA, KAINE = "Deputy Commander Lucan Feyre", "Yusra Lind", "Sergeant Idris Kaine"     # Kaine is dead
WRONG = "Noor cost Lucan Feyre his post in front of the whole command."
GOAL = "Get Noor Halvorsen struck off the Wardens, by the book"
ASKED = f"[DO] {FEYRE}, the antagonist, has no next step. Ask their actor:"


@pytest.fixture
def ops(tithonus):
    """The campaign with no plot and nothing that moves by itself."""
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    still(ops.world_state_dir)
    no_plots(ops.world_state_dir)
    return ops


def run(tool: str, *words: str) -> str:
    done = subprocess.run(["bash", str(ROOT / "tools" / tool), *words], capture_output=True, text=True)
    return done.stdout + done.stderr


def reason(tithonus, who: str = FEYRE, text: str = WRONG) -> str:
    return NoteManager(tithonus).add_fact(text, holders=[f"npc:{who}"], about=["player"], nowhere=True)


def make(tithonus, who: str = FEYRE, because: str = "") -> str:
    return PlotManager(tithonus).add("Struck Off", GOAL, owner=who, kind="antagonist",
                                     because=because or reason(tithonus, who))


# ---------- who ----------

def test_it_takes_a_reason_they_know(tithonus, ops):
    """A recorded fact about the character that they hold; whoever has only just come along
    has none."""
    theirs = reason(tithonus)
    others = reason(tithonus, YUSRA, "Noor broke Yusra's best pan.")
    beside = NoteManager(tithonus).add_fact("The mess serves lentils again.", holders=[f"npc:{FEYRE}"], nowhere=True)
    feeling = NoteManager(tithonus).set_attitude(FEYRE, "hostile")
    for because in ("", "f9999", others, beside, feeling):
        with pytest.raises(PlotError, match="names a recorded fact about the character that Deputy"):
            PlotManager(tithonus).add("Struck Off", GOAL, owner=FEYRE, kind="antagonist", because=because)
    assert antagonist.find(ops) is None
    make(tithonus, because=theirs)
    assert antagonist.find(ops) == ("Struck Off", FEYRE)
    assert "Struck Off" in NoteManager(tithonus).show([theirs])[0]["plots"]


@pytest.mark.parametrize("owner, why", [
    ("", "is a person"), ("faction:wardens", "is a person"), (KAINE, "is dead")])
def test_it_is_a_living_person(tithonus, ops, owner, why):
    with pytest.raises(PlotError, match=why):
        PlotManager(tithonus).add("Struck Off", GOAL, owner=owner, kind="antagonist", because=reason(tithonus))


def test_there_is_never_more_than_one(tithonus, ops):
    make(tithonus)
    second = reason(tithonus, YUSRA, "Noor told the auditors about Yusra's tank.")
    with pytest.raises(PlotError, match=f"{FEYRE} is the antagonist, and there is never more than one"):
        PlotManager(tithonus).add("No More Lentils", "Ruin Noor", owner=YUSRA, kind="antagonist", because=second)
    PlotManager(tithonus).end("Struck Off", "failed", "Feyre was sent down the well.")
    PlotManager(tithonus).add("No More Lentils", "Ruin Noor", owner=YUSRA, kind="antagonist", because=second)
    assert antagonist.find(ops) == ("No More Lentils", YUSRA)


def test_only_the_antagonist_has_a_reason(tithonus, ops):
    with pytest.raises(PlotError, match="--because is the antagonist's reason"):
        PlotManager(tithonus).add("The Audit", "Count every meter", kind="side", because=reason(tithonus))


# ---------- what they know of it ----------

def test_their_actor_reads_whom_they_work_against_and_why(tithonus, ops):
    make(tithonus)
    own = mind(ops, FEYRE)
    assert f"You work against Noor Halvorsen, for reasons of your own: {GOAL}\nWhy: {WRONG}" in own
    assert "You work against" not in mind(ops, YUSRA) and GOAL not in mind(ops, YUSRA)
    assert f"  in plot: Struck Off (antagonist, {FEYRE}): {GOAL}" in Cards(ops).npc_card(FEYRE)


# ---------- one step after the other ----------

def test_they_are_asked_again_whenever_their_steps_have_played_out(tithonus, ops):
    out = run("gm-plot.sh", "add", "Struck Off", "--goal", GOAL, "--owner", FEYRE, "--kind", "antagonist",
              "--because", reason(tithonus))
    assert ASKED in out and f'gm-npc.sh aim "{FEYRE}"' in out                      # the first step
    first, second = aims.set_aim(ops, FEYRE, "Feyre wants Noor's contract reviewed.", [
        ("Feyre puts Noor's file before the commander.", 600), ("Feyre writes to the Tenured.", 1500)])["steps"]
    clocks = ops.load_json("threat-clocks.json")
    assert clocks[first["clock"]]["plots"] == clocks[second["clock"]]["plots"] == ["Struck Off"]
    assert ASKED not in run("gm-time.sh", "advance", "1h")                         # two steps are to come
    assert ASKED not in run("gm-time.sh", "advance", "12h")                        # the first one: play it out
    assert ASKED not in run("gm-consequence.sh", "resolve", first["id"])           # the second is still to come
    assert ASKED not in run("gm-time.sh", "advance", "12h")
    assert ASKED in run("gm-consequence.sh", "resolve", second["id"])
    assert ASKED in run("gm-time.sh", "advance", "1h")                             # until it is done
    assert ASKED in SessionManager(tithonus).get_full_context()


def test_nobody_asks_for_a_step_while_they_are_here(tithonus, ops):
    make(tithonus)
    put_in_scene(ops.world_state_dir, FEYRE)
    assert antagonist.next_step(ops) == []


def test_another_consequence_resolved_doesn_t_ask(tithonus, ops):
    make(tithonus)
    from lib.consequence_manager import ConsequenceManager
    cid = ConsequenceManager(tithonus).add_consequence("It rains", "someone looks up")
    assert "[DO]" not in run("gm-consequence.sh", "resolve", cid)


def test_a_death_ends_their_plot(tithonus, ops):
    make(tithonus)
    out = run("gm-npc.sh", "kill", FEYRE, "--cause", "a fall in the spoke")
    assert f'[DO] {FEYRE}, the antagonist, is dead: bash tools/gm-plot.sh fail "Struck Off"' in out
