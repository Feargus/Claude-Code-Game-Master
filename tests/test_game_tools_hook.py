"""The hook that decides about each command with the game's tools (.claude/hooks/game-tools.py): written
out in full it runs without a question to the player; cut short, or with anything else in it, it is
refused with a hint. The commands are shapes the GM used in play."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "game-tools.py"
HOME = "/home/ines/Rust & Chrome/game"


def run(text: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HOOK)], input=text, capture_output=True, text=True,
                          env={**os.environ, "CLAUDE_PROJECT_DIR": HOME})


def answer(command: str) -> str:
    """"allow", the reason it is refused, or nothing: Claude Code decides."""
    result = run(json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}))
    if result.returncode == 2:
        assert result.stdout == ""
        return result.stderr
    assert result.returncode == 0 and result.stderr == ""
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] if result.stdout else ""


@pytest.mark.parametrize("command", [
    'bash tools/gm-npc.sh mind "Tod"',
    r'''bash tools/gm-note.sh "He said: \"50 & 60 (maybe) | $200; it's fine\" > no" --at Yard#Dock 2>&1''',
    "bash tools/gm-note.sh beat <<'EOF'\n[{\"fact\": \"$(who) knows? `It's` $200; 5 > 4 & on\"}]\nEOF",
    "bash tools/gm-note.sh beat <<'EOF'\n[]\nEOF\nbash tools/gm-clock.sh add \"Noon\" 1 \\\n  --due-in 2h\n"
    "bash tools/gm-bible.sh write <<'END' && bash tools/gm-session.sh header\n{}\nEND",
    f"cd \"{HOME}\" && bash tools/gm-note.sh beat <<'EOF'\n[]\nEOF",
    'bash tools/gm-time.sh advance 10m; echo "---"; bash tools/gm-scene.sh\nbash tools/gm-session.sh header\n',
    '[ -d ".venv" ] && uv run python -c "import onnxruntime" && echo ready; bash tools/gm-campaign.sh list',
])
def test_calls_written_out_in_full_run(command):
    assert answer(command) == "allow"


@pytest.mark.parametrize("command", [
    'bash tools/gm-note.sh "Ish hid the case." | head -1',
    'bash tools/gm-rule.sh change "The Keel" +2 --axis Thread 2>&1 | tail -4',
    'bash tools/gm-scene.sh enter "Teo Locke" >/dev/null; bash tools/gm-note.sh tell f1 player',
    'bash tools/gm-session.sh header 2>/dev/null',
    'N=tools/gm-note.sh; bash $N "x" | tail -2',
    'L=tools/gm-location.sh\np(){ bash $L presence "$1" aurelian=2 | tail -1; }',
    'for l in "Kettle Yard" "The Open Hand"; do bash tools/gm-location.sh show "$l" | head -12; done',
    'bash tools/gm-note.sh 2>&1 | grep -i -A2 "at "',
    "bash tools/gm-session.sh context | sed -n '1,40p'",
])
def test_cut_output_is_refused(command):
    assert answer(command).startswith("[ERROR] The output of bash tools/gm-* is read whole: "
                                      "nothing of this command ran")


@pytest.mark.parametrize("command", [
    'for w in "Tod" "Agata"; do echo "$w"; bash tools/gm-note.sh find --about "$w"; done',
    'F="bash tools/gm-faction.sh"\n$F list',
    'cd /tmp && bash tools/gm-note.sh "x"',
    'GM_WORLD_STATE_BASE=/tmp bash tools/gm-note.sh "x"',
    "bash tools/gm-note.sh/../../other.sh",
    "bash tools/gm-note.sh 'it's open'",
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
def test_anything_else_with_a_tool_is_refused(command):
    assert answer(command).startswith("[ERROR] A command with the game's tools holds nothing else")


@pytest.mark.parametrize("command", [
    "ls",
    "cat tools/gm-note.sh | head -5",
    "sed -n 1,80p lib/world_bible.py | head -5",
    "grep -rn Oduya source-material | head -5",
])
def test_claude_code_decides_about_commands_without_a_tool(command):
    assert answer(command) == ""


def test_no_json_is_no_answer():
    result = run("not json")
    assert result.returncode == 0 and result.stdout == ""
