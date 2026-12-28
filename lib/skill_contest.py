"""
Skill contest: the one dice roll of the game.

Every roll is a contest between two sides, active and reactive. A side is either
someone who rolls a skill, or a flat DC. The GM says who rolls what; this script
looks up the numbers, rolls, and prints a single quality:

    quality = active total - reactive total + net modifiers

quality >= 0 means the active side succeeds, so an exact tie goes to the active
side. The dice themselves are never printed, only written to the campaign's log,
so the GM can't leak them into the narration.

Luck belongs to the player alone. It is spent automatically on the narrowest
possible loss, which turns that loss into the narrowest possible win.

The player's skill also learns from every contest it is rolled in (growth.py):
close results teach, and enough learnings raise the skill and grant XP. That
happens silently.

A contest can be an attack (attack.py): then a weapon, a zone and what is in the way
belong to it, and after the quality it says how many wounds a hit deals.
"""

import argparse
import difflib
import json
import random
from datetime import datetime
from pathlib import Path
from typing import Any

import attack as attacks
import sheet as sheet_mod
import skills as skill_list
from campaign_manager import CampaignManager
from json_ops import JsonOperations
from sheet import ATTRIBUTES
from stat_block import COMMON_VALUE, REPO_MOBS, common_skills

DICE_PER_ROLL = 3

LOG_FILE = "skill-contest.log"
UNTRAINED = -3  # skill value for a skill the sheet doesn't list, unless the sheet sets a default


class ContestError(ValueError):
    """A contest that can't be rolled. The message tells the GM how to fix it."""


def roll_attribute(rng, sides: int, count: int, advantages: int = 0,
                   disadvantages: int = 0) -> dict[str, Any]:
    """Roll one attribute's dice: each advantage adds a die and drops the lowest,
    each disadvantage adds a die and drops the highest."""
    rolled = [rng.randint(1, sides) for _ in range(count + advantages + disadvantages)]
    ranked = sorted(rolled)
    kept = ranked[advantages:len(ranked) - disadvantages]
    return {"sides": sides, "rolled": rolled, "kept": kept}


def _count(edges: list[dict[str, str]], attribute: str) -> int:
    return sum(1 for edge in edges if edge["attribute"] == attribute)


def roll_side(rng, side: dict[str, Any]) -> int:
    """Roll a side and return its total. Fills in side["dice"] for the log."""
    if "dc" in side:
        return side["dc"]

    side["dice"] = {}
    total = side["skill_value"]
    for attribute in dict.fromkeys(side["attributes"]):  # unique, in the order given
        result = roll_attribute(
            rng,
            side["dice_sizes"][attribute],
            side["attributes"].count(attribute),
            _count(side["advantages"], attribute),
            _count(side["disadvantages"], attribute),
        )
        side["dice"][attribute] = result
        total += sum(result["kept"])
    return total


def apply_luck(quality: int, player_role: str | None, luck: int) -> int | None:
    """The quality after a luck rescue, or None if luck doesn't apply.

    An exact tie goes to the active side, so the narrowest loss is -1 for an active
    player and 0 for a reactive one.
    """
    if luck <= 0:
        return None
    if player_role == "active" and quality == -1:
        return 0
    if player_role == "reactive" and quality == 0:
        return -1
    return None


def resolve_contest(rng, active: dict[str, Any], reactive: dict[str, Any],
                    mods: list[dict[str, Any]], luck: int = 0,
                    attack: dict[str, Any] | None = None) -> dict[str, Any]:
    """Roll a contest. Touches no files, so it can be tested on its own."""
    active_total = roll_side(rng, active)
    reactive_total = roll_side(rng, reactive)
    raw_quality = active_total - reactive_total + sum(mod["value"] for mod in [*mods, *(attack or {}).get("to_hit", [])])

    player_role = "active" if active.get("is_player") else \
        "reactive" if reactive.get("is_player") else None
    rescued = apply_luck(raw_quality, player_role, luck)

    quality = raw_quality if rescued is None else rescued
    return {
        "active_total": active_total,
        "reactive_total": reactive_total,
        "raw_quality": raw_quality,
        "quality": quality,
        "lucky": rescued is not None,
        **(attacks.outcome(attack, quality) if attack else {}),
    }


def format_result(result: dict[str, Any]) -> str:
    return f"quality: {result['quality']}" + (" (lucky)" if result["lucky"] else "")


def _find(table: dict[str, Any], name: str) -> Any | None:
    """Look a name up in a dict, ignoring case."""
    for key, value in table.items():
        if key.lower() == name.lower():
            return value
    return None


def find_sheet(campaign_dir: Path, name: str) -> dict[str, Any]:
    """Find who a name refers to: the player, a named NPC, then a mob.

    The player and NPCs go through the shared resolver (world_ids.py), so an
    alias, a first name without its title, or another case finds them, as in
    every other command. A mob is found by its name, case ignored; one in the
    campaign's mobs.json wins over one of the same name in the repo's.
    """
    from world_ids import WorldIds
    ops = JsonOperations(str(campaign_dir))
    ids = WorldIds(ops)

    cid, error = ids.resolve_as(name, ("player", "npc"))
    if cid == "player":
        sheet = {**(ops.load_json("character.json") or {}), "is_player": True}
    elif cid:
        sheet = (ops.load_json("npcs.json") or {})[cid.partition(":")[2]]
    if cid:
        from entity_manager import is_dead
        if is_dead(sheet):
            who = "The player character" if cid == "player" else cid.partition(":")[2]
            raise ContestError(f"{who} is dead and can't roll. (A death that was a mistake is a "
                               f"correction for the player to decide, out of character.)")
        return sheet

    mobs = {**json.loads(REPO_MOBS.read_text(encoding="utf-8")), **(ops.load_json("mobs.json") or {})}
    sheet = _find(mobs, name.strip())
    if sheet is not None:
        return sheet

    close = difflib.get_close_matches(name.strip().lower(), [k.lower() for k in mobs], n=3, cutoff=0.75)
    mob_hint = f" Mobs like it: {', '.join(k for k in mobs if k.lower() in close)}." if close else ""
    player = f" The player is '{ids.player_name()}' (or just: player)." if ids.player_name() else ""
    raise ContestError(
        f"Unknown name '{name}'. {error}{mob_hint}{player} Use the name of the player, an NPC "
        f"or a mob (gm-mob.sh list); someone new gets a sheet first (gm-npc.sh create, or gm-mob.sh add "
        f"for interchangeable enemies), then roll again.")


def dice_sizes(sheet: dict[str, Any], name: str, attributes: list[str]) -> dict[str, int]:
    """The die size of each attribute. Mobs may set a `default` for the rest."""
    table = sheet_mod.attributes(sheet)
    if not table:
        raise ContestError(f"{name} has no stats yet. Give them some (gm-npc.sh stats \"{name}\" "
                           f"--attr STR=12 ... or gm-mob.sh stats), then roll again.")

    sizes = {}
    for attribute in attributes:
        size = table.get(attribute, table.get("default"))
        if not sheet_mod.is_die(size):
            raise ContestError(f"{name} has no usable die for {attribute} (found {size!r}).")
        sizes[attribute] = size
    return sizes


def skill_value(sheet: dict[str, Any], skill: str) -> int | None:
    """The sheet's value for a skill, or None if the sheet doesn't list it."""
    return None if skill.lower() == "default" else _find(sheet_mod.skills(sheet), skill)


def _common_by_rule(sheet: dict[str, Any], skill: str) -> bool:
    """An NPC or mob without a skill default, and a common skill (gm-skills index):
    it counts COMMON_VALUE without being listed. The player's common skills are on
    the sheet; one missing there is untrained."""
    return (not sheet.get("is_player") and "default" not in sheet_mod.skills(sheet)
            and skill.lower() in {c.lower() for c in common_skills()})


def untrained_value(sheet: dict[str, Any], skill: str = "") -> int:
    """A skill the sheet doesn't list: the sheet's `default` (mobs and NPCs) if it
    sets one, else 0 for an NPC's or mob's common skill, else untrained."""
    skills = sheet_mod.skills(sheet)
    if "default" in skills:
        return skills["default"]
    return COMMON_VALUE if _common_by_rule(sheet, skill) else UNTRAINED


def _edges(name: str, attributes: list[str], pairs: list[list[str]] | None) -> list[dict[str, str]]:
    """`ATTR REASON` pairs from the command line, checked against the attributes rolled."""
    edges = [{"attribute": attribute.upper(), "label": label} for attribute, label in pairs or []]
    for edge in edges:
        if edge["attribute"] not in attributes:
            raise ContestError(
                f"{edge['attribute']} has advantage or disadvantage, but {name} isn't rolling it.")
    return edges


def build_side(campaign_dir: Path, spec: list[str], advantages: list[list[str]] | None,
               disadvantages: list[list[str]] | None) -> dict[str, Any]:
    """Turn `NAME SKILL ATTR ATTR ATTR` into a side that is ready to roll.

    The skill must be one that exists (skills.py: canon, or improvised in this
    campaign), and its anchor must be among the three dice. A name that isn't a
    skill is refused: rolled as untrained, a slip of the pen would cost the
    character their skill value, and the wrong name would then be learned."""
    name, skill, *attributes = spec
    attributes = [attribute.upper() for attribute in attributes]

    for attribute in attributes:
        if attribute not in ATTRIBUTES:
            raise ContestError(f"Unknown attribute '{attribute}'. Use one of: {', '.join(ATTRIBUTES)}.")
    try:
        known = skill_list.find(campaign_dir, skill)
        skill_list.check_anchor(known, attributes)
    except skill_list.SkillError as error:
        raise ContestError(str(error)) from error
    skill = known["name"]                    # as the list spells it, however it was typed
    advantages = _edges(name, attributes, advantages)
    disadvantages = _edges(name, attributes, disadvantages)

    sheet = find_sheet(campaign_dir, name)
    name = sheet_mod.name(sheet) or name   # the sheet's own name, however it was typed
    sizes = dice_sizes(sheet, name, attributes)
    value = skill_value(sheet, skill)
    return {
        "name": name,
        "skill": skill,
        "skill_value": untrained_value(sheet, skill) if value is None else value,
        "untrained": value is None and not _common_by_rule(sheet, skill),
        "attributes": attributes,
        "advantages": advantages,
        "disadvantages": disadvantages,
        "dice_sizes": sizes,
        "is_player": sheet.get("is_player", False),
    }


def build_dc(spec: list[str]) -> dict[str, Any]:
    return {"dc": _whole_number(spec[0]), "label": spec[1]}


def _whole_number(text: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise ContestError(f"Expected a whole number, got '{text}'.") from None


def spend_luck(campaign_dir: Path) -> None:
    ops = JsonOperations(str(campaign_dir))
    character = ops.load_json("character.json")
    character["stats"]["luck"]["current"] -= 1
    ops.save_json("character.json", character)


def format_log_entry(time: str, **fields) -> str:
    """One roll as a block of labeled lines, followed by a blank line."""
    lines = [f"time: {time}"]
    lines += [f"{key}: {json.dumps(value, ensure_ascii=False)}" for key, value in fields.items() if value is not None]
    return "\n".join(lines) + "\n\n"


def write_log(campaign_dir: Path, **fields) -> None:
    """`fields`: active, reactive, mods, attack (None if it is none) and result."""
    time = datetime.now().isoformat(timespec="seconds")
    with (campaign_dir / LOG_FILE).open("a", encoding="utf-8") as f:
        f.write(format_log_entry(time, **fields))


def _sides(campaign_dir: Path, args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any]]:
    """The active and the reactive side, ready to roll. Raises ContestError for two that can't meet."""
    if args.active_dc and args.reactive_dc:
        raise ContestError("Both sides are DCs, so nothing rolls. At least one side needs a skill.")
    if (args.active_dc and (args.active_adv or args.active_dis)) or \
            (args.reactive_dc and (args.reactive_adv or args.reactive_dis)):
        raise ContestError("A DC doesn't roll, so it can't have advantage or disadvantage.")
    active = build_dc(args.active_dc) if args.active_dc else \
        build_side(campaign_dir, args.active, args.active_adv, args.active_dis)
    reactive = build_dc(args.reactive_dc) if args.reactive_dc else \
        build_side(campaign_dir, args.reactive, args.reactive_adv, args.reactive_dis)
    if active.get("is_player") and reactive.get("is_player"):
        raise ContestError("The player can't be on both sides of a contest.")
    return active, reactive


def run_contest(args: argparse.Namespace, rng=random) -> dict[str, Any]:
    """The full contest: look up both sides, roll, spend luck, write the log. An attack's result has
    `lines` too, for the GM."""
    campaign_dir = CampaignManager().get_active_campaign_dir()
    if campaign_dir is None:
        raise ContestError("No active campaign.")
    active, reactive = _sides(campaign_dir, args)
    mods = [{"value": _whole_number(value), "label": label} for value, label in args.mod or []]
    attack = attacks.build(args, active, reactive, find_sheet(campaign_dir, args.active[0]) if args.active else None)
    if attack and attack["bonus"]:
        mods.append({"value": attack["bonus"], "label": attack["weapon"]})

    luck = 0
    if active.get("is_player") or reactive.get("is_player"):
        character = JsonOperations(str(campaign_dir)).load_json("character.json")
        luck = (sheet_mod.get(character, "stats", "luck") or {}).get("current", 0)

    result = resolve_contest(rng, active, reactive, mods, luck, attack)
    if result["lucky"]:
        spend_luck(campaign_dir)
    player = active if active.get("is_player") else reactive if reactive.get("is_player") else None
    if player is not None:
        result["learned"] = practise(campaign_dir, player["skill"], result["quality"])
    write_log(campaign_dir, active=active, reactive=reactive, mods=mods, attack=attack, result=result)
    if attack:
        result["lines"] = attacks.lines(JsonOperations(str(campaign_dir)), attack, result, reactive)
    return result


def practise(campaign_dir: Path, skill: str, quality: int) -> list:
    """The player's skill learns from the contest (growth.learn); saves the sheet.
    Returns the skill points gained, [] for none."""
    from growth import learn
    ops = JsonOperations(str(campaign_dir))
    character = ops.load_json("character.json")
    gains = learn(campaign_dir, character, skill, quality)
    ops.save_json("character.json", character)
    return gains


def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-skill-contest.sh", "Roll a skill contest between an active side, which acts, and a reactive "
        "side, which resists. A side is someone with a sheet (their name, the skill and three "
        "attributes), or, when it is nobody, a difficulty: a lock, a wall to climb, the cold. Prints "
        "the quality: 0 or more, and the active side succeeds; for an attack the wounds of a hit too.",
        run=_cmd_contest,
        notes='gm-skill-contest.sh --active Fearghas Larceny DFT DFT LOG --reactive-dc 20 "sturdy lock"\n'
              'gm-skill-contest.sh --active Fearghas "Long guns" DFT AGI ITU --reactive rat Evasion AGI '
              'ITU NRV --reactive-dis NRV "exhausted" --weapon "Hunting rifle" --aim chest --to-hit -2 "dusk"\n'
              "Skills, difficulties and what counts as an advantage: the gm-skills skill. Attacks: gm-combat.")
    spec = ("name", "skill", "ATTR", "ATTR", "ATTR")
    who = "a character, an NPC or a mob, the skill they use and its three attributes"
    active = parser.add_mutually_exclusive_group(required=True)
    active.add_argument("--active", nargs=2 + DICE_PER_ROLL, metavar=spec, help=f"who acts: {who}")
    active.add_argument("--active-dc", nargs=2, metavar=("N", "label"),
                        help="nobody acts: a difficulty and what it stands for")
    reactive = parser.add_mutually_exclusive_group(required=True)
    reactive.add_argument("--reactive", nargs=2 + DICE_PER_ROLL, metavar=spec, help=f"who resists: {who}")
    reactive.add_argument("--reactive-dc", nargs=2, metavar=("N", "label"),
                          help="nobody resists: a difficulty and what it stands for")
    for flag, what in (("--active-adv", "an advantage of the active side"),
                       ("--active-dis", "a disadvantage of the active side"),
                       ("--reactive-adv", "an advantage of the reactive side"),
                       ("--reactive-dis", "a disadvantage of the reactive side")):
        parser.add_argument(flag, nargs=2, action="append", metavar=("ATTR", "reason"),
                            help=f"{what}: on which attribute, and why")
    parser.add_argument("--mod", nargs=2, action="append", metavar=("N", "label"),
                        help="a number on record (a trait, a tool, Standing), for the active side (minus: against it), "
                             "and what it is")
    group = parser.add_options('[--weapon <weapon> [<bonus> <damage>]] [--aim <zone>] [--to-hit <N> <label>]...',
                               "An attack, by the active side (gm-combat):")
    group.add_argument("--weapon", nargs="+", metavar="weapon",
                       help="with what: a thing of theirs, or anything with its two numbers (\"fire axe\" -2 10); "
                            "left out for a blow with bare hands")
    group.add_argument("--aim", metavar="zone", help=f"where: {', '.join(attacks.AIM)}; the chest if left out. What it "
                                                     "costs is counted by itself")
    group.add_argument("--to-hit", nargs=2, action="append", metavar=("N", "label"),
                       help="what only decides whether it hits, and what it is: cover, bad sight, a small target")
    return parser


def _cmd_contest(args) -> None:
    result = run_contest(args)
    print("\n".join([format_result(result), *result.get("lines", [])]))
