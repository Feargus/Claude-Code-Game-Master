"""The Claude Code settings: the mode the game is played in, long output reaches the GM whole, and
the one hook decides about each command with the game's tools (test_game_tools_hook.py).
The agents who know only one side have a hook of their own, in their own files (test_mind.py,
test_faction_decisions.py).
Nothing runs after a turn: recall reads the facts directly, so nothing needs refreshing."""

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


def test_settings_have_one_hook():
    s = settings()
    assert list(s["hooks"]) == ["PreToolUse"]
    [entry] = s["hooks"]["PreToolUse"]
    assert entry["matcher"] == "Bash"
    [hook] = entry["hooks"]
    assert hook["command"] == 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/game-tools.py"'
    assert sorted(p.name for p in (ROOT / ".claude" / "hooks").glob("*.py")) == [
        "game-tools.py", "one-view-only.py", "plain_calls.py"]             # the last is what both read a command with
