"""Stat blocks for NPCs and mobs (gm-npc.sh stats, gm-mob.sh), checked before they
are saved, and enemies in a fight that read their wounds from them (--as). In play
the GM wrote these into npcs.json and mobs.json by hand."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lib.combat_manager import CombatManager
from lib.npc_manager import NPCManager
from lib.skill_contest import build_side
from lib.stat_block import Mobs, canon_skills, common_skills, describe, merged

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def world(tmp_path):
    ws = tmp_path / "world-state"
    camp = ws / "campaigns" / "c"
    camp.mkdir(parents=True)
    (ws / "active-campaign.txt").write_text("c")
    for name, payload in {
            "campaign-overview.json": {"campaign_name": "C"},
            "character.json": {"identity": {"name": "Cass"},
                               "stats": {"attributes": {"STR": 10}}, "body": {"zones": {}}},
            "npcs.json": {"Rook": {"identity": {"name": "Rook", "role": "Asset Recovery"},
                                   "stats": {"attributes": {"STR": 11}}}},
            "locations.json": {}}.items():
        (camp / name).write_text(json.dumps(payload))
    return str(ws), camp


def _npcs(camp):
    return json.loads((camp / "npcs.json").read_text())


def test_canon_skills_come_from_the_gm_skills_index():
    skills = canon_skills()
    assert len(skills) == 31 and "Long guns" in skills and "Skill" not in skills
    common = common_skills()
    assert len(common) == 14 and "Guard" in common and "Handguns" not in common


def test_a_skill_not_listed_counts_default_then_common_then_untrained():
    """The lookup for NPCs and mobs: what is listed counts; otherwise the
    block's skill default; otherwise 0 for a common skill and −3 for the rest. The
    player's common skills live on the sheet, so one missing there is untrained."""
    from lib.skill_contest import untrained_value
    thug = {"stats": {"skills": {"Brawling": 2, "Composure": -2}}}
    boss = {"stats": {"skills": {"default": 4}}}
    vermin = {"stats": {"skills": {"default": -5}}}
    player = {"stats": {"skills": {"Guard": 0}}, "is_player": True}
    assert untrained_value(thug, "awareness") == 0
    assert untrained_value(thug, "Netrunning") == -3
    assert untrained_value(boss, "Awareness") == 4 and untrained_value(boss, "Tech") == 4
    assert untrained_value(vermin, "Persuasion") == -5
    assert untrained_value(player, "Brawling") == -3
    shown = describe("street thug", thug)
    assert "Composure -2" in shown and "not listed: common skills 0, the rest untrained −3" in shown
    assert "not listed: 4 (the default, common skills included)" in describe("boss", boss)


def test_npc_stats_are_set_merged_and_rolled(world):
    ws, camp = world
    manager = NPCManager(ws)
    result = manager.set_stats("rook", {"STR": 12, "agi": 11, "default": 10},
                               {"handguns": 4, "Guard": 3}, wounds=3)
    assert result["name"] == "Rook" and result["warnings"] == []
    rook = _npcs(camp)["Rook"]
    assert rook["stats"]["attributes"] == {"STR": 12, "AGI": 11, "default": 10}
    assert rook["stats"]["skills"] == {"Handguns": 4, "Guard": 3}  # canon spelling
    manager.set_stats("Rook", skills={"Insight": 2}, remove_skills=["guard"])
    rook = _npcs(camp)["Rook"]
    assert rook["stats"]["skills"] == {"Handguns": 4, "Insight": 2} and rook["body"]["wounds"] == 3
    side = build_side(camp, ["Rook", "Handguns", "DFT", "STR", "ITU"], None, None)
    assert side["dice_sizes"] == {"DFT": 10, "STR": 12, "ITU": 10} and side["skill_value"] == 4


def test_bad_values_are_refused_and_odd_ones_warned(world):
    ws, camp = world
    manager = NPCManager(ws)
    for kwargs, why in [({"attrs": {"LUCK": 12}}, "Unknown attribute"),
                        ({"attrs": {"STR": 1}}, "at least 2"),
                        ({"wounds": 0}, "wounds: at least 1")]:
        with pytest.raises(ValueError, match=why):
            manager.set_stats("Rook", **kwargs)
    with pytest.raises(ValueError, match="no skill 'Tact'"):
        manager.set_stats("Rook", remove_skills=["Tact"])
    with pytest.raises(ValueError, match="not found"):
        manager.set_stats("Nobody", wounds=2)
    warnings = manager.set_stats("Rook", {"STR": 30}, {"Tecch": 2})["warnings"]
    assert any("d30 is outside" in w for w in warnings)
    assert any("'Tecch' is not a canon skill. Did you mean Tech?" in w for w in warnings)
    (camp / "improvised-skills.md").write_text("## Ratcatching\nstatus: improvised\n")
    assert manager.set_stats("Rook", skills={"Ratcatching": 1},
                             remove_skills=["Tecch"])["warnings"] == [
        "STR d30 is outside the usual d4–d24 (fine if meant)."]


def test_mobs_are_added_checked_and_kept_apart_from_npcs(world):
    ws, camp = world
    mobs = Mobs(ws)
    entry = merged({}, {"STR": 18, "default": 10}, {"Brawling": 6}, wounds=6, note="a war-dog")
    assert mobs.save("Mastiff", entry, create=True) == []
    with pytest.raises(ValueError, match="exists already"):
        mobs.save("mastiff", entry, create=True)
    with pytest.raises(ValueError, match="is npc:Rook"):
        mobs.save("Rook", entry, create=True)
    with pytest.raises(ValueError, match="needs --note"):
        mobs.save("Hound", merged({}, {"STR": 12}, wounds=1), create=True)
    # A kind of enemy can be named before it has stats; it gets them before a fight.
    assert mobs.save("Hollow", merged({}, note="a body still running on routine"), create=True) == []
    assert "not ready: give it attributes and wounds" in describe("Hollow", mobs.campaign()["Hollow"])
    from lib.skill_contest import ContestError, find_sheet
    with pytest.raises(ContestError, match="no stats yet"):
        from lib.skill_contest import dice_sizes
        dice_sizes(find_sheet(camp, "Hollow"), "Hollow", ["STR"])
    with pytest.raises(ValueError, match="has no wounds on its sheet"):
        CombatManager(ws).add_combatant("hollow 1", sheet="Hollow")
    mobs.save("Hollow", merged(mobs.campaign()["Hollow"], {"default": 8}, wounds=2), create=False)
    assert "not ready" not in describe("Hollow", mobs.campaign()["Hollow"])
    with pytest.raises(ValueError, match="repo's example mobs, which stay"):
        mobs.save("street thug", entry, create=False)
    warnings = mobs.save("street thug", entry, create=True)
    assert "this campaign's version wins" in warnings[0]
    stored = json.loads((camp / "mobs.json").read_text())
    assert stored["Mastiff"]["stats"]["attributes"] == {"STR": 18, "default": 10}
    assert stored["Mastiff"]["identity"] == {"name": "Mastiff", "background": "a war-dog"}


def test_enemies_read_their_wounds_from_the_sheet(world):
    ws, camp = world
    NPCManager(ws).set_stats("Rook", wounds=3)
    combat = CombatManager(ws)
    assert combat.add_combatant("thug 1", sheet="street thug")["wounds"] == 2  # repo mob
    assert combat.add_combatant("Rook", sheet="rook")["wounds"] == 3
    with pytest.raises(ValueError, match="already a line"):
        combat.add_combatant("thug 1", sheet="street thug")
    with pytest.raises(ValueError, match="Give the wounds, or --as"):
        combat.add_combatant("thug 2")
    with pytest.raises(ValueError, match="gm-body.sh"):
        combat.add_combatant("me", sheet="Cass")
    with pytest.raises(ValueError, match="Unknown name"):
        combat.add_combatant("x", sheet="Nobody")
    assert "thug 1 [rolls as street thug]: ○○" in combat.header()


def test_cli(world):
    ws, camp = world

    def run(script, *args):
        return subprocess.run([sys.executable, str(ROOT / "lib" / script), *args],
                              capture_output=True, text=True, cwd=str(Path(ws).parent))

    r = run("npc_manager.py", "stats", "Rook", "--attr", "STR=12", "--skill", "Handguns=4",
            "--wounds", "3")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout == "[SUCCESS] Stats of Rook set\n"                  # nothing read back
    r = run("npc_manager.py", "stats", "Rook", "--skill", "Cooking=2")
    assert r.stdout.splitlines()[1].startswith("[CHECK] 'Cooking' is not a canon skill.")
    assert run("npc_manager.py", "stats", "Rook", "--attr", "STR").returncode == 1
    r = run("stat_block.py", "add", "Mastiff", "--note", "a war-dog", "--attr", "default=12",
            "--wounds", "6")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "[SUCCESS] Added mob Mastiff\n"
    assert run("stat_block.py", "add", "Hound", "--note", "a hound").returncode == 0  # a sketch
    r = run("stat_block.py", "stats", "Hound", "--attr", "default=8")
    assert r.stdout.splitlines() == ["[SUCCESS] Updated mob Hound", '[NOTE] not ready: give it '
                                     'wounds before it is rolled or fought '
                                     '(gm-mob.sh stats "Hound" --attr ... --wounds N)']
    assert "street thug" in run("stat_block.py", "list").stdout
    r = run("combat_manager.py", "add-enemy", "Mastiff", "--as", "Mastiff")
    assert r.returncode == 0 and "Mastiff: ○○○○○○" in r.stdout


def test_the_list_says_once_what_a_skill_not_listed_counts(world):
    """One line for all the mobs, at the end; only one with a default of its own has a
    line about it. A mob shown alone says it itself."""
    ws, _ = world

    def run(*words):
        done = subprocess.run([sys.executable, str(ROOT / "lib" / "stat_block.py"), *words],
                              capture_output=True, text=True, cwd=str(Path(ws).parent))
        assert done.returncode == 0, done.stderr
        return done.stdout
    run("add", "sewer crab", "--note", "all shell", "--attr", "default=6", "--skill", "default=-5",
        "--wounds", "1")
    listed = run("list")
    assert [line for line in listed.splitlines() if "not listed" in line] == [
        "  not listed: -5 (the default, common skills included)",
        "Skills not listed, unless the mob says otherwise: common skills 0, the rest untrained −3"]
    assert listed.splitlines()[-1].startswith("Skills not listed")
    assert "  not listed: common skills 0, the rest untrained −3" in run("show", "rat")


def test_a_mob_without_stats_is_added_as_a_sketch(dcc_world):
    """Adding a mob with no stats prints one line; the roll says what it needs."""
    root = Path(__file__).resolve().parent.parent
    env = {**os.environ, "GM_WORLD_STATE_BASE": str(Path(dcc_world))}
    r = subprocess.run([sys.executable, str(root / "lib" / "stat_block.py"), "add", "Hollow",
                        "--note", "a husk"], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.strip() == "[SUCCESS] Added mob Hollow (sketch)"
