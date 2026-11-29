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
    wrapper sets: gm-note.sh, not note_manager.py): for an unrecognized argument,
    what usually causes it (a name of several words without quotes); for anything
    else, the usage of the (sub)command that failed. Exit code 2, as argparse's."""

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
