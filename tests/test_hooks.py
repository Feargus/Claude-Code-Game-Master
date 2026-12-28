"""The Claude Code settings: the mode the game is played in, long output reaches the GM whole, one
hook decides about each command with the game's tools (test_game_tools_hook.py), and one writes the
story along, from what the player types and what they read (test_scribe.py).
The agents who may run only their own commands have a hook in their own files (test_one_view_only_hook.py)."""

import json
from pathlib import Path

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
    along = [(None, script.format("story.py"))]
    assert given == {"PreToolUse": [("Bash", script.format("game-tools.py"))], "UserPromptSubmit": along, "Stop": along}
    assert sorted(p.name for p in (ROOT / ".claude" / "hooks").glob("*.py")) == [
        "game-tools.py", "one-view-only.py", "plain_calls.py", "story.py"]         # plain_calls: how the first two read a command
