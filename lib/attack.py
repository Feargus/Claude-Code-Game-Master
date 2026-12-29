"""An attack in a skill contest (skill_contest.py): with what, aimed at what, what is in the way, and
the wounds it brings.

A weapon has two numbers (sheet.WEAPON), on the item. Its bonus counts like skill: it hits more
easily, and harder. Its damage counts only once it has hit. What one aims at, cover, sight and size
decide only whether it hits: whoever hits through the gap hits as hard as ever. So an attack has two
kinds of modifiers, those of any contest (`mods`, the weapon's bonus among them) and those that are
`to_hit` only, and its wounds go by the quality without the second kind:

    1 + (quality without to_hit + damage) / 10, rounded down, and at least 1

It lands on whoever resists, or on a thing with a body of its own (--of: a car, a ship; frames.py), and
then nobody's sheet says what aiming at a zone of it costs: the GM does (--to-hit).
"""

from typing import Any

import body
import sheet as sheet_mod
import skills as skill_list

# What it costs to aim at a zone; the chest is what one hits without aiming at anything.
AIM = {"chest": 0, "left_leg": -2, "right_leg": -2, "left_arm": -4, "right_arm": -4, "groin": -4, "head": -6}
POINTS_PER_WOUND = 10
ORDINARY = 5                                   # the damage of a weapon without numbers: a knife, a pipe, a pistol
UNARMED, DEFENCES = "Brawling", ("Evasion", "Guard")


class AttackError(ValueError):
    """An attack that can't be rolled. The message tells the GM how to fix it."""


def wounds(quality: int, damage: int) -> int:
    """The wounds of a hit. `quality`: without what counts to hit only."""
    return max(1, 1 + (quality + damage) // POINTS_PER_WOUND)


def is_attack(args, active: dict[str, Any], reactive: dict[str, Any]) -> bool:
    """Whether a contest is an attack: the GM names the weapon, the zone, the thing it is aimed at or
    what is in the way, or somebody uses a weapon skill against Evasion or Guard. Bare hands also hold,
    trip and push, so a blow with them has to say where it is aimed."""
    if args.weapon or args.aim or args.to_hit or args.thing:
        return True
    armed = {s["name"] for s in skill_list.canon().values() if s["category"] == "Combat"} - {UNARMED, *DEFENCES}
    return active.get("skill") in armed and reactive.get("skill") in DEFENCES


def build(ops, args, active: dict[str, Any], reactive: dict[str, Any], sheet: dict[str, Any] | None) -> dict[str, Any] | None:
    """The attack, or None if the contest is none: {"weapon", "bonus", "damage", "aim", "to_hit"}, "of" if
    it is aimed at a thing and, if the GM should know something about the weapon, a "note", with its
    marker. `sheet`: the attacker's, None for a difficulty (a turret, a trap)."""
    if not is_attack(args, active, reactive):
        return None
    to_hit = [{"value": _number(value), "label": label} for value, label in args.to_hit or []]
    if args.thing:
        name, thing = body.Bodies(ops).find(args.thing)
        if not body.is_thing(thing):
            raise AttackError(f"{name} is a person: an attack on them has them on the other side, --reactive. --of is for "
                              f"a thing. Nothing was rolled.")
        zone = body.zone_key(args.aim, thing) if args.aim else next(iter(body.build(thing)))
        return {**_weapon(args.weapon, active, sheet), "aim": zone, "to_hit": to_hit, "of": name}
    zone = body.zone_key(args.aim or "chest")
    if AIM[zone]:
        to_hit.insert(0, {"value": AIM[zone], "label": f"aimed at the {_words(zone)}"})
    return {**_weapon(args.weapon, active, sheet), "aim": zone, "to_hit": to_hit}


def _words(zone: str) -> str:
    return zone.replace("_", " ")


def _number(text: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise AttackError(f"Expected a whole number, got '{text}'.") from None


def _weapon(words: list[str] | None, active: dict[str, Any], sheet: dict[str, Any] | None) -> dict[str, Any]:
    """The weapon and its numbers: those given, else those on the attacker's sheet, else an ordinary
    weapon's; bare hands for a blow without one."""
    who, bare = active.get("name") or active.get("label"), active.get("skill") == UNARMED
    if not words:
        if sheet is None:
            return {"weapon": who, "bonus": 0, "damage": ORDINARY}
        if bare:
            return {"weapon": "bare hands", "bonus": 0, "damage": 0}
        theirs = [f"\"{i['name']}\"" for i in sheet_mod.weapons(sheet) or sheet_mod.items(sheet, "gear")]
        raise AttackError(f"With what does {who} attack? --weapon \"<name>\", one of theirs "
                          f"({', '.join(theirs) or 'nothing on record'}), or any other with its bonus and damage: "
                          f"--weapon \"fire axe\" -2 10. Nothing was rolled.")
    name, *numbers = words
    if numbers:
        if len(numbers) != 2:
            raise AttackError("--weapon takes a name, or a name, its bonus and its damage: --weapon \"fire axe\" -2 10.")
        return {"weapon": name, "bonus": _number(numbers[0]), "damage": _number(numbers[1])}
    if found := _find(sheet, name):
        weapon = {"weapon": found["name"], "bonus": found.get("bonus", 0), "damage": found.get("damage", ORDINARY)}
        return weapon if sheet_mod.weapon_words(found) else {**weapon, "note": (
            f"[CHECK] \"{found['name']}\" has no numbers yet and counted as an ordinary weapon, damage {ORDINARY:+d}. Give it its "
            f"own: bash tools/gm-item.sh describe \"{found['name']}\" --bonus N --damage N --of \"{who}\"")}
    if bare:                                                       # an elbow, a boot
        return {"weapon": name, "bonus": 0, "damage": 0}
    return {"weapon": name, "bonus": 0, "damage": ORDINARY,
            "note": f"[NOTE] {who} has no \"{name}\" on record: it counted as an ordinary weapon, damage {ORDINARY:+d}. With "
                    f"other numbers: --weapon \"{name}\" <bonus> <damage>"}


def _find(sheet: dict[str, Any] | None, name: str) -> dict[str, Any] | None:
    """The thing of theirs by that name, exactly or as part of its name."""
    theirs = [i for place in sheet_mod.ITEM_PLACES for i in sheet_mod.items(sheet or {}, place)]
    wanted = name.strip().lower()
    return next((i for i in theirs if i["name"].lower() == wanted), None) or \
        next((i for i in theirs if wanted in i["name"].lower()), None)


def outcome(attack: dict[str, Any], quality: int) -> dict[str, int]:
    """{"wounds": N} for a hit, {} for a miss."""
    if quality < 0:
        return {}
    return {"wounds": wounds(quality - sum(m["value"] for m in attack["to_hit"]), attack["damage"])}


def lines(ops, attack: dict[str, Any], result: dict[str, Any], target: dict[str, Any]) -> list[str]:
    """What the GM reads after the quality: what a hit does, with the command that records it."""
    said = [attack["note"]] if attack.get("note") else []
    if count := result.get("wounds"):
        thing = attack.get("of")
        where = f": bash tools/gm-body.sh hit {attack['aim']} {count} --of \"{thing}\"" if thing else \
            _record(ops, target, attack["aim"], count)
        said.append(f"[DO] It hits: {count} wound{'s' * (count != 1)} to the {_words(attack['aim'])} "
                    f"({attack['weapon']}){where}")
    return said


def _record(ops, target: dict[str, Any], zone: str, count: int) -> str:
    """How the wounds go on record: for an enemy in the fight on their line, for the character and
    anyone else with a name on their body. One of the nameless outside of a fight has neither."""
    if "dc" in target:
        return ""
    if target.get("is_player"):
        return f": bash tools/gm-body.sh hit {zone} {count}"
    from world_ids import WorldIds
    name = target["name"]
    npc = WorldIds(ops).resolve_as(name, ("npc",))[0].partition(":")[2]
    fight = (ops.load_json("combat_state.json") or {}).get("combatants") or []
    standing = [c["name"] for c in fight if c["taken"] < c["wounds"] and (
        c.get("npc") == npc if npc else str(c.get("as") or c["name"]).lower() == name.lower())]
    standing = [c["name"] for c in fight if not npc and c["name"].lower() == name.lower()] or standing
    if standing:
        which = standing[0] if len(standing) == 1 else f"<{' or '.join(standing)}>"
        return f": bash tools/gm-combat.sh wound \"{which}\" {zone} {count}"
    if npc:
        return f": bash tools/gm-body.sh hit {zone} {count} --of \"{npc}\""
    from skill_contest import find_sheet
    out = (find_sheet(ops.world_state_dir, name).get("body") or {}).get("wounds")
    return f"; {out} take out a {name}" if out else ""
