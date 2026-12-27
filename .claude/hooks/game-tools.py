#!/usr/bin/env python3
"""A Claude Code hook (PreToolUse, Bash): a command that calls the game's tools runs without a
question, or not at all.

In play Claude Code asks the player about every command that isn't allowed
(docs/conventions/claude-code-messages.md), and a question about a shell command in the middle
of the story helps nobody. So this hook decides about each command that calls
`bash tools/gm-*`, before it runs:

- Calls written out in full, one after the other or in a loop over some words
  (`for f in f12 f15; do ... done`): they may run (plain_calls.py reads them). The rules in
  `.claude/settings.json` allow them too, but Claude Code asks all the same when a text comes
  after one (`<<'EOF'` ... `EOF`), and that is how the GM and its agents hand in what they write.
- Output cut short (`| head -1`, `| grep x`, `>/dev/null`), a habit from coding work: refused.
  The tools' output is short and written for the GM; every line after the first is something to
  act on (docs/conventions/output.md).
- Anything else around a tool, like another program or a variable that holds a command: refused,
  since it can't be told from here what would run.

A refusal says how to write the command instead (exit code 2: Claude Code shows it to the GM).
Commands without one of the tools are left to Claude Code.

Reads the hook's JSON on standard input; set in `.claude/settings.json`.
"""

import json
import re
import sys

from plain_calls import TOOL, Call, read

CALLED = re.compile(r"""(?:\bbash\b[^\n]*?|\w=["']?(?:bash )?\S*?)tools/gm-[\w${}-]+\.sh""")
CUT = re.compile(r"\|\s*(head|tail|e?grep|rg|sed|awk|cut)\b|>\s*/dev/null")
WHOLE = ("[ERROR] The output of bash tools/gm-* is read whole: nothing of this command ran; run it again "
         "without | head, | tail, | grep, | sed or >/dev/null. The output is short and written for you; "
         "what follows the first line is what you need to act on.")
PLAIN = ("[ERROR] A command with the game's tools holds nothing else: nothing of this one ran; write out each "
         "call in full, its quotes closed, one after the other (a line each, or with ; or &&), without other "
         "programs, variables, $(...), pipes or files. The same for several things: for f in f12 f15; do bash "
         "tools/gm-note.sh tell $f npc:Tod; done. A text with $ or ` in it goes in single quotes or after <<'EOF'.")

# What may stand beside the tools: the look whether the game is set up, before play.
SET_UP = (["[", "-d", '".venv"', "]"], ["uv", "run", "python", "-c", '"import onnxruntime"'])


def plain(call: Call) -> bool:
    """One of the game's tools, or something harmless: a word to show, a step into the game's own
    folder, the parts of a loop's word. A campaign is deleted only by a call that Claude Code can
    read, since it asks the player before."""
    if tool := call.tool():
        return tool != "gm-campaign.sh" or not (call.looped or call.varies())
    return call.words[0] == "echo" or call.words[:2] == ["set", "--"] or call.words in SET_UP or call.goes_home()


def only_plain_calls(command: str) -> bool:
    calls = read(command)
    return calls is not None and all(plain(call) for call in calls)


def cuts_tool_output(command: str) -> bool:
    """Whether a part of `command` (split at ;, &&, || and line ends) runs one of
    the tools, by its path or through a variable holding it ("N=tools/gm-note.sh;
    bash $N ..."), and cuts what follows it: a pipe into head or tail, or a
    redirect to /dev/null."""
    names = re.findall(r"\b(\w+)=[\"']?(?:\S*/)?tools/gm-[\w-]+\.sh", command)
    calls = [TOOL] + [re.compile(r"\$\{?" + re.escape(n) + r"\b") for n in names]
    for part in re.split(r";|&&|\|\||\n", command):
        for call in calls:
            found = call.search(part)
            if found and CUT.search(part, found.end()):
                return True
    return False


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    if not CALLED.search(command):
        return 0
    if only_plain_calls(command):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "allow",
            "permissionDecisionReason": "the game's own tools"}}))
        return 0
    print(WHOLE if cuts_tool_output(command) else PLAIN, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
