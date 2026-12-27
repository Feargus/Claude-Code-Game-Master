"""Every tool and every command of it says how it is used (`--help`), and that help is
written once: in the Python that reads the words (lib/cli_output.py, Parser). The
wrappers in tools/ only pass the words on."""

import importlib
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = sorted(p.name for p in (ROOT / "tools").glob("gm-*.sh"))
WRAPPER = re.compile(r'source "\$\(dirname "\$0"\)/common\.sh"\nrun_tool (\w+)\.py "\$@"')


def module_of(tool: str) -> str:
    """The module a tool's wrapper runs; the wrapper does nothing else."""
    lines = (ROOT / "tools" / tool).read_text(encoding="utf-8").splitlines()
    code = "\n".join(line for line in lines if line.strip() and not line.startswith("#"))
    found = WRAPPER.fullmatch(code)
    assert found, f"{tool} does more than pass its words on:\n{code}"
    return found.group(1)


def parser_of(tool: str):
    return importlib.import_module(f"lib.{module_of(tool)}").build_parser()


def every_command(tool: str) -> list:
    """The tool's parser and each of its commands'."""
    parser = parser_of(tool)
    return [parser, *parser._commands().values()]


@pytest.mark.parametrize("tool", TOOLS)
def test_a_tools_help_explains_all_of_it(tool):
    """Each command has a line, each word and option an explanation, and the help is about
    the tool, not the code: no file of ours, no word that only the code uses."""
    for parser in every_command(tool):
        assert parser.prog.split()[0] == tool
        assert parser.description.strip(), parser.prog
        if parser.prog != tool:
            assert parser.summary.strip() and len(parser.summary) < 100, parser.prog
        for action in parser._shown():
            assert str(action.help or "").strip(), f"{parser.prog}: {action.dest} isn't explained"
        text = parser.format_help()
        assert not re.search(r"\blib/|\.py\b|\btools/", text), parser.prog
        assert "_" not in parser.usage_line(), parser.prog             # a name of the code's
        assert max(map(len, text.splitlines())) <= 110, parser.prog


@pytest.mark.parametrize("tool", TOOLS)
def test_the_tool_answers_help_without_a_campaign(tool, isolated_world_state):
    """Through the wrapper, for the tool and for one of its commands."""
    commands = list(parser_of(tool)._commands())
    for words in ([], commands[-1:]) if commands else ([],):
        done = subprocess.run(["bash", str(ROOT / "tools" / tool), *words, "--help"],
                              capture_output=True, text=True)
        assert (done.returncode, done.stderr) == (0, ""), (tool, words)
        assert " ".join([tool, *words]) in done.stdout.splitlines()[0]


def the_convention() -> dict[str, str]:
    """{option: its value} from the table in docs/conventions/tool-wrapper-contract.md."""
    text = (ROOT / "docs" / "conventions" / "tool-wrapper-contract.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| `(--[\w-]+)(?: <(.*)>)?(?:\.\.\.)?` \|", text, re.MULTILINE)
    return {option: value.replace("\\|", "|") for option, value in rows}


def test_an_option_means_the_same_in_every_command():
    """The GM guesses a command from another one. What several tools have is in the convention's
    table, and is written as there: --at is always a place, --due always a time."""
    from lib.cli_output import _name
    from lib.sheet import TEXT_FIELDS
    table, shared = the_convention(), {}
    assert len(table) > 20
    for tool in TOOLS:
        for parser in every_command(tool):
            for action in parser._shown():
                for option in action.option_strings[-1:]:
                    value = "" if action.nargs == 0 else _name(action).strip("<>")
                    shared.setdefault(option, set()).add((tool, parser.prog, value))
    own = {f"--{field}" for field in TEXT_FIELDS} | {"--attr", "--skill", "--remove-skill", "--wounds", "--kind"}    # a sheet's, a plot's
    for option, uses in shared.items():
        if option in ("--add", "--remove"):           # the value is what the list holds
            continue
        for _, command, value in uses if option in table else ():
            assert value == table[option], f"{command}: {option} <{value}>, not <{table[option]}>"
        if len({tool for tool, *_ in uses}) > 1 and option not in own:
            assert option in table, f"{option} is in several tools, and not in the convention: {sorted(uses)}"


def test_an_option_that_may_be_repeated_takes_several_values():
    """In every tool, but for those of two values (--exit <place> <how>)."""
    for tool in TOOLS:
        for parser in every_command(tool):
            for action in parser._shown():
                if type(action).__name__ in ("_AppendAction", "_Several") and not isinstance(action.nargs, int):
                    assert action.nargs in ("+", "*"), f"{parser.prog} {action.option_strings}"
