"""The Claude Code settings: long output reaches the GM whole, and the one hook is the check
before a shell command that the tools' output is read whole (test_read_output_whole.py).
The actor has a hook of its own, in its own file (test_mind.py).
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


def test_settings_have_one_hook():
    s = settings()
    assert list(s["hooks"]) == ["PreToolUse"]
    [entry] = s["hooks"]["PreToolUse"]
    assert entry["matcher"] == "Bash"
    [hook] = entry["hooks"]
    assert hook["command"] == 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/read-output-whole.py"'
    assert sorted(p.name for p in (ROOT / ".claude" / "hooks").glob("*.py")) == [
        "actor-reads-one-mind.py", "read-output-whole.py"]
