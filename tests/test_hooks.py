"""The Claude Code settings: the mode the game is played in, long output reaches the GM whole, one
hook decides about each command with the game's tools (test_game_tools_hook.py), one writes the story
along, from what the player types and what they read (test_scribe.py), and one asks for Manual mode.
The agents who may run only their own commands have a hook in their own files (test_one_view_only_hook.py)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def settings() -> dict:
    return json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))


def test_a_long_brief_reaches_the_gm_whole():
    """By default Claude Code hands over 30,000 characters of an output; of a longer one
    the GM would see the first 2,000 (docs/conventions/output.md)."""
    assert settings()["bashOutputMaxChars"] >= 100_000


def test_the_gm_waits_for_the_actor_it_asks_again():
    """Claude Code continues an agent in the background: without this the GM's reply would be
    over before the answer is there (docs/modules/npc-model.md)."""
    assert settings()["env"] == {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}


def test_the_game_is_not_played_in_auto_mode():
    """There Claude Code hands what the player types to every agent, the character's thoughts
    too (docs/conventions/claude-code-messages.md). A project's setting outranks the player's own."""
    assert settings()["permissions"]["defaultMode"] == "default"


def test_each_hook_runs_when_it_should():
    given = {event: [(entry.get("matcher"), hook["command"]) for entry in entries for hook in entry["hooks"]]
             for event, entries in settings()["hooks"].items()}
    script = 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/{}"'
    along = (None, script.format("story.py"))
    assert given == {"PreToolUse": [("Bash", script.format("game-tools.py"))],
                     "UserPromptSubmit": [(None, script.format("auto-mode.py")), along], "Stop": [along]}
    assert sorted(p.name for p in (ROOT / ".claude" / "hooks").glob("*.py")) == [
        "auto-mode.py", "game-tools.py", "one-view-only.py", "plain_calls.py", "story.py"]       # plain_calls: how two of them read a command


@pytest.mark.parametrize(("mode", "session", "asked"), [("auto", "new", True), ("default", "new", False), ("auto", "playing", False)])
def test_in_auto_mode_the_player_is_asked_to_switch(tmp_path, mode, session, asked):
    """With the list of campaigns, and until one is chosen: the app opens each new session in auto mode."""
    (tmp_path / "sessions").mkdir()
    (tmp_path / "sessions" / "playing").write_text("tithonus", encoding="utf-8")
    event = {"hook_event_name": "UserPromptSubmit", "permission_mode": mode, "session_id": session, "prompt": "/gm"}
    done = subprocess.run([sys.executable, str(ROOT / ".claude" / "hooks" / "auto-mode.py")], input=json.dumps(event), capture_output=True,
                          text=True, env={**os.environ, "GM_WORLD_STATE_BASE": str(tmp_path)})
    assert (done.returncode, done.stderr) == (0, "") and ("switch to Manual" in done.stdout) == asked == done.stdout.startswith("[DO] ")
