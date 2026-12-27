"""A consequence can have several structured triggers ("at the Yard, or when Wren is present"); any
one fires it."""

import json
import re
import subprocess
import sys
from pathlib import Path

from consequence_manager import ConsequenceManager
from tests.campaign_helpers import refused

ROOT = Path(__file__).resolve().parent.parent


def _consq_path(world):
    return Path(world) / "campaigns" / "tithonus" / "consequences.json"


def _entry(world, cid):
    data = json.loads(_consq_path(world).read_text(encoding="utf-8"))
    return next(c for c in data["active"] if c["id"] == cid)


TWO = [{"type": "on_location", "match": "The Mirror Arrays"}, {"type": "on_npc", "match": "Pell Mardi"}]
STORED = [{"type": "on_location", "match": "location:The Mirror Arrays"},
          {"type": "on_npc", "match": "npc:Pell Mardi"}]


def test_stores_a_list_of_triggers(tithonus):
    cid = ConsequenceManager(tithonus).add_consequence(
        "Priests come asking", "at the Junction or when Pell is around", triggers=TWO)
    assert _entry(tithonus, cid)["triggers"] == STORED


def test_any_one_trigger_fires_it(tithonus):
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("Priests come asking", "free text", triggers=TWO)
    c = _entry(tithonus, cid)
    at_yard = {"location": "The Mirror Arrays", "present_npcs": []}
    with_wren = {"location": "The Well", "present_npcs": ["Pell Mardi"]}
    neither = {"location": "The Well", "present_npcs": ["Hessa Tolland"]}
    assert cm._matches_now(c, at_yard)
    assert "Pell Mardi" in cm._matches_now(c, with_wren)
    assert cm._matches_now(c, neither) == ""


def test_single_shorthand_and_list_combine(tithonus):
    cid = ConsequenceManager(tithonus).add_consequence(
        "x", "y", trigger_type="on_time", match="night", triggers=TWO[:1])
    assert _entry(tithonus, cid)["triggers"] == [
        STORED[0], {"type": "on_time", "match": "night"}]


def test_refuses_a_bad_trigger_in_the_list(tithonus):
    cm = ConsequenceManager(tithonus)
    refused(cm.add_consequence, "x", "y", triggers=[TWO[0], {"type": "on_time", "match": "2189-10-26"}])
    refused(cm.add_consequence, "x", "y", triggers=[{"type": "on_location", "match": ""}])
    refused(cm.add_consequence, "x", "y", triggers=[{"type": "on_whim", "match": "z"}])


def _cli(world, *args):
    return subprocess.run(
        [sys.executable, str(ROOT / "lib" / "tool.py"), "consequence_manager", "add", *args],
        capture_output=True, text=True, cwd=str(Path(world).parent))


def test_cli_pairs_repeated_flags_in_order(tithonus):
    r = _cli(tithonus, "Priests come asking", "free text",
             "--trigger-type", "on_location", "--match", "The Mirror Arrays",
             "--trigger-type", "on_npc", "--match", "Pell Mardi")
    assert r.returncode == 0, r.stdout + r.stderr
    cid = re.search(r"Added consequence (\w+)", r.stdout).group(1)
    assert _entry(tithonus, cid)["triggers"] == STORED


def test_cli_refuses_unpaired_flags(tithonus):
    r = _cli(tithonus, "x", "y", "--trigger-type", "on_location",
             "--trigger-type", "on_npc", "--match", "Wren")
    assert r.returncode == 1
    assert "exactly one --match per --trigger-type" in r.stderr
