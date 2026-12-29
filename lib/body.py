"""
Wounds, armor and cyberware: the body section of a sheet (sheet.py). The character has one,
and so has everyone else with a name who is hurt on their side: a companion, a friend
(`--of "<npc>"`), by the same rules. Enemies in a fight are only a number of wounds
(combat_manager.py); what it does to one with a name stays on theirs (`fought`).

Everything that can break is a row of boxes. A wound fills a box; a full row stops
working. The sheet stores how many boxes are filled.

- body:      one row of 4 per zone. 1 bruise, 2 injured, 3 critical (nearly unusable),
             4 destroyed. A zone heals by itself as time passes (body_time.py), faster
             with care: first aid and a doctor's treatment (`treat`), which last until
             it has healed or is wounded again.
- armor:     items with boxes per zone. Each box absorbs one wound and is used up; a DR
             takes wounds off every hit before that. A piece protects a zone only as long
             as it has boxes left there. Layers are listed outermost first, and the
             outermost absorbs first. Taken off or handed over (items.py) a piece is a
             thing like any other, and keeps its boxes as they are.
- cyberware: items in a zone, with boxes of their own. A wound that gets past the
             armor lands at random in any empty box of the zone, flesh or chrome.
             Chrome boxes only decide whether the chrome works, never the flesh effects.

The GM says where a hit lands and how many wounds it deals; this script does the counting.
"""

import argparse
import copy
import random
from typing import Any

import sheet as sheet_mod
from campaign_manager import CampaignManager
from json_ops import JsonOperations

ZONES = ("head", "chest", "groin", "left_arm", "right_arm", "left_leg", "right_leg")
FATAL = ("head", "chest", "groin")
LIMBS = ("left_arm", "right_arm", "left_leg", "right_leg")
FLESH_BOXES = 4
CRITICAL = 3
EFFECTS = {1: "bruise, no effect", 2: "injured", 3: "critical, nearly unusable", 4: "destroyed"}
FIRST_AID, DOCTOR, SUPPLIED = "first aid", "doctor", "supplied"   # a zone's care
TREAT_MINUTES = {1: 5, 2: 15, 3: 30}       # per zone, by its wound; one session at most
TREAT_MAX = 60


class BodyError(ValueError):
    """A change that can't be made. The message tells the GM how to fix it."""


def zone_key(text: str) -> str:
    """'Left arm' and 'left_arm' both mean left_arm."""
    zone = text.strip().lower().replace(" ", "_")
    if zone not in ZONES:
        raise BodyError(f"Unknown zone '{text}'. Use one of: {', '.join(ZONES)}.")
    return zone


def _section(sheet: dict[str, Any]) -> dict[str, Any]:
    """The sheet's body section (sheet.py): zones, armor, cyberware."""
    return sheet.setdefault("body", {})


def body(sheet: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The body's zones, every zone present."""
    zones = _section(sheet).setdefault("zones", {})
    for zone in ZONES:
        zones.setdefault(zone, {"wounds": 0})
    return zones


def _items(sheet: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return (sheet.get("body") or {}).get(kind) or []


def _left(row: dict[str, int]) -> int:
    return row["boxes"] - row["damage"]


def _find_item(sheet: dict[str, Any], name: str) -> dict[str, Any] | None:
    for item in _items(sheet, "armor") + _items(sheet, "cyberware"):
        if item["name"].lower() == name.lower():
            return item
    return None


def _flesh_event(zone: str, wounds: int) -> str:
    effect = "dead" if wounds == FLESH_BOXES and zone in FATAL else EFFECTS[wounds]
    return f"{zone}: wound {wounds} of {FLESH_BOXES}, {effect}"


def hit(sheet: dict[str, Any], zone: str, wounds: int, rng=random) -> list[str]:
    """Deal wounds to a zone: DR first, then armor from the outside in, then a random
    empty box of flesh or chrome. Returns what happened, one line each."""
    zone = zone_key(zone)
    events = []
    covering = [item for item in _items(sheet, "armor") if zone in item["zones"] and _left(item["zones"][zone])]

    reduced = min(wounds, sum(item.get("dr", 0) for item in covering))
    if reduced:
        events.append(f"DR stopped {reduced} wound{'s' if reduced > 1 else ''}")
    wounds -= reduced

    part = body(sheet)[zone]
    for _ in range(wounds):
        layer = next((item for item in covering if _left(item["zones"][zone])), None)
        if layer:
            row = layer["zones"][zone]
            row["damage"] += 1
            events.append(f"{layer['name']} absorbed a wound on the {zone}, " + (
                f"{_left(row)} left there" if _left(row) else
                "its last there: it protects nothing there until it is repaired"))
            continue

        if part["wounds"] >= FLESH_BOXES:
            events.append(f"{zone} is already destroyed")
            break

        chrome = [item for item in _items(sheet, "cyberware")
                  if item["zone"] == zone and _left(item)]
        boxes = [None] * (FLESH_BOXES - part["wounds"]) + \
                [item for item in chrome for _ in range(_left(item))]
        target = rng.choice(boxes)
        if target is None:
            part["wounds"] += 1
            part.pop("care", None)                 # wounded again: the care is undone
            events.append(_flesh_event(zone, part["wounds"]))
        else:
            target["damage"] += 1
            stopped = ", stopped working" if not _left(target) else ""
            events.append(f"{target['name']} took the wound, {_left(target)} left{stopped}")
    return events


def fought(sheet: dict[str, Any], zone: str, wounds: int) -> None:
    """What a fight leaves on an enemy with a name, who is only a number of wounds in it: a
    limb is disabled by the first one, so it is critical; elsewhere they count as they are,
    short of the fourth, since a death is recorded by itself (gm-npc.sh kill)."""
    part = body(sheet)[zone]
    now = CRITICAL if zone in LIMBS else min(CRITICAL, part["wounds"] + wounds)
    part["wounds"] = max(now, part["wounds"])          # a limb lost long ago stays lost
    part.pop("care", None)


def critical(sheet: dict[str, Any]) -> list[str]:
    """The zones that are nearly unusable, and could be healed or replaced."""
    zones = (sheet.get("body") or {}).get("zones") or {}
    return [zone for zone in ZONES if (zones.get(zone) or {}).get("wounds") == CRITICAL]


def chrome_boxes(sheet: dict[str, Any]) -> int:
    """How many wounds their chrome can still take."""
    return sum(_left(item) for item in _items(sheet, "cyberware"))


def heal(sheet: dict[str, Any], zone: str, wounds: int) -> list[str]:
    zone = zone_key(zone)
    part = body(sheet)[zone]
    if part["wounds"] >= FLESH_BOXES:
        raise BodyError(f"The {zone} is destroyed and never heals. It needs a replacement.")
    part["wounds"] = max(0, part["wounds"] - wounds)
    if not part["wounds"]:
        part.pop("care", None)
    return [f"{zone}: {part['wounds']} wound{'s' if part['wounds'] != 1 else ''} left"]


def treat(sheet: dict[str, Any], zones: list[str], doctor: bool = False,
          supply: str = "", kits=()) -> list[str]:
    """Care after a successful Medicine contest (the GM rolls it first: one contest for
    all the zones, against the worst wound's difficulty, −1 for each further zone):
    first aid, or with `doctor` a doctor's treatment, which includes it. A critical
    wound heals only after a doctor's treatment or first aid with `supply`, a medpack
    or the like, which is used up: theirs, or that of someone who is there (`kits`:
    their sheets). The care lasts until
    the zone has healed or is wounded again. Returns the lines, the last one the time
    to pass."""
    keys = list(dict.fromkeys(zone_key(z) for z in zones))
    if not keys:
        raise BodyError("Name the zones treated, e.g. treat left_arm chest.")
    parts = body(sheet)
    for zone in keys:
        wounds = parts[zone]["wounds"]
        if not wounds:
            raise BodyError(f"The {zone} has no wound to treat.")
        if wounds >= FLESH_BOXES:
            raise BodyError(f"The {zone} is destroyed: no treatment heals it, it needs a "
                            f"replacement.")
    critical = [z for z in keys if parts[z]["wounds"] == 3]
    if critical and not doctor and not supply:
        raise BodyError(f"A critical wound ({', '.join(critical)}) heals only after a doctor's "
                        f"treatment (--doctor) or first aid with a medpack or the like "
                        f"(--with \"<item>\", used up).")
    events = []
    if supply:
        events.append(f"{_use_up([sheet, *kits], supply)} used up")
    care = [FIRST_AID] + ([DOCTOR] if doctor else []) + ([SUPPLIED] if supply else [])
    for zone in keys:
        have = parts[zone].get("care") or []
        parts[zone]["care"] = [c for c in (FIRST_AID, DOCTOR, SUPPLIED) if c in have or c in care]
        events.append(f"{zone}: {', '.join(parts[zone]['care'])} "
                      f"({EFFECTS[parts[zone]['wounds']].split(',')[0]})")
    minutes = min(TREAT_MAX, sum(TREAT_MINUTES[parts[z]["wounds"]] for z in keys))
    events.append(f"It takes {minutes} minutes: bash tools/gm-time.sh advance {minutes}m")
    return events


def _use_up(sheets: list[dict[str, Any]], name: str) -> str:
    """Remove one item of that name from the gear or inventory of the first who has one."""
    for sheet in sheets:
        items = sheet.get("items") or {}
        for where in ("gear", "inventory"):
            row = items.get(where) or []
            for i, item in enumerate(row):
                label = item.get("name") if isinstance(item, dict) else str(item)
                if str(label).lower() == name.strip().lower():
                    del row[i]
                    return str(label)
    raise BodyError(f"Nobody here has a '{name}' (if someone does, first: gm-player.sh item add gear "
                    f"\"{name}\", or gm-npc.sh item \"<npc>\" add gear \"{name}\").")


def _carried_armor(sheet: dict[str, Any], name: str) -> tuple[str, dict[str, Any]] | None:
    """(gear or inventory, the thing) of armor they carry and don't wear."""
    return next(((place, thing) for place in sheet_mod.ITEM_PLACES for thing in (sheet.get("items") or {}).get(place) or []
                 if isinstance(thing, dict) and "armor" in thing and thing["name"].lower() == name.strip().lower()), None)


def repair(sheet: dict[str, Any], name: str) -> list[str]:
    """Restore every box of a piece of armor, worn or carried, or of cyberware."""
    item = _find_item(sheet, name)
    if item is None and (carried := _carried_armor(sheet, name)):
        item = {**carried[1]["armor"], "name": carried[1]["name"]}       # the same boxes, not copies of them
    if item is None:
        raise BodyError(f"No armor or cyberware called '{name}'.")
    for row in item["zones"].values() if "zones" in item else [item]:
        row["damage"] = 0
    return [f"{item['name']} repaired"]


def note(sheet: dict[str, Any], zone: str, text: str) -> list[str]:
    """The story of a zone's wounds, e.g. "lost at the elbow". Empty text clears it."""
    zone = zone_key(zone)
    part = body(sheet)[zone]
    if text:
        part["note"] = text
    else:
        part.pop("note", None)
    return [f"{zone}: note {'set' if text else 'cleared'}"]


def _whole_number(text: str, smallest: int) -> int:
    try:
        number = int(text)
    except ValueError:
        raise BodyError(f"Expected a whole number, got '{text}'.") from None
    if number < smallest:
        raise BodyError(f"Expected {smallest} or more, got {number}.")
    return number


def take_off(sheet: dict[str, Any], name: str) -> dict[str, Any] | None:
    """Armor comes off, and is a thing with its boxes as they are; None if they wear none of that name."""
    worn = next((item for item in _items(sheet, "armor") if item["name"].lower() == name.strip().lower()), None)
    if worn is None:
        return None
    _section(sheet)["armor"].remove(worn)
    return {**{k: worn[k] for k in ("name", "note") if worn.get(k)}, "armor": {"dr": worn.get("dr", 0), "zones": worn["zones"]}}


def put_on(sheet: dict[str, Any], thing: dict[str, Any]) -> None:
    """Armor that was a thing is worn again, on the outside, with its boxes as they were."""
    if _find_item(sheet, thing["name"]):
        raise BodyError(f"'{thing['name']}' is already on the sheet.")
    _section(sheet).setdefault("armor", []).insert(0, {**{k: thing[k] for k in ("name", "note") if thing.get(k)}, **thing["armor"]})


def wear(sheet: dict[str, Any], name: str) -> list[str]:
    """They put on armor that they carry."""
    carried = _carried_armor(sheet, name)
    if carried is None:
        raise BodyError(f"They carry no armor called '{name}'. New armor takes its zones: chest:3 left_arm:2.")
    place, thing = carried
    put_on(sheet, thing)
    sheet["items"][place].remove(thing)
    return [f"{thing['name']} worn on the {', '.join(thing['armor']['zones'])}"]


def add_armor(sheet: dict[str, Any], name: str, zones: list[str], dr: int = 0) -> list[str]:
    """Wear armor. `zones` are ZONE:BOXES pairs. New armor goes on the outside."""
    if _find_item(sheet, name):
        raise BodyError(f"'{name}' is already on the sheet. Remove it first, or pick another name.")
    rows = {}
    for pair in zones:
        zone, _, boxes = pair.rpartition(":")
        if not zone:
            raise BodyError(f"Expected ZONE:BOXES, got '{pair}'.")
        rows[zone_key(zone)] = {"boxes": _whole_number(boxes, 1), "damage": 0}
    item = {"name": name, "dr": dr, "zones": rows}
    _section(sheet).setdefault("armor", []).insert(0, item)
    return [f"{name} worn on the {', '.join(rows)}"]


def add_cyberware(sheet: dict[str, Any], name: str, zone: str, boxes: int,
                  effect: str = "", replaces: bool = False) -> list[str]:
    """New chrome in a zone. One that `replaces` a limb takes its wounds away with it, and what
    was built into it."""
    zone = zone_key(zone)
    if _find_item(sheet, name):
        raise BodyError(f"'{name}' is already on the sheet. Remove it first, or pick another name.")
    if replaces and zone not in LIMBS:
        raise BodyError(f"Chrome replaces a limb ({', '.join(LIMBS)}), not the {zone}: leave out --replaces.")
    items = _section(sheet).setdefault("cyberware", [])
    gone = [item for item in items if replaces and item["zone"] == zone]
    if replaces:
        body(sheet)[zone] = {"wounds": 0}
        items[:] = [item for item in items if item not in gone]
    items.append({"name": name, "zone": zone, "boxes": boxes, "damage": 0, "effect": effect})
    return [f"{name} {'replaces' if replaces else 'installed in'} the {zone}",
            *(f"{item['name']} went with the old one" for item in gone)]


def remove(sheet: dict[str, Any], name: str) -> list[str]:
    """Armor is taken off, and carried; cyberware is taken out, and gone."""
    if thing := take_off(sheet, name):
        sheet_mod.add_item(sheet, "inventory", thing)
        return [f"{thing['name']} taken off, and in the inventory"]
    item = _find_item(sheet, name)
    if item is None:
        raise BodyError(f"No armor or cyberware called '{name}'.")
    _section(sheet)["cyberware"].remove(item)
    return [f"{item['name']} removed"]


# --- The picture ---

LABELS = {"head": "head", "chest": "chest", "groin": "groin", "left_arm": "l.arm",
          "right_arm": "r.arm", "left_leg": "l.leg", "right_leg": "r.leg"}


def _boxes(filled: int, size: int, full: str, empty: str) -> str:
    return full * filled + empty * (size - filled)


def cell(sheet: dict[str, Any], zone: str) -> str:
    """One zone: armor bars, three wound circles (or a cross), chrome diamonds.
    A filled symbol always means hit."""
    parts = [LABELS[zone]]
    armor = "".join(_boxes(item["zones"][zone]["damage"], item["zones"][zone]["boxes"], "▮", "▯")
                    for item in _items(sheet, "armor") if zone in item["zones"])
    if armor:
        parts.append(armor)
    wounds = body(sheet)[zone]["wounds"]
    parts.append("✖" if wounds >= FLESH_BOXES else _boxes(wounds, FLESH_BOXES - 1, "●", "○"))
    chrome = "".join(_boxes(item["damage"], item["boxes"], "◆", "◇")
                     for item in _items(sheet, "cyberware") if item["zone"] == zone)
    if chrome:
        parts.append(chrome)
    return " ".join(parts)


def picture(sheet: dict[str, Any]) -> str:
    """Three lines, stacked roughly like a body."""
    rows = [("left_arm", "chest", "right_arm"), ("left_leg", "groin", "right_leg")]
    cells = [[cell(sheet, zone) for zone in row] for row in rows]
    left = max(len(row[0]) for row in cells)
    middle = max(len(row[1]) for row in cells)
    lines = [" " * (left + 3) + cell(sheet, "head")]
    lines += [f"{a:<{left}}   {b:<{middle}}   {c}".rstrip() for a, b, c in cells]
    return "\n".join(lines)


def details(sheet: dict[str, Any]) -> list[str]:
    """Everything the picture leaves out: notes, and what each item is."""
    lines = [f"{zone}: {part['note']}" for zone, part in body(sheet).items() if part.get("note")]
    lines += [f"{zone}: {', '.join(part['care'])}" for zone, part in body(sheet).items()
              if part.get("care")]
    for item in _items(sheet, "armor"):
        lines.append(f"armor: {item['name']} ({sheet_mod.armor_words(item)})" + (f", {item['note']}" if item.get("note") else ""))
    for item in _items(sheet, "cyberware"):
        state = "working" if _left(item) else "broken"
        effect = f", {item['effect']}" if item.get("effect") else ""
        lines.append(f"cyberware: {item['name']} ({item['zone']}, {_left(item)}/{item['boxes']}, "
                     f"{state}{effect})")
    return lines


def summary(sheet: dict[str, Any]) -> str:
    """One line for the scene context: wounded zones and broken chrome, or "unhurt"."""
    short = {1: "bruised", 2: "injured", 3: "critical", 4: "destroyed"}
    parts = []
    for zone in ZONES:
        wounds = ((sheet.get("body") or {}).get("zones") or {}).get(zone, {}).get("wounds", 0)
        if wounds:
            parts.append(f"{LABELS[zone]} {short[wounds]}")
    parts += [f"{item['name']} broken" for item in _items(sheet, "cyberware") if not _left(item)]
    return ", ".join(parts) or "unhurt"


def show(sheet: dict[str, Any]) -> str:
    return "\n".join([picture(sheet), *details(sheet)])


def hurt(sheet: dict[str, Any]) -> str:
    """The wounded zones and broken chrome in one line, '' for someone unhurt."""
    line = summary(sheet)
    return "" if line == "unhurt" else line


def on_record(sheet: dict[str, Any]) -> list[str]:
    """What stands on someone's sheet of their body, a line each: wounds, care, armor, chrome.
    Nothing for someone whose body never mattered yet."""
    if not any((sheet.get("body") or {}).get(part) for part in ("zones", "armor", "cyberware")):
        return []
    own = {"body": copy.deepcopy(sheet["body"])}
    return [*([f"hurt: {hurt(own)}"] if hurt(own) else []), *details(own)]


def take_over(sheet: dict[str, Any], former: dict[str, Any]) -> None:
    """Someone becomes the player's character: the body stays theirs, wounds and care, armor and
    chrome, but for a piece the interview gave anew by the same name."""
    was = copy.deepcopy(former.get("body") or {})
    body(sheet).update(was.get("zones") or {})
    for kind in ("armor", "cyberware"):
        row = _section(sheet).setdefault(kind, [])
        given = {item["name"].lower() for item in row}
        row += [item for item in was.get(kind) or [] if item["name"].lower() not in given]


# --- Whose body ---

class Bodies:
    """The sheets a command may change: the character's and everyone else's."""

    def __init__(self, json_ops):
        self.ops = json_ops
        self.character = json_ops.load_json("character.json") or {}
        self.npcs = json_ops.load_json("npcs.json") or {}
        self.before = copy.deepcopy((self.character, self.npcs))

    def find(self, name: str, change: bool = True) -> tuple[str, dict[str, Any]]:
        """(who, their sheet) by name, the character without one. To `change` it, they are alive
        and no enemy in the fight that is on. Raises BodyError."""
        import sheet as sheet_mod
        from entity_manager import is_dead
        from world_ids import WorldIds
        cid, error = WorldIds(self.ops).resolve_as(name, ("player", "npc")) if name else ("player", "")
        if error:
            raise BodyError(error)
        if cid == "player":
            if not self.character:
                raise BodyError("No character yet.")
            return sheet_mod.name(self.character) or "The character", self.character
        who = cid.partition(":")[2]
        if change and is_dead(self.npcs[who]):
            raise BodyError(f"{who} is dead.")
        if change and (line := self._enemy(who)):
            raise BodyError(f"{who} is an enemy in this fight, a number of wounds: "
                            f"bash tools/gm-combat.sh wound \"{line}\" <zone> <N>.")
        return who, self.npcs[who]

    def _enemy(self, who: str) -> str:
        """The line of the fight that is this person, or ''."""
        lines = (self.ops.load_json("combat_state.json") or {}).get("combatants") or []
        return next((line["name"] for line in lines if line.get("npc") == who), "")

    def kits(self) -> list[dict[str, Any]]:
        """The sheets of those whose medpack may be used: the character, and whoever is there."""
        from entity_manager import npcs_present
        overview = self.ops.load_json("campaign-overview.json") or {}
        where = (overview.get("player_position") or {}).get("current_location", "")
        return [self.character, *npcs_present(self.npcs, where, overview.get("scene")).values()]

    def save(self) -> None:
        for name, now, was in zip(("character.json", "npcs.json"), (self.character, self.npcs), self.before, strict=True):
            if now != was:
                self.ops.save_json(name, now)


def _death(who: str, sheet: dict[str, Any], character: bool) -> list[str]:
    """The [DO] line for a fourth wound in head, chest or groin."""
    if not any(body(sheet)[zone]["wounds"] >= FLESH_BOXES for zone in FATAL):
        return []
    return [f"[DO] {who} is dead, before you narrate it: bash tools/" + (
        "gm-player.sh kill --cause \"<how>\", then load gm-death" if character else
        f"gm-npc.sh kill \"{who}\" --cause \"<how>\"")]


# --- The command line ---

def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-body.sh", "wounds, armor and cyberware, each a row of boxes: the character's, or anyone's "
        "who is hurt on their side.", run=_cmd_body,
        notes=f"Zones: {', '.join(ZONES)}.\n"
              "Wounds in a zone: 1 bruised, 2 injured, 3 nearly unusable, 4 destroyed. They heal by "
              "themselves as game time passes, faster with care (treat).")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("show", help="the whole body")
    p = sub.add_parser("hit", help="a hit lands: the armor takes it first, then flesh or chrome")
    p.add_argument("zone", help="where it lands")
    p.add_argument("wounds", nargs="?", default="1", help="how many wounds it deals (1)")
    p = sub.add_parser("heal", help="wounds go at once, healed by something else than time")
    p.add_argument("zone", help="where")
    p.add_argument("wounds", nargs="?", default="1", help="how many (1)")
    p = sub.add_parser("treat", help="care, after a successful Medicine contest: the zone heals faster",
                       description="First aid, or a doctor's treatment, after a successful Medicine "
                                   "contest. It makes the zone heal faster until it is whole or "
                                   "wounded again.")
    p.add_argument("zones", nargs="+", metavar="zone", help="the zones treated in this session")
    p.add_argument("--doctor", action="store_true", help="a doctor's treatment (their profession)")
    p.add_argument("--with", dest="supply", metavar="what", default="", help="a medpack or the like, used up")
    p = sub.add_parser("note", help="the story of a zone's wounds, in words")
    p.add_argument("zone", help="where")
    p.add_argument("text", help='what one sees of it ("" clears it)')
    p = sub.add_parser("armor", help="put on armor, on the outside of what is worn")
    p.add_argument("name", help="what it is")
    p.add_argument("zones", nargs="*", metavar="<zone>:<boxes>...", help="new armor: each zone it covers, and its boxes "
                                                                  "there (chest:3 left_arm:2); left out for a piece they carry")
    p.add_argument("--dr", metavar="N", default="0", help="wounds it takes off every hit where it has boxes left")
    p = sub.add_parser("cyberware", help="new chrome in a zone, with boxes of its own")
    p.add_argument("name", help="what it is")
    p.add_argument("zone", help="where it is built in")
    p.add_argument("boxes", help="how many wounds stop it working")
    p.add_argument("--effect", metavar="text", default="", help="what it does")
    p.add_argument("--replaces", action="store_true",
                   help="it takes the limb's place: the wounds there are gone, and so is what was built into it")
    p = sub.add_parser("repair", help="a piece is whole again, after a Tech roll or a professional's work (gm-combat)")
    p.add_argument("name", help="which")
    p = sub.add_parser("remove", help="armor taken off, and carried; or cyberware taken out")
    p.add_argument("name", help="which")
    for p in dict.fromkeys(sub.choices.values()):
        p.add_argument("--of", metavar="whose", default="", help="whose body, if not the character's: a "
                                                               "companion's, a friend's")
    return parser


def run(args: argparse.Namespace, rng=random) -> str:
    """Load the sheet, make the change, save, and return what to print."""
    campaign_dir = CampaignManager().get_active_campaign_dir()
    if campaign_dir is None:
        raise BodyError("No active campaign.")
    bodies = Bodies(JsonOperations(str(campaign_dir)))
    who, sheet = bodies.find(args.of, change=args.action != "show")
    if args.action == "show":
        return "\n".join([*([who] if args.of else []), show(sheet)])
    actions = {
        "hit": lambda: hit(sheet, args.zone, _whole_number(args.wounds, 1), rng),
        "heal": lambda: heal(sheet, args.zone, _whole_number(args.wounds, 1)),
        "treat": lambda: treat(sheet, args.zones, args.doctor, args.supply, bodies.kits()),
        "note": lambda: note(sheet, args.zone, args.text),
        "armor": lambda: add_armor(sheet, args.name, args.zones, _whole_number(args.dr, 0)) if args.zones else wear(sheet, args.name),
        "cyberware": lambda: add_cyberware(sheet, args.name, args.zone,
                                           _whole_number(args.boxes, 1), args.effect, args.replaces),
        "repair": lambda: repair(sheet, args.name),
        "remove": lambda: remove(sheet, args.name),
    }
    first, *more = actions[args.action]()
    bodies.save()
    done = [f"[SUCCESS] {who}: {first}", *(f"  {event}" for event in more)]
    if args.action == "hit":
        done += _death(who, sheet, sheet is bodies.character)
    return "\n".join([*done, "", picture(sheet)])


def _cmd_body(args) -> None:
    print(run(args))
