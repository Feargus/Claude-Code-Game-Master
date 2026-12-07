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

CAMPAIGN = "dungeon-crawler-carl"
PARTY = ["player", "npc:Carl", "npc:Princess Donut", "npc:Mongo"]  # the fixture's scene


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


def test_default_is_the_player_and_who_is_present(dcc_world, capsys):
    fid = NoteManager(dcc_world).add_fact("The crate was empty")
    assert _fact(dcc_world, fid)["holders"] == PARTY
    assert "[CHECK] holders: player, npc:Carl" in capsys.readouterr().out


def test_npcs_in_the_scene_count_and_the_dead_do_not(dcc_world):
    from tests.scene_helpers import put_in_scene
    put_in_scene(_cdir(dcc_world), "Mordecai")
    _edit_npcs(dcc_world, lambda npcs: npcs["Mongo"].update(status="dead"))
    fid = NoteManager(dcc_world).add_fact("x")
    holders = _fact(dcc_world, fid)["holders"]
    assert "npc:Mordecai" in holders and "npc:Mongo" not in holders


def test_holders_replace_the_default(dcc_world):
    fid = NoteManager(dcc_world).add_fact("x", holders=["Mordecai", "street"])
    assert _fact(dcc_world, fid)["holders"] == ["npc:Mordecai", "street"]


def test_also_adds_to_the_default(dcc_world):
    nm = NoteManager(dcc_world)
    fid = nm.add_fact("x", also=["Mordecai", "Carl"])
    assert _fact(dcc_world, fid)["holders"] == PARTY + ["npc:Mordecai"]
    assert nm.add_fact("x", also=["Carl"], holders=["Carl"]) == ""
    assert nm.add_fact("x", also=["Carl"], secret=True) == ""


def test_secret_means_nobody(dcc_world, capsys):
    nm = NoteManager(dcc_world)
    fid = nm.add_fact("The vault code is 0451", secret=True)
    assert _fact(dcc_world, fid)["holders"] == []
    assert "[CHECK] holders: nobody (secret)" in capsys.readouterr().out
    assert nm.add_fact("x", holders=["Carl"], secret=True) == ""


def test_a_fact_nobody_knows_names_who_it_is_about(dcc_world, capsys):
    """Whoever did it or saw it knows it: a fact nobody holds that is about people
    or factions names them, with the tell; one about a thing, a fact someone holds
    and the dead name nobody."""
    nm = NoteManager(dcc_world)
    fid = nm.add_fact("Mordecai hid the map under the floor", secret=True)
    out = capsys.readouterr().out
    assert f"[CHECK] {fid} is known to nobody, though it is about npc:Mordecai: whoever " \
        f"did it or saw it knows it. If they do: bash tools/gm-note.sh tell {fid} " \
        f"\"npc:Mordecai\"" in out
    nm.add_fact("The vault code is 0451", secret=True)
    nm.add_fact("Mordecai hid the key", holders=["Mordecai"])
    _edit_npcs(dcc_world, lambda npcs: npcs["Mongo"].update(status={"state": "dead"}))
    nm.add_fact("Mongo swallowed the key", secret=True)
    assert "known to nobody, though" not in capsys.readouterr().out
    WorldTick(dcc_world).apply([{"fact": "Mordecai sold the map."}])
    assert "is known to nobody, though it is about npc:Mordecai" in capsys.readouterr().out


def test_a_secret_death_does_not_name_the_dead(dcc_world):
    from lib.npc_manager import NPCManager
    manager = NPCManager(dcc_world)
    manager.kill_npc("Mordecai", "poisoned by Mongo", secret=True)
    assert "npc:Mongo" in manager.death_lines and "npc:Mordecai\"" not in manager.death_lines


def test_a_place_cannot_know(dcc_world, capsys):
    assert NoteManager(dcc_world).add_fact("x", holders=["location:Bone Garden"]) == ""
    assert "a place can't know" in capsys.readouterr().err


def test_tell_adds_only_the_new(dcc_world):
    nm = NoteManager(dcc_world)
    fid = nm.add_fact("x", secret=True)
    assert nm.tell(fid, ["Mordecai", "public"]) == ["npc:Mordecai", "public"]
    assert nm.tell(fid, ["npc:mordecai", "Carl"]) == ["npc:Carl"]   # Mordecai knew already
    assert _fact(dcc_world, fid)["holders"] == ["npc:Mordecai", "public", "npc:Carl"]
    assert nm.tell(fid, ["Carl"]) == []
    with pytest.raises(ValueError, match="No fact"):
        nm.tell("f9999", ["Carl"])
    with pytest.raises(ValueError, match="place"):
        nm.tell(fid, ["Bone Garden"])


def test_tell_works_on_old_facts_without_holders(dcc_world):
    facts_file = _cdir(dcc_world) / "facts.json"
    facts = json.loads(facts_file.read_text(encoding="utf-8"))
    facts.append({"id": "f900", "fact": "old", "timestamp": "2026-01-01"})
    facts_file.write_text(json.dumps(facts))
    assert NoteManager(dcc_world).tell("f900", ["Carl"]) == ["npc:Carl"]


def test_world_tick_defaults_to_nobody_but_takes_holders(dcc_world):
    applied = WorldTick(dcc_world).apply([
        {"fact": "Mordecai sold the map."},
        {"fact": "The Butcher heard of it.", "holders": ["npc:The Butcher", "street"]}])
    assert _fact(dcc_world, applied[0]["fact"])["holders"] == []
    assert _fact(dcc_world, applied[1]["fact"])["holders"] == ["npc:The Butcher", "street"]


def test_world_tick_refuses_a_bad_holder_and_keeps_nothing(dcc_world):
    before = (_cdir(dcc_world) / "facts.json").read_text(encoding="utf-8")
    with pytest.raises(WorldTickError, match="holders"):
        WorldTick(dcc_world).apply([{"fact": "a"}, {"fact": "b", "holders": ["Bone Garden"]}])
    assert (_cdir(dcc_world) / "facts.json").read_text(encoding="utf-8") == before


def test_cli(dcc_world):
    root = Path(__file__).resolve().parent.parent
    run = lambda *a: subprocess.run(  # noqa: E731
        [sys.executable, str(root / "lib" / "note_manager.py"), *a],
        capture_output=True, text=True, cwd=str(Path(dcc_world).parent))
    r = run("add", "The code is 0451", "--secret")
    assert r.returncode == 0, r.stderr
    fid = r.stdout.split("[SUCCESS] Recorded ")[1].split()[0]
    r = run("tell", fid, "Mordecai", "street")
    assert r.returncode == 0 and f"[SUCCESS] Told {fid} to npc:Mordecai, street" in r.stdout
    r = run("tell", fid, "Mordecai")
    assert f"they knew {fid} already" in r.stdout
    r = run("add", "Carl saw it", "--holders", "Carl", "--holders", "player")
    assert r.returncode == 0 and "[CHECK] holders: npc:Carl, player" in r.stdout


def test_several_facts_are_told_at_once_in_one_line(dcc_world):
    """`tell f1 f2 <holder>...`: the fact ids first, then who learns them; one line
    for all. Anything unknown, and nothing is told: one line too."""
    import json
    root = Path(__file__).resolve().parent.parent

    def run(*words):
        return subprocess.run([sys.executable, str(root / "lib" / "note_manager.py"), *words],
                              capture_output=True, text=True, cwd=str(Path(dcc_world).parent))
    nm = NoteManager(dcc_world)
    first, second, known = (nm.add_fact(t, holders=["npc:Carl"], nowhere=True) for t in
                            ("The code is 0451", "The vault is under the bridge",
                             "The guard sleeps at noon"))
    nm.tell(known, ["Mordecai"])
    before = (_cdir(dcc_world) / "facts.json").read_text(encoding="utf-8")
    for wrong, why in (((first, "f999", "Mordecai"), "No fact 'f999'"),
                       ((first, second, "Nobody Atall"), "Nothing called 'Nobody Atall'"),
                       ((first, "Mordecai", "--from", "Donut"), "doesn't know"),
                       (("Mordecai", first), "'Mordecai' is no fact"),
                       ((first, second), "Who learns it?")):
        r = run("tell", *wrong)
        assert r.returncode == 1 and r.stdout == "", wrong
        assert why in r.stderr and r.stderr.count("\n") == 1, r.stderr
        assert "Nothing was told." in r.stderr
    assert (_cdir(dcc_world) / "facts.json").read_text(encoding="utf-8") == before
    r = run("tell", first, second, known, "Mordecai", "--from", "Carl")
    assert r.returncode == 0, r.stderr
    assert r.stdout == (f"[SUCCESS] Told {first}, {second} to npc:Mordecai; "
                        f"they knew {known} already\n")
    facts = {f["id"]: f for f in json.loads((_cdir(dcc_world) / "facts.json").read_text())}
    for fid in (first, second):
        assert facts[fid]["holders"] == ["npc:Carl", "npc:Mordecai"]
        assert facts[fid]["told"][0]["by"] == "npc:Carl"
    r = run("tell", first, second, "Mordecai")
    assert r.stdout == f"[SUCCESS] Nothing to tell: they knew {first}, {second} already\n"


# --- where it happened: here only if someone here knows it ---------------------

HERE = "location:Warehouse Street Level"     # the fixture's current place


def test_a_fact_someone_here_knows_happened_here(dcc_world):
    nm = NoteManager(dcc_world)
    assert _fact(dcc_world, nm.add_fact("The crate was empty"))["at"] == HERE
    assert _fact(dcc_world, nm.add_fact("Carl kept the key", holders=["Carl"]))["at"] == HERE
    assert _fact(dcc_world, nm.add_fact("The flaw is in the lock", secret=True))["at"] == HERE
    assert _fact(dcc_world, nm.add_fact("The floor collapses at dawn",
                                        holders=["public"]))["at"] == HERE


def test_a_fact_nobody_here_knows_happened_elsewhere(dcc_world, capsys):
    """Teo's errand while Ish slept (What Remains, f38-f40) was put in Ish's flat:
    none of its holders was there. Such a fact gets no place, and the check line
    says how to give it one."""
    nm = NoteManager(dcc_world)
    capsys.readouterr()
    fid = nm.add_fact("Mordecai sold the map to a stranger", holders=["Mordecai"])
    assert "at" not in _fact(dcc_world, fid)
    assert (f"at: nowhere, since none of its holders is here; if it happened at a known "
            f"place: bash tools/gm-note.sh at {fid} \"<place>\"") in capsys.readouterr().out
    given = nm.add_fact("Mordecai hid the map", holders=["Mordecai"], at="Bone Garden")
    assert _fact(dcc_world, given)["at"] == "location:Bone Garden"


def test_a_faction_holds_it_through_a_member_here(dcc_world):
    _edit_npcs(dcc_world, lambda npcs: npcs["Carl"].setdefault("identity", {}).update(
        factions=[{"id": "crawlers"}]))
    nm = NoteManager(dcc_world)
    assert _fact(dcc_world, nm.add_fact("The crawlers chose a leader",
                                        holders=["faction:crawlers"]))["at"] == HERE
    assert "at" not in _fact(dcc_world, nm.add_fact("The showrunners chose a theme",
                                                    holders=["faction:showrunners"]))


def test_where_a_fact_happened_can_be_changed(dcc_world):
    nm = NoteManager(dcc_world)
    fid = nm.add_fact("Mordecai sold the map to a stranger", holders=["Mordecai"])
    assert nm.set_at(fid, "Bone Garden") == (None, "location:Bone Garden")
    assert nm.set_at(fid, nowhere=True) == ("location:Bone Garden", None)
    assert "at" not in _fact(dcc_world, fid)
    with pytest.raises(ValueError, match="Give the place, or --nowhere"):
        nm.set_at(fid)
    with pytest.raises(ValueError, match="at: "):
        nm.set_at(fid, "Nowhere Known")
    env = {"GM_WORLD_STATE_BASE": str(dcc_world), "PATH": "/usr/bin:/bin"}
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "lib" / "note_manager.py"), "at", fid,
                        "Bone Garden"], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    assert r.stdout == f"[SUCCESS] {fid} happened at location:Bone Garden (was: nowhere)\n"


def test_a_holder_put_there_by_mistake_is_taken_off(dcc_world):
    """Solt still in the scene list after she had left (Tithonus): the fact named
    her as a holder. `holders --remove` corrects it in one call, keeping the fact's
    id, and takes her out of its tellings; anyone who doesn't hold it, and nothing
    changes."""
    import json
    root = Path(__file__).resolve().parent.parent

    def run(*words):
        return subprocess.run([sys.executable, str(root / "lib" / "note_manager.py"), *words],
                              capture_output=True, text=True, cwd=str(Path(dcc_world).parent))
    nm = NoteManager(dcc_world)
    fid = nm.add_fact("Carl offered to go down with Mordecai tonight.",
                      holders=["player", "npc:Carl"], nowhere=True)
    nm.tell(fid, ["Mordecai", "Donut"], by="npc:Carl")
    before = (_cdir(dcc_world) / "facts.json").read_text(encoding="utf-8")
    for wrong, why in ((("holders", fid, "--remove", "Nobody Atall"), "Nothing called 'Nobody Atall'"),
                       (("holders", "f999", "--remove", "Carl"), "No fact 'f999'"),
                       (("holders", fid, "--remove", "Mordecai", "--remove", "street"),
                        f"street doesn't hold {fid}. Nothing was changed.")):
        r = run(*wrong)
        assert r.returncode == 1 and why in r.stderr, r.stderr
    assert (_cdir(dcc_world) / "facts.json").read_text(encoding="utf-8") == before
    r = run("holders", fid, "--remove", "Mordecai")
    assert r.returncode == 0 and r.stdout == f"{fid} holders: player, npc:Carl, npc:Princess Donut\n"
    fact = next(f for f in json.loads((_cdir(dcc_world) / "facts.json").read_text())
                if f.get("id") == fid)
    assert fact["told"] == [{**fact["told"][0], "to": ["npc:Princess Donut"]}]
    r = run("holders", fid, "--remove", "Donut", "--remove", "Carl", "--remove", "player")
    assert r.stdout == f"{fid} holders: nobody (secret)\n"
    fact = next(f for f in json.loads((_cdir(dcc_world) / "facts.json").read_text())
                if f.get("id") == fid)
    assert "told" not in fact and fact["holders"] == []
