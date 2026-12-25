"""Enemies who outlive a fight (lib/combat_manager.py). One with a name keeps the wounds, and is asked
what they do next; chrome counts on top of the wounds that take them out. Of the nameless, one at
most gets a name (`gm-npc.sh create --was`), and then an actor who decides when they come back."""

import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from lib import antagonist, body
from lib import body_time as bt
from lib.combat_manager import CombatManager
from lib.facts import by_id, load
from lib.json_ops import JsonOperations
from lib.mind import mind
from tests.campaign_helpers import put_in_scene

ROOT = Path(__file__).resolve().parent.parent
NOOR, DOV, PIKE = "Noor Halvorsen", "Dov Achterberg", "Orlan Pike"
MEMORY = "Noor Halvorsen ruined Orlan Pike's right arm with a wrench in front of his crew."
T0 = datetime(2189, 6, 23, 0, 41)


@pytest.fixture
def ops(tithonus):
    return JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))


@pytest.fixture
def fight(tithonus):
    return CombatManager(tithonus)


def run(tool: str, *words) -> str:
    done = subprocess.run(["bash", str(ROOT / "tools" / tool), *words], capture_output=True, text=True)
    return done.stdout + done.stderr


def zones(ops, who: str) -> dict[str, int]:
    found = (ops.load_json("npcs.json")[who].get("body") or {}).get("zones") or {}
    return {zone: part["wounds"] for zone, part in found.items() if part["wounds"]}


def two_thugs(fight) -> None:
    """A fight with two of a kind who work for the Heirs: one is out, the other lost his arm."""
    fight.start()
    for name in ("thug 1", "thug 2"):
        fight.add_combatant(name, sheet="street thug", faction="heirs")
    fight.wound("thug 1", "chest", 2)
    fight.wound("thug 2", "right_arm", 1)


def name_him(was: str = "thug 2", name: str = PIKE, alias: str = "Pike") -> str:
    return run("gm-npc.sh", "create", name, "muscle for hire", "vengeful", "--alias", alias, "--was", was, "--remembers", MEMORY)


# ---------- with a name ----------

def test_someone_with_a_name_keeps_the_wounds(ops, fight):
    """A wound disables a limb, so it is critical now; elsewhere they count as they fell. Their
    actor feels them at once, and they are seen to while the character is elsewhere."""
    run("gm-npc.sh", "stats", DOV, "--attr", "default=10", "--wounds", "5")
    fight.start()
    fight.add_combatant("Dov, armed", sheet="Dov")
    fight.wound("Dov, armed", "left_leg", 1)
    fight.wound("Dov, armed", "chest", 1)
    assert zones(ops, DOV) == {"left_leg": 3, "chest": 1}
    assert "left leg badly wounded" in mind(ops, DOV)
    fight.end()
    bt.recover(ops, T0, T0 + timedelta(days=90))
    assert zones(ops, DOV) == {}


def test_old_wounds_and_chrome_come_along_into_a_fight(ops, fight):
    run("gm-npc.sh", "stats", DOV, "--attr", "default=10", "--wounds", "3")
    npcs = ops.load_json("npcs.json")
    body.body(npcs[DOV])["head"] = {"wounds": 2}
    ops.save_json("npcs.json", npcs)
    run("gm-body.sh", "cyberware", "piston arm", "right_arm", "2", "--effect", "breaks any grip", "--of", DOV)
    fight.start()
    assert fight.add_combatant("Dov", sheet=DOV)["wounds"] == 5
    assert fight.fighter_lines()[0].endswith("○○○○○ (piston arm: breaks any grip, hurt before the fight: head injured)")


def test_whoever_got_away_is_asked_what_they_do_next(ops, fight):
    """Unless their actor has said so since the fight began. One who is still there is asked when
    the scene ends, and the dead not at all."""
    run("gm-npc.sh", "stats", DOV, "--attr", "default=10", "--wounds", "3")
    fight.start()
    fight.add_combatant("Dov", sheet=DOV)
    fight.wound("Dov", "right_arm", 1)
    out = run("gm-combat.sh", "end")
    assert f"[DO] {DOV} has gone. Ask the actor of each who may come into the story again:" in out
    assert (f"  {DOV}'s right arm is badly hurt; ask that too: \"Do you let your right arm heal, or have chrome put in "
            f"overnight, and what?\" If chrome: bash tools/gm-body.sh cyberware \"<what it is>\" right_arm 2 --replaces ") in out
    assert "the nameless" not in out

    fight.start()
    fight.add_combatant("Dov", sheet=DOV)
    run("gm-npc.sh", "aim", DOV, "Dov Achterberg wants his arm back.")
    assert "Ask the actor" not in run("gm-combat.sh", "end")

    fight.start()
    fight.add_combatant("Dov", sheet=DOV)
    put_in_scene(ops.world_state_dir, DOV)
    assert "Ask the actor" not in run("gm-combat.sh", "end")


# ---------- without one ----------

def test_the_end_asks_whether_one_of_the_nameless_wont_forget(fight):
    two_thugs(fight)
    out = run("gm-combat.sh", "end")
    assert f"[CHECK] Is one of the nameless (thug 1, thug 2) still alive, and won't forget {NOOR}" in out
    assert 'bash tools/gm-npc.sh create "<name>"' in out and '--was "<which of them>" --remembers' in out


def test_a_nameless_one_gets_a_name_and_keeps_what_he_was(ops, fight):
    two_thugs(fight)
    fight.end()
    out = name_him()
    assert out.startswith(f"[SUCCESS] Created NPC {PIKE}") and "Was Orlan Pike here" not in out
    assert "  They were thug 2: the stats of their kind, 2 wounds take them out, The Heirs, right arm disabled, remembers f" in out
    assert f"[DO] Ask the actor of {PIKE}:" in out and f"  {PIKE}'s right arm is badly hurt; ask that too:" in out
    sheet = ops.load_json("npcs.json")[PIKE]
    kind = json.loads((ROOT / ".claude/skills/gm-skills/mobs.json").read_text(encoding="utf-8"))["street thug"]
    assert sheet["stats"] == kind["stats"] and sheet["body"]["wounds"] == 2 and zones(ops, PIKE) == {"right_arm": 3}
    assert [m["id"] for m in sheet["identity"]["factions"]] == ["heirs"]
    fact = by_id(load(ops), out.partition("remembers ")[2].split("\n")[0])
    assert fact["fact"] == MEMORY and fact["holders"] == [f"npc:{PIKE}"] and {"player", f"npc:{PIKE}"} <= set(fact["about"])
    assert MEMORY in mind(ops, PIKE)


def test_what_he_remembers_can_make_him_the_antagonist(ops, fight):
    run("gm-plot.sh", "list")
    found = antagonist.find(ops)
    if found:
        run("gm-plot.sh", "fail", found[0], "It is over.")
    two_thugs(fight)
    fight.end()
    fact = name_him().partition("remembers ")[2].split("\n")[0]
    assert antagonist.check(ops, f"npc:{PIKE}", fact) == fact


def test_it_is_one_for_each_fight_at_most(fight):
    two_thugs(fight)
    fight.end()
    assert "[ERROR] No nameless enemy 'thug 9' in the last fight (there were: thug 1, thug 2)." in name_him("thug 9")
    name_him()
    again = name_him("thug 1", "Ada Wren", "Ada")
    assert f"[ERROR] {PIKE} got their name out of this fight, and it is one at most." in again and "Created" not in again
    assert "[ERROR] --was and --remembers go together" in run("gm-npc.sh", "create", "Ada", "a lookout", "--was", "thug 1")
    two_thugs(fight)                                       # the next fight has its own
    fight.end()
    assert "[SUCCESS] Created NPC Ada Wren" in name_him("thug 1", "Ada Wren", "Ada")


def test_he_can_get_it_while_the_fight_is_on(ops, fight):
    """From then on his wounds are his own, and the end doesn't ask for another."""
    two_thugs(fight)
    name_him()
    fight.wound("thug 2", "left_leg", 1)
    assert zones(ops, PIKE) == {"right_arm": 3, "left_leg": 3}
    out = run("gm-combat.sh", "end")
    assert "the nameless" not in out and f"[DO] {PIKE} has gone." in out


# ---------- chrome in place of a limb ----------

def test_chrome_replaces_a_limb_and_takes_its_wounds_away(ops):
    """The character's too: a destroyed arm needs a replacement."""
    run("gm-body.sh", "cyberware", "wrist light", "left_arm", "1")
    run("gm-body.sh", "hit", "left_arm", "9")
    out = run("gm-body.sh", "cyberware", "hull arm", "left_arm", "3", "--replaces", "--effect", "holds a hatch shut")
    assert out.startswith(f"[SUCCESS] {NOOR}: hull arm replaces the left_arm\n  wrist light went with the old one\n")
    sheet = ops.load_json("character.json")
    assert sheet["body"]["zones"]["left_arm"] == {"wounds": 0}
    assert [item["name"] for item in sheet["body"]["cyberware"] if item["zone"] == "left_arm"] == ["hull arm"]
    assert "[ERROR] Chrome replaces a limb" in run("gm-body.sh", "cyberware", "new lung", "chest", "1", "--replaces")
