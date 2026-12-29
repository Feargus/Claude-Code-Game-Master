"""An attack (lib/attack.py): the weapon's two numbers, what counts to hit only, the wounds of a hit and
where they go."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from attack import AIM, AttackError, wounds
from body import ZONES, BodyError
from combat_manager import CombatManager
from skill_contest import build_parser, run_contest
from tests.test_skill_contest import (  # noqa: F401  (the fixture)
    ScriptedDice,
    _log_blocks,
    campaign,
)

REPO = Path(__file__).resolve().parent.parent
EVADE = ("--reactive", "Dekker", "Evasion", "AGI", "ITU", "NRV")            # 8, 8, 8 at most, and 1
GUARD = ("--reactive", "Dekker", "Guard", "AGI", "ITU", "NRV")
RIFLE = ("--active", "Fearghas", "Long guns", "DFT", "AGI", "ITU", "--weapon", "Hunting rifle")
FISTS = ("--active", "Fearghas", "Brawling", "STR", "AGI", "ITU")


def _roll(dice, *words):
    return run_contest(build_parser().parse_args(list(words)), ScriptedDice(*dice))


@pytest.fixture
def armed(campaign):  # noqa: F811
    path = campaign / "character.json"
    sheet = json.loads(path.read_text())
    sheet["stats"]["attributes"] |= {"STR": 12, "NRV": 12}
    sheet["items"]["gear"] += [{"name": "Rail carbine", "bonus": 2, "damage": 5}, {"name": "Old revolver"}]
    path.write_text(json.dumps(sheet))
    return campaign


@pytest.mark.parametrize("quality, damage, count", [
    (0, 0, 1), (9, 0, 1), (10, 0, 2), (20, 0, 3), (4, 5, 1), (5, 5, 2), (0, 10, 2), (14, 15, 3), (15, 15, 4), (0, -5, 1), (-3, 5, 1)])
def test_ten_points_are_a_wound_and_a_hit_is_at_least_one(quality, damage, count):
    assert wounds(quality, damage) == count


def test_every_zone_can_be_aimed_at():
    assert set(AIM) == set(ZONES)


def test_the_bonus_counts_like_skill_the_damage_only_for_the_wounds(armed):
    dice = (6, 6, 6, 5, 5, 5)                                      # 18 + 2 against 15 + 1
    plain = _roll(dice, *RIFLE, *EVADE)
    assert (plain["quality"], plain["wounds"]) == (4, 2)           # 4 + 10 of damage
    better = _roll(dice, *RIFLE[:-1], "Rail carbine", *EVADE)
    assert (better["quality"], better["wounds"]) == (6, 2)         # 4 + 2, and 5 of damage
    assert _log_blocks(armed)[-1]["mods"] == [{"value": 2, "label": "Rail carbine"}]


def test_aim_cover_and_sight_decide_only_whether_it_hits(armed):
    dice = (10, 10, 10, 3, 3, 3)                                   # 32 against 10: 22
    assert _roll(dice, *RIFLE, *EVADE)["wounds"] == 4              # 22 + 10
    behind = _roll(dice, *RIFLE, *EVADE, "--aim", "head", "--to-hit", "-4", "only his head shows")
    assert (behind["quality"], behind["wounds"]) == (12, 4)
    far = _roll(dice, *RIFLE, *EVADE, "--mod", "-4", "at the limit of the rifle")
    assert (far["quality"], far["wounds"]) == (18, 3)              # distance takes force too
    missed = _roll((6, 6, 6, 5, 5, 5), *RIFLE, *EVADE, "--aim", "head")
    assert missed["quality"] == -2 and "wounds" not in missed and missed["lines"] == []


def test_luck_turns_a_narrow_miss_into_a_hit(armed):
    lucky = _roll((6, 5, 6, 5, 5, 5), *RIFLE, *EVADE, "--aim", "left_arm")      # 3 − 4
    assert (lucky["quality"], lucky["lucky"], lucky["wounds"]) == (0, True, 2)  # 4 + 10


def test_a_weapon_skill_against_evasion_or_guard_needs_a_weapon(armed):
    with pytest.raises(AttackError, match=r"With what does Fearghas attack.*\"Hunting rifle\", \"Rail carbine\"\)"):
        _roll((), *RIFLE[:-2], *EVADE)
    assert not (armed / "skill-contest.log").exists()
    with pytest.raises(AttackError, match="a name, its bonus and its damage"):
        _roll((), *RIFLE, "3", *EVADE)
    with pytest.raises(BodyError, match="Unknown zone 'tail'"):
        _roll((), *RIFLE, *EVADE, "--aim", "tail")


def test_bare_hands_hold_or_hit(armed):
    dice = (10, 10, 10, 2, 2, 2)                                   # 30 against 6
    hold = _roll(dice, *FISTS, *GUARD)
    assert "wounds" not in hold and not hold["lines"]              # a grip, a trip, a push
    assert _roll(dice, *FISTS, *GUARD, "--aim", "chest")["wounds"] == 3       # 24
    assert "(elbow)" in _roll(dice, *FISTS, *GUARD, "--weapon", "elbow")["lines"][0]


def test_a_weapon_that_is_not_on_record_or_has_no_numbers(armed):
    dice = (6, 6, 6, 5, 5, 5)
    grabbed = _roll(dice, "--active", "Fearghas", "Bludgeons", "STR", "AGI", "ITU", *GUARD, "--weapon", "a chair",
                    "--mod", "4", "from behind")
    assert grabbed["lines"][0].startswith('[NOTE] Fearghas has no "a chair" on record: it counted as an ordinary weapon')
    with_numbers = _roll(dice, "--active", "Fearghas", "Bludgeons", "STR", "AGI", "ITU", *GUARD, "--weapon", "fire axe", "-2", "10",
                         "--mod", "4", "from behind")
    assert len(with_numbers["lines"]) == 1 and {"value": -2, "label": "fire axe"} in _log_blocks(armed)[-1]["mods"]
    old = _roll(dice, *RIFLE[:-1], "revolver", *EVADE)
    assert old["wounds"] == 1                                      # 4 + 5
    assert old["lines"][0].startswith('[CHECK] "Old revolver" has no numbers yet') and '--of "Fearghas"' in old["lines"][0]


def test_an_enemys_weapon_comes_from_its_stats(armed):
    hit = _roll((11, 8, 8, 2, 2, 2), "--active", "corp guard", "Long guns", "DFT", "ITU", "NRV", "--weapon", "submachine gun",
                "--reactive", "Fearghas", "Evasion", "AGI", "ITU", "NRV")
    assert (hit["quality"], hit["wounds"]) == (27 + 3 + 2 - 6 + 3, 4)          # Evasion isn't on the sheet: −3
    assert hit["lines"] == ["[DO] It hits: 4 wounds to the chest (submachine gun): bash tools/gm-body.sh hit chest 4"]


def test_a_difficulty_can_attack_and_be_shot_at(armed):
    turret = _roll((2, 2, 2), "--active-dc", "20", "turret", "--reactive", "Fearghas", "Evasion", "AGI", "ITU", "NRV",
                   "--weapon", "turret", "0", "10")
    assert turret["wounds"] == 1 + (17 + 10) // 10
    drone = _roll((10, 10, 10), *RIFLE, "--reactive-dc", "20", "a drone")
    assert drone["lines"] == ["[DO] It hits: 3 wounds to the chest (Hunting rifle)"]


def test_it_says_where_the_wounds_go(armed):
    dice, thug = (10, 10, 10, 2, 2, 2), ("--reactive", "street thug", "Evasion", "AGI", "ITU", "NRV")
    assert _roll(dice, *RIFLE, *EVADE)["lines"][0].endswith(': bash tools/gm-body.sh hit chest 4 --of "Dekker"')
    assert _roll(dice, *RIFLE, *thug)["lines"][0].endswith("; 2 take out a street thug")        # no fight is on record
    fight = CombatManager(str(armed.parent.parent))
    fight.start()
    fight.add_combatant("thug 1", sheet="street thug")
    fight.add_combatant("thug 2", sheet="street thug")
    fight.add_combatant("Dekker", 3)
    assert _roll(dice, *RIFLE, *thug)["lines"][0].endswith(' wound "<thug 1 or thug 2>" chest 4')
    fight.wound("thug 1", "chest", 2)
    assert _roll(dice, *RIFLE, *thug)["lines"][0].endswith(': bash tools/gm-combat.sh wound "thug 2" chest 4')
    assert _roll(dice, *RIFLE, *EVADE)["lines"][0].endswith(': bash tools/gm-combat.sh wound "Dekker" chest 4')
    assert "  thug 2: ○○ (armed: pipe, knife)" in fight.fighter_lines()
    this_one = _roll(dice, *RIFLE, "--reactive", "Thug 1", *thug[2:])         # by the line's own name
    assert this_one["lines"][0].endswith(': bash tools/gm-combat.sh wound "thug 1" chest 4')


def test_the_command(armed):
    done = subprocess.run(["bash", str(REPO / "tools" / "gm-skill-contest.sh"), *RIFLE, *EVADE, "--aim", "right_leg",
                           "--to-hit", "-2", "dusk", "--mod", "40", "sure to hit"], capture_output=True, text=True, env=os.environ)
    first, second = done.stdout.splitlines()
    assert first.startswith("quality: ") and second.startswith("[DO] It hits: ") and " to the right leg (Hunting rifle)" in second
    assert _log_blocks(armed)[0]["attack"] == {"weapon": "Hunting rifle", "bonus": 0, "damage": 10, "aim": "right_leg", "to_hit": [
        {"value": -2, "label": "aimed at the right leg"}, {"value": -2, "label": "dusk"}]}
