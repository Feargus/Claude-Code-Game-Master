#!/usr/bin/env python3
"""A Claude Code hook (PreToolUse, Bash) of the agents who act for one side of the story and
must not know what only the GM knows (.claude/agents/actor.md, faction.md): each reads its own
view and nothing else. Any other command could show it more, so it is refused before it runs
(exit code 2: the agent reads the reason).

    one-view-only.py actor      bash tools/gm-npc.sh mind "<name>"
    one-view-only.py faction    bash tools/gm-faction.sh mind "<name>"
                                bash tools/gm-faction.sh plan "<name>" <<'EOF' ... EOF

Reads the hook's JSON on standard input; set in the agents' own frontmatter.
"""

import json
import re
import sys

NAME = r"""(?:"[^"$`\\\n]+"|'[^'\n]+'|[\w.-]+)"""
MIND = {"actor": rf"\s*bash tools/gm-npc\.sh mind {NAME}\s*",
        "faction": rf"\s*bash tools/gm-faction\.sh mind {NAME}\s*"}
PLAN = rf"bash tools/gm-faction\.sh plan {NAME} <<'(\w+)'"
REASON = {
    "actor": "[ERROR] You run one command only: bash tools/gm-npc.sh mind \"<your person's name>\". "
             "Everything else the GM tells you.",
    "faction": "[ERROR] You run two commands only, each by itself: bash tools/gm-faction.sh mind "
               "\"<your faction>\", then bash tools/gm-faction.sh plan \"<your faction>\" <<'EOF', "
               "your decision, and a last line EOF."}


def allowed(side: str, command: str) -> bool:
    return bool(re.fullmatch(MIND[side], command)) or side == "faction" and _hands_over(command)


def _hands_over(command: str) -> bool:
    """A decision after the command, up to the line that ends it, and nothing behind that."""
    first, *rest = command.strip().split("\n")
    found = re.fullmatch(PLAN, first)
    return bool(found) and found[1] in rest and rest.index(found[1]) == len(rest) - 1


def main() -> int:
    side = sys.argv[1]
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}
    if allowed(side, (event.get("tool_input") or {}).get("command") or ""):
        return 0
    print(REASON[side], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
