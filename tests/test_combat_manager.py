"""Tests for the fight tracker: each enemy's wounds, where they fell and notes survive a resume."""

from combat_manager import CombatManager
from json_ops import JsonOperations
from tests.campaign_helpers import refused


def test_start_and_add_enemy(tithonus):
    m = CombatManager(tithonus)
    m.start()
    c = m.add_combatant("street thug 1", 2)
    assert c["wounds"] == 2 and c["taken"] == 0
    assert "street thug 1" in m.header()


def test_wounds_survive_a_simulated_resume(tithonus):
    m = CombatManager(tithonus)
    m.start()
    m.add_combatant("corp guard 1", 2)
    m.wound("corp guard 1", "right arm", 1, note="his baton is gone")
    # New manager instance = fresh load from disk (simulates resume/compaction).
    resumed = CombatManager(tithonus)
    c = resumed._find(resumed._load(), "corp guard 1")
    assert c["taken"] == 1 and c["zones"] == {"right_arm": 1} and c["notes"] == ["his baton is gone"]


def test_the_brief_shows_the_fight_while_it_is_on(tithonus_fight):
    from session_manager import SessionManager

    def brief():
        return SessionManager(tithonus_fight).get_full_context()
    text = brief()
    assert text.index("--- A FIGHT IS ON") < text.index("--- PLOTS")
    assert "\n  ward guard 2, Helix Perpetua [rolls as Helix ward guard]: ●○○ (left leg disabled, a slow round" in text
    m = CombatManager(tithonus_fight)
    m.end()
    assert "A FIGHT IS ON" not in brief()
    m.start()
    assert "A FIGHT IS ON" in brief() and "no enemies yet" in brief()


def test_wounds_stop_at_the_limit_and_mark_defeated(tithonus):
    m = CombatManager(tithonus)
    m.start()
    m.add_combatant("rat 1", 1)
    m.add_combatant("rat 2", 1)
    assert m.wound("rat 1", "chest", 5)["taken"] == 1
    assert "rat 1: ●, out (hit in the chest)" in m.header()
    assert m.end()["defeated"] == ["rat 1"]


def test_header_shows_boxes_notes_and_conditions(tithonus):
    m = CombatManager(tithonus)
    m.start()
    m.add_combatant("ganger 1", 2)
    m.wound("ganger 1", "left_leg", note="he curses")
    m.set_condition("ganger 1", "add", "prone")
    assert "ganger 1: ●○ (left leg disabled, he curses, prone)" in m.header()


def test_an_unknown_enemy_is_refused(tithonus):
    m = CombatManager(tithonus)
    m.start()
    refused(m.wound, "nobody", "chest")


def test_end_clears_state(tithonus):
    m = CombatManager(tithonus)
    m.start()
    m.add_combatant("Orc", 2)
    m.end()
    assert CombatManager(tithonus).header() == "No fight running."


def test_start_refuses_while_a_fight_is_running(tithonus):
    """Begun anew, the fight would lose who is out already, and their XP."""
    import os
    import subprocess
    from pathlib import Path

    import pytest
    m = CombatManager(tithonus)
    m.start()
    m.start()                                    # an empty fight may be started again
    m.add_combatant("rat 1", 1)
    m.add_combatant("rat 2", 1)
    m.wound("rat 1", "head", 1)
    with pytest.raises(ValueError, match="A fight is running \\(rat 1, rat 2\\)"):
        m.start()
    tool = Path(__file__).resolve().parent.parent / "tools" / "gm-combat.sh"
    result = subprocess.run(["bash", str(tool), "start"], capture_output=True, text=True,
                            env=dict(os.environ, GM_WORLD_STATE_BASE=tithonus))
    assert result.returncode == 1 and "[ERROR] A fight is running" in result.stderr
    assert "gm-combat.sh end" in result.stderr
    assert m.end()["defeated"] == ["rat 1"]      # the fight is as it was
    m.start()                                    # after `end`, a new one starts


def test_each_command_says_what_it_did(tithonus):
    """Each command's first line says what it did, then come the enemies, one line each."""
    import os
    import subprocess
    from pathlib import Path
    tool = Path(__file__).resolve().parent.parent / "tools" / "gm-combat.sh"
    env = dict(os.environ, GM_WORLD_STATE_BASE=tithonus)

    def run(*words):
        return subprocess.run(["bash", str(tool), *words], capture_output=True, text=True, env=env)
    companion = "  With the character: Inspector Maren Solt (unhurt)"
    assert run("show").stdout == "No fight running.\n"
    assert run("start").stdout.startswith("[SUCCESS] A fight has begun; add each enemy: bash tools/")
    assert run("show").stdout.startswith("A fight has begun, with no enemies yet")
    assert run("add-enemy", "rat 1", "1").stdout.splitlines() == [
        "[SUCCESS] rat 1 joins the fight (1 wound take them out)", "  rat 1: ○", companion]
    assert run("add-enemy", "rat 2", "2").stdout.splitlines()[0] == (
        "[SUCCESS] rat 2 joins the fight (2 wounds take them out)")
    assert run("condition", "rat 2", "add", "prone").stdout.splitlines() == [
        "[SUCCESS] prone added to rat 2", "  rat 1: ○", "  rat 2: ○○ (prone)", companion]
    assert run("wound", "rat 1", "chest").stdout.splitlines()[0] == "[SUCCESS] rat 1: 1 of 1 wounds, out"
    assert "[ERROR] Unknown zone 'tail'" in run("wound", "rat 2", "tail").stderr
    missing = run("wound", "rat 3", "chest")
    assert missing.returncode == 1 and "'rat 3' isn't in the fight (in it: rat 1, rat 2)" in missing.stderr
    ended = run("end").stdout.splitlines()
    assert ended[0] == "[SUCCESS] The fight is over. Taken out: rat 1; +10 XP"
    assert len(ended) == 3 and ended[2].startswith("[CHECK] Is one of the nameless (rat 1, rat 2) still alive")
    assert ended[1].startswith("[CHECK] Did strangers see it?") and "--holders street --truth partial" in ended[1]
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    sheet = ops.load_json("character.json")
    sheet["progress"]["xp"] = 4899                       # one short of the next level
    ops.save_json("character.json", sheet)
    run("start")
    run("add-enemy", "rat 3", "1")
    run("wound", "rat 3", "chest")
    assert run("end").stdout.splitlines()[1].startswith("[DO] Growth due (1 level)")


def test_a_kind_of_enemy_belongs_to_a_faction_and_the_fight_says_whose(tithonus):
    """A mob can be a faction's people (`gm-mob.sh --faction`); an NPC's open
    memberships count the same. Each fight line names who it fights for, and the
    end asks, per faction, what it learns of the fight, and about its presence here."""
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent

    def mob(*words):
        return subprocess.run([sys.executable, str(root / "lib" / "tool.py"), "stat_block", *words],
                              capture_output=True, text=True, cwd=str(Path(tithonus).parent))
    made = mob("add", "tower guard", "--note", "a guard in grey", "--faction", "The Tenured",
               "--attr", "default=10", "--wounds", "2")
    assert made.returncode == 0, made.stderr
    listed = mob("list", "--faction", "tenured").stdout
    assert listed.startswith("Kinds of enemy that belong to The Tenured:\ntower guard:")
    assert "people of: The Tenured (faction:tenured)" in listed
    nobody = mob("list", "--faction", "heirs").stdout
    assert nobody.startswith("No kind of enemy belongs to The Heirs yet.")
    assert "--faction heirs" in nobody
    assert mob("add", "odd guard", "--note", "x", "--faction", "Nobody At All").returncode == 1

    m = CombatManager(tithonus)
    m.start()
    m.add_combatant("tower guard 1", sheet="tower guard")
    m.add_combatant("tower guard 2", sheet="tower guard")
    m.add_combatant("a hired blade", 1, faction="heirs")
    assert "tower guard 1, The Tenured [rolls as tower guard]: ○○" in m.header()
    m.wound("tower guard 1", "chest", 2)
    out = m.end()
    assert out["sides"] == {"tenured": {"in": ["tower guard 1", "tower guard 2"],
                                         "down": ["tower guard 1"]},
                            "heirs": {"in": ["a hired blade"], "down": []}}
    lines = m.after_fight_lines(out["sides"])
    assert lines[:2] == [
        '[CHECK] tower guard 2 got away. Does The Tenured learn of this fight, and what? Once it is on '
        'record: bash tools/gm-note.sh tell <id>... faction:tenured, or, as long as somebody could still '
        'stop it, a consequence with --tell',
        '  Its hold on The Helix Wards may change too (presence now 1): bash tools/'
        'gm-location.sh presence "The Helix Wards" tenured=N']
    assert lines[2].startswith("[CHECK] a hired blade got away. Does The Heirs learn")
    all_down = m.after_fight_lines({"tenured": {"in": ["tower guard 1"], "down": ["tower guard 1"]}})
    assert all_down[0].startswith("[CHECK] Does The Tenured learn of this fight")
    two = m.after_fight_lines({"tenured": {"in": ["a", "b", "c"], "down": []}})
    assert two[0].startswith("[CHECK] a, b and c got away. Does")
