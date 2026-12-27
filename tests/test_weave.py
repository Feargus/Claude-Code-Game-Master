"""Where the plots cross (lib/weave.py): when the agent plot-weaver is asked
(.claude/agents/plot-weaver.md), what it reads, and what becomes of what it writes: a consequence
in both plots, sealed until it happens."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import facts as fact_file
import weave
from consequence_manager import ConsequenceManager, fired_lines
from embedding_store import event_texts
from json_ops import JsonOperations
from note_manager import NoteManager
from plot_manager import PlotManager
from session_manager import SessionManager
from tests.campaign_helpers import no_facts, no_plots, still
from threat_clocks import ThreatClockManager

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / ".claude" / "agents" / "plot-weaver.md"
HOOK = ROOT / ".claude" / "hooks" / "one-view-only.py"

SHOWS = "A crate of pump seals stands on the counter, addressed to the Heirs."
BEHIND = "The Heirs' crate of pump seals was put off at the wrong counter by a tired carter."
CROSSING = {"between": ["The Dry Valve", "Hull Shares"], "triggers": [{"type": "on_location", "match": "The Crown"}],
            "shows": SHOWS, "happens": BEHIND, "holders": ["npc:Yusra Lind", "faction:heirs"],
            "noticed": [{"fact": "The Heirs have lost a crate.", "holders": "street", "truth": "partial"}]}


@pytest.fixture
def ops(tithonus):
    """Two plots that know nothing of each other; something has been played."""
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    for clear in (no_facts, no_plots, still):
        clear(ops.world_state_dir)
    plots = PlotManager(tithonus)
    plots.add("The Dry Valve", "find out who closed the valve", involves=["Yusra Lind"])
    plots.add("Hull Shares", "own the hull", owner="heirs", kind="background")
    ThreatClockManager(tithonus).add_clock("Hull Shares", 3, advance_on="event", plots=["Hull Shares"])
    NoteManager(tithonus).add_fact("The Heirs buy shares through a baker.", check=False, holders=["faction:heirs"], nowhere=True,
                                   plots=["Hull Shares"], sealed=True)
    return ops


def waiting(ops) -> list[dict]:
    return ops.load_json("consequences.json")["active"]


def run(tithonus, tool, *words):
    done = subprocess.run(["bash", str(ROOT / "tools" / tool), *words], capture_output=True, text=True,
                          env=dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus)))
    return done.stdout + done.stderr


# ---------- when it is asked, and what it reads ----------

def test_it_is_asked_when_the_plots_have_moved(ops, tithonus):
    [line] = weave.do_line(ops, "Before your farewell")
    assert line.startswith('[DO] Before your farewell: ask the agent `plot-weaver`, "Weave the plots."')
    weave.weave(ops, {"crossings": []})                                   # nothing crosses: that counts too
    assert weave.do_line(ops) == []
    ThreatClockManager(tithonus).advance("Hull Shares")
    assert weave.do_line(ops)
    weave.weave(ops, {"crossings": [CROSSING]})
    assert weave.do_line(ops) == []
    PlotManager(tithonus).set_stands("The Dry Valve", "Yusra was seen at the valve that night.")
    assert weave.do_line(ops)                                             # it moves without a clock too
    PlotManager(tithonus).end("Hull Shares", "failed", "Nobody sells.")
    assert weave.do_line(ops) == []                                       # one plot alone crosses nothing


def test_until_the_story_begins_no_line_asks_for_it(ops):
    overview = ops.load_json("campaign-overview.json")
    ops.save_json("campaign-overview.json", {k: v for k, v in overview.items() if k != "opened"})
    assert weave.do_line(ops) == []
    ops.save_json("campaign-overview.json", {**overview, "opened": overview["game_time"]})
    assert weave.do_line(ops)


def test_the_end_of_a_session_and_the_brief_ask_for_it(ops, tithonus):
    assert "ask the agent `plot-weaver`" in run(tithonus, "gm-npc.sh", "aim")
    assert "ask the agent `plot-weaver`" in SessionManager(tithonus).get_full_context()


def test_it_reads_the_hidden_parts_and_where_the_character_comes_by(ops, tithonus):
    NoteManager(tithonus).add_fact("Noor drank tea at the Crown.", check=False, holders=["player"], at="The Crown")
    view = weave.view(ops)
    assert "The Heirs buy shares through a baker." in view and "[SEALED]" not in view
    assert "How far it is: done so far: 0 of 3 steps" in view and "Has been at lately: The Crown" in view
    assert "You may write 2 new ones at most." in view
    weave.weave(ops, {"crossings": [CROSSING]})
    assert f"waits until at The Crown: {SHOWS} Behind it: {BEHIND}" in weave.view(ops)


def test_it_knows_the_rooms_and_which_one_the_character_is_in(ops, tithonus):
    """What waits at a building goes off in whatever room of it the character is."""
    SessionManager(tithonus).place_party("The Keel#Landing Canteen")
    view = weave.view(ops)
    assert "Is now at: The Keel#Landing Canteen (what waits at The Keel goes off at once" in view
    assert "    In it: The Keel#Scrubber Plant; The Keel#The Air Bank; " in view


# ---------- what becomes of a crossing ----------

def test_it_waits_in_both_plots_and_nobody_reads_it(ops, tithonus):
    assert weave.weave(ops, {"crossings": [CROSSING]}) == (1, 0)
    [c] = waiting(ops)
    assert c["plots"] == ["The Dry Valve", "Hull Shares"] and c["sealed"] and not c.get("offscreen")
    read = [run(tithonus, "gm-plot.sh", "show", plot) for plot in c["plots"]]
    read += [run(tithonus, "gm-consequence.sh", "list"), SessionManager(tithonus).get_full_context()]
    assert all(f"  {c['id']} waits for: at The Crown" in text and "[SEALED]" in text for text in read[:2])
    assert "[SEALED] (waits for: at The Crown)" in read[2]
    assert not [text for text in read if "pump seals" in text]
    assert event_texts(ops.load_json("consequences.json")) == {}           # and recall doesn't name it
    with pytest.raises(ValueError, match="is sealed"):
        ConsequenceManager(tithonus).edit(c["id"], "Something else happens.")


def test_when_the_character_comes_there_it_has_happened(ops, tithonus):
    weave.weave(ops, {"crossings": [CROSSING]})
    out = run(tithonus, "gm-session.sh", "move", "The Crown", "--takes", "10m")
    behind, there, noticed = fact_file.load(ops)[-3:]
    assert f"[FIRED] c1 {SHOWS.rstrip('.')} — at The Crown" in out and BEHIND not in out
    assert f"what is behind it: {behind['id']} [SEALED]" in out and f"gm-note.sh open {behind['id']}" in out
    assert behind["fact"] == BEHIND and behind["sealed"] and behind["holders"] == ["npc:Yusra Lind", "faction:heirs"]
    assert there["fact"] == SHOWS and "player" in there["holders"] and there["at"] == "location:The Crown"
    assert (there["truth"], there["version_of"]) == ("partial", behind["id"])
    assert noticed["holders"] == ["street"] and "The Heirs have lost a crate." in out
    assert all(f["plots"] == ["The Dry Valve", "Hull Shares"] for f in (behind, there, noticed))


def test_what_happens_elsewhere_the_street_has_seen(ops, tithonus):
    """Any trigger will do; one that doesn't need the character fires off-screen."""
    weave.weave(ops, {"crossings": [{**CROSSING, "triggers": [{"type": "on_clock", "match": "Hull Shares:1"}], "noticed": []}]})
    assert waiting(ops)[0]["offscreen"]
    assert "[SEALED]" in run(tithonus, "gm-plot.sh", "show", "Hull Shares")
    [fired] = ThreatClockManager(tithonus).advance("Hull Shares")["fired"]
    behind, seen = fact_file.load(ops)[-2:]
    assert seen["fact"] == SHOWS and seen["holders"] == ["street"] and behind["sealed"]
    assert SHOWS.rstrip(".") in fired_lines(fired)[0]


@pytest.mark.parametrize("change, says", [
    ({"between": ["Hull Shares"]}, "two plots that are open"), ({"between": ["Hull Shares", "Nothing"]}, "No plot 'Nothing'"),
    ({"triggers": []}, '"triggers" is a list'), ({"triggers": [{"type": "on_location", "match": "Atlantis"}]}, "Atlantis"),
    ({"triggers": [{"type": "on_a_whim", "match": "x"}]}, "Unknown trigger"), ({"shows": ""}, '"shows" says'),
    ({"happens": None}, '"happens" what'), ({"holders": []}, '"holders" lists'), ({"holders": ["player"]}, '"holders" lists'),
    ({"noticed": [{"fact": "A crate is gone.", "holders": "player"}]}, "is the GM's to say"), ({"secret": True}, "it is an object with"),
])
def test_what_a_crossing_must_be(ops, change, says):
    with pytest.raises(ValueError, match=says):
        weave.weave(ops, {"crossings": [CROSSING, {**CROSSING, **change}]})
    assert waiting(ops) == [] and "woven" not in ops.load_json("campaign-overview.json")


def test_there_are_never_many_and_it_takes_back_its_own(ops):
    with pytest.raises(ValueError, match="room for 2"):
        weave.weave(ops, {"crossings": [CROSSING] * 3})
    for _ in range(2):
        weave.weave(ops, {"crossings": [CROSSING] * 2})
    with pytest.raises(ValueError, match="room for 0"):
        weave.weave(ops, {"crossings": [CROSSING]})
    with pytest.raises(ValueError, match="c9 isn't one of yours"):
        weave.weave(ops, {"crossings": [], "drop": ["c9"]})
    assert weave.weave(ops, {"crossings": [CROSSING], "drop": ["c1", "c2"]}) == (1, 2)
    assert [c["id"] for c in waiting(ops)] == ["c3", "c4", "c5"]
    assert [c["id"] for c in ops.load_json("consequences.json")["resolved"]] == ["c1", "c2"]


# ---------- the agent's commands ----------

def test_the_agent_has_the_hook_and_not_the_gms_instructions():
    head = AGENT.read_text(encoding="utf-8").split("---")[1]
    assert "\ntools: Bash\n" in head and "\nomitClaudeMd: true\n" in head
    assert f'$CLAUDE_PROJECT_DIR/.claude/hooks/{HOOK.name}\\" plot-weaver"' in head


def test_the_agents_example_is_a_crossing(ops, tithonus):
    """What it is shown is what the script takes."""
    from location_manager import LocationManager
    from npc_manager import NPCManager
    text = AGENT.read_text(encoding="utf-8")
    example = json.loads(text[text.index("<<'EOF'\n") + 8:text.index("\nEOF")])
    PlotManager(tithonus).add("Ferry Rights", "every ferry pays")
    PlotManager(tithonus).add("The Green Ledger", "find the ledger")
    LocationManager(tithonus).add_location("Cooper's Bend", "below the Keel", "A landing.", exits=[("The Keel", "a ladder")])
    NPCManager(tithonus).create_npc("Tomas Reik", "tram conductor", nowhere=True, aliases=["Tomas"])
    assert example.pop("drop") == ["c31"] and weave.weave(ops, example) == (1, 0)


@pytest.mark.parametrize("command, runs", [
    ("bash tools/gm-plot.sh threads", True), ("bash tools/gm-consequence.sh add --help", True),
    ("bash tools/gm-plot.sh weave <<'EOF'\n{\"crossings\": []}\nEOF", True),
    ("bash tools/gm-plot.sh list", False), ("bash tools/gm-consequence.sh list", False), ("bash tools/gm-note.sh open f1", False),
])
def test_it_runs_these_and_nothing_else(command, runs):
    event = {"tool_name": "Bash", "tool_input": {"command": command}}
    done = subprocess.run([sys.executable, str(HOOK), "plot-weaver"], input=json.dumps(event), capture_output=True, text=True)
    assert done.returncode == (0 if runs else 2)
