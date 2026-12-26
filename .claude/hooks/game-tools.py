#!/usr/bin/env python3
"""A Claude Code hook (PreToolUse, Bash): a command that calls the game's tools runs without a
question, or not at all.

In play Claude Code asks the player about every command that isn't allowed
(docs/conventions/claude-code-messages.md), and a question about a shell command in the middle
of the story helps nobody. So this hook decides about each command that calls
`bash tools/gm-*`, before it runs:

- Calls written out in full, one after the other: they may run. The rules in
  `.claude/settings.json` allow those too, but Claude Code asks all the same when a text comes
  after one (`<<'EOF'` ... `EOF`), and that is how the GM and its agents hand in what they write.
- Output cut short (`| head -1`, `| grep x`, `>/dev/null`), a habit from coding work: refused.
  The tools' output is short and written for the GM; every line after the first is something to
  act on (docs/conventions/output.md).
- Anything else around a tool, like a loop or another program: refused, since it can't be told
  from here what would run.

A refusal says how to write the command instead (exit code 2: Claude Code shows it to the GM).
Commands without one of the tools are left to Claude Code.

Reads the hook's JSON on standard input; set in `.claude/settings.json`.
"""

import json
import os
import re
import sys

TOOL = re.compile(r"tools/gm-[\w-]+\.sh")
CALLED = re.compile(r"""(?:\bbash\b[^\n]*?|\w=["']?(?:bash )?\S*?)tools/gm-[\w-]+\.sh""")
CUT = re.compile(r"\|\s*(head|tail|e?grep|rg|sed|awk|cut)\b|>\s*/dev/null")
WHOLE = ("[ERROR] The output of bash tools/gm-* is read whole: nothing of this command ran; run it again "
         "without | head, | tail, | grep, | sed or >/dev/null. The output is short and written for you; "
         "what follows the first line is what you need to act on.")
PLAIN = ("[ERROR] A command with the game's tools holds nothing else: nothing of this one ran; write out each "
         "call in full, its quotes closed, one after the other (a line each, or with ; or &&), without other "
         "programs, loops, variables, $(...), pipes or files. A text with $ or ` in it goes in single quotes "
         "or after <<'EOF'.")

# What a plain call is made of. Everything else stops the reading: whatever makes the shell run or
# write something of its own ($(...), backticks, pipes, files, &, brackets), a comment, and $'...',
# whose quotes end elsewhere.
PIECE = re.compile(r"""
    (?P<gap>  [ \t]+ | \\\n | 2>&1 (?=[\s;&|]) )
  | (?P<end>  ; | && | \|\| | \n )
  | (?P<text> <<'(?P<last>\w+)' (?=[ \t\n;&|]) )
  | (?P<word> (?: [^\s;&|<>()$`"'\\\#] | (?<=[^\s;&|])\# | \\[^\n] | '[^']*'
                | "(?: [^"\\$`] | \\. | \$(?![({\[]) )*" )+ )
""", re.VERBOSE | re.DOTALL)
# What may stand beside the tools: the look whether the game is set up, before play.
SET_UP = (["[", "-d", '".venv"', "]"], ["uv", "run", "python", "-c", '"import onnxruntime"'])


def plain(call: list[str]) -> bool:
    """One of the game's tools, or something harmless: a word to show, a step into the game's own folder."""
    if call[0] == "cd":
        return len(call) == 2 and call[1].strip("\"'") == os.environ.get("CLAUDE_PROJECT_DIR")
    if call[0] == "bash":
        return len(call) > 1 and bool(TOOL.fullmatch(call[1]))
    return call[0] == "echo" or call in SET_UP


def only_plain_calls(command: str) -> bool:
    at, call, texts = 0, [], []
    command = command.rstrip() + "\n"
    while at < len(command):
        piece = PIECE.match(command, at)
        if not piece:
            return False
        at = piece.end()
        if piece["text"]:
            texts.append(piece["last"])
        elif piece["word"]:
            call.append(piece["word"])
        elif piece["end"]:
            if call and not plain(call):
                return False
            call = []
            if piece["end"] == "\n":
                for last in texts:          # the texts begun on this line: the shell runs nothing in them
                    closing = re.compile(rf"^{last}$", re.MULTILINE).search(command, at)
                    if not closing:
                        return False
                    at = closing.end() + 1
                texts = []
    return not call             # a call still open at the end (after a last \) wasn't looked at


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
