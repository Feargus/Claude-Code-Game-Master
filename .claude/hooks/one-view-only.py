#!/usr/bin/env python3
"""A Claude Code hook (PreToolUse, Bash) of the agents who stand between the GM and what the
people of the story know (.claude/agents/actor.md, faction.md, secret-keeper.md, newsmonger.md,
plot-weaver.md): each may read its own view, all but the actor may hand in what they wrote, and that is all. Any other command
could show them what isn't theirs, or change the records, so it is refused before it runs
(exit code 2: the agent reads the reason).

    one-view-only.py actor            bash tools/gm-npc.sh mind "<name>"
    one-view-only.py faction          bash tools/gm-faction.sh mind "<name>"
                                      bash tools/gm-faction.sh plan "<name>" <<'EOF' ... EOF
                                      bash tools/gm-faction.sh regard "<name>" <<'EOF' ... EOF
                                      bash tools/gm-faction.sh decide "<name>" <<'EOF' ... EOF
                                      bash tools/gm-faction.sh job "<name>" write <<'EOF' ... EOF
    one-view-only.py secret-keeper    bash tools/gm-npc.sh cast ["<name>"]
                                      bash tools/gm-npc.sh secrets <<'EOF' ... EOF
    one-view-only.py newsmonger       bash tools/gm-news.sh view
                                      bash tools/gm-news.sh write <<'EOF' ... EOF
    one-view-only.py plot-weaver      bash tools/gm-plot.sh threads
                                      bash tools/gm-consequence.sh add --help
                                      bash tools/gm-plot.sh weave <<'EOF' ... EOF

Reads the hook's JSON on standard input; set in the agents' own frontmatter.
"""

import json
import re
import sys

NAME = r"""(?:"[^"$`\\\n]+"|'[^'\n]+'|[\w.-]+)"""
READS = {"actor": rf"gm-npc\.sh mind {NAME}", "faction": rf"gm-faction\.sh mind {NAME}",
         "secret-keeper": rf"gm-npc\.sh cast(?: {NAME})?", "newsmonger": r"gm-news\.sh view",
         "plot-weaver": r"(?:gm-plot\.sh threads|gm-consequence\.sh add --help)"}
HANDS_IN = {"faction": rf"gm-faction\.sh (?:(?:plan|regard|decide) {NAME}|job {NAME} write)", "secret-keeper": r"gm-npc\.sh secrets",
            "newsmonger": r"gm-news\.sh write", "plot-weaver": r"gm-plot\.sh weave"}
REASON = {
    "actor": "[ERROR] You run one command only: bash tools/gm-npc.sh mind \"<your person's name>\". "
             "Everything else the GM tells you.",
    "faction": "[ERROR] You run these commands only, and nothing else with them: bash tools/gm-faction.sh mind "
               "\"<your faction>\", then bash tools/gm-faction.sh decide \"<your faction>\" <<'EOF', "
               "your decision, and a last line EOF; instead of decide it is plan for a new plan, regard for how it regards the "
               "player's character, and for a job, job \"<your faction>\" write.",
    "secret-keeper": "[ERROR] You run two commands only, each by itself: bash tools/gm-npc.sh cast [\"<name>\"], "
                     "then bash tools/gm-npc.sh secrets <<'EOF', what you give them, and a last line EOF.",
    "newsmonger": "[ERROR] You run two commands only, each by itself: bash tools/gm-news.sh view, then "
                  "bash tools/gm-news.sh write <<'EOF', the news, and a last line EOF.",
    "plot-weaver": "[ERROR] You run these commands only, each by itself: bash tools/gm-plot.sh threads, bash "
                   "tools/gm-consequence.sh add --help, and bash tools/gm-plot.sh weave <<'EOF', what you found, "
                   "and a last line EOF."}


def allowed(side: str, command: str) -> bool:
    if re.fullmatch(rf"\s*bash tools/{READS[side]}\s*", command):
        return True
    return side in HANDS_IN and _hands_in(HANDS_IN[side], command)


def _hands_in(tool: str, command: str) -> bool:
    """The command, then a text up to the line that ends it; perhaps another such command behind it,
    since a faction may owe several things, and nothing else."""
    lines = [line for line in command.strip().split("\n") if line.strip()]
    while lines:
        found = re.fullmatch(rf"bash tools/{tool} <<'(\w+)'", lines[0].strip())
        if not found or found[1] not in lines[1:]:
            return False
        lines = lines[lines.index(found[1], 1) + 1:]
    return bool(command.strip())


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
