"""The hook that lets the game's tools run without a question, also with a text after them
(.claude/hooks/allow-game-tools.py). About whatever it doesn't answer for, Claude Code asks the player."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "allow-game-tools.py"
HOME = "/home/ines/Rust & Chrome/game"


def run(text: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HOOK)], input=text, capture_output=True, text=True,
                          env={**os.environ, "CLAUDE_PROJECT_DIR": HOME})


def allowed(command: str) -> bool:
    result = run(json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}))
    assert result.returncode == 0 and result.stderr == ""
    if not result.stdout:
        return False
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "allow"
    return True


@pytest.mark.parametrize("command", [
    'bash tools/gm-npc.sh mind "Tod"',
    r'''bash tools/gm-note.sh "He said: \"50 & 60 (maybe) | $200; it's fine\" > no" --at Yard#Dock''',
    "bash tools/gm-note.sh beat <<'EOF'\n[{\"fact\": \"$(who) knows? `It's` $200; 5 > 4 & on\"}]\nEOF",
    "bash tools/gm-note.sh beat <<'EOF'\n[]\nEOF\nbash tools/gm-clock.sh add \"Noon\" 1 \\\n  --due-in 2h\n"
    "bash tools/gm-bible.sh write <<'END' && bash tools/gm-session.sh header\n{}\nEND",
    f"cd \"{HOME}\" && bash tools/gm-note.sh beat <<'EOF'\n[]\nEOF",
    "bash tools/gm-time.sh advance 10m; bash tools/gm-scene.sh\nbash tools/gm-session.sh header\n",
])
def test_the_games_tools_run(command):
    assert allowed(command)


@pytest.mark.parametrize("command", [
    "ls",
    'cd /tmp && bash tools/gm-note.sh "x"',
    'GM_WORLD_STATE_BASE=/tmp bash tools/gm-note.sh "x"',
    "bash tools/gm-note.sh/../../other.sh",
    'bash tools/gm-note.sh "x"; python3 other.py',
    'bash tools/gm-note.sh "x" | python3 other.py',
    'bash tools/gm-note.sh "x" & python3 other.py',
    'bash tools/gm-note.sh "x" > other.py',
    'bash tools/gm-note.sh "$(python3 other.py)"',
    'bash tools/gm-note.sh "`python3 other.py`"',
    "bash tools/gm-note.sh beat <<'EOF'\n[]\nEOF\npython3 other.py",
    "bash tools/gm-note.sh beat <<EOF\n$(python3 other.py)\nEOF",
    # Where the shell reads on differently from what the eye sees
    "bash tools/gm-note.sh beat <<'EOF'x\n[]\nEOFx\npython3 other.py\nEOF",
    "bash tools/gm-note.sh beat <<'EOF'\n[]",
    "bash tools/gm-note.sh list # it's\npython3 other.py # it's",
    "bash tools/gm-note.sh $'\\''\npython3 other.py\necho '''",
    "bash tools/gm-note.sh list\npython3 other.py \\\n",
])
def test_about_anything_else_claude_code_asks(command):
    assert not allowed(command)


def test_no_json_is_no_answer():
    result = run("not json")
    assert result.returncode == 0 and result.stdout == ""
