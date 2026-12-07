"""Shared command-line helpers: an error, the argument parser, and JSON given as input.

What the commands print is in docs/conventions/output.md. There is no JSON output
(the GM reads text, and the tests call the functions); JSON is only ever input
(`json_input`: the opening, a beat, a character).
"""

import argparse
import json
import os
import sys


def emit_error(message) -> int:
    """Print `[ERROR] <message>` on standard error. Returns 1 so callers can
    `sys.exit(emit_error(...))`."""
    print(f"[ERROR] {message}", file=sys.stderr)
    return 1


FROM_STDIN = "-"


class Parser(argparse.ArgumentParser):
    """argparse for the tools. A mistake in the command is one [ERROR] line on
    standard error, naming the tool as the GM calls it (`GM_TOOL`, which the
    wrapper sets: gm-note.sh, not note_manager.py): for words left over, what
    usually causes them (a name of several words without quotes); for an argument
    left over that was quoted already, and for anything else, the usage of the
    (sub)command that was called, which shows the option it lacks (a time
    without --due). Exit code 2, as argparse's."""

    def parse_args(self, args=None, namespace=None):
        parsed, extra = self.parse_known_args(args, namespace)
        if extra:
            self._left_over(extra, parsed)
        return parsed

    def _left_over(self, extra, parsed):
        text = f"[ERROR] {self.prog}: unrecognized arguments: {' '.join(extra)}."
        words = [w for w in extra if not w.startswith("-")]
        if any(any(c.isspace() for c in w) for w in words):       # quoted already
            print(text, file=sys.stderr)
            print(self._called(parsed).format_usage().replace("usage: ", "Usage: ", 1).rstrip(),
                  file=sys.stderr)
        elif words:
            print(f"{text} A name of several words goes in quotes, as one argument "
                  f"(--about \"npc:Sister Agata\").", file=sys.stderr)
        else:
            print(text, file=sys.stderr)
        sys.exit(2)

    def _called(self, parsed) -> argparse.ArgumentParser:
        """The parser of the subcommand that was called (this one, if none)."""
        for action in self._actions:
            if isinstance(action, argparse._SubParsersAction):
                chosen = action.choices.get(getattr(parsed, action.dest, None) or "")
                if chosen is not None:
                    return chosen._called(parsed) if isinstance(chosen, Parser) else chosen
        return self

    def __init__(self, *args, **kwargs):
        if not args and "prog" not in kwargs and os.environ.get("GM_TOOL"):
            kwargs["prog"] = os.environ["GM_TOOL"]
        super().__init__(*args, **kwargs)

    def error(self, message):
        text = f"[ERROR] {self.prog}: {message.rstrip('.')}."
        extra = message.partition("unrecognized arguments:")[2].split()
        if extra and any(not word.startswith("-") for word in extra):
            print(f"{text} A name of several words goes in quotes, as one argument "
                  f"(--about \"npc:Sister Agata\").", file=sys.stderr)
        elif extra:
            print(text, file=sys.stderr)
        else:
            print(text, file=sys.stderr)
            print(self.format_usage().replace("usage: ", "Usage: ", 1).rstrip(), file=sys.stderr)
        sys.exit(2)


def json_input(raw, what: str = "the JSON"):
    """The JSON a command was given, parsed. Given as an argument, or, when the
    argument is left out (or is "-"), written after the command:

        bash tools/gm-note.sh beat <<'EOF'
        [{"fact": "Dolph's hand shook."}]
        EOF

    Between <<'EOF' and EOF nothing needs escaping, apostrophes included (in a
    '...' argument they can't be written, and the GM dropped them). Raises
    ValueError, with what to do, if there is none or it isn't valid JSON."""
    if raw is None or raw in (FROM_STDIN, "--stdin"):
        raw = "" if sys.stdin.isatty() else sys.stdin.read()
    if not str(raw).strip():
        raise ValueError(f"Nothing given for {what}: write the JSON after the command, "
                         f"between <<'EOF' and a line EOF.")
    try:
        return json.loads(raw)
    except ValueError as error:
        raise ValueError(f"{what[:1].upper()}{what[1:]} isn't valid JSON: {error}") from error
