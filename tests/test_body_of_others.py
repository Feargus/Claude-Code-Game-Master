"""Companions, and anyone else hurt on the character's side, have a body like the character's
(lib/body.py, `gm-body.sh ... --of "<npc>"`): the same zones, wounds, care and healing. In the
fixture Inspector Solt is Noor's companion."""

import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from lib import body
from lib import body_time as bt
from lib.combat_manager import CombatManager
from lib.entity_manager import is_dead
from lib.json_ops import JsonOperations
from lib.mind import mind
from lib.new_character import CharacterCreator
from tests.campaign_helpers import put_in_scene

ROOT = Path(__file__).resolve().parent.parent
SOLT, DOV = "Inspector Maren Solt", "Dov Achterberg"
T0 = datetime(2189, 6, 23, 0, 41)


@pytest.fixture
def ops(tithonus):
    return JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))


def run(tool: str, *words):
    done = subprocess.run(["bash", str(ROOT / "tools" / tool), *words], capture_output=True, text=True)
    return done.returncode, done.stdout or done.stderr


def wounds(ops, who: str = "") -> dict[str, int]:
    """{zone: wounds} of the wounded zones, the character's without a name."""
    sheet = ops.load_json("npcs.json")[who] if who else ops.load_json("character.json")
    return {zone: part["wounds"] for zone, part in ((sheet.get("body") or {}).get("zones") or {}).items() if part["wounds"]}


def hurt(ops, who: str, **zones) -> None:
    """These zones have these wounds, without care."""
    npcs = ops.load_json("npcs.json")
    for zone, n in zones.items():
        body.body(npcs[who])[zone] = {"wounds": n}
    ops.save_json("npcs.json", npcs)


# ---------- in a fight ----------

def test_a_hit_lands_on_the_one_it_names(ops):
    before = wounds(ops)
    code, out = run("gm-body.sh", "hit", "left_arm", "2", "--of", "Solt")
    assert code == 0 and out.startswith(f"[SUCCESS] {SOLT}: left_arm: wound 1 of 4") and "wound 2 of 4, injured" in out
    assert wounds(ops, SOLT) == {"left_arm": 2} and wounds(ops) == before


def test_armor_and_chrome_work_as_for_the_character(ops):
    run("gm-body.sh", "armor", "Warden vest", "chest:1", "--of", SOLT)
    out = run("gm-body.sh", "hit", "chest", "2", "--of", SOLT)[1]
    assert out.startswith(f"[SUCCESS] {SOLT}: Warden vest absorbed a wound on the chest, 0 left there\n")
    assert wounds(ops, SOLT) == {"chest": 1}


@pytest.mark.parametrize("who, command", [
    (["--of", SOLT], f"[DO] {SOLT} is dead, before you narrate it: bash tools/gm-npc.sh kill \"{SOLT}\" --cause \"<how>\""),
    ([], "[DO] Noor Halvorsen is dead, before you narrate it: bash tools/gm-player.sh kill --cause \"<how>\", then load gm-death"),
])
def test_the_fourth_wound_in_the_chest_kills(ops, who, command):
    assert "is dead" not in run("gm-body.sh", "hit", "left_leg", "4", *who)[1]
    for _ in range(2):                                 # what Noor wears takes some of it
        out = run("gm-body.sh", "hit", "chest", "9", *who)[1]
    assert command in out.splitlines()


def test_who_has_no_body_to_hit(ops, tithonus):
    [dead, *_] = [name for name, sheet in ops.load_json("npcs.json").items() if is_dead(sheet)]
    assert run("gm-body.sh", "hit", "chest", "--of", dead) == (1, f"[ERROR] {dead} is dead.\n")
    assert run("gm-body.sh", "hit", "chest", "--of", "Nobody Here")[1].startswith("[ERROR] No npc")
    fight = CombatManager(tithonus)
    fight.start()
    fight.add_combatant("the big one", 3)
    fight.add_combatant("Dov, armed", 3)
    state = ops.load_json("combat_state.json")
    state["combatants"][1]["as"] = DOV
    ops.save_json("combat_state.json", state)
    code, said = run("gm-body.sh", "hit", "chest", "--of", DOV)
    assert code == 1 and "is an enemy in this fight" in said and 'gm-combat.sh wound "Dov, armed"' in said


def test_the_fight_shows_who_stands_with_the_character(ops, tithonus):
    fight = CombatManager(tithonus)
    fight.start()
    fight.add_combatant("guard 1", 2)
    assert fight.fighter_lines()[-1] == f"  With the character: {SOLT} (unhurt)"
    put_in_scene(ops.world_state_dir, DOV)              # there, but no part of it until he is hurt
    hurt(ops, SOLT, left_arm=2)
    hurt(ops, DOV, chest=1)
    side = fight.fighter_lines()[-1].removeprefix("  With the character: ")
    assert set(side.split(", ")) == {f"{DOV} (chest bruised)", f"{SOLT} (l.arm injured)"}


# ---------- care and time ----------

def give(ops, name: str, item: str) -> None:
    file = "npcs.json" if name else "character.json"
    data = ops.load_json(file)
    (data[name] if name else data).setdefault("items", {}).setdefault("gear", []).append({"name": item})
    ops.save_json(file, data)


@pytest.mark.parametrize("patient, owner", [(SOLT, ""), ("", SOLT)])
def test_a_medpack_works_on_whoever_is_there(ops, patient, owner):
    give(ops, owner, "medpack")
    of = ["--of", patient] if patient else []
    run("gm-body.sh", "hit", "right_leg", "3", *of)
    code, out = run("gm-body.sh", "treat", "right_leg", "--with", "medpack", *of)
    assert code == 0 and "medpack used up" in out
    assert run("gm-body.sh", "treat", "right_leg", "--with", "medpack", *of)[1].startswith("[ERROR] Nobody here has a 'medpack'")


def test_a_companion_heals_as_time_passes(ops):
    hurt(ops, SOLT, left_arm=1)
    lines = bt.recover(ops, T0, T0 + timedelta(days=60))
    assert f"{SOLT}, left arm: bruised → healed" in lines and wounds(ops, SOLT) == {}


def test_a_companion_needs_care_as_the_character_does_and_someone_elsewhere_finds_it(ops):
    """A critical wound doesn't heal by itself. Dov isn't there: he sees a doctor, unheard."""
    hurt(ops, SOLT, chest=3)
    hurt(ops, DOV, chest=3)
    lines = bt.recover(ops, T0, T0 + timedelta(days=200))
    assert wounds(ops, SOLT) == {"chest": 3} and wounds(ops, DOV) == {}
    assert not [line for line in lines if DOV in line]


# ---------- who reads it ----------

def test_their_actor_feels_it(ops):
    assert "Your wounds" not in mind(ops, SOLT)
    hurt(ops, SOLT, left_arm=2)
    assert "Your wounds: left arm injured: it is hard to use" in mind(ops, SOLT)


def test_the_gm_sees_it(ops, tithonus):
    from lib.session_manager import SessionManager
    hurt(ops, SOLT, left_arm=2)
    text = SessionManager(tithonus).get_full_context()
    assert f"{SOLT} (l.arm injured)" in text.partition("--- PARTY MEMBERS")[2].splitlines()[1]
    assert "  hurt: l.arm injured" in text.partition("--- THE SCENE")[2]
    assert "hurt: l.arm injured" in run("gm-npc.sh", "show", SOLT)[1]


def test_looking_changes_nothing(ops):
    before = ops.load_json("npcs.json")
    assert run("gm-body.sh", "show", "--of", SOLT)[1].startswith(f"{SOLT}\n")
    assert ops.load_json("npcs.json") == before


def test_whoever_takes_over_a_companion_takes_the_wounds_too(ops):
    npcs = ops.load_json("npcs.json")
    body.add_cyberware(npcs[SOLT], "Cybereye", "head", 2, "sees in the dark")
    ops.save_json("npcs.json", npcs)
    hurt(ops, SOLT, left_arm=2)
    assert CharacterCreator().create({}, canon=SOLT, replace=True)["success"]
    assert wounds(ops) == {"left_arm": 2}
    assert json.dumps(ops.load_json("character.json")["body"]["cyberware"]).count("Cybereye") == 1
