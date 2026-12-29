"""Items changing hands (gm-item.sh give): from the character, an NPC or a place to
another. An item moves whole, its note and all, so it exists once.

Its name is short and stays (sheet.item_name); its note says everything else: what it
does, its state, where it came from, what it is for.

Where it lands is decided at the hand-over, not carried over: a person gets it in
their inventory (in bags and packs, hidden), unless `into` says gear (worn or
within reach, seen) or `concealed` (on them, hidden: gear, concealed). A place
keeps it in sight unless `concealed` (hidden there). `where` says where exactly, in
the place ("behind the mirror") or on the person ("in the back pocket"), until it
goes to somebody else. A weapon's numbers (sheet.WEAPON) go with it, as its note does.

Armor that somebody wears is handed over in the same way: it comes off their body and is a thing,
with its boxes as they are (body.take_off). When the character gets it, they put it on again,
unless `into` or `concealed` says that they only carry it; anybody else carries it.

A place holds only what the story left, hid, dropped or stashed there (`items` in
locations.json), never all that is there: its card lists them (cards.py). Who
knows it is there is a fact, as for a hidden item on a person.
"""

from typing import Any

import body
import sheet as sheet_mod

FILES = {"player": "character.json", "npc": "npcs.json", "location": "locations.json"}


class ItemError(ValueError):
    """The hand-over can't be made. Nothing was changed."""


def _resolve(json_ops, who: str) -> tuple[str, str]:
    """(kind, key) for the character, an NPC or a place, by name, alias or id."""
    from world_ids import WorldIds
    cid, error = WorldIds(json_ops).resolve_as(who, ("player", "npc", "location"))
    if error:
        raise ItemError(f"{error} An item goes from or to the player, an NPC or a place "
                        f"('here' for the current one).")
    kind, _, key = cid.partition(":")
    return kind, key


def _label(stores: dict, kind: str, key: str) -> str:
    if kind == "player":
        return sheet_mod.name(stores["player"]) or "the character"
    return key


def place_items(place: dict[str, Any]) -> list[dict[str, Any]]:
    return [sheet_mod.item(i) for i in place.get("items") or []]


def _take_from_place(place: dict[str, Any], key: str, name: str) -> dict[str, Any]:
    """Remove the first item whose name matches (exactly, then as part of the name)."""
    wanted = str(name).strip().lower()
    stored = place.get("items") or []
    for exact in (True, False):
        for index, value in enumerate(stored):
            low = sheet_mod.item(value)["name"].lower()
            if (low == wanted) if exact else (wanted in low):
                return sheet_mod.item(stored.pop(index))
    left = [i["name"] for i in place_items(place)]
    raise ItemError(f"No item '{name}' at {key}. Left there: {', '.join(left) or 'nothing'}.")


def _sheet(stores: dict, kind: str, key: str) -> dict[str, Any]:
    return stores["player"] if kind == "player" else stores[kind][key]


def _check(into, concealed) -> None:
    if into is not None and into not in sheet_mod.ITEM_PLACES:
        raise ItemError(f"--into gear or inventory, not '{into}'.")
    if into == "inventory" and concealed:
        raise ItemError("The inventory is hidden anyway: --concealed is for gear, on them "
                        "but hidden.")


def _stores(json_ops, src, dst) -> dict:
    """The files the two holders are in, loaded; ItemError if one isn't there."""
    stores = {kind: json_ops.load_json(FILES[kind]) or {} for kind in {src[0], dst[0]}}
    for kind, key in (src, dst):
        if kind == "player" and not stores["player"]:
            raise ItemError("No character yet.")
        if kind != "player" and key not in stores[kind]:
            raise ItemError(f"No {kind} '{key}'.")
    return stores


def _take(stores, src, name: str) -> dict[str, Any]:
    if src[0] == "location":
        return _take_from_place(stores["location"][src[1]], src[1], name)
    sheet = _sheet(stores, *src)
    if worn := body.take_off(sheet, name):
        return worn
    try:
        entry = sheet_mod.remove_item(sheet, name)
    except sheet_mod.SheetError as error:
        armor = [piece["name"] for piece in (sheet.get("body") or {}).get("armor") or []]
        if part := next((piece for piece in armor if str(name).strip().lower() in piece.lower()), ""):
            return body.take_off(sheet, part) or {}
        raise sheet_mod.SheetError(f"{error}" + (f" Worn: {', '.join(armor)}." if armor else "")) from error
    entry.pop("place", None)
    return entry


def _put(stores, dst, moved: dict[str, Any], into, concealed: bool, where) -> str:
    """Put the item with `dst`; returns where it went, for the line."""
    if "armor" in moved and dst[0] == "player" and into is None and not concealed:
        body.put_on(stores["player"], moved)
        return f"{_label(stores, *dst)}, who wears it"
    entry = {**sheet_mod.keeps(moved), **({"concealed": True} if concealed else {}), **({"where": where} if where else {})}
    if dst[0] == "location":
        stores["location"][dst[1]].setdefault("items", []).append(entry)
        return (f"{dst[1]} ({'hidden' if concealed else 'left'} there"
                + (f", {where})" if where else ")"))
    place = into or ("gear" if concealed else "inventory")
    sheet_mod.add_item(_sheet(stores, *dst), place, entry)
    how = ", ".join(x for x in ("concealed" if concealed else "", where) if x)
    return f"{_label(stores, *dst)}'s {place}" + (f" ({how})" if how else "")


def give(json_ops, name: str, source: str, target: str, into: str | None = None,
         concealed: bool = False, where: str | None = None) -> str:
    """Move an item from `source` to `target` (see the module docstring). Returns
    the [SUCCESS] line; raises ItemError and changes nothing on a refusal."""
    _check(into, concealed)
    src, dst = _resolve(json_ops, source), _resolve(json_ops, target)
    if src == dst:
        raise ItemError("An item is given to someone or somewhere else.")
    if dst[0] == "location" and into:
        raise ItemError("A place has no gear or inventory: --concealed hides it there.")
    stores = _stores(json_ops, src, dst)
    try:
        entry = _take(stores, src, name)
        landed = _put(stores, dst, entry, into, concealed, " ".join(str(where or "").split()))
    except (sheet_mod.SheetError, body.BodyError) as error:
        raise ItemError(str(error)) from error
    for kind, data in stores.items():
        json_ops.save_json(FILES[kind], data)
    return f"[SUCCESS] \"{entry['name']}\" from {_label(stores, *src)} to {landed}"


def add_to_place(json_ops, place: str, new: str, concealed: bool = False,
                 where: str = "", bonus: int | None = None, damage: int | None = None) -> str:
    """Put a new item ("<name>: <note>") in a place without a hand-over (the chip hidden
    behind the mirror before play began). Returns the [SUCCESS] line; raises ItemError."""
    kind, key = _resolve(json_ops, place)
    if kind != "location":
        raise ItemError(f"'{place}' is no place.")
    try:
        entry = sheet_mod.new_item(new, concealed, bonus, damage)
    except sheet_mod.SheetError as error:
        raise ItemError(str(error)) from error
    if where := " ".join(str(where or "").split()):
        entry["where"] = where
    locations = json_ops.load_json(FILES["location"]) or {}
    locations[key].setdefault("items", []).append(entry)
    json_ops.save_json(FILES["location"], locations)
    return (f"[SUCCESS] \"{entry['name']}\" is {'hidden' if concealed else 'left'} at {key}"
            + (f", {where}" if where else ""))


def remove_from_place(json_ops, place: str, name: str) -> str:
    """Take an item out of a place's list (gone, used up, recorded by mistake)."""
    kind, key = _resolve(json_ops, place)
    if kind != "location":
        raise ItemError(f"'{place}' is no place.")
    locations = json_ops.load_json(FILES["location"]) or {}
    entry = _take_from_place(locations[key], key, name)
    json_ops.save_json(FILES["location"], locations)
    return f"[SUCCESS] Removed \"{entry['name']}\" from {key}"


def _lists(json_ops) -> tuple[dict, list]:
    """Every list that holds items, loaded: (stores, [(kind, key, gear|inventory|'',
    the list)]): the character's, each NPC's, each place's."""
    stores = {kind: json_ops.load_json(name) or {} for kind, name in FILES.items()}
    lists = []
    for kind in ("player", "npc"):
        sheets = {"": stores["player"]} if kind == "player" else stores["npc"]
        for key, sheet in sheets.items():
            for place in sheet_mod.ITEM_PLACES:
                stored = sheet_mod.get(sheet, "items", place) if isinstance(sheet, dict) else None
                if stored:
                    lists.append((kind, key, place, stored))
    for key, place in stores["location"].items():
        if isinstance(place, dict) and place.get("items"):
            lists.append(("location", key, "", place["items"]))
    return stores, lists


def _where(stores, kind: str, key: str, place: str) -> str:
    return f"{_label(stores, kind, key)}'s {place}" if place else f"at {key}"


def _find(json_ops, name: str, holder: str | None):
    """The one item called `name` (exactly, then as part of the name) with the
    character, an NPC or at a place, or only with `holder` (player, an NPC, a
    place, here): (stores, kind, key, gear|inventory|'', the list, its index).
    ItemError when there is none, or more than one has one by that name."""
    only = _resolve(json_ops, holder) if holder else None
    stores, lists = _lists(json_ops)
    wanted = " ".join(str(name or "").split()).lower()
    found = []
    for exact in (True, False):
        found = [(kind, key, place, stored, index)
                 for kind, key, place, stored in lists if only in (None, (kind, key))
                 for index, value in enumerate(stored)
                 if ((low := sheet_mod.item(value)["name"].lower()) == wanted
                     if exact else wanted in low)]
        if found:
            break
    if not found:
        whose = "" if not only else (f" at {only[1]}" if only[0] == "location"
                                     else f" with {_label(stores, *only)}")
        raise ItemError(f"No item '{name}'{whose}: gm-player.sh item list, gm-npc.sh show "
                        f"\"<npc>\" or gm-location.sh show \"<place>\" lists them.")
    if len({(kind, key) for kind, key, *_ in found}) > 1:
        places = ", ".join(dict.fromkeys(_where(stores, kind, key, place)
                                         for kind, key, place, *_ in found))
        raise ItemError(f"More than one has an item called '{name}': {places}. Say whose: "
                        f"--of player, an NPC or a place.")
    return (stores, *found[0])


def _save(json_ops, stores, kind: str) -> None:
    json_ops.save_json(FILES[kind], stores[kind])


def rename(json_ops, name: str, new_name: str, holder: str | None = None) -> str:
    """Give an item another name where it is, when the story calls it something else:
    where it is, whether it is hidden and its note stay, and it is still the one item.
    (A change of its state is its note's: describe.) Found by name (_find); `holder`
    says whose, when more than one has one by that name. Returns the [SUCCESS] line;
    raises ItemError and changes nothing on a refusal."""
    try:
        new_name = sheet_mod.item_name(new_name)
    except sheet_mod.SheetError as error:
        raise ItemError(str(error)) from error
    stores, kind, key, place, stored, index = _find(json_ops, name, holder)
    entry = sheet_mod.item(stored[index])
    if entry["name"] == new_name:
        raise ItemError(f"It is called '{new_name}' already; nothing was changed.")
    stored[index] = dict(entry, name=new_name)
    _save(json_ops, stores, kind)
    return f"[SUCCESS] \"{entry['name']}\" is now \"{new_name}\" ({_where(stores, kind, key, place)})"


def describe(json_ops, name: str, note: str | None = None, holder: str | None = None,
             where: str | None = None, **numbers: int | None) -> str:
    """A new note for an item where it is (its state changed, more is known of it), where exactly it
    is now, in the place or on the person, or a weapon's `numbers` (bonus, damage). "" takes a text
    off. Found as rename finds it. Returns the [SUCCESS] line with what stood there; raises
    ItemError and changes nothing."""
    given: dict[str, Any] = {field: " ".join(value.split()) for field, value in (("note", note), ("where", where))
                             if value is not None}
    given |= {field: value for field, value in numbers.items() if value is not None}
    if not given:
        raise ItemError("A new note, --where it is now, or a weapon's --bonus or --damage.")
    stores, kind, key, place, stored, index = _find(json_ops, name, holder)
    entry = sheet_mod.item(stored[index])
    old = {field: entry.get(field) for field in given}
    new = sheet_mod.item({k: v for k, v in {**entry, **given}.items() if v != ""})
    if new == entry:
        raise ItemError("That stands there already; nothing was changed.")
    stored[index] = new
    _save(json_ops, stores, kind)

    def said(field, value) -> str:
        if field in sheet_mod.WEAPON:
            return f"no {field}" if value is None or (field, value) == ("bonus", 0) else f"{field} {value:+d}"
        return value or f"no {field}"
    changed = "; ".join(f"{said(field, value)} (was: {said(field, old[field])})" for field, value in given.items())
    return f"[SUCCESS] \"{entry['name']}\" ({_where(stores, kind, key, place)}): {changed}"


def card_lines(place: dict[str, Any], indent: str = "") -> list[str]:
    """A place's card: what was left there, then what is hidden there, each with its note
    and where in the place it lies."""
    def text(i):
        more = ", ".join(x for x in (sheet_mod.numbers(i), i.get("note")) if x)
        return i["name"] + (f" ({more})" if more else "") + (f", {i['where']}" if i.get("where") else "")
    listed = place_items(place)
    seen = [text(i) for i in listed if not i.get("concealed")]
    hidden = [text(i) for i in listed if i.get("concealed")]
    lines = []
    if seen:
        lines.append(f"{indent}Left here: {'; '.join(seen)}")
    if hidden:
        lines.append(f"{indent}Hidden here, found only by looking: {'; '.join(hidden)}")
    return lines


def build_parser():
    from campaign_manager import active_files
    from cli_output import Parser
    parser = Parser("gm-item.sh", "items that change hands, or change.", manager=active_files,
                    notes="An item exists once: it moves whole. Its name is short and stays; what it does, its "
                          "state and where it came from are its note. What the character buys, finds or uses "
                          "up: gm-player.sh item. What the story leaves at a place: gm-location.sh item.")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("give", run=_cmd_give, help="an item moves from one to another, armor that is worn too", description=(
        "An item moves from one to another. Armor that somebody wears comes off with it and keeps its boxes as they are; the "
        "character puts it on again when they get it, unless you say --into."))
    p.add_argument("item", help="its name")
    p.add_argument("source", metavar="from", help="player, an NPC, a place, or here (the current place)")
    p.add_argument("target", metavar="to", help="the same")
    p.add_argument("--into", choices=sheet_mod.ITEM_PLACES,
                   help="where a person keeps it (inventory)")
    p.add_argument("--concealed", action="store_true",
                   help="on a person: on them but hidden, as gear; at a place: hidden there")
    p.add_argument("--where", metavar="text", help='where exactly ("behind the mirror", "in the back pocket")')
    p = sub.add_parser("rename", run=_cmd_rename, help="the story calls it something else; its state is its note's (describe)")
    p.add_argument("item", help="its name")
    p.add_argument("new_name", help="its new name")
    p.add_argument("--of", dest="holder", metavar="whose",
                   help="player, an NPC, a place or here, when more than one has an item by that name")
    p = sub.add_parser("describe", run=_cmd_describe, help="an item changed, or more is known of it: its note, a weapon's numbers")
    p.add_argument("item", help="its name")
    p.add_argument("note", nargs="?",
                   help='the whole note: what it does, its state, where it came from ("" takes it off)')
    p.add_argument("--where", metavar="text", help="where exactly it is now, in the place or on the person")
    sheet_mod.add_weapon_flags(p)
    p.add_argument("--of", dest="holder", metavar="whose",
                   help="player, an NPC, a place or here, when more than one has an item by that name")
    return parser


def _cmd_give(ops, args) -> None:
    print(give(ops, args.item, args.source, args.target, args.into, args.concealed, args.where))


def _cmd_rename(ops, args) -> None:
    print(rename(ops, args.item, args.new_name, args.holder))


def _cmd_describe(ops, args) -> None:
    print(describe(ops, args.item, args.note, args.holder, args.where, bonus=args.bonus, damage=args.damage))
