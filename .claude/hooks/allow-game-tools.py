#!/usr/bin/env python3
"""A Claude Code hook (PreToolUse, Bash): the game's tools run without a question, also with
a text after them.

The game is not played in auto mode (docs/conventions/claude-code-messages.md), so Claude
Code asks the player before each command that isn't allowed. `.claude/settings.json` allows
`bash tools/gm-*`, but Claude Code asks about a command with a text after it
(`<<'EOF'` ... `EOF`) whatever the rules say, and that is how the GM and its agents hand in
what they write. So this hook answers for them: a command made of nothing but calls of the
game's tools may run (a `cd` into the game's own folder too, a habit of the GM's). Of any
other it says nothing, and Claude Code decides as usual.

Reads the hook's JSON on standard input; set in `.claude/settings.json`.
"""

import json
import os
import re
import sys

# What a call is made of. Everything else stops the reading: whatever makes the shell run or
# write something of its own ($(...), backticks, pipes, files, &, brackets), a comment, and
# $'...', whose quotes end elsewhere.
PIECE = re.compile(r"""
    (?P<gap>  [ \t]+ | \\\n )
  | (?P<end>  ; | && | \|\| | \n )
  | (?P<text> <<'(?P<last>\w+)' (?=[ \t\n;&|]) )
  | (?P<word> (?: [^\s;&|<>()$`"'\\\#] | (?<=[^\s;&|])\# | \\[^\n] | '[^']*'
                | "(?: [^"\\$`] | \\. | \$(?![({\[]) )*" )+ )
""", re.VERBOSE | re.DOTALL)
TOOL = re.compile(r"tools/gm-[\w-]+\.sh")


def ours(call: list[str]) -> bool:
    if call[0] == "cd":
        return len(call) == 2 and call[1].strip("\"'") == os.environ.get("CLAUDE_PROJECT_DIR")
    return call[0] == "bash" and len(call) > 1 and bool(TOOL.fullmatch(call[1]))


def only_tools(command: str) -> bool:
    """Whether the command calls the game's tools and does nothing else."""
    at, call, texts, calls = 0, [], [], 0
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
            if call and not ours(call):
                return False
            calls, call = calls + bool(call), []
            if piece["end"] == "\n":
                for last in texts:          # the texts begun on this line: the shell runs nothing in them
                    closing = re.compile(rf"^{last}$", re.MULTILINE).search(command, at)
                    if not closing:
                        return False
                    at = closing.end() + 1
                texts = []
    return calls > 0 and not call       # a call still open at the end (after a last \) wasn't looked at


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    if only_tools((event.get("tool_input") or {}).get("command") or ""):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "allow",
            "permissionDecisionReason": "the game's own tools"}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
