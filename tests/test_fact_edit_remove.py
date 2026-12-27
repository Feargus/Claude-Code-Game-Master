"""A recorded fact can be given a new text (gm-note.sh edit) or taken out of play
(gm-note.sh remove). A removed fact keeps its id in removed-facts.json, so no
other fact gets it; one that something points at can't be removed."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from consequence_manager import ConsequenceManager
from note_manager import NoteManager
from tests.campaign_helpers import refused

ROOT = Path(__file__).resolve().parent.parent
CAMPAIGN = "tithonus"


def _load(world, name):
    path = Path(world) / "campaigns" / CAMPAIGN / name
    return json.loads(path.read_text()) if path.exists() else None


def _fresh(world):
    (Path(world) / "campaigns" / CAMPAIGN / "facts.json").write_text("[]")
    return NoteManager(world)


def test_edit_replaces_the_text_and_follows_the_names(tithonus):
    nm = _fresh(tithonus)
    fid = nm.add_fact("Pell told Solt the stairs are trapped.")
    assert "npc:Pell Mardi" in _load(tithonus, "facts.json")[0]["about"]
    done = nm.edit_fact(fid, "The stairs down are trapped.")
    entry = _load(tithonus, "facts.json")[0]
    assert entry["fact"] == "The stairs down are trapped."
    assert done["old"] == "Pell told Solt the stairs are trapped."
    assert "npc:Pell Mardi" in done["dropped"] and "npc:Pell Mardi" not in entry.get("about", [])
    assert entry["holders"] == _load(tithonus, "facts.json")[0]["holders"]   # untouched


def test_edit_refuses_a_word_the_same_text_and_an_attitude(tithonus):
    nm = _fresh(tithonus)
    fid = nm.add_fact("The stairs are trapped.")
    for text in ("trapped", "The stairs are trapped."):
        with pytest.raises(ValueError, match="nothing was changed"):
            nm.edit_fact(fid, text)
    feeling = nm.set_attitude("npc:Pell Mardi", "wary")
    with pytest.raises(ValueError, match="attitude"):
        nm.edit_fact(feeling, "Pell likes Solt.")


def test_remove_keeps_the_fact_aside_and_its_id_is_never_given_again(tithonus):
    nm = _fresh(tithonus)
    nm.add_fact("The door is barred.")
    fid = nm.add_fact("The door is barred, said twice.")
    nm.remove_fact(fid)
    assert [f["id"] for f in _load(tithonus, "facts.json")] == ["f1"]
    removed = _load(tithonus, "removed-facts.json")
    assert removed[0]["id"] == fid and removed[0]["fact"] == "The door is barred, said twice."
    assert removed[0]["removed"]
    assert nm.add_fact("The window is open.") == "f3"


def test_remove_is_refused_while_something_points_at_the_fact(tithonus):
    nm = _fresh(tithonus)
    truth = nm.add_fact("The vault holds nothing.", secret=True)
    lie = nm.add_fact("The vault holds gold.", truth="wrong", version_of=truth)
    told = nm.add_fact("The guards change at dawn.", secret=True)
    cm = ConsequenceManager(tithonus)
    cm.add_consequence("Word gets out", "Solt talks to the guards",
                       effects=[{"type": "tell", "fact": told, "holders": ["street"]}])
    with pytest.raises(ValueError, match=f"{lie} is a version of it"):
        nm.remove_fact(truth)
    with pytest.raises(ValueError, match="tells it when it fires"):
        nm.remove_fact(told)
    assert len(_load(tithonus, "facts.json")) == 3                 # nothing was removed
    nm.remove_fact(lie)
    nm.remove_fact(truth)                                            # free now


def test_cli_edit_and_remove(tithonus):
    nm = _fresh(tithonus)
    fid = nm.add_fact("The stairs are trapped, Pell says.")
    env = dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus))

    def run(*args):
        return subprocess.run(["bash", "tools/gm-note.sh", *args], cwd=ROOT, env=env,
                              capture_output=True, text=True)

    r = run("edit", fid, "The stairs are trapped.")
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    assert lines[0] == f"[SUCCESS] Edited fact {fid}"
    assert lines[1] == "  It said: The stairs are trapped, Pell says."
    r = run("remove", fid)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[:2] == [f"[SUCCESS] Removed fact {fid}",
                                         "  It said: The stairs are trapped."]
    r = run("remove", fid)
    assert r.returncode == 1 and r.stderr.startswith("[ERROR] No fact")


# --- who told it (--from) -----------------------------------------------------

def test_tell_from_records_the_telling(tithonus):
    nm = _fresh(tithonus)
    fid = nm.add_fact("The vault code is 0451.", holders=["npc:Pell Mardi"])
    assert nm.tell(fid, ["player"], by="Pell Mardi") == ["player"]
    entry = _load(tithonus, "facts.json")[0]
    assert entry["holders"] == ["npc:Pell Mardi", "player"]
    told = entry["told"][0]
    assert told["to"] == ["player"] and told["by"] == "npc:Pell Mardi"


def test_a_teller_must_know_the_fact_they_tell(tithonus):
    nm = _fresh(tithonus)
    truth = nm.add_fact("The vault holds nothing.", secret=True)
    lie = nm.add_fact("The vault holds gold.", holders=["npc:Pell Mardi"],
                      truth="wrong", version_of=truth)
    with pytest.raises(ValueError, match="doesn't know"):
        nm.tell(truth, ["player"], by="Pell Mardi")         # he holds only the lie
    assert nm.tell(lie, ["player"], by="Pell Mardi") == ["player"]
    assert "player" not in _load(tithonus, "facts.json")[0]["holders"]


def test_a_version_someone_tells_needs_them_to_know_a_version(tithonus):
    nm = _fresh(tithonus)
    truth = nm.add_fact("The guards change at dawn.", holders=["npc:Pell Mardi"])
    stranger = nm.add_fact("The guards never change.", holders=["player"], by="Pell Mardi",
                           truth="partial", version_of=truth)
    entry = _load(tithonus, "facts.json")[-1]
    assert entry["id"] == stranger and "npc:Pell Mardi" in entry["holders"]
    assert entry["told"] == [{"to": ["player"], "by": "npc:Pell Mardi"}]
    secret = nm.add_fact("The vault holds nothing.", secret=True)
    refused(nm.add_fact, "The vault holds gold.", holders=["player"], by="Pell Mardi",
                       truth="wrong", version_of=secret)          # he knows no version
