"""about: who or what a fact concerns, with the name cross-check.

The ids given are checked (an unknown one refuses the fact); names found in
the text are added by themselves and reported, and --not-about drops a wrong
one. `gm-note.sh about` changes a recorded fact's list.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from json_ops import JsonOperations
from note_manager import NoteManager
from tests.campaign_helpers import refused
from world_ids import WorldIds
from world_tick import WorldTick, WorldTickError

CAMPAIGN = "tithonus"


def _cdir(world):
    return Path(world) / "campaigns" / CAMPAIGN


def _fact(world, fid):
    facts = json.loads((_cdir(world) / "facts.json").read_text(encoding="utf-8"))
    return next(f for f in facts
                if isinstance(f, dict) and f.get("id") == fid)


def _ids(world):
    return WorldIds(JsonOperations(str(_cdir(world))))


# ---------- finding names in the text ----------

@pytest.mark.parametrize("text, expected", [
    ("Noor met Pell in the Orrery.",
     ["player", "npc:Pell Mardi", "location:The Orrery"]),
    ("Oduya sulked.", ["npc:Mother Oduya"]),                    # by an alias
    ("pell mardi, the orrery", []),                            # lower case: not a name
    ("Pell Mardi's map of The Orrery", ["npc:Pell Mardi", "location:The Orrery"]),
    ("Solt, Solt and Solt", ["npc:Inspector Maren Solt"]),                        # once
    ("The Soltberg sign", []),                                   # whole names only
])
def test_mentioned(tithonus, text, expected):
    assert _ids(tithonus).mentioned(text) == expected


def test_a_name_inside_a_longer_one_counts_once(tithonus):
    locs = _cdir(tithonus) / "locations.json"
    data = json.loads(locs.read_text(encoding="utf-8"))
    data["Wards"] = {}
    locs.write_text(json.dumps(data))
    assert _ids(tithonus).mentioned("In the Helix Wards.") == ["location:The Helix Wards"]   # nor Helix


def test_aliases_count(tithonus):
    npcs = _cdir(tithonus) / "npcs.json"
    data = json.loads(npcs.read_text(encoding="utf-8"))
    data["Pell Mardi"]["identity"]["aliases"] = ["the Manager"]
    npcs.write_text(json.dumps(data))
    assert _ids(tithonus).mentioned("The Manager is late.") == ["npc:Pell Mardi"]


# ---------- recording ----------

def test_names_in_the_text_are_added_and_reported(tithonus, capsys):
    fid = NoteManager(tithonus).add_fact("Pell paid the debt",
                                          about=["location:the orrery"])
    assert _fact(tithonus, fid)["about"] == ["location:The Orrery", "npc:Pell Mardi"]
    out = capsys.readouterr().out
    assert out.splitlines()[:2] == [f"[SUCCESS] Recorded {fid}",
                                    f"[CHECK] holders: {', '.join(_fact(tithonus, fid)['holders'])}; "
                                    "about: location:The Orrery, npc:Pell Mardi; "
                                    f"at: {_fact(tithonus, fid)['at']}"]


def test_not_about_drops_a_found_name(tithonus):
    fid = NoteManager(tithonus).add_fact("Inspector Maren Solt's mother named a cat after Pell",
                                          not_about=["Pell Mardi"])
    assert _fact(tithonus, fid)["about"] == ["npc:Inspector Maren Solt"]


def test_no_names_no_about_field(tithonus):
    fid = NoteManager(tithonus).add_fact("The rain is acid")
    assert "about" not in _fact(tithonus, fid)


def test_an_unknown_id_refuses_the_fact(tithonus, capsys):
    before = (_cdir(tithonus) / "facts.json").read_text(encoding="utf-8")
    err = refused(NoteManager(tithonus).add_fact, "x", about=["npc:Pell Mardy"])
    assert "did you mean: npc:Pell Mardi" in err and "Nothing was recorded." in err
    assert (_cdir(tithonus) / "facts.json").read_text(encoding="utf-8") == before


def test_set_about_adds_and_removes(tithonus):
    nm = NoteManager(tithonus)
    fid = nm.add_fact("Solt sleeps")
    assert nm.set_about(fid, add=["Pell Mardi"], remove=["npc:Inspector Maren Solt"]) == ["npc:Pell Mardi"]
    assert _fact(tithonus, fid)["about"] == ["npc:Pell Mardi"]
    assert nm.set_about(fid, remove=["Pell Mardi"]) == []
    assert "about" not in _fact(tithonus, fid)
    with pytest.raises(ValueError, match="No fact"):
        nm.set_about("f9999", add=["Inspector Maren Solt"])
    with pytest.raises(ValueError, match="did you mean"):
        nm.set_about(fid, add=["npc:Pell Mardy"])


# ---------- other writers ----------

def test_world_tick_takes_about_and_finds_names(tithonus):
    applied = WorldTick(tithonus).apply([
        {"fact": "Pell sold the map.", "about": ["location:The Orrery"]}])
    assert _fact(tithonus, applied[0]["fact"])["about"] == [
        "location:The Orrery", "npc:Pell Mardi"]


def test_world_tick_refuses_an_unknown_about_and_keeps_nothing(tithonus):
    before = (_cdir(tithonus) / "facts.json").read_text(encoding="utf-8")
    with pytest.raises(WorldTickError, match="No npc 'Nobody'"):
        WorldTick(tithonus).apply([{"fact": "a"}, {"fact": "b", "about": ["npc:Nobody"]}])
    assert (_cdir(tithonus) / "facts.json").read_text(encoding="utf-8") == before


def test_an_npc_death_is_about_the_npc(tithonus):
    from npc_manager import NPCManager
    result = NPCManager(tithonus).kill_npc("Pell Mardi", cause="fell")
    assert _fact(tithonus, result["fact"])["about"] == ["npc:Pell Mardi"]


def test_cli(tithonus):
    root = Path(__file__).resolve().parent.parent
    run = lambda *a: subprocess.run(  # noqa: E731
        [sys.executable, str(root / "lib" / "tool.py"), "note_manager", *a],
        capture_output=True, text=True, cwd=str(Path(tithonus).parent))
    r = run("add", "Solt hums", "--about", "The Orrery", "--not-about", "Inspector Maren Solt")
    assert r.returncode == 0, r.stderr
    assert "about: location:The Orrery" in r.stdout
    fid = r.stdout.split("[SUCCESS] Recorded ")[1].split()[0]
    r = run("about", fid, "--add", "player")
    assert r.returncode == 0 and "location:The Orrery, player" in r.stdout
    r = run("add", "Somebody hums", "--about", "npc:Nobody")
    assert r.returncode == 1 and "Nothing was recorded." in r.stderr
