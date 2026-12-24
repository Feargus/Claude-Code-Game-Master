#!/usr/bin/env python3
"""A Claude Code hook (PreToolUse, Bash) of the actor agent (.claude/agents/actor.md): it
may run `bash tools/gm-npc.sh mind "<name>"` and nothing else.

An actor plays an NPC who must not know what only the GM knows. Any other command could
show it that, so it is refused before it runs (exit code 2: the actor reads the reason).

Reads the hook's JSON on standard input; set in the agent's own frontmatter.
"""

import json
import re
import sys

ALLOWED = re.compile(r"""\s*bash\ tools/gm-npc\.sh\ mind\ (?:"[^"$`\\\n]+"|'[^'\n]+'|[\w.-]+)\s*""",
                     re.VERBOSE)
REASON = ('[ERROR] You run one command only: bash tools/gm-npc.sh mind "<your person\'s name>". '
          "Everything else the GM tells you.")


def allowed(command: str) -> bool:
    return bool(ALLOWED.fullmatch(command))


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}
    if allowed((event.get("tool_input") or {}).get("command") or ""):
        return 0
    print(REASON, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
