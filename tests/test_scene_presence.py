"""Who is in the scene (gm-scene.sh, lib/scene_manager.py).

Presence is the party plus the scene list, kept by enter/leave. Every move
resets it to the party; a list stored for another location is stale. Location
tags only say where an NPC is usually found: a hint in the brief.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib.consequence_manager import ConsequenceManager
from lib.location_manager import LocationManager
from lib.scene_manager import SceneManager
from lib.session_manager import SessionManager

ROOT = Path(__file__).resolve().parent.parent
CAMPAIGN = "tithonus"
PARTY = {"Inspector Maren Solt"}  # who goes with the character in the test campaign


def _cdir(world):
    return Path(world) / "campaigns" / CAMPAIGN


def _overview(world):
    return json.loads((_cdir(world) / "campaign-overview.json").read_text(encoding="utf-8"))


def test_only_the_party_is_present_at_first(tithonus):
    assert set(SceneManager(tithonus).present()) == PARTY


def test_enter_and_leave(tithonus):
    sm = SceneManager(tithonus)
    result = sm.enter(["pell mardi", "npc:Marta Quill", "Inspector Maren Solt"])
    assert result == {"entered": ["Pell Mardi", "Marta Quill"], "already": ["Inspector Maren Solt"]}
    assert set(sm.present()) == PARTY | {"Pell Mardi", "Marta Quill"}
    assert sm.enter(["Pell Mardi"]) == {"entered": [], "already": ["Pell Mardi"]}
    assert sm.leave(["Marta Quill"]) == ["Marta Quill"]
    assert sm.leave(["Marta Quill"]) == []
    assert set(sm.present()) == PARTY | {"Pell Mardi"}


def test_refusals_change_nothing(tithonus):
    sm = SceneManager(tithonus)
    with pytest.raises(ValueError, match="did you mean: npc:Pell Mardi"):
        sm.enter(["Pell Mardy", "Yusra Lind"])          # one bad name: nobody enters
    assert set(sm.present()) == PARTY
    npcs_file = _cdir(tithonus) / "npcs.json"
    npcs = json.loads(npcs_file.read_text(encoding="utf-8"))
    npcs["Yusra Lind"]["status"] = {"state": "dead"}
    npcs_file.write_text(json.dumps(npcs))
    with pytest.raises(ValueError, match="dead"):
        sm.enter(["Yusra Lind"])
    with pytest.raises(ValueError, match="party members"):
        sm.leave(["Inspector Maren Solt"])


def test_a_move_resets_the_scene_to_the_party(tithonus):
    SceneManager(tithonus).enter(["Pell Mardi"])
    LocationManager(tithonus).set_description("The Orrery", "Brass ribs, and a slow model of the planets.")
    SessionManager(tithonus).move_party("The Orrery")
    scene = _overview(tithonus)["scene"]
    assert scene == {"location": "The Orrery", "present": []}
    assert set(SceneManager(tithonus).present()) == PARTY


def test_moving_to_the_same_place_keeps_the_scene(tithonus):
    sm = SceneManager(tithonus)
    sm.enter(["Pell Mardi"])
    LocationManager(tithonus).set_description(sm.location(), "A long hall of tanks.")
    SessionManager(tithonus).move_party(sm.location())
    assert "Pell Mardi" in sm.present()


def test_a_list_for_another_location_is_stale(tithonus):
    p = _cdir(tithonus) / "campaign-overview.json"
    overview = _overview(tithonus)
    overview["scene"] = {"location": "Somewhere Else", "present": ["Pell Mardi"]}
    p.write_text(json.dumps(overview))
    assert "Pell Mardi" not in SceneManager(tithonus).present()


def test_tags_are_a_hint_not_presence(tithonus):
    sm = SceneManager(tithonus)
    npcs_file = _cdir(tithonus) / "npcs.json"
    npcs = json.loads(npcs_file.read_text(encoding="utf-8"))
    npcs["Pell Mardi"]["places"]["usual"].append(sm.location())
    npcs_file.write_text(json.dumps(npcs))
    assert "Pell Mardi" not in sm.present()

    def usually_here():
        brief = SessionManager(tithonus).get_full_context().splitlines()
        return next(line for line in brief if line.startswith("Usually found here, not in the scene: "))
    assert "Pell Mardi" in usually_here()
    sm.enter(["Pell Mardi"])
    assert "Pell Mardi" not in usually_here()


def test_on_npc_fires_when_someone_enters(tithonus):
    """gm-scene.sh enter runs the consequence check, like a move does."""
    cid = ConsequenceManager(tithonus).add_consequence(
        "Pell hands over the key", "x", trigger_type="on_npc", match="Pell Mardi")
    env = {**os.environ, "GM_WORLD_STATE_BASE": str(tithonus)}
    r = subprocess.run(["bash", str(ROOT / "tools" / "gm-scene.sh"), "enter", "Pell Mardi"],
                       cwd=str(ROOT), capture_output=True, text=True, env=env, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.startswith("[SUCCESS] Pell Mardi is here\nPell Mardi (")       # then the card
    assert cid in r.stdout and "Pell hands over the key" in r.stdout


def test_enter_and_leave_say_who_in_one_line(tithonus):
    env = {**os.environ, "GM_WORLD_STATE_BASE": str(tithonus)}
    run = lambda *a: subprocess.run(  # noqa: E731
        ["bash", str(ROOT / "tools" / "gm-scene.sh"), *a],
        cwd=str(ROOT), capture_output=True, text=True, env=env, timeout=60).stdout
    assert run("enter", "Pell Mardi").startswith("[SUCCESS] Pell Mardi is here\n")
    assert run("enter", "Pell Mardi") == "[SUCCESS] Nothing to do: Pell Mardi was here already\n"
    assert run("leave", "Pell Mardi").splitlines()[0] == "[SUCCESS] Pell Mardi left"      # then: test_aims.py
    assert run("leave", "Pell Mardi") == "[SUCCESS] Nothing to do: Pell Mardi wasn't in the scene\n"


def test_cli_refusal_and_show(tithonus):
    env = {**os.environ, "GM_WORLD_STATE_BASE": str(tithonus)}
    run = lambda *a: subprocess.run(  # noqa: E731
        ["bash", str(ROOT / "tools" / "gm-scene.sh"), *a],
        cwd=str(ROOT), capture_output=True, text=True, env=env, timeout=60)
    r = run("enter", "Pell Mardy")
    assert r.returncode == 1 and "did you mean: npc:Pell Mardi" in r.stderr
    r = run()                       # the whole scene, as cards
    assert r.returncode == 0 and r.stdout.startswith("SCENE: ") and "\nInspector Maren Solt (" in r.stdout


# ---------- a usual place is optional ----------

def test_create_without_a_usual_place(tithonus, capsys):
    """A person can be a sketch named in the story, with no usual place yet. A place
    given must exist."""
    from lib.npc_manager import NPCManager
    nm = NPCManager(tithonus)
    assert not nm.create_npc("Vex", "a fixer", "neutral", locations=["The Orery"])
    assert "did you mean: location:The Orrery" in capsys.readouterr().err
    assert not nm.create_npc("Vex", "a fixer", "neutral", locations=["The Orrery"], nowhere=True)
    assert "Vex" not in json.loads((_cdir(tithonus) / "npcs.json").read_text(encoding="utf-8"))
    assert nm.create_npc("Vex", "a fixer", "neutral")
    assert "[SUCCESS] Created NPC Vex" in capsys.readouterr().out
    assert json.loads((_cdir(tithonus) / "npcs.json").read_text(encoding="utf-8"))["Vex"][
        "places"] == {"usual": []}


def test_create_with_places_or_nowhere(tithonus, capsys):
    from lib.npc_manager import NPCManager
    nm = NPCManager(tithonus)
    assert nm.create_npc("Vex", "a fixer", "neutral", locations=["the orrery", "The Well"])
    assert "Created NPC Vex" in capsys.readouterr().out
    assert nm.create_npc("The Voice", "lives on a chip", "neutral", nowhere=True)
    npcs = json.loads((_cdir(tithonus) / "npcs.json").read_text(encoding="utf-8"))
    assert npcs["Vex"]["places"]["usual"] == ["The Orrery", "The Well"]
    assert npcs["The Voice"]["places"]["usual"] == []
    assert npcs["Vex"]["identity"] == {"name": "Vex", "role": "a fixer"}
    assert "Vex" not in SceneManager(tithonus).present()   # created is not entered


# ---------- changing usual places ----------

def _tags(world, npc):
    return json.loads((_cdir(world) / "npcs.json").read_text(encoding="utf-8"))[npc]["places"]["usual"]


def test_tag_location_checks_names_and_keeps_order(tithonus, capsys):
    from lib.npc_manager import NPCManager
    nm = NPCManager(tithonus)
    before = _tags(tithonus, "Pell Mardi")
    assert nm.tag_location("pell mardi", "the orrery", "The Well")
    assert _tags(tithonus, "Pell Mardi") == before + ["The Orrery", "The Well"]
    assert nm.tag_location("Pell Mardi", "The Orrery")              # already there
    assert "(no change)" in capsys.readouterr().out
    assert not nm.tag_location("Pell Mardi", "The Orery")
    assert "did you mean: location:The Orrery" in capsys.readouterr().err
    assert not nm.tag_location("Pell Mardy", "The Orrery")
    assert "did you mean: npc:Pell Mardi" in capsys.readouterr().err


def test_a_usual_place_after_nowhere(tithonus):
    from lib.npc_manager import NPCManager
    nm = NPCManager(tithonus)
    nm.create_npc("The Voice", "lives on a chip", "neutral", nowhere=True)
    nm.tag_location("The Voice", "The Orrery")
    npc = json.loads((_cdir(tithonus) / "npcs.json").read_text(encoding="utf-8"))["The Voice"]
    assert npc["places"]["usual"] == ["The Orrery"]


def test_a_usual_place_is_added_and_taken_off_by_any_of_its_names(tithonus, capsys):
    from lib.npc_manager import NPCManager
    from lib.world_ids import change_aliases
    nm = NPCManager(tithonus)
    change_aliases(nm.json_ops, "location", "Strand House", ["Strand's"])
    for name in ("Strand's", "location:Strand House", "strand house"):
        nm.create_npc("The Voice", "lives on a chip", "neutral", nowhere=True, another=True)
        assert nm.tag_location("The Voice", name) and _tags(tithonus, "The Voice") == ["Strand House"]
        assert nm.tag_location("The Voice", "The Orrery", remove=[name])
        assert _tags(tithonus, "The Voice") == ["The Orrery"]
        assert nm.tag_location("The Voice", remove=["The Orrery"]) and _tags(tithonus, "The Voice") == []
    assert not nm.tag_location("The Voice", remove=["The Orrery"])
    assert "has no usual place 'The Orrery'" in capsys.readouterr().err


# ---------- listeners: they hear the scene without being in it ----------

def test_a_listener_learns_the_scenes_facts_without_being_here(tithonus):
    """A listener is a default holder of every fact recorded here, but has no card and is
    not present; a message to someone away goes to them with --also, not with --holders."""
    from lib.note_manager import NoteManager
    from lib.world_ids import WorldIds
    sm = SceneManager(tithonus)
    assert sm.listen(["Pell Mardi", "faction:heirs"]) == {
        "listening": ["npc:Pell Mardi", "faction:heirs"], "already": [], "here": []}
    assert "Pell Mardi" not in sm.present()
    assert WorldIds(sm.json_ops).present(listening=False) == ["player"] + [
        f"npc:{n}" for n in sm.present()]
    nm = NoteManager(tithonus)
    held = lambda fid: next(f for f in json.loads((_cdir(tithonus) / "facts.json").read_text())  # noqa: E731
                            if f.get("id") == fid)["holders"]
    said = nm.add_fact("Solt tells Oduya the stairs are on the far side of the garden.")
    assert {"npc:Pell Mardi", "faction:heirs"} <= set(held(said))
    sent = nm.add_fact("Solt messages Yusra that she found the stairs.", also=["Yusra Lind"])
    assert {"npc:Pell Mardi", "faction:heirs", "npc:Yusra Lind"} <= set(held(sent))
    whisper = nm.add_fact("Solt whispers to Oduya that she is scared.", holders=["player", "Mother Oduya"])
    assert "npc:Pell Mardi" not in held(whisper)
    assert sm.listen(["Pell Mardi", "Inspector Maren Solt"]) == {"listening": [], "already": ["npc:Pell Mardi"],
                                                "here": ["npc:Inspector Maren Solt"]}
    assert sm.stop_listening(["Pell Mardi"]) == ["npc:Pell Mardi"]
    assert sm.listening() == ["faction:heirs"]


def test_a_move_resets_the_listeners_as_the_scene(tithonus):
    sm = SceneManager(tithonus)
    sm.listen(["Pell Mardi"])
    sm.enter(["Marta Quill"])
    assert sm.listening() == ["npc:Pell Mardi"]                 # entering keeps them
    LocationManager(tithonus).set_description("The Orrery", "Brass ribs, and a slow model of the planets.")
    SessionManager(tithonus).move_party("The Orrery")
    assert sm.listening() == []
    with pytest.raises(ValueError, match="a listener is an NPC or a faction"):
        sm.listen(["street"])


def test_the_listen_command_and_the_scene_card(tithonus):
    env = dict(os.environ, GM_WORLD_STATE_BASE=tithonus)

    def run(*words):
        return subprocess.run(["bash", str(ROOT / "tools" / "gm-scene.sh"), *words],
                              capture_output=True, text=True, env=env)
    r = run("listen", "Pell Mardi", "faction:heirs")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[0].startswith("[SUCCESS] Pell Mardi and ")
    assert "until the next move" in r.stdout
    shown = run().stdout
    assert "Listening, not here (every fact recorded here goes to them too): Pell Mardi, " in shown
    assert "=== Pell" not in shown and "\nPell Mardi (" not in shown        # no card
    r = run("listen", "--stop", "Pell Mardi")
    assert r.stdout == "[SUCCESS] Pell Mardi no longer listens\n"
    r = run("listen", "Nobody Atall")
    assert r.returncode == 1 and r.stderr.startswith("[ERROR] ")
