"""Conditions: what somebody is for a while, good or bad (drunk, exhausted, held, cursed, blessed). The
character can have one, an NPC, and an enemy in a fight. The commands are gm-condition.sh.

    {"name": "Drunk", "dis": ["LOG"], "adv": [], "note": "what else it does", "until": "what ends it",
     "ends_at": "2189-06-23T04:41", "once": true}

- **It counts by itself:** `dis` and `adv` are disadvantage and advantage on these attributes, in every
  roll that uses one (skill_contest.py); ANY stands for the anchor of whatever is rolled. What counts
  only at times is in the note, for the GM to judge.
- **It ends:** with the first roll it counts in (`once`), when its time is over (`ends_at`; time_manager.py
  takes it off), or when what it says in `until` has happened, which the GM sees to. One whose time is
  over counts no more, taken off or not.

The character's and an NPC's are on their sheet (status.conditions), those of an enemy without a name on
their line in the fight (combat_state.json), and gone with it.

READY has the usual ones: the table in the gm-conditions skill, read from there. A rule of the world can
give one and take it away (rule_effects.py).
"""

import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import sheet as sheet_mod
from game_time import STORED_FORMAT, current_time

READY = Path(__file__).parent.parent / ".claude" / "skills" / "gm-conditions" / "SKILL.md"
ANY = "ANY"
COUNTS, ENDS = ("dis", "adv"), ("once", "lasts", "until")
FIGHT = "combat_state.json"


class ConditionError(ValueError):
    """A condition that can't be given or taken. The message says how to fix it."""


# ---------- the ready-made ones ----------

def ready() -> dict[str, dict[str, Any]]:
    """The table of the gm-conditions skill, {lowercase name: condition}: its name, what counts by itself
    ("disadvantage: LOG, ITU"), what else it does, and how long it lasts ("one roll", "4h", "until ...")."""
    found = {}
    for line in READY.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) != 4 or cells[0] == "Condition" or set(cells[0]) <= {"-", ":"}:
            continue
        name, counts, note, lasts = cells
        found[name.lower()] = made(name, dis=_listed("disadvantage", counts), adv=_listed("advantage", counts), note=note,
                                   **_ending(lasts))
    return found


def _listed(kind: str, counts: str) -> list[str]:
    listed = re.search(rf"(?<!\w){kind}: ([^;]*)", counts)
    return [ANY if word == "every roll" else word for word in listed[1].split(", ")] if listed else []


def _ending(lasts: str) -> dict[str, Any]:
    if lasts == "one roll":
        return {"once": True}
    return {"until": lasts.removeprefix("until ")} if lasts.startswith("until ") else {"lasts": lasts}


def made(name: str, dis=(), adv=(), note: str = "", once: bool = False, lasts: str = "", until: str = "") -> dict[str, Any]:
    """A condition as it is given, checked; `lasts` ("4h") becomes `ends_at` once somebody has it (_begun)."""
    from time_manager import parse_duration
    given = {"name": " ".join(name.split()), "dis": _attributes(dis), "adv": _attributes(adv), "note": " ".join(note.split()),
             "until": " ".join(until.split()), "once": once, "lasts": lasts}
    if not given["name"]:
        raise ConditionError("Which condition? gm-condition.sh add \"<condition>\"")
    if lasts:
        parse_duration(lasts)
    return {k: v for k, v in given.items() if v}


def complete(given: dict[str, Any]) -> dict[str, Any]:
    """A condition as `made`, filled in from the ready-made one of that name: what counts by itself, what else it
    does, and what ends it, each as a whole where nothing is given."""
    table = ready().get(given["name"].lower(), {})
    whole = {**given, "name": table.get("name", given["name"])}
    for part in (COUNTS, ("note",), ENDS):
        if not any(given.get(k) for k in part):
            whole |= {k: table[k] for k in part if k in table}
    return whole


def _attributes(words) -> list[str]:
    found = [str(word).upper() for word in words or []]
    if unknown := [word for word in found if word not in (*sheet_mod.ATTRIBUTES, ANY)]:
        raise ConditionError(f"Unknown attribute '{unknown[0]}'. Use {', '.join(sheet_mod.ATTRIBUTES)}, or {ANY} for every "
                             f"roll (its anchor).")
    return list(dict.fromkeys(found))


# ---------- who has one ----------

def on(sheet: dict[str, Any], now: datetime | None) -> list[dict[str, Any]]:
    """The conditions of a sheet that hold now."""
    return [c for c in sheet_mod.get(sheet, "status", "conditions") or [] if not _over(c, now)]


def _over(condition: dict[str, Any], now: datetime | None) -> bool:
    ends = condition.get("ends_at")
    return bool(ends and now and datetime.strptime(ends, STORED_FORMAT) <= now)


def enemy(json_ops, name: str) -> dict[str, Any] | None:
    """The line in the fight of an enemy without a name of their own ("street thug 2"), or None."""
    lines = (json_ops.load_json(FIGHT) or {}).get("combatants") or []
    return next((c for c in lines if c["name"].lower() == name.strip().lower() and not c.get("npc")), None)


def _whose(json_ops, whose: str | None) -> tuple[str, str, dict[str, Any], dict[str, Any]]:
    """(what they are called, their file, all of it, the part of it that holds `conditions`) for the
    character (None), an NPC, or an enemy in the fight. Raises ValueError for anybody else."""
    from world_ids import WorldIds
    if whose and enemy(json_ops, whose):
        fight = json_ops.load_json(FIGHT)
        line = next(c for c in fight["combatants"] if c["name"].lower() == whose.strip().lower())
        return line["name"], FIGHT, fight, line
    lines = (json_ops.load_json(FIGHT) or {}).get("combatants") or []
    named = next((c["npc"] for c in lines if whose and c.get("npc") and c["name"].lower() == whose.strip().lower()), None)
    cid = f"npc:{named}" if named else WorldIds(json_ops).one(whose or "player", "player", "npc")
    file, key = ("character.json", "") if cid == "player" else ("npcs.json", cid.partition(":")[2])
    everyone = json_ops.load_json(file) or {}
    sheet = everyone[key] if key else everyone
    if not sheet:
        raise ConditionError("There is no character yet.")
    return sheet_mod.name(sheet) or key, file, everyone, sheet_mod.section(sheet, "status")


def held_by(json_ops, whose: str | None = None) -> list[dict[str, Any]]:
    """All the conditions on record of somebody: the character (None), an NPC, or an enemy in the fight."""
    return _whose(json_ops, whose)[3].get("conditions") or []


def add(json_ops, given: dict[str, Any], whose: str | None = None) -> tuple[str, dict[str, Any], bool]:
    """Somebody has a condition from now on, in place of one by the same name. Returns (who, the condition
    as it is on record, whether that is new)."""
    who, file, everyone, part = _whose(json_ops, whose)
    condition, had = _begun(json_ops, given), part.get("conditions") or []
    part["conditions"] = [*(c for c in had if not _named(c, condition["name"])), condition]
    json_ops.save_json(file, everyone)
    return who, condition, condition not in had


def _begun(json_ops, given: dict[str, Any]) -> dict[str, Any]:
    if not given.get("lasts"):
        return given
    from time_manager import parse_duration
    now = current_time(json_ops)
    if now is None:
        raise ConditionError("The campaign has no game time yet, so nothing can last for a time (gm-time.sh set).")
    ends = now + timedelta(minutes=parse_duration(given["lasts"]))
    return {**{k: v for k, v in given.items() if k != "lasts"}, "ends_at": ends.strftime(STORED_FORMAT)}


def remove(json_ops, name: str, whose: str | None = None) -> tuple[str, str]:
    """Somebody has it no more. Returns (who, the condition's name). Raises ConditionError if they hadn't."""
    who, file, everyone, part = _whose(json_ops, whose)
    have = part.get("conditions") or []
    found = next((c["name"] for c in have if _named(c, name)), None)
    if found is None:
        raise ConditionError(f"{who} has no condition \"{name}\". They have: {', '.join(c['name'] for c in have) or 'none'}.")
    part["conditions"] = [c for c in have if not _named(c, name)]
    json_ops.save_json(file, everyone)
    return who, found


def _named(condition: dict[str, Any], name: str) -> bool:
    return condition["name"].lower() == " ".join(name.split()).lower()


def wear_off(json_ops, now: datetime) -> list[str]:
    """Take off every condition whose time is over. Returns a line for each that the character would notice:
    their own, then "<name>: Drunk is over" of those who are with them."""
    from entity_manager import npcs_present
    lines, sheet = [], json_ops.load_json("character.json") or {}
    if gone := _take_off(sheet, now):
        json_ops.save_json("character.json", sheet)
        lines = [f"{name} is over" for name in gone]
    npcs = json_ops.load_json("npcs.json") or {}
    if theirs := {key: gone for key, npc in npcs.items() if isinstance(npc, dict) and (gone := _take_off(npc, now))}:
        json_ops.save_json("npcs.json", npcs)
        overview = json_ops.load_json("campaign-overview.json") or {}
        here = npcs_present(npcs, (overview.get("player_position") or {}).get("current_location", ""), overview.get("scene"))
        lines += [f"{key}: {name} is over" for key, gone in theirs.items() if key in here for name in gone]
    return lines


def _take_off(sheet: dict[str, Any], now: datetime) -> list[str]:
    have = sheet_mod.get(sheet, "status", "conditions") or []
    if gone := [c["name"] for c in have if _over(c, now)]:
        sheet["status"]["conditions"] = [c for c in have if not _over(c, now)]
    return gone


# ---------- in a roll ----------

def count(held: list[dict[str, Any]], attributes: list[str], anchor: str, given: list[dict[str, str]]) -> list[dict[str, Any]]:
    """What these conditions do to a roll of three `attributes`: [{"name", "adv", "dis", "once", "until"}] of those
    that count, the attributes among them. One that the GM has passed by its name (`given`) isn't counted twice."""
    counted = []
    for c in held:
        passed = {edge["attribute"] for edge in given if c["name"].lower() in edge["label"].lower()}
        hit = {kind: [a for a in dict.fromkeys(anchor if word == ANY else word for word in c.get(kind) or [])
                      if a in attributes and a not in passed] for kind in ("adv", "dis")}
        if hit["adv"] or hit["dis"]:
            counted.append({"name": c["name"], **hit, "once": bool(c.get("once")), "until": c.get("until", "")})
    return counted


def after(json_ops, sides: list[dict[str, Any]]) -> list[str]:
    """After a roll: those that lasted for one roll are over. Returns the line that says what was counted."""
    said = []
    for side in sides:
        for c in side.get("conditions") or []:
            if c["once"]:
                remove(json_ops, c["name"], side["name"])
            ends = "over now" if c["once"] else f"until {c['until']}" if c["until"] else ""
            said.append(f"{side['name']} {c['name']} ({', '.join([*_counts(c), *([ends] if ends else [])])})")
    return [f"[NOTE] Counted by itself: {'; '.join(said)}"] if said else []


# ---------- showing ----------

def _counts(c: dict[str, Any]) -> list[str]:
    return [f"{word} on {', '.join('every roll' if a == ANY else a for a in c[kind])}"
            for kind, word in (("dis", "disadvantage"), ("adv", "advantage")) if c.get(kind)]


def words(c: dict[str, Any]) -> str:
    """A condition as the GM reads it: "Drunk (disadvantage on LOG; until 2189-06-23 04:41)"."""
    ends = ["for one roll"] if c.get("once") else []
    ends += [f"until {c['ends_at'].replace('T', ' ')}"] if c.get("ends_at") else []
    ends += [f"until {c['until']}"] if c.get("until") else []
    more = [*_counts(c), *([c["note"]] if c.get("note") else []), *([" or ".join(ends)] if ends else [])]
    return c["name"] + (f" ({'; '.join(more)})" if more else "")


def felt(c: dict[str, Any]) -> str:
    """A condition as the one who has it knows it (mind.py): no attributes, no times."""
    return c["name"] + (f" ({c['note']})" if c.get("note") else "")


def line(json_ops, sheet: dict[str, Any]) -> str:
    """All of a sheet's conditions that hold now, as the GM reads them; "" for none."""
    return "; ".join(words(c) for c in on(sheet, current_time(json_ops)))


# ---------- the command line ----------

def build_parser():
    from campaign_manager import active_files
    from cli_output import Parser
    parser = Parser(
        "gm-condition.sh", "what somebody is for a while: drunk, exhausted, held, blessed.", manager=active_files,
        notes="Whose it is: --of, for anybody but the character: an NPC, or an enemy in the fight by their line "
              "(\"street thug 2\"). The rolls count it by themselves, and time ends it. The ready-made ones: the "
              "gm-conditions skill.")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("add", run=_cmd_add, help="somebody has it from now on", description=(
        "Somebody has a condition from now on. Of a ready-made one the name is enough; what is given besides "
        "takes the place of what the table says. Any other needs what it does, and what ends it."), notes=(
        'gm-condition.sh add "Exhausted"\n'
        'gm-condition.sh add "Drunk" --of "Piet Anker" --lasts 3h\n'
        'gm-condition.sh add "Marked" --dis NRV --note "dogs growl at them" --until "the ring is given back"'))
    p.add_argument("condition", help="its name, one to four words")
    p.add_argument("--of", dest="whose", metavar="whose", help="whose it is, if not the character's")
    attributes = f"{', '.join(sheet_mod.ATTRIBUTES)}, or {ANY}: every roll, on its anchor"
    p.add_argument("--dis", action="append", metavar="ATTR", help=f"counts as a disadvantage in their rolls: {attributes}")
    p.add_argument("--adv", action="append", metavar="ATTR", help="counts as an advantage, likewise")
    p.add_argument("--note", metavar="text", help="what else it does, or what counts only at times: yours to judge")
    p.add_argument("--once", action="store_true", help="it ends with the first roll it counts in")
    p.add_argument("--lasts", metavar="duration", help="it ends by itself after this long (4h)")
    p.add_argument("--until", metavar="what", help="what ends it, in words; you take it off then")
    p = sub.add_parser("remove", run=_cmd_remove, help="they don't have it any more")
    p.add_argument("condition", help="its name")
    p.add_argument("--of", dest="whose", metavar="whose", help="whose it is, if not the character's")
    p = sub.add_parser("show", run=_cmd_show, help="who has which, or only one's")
    p.add_argument("--of", dest="whose", metavar="whose", help="only this one's")
    return parser


def _cmd_add(ops, args) -> None:
    from validators import SHORT, short_name
    if not (name := short_name(args.condition)):
        raise ConditionError(f"A condition's name is {SHORT} (\"Drunk\"); what it does goes into --note. Got '{args.condition}'.")
    given = complete(made(name, dis=args.dis or (), adv=args.adv or (), note=args.note or "", once=args.once,
                          lasts=args.lasts or "", until=args.until or ""))
    if not any(given.get(k) for k in (*COUNTS, "note")):
        raise ConditionError(f"\"{name}\" is none of the ready-made ones: what does it do? --dis <ATTR>, --adv <ATTR>, or in words "
                             f"--note. Nothing was changed.")
    if not any(given.get(k) for k in ENDS):
        raise ConditionError(f"What ends \"{name}\"? --once (the first roll it counts in), --lasts 4h, or --until \"<what has to "
                             f"happen>\". Nothing was changed.")
    who, condition, _ = add(ops, given, args.whose)
    print(f"[SUCCESS] {who}: {words(condition)}")


def _cmd_remove(ops, args) -> None:
    who, name = remove(ops, args.condition, args.whose)
    print(f"[SUCCESS] {who}: {name} is over")


def _cmd_show(ops, args) -> None:
    now = current_time(ops)
    if args.whose:
        who, _, _, part = _whose(ops, args.whose)
        everybody = {who: [c for c in part.get("conditions") or [] if not _over(c, now)]}
    else:
        character = ops.load_json("character.json") or {}
        people = {**({sheet_mod.name(character): character} if character else {}), **(ops.load_json("npcs.json") or {})}
        everybody = {who: on(sheet, now) for who, sheet in people.items() if isinstance(sheet, dict)}
        everybody |= {c["name"]: [x for x in c.get("conditions") or [] if not _over(x, now)]
                      for c in (ops.load_json(FIGHT) or {}).get("combatants") or [] if not c.get("npc")}
    lines = [f"{who}: {words(c)}" for who, held in everybody.items() for c in held]
    print("\n".join(lines) or "No conditions.")
