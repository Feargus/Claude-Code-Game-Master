#!/usr/bin/env python3
"""A Claude Code hook (PreToolUse, Bash) of the agents who stand between the GM and what the
people of the story know (.claude/agents/actor.md, faction.md, secret-keeper.md, newsmonger.md,
plot-weaver.md), and of the one who looks through the records (scribe.md): each may read its own view,
some may hand in what they wrote, and that is all. Any other command could show them what isn't theirs,
or change the records, so it is refused before it runs (exit code 2: the agent reads the reason).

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
    one-view-only.py scribe           bash tools/gm-session.sh story [<part>|done]
                                      bash tools/gm-note.sh find --like "<text>"

Several of its own may go in one command, since a faction may owe several things, or in a loop over some
names, with a step into the game's folder before them (plain_calls.py reads the command).

Reads the hook's JSON on standard input; set in the agents' own frontmatter.
"""

import json
import re
import sys

from plain_calls import VARIABLE, Call, read

NAME, TEXT = "<name>", "<<"
A_NAME = re.compile(r"""(?:"[^"$`\\\n]+"|'[^'\n]+'|[\w.-]+)""")
IN_A_LOOP = re.compile(rf'{VARIABLE}|"{VARIABLE}"')
MAY = {
    "actor": (("gm-npc.sh", "mind", NAME),),
    "faction": (("gm-faction.sh", "mind", NAME), ("gm-faction.sh", "plan", NAME, TEXT), ("gm-faction.sh", "regard", NAME, TEXT),
                ("gm-faction.sh", "decide", NAME, TEXT), ("gm-faction.sh", "job", NAME, "write", TEXT)),
    "secret-keeper": (("gm-npc.sh", "cast"), ("gm-npc.sh", "cast", NAME), ("gm-npc.sh", "secrets", TEXT)),
    "newsmonger": (("gm-news.sh", "view"), ("gm-news.sh", "write", TEXT)),
    "plot-weaver": (("gm-plot.sh", "threads"), ("gm-consequence.sh", "add", "--help"), ("gm-plot.sh", "weave", TEXT)),
    "scribe": (("gm-session.sh", "story"), ("gm-session.sh", "story", NAME), ("gm-note.sh", "find", "--like", NAME))}
REASON = {
    "actor": "[ERROR] You run one command only: bash tools/gm-npc.sh mind \"<your person's name>\". "
             "Everything else the GM tells you.",
    "faction": "[ERROR] You run these commands only, and nothing else with them: bash tools/gm-faction.sh mind "
               "\"<your faction>\", then bash tools/gm-faction.sh decide \"<your faction>\" <<'EOF', "
               "your decision, and a last line EOF; instead of decide it is plan for a new plan, regard for how it regards the "
               "player's character, and for a job, job \"<your faction>\" write.",
    "secret-keeper": "[ERROR] You run two commands only, and nothing else with them: bash tools/gm-npc.sh cast [\"<name>\"], "
                     "then bash tools/gm-npc.sh secrets <<'EOF', what you give them, and a last line EOF.",
    "newsmonger": "[ERROR] You run two commands only, and nothing else with them: bash tools/gm-news.sh view, then "
                  "bash tools/gm-news.sh write <<'EOF', the news, and a last line EOF.",
    "plot-weaver": "[ERROR] You run these commands only, and nothing else with them: bash tools/gm-plot.sh threads, bash "
                   "tools/gm-consequence.sh add --help, and bash tools/gm-plot.sh weave <<'EOF', what you found, "
                   "and a last line EOF.",
    "scribe": "[ERROR] You run these commands only, and nothing else with them: bash tools/gm-session.sh story (story 2 for "
              "the next part), bash tools/gm-note.sh find --like \"<what you look for>\", and bash tools/gm-session.sh story "
              "done. What is to be put right the GM does: give it the command in your list."}


def its_own(side: str, call: Call) -> bool:
    """One of the commands that this side may run; a name in it may be the word of a loop."""
    def fits(word: str, wanted: str) -> bool:
        return word == wanted or wanted == NAME and bool(A_NAME.fullmatch(word) or call.looped and IN_A_LOOP.fullmatch(word))
    given = [call.tool(), *call.words[2:], *([TEXT] if call.text else [])]
    return any(len(form) == len(given) and all(map(fits, given, form)) for form in MAY[side])


def allowed(side: str, command: str) -> bool:
    """Its own commands, and nothing with them but a word to show and a step into the game's folder."""
    calls = [call for call in read(command) or [] if call.words[0] != "echo" and not call.goes_home()]
    return bool(calls) and all(its_own(side, call) for call in calls)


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
