"""The news (lib/news.py): what the agent who writes it knows (.claude/agents/newsmonger.md), what
is taken from it, and how a piece of it reaches the character."""

import json
import random
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from lib import facts as fact_file
from lib import news
from lib.game_time import STORED_FORMAT
from lib.json_ops import JsonOperations
from lib.mind import mind
from lib.note_manager import NoteManager
from tests.campaign_helpers import no_facts, still, with_plans

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / ".claude" / "agents" / "newsmonger.md"
HOOK = ROOT / ".claude" / "hooks" / "one-view-only.py"

LAMP = "A bilge boat with no lamp lay at the Well in the small hours."
CHANNELS = [{"name": "the Slate", "how": "adverts that slide over the time on every wrist"},
            {"name": "Kettle Radio", "how": "on over the counter in every canteen"}]


@pytest.fixture
def ops(tithonus):
    """The street talks about a boat; the wardens know something, and Noor knows something."""
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    no_facts(ops.world_state_dir)
    still(ops.world_state_dir)
    with_plans(ops.world_state_dir)
    notes = NoteManager(tithonus)
    for text, holders in ((LAMP, ["street"]), ("The wardens lost a crate of passes.", ["faction:wardens"]),
                          ("Bread is short in the Keel.", ["street", "player"]), ("The Concord has voted.", ["public"])):
        notes.add_fact(text, check=False, holders=holders, nowhere=True)
    return ops


def boat(ops) -> str:
    return fact_file.load(ops)[0]["id"]


def stock(ops, n: int = 9, **more) -> dict:
    """One piece about the boat, and `n` made up."""
    return {"channels": CHANNELS, "items": [
        {"on": "Kettle Radio", "from": [boat(ops)], "text": "Who sleeps without a lamp, my loves?"},
        *({"on": "the slate", "text": f"Curtains, now {i + 2} scrip."} for i in range(n))], **more}


def at(ops, when: str) -> None:
    ops.save_json("campaign-overview.json", {**ops.load_json("campaign-overview.json"), "game_time": when})


def day(ops) -> datetime:
    return datetime.strptime(ops.load_json("campaign-overview.json")["game_time"], STORED_FORMAT)


# ---------- who writes it, and when ----------

def test_who_writes_it_knows_what_the_street_knows_and_nothing_else(ops):
    view = news.view(ops)
    known = view.index("everybody knows it")
    assert known < view.index("The Concord has voted.") < view.index("Being said by those who live there") < view.index(LAMP)
    assert "crate of passes" not in view                          # a faction's own
    assert "Bread is short" not in view                           # no news to Noor
    assert "Nothing is on record yet of what carries the news there" in view
    assert "Write 10 items: 2 of what is being said" in view
    news.write(ops, stock(ops))
    view = news.view(ops)
    assert "- the Slate: adverts that slide" in view and "- Kettle Radio: Who sleeps without a lamp" in view


def test_a_new_stock_is_asked_for_each_day_and_when_it_runs_out(ops):
    [line] = news.do_line(ops)
    assert line.startswith('[DO] Fresh news is due: ask the agent `newsmonger`, "Write the news."')
    news.write(ops, stock(ops))
    assert news.do_line(ops) == []
    news.read(ops, 7)
    assert news.do_line(ops)                                      # three are left
    news.write(ops, {"items": stock(ops)["items"][1:]})
    assert news.do_line(ops) == []
    at(ops, (day(ops) + timedelta(days=1)).strftime(STORED_FORMAT))
    assert news.do_line(ops)
    overview = ops.load_json("campaign-overview.json")
    ops.save_json("campaign-overview.json", {k: v for k, v in overview.items() if k != "opened"})
    assert news.do_line(ops) == []                                # the campaign isn't open yet


@pytest.mark.parametrize("change, says", [
    ({"items": []}, "one JSON object"), ({"channels": []}, "Say first what carries the news"),
    ({"channels": [{"name": "the Slate"}]}, "A channel is"),
    ({"items": [{"on": "the Heliograph", "text": "Tea at five."}]}, 'no channel "the Heliograph"'),
    ({"items": [{"on": "the Slate", "text": ""}]}, "a line or two"),
    ({"items": [{"on": "the Slate", "text": "Tea at five.", "from": ["f2"]}]}, "f2 isn't among"),
    ({"items": [{"on": "the Slate", "text": "Yusra Lind has won a hen."}]}, "somebody in it exists"),
    ({"items": [{"on": "the Slate", "text": "Noor Halvorsen has won a hen."}]}, "somebody in it exists"),
])
def test_what_the_news_must_be(ops, change, says):
    with pytest.raises(ValueError, match=says) as error:
        news.write(ops, {**stock(ops), **change})
    assert news.load(ops)["items"] == [] and "Yusra" not in str(error.value)


# ---------- how it reaches the character ----------

def test_what_the_character_has_seen_they_know(ops):
    news.write(ops, stock(ops))
    lines = news.read(ops, 10)
    assert lines[0] == "[SUCCESS] In the news:" and lines.count("  Kettle Radio (on over the counter in every canteen):") == 1
    assert f"    Who sleeps without a lamp, my loves? [on record: {boat(ops)}]" in lines
    assert "    Curtains, now 2 scrip." in lines
    fact = fact_file.load(ops)[0]
    assert fact["holders"] == ["street", "player"]
    assert LAMP not in news.view(ops).split("What was in the news last")[0]           # it has been in the news
    assert news.read(ops)[0].startswith("[DO] Nothing is left that nobody has seen")


def test_what_is_said_of_their_own_deeds_they_know_better(ops, tithonus):
    notes = NoteManager(tithonus)
    truth = notes.add_fact("Noor Halvorsen cut the pump line.", check=False, holders=["player"], nowhere=True)
    said = notes.add_fact("A woman in a harness cut the pump line.", check=False, holders=["street"], nowhere=True,
                          truth="partial", version_of=truth)
    news.write(ops, {"channels": CHANNELS, "items": [{"on": "the Slate", "from": [said], "text": "WHO CUT THE LINE?"}]})
    assert "WHO CUT THE LINE?" in "\n".join(news.read(ops, 1))
    assert fact_file.load(ops)[-1]["holders"] == ["street"]


def test_a_piece_comes_along_every_few_hours(ops):
    assert news.along(ops) == []                                  # nothing is written yet
    news.write(ops, stock(ops))
    start = day(ops)
    due = datetime.strptime(news.load(ops)["next"], STORED_FORMAT)
    assert news.EVERY[0] <= (due - start).total_seconds() / 60 <= news.EVERY[1]
    assert news.along(ops) == []
    at(ops, due.strftime(STORED_FORMAT))
    lines = news.along(ops, random.Random(1))
    assert lines[0].startswith("[DO] The news comes along") and 1 <= sum(line.startswith("    ") for line in lines) <= 2
    assert news.along(ops) == []                                  # and the next one only hours later


def test_it_comes_with_a_journey_or_as_time_passes(ops, tithonus):
    def run(*words):
        import os
        return subprocess.run(["bash", str(ROOT / "tools" / words[0]), *words[1:]], capture_output=True, text=True,
                              env=dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus))).stdout
    news.write(ops, stock(ops))
    out = run("gm-time.sh", "advance", "6h", "--through")
    assert out.count("[DO] The news comes along") == 1
    ops.save_json(news.FILE, {**news.load(ops), "next": ""})
    out = run("gm-session.sh", "move", "The Crown", "--takes", "30m")
    assert out.count("[DO] The news comes along") == 1
    assert out.index("The way:") < out.index("[DO] The news comes along") < out.index("The Crown: ")


def test_people_have_caught_some_of_it(ops):
    news.write(ops, stock(ops, 11))
    people = list(ops.load_json("npcs.json"))
    caught = {who: news.caught(ops, who) for who in people}
    assert all(len(found) <= news.CAUGHT for found in caught.values()) and len({tuple(found) for found in caught.values()}) > 1
    who = next(who for who in people if caught[who])
    assert f"What you have caught of the news lately:\n- {caught[who][0]}" in mind(ops, who)


# ---------- the agent's two commands ----------

def test_the_agent_has_the_hook_and_not_the_gms_instructions():
    head = AGENT.read_text(encoding="utf-8").split("---")[1]
    assert "\ntools: Bash\n" in head and "\nomitClaudeMd: true\n" in head
    assert f'$CLAUDE_PROJECT_DIR/.claude/hooks/{HOOK.name}\\" newsmonger"' in head


def test_the_agents_example_is_news(ops):
    """What it is shown is what the script takes."""
    text = AGENT.read_text(encoding="utf-8")
    example = json.loads(text[text.index("<<'EOF'\n") + 8:text.index("\nEOF")])
    for item, fact in zip(example["items"], ("The Concord has voted.", LAMP), strict=False):
        item["from"] = [next(f["id"] for f in fact_file.load(ops) if f["fact"] == fact)]
    assert news.write(ops, example) == 3


@pytest.mark.parametrize("command, runs", [
    ("bash tools/gm-news.sh view", True), ("bash tools/gm-news.sh write <<'EOF'\n{\"items\": []}\nEOF", True),
    ("bash tools/gm-news.sh list", False), ("bash tools/gm-session.sh context", False),
    ("bash tools/gm-news.sh view; bash tools/gm-plot.sh list", False),
])
def test_it_runs_these_and_nothing_else(command, runs):
    event = {"tool_name": "Bash", "tool_input": {"command": command}}
    done = subprocess.run([sys.executable, str(HOOK), "newsmonger"], input=json.dumps(event), capture_output=True, text=True)
    assert done.returncode == (0 if runs else 2)
