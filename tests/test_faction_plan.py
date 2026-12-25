"""The agent who decides for a faction makes its plan (.claude/agents/faction.md), the first one and
each that replaces it: when it is asked for, what the faction knows of how the last one ended, and
what the script makes of the plan (lib/faction_plan.py)."""

import json
from pathlib import Path

import pytest

from lib import faction_decisions as fd
from lib import faction_plan as fp
from lib import faction_rules as fr
from lib import facts as fact_file
from lib import rule_bag
from lib.factions import FactionManager
from lib.json_ops import JsonOperations
from lib.mind import mind
from lib.note_manager import NoteManager
from lib.plot_manager import PlotManager
from lib.threat_clocks import ThreatClockManager
from tests.campaign_helpers import bare_factions, with_plans

M = "meridian-group"
ASK = "ask the agent `faction`, \"You decide for Meridian Group.\""
HOW = "Meridian Group lends the guards money, until enough of them owe it a favour."
PLAN = {"name": "Guards in Debt", "goal": "The guards at the Well do what Meridian Group says.", "plan": HOW,
        "steps": 3, "signs": [{"after": 1, "fact": "Someone lends money to the guards at the Well.", "truth": "partial"}],
        "then": "At the Well the guards look away when Meridian Group's crates come through."}


@pytest.fixture
def ops(tithonus):
    """Meridian Group is after the guard posts."""
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    bare_factions(ops.world_state_dir)
    with_plans(ops.world_state_dir)
    FactionManager(ops).create("Meridian Group", "A security firm.", aliases=["Meridian"])
    rule_bag.set_owed(ops, fr.BAG, "world", [], "a test")
    PlotManager(tithonus).add("Hostile Takeover", "own every guard post", owner="Meridian", kind="background")
    return ops


@pytest.fixture
def beaten(ops, tithonus):
    """And now it can't have them any more."""
    PlotManager(tithonus).end("Hostile Takeover", "failed", "Noor told the Concord, and nobody knows it was her.")
    return ops


# ---------- when it is asked for ----------

def test_a_faction_whose_plan_is_over_is_asked_for_the_next_one(ops, tithonus):
    assert fr.owed_lines(ops) == []
    PlotManager(tithonus).end("Hostile Takeover", "completed", "Every guard post is theirs.")
    assert fr.owed_lines(ops) == [f"[DO] Meridian Group needs a plan: {ASK} (how: gm-factions)",
                                  "  What they are after then: bash tools/gm-plot.sh list"]
    assert fp.write(ops, "Meridian", PLAN) == "Meridian Group"
    assert fr.owed_lines(ops) == []
    with pytest.raises(ValueError, match="has a plan already"):
        fp.write(ops, "Meridian", {**PLAN, "name": "Second Thoughts"})


def test_a_new_faction_is_asked_too_once_the_campaign_is_open(ops):
    fid = FactionManager(ops).create("The Glass Choir", "They sing for the drowned.")
    assert fr.owed_lines(ops)[0].startswith("[DO] The Glass Choir needs a plan: ask the agent `faction`")
    view = mind(ops, f"faction:{fid}")
    assert "It has no plan yet, only what drives it." in view and "It needs a plan. That comes first" in view
    overview = ops.load_json("campaign-overview.json")
    ops.save_json("campaign-overview.json", {k: v for k, v in overview.items() if k != "opened"})
    assert fr.owed_lines(ops) == []


def test_not_as_long_as_it_has_another(ops, tithonus):
    PlotManager(tithonus).add("Quiet Money", "wash what they earn", owner="Meridian", kind="background")
    PlotManager(tithonus).end("Hostile Takeover", "failed", "The Concord keeps its posts.")
    assert fr.owed_lines(ops) == [] and fp.after(ops, "Hostile Takeover") == []


def test_it_is_asked_once_for_the_plan_and_its_turns(beaten):
    rule_bag.set_owed(beaten, fr.BAG, "world", [{"kind": M, "at": "2189-06-20T10:00"}], "a test")
    assert fr.owed_lines(beaten)[0].startswith(
        f"[DO] 1 faction turn and 1 plan are owed: {ASK}, then bash tools/gm-faction.sh turn")
    view = mind(beaten, f"faction:{M}")
    assert view.index("It needs a plan. That comes first") < view.index("It has one turn to decide.")
    fp.write(beaten, "Meridian", PLAN)
    fd.decide(beaten, "Meridian", {"action": "build", "power": "Covert"})
    assert "It needs a plan" not in mind(beaten, f"faction:{M}")
    assert fr.owed_lines(beaten)[0].startswith("[DO] Meridian Group owes a turn")


def test_the_gm_sees_to_it_that_the_faction_knows_how_it_failed(beaten, tithonus):
    check, how, ask, _ = fp.after(beaten, "Hostile Takeover")
    assert check.startswith("[CHECK] Does Meridian Group know how it ended?") and check.endswith("In this plot: nothing.")
    assert f"--holders faction:{M} --plot \"Hostile Takeover\"" in how and ask.startswith("[DO] Meridian Group needs a plan")
    fid = NoteManager(tithonus).add_fact("The Concord has doubled the pay at every guard post.", check=False,
                                         holders=[f"faction:{M}"], plots=["Hostile Takeover"])
    assert fp.after(beaten, "Hostile Takeover")[0].endswith(f"{fid} The Concord has doubled the pay at every guard post.")


def test_its_view_says_how_it_ended_and_not_what_only_the_gm_knows(beaten):
    view = mind(beaten, f"faction:{M}")
    assert "Its plan \"Hostile Takeover\" has failed. What it was after: own every guard post" in view
    assert "nobody knows it was her" not in view


# ---------- what the script makes of it ----------

def test_the_gm_reads_what_it_is_after_and_not_how(beaten, tithonus):
    fp.write(beaten, "Meridian", PLAN)
    plot = beaten.load_json("plots.json")["Guards in Debt"]
    assert (plot["owner"], plot["kind"], plot["follows"]) == (f"faction:{M}", "background", "Hostile Takeover")
    assert plot["involves"] == ["location:The Well"]
    shown = PlotManager(tithonus).show("Guards in Debt")
    for text in (PLAN["goal"], PLAN["signs"][0]["fact"], PLAN["then"], "clock Guards in Debt at 0/3", "[SEALED]"):
        assert text in shown
    assert HOW not in shown and HOW in mind(beaten, f"faction:{M}")


def test_what_waits_on_its_steps_comes_out_as_they_succeed(beaten, tithonus):
    fp.write(beaten, "Meridian", PLAN)
    plan = fact_file.load(beaten)[-1]
    ThreatClockManager(tithonus).advance("Guards in Debt")
    heard = fact_file.load(beaten)[-1]
    assert heard["fact"] == PLAN["signs"][0]["fact"]
    assert (heard["holders"], heard["truth"], heard["version_of"]) == (["street"], "partial", plan["id"])
    ThreatClockManager(tithonus).advance("Guards in Debt", 2)
    done = fact_file.load(beaten)[-1]
    assert done["fact"] == PLAN["then"] and done["holders"] == ["public"] and "truth" not in done


@pytest.mark.parametrize("change, says", [
    ({"goal": ""}, '"goal"'), ({"plan": None}, '"plan"'), ({"then": " "}, '"then"'), ({"steps": 1}, '"steps"'),
    ({"steps": "3"}, '"steps"'), ({"signs": []}, "at least one"), ({"power": "Covert"}, "No field power"),
    ({"signs": [{**PLAN["signs"][0], "after": 3}]}, "1 to 2"),
    ({"signs": [{**PLAN["signs"][0], "holders": "npc:Nobody"}]}, "Nobody"),
    ({"name": "Guards in Debt to the Group"}, "one to three words"), ({"name": "hostile takeover"}, "another name"),
    ({"action": "build"}, "gm-faction.sh decide"),
])
def test_what_a_plan_must_say(beaten, change, says):
    before = beaten.load_json("plots.json")
    with pytest.raises(ValueError, match=says):
        fp.write(beaten, "Meridian", {**PLAN, **change})
    assert beaten.load_json("plots.json") == before


def test_a_plan_is_recorded_as_a_whole_or_not_at_all(beaten, monkeypatch):
    from consequence_manager import ConsequenceManager
    files = {p.name: p.read_bytes() for p in beaten.world_state_dir.iterdir() if p.is_file()}
    monkeypatch.setattr(ConsequenceManager, "add_consequence", lambda *args, **kwargs: "")
    with pytest.raises(ValueError):
        fp.write(beaten, "Meridian", PLAN)
    assert {p.name: p.read_bytes() for p in beaten.world_state_dir.iterdir() if p.is_file()} == files


def test_the_agents_example_is_a_plan(beaten):
    """What it is shown is what the script takes."""
    agent = Path(__file__).resolve().parent.parent / ".claude" / "agents" / "faction.md"
    text = agent.read_text(encoding="utf-8")
    text = text[text.index("gm-faction.sh plan"):]
    assert fp.write(beaten, "Meridian", json.loads(text[text.index("<<'EOF'\n") + 8:text.index("\nEOF")])) == "Meridian Group"
