"""The hook that decides about each command with the game's tools (.claude/hooks/game-tools.py): written
out in full, or in a loop, it runs without a question to the player; cut short, or with anything else in
it, it is refused with a hint. The commands are shapes the GM used in play. How a command is taken apart:
.claude/hooks/plain_calls.py."""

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
    f"bash \"{HOME}/tools/gm-faction.sh\" mind \"The Kin\"; bash {HOME.replace(' ', chr(92) + ' ').replace('&', chr(92) + '&')}/tools/gm-note.sh recent",
    f"cd {HOME.replace(' ', chr(92) + ' ').replace('&', chr(92) + '&')}/\nbash tools/gm-session.sh header",
])
def test_calls_written_out_in_full_run(command):
    assert answer(command) == "allow"


@pytest.mark.parametrize("command", [
    "for c in c15 c21 c23; do bash tools/gm-consequence.sh resolve $c; done\nbash tools/gm-session.sh header",
    'for w in "Tod" "Agata"; do echo "== $w"; bash tools/gm-note.sh find --about "npc:${w}"; done',
    'for s in "registry 1 4" "bailiffs 6 5"; do set -- $s\nbash tools/gm-rule.sh set "Military" "faction:$1" $2\n'
    'bash tools/gm-rule.sh set "Covert" "faction:$1" ${3}\ndone',
    'for v in "kin+hardtop -2" \\\n "kin+moths 1"\ndo\n  set -- $v; bash tools/gm-rule.sh set "Relation" "$1" $2 || echo "no: $1"\ndone; echo ok',
    "for f in f1 f2; do for who in npc:Tod npc:Ish; do bash tools/gm-note.sh tell $f $who; done; done",
    "for f in f1; do bash tools/gm-note.sh beat <<'EOF'\n[]\nEOF\ndone && bash tools/gm-scene.sh",
])
def test_a_loop_over_some_words_runs(command):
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
    # In a loop too, whatever its words are made of
    'for w in a b; do bash tools/gm-note.sh "$w"; python3 other.py; done',
    'for w in "python3 other.py"; do $w; bash tools/gm-note.sh x; done',
    "for t in note npc; do bash tools/gm-$t.sh list; done",
    "for w in $(python3 other.py); do bash tools/gm-note.sh $w; done",
    'for w in a; do bash tools/gm-note.sh "${w:-$(python3 other.py)}" ${w@P}; done',
    "for w in a; do bash tools/gm-note.sh $w; done | python3 other.py",
    "for w in a; do bash tools/gm-note.sh $w; done > other.py",
    "for PATH in /tmp/other; do bash tools/gm-note.sh x; done",
    "while true; do bash tools/gm-time.sh advance 1h; done",
    "for ((;;)); do bash tools/gm-time.sh advance 1h; done",
    "for w in a; do bash tools/gm-note.sh $w",
    "for w in a; bash tools/gm-note.sh $w; done",
    "bash tools/gm-note.sh x; done",
    # Claude Code asks the player before a campaign is deleted: it has to see that it is
    "for c in saltmere tithonus; do bash tools/gm-campaign.sh delete $c; done",
    "set -- delete saltmere; bash tools/gm-campaign.sh $1 $2",
    # Where the shell reads on differently from what the eye sees
    "bash tools/gm-note.sh beat <<'EOF'x\n[]\nEOFx\npython3 other.py\nEOF",
    "bash tools/gm-note.sh beat <<'EOF'\n[]",
    "bash tools/gm-note.sh list # it's\npython3 other.py # it's",
    "bash tools/gm-note.sh $'\\''\npython3 other.py\necho '''",
    "bash tools/gm-note.sh list\npython3 other.py \\\n",
])
def test_anything_else_with_a_tool_is_refused(command):
    assert answer(command).startswith("[ERROR] A command with the game's tools holds nothing else")


def test_a_quote_left_open_is_noticed_at_once():
    """However much there is in the text: the player waits meanwhile."""
    result = subprocess.run([sys.executable, str(HOOK)], capture_output=True, text=True, timeout=5,
                            input=json.dumps({"tool_input": {"command": 'bash tools/gm-note.sh "' + "It costs $a or $b. " * 200}}))
    assert result.returncode == 2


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
