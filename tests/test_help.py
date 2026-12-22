"""Every tool and every command of it says how it is used (`--help`), and that help is
written once: in the Python that reads the words (lib/cli_output.py, Parser). The
wrappers in tools/ only pass the words on."""

import importlib
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NOT_A_TOOL = {"gm-statusline.sh"}                 # Claude Code's status line, not a command
PASSES_ON = re.compile(r'^run_(?:tool|without_campaign) (\w+)\.py "\$@"$', re.M)
TOOLS = sorted(p.name for p in (ROOT / "tools").glob("gm-*.sh") if p.name not in NOT_A_TOOL)
CONVERTED = [t for t in TOOLS if PASSES_ON.search((ROOT / "tools" / t).read_text(encoding="utf-8"))]


def parser_of(tool: str):
    """The parser behind a tool, from the module its wrapper runs."""
    module = PASSES_ON.search((ROOT / "tools" / tool).read_text(encoding="utf-8")).group(1)
    return importlib.import_module(f"lib.{module}").build_parser()


def every_command(tool: str) -> list:
    """The tool's parser and each of its commands'."""
    parser = parser_of(tool)
    return [parser, *parser._commands().values()]


@pytest.mark.parametrize("tool", CONVERTED)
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
        assert not re.search(r"\\blib/|\\.py\\b|\\btools/", text), parser.prog
        assert "_" not in parser.usage_line(), parser.prog             # a name of the code's
        assert max(map(len, text.splitlines())) <= 110, parser.prog


@pytest.mark.parametrize("tool", CONVERTED)
def test_the_tool_answers_help_without_a_campaign(tool, isolated_world_state):
    """Through the wrapper, for the tool and for one of its commands."""
    commands = list(parser_of(tool)._commands())
    for words in ([], commands[-1:]) if commands else ([],):
        done = subprocess.run(["bash", str(ROOT / "tools" / tool), *words, "--help"],
                              capture_output=True, text=True)
        assert (done.returncode, done.stderr) == (0, ""), (tool, words)
        assert " ".join([tool, *words]) in done.stdout.splitlines()[0]


@pytest.mark.parametrize("tool", CONVERTED)
def test_a_wrapper_only_passes_the_words_on(tool):
    lines = (ROOT / "tools" / tool).read_text(encoding="utf-8").splitlines()
    code = [line for line in lines[1:] if line.strip() and not line.startswith("#")]
    assert len(code) <= 3 and code[-1].startswith("run_"), tool
