"""Shared command-line helpers: an error, the parser every tool uses, and JSON given as input.

What the commands print is in docs/conventions/output.md. There is no JSON output
(the GM reads text, and the tests call the functions); JSON is only ever input
(`json_input`: the opening, a beat, a character).

A tool's help is written once, where its words are defined, and `Parser` puts it into
form: the tool's `--help` lists its commands, each with its usage and its one line; a
command's `--help` explains every word and option it takes. The wrappers in tools/ only
pass the words on.
"""

import argparse
import json
import os
import sys
import textwrap

WIDTH = 100          # of the help
MARGIN = 26          # where an argument's explanation begins


def emit_error(message) -> int:
    """Print `[ERROR] <message>` on standard error. Returns 1 so callers can
    `sys.exit(emit_error(...))`."""
    print(f"[ERROR] {message}", file=sys.stderr)
    return 1


FROM_STDIN = "-"


# ---------- how a command is written ----------

def _name(action: argparse.Action) -> str:
    """One value of an argument as the usage writes it: "<place>", or its choices."""
    if action.metavar and not isinstance(action.metavar, tuple):
        return action.metavar if "<" in action.metavar else f"<{action.metavar}>"
    if action.choices is not None:
        return "|".join(str(c) for c in action.choices)
    return f"<{action.dest.replace('_', ' ')}>"


def _values(action: argparse.Action) -> str:
    """The values an argument takes: "<place> <how>", "<npc>...", '' for a switch."""
    if isinstance(action.metavar, tuple):
        return " ".join(f"<{m}>" for m in action.metavar)
    if action.nargs == 0:
        return ""
    one = _name(action)
    if action.metavar and "<" in action.metavar:              # the whole of it, as it is written
        return action.metavar
    if isinstance(action.nargs, int):
        return " ".join([one] * action.nargs)
    return {"?": f"[{one}]", "+": f"{one}...", "*": f"[{one}...]"}.get(action.nargs, one)


def _written(action: argparse.Action) -> str:
    """An argument with its values: "--exit <place> <how>", "<name>"."""
    if not action.option_strings:
        return _values(action)
    return " ".join(w for w in (action.option_strings[-1], _values(action)) if w)


def _repeats(action: argparse.Action) -> str:
    return "..." if isinstance(action, argparse._AppendAction) else ""


class _Commands(argparse._SubParsersAction):
    """A tool's commands. A command's `help` is its line in the tool's help, and what the
    command's own help begins with unless it has a longer `description`."""

    def add_parser(self, name, *, help="", description="", **kwargs):  # noqa: A002 (argparse's name)
        parser = super().add_parser(
            name, help=help, description=description or f"{help[:1].upper()}{help[1:]}.", **kwargs)
        parser.summary = help
        return parser


class Parser(argparse.ArgumentParser):
    """argparse for the tools: Parser("gm-clock.sh", "Clocks: ...", notes="...").

    A mistake in the command is one [ERROR] line on standard error, naming the tool as the
    GM calls it: for words left over, what usually causes them (a name of several words
    without quotes); for an argument left over that was quoted already, and for anything
    else, the usage of the command that was called, which shows the option it lacks (a time
    without --due). Exit code 1, as for any command that didn't do what it was asked.

    `gm-x.sh help [<command>]` is `--help`, and so is a tool called with no words, unless it
    does something then (`default`: the command that stands for no words)."""

    def __init__(self, prog=None, description="", notes="", default="", **kwargs):
        super().__init__(prog=prog or os.environ.get("GM_TOOL"), description=description, epilog=notes,
                         **kwargs)
        self.register("action", "parsers", _Commands)
        self.default, self.summary = default, ""

    # ---------- reading the words ----------

    def parse_known_args(self, args=None, namespace=None):
        words = list(sys.argv[1:] if args is None else args)
        if self._commands():
            if words[:1] == ["help"]:
                words = [*words[1:], "--help"]
            words = words or [self.default or "--help"]
        elif args is None and not words and (                      # a tool without commands
                any(a.required for a in self._actions)
                or any(g.required for g in self._mutually_exclusive_groups)):
            words = ["--help"]
        return super().parse_known_args(words, namespace)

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
            print(self._called(parsed).format_usage().rstrip(), file=sys.stderr)
        elif words:
            print(f"{text} A name of several words goes in quotes, as one argument "
                  f"(--about \"npc:Sister Agata\").", file=sys.stderr)
        else:
            print(text, file=sys.stderr)
        sys.exit(1)

    def _commands(self) -> dict[str, "Parser"]:
        """{name: parser} of the tool's commands; {} for a command, or a tool without any."""
        for action in self._actions:
            if isinstance(action, argparse._SubParsersAction):
                return action.choices
        return {}

    def _called(self, parsed) -> "Parser":
        """The parser of the command that was called (this one, if none)."""
        for action in self._actions:
            if isinstance(action, argparse._SubParsersAction):
                chosen = action.choices.get(getattr(parsed, action.dest, None) or "")
                if chosen is not None:
                    return chosen._called(parsed)
        return self

    def _check_value(self, action, value):
        if isinstance(action, argparse._SubParsersAction) and value not in action.choices:
            raise argparse.ArgumentError(None, f"no command '{value}'. It has: {', '.join(action.choices)}")
        super()._check_value(action, value)

    def error(self, message):
        print(f"[ERROR] {self.prog}: {message.rstrip('.')}.", file=sys.stderr)
        if not self._commands():                      # a tool's own usage would say nothing
            print(self.format_usage().rstrip(), file=sys.stderr)
        sys.exit(1)

    # ---------- the help ----------

    def _shown(self) -> list[argparse.Action]:
        """The words and options to explain, the words first."""
        shown = [a for a in self._actions if a.help != argparse.SUPPRESS
                 and not isinstance(a, (argparse._HelpAction, argparse._SubParsersAction))]
        return sorted(shown, key=lambda a: (1, not a.required) if a.option_strings else (0, 0))

    def usage_line(self, indent: int = 0) -> str:
        """How the command is written: what can be left out in [...], what can be given
        several times with "...", one of several as a | b."""
        parts, done = [], set()
        groups = {id(a): g for g in self._mutually_exclusive_groups for a in g._group_actions}
        together = {id(a): g for g in self._action_groups if getattr(g, "written", "")
                    for a in g._group_actions}
        for action in self._shown():
            if id(action) in done:
                continue
            group = groups.get(id(action))
            if many := together.get(id(action)):
                done.update(id(a) for a in many._group_actions)
                parts.append(many.written)
            elif group:
                members = [a for a in self._shown() if groups.get(id(a)) is group]
                done.update(id(a) for a in members)
                one = " | ".join(_written(a) + _repeats(a) for a in members)
                parts.append(f"({one})" if group.required else f"[{one}]")
            elif action.option_strings and not action.required:
                parts.append(f"[{_written(action)}]{_repeats(action)}")
            else:
                parts.append(_written(action) + _repeats(action))
        if self._commands():
            parts.append("<command> ...")
        return _join([self.prog, *parts], indent)

    def add_options(self, written: str, title: str):
        """A group of options that the usage writes as one ("[field options]"); the help
        lists them under `title`."""
        group = self.add_argument_group(title)
        group.written = written
        return group

    def format_usage(self) -> str:
        return f"Usage: {self.usage_line(7)}\n"

    def format_help(self) -> str:
        commands = self._commands()
        if commands:
            blocks = [_fill(f"{self.prog}: {self.description}")]
            blocks += ["\n".join(f"  {command.usage_line(2)}\n{_fill(command.summary, 6)}"
                                 for command in dict.fromkeys(commands.values()))]
            last = (f"One command, each word explained: {self.prog} <command> --help. A value of "
                    f"several words goes in quotes.")
        else:
            groups = [g for g in self._action_groups if getattr(g, "written", "")]
            apart = {id(a) for g in groups for a in g._group_actions}
            blocks = [self.format_usage().rstrip(), _fill(self.description or "")]
            blocks += ["\n".join(_explained(a) for a in self._shown() if id(a) not in apart)]
            blocks += ["\n".join([_fill(g.title), *(_explained(a) for a in g._group_actions)])
                       for g in groups]
            last = ""
        blocks += [_fill(self.epilog or ""), _fill(last)]
        return "\n\n".join(b for b in blocks if b) + "\n"


def _join(parts: list[str], indent: int) -> str:
    """The parts of a usage in lines of WIDTH, each part whole, the later lines set in."""
    lines, room = [parts[0]], WIDTH - indent
    for part in parts[1:]:
        if len(lines[-1]) + 1 + len(part) > (room if len(lines) == 1 else WIDTH):
            lines.append(" " * (indent + 8) + part)
        else:
            lines[-1] += f" {part}"
    return "\n".join(lines)


def _fill(text: str, indent: int = 0) -> str:
    """Text in lines of WIDTH. Each line of it stays a line of its own, and what it runs
    over into keeps its indentation (an example, a list)."""
    out = []
    for line in str(text).strip("\n").splitlines():
        inner = " " * (indent + len(line) - len(line.lstrip()))
        out += textwrap.wrap(line.strip(), WIDTH, initial_indent=inner, subsequent_indent=inner,
                             break_long_words=False, break_on_hyphens=False) or [""]
    return "\n".join(out)


def _explained(action: argparse.Action) -> str:
    """An argument and what it is, in two columns."""
    head = f"  {_written(action)}{_repeats(action)}"
    body = textwrap.wrap(" ".join(str(action.help or "").split()), WIDTH - MARGIN,
                         break_long_words=False, break_on_hyphens=False)
    if not body:
        return head
    pad = " " * MARGIN
    if len(head) + 2 > MARGIN:
        return "\n".join([head, *(pad + line for line in body)])
    return "\n".join([head.ljust(MARGIN) + body[0], *(pad + line for line in body[1:])])


# ---------- input ----------

JSON_AFTER = "the JSON; left out: written after the command, between <<'EOF' and a line EOF"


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
