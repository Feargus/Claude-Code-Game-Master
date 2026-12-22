"""The shared command-line helpers (lib/cli_output.py): an error on standard error,
and no JSON output (docs/conventions/output.md)."""

import argparse
import subprocess
import sys
from pathlib import Path

import pytest

from lib.cli_output import Parser, emit_error

ROOT = Path(__file__).resolve().parent.parent


def test_an_error_goes_to_standard_error_with_exit_code_1(capsys):
    assert emit_error("boom") == 1
    out = capsys.readouterr()
    assert out.err.strip() == "[ERROR] boom" and out.out == ""


def _tool():
    parser = Parser("gm-ferry.sh", "the ferry: who crosses, and when.", default="list",
                    needs_campaign=False, takes_turns=False, notes="A crossing takes an hour.\n  gm-ferry.sh add Wren --to \"the far shore\"")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("list", help="who is waiting")
    p = sub.add_parser("add", help="someone crosses", description="Someone crosses, paid or not.",
                       notes="The dead ride free.")
    p.add_argument("name", help="who")
    p.add_argument("bag", nargs="?", help="what they carry")
    p.add_argument("--to", required=True, metavar="shore", help="where")
    p.add_argument("--with", action="append", dest="others", metavar="name", help="who comes along")
    p.add_argument("--seat", choices=("bow", "stern"), help="where they sit")
    p.add_argument("--way", nargs=2, metavar=("shore", "how"), action="append", help="a stop on the way")
    pay = p.add_mutually_exclusive_group()
    pay.add_argument("--coin", type=int, help="paid with a coin")
    pay.add_argument("--free", action="store_true", help="not paid")
    p.add_argument("--old", help=argparse.SUPPRESS)
    return parser


def test_a_tools_help_lists_its_commands_as_they_are_written():
    """One source: the usage comes from what the command accepts, its line from its help."""
    assert _tool().format_help() == """\
gm-ferry.sh — the ferry: who crosses, and when.

  gm-ferry.sh list
      who is waiting
  gm-ferry.sh add <name> [<bag>] --to <shore> [--with <name>]... [--seat bow|stern]
          [--way <shore> <how>]... [--coin <coin> | --free]
      someone crosses

A crossing takes an hour.
  gm-ferry.sh add Wren --to "the far shore"

One command, each word explained: gm-ferry.sh <command> --help. A value of several words goes in
quotes.
"""


def test_a_commands_help_explains_each_word(capsys):
    for words in (["add", "--help"], ["help", "add"], ["add", "Wren", "-h"]):
        with pytest.raises(SystemExit) as done:
            _tool().parse_args(words)
        assert done.value.code == 0
        assert capsys.readouterr().out == """\
Usage: gm-ferry.sh add <name> [<bag>] --to <shore> [--with <name>]... [--seat bow|stern]
               [--way <shore> <how>]... [--coin <coin> | --free]

Someone crosses, paid or not.

  <name>                  who
  [<bag>]                 what they carry
  --to <shore>            where
  --with <name>...        who comes along
  --seat bow|stern        where they sit
  --way <shore> <how>...  a stop on the way
  --coin <coin>           paid with a coin
  --free                  not paid

The dead ride free.
"""


def test_no_words_are_the_default_command_or_the_help(capsys):
    assert _tool().parse_args([]).action == "list"
    plain = Parser("gm-ferry.sh", "the ferry.")
    plain.add_subparsers(dest="action").add_parser("list", help="who is waiting")
    for words in ([], ["help"], ["--help"]):
        with pytest.raises(SystemExit) as done:
            plain.parse_args(words)
        assert done.value.code == 0 and capsys.readouterr().out.startswith("gm-ferry.sh — the ferry.\n")


def test_a_command_there_is_not_names_those_there_are(capsys):
    with pytest.raises(SystemExit) as done:
        _tool().parse_args(["sink", "Wren"])
    assert done.value.code == 1
    assert capsys.readouterr().err == "[ERROR] gm-ferry.sh: no command 'sink'. It has: list, add.\n"


def test_json_is_no_option(dcc_world):
    """--json is refused, not taken and ignored: a helper built on a command that
    took it and printed text broke (the Long Hull)."""
    r = subprocess.run([sys.executable, str(ROOT / "lib" / "note_manager.py"), "recent", "--json"],
                       capture_output=True, text=True, cwd=str(Path(dcc_world).parent))
    assert r.returncode != 0 and "--json" in r.stderr


def test_a_mistake_in_a_command_is_one_error_naming_the_tool(dcc_world):
    """argparse's usage dump named the Python file; the tools' parser (cli_output.
    Parser) names the tool as the GM calls it, says what usually causes an
    unrecognized argument, and shows only the failing subcommand's usage: also for
    an argument left over that was quoted already (a time without --due)."""
    import os
    env = dict(os.environ, GM_WORLD_STATE_BASE=dcc_world)

    def run(tool, *words):
        return subprocess.run(["bash", str(ROOT / "tools" / tool), *words],
                              capture_output=True, text=True, env=env)
    r = run("gm-note.sh", "Rook came in.", "--holders", "player", "npc:Kelvin", "Ash")
    assert r.returncode == 1 and r.stdout == ""
    assert r.stderr.strip() == (
        '[ERROR] gm-note.sh: unrecognized arguments: npc:Kelvin Ash. A name of several '
        'words goes in quotes, as one argument (--about "npc:Sister Agata").')
    r = run("gm-player.sh", "item")
    assert r.returncode == 1
    first, *usage = r.stderr.strip().splitlines()
    assert first == "[ERROR] gm-player.sh item: missing: add|remove|move|list."   # as the usage has it
    assert usage[0].startswith("Usage: gm-player.sh item ")
    r = run("gm-note.sh", "add", "x", "--wrong-flag")
    assert r.stderr.strip() == "[ERROR] gm-note.sh: unrecognized arguments: --wrong-flag."
    r = run("gm-clock.sh", "due", "Transit Plates", "2091-11-14 08:25")   # quoted: no --due
    assert r.returncode == 1
    first, *usage = r.stderr.strip().splitlines()
    assert first == "[ERROR] gm-clock.sh due: one of the arguments --earlier --later --due-in --due is required."
    assert usage[0].startswith("Usage: gm-clock.sh due ") and "--due <time>" in " ".join(usage)
    assert "note_manager.py" not in r.stderr and "player_manager.py" not in r.stderr


def test_a_place_and_the_character_are_shown_as_text(dcc_world):
    """`gm-location.sh show` prints the place's card, `connections` one line;
    `gm-player.sh show` is the sheet, and there is no JSON `get`."""
    import os
    env = dict(os.environ, GM_WORLD_STATE_BASE=dcc_world)

    def run(tool, *words):
        return subprocess.run(["bash", str(ROOT / "tools" / tool), *words],
                              capture_output=True, text=True, env=env)
    out = run("gm-location.sh", "show", "Warehouse Street Level").stdout
    assert out.startswith("=== Warehouse Street Level ===\n")
    assert "Exits: Warehouse Rooftop" in out and "{" not in out and "discovered" not in out
    assert run("gm-location.sh", "connections", "Warehouse Street Level").stdout.strip() == \
        "Exits of Warehouse Street Level: Warehouse Rooftop (the fire escape)"
    bad = run("gm-location.sh", "show", "Nowhere Land")
    assert bad.returncode == 1 and bad.stderr.startswith("[ERROR] No location 'Nowhere Land'")
    assert "{" not in run("gm-player.sh", "show").stdout
    assert run("gm-player.sh", "get").returncode != 0
