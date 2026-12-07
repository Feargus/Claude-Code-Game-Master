"""gm-note.sh: whatever isn't a subcommand is a fact to record.

So a mistyped subcommand, or a category in front of the fact, is refused rather
than recorded: "gm-note.sh get f1" is no fact "f1".
"""

import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(world, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / "gm-note.sh"), *args],
                          capture_output=True, text=True,
                          env=dict(os.environ, GM_WORLD_STATE_BASE=world))


def _facts(world):
    return json.loads((Path(world) / "campaigns" / "dungeon-crawler-carl" / "facts.json")
                      .read_text(encoding="utf-8"))


def test_a_fact_is_recorded_and_subcommands_are_not(dcc_world):
    r = _run(dcc_world, "The drop is at dawn", "--secret")
    assert r.returncode == 0, r.stderr
    assert re.fullmatch(r"\[SUCCESS\] Recorded f\d+", r.stdout.splitlines()[0])
    fid = r.stdout.split("[SUCCESS] Recorded ")[1].split()[0]
    assert _facts(dcc_world)[-1]["id"] == fid and "category" not in _facts(dcc_world)[-1]
    before = _facts(dcc_world)
    r = _run(dcc_world, "truth", fid, "partial")
    assert r.returncode == 0 and "[PARTIAL]" in r.stdout, r.stdout + r.stderr
    r = _run(dcc_world, "find", "--text", "dawn")
    assert r.returncode == 0 and "The drop is at dawn" in r.stdout
    assert len(_facts(dcc_world)) == len(before)          # `truth` and `find` recorded nothing


def test_the_old_form_and_single_words_are_refused(dcc_world):
    before = _facts(dcc_world)
    r = _run(dcc_world, "session_events", "Wren paid off Dekker")       # a category in front
    assert r.returncode == 1 and "has no category" in r.stderr and r.stdout == ""
    r = _run(dcc_world, "add", "lore", "The moon is a ship", "--secret")
    assert r.returncode == 1 and "has no category" in r.stderr
    for word in ("fnd", "categories", "session_events"):     # a slip, a removed command, a category
        r = _run(dcc_world, word)
        assert r.returncode == 1 and "is one word" in r.stderr and "find" in r.stderr, word
    r = _run(dcc_world, "get", "lore")               # gone: it printed facts.json raw
    assert r.returncode == 1 and "gm-note.sh recent" in r.stderr and r.stdout == ""
    r = _run(dcc_world, "find", "--category", "lore")
    assert r.returncode != 0
    assert _facts(dcc_world) == before


def test_a_beat_or_a_development_with_a_category_is_refused(dcc_world):
    before = _facts(dcc_world)
    r = _run(dcc_world, "beat", json.dumps([{"fact": "Carl waved.", "category": "session_events"}]))
    assert r.returncode == 1 and "has no category" in r.stderr
    r = subprocess.run(["bash", str(ROOT / "tools" / "gm-session.sh"), "world-tick",
                        json.dumps([{"fact": "It rained on Floor 3.", "category": "lore"}])],
                       capture_output=True, text=True,
                       env=dict(os.environ, GM_WORLD_STATE_BASE=dcc_world))
    assert r.returncode == 1 and "has no category" in r.stdout + r.stderr
    assert _facts(dcc_world) == before


def test_every_subcommand_is_passed_on_not_recorded(dcc_world):
    """gm-note.sh passes each subcommand of note_manager.py on: none is taken for a
    fact to record, so a new subcommand can't be left out of the wrapper."""
    names = set(re.findall(r'sub\.add_parser\("(\w+)"',
                           (ROOT / "lib" / "note_manager.py").read_text(encoding="utf-8")))
    assert {"tell", "at", "about", "plot", "witness"} <= names
    for name in sorted(names - {"add"}):
        r = _run(dcc_world, name, "--help")
        assert r.returncode == 0, (name, r.stderr)
        assert r.stdout.startswith(f"usage: gm-note.sh {name} "), (name, r.stdout[:80])


def test_at_moves_a_recorded_fact(dcc_world):
    """gm-note.sh at <fact id> "<place>" | --nowhere: where a recorded fact happened."""
    r = _run(dcc_world, "The drop is at dawn", "--secret", "--nowhere")
    fid = r.stdout.split("[SUCCESS] Recorded ")[1].split()[0]
    place = next(iter(json.loads((Path(dcc_world) / "campaigns" / "dungeon-crawler-carl"
                                  / "locations.json").read_text(encoding="utf-8"))))
    r = _run(dcc_world, "at", fid, place)
    assert r.returncode == 0 and r.stdout.startswith(f"[SUCCESS] {fid} happened at "), r.stderr
    assert _facts(dcc_world)[-1]["at"] == f"location:{place}"
    r = _run(dcc_world, "at", fid, "--nowhere")
    assert r.returncode == 0 and "nowhere in particular" in r.stdout, r.stderr
    assert "at" not in _facts(dcc_world)[-1]


def test_help_is_the_overview_of_every_command(dcc_world):
    """--help is no fact, and no add's help alone: the list of every command."""
    before = _facts(dcc_world)
    for word in ("--help", "-h", "help"):
        r = _run(dcc_world, word)
        assert r.returncode == 0 and r.stdout.startswith("Usage: gm-note.sh"), word
        assert "gm-note.sh witness" in r.stdout and "gm-note.sh truth" in r.stdout
    assert _facts(dcc_world) == before
