"""A shell command as the two hooks read it: calls written out in full, one after the other
(game-tools.py for all of the game's commands, one-view-only.py for its agents).

`read` takes a command apart and gives its calls, or nothing if it holds anything else. What it lets
pass:

- calls one after the other: a line each, or with ; or && or ||;
- a text after a call: <<'EOF' ... EOF. In such a text the shell runs nothing;
- a loop over some words, `for f in f12 f15; do ... done`, one inside another too, and the loop's
  word in the calls: $f, ${f}, or $1 and $2 after `set -- $f`.

Everything that makes the shell run or write something of its own stops the reading: $(...),
backticks, pipes, files, &, brackets, a comment, $'...', whose quotes end elsewhere, `while`, which
may never end. Whether each call is one that may run, the hook decides.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass, field

TOOL = re.compile(r"tools/(gm-[\w-]+\.sh)")
IN_BRACES = r"\$\{(?:[a-z_]\w*|[1-9])\}"
VARIABLE = rf"(?:\$(?:[a-z_]\w*|[1-9])|{IN_BRACES})"
# In a quoted text each character has only one way to be read, or a quote left open would take ages.
PIECE = re.compile(rf"""
    (?P<gap>  [ \t]+ | \\\n | 2>&1 (?=[\s;&|]) )
  | (?P<end>  ; | && | \|\| | \n )
  | (?P<text> <<'(?P<last>\w+)' (?=[ \t\n;&|]) )
  | (?P<word> (?: [^\s;&|<>()$`"'\\\#] | (?<=[^\s;&|])\# | \\[^\n] | '[^']*' | {VARIABLE}
                | "(?: [^"\\$`] | \\. | \$(?![({{\[]) | {IN_BRACES} )*" )+ )
""", re.VERBOSE | re.DOTALL)
# What a loop calls its word: in small letters, since the others are the shell's own (PATH), and in
# some shells `path` is one of them.
LOOPED = re.compile(r"(?!path$)[a-z_][a-z0-9_]*")


@dataclass
class Call:
    words: list[str] = field(default_factory=list)      # as they stand there, with their quotes
    text: bool = False                                  # a text comes after it
    looped: bool = False                                # inside a loop

    def tool(self) -> str:
        """The game's tool that it runs ("gm-note.sh"), by the short path or the whole one; '' if none."""
        if self.words[0] != "bash" or len(self.words) < 2:
            return ""
        found = TOOL.fullmatch(_plain_text(self.words[1]).removeprefix(f"{home()}/"))
        return found[1] if found else ""

    def goes_home(self) -> bool:
        """A step into the game's own folder, which the agents like to take before anything else."""
        return self.words[0] == "cd" and len(self.words) == 2 and _plain_text(self.words[1]).rstrip("/") == home()

    def varies(self) -> bool:
        """Whether the shell fills something in, or may: a $ outside of single quotes."""
        return any("$" in word and not re.fullmatch(r"'[^']*'", word) for word in self.words)


def home() -> str:
    """The game's folder; without one, nothing that a path could begin with."""
    return os.environ.get("CLAUDE_PROJECT_DIR") or "\0"


def _plain_text(word: str) -> str:
    """A word without its quotes and backslashes, as the shell reads it."""
    return "".join(shlex.split(word)[:1])


def read(command: str) -> list[Call] | None:
    """The calls in a command, in their order; None if there is anything else in it."""
    at, call, texts, loops, calls = 0, Call(), [], [], []
    command = command.rstrip() + "\n"
    while at < len(command):
        piece = PIECE.match(command, at)
        if not piece:
            return None
        at = piece.end()
        if piece["text"]:
            texts.append(piece["last"])
            call.text = True
        elif piece["word"]:
            call.words.append(piece["word"])
        elif piece["end"]:
            if not _add(call, piece["end"], loops, calls):
                return None
            call = Call()
            for last in texts if piece["end"] == "\n" else ():          # the texts begun on this line
                closing = re.compile(rf"^{last}$", re.MULTILINE).search(command, at)
                if not closing:
                    return None
                at = closing.end() + 1
            texts = [] if piece["end"] == "\n" else texts
    return None if call.words or loops else calls       # one still open at the end wasn't looked at


def _add(call: Call, end: str, loops: list[str], calls: list[Call]) -> bool:
    """A call has ended with `end`: it goes to `calls`, or it begins or ends a loop. `loops` has the word
    that each open loop waits for, `do` or `done`. False if it is neither."""
    if loops and loops[-1] == "do":
        if not call.words:
            return end == "\n" and not call.text
        if call.words.pop(0) != "do":
            return False
        loops[-1] = "done"
        if not call.words:
            return end == "\n" and not call.text
    if not call.words:
        return not call.text
    if call.words[0] == "for":
        loops.append("do")
        return len(call.words) > 2 and bool(LOOPED.fullmatch(call.words[1])) and call.words[2] == "in" \
            and end in (";", "\n") and not call.text
    if call.words[0] == "done":
        return bool(loops) and loops.pop() == "done" and len(call.words) == 1 and not call.text
    call.looped = bool(loops)
    calls.append(call)
    return True
