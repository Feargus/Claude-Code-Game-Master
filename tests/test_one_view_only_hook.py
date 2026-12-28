"""The hook of the agents who may run only their own commands (.claude/hooks/one-view-only.py), in the forms agents
write them in, and nothing else. What each may run: the tests of the agents (test_mind.py, test_faction_decisions.py,
test_cast.py, test_news.py, test_weave.py, test_scribe.py)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "one-view-only.py"
HOME = "/home/ines/Rust & Chrome/game"
MIND, DECIDE = 'bash tools/gm-faction.sh mind "The Kin"', "bash tools/gm-faction.sh decide \"The Kin\" <<'EOF'\n{}\nEOF"
OWN = {"actor": 'bash tools/gm-npc.sh mind "Tod"', "faction": MIND, "secret-keeper": "bash tools/gm-npc.sh cast",
       "newsmonger": "bash tools/gm-news.sh view", "plot-weaver": "bash tools/gm-plot.sh threads",
       "scribe": "bash tools/gm-session.sh story"}


def refused(command: str, side: str = "faction") -> bool:
    event = {"tool_name": "Bash", "tool_input": {"command": command}}
    done = subprocess.run([sys.executable, str(HOOK), side], input=json.dumps(event), capture_output=True, text=True,
                          env={**os.environ, "CLAUDE_PROJECT_DIR": HOME})
    assert done.returncode in (0, 2) and done.stderr.startswith("[ERROR] You run ") == bool(done.returncode)
    return done.returncode == 2


@pytest.mark.parametrize("side", OWN)
def test_each_reads_its_own_view(side):
    for command in (OWN[side], f'cd "{HOME}" && {OWN[side]}', OWN[side].replace("tools/", f"{HOME}/tools/", 1).replace(
            f"{HOME}/tools/", f"'{HOME}'/tools/", 1)):
        assert not refused(command, side), command
    for other in set(OWN) - {side}:
        assert refused(OWN[other], side), other


@pytest.mark.parametrize("command", [
    f"cd \"{HOME}\"\n{DECIDE}",
    f"bash \"{HOME}/tools/gm-faction.sh\" decide Kin <<'EOF'\n{{}}\nEOF",
    f"{DECIDE.replace('decide', 'regard')}\n\n{DECIDE}\n",
    f"{MIND} 2>&1",
    'for f in "The Kin" Hardtop; do echo "== $f"; bash tools/gm-faction.sh mind "$f"; done',
])
def test_the_forms_agents_write_them_in(command):
    assert not refused(command)


@pytest.mark.parametrize("command", [
    f'cd /tmp && {MIND}',
    f'cd "{HOME}"',
    f'cd "{HOME}" && {MIND}; bash tools/gm-session.sh context',
    f'bash "{HOME}/../other/tools/gm-faction.sh" mind "The Kin"',
    'for f in Kin Hardtop; do bash tools/gm-faction.sh show "$f"; done',
    'for f in show; do bash tools/gm-faction.sh $f "The Kin"; done',
    'bash tools/gm-faction.sh mind "$f"',
    "echo nothing",
    'bash tools/gm-faction.sh mind "$(cat CLAUDE.md)"',
    f"{MIND} | head -5",
    f"{DECIDE}\ncat world-state/active-campaign.txt",
    MIND.replace("mind", "decide"),
    f"{MIND} <<'EOF'\n{{}}\nEOF",
    "",
])
def test_and_nothing_else(command):
    assert refused(command)
