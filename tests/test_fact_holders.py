"""holders: who knows a fact.

In a scene the default is the player plus the NPCs present (party members and
the scene list; never the dead). --holders replaces
the default, --secret means nobody (what nobody knows yet), and `gm-note.sh tell`
adds holders later. Off-screen facts from /gm world default to nobody. A place
can't be a holder.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from lib.note_manager import NoteManager
from lib.world_tick import WorldTick, WorldTickError

CAMPAIGN = "tithonus"
PARTY = ["player", "npc:Inspector Maren Solt"]  # who is there in the test campaign


def _cdir(world):
    return Path(world) / "campaigns" / CAMPAIGN


def _fact(world, fid):
    facts = json.loads((_cdir(world) / "facts.json").read_text(encoding="utf-8"))
    return next(f for f in facts
                if isinstance(f, dict) and f.get("id") == fid)


def _edit_npcs(world, change):
    p = _cdir(world) / "npcs.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    change(data)
    p.write_text(json.dumps(data))


def test_default_is_the_player_and_who_is_present(tithonus, capsys):
    fid = NoteManager(tithonus).add_fact("The crate was empty")
    assert _fact(tithonus, fid)["holders"] == PARTY
    assert "[CHECK] holders: player, npc:Inspector Maren Solt" in capsys.readouterr().out


def test_npcs_in_the_scene_count_and_the_dead_do_not(tithonus):
    from tests.campaign_helpers import put_in_scene
    put_in_scene(_cdir(tithonus), "Pell Mardi")
    _edit_npcs(tithonus, lambda npcs: npcs["Inspector Maren Solt"]["status"].update(state="dead"))
    fid = NoteManager(tithonus).add_fact("x")
    holders = _fact(tithonus, fid)["holders"]
    assert "npc:Pell Mardi" in holders and "npc:Inspector Maren Solt" not in holders


def test_holders_replace_the_default(tithonus):
    fid = NoteManager(tithonus).add_fact("x", holders=["Pell Mardi", "street"])
    assert _fact(tithonus, fid)["holders"] == ["npc:Pell Mardi", "street"]


def test_also_adds_to_the_default(tithonus):
    nm = NoteManager(tithonus)
    fid = nm.add_fact("x", also=["Pell Mardi", "Inspector Maren Solt"])
    assert _fact(tithonus, fid)["holders"] == PARTY + ["npc:Pell Mardi"]
    assert nm.add_fact("x", also=["Inspector Maren Solt"], holders=["Inspector Maren Solt"]) == ""
    assert nm.add_fact("x", also=["Inspector Maren Solt"], secret=True) == ""


def test_secret_means_nobody(tithonus, capsys):
    nm = NoteManager(tithonus)
    fid = nm.add_fact("The vault code is 0451", secret=True)
    assert _fact(tithonus, fid)["holders"] == []
    assert "[CHECK] holders: nobody (secret)" in capsys.readouterr().out
    assert nm.add_fact("x", holders=["Inspector Maren Solt"], secret=True) == ""


def test_a_fact_nobody_knows_names_who_it_is_about(tithonus, capsys):
    """Whoever did it or saw it knows it: a fact nobody holds that is about people
    or factions names them, with the tell; one about a thing, a fact someone holds
    and the dead name nobody."""
    nm = NoteManager(tithonus)
    fid = nm.add_fact("Pell hid the map under the floor", secret=True)
    out = capsys.readouterr().out
    assert f"[CHECK] {fid} is known to nobody, though it is about npc:Pell Mardi: whoever " \
        f"did it or saw it knows it. If they do: bash tools/gm-note.sh tell {fid} " \
        f"\"npc:Pell Mardi\"" in out
    nm.add_fact("The vault code is 0451", secret=True)
    nm.add_fact("Pell hid the key", holders=["Pell Mardi"])
    _edit_npcs(tithonus, lambda npcs: npcs["Bram Halvorsen"].update(status={"state": "dead"}))
    nm.add_fact("Bram swallowed the key", secret=True)
    assert "known to nobody, though" not in capsys.readouterr().out
    WorldTick(tithonus).apply([{"fact": "Pell sold the map."}])
    assert "is known to nobody, though it is about npc:Pell Mardi" in capsys.readouterr().out


def test_a_secret_death_does_not_name_the_dead(tithonus):
    from lib.npc_manager import NPCManager
    manager = NPCManager(tithonus)
    manager.kill_npc("Pell Mardi", "poisoned by Bram", secret=True)
    assert "npc:Bram Halvorsen" in manager.death_lines and "npc:Pell Mardi\"" not in manager.death_lines


def test_a_place_cannot_know(tithonus, capsys):
    assert NoteManager(tithonus).add_fact("x", holders=["location:The Orrery"]) == ""
    assert "a place can't know" in capsys.readouterr().err


def test_tell_adds_only_the_new(tithonus):
    nm = NoteManager(tithonus)
    fid = nm.add_fact("x", secret=True)
    assert nm.tell(fid, ["Pell Mardi", "public"]) == ["npc:Pell Mardi", "public"]
    assert nm.tell(fid, ["npc:pell mardi", "Inspector Maren Solt"]) == ["npc:Inspector Maren Solt"]   # Pell knew already
    assert _fact(tithonus, fid)["holders"] == ["npc:Pell Mardi", "public", "npc:Inspector Maren Solt"]
    assert nm.tell(fid, ["Inspector Maren Solt"]) == []
    with pytest.raises(ValueError, match="No fact"):
        nm.tell("f9999", ["Inspector Maren Solt"])
    with pytest.raises(ValueError, match="place"):
        nm.tell(fid, ["The Orrery"])


def test_world_tick_defaults_to_nobody_but_takes_holders(tithonus):
    applied = WorldTick(tithonus).apply([
        {"fact": "Pell sold the map."},
        {"fact": "Quill heard of it.", "holders": ["npc:Marta Quill", "street"]}])
    assert _fact(tithonus, applied[0]["fact"])["holders"] == []
    assert _fact(tithonus, applied[1]["fact"])["holders"] == ["npc:Marta Quill", "street"]


def test_world_tick_refuses_a_bad_holder_and_keeps_nothing(tithonus):
    before = (_cdir(tithonus) / "facts.json").read_text(encoding="utf-8")
    with pytest.raises(WorldTickError, match="holders"):
        WorldTick(tithonus).apply([{"fact": "a"}, {"fact": "b", "holders": ["The Orrery"]}])
    assert (_cdir(tithonus) / "facts.json").read_text(encoding="utf-8") == before


def test_cli(tithonus):
    root = Path(__file__).resolve().parent.parent
    run = lambda *a: subprocess.run(  # noqa: E731
        [sys.executable, str(root / "lib" / "note_manager.py"), *a],
        capture_output=True, text=True, cwd=str(Path(tithonus).parent))
    r = run("add", "The code is 0451", "--secret")
    assert r.returncode == 0, r.stderr
    fid = r.stdout.split("[SUCCESS] Recorded ")[1].split()[0]
    r = run("tell", fid, "Pell Mardi", "street")
    assert r.returncode == 0 and f"[SUCCESS] Told {fid} to npc:Pell Mardi, street" in r.stdout
    r = run("tell", fid, "Pell Mardi")
    assert f"they knew {fid} already" in r.stdout
    r = run("add", "Solt saw it", "--holders", "Inspector Maren Solt", "--holders", "player")
    assert r.returncode == 0 and "[CHECK] holders: npc:Inspector Maren Solt, player" in r.stdout


def test_several_facts_are_told_at_once_in_one_line(tithonus):
    """`tell f1 f2 <holder>...`: the fact ids first, then who learns them; one line
    for all. Anything unknown, and nothing is told: one line too."""
    import json
    root = Path(__file__).resolve().parent.parent

    def run(*words):
        return subprocess.run([sys.executable, str(root / "lib" / "note_manager.py"), *words],
                              capture_output=True, text=True, cwd=str(Path(tithonus).parent))
    nm = NoteManager(tithonus)
    first, second, known = (nm.add_fact(t, holders=["npc:Inspector Maren Solt"], nowhere=True) for t in
                            ("The code is 0451", "The vault is under the bridge",
                             "The guard sleeps at noon"))
    nm.tell(known, ["Pell Mardi"])
    before = (_cdir(tithonus) / "facts.json").read_text(encoding="utf-8")
    for wrong, why in (((first, "f999", "Pell Mardi"), "No fact 'f999'"),
                       ((first, second, "Nobody Atall"), "Nothing called 'Nobody Atall'"),
                       ((first, "Pell Mardi", "--from", "Mother Oduya"), "doesn't know"),
                       (("Pell Mardi", first), "'Pell Mardi' is no fact"),
                       ((first, second), "Who learns it?")):
        r = run("tell", *wrong)
        assert r.returncode == 1 and r.stdout == "", wrong
        assert why in r.stderr and r.stderr.count("\n") == 1, r.stderr
        assert "Nothing was told." in r.stderr
    assert (_cdir(tithonus) / "facts.json").read_text(encoding="utf-8") == before
    r = run("tell", first, second, known, "Pell Mardi", "--from", "Inspector Maren Solt")
    assert r.returncode == 0, r.stderr
    assert r.stdout == (f"[SUCCESS] Told {first}, {second} to npc:Pell Mardi; "
                        f"they knew {known} already\n")
    facts = {f["id"]: f for f in json.loads((_cdir(tithonus) / "facts.json").read_text())}
    for fid in (first, second):
        assert facts[fid]["holders"] == ["npc:Inspector Maren Solt", "npc:Pell Mardi"]
        assert facts[fid]["told"][0]["by"] == "npc:Inspector Maren Solt"
    r = run("tell", first, second, "Pell Mardi")
    assert r.stdout == f"[SUCCESS] Nothing to tell: they knew {first}, {second} already\n"


# --- where it happened: here only if someone here knows it ---------------------

HERE = "location:The Helix Wards#Tank Hall"     # where the test campaign is


def test_a_fact_someone_here_knows_happened_here(tithonus):
    nm = NoteManager(tithonus)
    assert _fact(tithonus, nm.add_fact("The crate was empty"))["at"] == HERE
    assert _fact(tithonus, nm.add_fact("Solt kept the key", holders=["Inspector Maren Solt"]))["at"] == HERE
    assert _fact(tithonus, nm.add_fact("The flaw is in the lock", secret=True))["at"] == HERE
    assert _fact(tithonus, nm.add_fact("The floor collapses at dawn",
                                        holders=["public"]))["at"] == HERE


def test_a_fact_nobody_here_knows_happened_elsewhere(tithonus, capsys):
    """What someone did while the character was elsewhere isn't put where the character is: it gets
    no place, and the check line says how to give it one."""
    nm = NoteManager(tithonus)
    capsys.readouterr()
    fid = nm.add_fact("Pell sold the map to a stranger", holders=["Pell Mardi"])
    assert "at" not in _fact(tithonus, fid)
    assert (f"at: nowhere, since none of its holders is here; if it happened at a known "
            f"place: bash tools/gm-note.sh at {fid} \"<place>\"") in capsys.readouterr().out
    given = nm.add_fact("Pell hid the map", holders=["Pell Mardi"], at="The Orrery")
    assert _fact(tithonus, given)["at"] == "location:The Orrery"


def test_a_faction_holds_it_through_a_member_here(tithonus):
    _edit_npcs(tithonus, lambda npcs: npcs["Inspector Maren Solt"].setdefault("identity", {}).update(
        factions=[{"id": "tenured"}]))
    nm = NoteManager(tithonus)
    assert _fact(tithonus, nm.add_fact("The Tenured chose a leader",
                                        holders=["faction:tenured"]))["at"] == HERE
    assert "at" not in _fact(tithonus, nm.add_fact("The Heirs chose a lawyer",
                                                    holders=["faction:heirs"]))


def test_where_a_fact_happened_can_be_changed(tithonus):
    nm = NoteManager(tithonus)
    fid = nm.add_fact("Pell sold the map to a stranger", holders=["Pell Mardi"])
    assert nm.set_at(fid, "The Orrery") == (None, "location:The Orrery")
    assert nm.set_at(fid, nowhere=True) == ("location:The Orrery", None)
    assert "at" not in _fact(tithonus, fid)
    with pytest.raises(ValueError, match="Give the place, or --nowhere"):
        nm.set_at(fid)
    with pytest.raises(ValueError, match="at: "):
        nm.set_at(fid, "Nowhere Known")
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "lib" / "note_manager.py"), "at", fid,
                        "The Orrery"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert r.stdout == f"[SUCCESS] {fid} happened at location:The Orrery (was: nowhere)\n"


def test_a_holder_put_there_by_mistake_is_taken_off(tithonus):
    """Someone who had left the scene before, say. `holders --remove` corrects it in one call,
    keeping the fact's id, and takes them out of its tellings; given anyone who doesn't hold it, it
    changes nothing."""
    import json
    root = Path(__file__).resolve().parent.parent

    def run(*words):
        return subprocess.run([sys.executable, str(root / "lib" / "note_manager.py"), *words],
                              capture_output=True, text=True, cwd=str(Path(tithonus).parent))
    nm = NoteManager(tithonus)
    fid = nm.add_fact("Solt offered to go down with Pell tonight.",
                      holders=["player", "npc:Inspector Maren Solt"], nowhere=True)
    nm.tell(fid, ["Pell Mardi", "Mother Oduya"], by="npc:Inspector Maren Solt")
    before = (_cdir(tithonus) / "facts.json").read_text(encoding="utf-8")
    for wrong, why in ((("holders", fid, "--remove", "Nobody Atall"), "Nothing called 'Nobody Atall'"),
                       (("holders", "f999", "--remove", "Inspector Maren Solt"), "No fact 'f999'"),
                       (("holders", fid, "--remove", "Pell Mardi", "--remove", "street"),
                        f"street doesn't hold {fid}. Nothing was changed.")):
        r = run(*wrong)
        assert r.returncode == 1 and why in r.stderr, r.stderr
    assert (_cdir(tithonus) / "facts.json").read_text(encoding="utf-8") == before
    r = run("holders", fid, "--remove", "Pell Mardi")
    assert r.returncode == 0 and r.stdout == f"{fid} holders: player, npc:Inspector Maren Solt, npc:Mother Oduya\n"
    fact = next(f for f in json.loads((_cdir(tithonus) / "facts.json").read_text())
                if f.get("id") == fid)
    assert fact["told"] == [{**fact["told"][0], "to": ["npc:Mother Oduya"]}]
    r = run("holders", fid, "--remove", "Mother Oduya", "--remove", "Inspector Maren Solt", "--remove", "player")
    assert r.stdout == f"{fid} holders: nobody (secret)\n"
    fact = next(f for f in json.loads((_cdir(tithonus) / "facts.json").read_text())
                if f.get("id") == fid)
    assert "told" not in fact and fact["holders"] == []
