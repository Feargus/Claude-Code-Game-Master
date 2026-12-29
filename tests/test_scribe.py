"""Whether anything got lost: the hook that writes the story along while it is told
(.claude/hooks/story.py), when the agent scribe is asked to compare it with the records
(.claude/agents/scribe.md), and what it reads then (lib/scribe.py)."""

import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

import facts as fact_file
import scribe
from items import add_to_place
from json_ops import JsonOperations
from note_manager import NoteManager
from tests.campaign_helpers import no_facts, no_plots, still

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / ".claude" / "agents" / "scribe.md"
HOOKS = ROOT / ".claude" / "hooks"
SESSION = "0b1c-22"
DONE = "bash tools/gm-session.sh story done"


def heading(day: date) -> str:
    return f"## {day.day} {day:%B %Y}"


TODAY = heading(date.today())
LAKE = """The lamps swing over the bare mud of the Lake Bed. Inspector Solt climbs down after you.

Lake Bed · Tuesday, 23 June 2189 · 00:50 · 20 scrip"""


@pytest.fixture
def ops(tithonus):
    """A campaign in play, in the session SESSION; nothing has been recorded yet."""
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    for clear in (no_facts, no_plots, still):
        clear(ops.world_state_dir)
    (Path(tithonus) / "sessions").mkdir(exist_ok=True)
    (Path(tithonus) / "sessions" / SESSION).write_text("tithonus", encoding="utf-8")
    return ops


def world(ops) -> Path:
    return Path(ops.world_state_dir).parent.parent


def story(ops) -> str:
    path = Path(ops.world_state_dir) / "story.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def hook(ops, event: str, text: str = "", session: str = SESSION) -> None:
    """What Claude Code hands to the hook. It prints nothing, since the GM would read it."""
    given = {"session_id": session, "hook_event_name": event, "prompt" if event == "UserPromptSubmit" else "last_assistant_message": text}
    done = subprocess.run([sys.executable, str(HOOKS / "story.py")], input=json.dumps(given), capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(world(ops))})
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def turn(ops, typed: str, said: str, session: str = SESSION) -> None:
    hook(ops, "UserPromptSubmit", typed, session)
    hook(ops, "Stop", said, session)


def tell(ops, turns: int, said: str = LAKE) -> None:
    """So many turns more in the story's file."""
    with (Path(ops.world_state_dir) / "story.md").open("a", encoding="utf-8") as file:
        file.write("".join(f"> I look around\n> and down\n\n{said}\n\n" for _ in range(turns)))


# ---------- the story, written along ----------

def test_the_story_is_written_along(ops):
    turn(ops, "I climb down", "The mud gives way.")
    turn(ops, "I say:\n\"Who is there?\"", "Nobody answers.")
    assert story(ops) == (f"# Tithonus\n\n{TODAY}\n\n> I climb down\n\nThe mud gives way.\n\n"
                          "> I say:\n> \"Who is there?\"\n\nNobody answers.\n")


def test_each_day_has_its_heading(ops):
    yesterday = heading(date.today() - timedelta(days=1))
    (Path(ops.world_state_dir) / "story.md").write_text(f"# Tithonus\n\n{yesterday}\n\nYou wake.\n", encoding="utf-8")
    turn(ops, "I get up", "It is cold.")
    turn(ops, "I sit down again", "It is warmer.")
    assert [line for line in story(ops).splitlines() if line.startswith("#")] == ["# Tithonus", yesterday, TODAY]


def test_the_games_own_commands_are_no_part_of_it(ops):
    turn(ops, "/gm inventory", "A head torch, a harness.")
    assert story(ops) == ""
    turn(ops, "I go on", "The hatch is open.")
    assert "torch" not in story(ops) and "> I go on" in story(ops)


def test_an_agents_report_is_no_part_of_it(ops):
    """Claude Code hands it to the GM as a prompt, and what somebody hides or lies about stands in it."""
    hook(ops, "UserPromptSubmit", "I ask Bram where he was")
    hook(ops, "UserPromptSubmit", '<agent-message from="a95a3a">\n[Subagent hand-back] ...\n  (OoC: a lie: he was at the valve.)\n</agent-message>')
    hook(ops, "UserPromptSubmit", "[SYSTEM NOTIFICATION - NOT USER INPUT]\n<task-notification>\n</task-notification>")
    hook(ops, "Stop", '"At home," says Bram.')
    assert story(ops).endswith('> I ask Bram where he was\n\n"At home," says Bram.\n')
    hook(ops, "UserPromptSubmit", "/gm end")
    hook(ops, "UserPromptSubmit", '<agent-message from="b11">\nWoven.\n</agent-message>')
    hook(ops, "Stop", "The story rests here.")
    assert "rests" not in story(ops) and "Woven" not in story(ops)


def test_what_was_typed_before_an_interruption_stands_with_the_next_answer(ops):
    hook(ops, "UserPromptSubmit", "I open the hatch")
    turn(ops, "No, I listen at it first", "Water.")
    assert "> I open the hatch\n\n> No, I listen at it first\n\nWater.\n" in story(ops)
    hook(ops, "Stop", "Still water.")
    assert story(ops).count("I open the hatch") == 1
    hook(ops, "UserPromptSubmit", "/gm end")
    turn(ops, "No, I go on", "The water rises.")
    assert story(ops).endswith("> No, I go on\n\nThe water rises.\n") and "/gm" not in story(ops)


def test_nothing_is_written_before_the_story_begins(ops):
    turn(ops, "1", "Which campaign?", session="another")                        # this session has chosen none
    overview = ops.load_json("campaign-overview.json")
    ops.save_json("campaign-overview.json", {k: v for k, v in overview.items() if k != "opened"})
    turn(ops, "Yes, that's her", "Then this is her sheet.")                     # the interview
    assert story(ops) == ""
    ops.save_json("campaign-overview.json", overview)                           # begun while the GM answers
    hook(ops, "Stop", "Rain on the roof.")
    assert story(ops).endswith(f"{TODAY}\n\nRain on the roof.\n")


def test_a_broken_event_disturbs_nothing(ops):
    for given in ("", "{}", '{"session_id": "../../x", "hook_event_name": "Stop"}'):
        done = subprocess.run([sys.executable, str(HOOKS / "story.py")], input=given, capture_output=True, text=True,
                              env={**os.environ, "GM_WORLD_STATE_BASE": str(world(ops))})
        assert (done.returncode, done.stdout, done.stderr) == (0, "", ""), given
    waiting = world(ops) / "sessions" / f"{SESSION}.typed"
    waiting.write_text('"I open the ha', encoding="utf-8")                       # cut off while it was written
    hook(ops, "Stop", "Water.")
    turn(ops, "I listen", "Nothing.")
    assert story(ops).endswith(f"{TODAY}\n\n> I listen\n\nNothing.\n")


# ---------- when the scribe is asked ----------

def test_it_is_asked_whenever_something_new_has_been_told(ops):
    assert scribe.do_line(ops, "Before your farewell") == []                    # no story yet
    tell(ops, 1)
    [line] = scribe.do_line(ops, "Before your farewell")
    assert line.startswith('[DO] Before your farewell: ask the agent `scribe`, "Look whether anything got lost."')
    assert scribe.done(ops) == 1
    assert scribe.do_line(ops, "Before your farewell") == []
    tell(ops, 2)
    assert scribe.do_line(ops, "Before your farewell")


def test_a_story_that_the_player_has_shortened_is_new_again(ops):
    tell(ops, 20)
    scribe.done(ops)
    (Path(ops.world_state_dir) / "story.md").unlink()
    tell(ops, 12)
    assert scribe.turns(scribe.unread(ops)) == 12


# ---------- what it reads ----------

def test_it_reads_the_new_part_and_what_is_on_record_of_it(ops):
    tell(ops, 1, "Yusra Lind is waiting in the East Pavilion.")
    scribe.done(ops)
    tell(ops, 1)
    text = scribe.view(ops)
    assert "swing over the bare mud" in text and "is waiting in the East Pavilion" not in text
    places, npcs = ops.load_json("locations.json"), ops.load_json("npcs.json")
    for room in ("The Arbor#Lake Bed", "The Arbor#Drain Sump", "The Arbor"):    # she stands in the one, and sees the site
        assert f"- {room}: {places[room]['description']}" in text
    assert f"- The Crown: {places['The Crown']['description']}" not in text
    assert f"    role: {npcs['Inspector Maren Solt']['identity']['role']}" in text and "\n- Yusra Lind\n" not in text
    assert "- Noor Halvorsen\n" in text and text.endswith(f"With your list ready: {DONE}")


def test_things_hidden_at_a_place_are_there(ops):
    add_to_place(ops, "The Arbor#Lake Bed", "Ring: silver", concealed=True, where="under the mud")
    tell(ops, 1)
    assert "    Hidden here, found only by looking: Ring (silver), under the mud" in scribe.view(ops)


def test_it_reads_the_facts_that_are_new_or_concern_what_comes_up(ops):
    notes = NoteManager(str(world(ops)))

    def fact(text: str, **more) -> str:
        return notes.add_fact(text, check=False, holders=["player"], **{"nowhere": True, **more})
    at_the_lake, solts, hers, elsewhere = (
        fact("The pump is broken.", nowhere=False, at="The Arbor#Lake Bed"), fact("Solt has a scar."), fact("Noor owes 40 scrip."),
        fact("Yusra Lind sells water."))
    tell(ops, 1)
    scribe.done(ops)
    tell(ops, 1)
    new = fact("Pell Mardi has gone.")
    sealed = fact("Solt took the money.", sealed=True)
    notes.set_attitude("npc:Inspector Maren Solt", "wary, tired", "player")
    text = scribe.view(ops)
    for fid in (at_the_lake, solts, hers, new):
        assert f"({fid}; " in text, fact_file.by_id(fact_file.load(ops), fid)
    for fid in (elsewhere, sealed):
        assert f"({fid}; " not in text
    assert "took the money" not in text and "wary" not in text


def test_what_is_still_to_come_isnt_called_missing(ops):
    ops.save_json("consequences.json", {"active": [
        {"id": "c1", "consequence": "Solt comes for the key", "triggers": [{"type": "on_time", "match": "2189-06-23 06:00"}]},
        {"id": "c2", "consequence": "Two plots cross", "sealed": True, "triggers": [{"type": "on_npc", "match": "npc:Yusra Lind"}]}],
        "resolved": []})
    tell(ops, 1)
    text = scribe.view(ops)
    assert ": Solt comes for the key." in text and "Two plots cross" not in text


def test_a_long_story_comes_in_parts(ops, monkeypatch):
    monkeypatch.setattr(scribe, "PART", 3000)
    tell(ops, 12, LAKE * 3)
    first = scribe.view(ops)
    assert first.startswith("Part 1 of ") and first.endswith("Go on: bash tools/gm-session.sh story 2")
    many = int(first.split()[3].rstrip("."))
    parts = [scribe.view(ops, n) for n in range(1, many + 1)]
    assert parts[-1].endswith(DONE) and all(len(part) < 3500 for part in parts)
    assert sum(part.count("swing over the bare mud") for part in parts) == 36
    with pytest.raises(ValueError, match=f"There are {many} parts"):
        scribe.view(ops, many + 1)


def test_nothing_told_nothing_lost(ops):
    assert scribe.view(ops) == "Nothing has been told since the story was last looked through. Answer that nothing got lost."


# ---------- its command, and the agent ----------

def run(ops, tool, *words):
    done = subprocess.run(["bash", str(ROOT / "tools" / tool), *words], capture_output=True, text=True,
                          env=dict(os.environ, GM_WORLD_STATE_BASE=str(world(ops))))
    return done.stdout + done.stderr


def test_the_end_of_a_session_asks_for_it_until_it_is_done(ops):
    tell(ops, 3)
    assert "ask the agent `scribe`" in run(ops, "gm-npc.sh", "aim")
    assert "swing over the bare mud" in run(ops, "gm-session.sh", "story")
    assert "[ERROR]" in run(ops, "gm-session.sh", "story", "everything")
    assert run(ops, "gm-session.sh", "story", "done") == "[SUCCESS] Looked through: 3 turns\n"
    assert "ask the agent `scribe`" not in run(ops, "gm-npc.sh", "aim")


def test_the_scribe_has_its_hook_and_not_the_gms_instructions():
    head = AGENT.read_text(encoding="utf-8").split("---")[1]
    assert "\nname: scribe\n" in head and "\ntools: Bash\n" in head and "\nomitClaudeMd: true\n" in head
    assert '$CLAUDE_PROJECT_DIR/.claude/hooks/one-view-only.py\\" scribe"' in head


@pytest.mark.parametrize(("command", "allowed"), [
    ("bash tools/gm-session.sh story", True),
    ("bash tools/gm-session.sh story 2", True),
    (DONE, True),
    ("bash tools/gm-note.sh find --like \"who knows of the boathouse's lock\"", True),
    ("bash tools/gm-session.sh context", False),
    ("bash tools/gm-note.sh open f12", False),
    ("bash tools/gm-location.sh describe \"The Arbor\" --add \"The lake is gone.\"", False),
])
def test_it_reads_and_changes_nothing(command, allowed):
    done = subprocess.run([sys.executable, str(HOOKS / "one-view-only.py"), "scribe"], capture_output=True, text=True,
                          input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}))
    assert done.returncode == (0 if allowed else 2) and done.stderr.startswith("[ERROR] You run ") == (not allowed)
