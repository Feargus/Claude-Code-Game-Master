"""A whole plot in one form (gm-plot.sh plan, lib/plot_plan.py), and what the scripts say as long as the
character has no main plot."""

import json
import os
import subprocess
from pathlib import Path

import pytest

import facts as fact_file
import news
import plot_plan
import weave
from json_ops import JsonOperations
from plot_manager import PlotError, PlotManager, without_main
from session_manager import SessionManager
from tests.campaign_helpers import no_facts, no_plots, refused, still
from time_manager import TimeManager, parse_time

ROOT = Path(__file__).resolve().parent.parent
BEHIND = "Pell Mardi shut the valve himself, to sell the water twice."
RUMOUR = "The valve in Tank Hall was shut from outside."
MAIN = {
    "name": "The Dry Valve", "kind": "main", "goal": "The Wards have water again.", "stands": "The tanks are dry since noon.",
    "owner": "Pell Mardi", "involves": ["player", "The Crown"],
    "behind": [{"fact": BEHIND, "holders": ["Pell Mardi"]},
               {"fact": "The Heirs shut the valve.", "holders": ["Yusra Lind"], "truth": "wrong", "version_of": "#1"}],
    "branches": [{"if": "Pell Mardi is accused in public", "then": "He names a partner."},
                 {"if": "the water is paid for", "then": "The price doubles the next morning."}],
    "due_in": "2d", "then": "The Wards are cleared.", "signs": [{"after": 2, "fact": RUMOUR, "truth": "partial"}],
    "way_in": {"triggers": [{"type": "on_npc", "match": "Yusra Lind"}], "shows": "Yusra Lind carries an empty can."}}
STOCK = {"channels": [{"name": "the Slate", "how": "on every wall"}],
         "items": [{"on": "the Slate", "text": f"Tea at {n}."} for n in ("two", "three", "four", "five")]}


@pytest.fixture
def ops(tithonus):
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    for clear in (no_facts, no_plots, still):
        clear(ops.world_state_dir)
    ops.save_json("campaign-overview.json", {**ops.load_json("campaign-overview.json"), "game_time": "2189-10-26T05:00"})
    return ops


def run(tithonus, tool, *words):
    return subprocess.run(["bash", str(ROOT / "tools" / tool), *words], capture_output=True, text=True,
                          env=dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus)))


def files(ops):
    return {p.name: p.read_bytes() for p in Path(ops.world_state_dir).iterdir() if p.suffix == ".json"}


# ---------- the form ----------

def test_a_plot_comes_with_all_that_belongs_to_it(ops):
    key, lines = plot_plan.write(ops, MAIN)
    plot = ops.load_json("plots.json")[key]
    assert (plot["kind"], plot["owner"], plot["involves"], plot["stands"]) == ("main", "npc:Pell Mardi", ["location:The Crown"], MAIN["stands"])
    truth, wrong = [f for f in fact_file.load(ops) if key in (f.get("plots") or [])]
    assert (truth["fact"], truth["holders"]) == (BEHIND, ["npc:Pell Mardi"]) and "at" not in truth
    assert (wrong["truth"], wrong["version_of"], wrong["holders"]) == ("wrong", truth["id"], ["npc:Yusra Lind"])
    clock = ops.load_json("threat-clocks.json")[key]
    assert (clock["max"], clock["due_at"], clock["plots"]) == (4, "2189-10-28T05:00", [key])
    waits = {c["consequence"]: c for c in ops.load_json("consequences.json")["active"]}
    assert all(c["plots"] == [key] for c in waits.values()) and len(waits) == 5
    assert waits["The Wards are cleared."]["triggers"] == [{"type": "on_clock", "match": f"clock:{key}:4"}]
    sign = waits[RUMOUR]
    assert sign["triggers"] == [{"type": "on_clock", "match": f"clock:{key}:2"}] and sign["offscreen"]
    assert sign["effects"] == [{"type": "fact", "holders": ["street"], "truth": "partial", "version_of": truth["id"]}]
    assert waits["He names a partner."]["triggers"] == [{"type": "on_fact", "match": "Pell Mardi is accused in public"}]
    assert waits["Yusra Lind carries an empty can."]["triggers"] == [{"type": "on_npc", "match": "npc:Yusra Lind"}]
    assert lines[0] == "  Its clock is due 05:00, Wednesday, 28 October 2189" and "branches" in lines[1] and "way in" in lines[1]


def test_a_side_plot_needs_only_a_name_and_a_goal(ops):
    key, lines = plot_plan.write(ops, {"name": "The Quiet Choir", "kind": "side", "goal": "They sing again."})
    assert ops.load_json("plots.json")[key]["kind"] == "side" and lines == []
    assert key not in (ops.load_json("threat-clocks.json") or {})


def test_it_can_come_to_a_head_at_a_certain_time(ops):
    key, lines = plot_plan.write(ops, {**MAIN, "due_in": "", "due": "2189-10-31 20:00", "steps": 3})
    assert ops.load_json("threat-clocks.json")[key]["due_at"] == "2189-10-31T20:00" and "due 20:00, Saturday" in lines[0]
    both = refused(plot_plan.write, ops, {**MAIN, "name": "Hull Shares", "kind": "side", "due": "2189-10-31 20:00"})
    assert "due" in both and "Hull Shares" not in ops.load_json("plots.json")


def test_a_clock_moved_by_hand_has_no_due_time(ops):
    key, _ = plot_plan.write(ops, {"name": "The Quiet Choir", "kind": "side", "goal": "They sing again.", "steps": 2, "then": "They scatter."})
    clock = ops.load_json("threat-clocks.json")[key]
    assert (clock["advance_on"], clock["max"]) == ("event", 2) and "due_at" not in clock


@pytest.mark.parametrize("change, says", [
    ({"kind": "mystery"}, '"kind" is "main"'), ({"gaol": "x"}, "No field gaol"), ({"stands": ""}, 'Give "stands"'),
    ({"behind": []}, 'Give "behind"'), ({"signs": []}, 'Give "signs"'), ({"then": ""}, 'Give "then"'),
    ({"branches": MAIN["branches"][:1]}, "One way is no choice"), ({"branches": [{"if": "x"}, {"then": "y"}]}, '"branches" is a list'),
    ({"behind": [{"fact": BEHIND}]}, "each with who knows it"), ({"due_in": ""}, "Give what moves it"),
    ({"steps": 9}, '"steps" is how many'), ({"signs": [{"after": 4, "fact": RUMOUR}]}, '"signs" is a list'),
    ({"way_in": {"news": "x"}}, '"way_in" is where'), ({"due_in": "soon"}, '"due_in": '),
    ({"owner": "Nobody Here"}, '"name": No '), ({"behind": [{"fact": BEHIND, "holders": ["Nobody Here"]}]}, '"behind": fact #1: '),
    ({"way_in": {"triggers": [{"type": "on_npc", "match": "Nobody Here"}], "shows": "x"}}, '"way_in": '),
    ({"way_in": {"on": "the Heliograph", "text": "No water."}}, 'no channel "the Heliograph"')])
def test_what_is_wrong_is_said_and_nothing_is_recorded(ops, change, says):
    news.write(ops, STOCK)
    before = files(ops)
    said = refused(plot_plan.write, ops, {**MAIN, **change})
    assert says in said and said.endswith("Nothing was recorded.")
    assert files(ops) == before


def test_it_can_come_in_by_the_news_before_everything_else(ops, tithonus):
    news.write(ops, STOCK)
    key, _ = plot_plan.write(ops, {**MAIN, "way_in": {"on": "the Slate", "text": "No water in the Wards until further notice."}})
    said = [f for f in fact_file.load(ops) if f["holders"] == ["street"]]
    assert [(f["fact"], f["truth"], f["plots"]) for f in said] == [("No water in the Wards until further notice.", "partial", [key])]
    news.write(ops, {"items": STOCK["items"]})                                    # a new stock doesn't lose it
    TimeManager(tithonus).set_time(parse_time("2189-10-26 05:10"))
    assert any("No water in the Wards" in line for line in news.along(ops))
    assert fact_file.by_id(fact_file.load(ops), said[0]["id"])["holders"] == ["street", "player"]
    assert not any("No water" in line for line in news.read(ops, 4))              # nothing comes twice


# ---------- one main plot, and the time without one ----------

def test_there_is_never_more_than_one_main_plot_and_each_follows_the_last(ops, tithonus):
    plots = PlotManager(tithonus)
    plot_plan.write(ops, MAIN)
    with pytest.raises(PlotError, match="'The Dry Valve' is the main plot, and there is never more than one"):
        plots.add("Hull Shares", "own the hull", kind="main")
    plots.end("The Dry Valve", "failed", "The Wards are empty.")
    plots.add("Hull Shares", "own the hull", kind="main")
    assert plots.plots()["Hull Shares"]["follows"] == "The Dry Valve"


def test_the_gm_is_reminded_until_there_is_a_new_one(ops, tithonus):
    plot_plan.write(ops, MAIN)
    assert without_main(ops) == []
    done = run(tithonus, "gm-plot.sh", "complete", "The Dry Valve", "The water runs.").stdout
    assert done.splitlines()[-1].startswith("[DO] That was the main plot.") and "`gm-plots`" in done
    line = "[DO] The character has no main plot since Monday, 26 October 2189 (The Dry Valve, completed)."
    assert line in SessionManager(tithonus).get_full_context()
    side = run(tithonus, "gm-plot.sh", "plan", json.dumps({"name": "The Quiet Choir", "kind": "side", "goal": "They sing again."})).stdout
    assert side.startswith("[SUCCESS] Plot The Quiet Choir (side)\n") and "[CHECK] Is the character in it already?" in side
    assert without_main(ops)
    assert "[DO]" not in run(tithonus, "gm-plot.sh", "complete", "The Quiet Choir", "They sing.").stdout
    PlotManager(tithonus).add("Hull Shares", "own the hull", kind="main")
    assert without_main(ops) == []


def test_while_a_world_is_made_nothing_reminds(ops):
    overview = ops.load_json("campaign-overview.json")
    ops.save_json("campaign-overview.json", {k: v for k, v in overview.items() if k != "opened"})
    assert without_main(ops) == []


# ---------- what the plot-weaver reads for its ideas ----------

def test_the_weaver_sees_what_the_last_plot_left_and_who_is_new_to_the_character(ops, tithonus):
    plot_plan.write(ops, MAIN)
    view = weave.view(ops)
    truth = next(f["id"] for f in fact_file.load(ops) if f["fact"] == BEHIND)
    assert f"{BEHIND} ({truth}; known to Pell Mardi)" in view and "The character has no main plot" not in view
    assert "Has hardly met so far in this story: " in view and "Hasn't been to so far: " in view
    PlotManager(tithonus).end("The Dry Valve", "completed", "The water runs.")
    view = weave.view(ops)
    assert 'The character has no main plot. The last one, "The Dry Valve", has succeeded: The water runs.' in view
    assert BEHIND in view.split("What the character never learned of it:")[1]
