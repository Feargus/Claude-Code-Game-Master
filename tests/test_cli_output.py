"""What the tools share (lib/cli_output.py): an error goes to standard error, and the help and
the refusals come from what a tool accepts (docs/conventions/output.md)."""

import argparse
import subprocess
from pathlib import Path

import pytest

from cli_output import Parser, emit_error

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
  gm-ferry.sh add <name> [<bag>] --to <shore> [--with <name>...] [--seat bow|stern]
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
Usage: gm-ferry.sh add <name> [<bag>] --to <shore> [--with <name>...] [--seat bow|stern]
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


def test_an_option_that_may_be_repeated_takes_several_values_at_once():
    """--with Ada Tod is --with Ada --with Tod, in every tool; an option of two values stays one entry."""
    words = _tool().parse_args(["add", "Wren", "--to", "Ost", "--with", "Ada", "Tod", "--with", "Bo", "--way", "Rill", "by foot", "--way", "Skerry", "by boat"])
    assert words.others == ["Ada", "Tod", "Bo"] and words.way == [["Rill", "by foot"], ["Skerry", "by boat"]]
    assert _tool().parse_args(["add", "Wren", "--to", "Ost"]).others is None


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


def test_a_mistake_in_a_command_is_one_error_naming_the_tool(tithonus):
    """The tools' parser (cli_output.Parser) names the tool as the GM calls it, says what
    usually causes an unrecognized argument, and shows only the failing subcommand's usage:
    also for an argument left over that was quoted already (a time without --due)."""
    import os
    env = dict(os.environ, GM_WORLD_STATE_BASE=tithonus)

    def run(tool, *words):
        return subprocess.run(["bash", str(ROOT / "tools" / tool), *words],
                              capture_output=True, text=True, env=env)
    r = run("gm-npc.sh", "promote", "Kelvin", "Ash")
    assert r.returncode == 1 and r.stdout == ""
    assert r.stderr.strip() == (
        '[ERROR] gm-npc.sh: unrecognized arguments: Ash. A name of several '
        'words goes in quotes, as one argument (--about "npc:Sister Agata").')
    r = run("gm-player.sh", "item")
    assert r.returncode == 1
    first, *usage = r.stderr.strip().splitlines()
    assert first == "[ERROR] gm-player.sh item: missing: add|remove|move|list."   # as the usage has it
    assert usage[0].startswith("Usage: gm-player.sh item ")
    r = run("gm-note.sh", "add", "x", "--wrong-flag")
    assert r.stderr.startswith("[ERROR] gm-note.sh: unrecognized arguments: --wrong-flag.\nUsage: ")
    r = run("gm-clock.sh", "due", "Transit Plates", "2091-11-14 08:25")   # quoted: no --due
    assert r.returncode == 1
    first, *usage = r.stderr.strip().splitlines()
    assert first == "[ERROR] gm-clock.sh due: one of the arguments --earlier --later --due-in --due is required."
    assert usage[0].startswith("Usage: gm-clock.sh due ") and "--due <time>" in " ".join(usage)
    assert "note_manager.py" not in r.stderr and "player_manager.py" not in r.stderr


def test_a_place_is_shown_as_its_card_and_its_exits_in_one_line(tithonus):
    import os
    env = dict(os.environ, GM_WORLD_STATE_BASE=tithonus)

    def run(tool, *words):
        return subprocess.run(["bash", str(ROOT / "tools" / tool), *words],
                              capture_output=True, text=True, env=env)
    out = run("gm-location.sh", "show", "The Helix Wards#Tank Hall").stdout
    assert out.startswith("=== The Helix Wards#Tank Hall ===\n")
    assert "\n  Exits: Pump Room (" in out
    assert run("gm-location.sh", "connections", "The Orrery").stdout.strip() == \
        "Exits of The Orrery: The Crown (the paths up the rise above the Arbor)"
    bad = run("gm-location.sh", "show", "Nowhere Land")
    assert bad.returncode == 1 and bad.stderr.startswith("[ERROR] No location 'Nowhere Land'")
