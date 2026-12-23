"""gm-note.sh: whatever begins with no command is a fact to record (the word add left out).

So a mistyped command is refused rather than recorded: "gm-note.sh get f1" is no
fact "f1".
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
    assert _facts(dcc_world)[-1]["id"] == fid
    before = _facts(dcc_world)
    r = _run(dcc_world, "truth", fid, "partial")
    assert r.returncode == 0 and "[PARTIAL]" in r.stdout, r.stdout + r.stderr
    r = _run(dcc_world, "find", "--text", "dawn")
    assert r.returncode == 0 and "The drop is at dawn" in r.stdout
    assert len(_facts(dcc_world)) == len(before)          # `truth` and `find` recorded nothing


def test_a_slip_is_refused_not_recorded(dcc_world):
    """A command there is not, a single word, two texts for one fact."""
    before = _facts(dcc_world)
    for words in (["fnd"], ["get", "f1"]):
        r = _run(dcc_world, *words)
        assert r.returncode == 1 and r.stdout == ""
        assert f"no command '{words[0]}'. It has: add, beat, tell, " in r.stderr
        assert r.stderr.rstrip().endswith("Nothing was recorded.")
    r = _run(dcc_world, "add", "lore")
    assert r.returncode == 1 and "is one word" in r.stderr
    r = _run(dcc_world, "add", "The moon is a ship", "It has a crew", "--secret")
    assert r.returncode == 1 and "unrecognized arguments: It has a crew" in r.stderr
    assert _facts(dcc_world) == before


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
