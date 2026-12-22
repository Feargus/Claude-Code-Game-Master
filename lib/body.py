#!/usr/bin/env python3
"""
Wounds, armor and cyberware on the player's sheet: its body section (sheet.py).

Everything that can break is a row of boxes. A wound fills a box; a full row stops
working. The sheet stores how many boxes are filled.

- body:      one row of 4 per zone. 1 bruise, 2 injured, 3 critical (nearly unusable),
             4 destroyed. A zone heals by itself as time passes (body_time.py), faster
             with care: first aid and a doctor's treatment (`treat`), which last until
             it has healed or is wounded again.
- armor:     items with boxes per zone. Each box absorbs one wound and is used up.
             Layers are listed outermost first, and the outermost absorbs first.
- cyberware: items in a zone, with boxes of their own. A wound that gets past the
             armor lands at random in any empty box of the zone, flesh or chrome.
             Chrome boxes only decide whether the chrome works, never the flesh effects.

The GM says where a hit lands and how many wounds it deals; this script does the counting.
"""

import argparse
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from campaign_manager import CampaignManager
from json_ops import JsonOperations

ZONES = ("head", "chest", "groin", "left_arm", "right_arm", "left_leg", "right_leg")
FATAL = ("head", "chest", "groin")
FLESH_BOXES = 4
EFFECTS = {1: "bruise, no effect", 2: "injured", 3: "critical, nearly unusable", 4: "destroyed"}
FIRST_AID, DOCTOR, SUPPLIED = "first aid", "doctor", "supplied"   # a zone's care
TREAT_MINUTES = {1: 5, 2: 15, 3: 30}       # per zone, by its wound; one session at most
TREAT_MAX = 60


class BodyError(Exception):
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
    covering = [item for item in _items(sheet, "armor") if zone in item["zones"]]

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
            events.append(f"{layer['name']} absorbed a wound on the {zone}, {_left(row)} left there")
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
          supply: str = "") -> list[str]:
    """Care after a successful Medicine contest (the GM rolls it first: one contest for
    all the zones, against the worst wound's difficulty, −1 for each further zone):
    first aid, or with `doctor` a doctor's treatment, which includes it. A critical
    wound heals only after a doctor's treatment or first aid with `supply`, a medpack
    or the like from the character's items, which is used up. The care lasts until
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
        events.append(f"{_use_up(sheet, supply)} used up")
    care = [FIRST_AID] + ([DOCTOR] if doctor else []) + ([SUPPLIED] if supply else [])
    for zone in keys:
        have = parts[zone].get("care") or []
        parts[zone]["care"] = [c for c in (FIRST_AID, DOCTOR, SUPPLIED) if c in have or c in care]
        events.append(f"{zone}: {', '.join(parts[zone]['care'])} "
                      f"({EFFECTS[parts[zone]['wounds']].split(',')[0]})")
    minutes = min(TREAT_MAX, sum(TREAT_MINUTES[parts[z]["wounds"]] for z in keys))
    events.append(f"It takes {minutes} minutes: bash tools/gm-time.sh advance {minutes}m")
    return events


def _use_up(sheet: dict[str, Any], name: str) -> str:
    """Remove one item of that name from the character's gear or inventory."""
    items = sheet.get("items") or {}
    for where in ("gear", "inventory"):
        row = items.get(where) or []
        for i, item in enumerate(row):
            label = item.get("name") if isinstance(item, dict) else str(item)
            if str(label).lower() == name.strip().lower():
                del row[i]
                return str(label)
    raise BodyError(f"The character has no '{name}' (gm-player.sh item add gear \"{name}\" first, "
                    f"if they have one).")


def repair(sheet: dict[str, Any], name: str) -> list[str]:
    """Restore every box of a piece of armor or cyberware."""
    item = _find_item(sheet, name)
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
                  effect: str = "") -> list[str]:
    if _find_item(sheet, name):
        raise BodyError(f"'{name}' is already on the sheet. Remove it first, or pick another name.")
    item = {"name": name, "zone": zone_key(zone), "boxes": boxes, "damage": 0, "effect": effect}
    _section(sheet).setdefault("cyberware", []).append(item)
    return [f"{name} installed in the {item['zone']}"]


def remove(sheet: dict[str, Any], name: str) -> list[str]:
    item = _find_item(sheet, name)
    if item is None:
        raise BodyError(f"No armor or cyberware called '{name}'.")
    section = "armor" if "zones" in item else "cyberware"
    _section(sheet)[section].remove(item)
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
        rows = ", ".join(f"{zone} {_left(row)}/{row['boxes']}" for zone, row in item["zones"].items())
        dr = f", DR {item['dr']}" if item.get("dr") else ""
        lines.append(f"armor: {item['name']} ({rows}{dr})")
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


# --- The command line ---

def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-body.sh", "the character's wounds, armor and cyberware, each a row of boxes.",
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
    p.add_argument("--with", dest="supply", metavar="item", default="", help="a medpack or the like, used up")
    p = sub.add_parser("note", help="the story of a zone's wounds, in words")
    p.add_argument("zone", help="where")
    p.add_argument("text", help='what one sees of it ("" clears it)')
    p = sub.add_parser("armor", help="put on armor, on the outside of what is worn")
    p.add_argument("name", help="what it is")
    p.add_argument("zones", nargs="+", metavar="<zone>:<boxes>...", help="each zone it covers, and its boxes "
                                                                  "there: chest:3 left_arm:2")
    p.add_argument("--dr", metavar="N", default="0", help="wounds it takes off every hit before its boxes")
    p = sub.add_parser("cyberware", help="new chrome in a zone, with boxes of its own")
    p.add_argument("name", help="what it is")
    p.add_argument("zone", help="where it is built in")
    p.add_argument("boxes", help="how many wounds stop it working")
    p.add_argument("--effect", metavar="text", default="", help="what it does")
    p = sub.add_parser("repair", help="armor or cyberware is whole again")
    p.add_argument("name", help="which")
    p = sub.add_parser("remove", help="armor taken off, or cyberware taken out")
    p.add_argument("name", help="which")
    return parser


def run(args: argparse.Namespace, rng=random) -> str:
    """Load the sheet, make the change, save, and return what to print."""
    campaign_dir = CampaignManager().get_active_campaign_dir()
    if campaign_dir is None:
        raise BodyError("No active campaign.")
    ops = JsonOperations(str(campaign_dir))
    sheet = ops.load_json("character.json")
    if not sheet:
        raise BodyError("No character yet.")

    if args.action == "show":
        return show(sheet)
    actions = {
        "hit": lambda: hit(sheet, args.zone, _whole_number(args.wounds, 1), rng),
        "heal": lambda: heal(sheet, args.zone, _whole_number(args.wounds, 1)),
        "treat": lambda: treat(sheet, args.zones, args.doctor, args.supply),
        "note": lambda: note(sheet, args.zone, args.text),
        "armor": lambda: add_armor(sheet, args.name, args.zones, _whole_number(args.dr, 0)),
        "cyberware": lambda: add_cyberware(sheet, args.name, args.zone,
                                           _whole_number(args.boxes, 1), args.effect),
        "repair": lambda: repair(sheet, args.name),
        "remove": lambda: remove(sheet, args.name),
    }
    events = actions[args.action]()

    ops.save_json("character.json", sheet)
    return "\n".join([*events, "", picture(sheet)])


def main() -> int:
    args = build_parser().parse_args()
    try:
        print(run(args))
    except BodyError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
