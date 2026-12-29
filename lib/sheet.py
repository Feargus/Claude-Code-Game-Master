"""The one sheet format, for the player, NPCs and mobs.

A sheet is a dict of sections, one level deep. Every kind of sheet uses the same
sections; some only make sense for one kind, and most fields are optional, filled
in when play needs them. Scripts read and write sheets through this module, so
they can rely on the structure.

    identity     name, aliases, race, role, background, affiliation, factions (memberships)
    look         physique, style, presence
    personality  big_five, demeanor, voice, mannerisms, tells, drive, values, fears
    stats        attributes, skills, traits, perks, luck (the player only); the world's
                 own rules (Bleed and the like) are kept apart: world_rules.py
    body         the player: zones, armor, cyberware
                 NPCs and mobs: wounds, armor, cyberware
    items        gear (holstered, in pockets, slung within reach: visible unless an
                 item is marked concealed), inventory (bags and packs: hidden)
    possessions  the player: credits, vehicles, lodging, stashes
    places       NPCs: usual (where they are usually found)
    progress     the player: level, xp, practice
    status       state (alive or dead), cause, died_at, died_game_time, conditions,
                 party_member, former_player_character

What a person knows, feels, has done and hides is not on the sheet: those are
facts (`gm-note.sh`).

`big_five` is the Big Five personality model in OCEAN order, each a signed whole
number from -3 to +3, 0 being the average person: "O1 C-2 E3 A-1 N2" (openness,
conscientiousness, extraversion, agreeableness, neuroticism; N+ is anxious and
volatile, N- calm under pressure).

The places a sheet lives: the player in character.json, NPCs in npcs.json and
mobs in mobs.json (both keyed by name; identity.name is the same name).
"""

import argparse
import random
import re
from typing import Any

KINDS = ("player", "npc", "mob")
# The nine attributes, in the order rolls are written. Defined here only: every
# script that names an attribute imports this list.
ATTRIBUTES = ("STR", "AGI", "DFT", "VIG", "LOG", "ITU", "NRV", "PRS", "EMP")

TEXT, LIST, DICT, INT, BOOL = "text", "list", "dict", "int", "bool"

# section -> field -> type. A section lists every field it can hold.
SECTIONS: dict[str, dict[str, str]] = {
    "identity": {"name": TEXT, "aliases": LIST, "race": TEXT, "role": TEXT,
                 "background": TEXT, "affiliation": TEXT,
                 "factions": LIST},          # memberships: [{"id": "lull", "secret": true}] (factions.py)
    "look": {"physique": TEXT, "style": TEXT, "presence": TEXT},
    "personality": {"big_five": TEXT, "demeanor": TEXT, "voice": TEXT, "mannerisms": TEXT,
                    "tells": TEXT, "drive": TEXT, "values": TEXT, "fears": TEXT},
    "stats": {"attributes": DICT, "skills": DICT, "traits": DICT, "perks": DICT,
              "luck": DICT},
    "body": {"zones": DICT, "wounds": INT, "armor": LIST, "cyberware": LIST},
    "items": {"gear": LIST, "inventory": LIST},
    "possessions": {"credits": INT, "vehicles": LIST, "lodging": LIST, "stashes": LIST},
    "places": {"usual": LIST},
    "progress": {"level": INT, "xp": INT, "practice": DICT},
    "status": {"state": TEXT, "cause": TEXT, "died_at": TEXT, "died_game_time": TEXT,
               "death_fact": TEXT, "conditions": LIST, "party_member": BOOL,
               "former_player_character": BOOL},
}

# Sections a kind may have, and the fields it must have.
ALLOWED = {
    "player": ("identity", "look", "personality", "stats", "body", "items", "possessions",
               "progress", "status"),
    "npc": ("identity", "look", "personality", "stats", "body", "items", "possessions",
            "places", "progress", "status"),
    "mob": ("identity", "look", "stats", "body", "items"),
}
REQUIRED = {
    "player": (("identity", "name"), ("stats", "attributes"), ("body", "zones")),
    "npc": (("identity", "name"),),
    "mob": (("identity", "name"),),   # stats and wounds come before the first roll or fight
}

BIG_FIVE = "OCEAN"
BIG_FIVE_RANGE = (-3, 3)
STATES = ("alive", "dead")


class SheetError(ValueError):
    """A sheet that doesn't fit the format. The message says what to fix."""


def blank(kind: str, name: str) -> dict[str, Any]:
    """The smallest valid start of a sheet of `kind`; the rest is filled in later."""
    if kind not in KINDS:
        raise SheetError(f"A sheet is one of {', '.join(KINDS)}, not {kind!r}.")
    sheet: dict[str, Any] = {"identity": {"name": name}}  # a mob's note: identity.background
    if kind == "player":
        sheet["stats"] = {"attributes": {}}
        sheet["body"] = {"zones": {}}
    return sheet


def is_die(size: Any) -> bool:
    """An attribute is a die size: a whole number of at least 2."""
    return isinstance(size, int) and not isinstance(size, bool) and size >= 2


def check_die(attribute: str, size: Any) -> int:
    """`size` if it is a die size, else SheetError naming the attribute."""
    if not is_die(size):
        raise SheetError(f"{attribute}: a die size is a whole number of at least 2, not {size!r}.")
    return size


def check_big_five(text: str) -> str:
    """'O1 C-2 E3 A-1 N2' (spacing and case forgiven), or SheetError."""
    pairs = re.findall(r"([OCEAN])\s*([+-]?\d+)", str(text).upper())
    low, high = BIG_FIVE_RANGE
    if [letter for letter, _ in pairs] != list(BIG_FIVE) or \
            not all(low <= int(v) <= high for _, v in pairs) or \
            re.sub(r"[OCEAN]\s*[+-]?\d+|[\s,]", "", str(text).upper()):
        raise SheetError(f"big_five is the Big Five in OCEAN order, each from {low} to "
                         f"+{high}, 0 the average person: e.g. \"O1 C-2 E3 A-1 N2\"; "
                         f"got {text!r}.")
    return " ".join(f"{letter}{int(v)}" for letter, v in pairs)


def _type_ok(value: Any, kind: str) -> bool:
    if kind == TEXT:
        return isinstance(value, str)
    if kind == LIST:
        return isinstance(value, list)
    if kind == DICT:
        return isinstance(value, dict)
    if kind == INT:
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == BOOL:
        return isinstance(value, bool)
    return True


def check(sheet: dict[str, Any], kind: str) -> dict[str, Any]:
    """Check a sheet of `kind` against the format; returns it with big_five tidied.
    Raises SheetError naming the first problem."""
    if kind not in KINDS:
        raise SheetError(f"A sheet is one of {', '.join(KINDS)}, not {kind!r}.")
    if not isinstance(sheet, dict):
        raise SheetError("A sheet is an object of sections.")
    for section, content in sheet.items():
        _check_section(section, content, kind)
    for section, field in REQUIRED[kind]:
        if field not in (sheet.get(section) or {}):
            raise SheetError(f"A {kind} sheet needs {section}.{field}.")
    personality = sheet.get("personality") or {}
    if personality.get("big_five"):
        personality["big_five"] = check_big_five(personality["big_five"])
    state = (sheet.get("status") or {}).get("state")
    if state is not None and state not in STATES:
        raise SheetError(f"status.state is alive or dead, not {state!r}.")
    if any(not isinstance(c, dict) or not c.get("name") for c in get(sheet, "status", "conditions") or []):
        raise SheetError("A condition isn't written on the sheet: gm-condition.sh add \"<condition>\", afterwards.")
    _check_stats(sheet.get("stats") or {})
    return sheet


def _check_section(section: str, content: Any, kind: str) -> None:
    """A section that this kind of sheet has, with its own fields, each of its type."""
    if section not in SECTIONS:
        raise SheetError(f"Unknown section '{section}'. Sections: "
                         f"{', '.join(s for s in SECTIONS if s in ALLOWED[kind])}.")
    if section not in ALLOWED[kind]:
        raise SheetError(f"A {kind} sheet has no '{section}' section.")
    if not isinstance(content, dict):
        raise SheetError(f"'{section}' is a section: an object of fields.")
    for field, value in content.items():
        expected = SECTIONS[section].get(field)
        if expected is None:
            raise SheetError(f"'{section}' has no field '{field}'. Its fields: "
                             f"{', '.join(SECTIONS[section])}.")
        if not _type_ok(value, expected):
            raise SheetError(f"{section}.{field} is a {expected}, not {value!r}.")


def _check_stats(stats: dict[str, Any]) -> None:
    for key, size in (stats.get("attributes") or {}).items():
        if key != "default" and key not in ATTRIBUTES:
            raise SheetError(f"Unknown attribute '{key}'. Use: {', '.join(ATTRIBUTES)}.")
        check_die(key, size)
    for name, value in (stats.get("skills") or {}).items():
        if not isinstance(value, int) or isinstance(value, bool):
            raise SheetError(f"{name}: a skill value is a whole number, not {value!r}.")


# ---------- reading a sheet ----------

def name(sheet: dict[str, Any]) -> str:
    return str((sheet.get("identity") or {}).get("name") or "")


def section(sheet: dict[str, Any], key: str) -> dict[str, Any]:
    """A section, created empty if missing (for writing into it)."""
    return sheet.setdefault(key, {})


def get(sheet: dict[str, Any], key: str, field: str, default: Any = None) -> Any:
    return (sheet.get(key) or {}).get(field, default)


def attributes(sheet: dict[str, Any]) -> dict[str, int]:
    return get(sheet, "stats", "attributes") or {}


def skills(sheet: dict[str, Any]) -> dict[str, int]:
    return get(sheet, "stats", "skills") or {}


def aliases(sheet: dict[str, Any]) -> list[str]:
    return [a for a in get(sheet, "identity", "aliases") or [] if a]


def is_dead(sheet: dict[str, Any]) -> bool:
    return get(sheet, "status", "state") == "dead"


def look_line(sheet: dict[str, Any]) -> str:
    """The look in one line, for narration."""
    look = sheet.get("look") or {}
    return "; ".join(look[f] for f in ("physique", "style", "presence") if look.get(f))


# ---------- items ----------

ITEM_PLACES = ("gear", "inventory")


# Who has a mannerism and who a tell is drawn by lot, so that a habit the player notices
# can be either: given the fields to fill in, a GM gives everyone both.
HABITS = {"mannerisms": "mannerism", "tells": "tell"}


def drawn(name: str) -> list[str]:
    """Which of HABITS someone has: both, one or neither, with equal odds. Drawn from the
    name, so it is the same at every look and nothing has to be stored."""
    lot = random.Random(name).randrange(4)
    return [habit for n, habit in enumerate(HABITS) if lot >> n & 1]


def to_give(name: str, npc: dict[str, Any]) -> list[str]:
    """What the GM still has to give someone before playing them, each a line with its
    command ([] if nothing): a look, a voice and a drive to a mere sketch, a drive to anyone
    else without one, and to everyone the habits drawn for them."""
    personality = npc.get("personality") or {}
    missing = [habit for habit in drawn(name) if not personality.get(habit)]
    habits = [f"a {HABITS[habit]}" for habit in missing]
    flags = "".join(f' --{habit} "..."' for habit in missing)
    command = f'bash tools/gm-npc.sh set "{name}"'
    if personality or npc.get("look"):
        lines = [f"by lot they also have {' and '.join(habits)}: {command}{flags}"] if missing else []
        if not personality.get("drive"):
            lines.append(f'no drive yet, what they strive for all their life: {command} --drive "..."')
        return lines
    *first, last = ["a look", "a voice", "a drive", *habits]
    none = ", ".join(f"no {word}" for habit, word in HABITS.items() if habit not in missing)
    return [f'only a sketch: before the player deals with them, give them {", ".join(first)} and {last}'
            f'{f" (by lot {none})" if none else ""}: '
            f'{command} --physique "..." --voice "..." --drive "..."{flags}']


def item_words(action: str, words: list[str]) -> tuple[str | None, str]:
    """(gear, inventory or None; the item) from the words after item add, remove or move: where they
    keep it is a word of its own, before the item or after it."""
    places = [word for word in words if word in ITEM_PLACES]
    names = [word for word in words if word not in ITEM_PLACES]
    if len(names) != 1 or len(places) > 1 or (action == "add" and not places):
        form = 'gear|inventory "<name>: <note>"' if action == "add" else '[gear|inventory] "<item>"'
        raise SheetError(f"Usage: item … {action} {form} (the item in quotes, as one word)")
    return (places or [None])[0], names[0]


def item_name(raw: Any) -> str:
    """A new name for an item, tidied. SheetError when it says more than what it is."""
    from validators import SHORT, short_name
    name = short_name(raw)
    if not name or re.search(r"[()\[\];,]", name):
        raise SheetError(f"An item's name is {SHORT}, brackets or commas, and it stays. What it does, its state "
                         f"and where it came from are its note: \"Arc wrench: heavy, can deliver a stunning shock\". "
                         f"Got '{raw}'.")
    return name


# A weapon's two numbers (attack.py): the bonus counts like skill, the damage only once it has hit.
WEAPON = ("bonus", "damage")
# What stays with an item wherever it goes. Whether it is concealed, and where exactly it is, is
# decided each time it changes hands (items.py). `armor`: the DR and the boxes of armor that nobody wears
# just now; worn, it is in the body section (body.put_on, body.take_off).
KEEPS = ("name", "note", *WEAPON, "armor")


def new_item(value: Any, concealed: bool = False, bonus: int | None = None, damage: int | None = None) -> dict[str, Any]:
    """An item that is new, as the GM gives it: "<name>: <note>", a name alone, or an object with
    the fields of `item`. Its name is checked; what is on record already is read with `item`."""
    if isinstance(value, dict):
        entry = item(value)
    else:
        name, _, note = str(value or "").partition(": ")
        entry = {"name": name, "note": note}
    entry["name"] = item_name(entry["name"])
    entry["note"] = " ".join(str(entry.get("note") or "").split())
    if not entry["note"]:
        del entry["note"]
    if concealed:
        entry["concealed"] = True
    return item({**entry, **{k: v for k, v in (("bonus", bonus), ("damage", damage)) if v is not None}})


def item(value: Any) -> dict[str, Any]:
    """An item as stored: {"name", "note"?, "bonus"?, "damage"?, "armor"?, "concealed"?, "where"?}: the numbers
    of a weapon, the boxes of armor, and where exactly it is, in a place or on a person (items.py). A plain
    string is a name."""
    if isinstance(value, str):
        return {"name": value}
    if isinstance(value, dict) and isinstance(value.get("name"), str) and value["name"]:
        unknown = set(value) - {*KEEPS, "concealed", "where"}
        if unknown:
            raise SheetError(f"An item has a name, and may have a note, a weapon's bonus and damage, and be "
                             f"concealed; not {', '.join(sorted(unknown))}.")
        for field in WEAPON:
            if field in value and (not isinstance(value[field], int) or isinstance(value[field], bool)):
                raise SheetError(f"A weapon's {field} is a whole number, not {value[field]!r}.")
        if "armor" in value and not (isinstance(value["armor"], dict) and isinstance(value["armor"].get("zones"), dict)):
            raise SheetError("Armor is put on with its zones: bash tools/gm-body.sh armor \"<name>\" chest:3 left_arm:2.")
        return {k: v for k, v in value.items() if (k, v) != ("bonus", 0)}
    raise SheetError(f"An item is a name or {{\"name\": ...}}, not {value!r}.")


def keeps(entry: dict[str, Any]) -> dict[str, Any]:
    """What stays with an item that changes hands."""
    return {k: entry[k] for k in KEEPS if k in entry}


def weapon_words(entry: dict[str, Any]) -> str:
    """A weapon's numbers as they are shown: "damage +5", "bonus +2, damage +15"; '' for any other item."""
    return ", ".join(f"{field} {entry[field]:+d}" for field in WEAPON if field in entry)


def armor_words(armor: dict[str, Any]) -> str:
    """What is left of a piece of armor: "chest 1/2, left_arm 0/1, DR 1"."""
    rows = ", ".join(f"{zone} {row['boxes'] - row['damage']}/{row['boxes']}" for zone, row in armor["zones"].items())
    return rows + (f", DR {armor['dr']}" if armor.get("dr") else "")


def numbers(entry: dict[str, Any]) -> str:
    """The numbers that an item has, as they are shown: a weapon's, or "armor: chest 1/1"."""
    return ", ".join(x for x in (weapon_words(entry), f"armor: {armor_words(entry['armor'])}" if "armor" in entry else "") if x)


def weapons(sheet: dict[str, Any]) -> list[dict[str, Any]]:
    """What they have on them that has a weapon's numbers."""
    return [i for place in ITEM_PLACES for i in items(sheet, place) if weapon_words(i)]


def add_weapon_flags(parser) -> None:
    """--bonus and --damage, on every command that writes an item."""
    parser.add_argument("--bonus", type=int, metavar="N",
                        help="of a weapon: counts like skill, in the roll and for the wounds")
    parser.add_argument("--damage", type=int, metavar="N",
                        help="of a weapon: counts for the wounds once it has hit (a pistol: +5; gm-combat, Weapons)")


def items(sheet: dict[str, Any], place: str) -> list[dict[str, Any]]:
    return [item(i) for i in get(sheet, "items", place) or []]


def visible_items(sheet: dict[str, Any]) -> list[str]:
    """What others see at a glance: gear that isn't concealed. The inventory is hidden."""
    return [i["name"] for i in items(sheet, "gear") if not i.get("concealed")]


# ---------- moving between kinds ----------

def merge(base: dict[str, Any], given: dict[str, Any]) -> dict[str, Any]:
    """`base` with `given` laid over it, section by section (given wins per field)."""
    out = {key: dict(value) if isinstance(value, dict) else value for key, value in base.items()}
    for key, value in given.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key].update(value)
        else:
            out[key] = value
    return out


def as_npc(player: dict[str, Any], wounds: int = 3) -> dict[str, Any]:
    """An outgoing player character as an NPC sheet: the same sheet, with an NPC's
    wound count next to the zones, no luck, and marked as a former player character."""
    npc = merge(player, {})
    npc.get("stats", {}).pop("luck", None)
    section(npc, "body").setdefault("wounds", wounds)
    section(npc, "status")["former_player_character"] = True
    section(npc, "status").pop("party_member", None)
    return npc


def from_npc(npc: dict[str, Any]) -> dict[str, Any]:
    """A canon NPC's sheet as the base of a player sheet: what carries over (identity,
    look, personality, stats, items, possessions); body and status start fresh."""
    keep = ("identity", "look", "personality", "stats", "items", "possessions")
    return {key: merge(npc, {})[key] for key in keep if key in npc}


# ---------- editing: the text fields every `set` command takes ----------

# command-line flag -> (section, field). Used by gm-player.sh set and gm-npc.sh
# create/set, so both take the same flags (create all but HABITS).
TEXT_FIELDS = {
    "race": ("identity", "race"), "role": ("identity", "role"),
    "background": ("identity", "background"), "affiliation": ("identity", "affiliation"),
    "physique": ("look", "physique"), "style": ("look", "style"),
    "presence": ("look", "presence"),
    "big-five": ("personality", "big_five"), "demeanor": ("personality", "demeanor"),
    "voice": ("personality", "voice"), "mannerisms": ("personality", "mannerisms"),
    "tells": ("personality", "tells"),
    "drive": ("personality", "drive"), "values": ("personality", "values"),
    "fears": ("personality", "fears"),
}


FIELD_HELP = {
    "race": "human, android, ...", "role": "who they are, in a few words",
    "background": "where they come from, a sentence", "affiliation": "whom they work for or stand with",
    "physique": "look: sex, age, ethnicity, build, distinguishing features",
    "style": "look: outfit, aesthetic, scent", "presence": "look: how they carry themselves",
    "big-five": 'personality: the Big Five in OCEAN order, each -3 to 3, 0 the average person ("O1 C-2 '
                'E3 A-1 N2"; N up: anxious, N down: calm under pressure)',
    "demeanor": "personality: how they are with others",
    "voice": "personality: how they talk (vocabulary, accent, dialect, tics)",
    "mannerisms": "personality: a habit that means nothing and shows at any time",
    "tells": "personality: what gives them away when they lie or hide something, and only then; it can "
             "be a habit that stops",
    "drive": "personality: what they strive for all their life (power, riches, fame, being close "
             "to someone), whatever they are doing today",
    "values": "personality: what they hold to", "fears": "personality: what they are afraid of",
}


def add_field_flags(parser, habits: bool = True) -> None:
    """--race, --physique, --big-five ... on a tool's parser (cli_output.Parser). Without
    `habits` the help leaves out HABITS, and habits_given says why one can't be given."""
    group = parser.add_options("[--<field> <text>]...", 'Fields of the sheet ("" clears one):')
    for flag, (_, field) in TEXT_FIELDS.items():
        known = habits or flag not in HABITS
        group.add_argument(f"--{flag}", dest=f"field_{field}", metavar="text",
                           help=FIELD_HELP[flag] if known else argparse.SUPPRESS)


def habits_given(fields: dict[str, str]) -> str:
    """What is wrong when a new NPC comes with a mannerism or a tell; '' if nothing."""
    given = " and ".join(f"--{habit}" for habit in HABITS if habit in fields)
    return given and (f"A lot decides who has a mannerism and who a tell: create them without {given}. "
                      f"Their card says which they have, with the command that adds it.")


def fields_from_args(args) -> dict[str, str]:
    """{flag: value} for the field flags given (an empty string clears a field)."""
    out = {}
    for flag, (_, field) in TEXT_FIELDS.items():
        value = getattr(args, f"field_{field}", None)
        if value is not None:
            out[flag] = value
    return out


def set_fields(sheet: dict[str, Any], values: dict[str, str]) -> list[str]:
    """Set text fields by flag name; an empty value clears the field. Returns what
    changed, as "section.field" names. Raises SheetError for an unknown flag or a
    bad big_five."""
    changed = []
    for flag, value in values.items():
        if flag not in TEXT_FIELDS:
            raise SheetError(f"No field '{flag}'. Fields: {', '.join(TEXT_FIELDS)}.")
        sec, field = TEXT_FIELDS[flag]
        value = str(value).strip()
        if field == "big_five" and value:
            value = check_big_five(value)
        target = section(sheet, sec)
        if value:
            target[field] = value
        else:
            target.pop(field, None)
            if not target:
                del sheet[sec]
        changed.append(f"{sec}.{field}")
    return changed


# ---------- items ----------

def add_item(sheet: dict[str, Any], place: str, entry: dict[str, Any]) -> dict[str, Any]:
    """Put an item (new_item, or one from somewhere else) into their gear or inventory."""
    if place not in ITEM_PLACES:
        raise SheetError(f"An item goes into gear or inventory, not {place!r}.")
    entry = item({k: v for k, v in entry.items() if not (v is None or v is False or v == "")})
    section(sheet, "items").setdefault(place, []).append(entry)
    return entry


def remove_item(sheet: dict[str, Any], name: str, only: str | None = None) -> dict[str, Any]:
    """Remove the first item whose name matches (exactly, then as part of the name),
    gear before inventory, or only in the place `only`. Returns it with its
    place; SheetError if none."""
    wanted = str(name).strip().lower()
    if only is not None and only not in ITEM_PLACES:
        raise SheetError(f"An item is in {' or '.join(ITEM_PLACES)}, not '{only}'.")
    for exact in (True, False):
        for place in [only] if only else ITEM_PLACES:
            stored = get(sheet, "items", place) or []
            for index, value in enumerate(stored):
                entry = item(value)
                low = entry["name"].lower()
                if (low == wanted) if exact else (wanted in low):
                    del stored[index]
                    return dict(entry, place=place)
    held = [i["name"] for p in ITEM_PLACES for i in items(sheet, p)]
    where = f" in {only}" if only else ""
    raise SheetError(f"No item '{name}'{where}. Carried: {', '.join(held) or 'nothing'}.")


# ---------- showing ----------

def _item_text(entry: dict[str, Any]) -> str:
    extra = [x for x in (numbers(entry), "concealed" if entry.get("concealed") else "", entry.get("where"),
                         entry.get("note")) if x]
    return entry["name"] + (f" ({', '.join(extra)})" if extra else "")


def _in_words(field: str, value: Any, names: dict[str, str]) -> Any:
    """A field's value on one line; a membership by the faction's name."""
    if field == "factions":
        value = [names.get(m.get("id"), m.get("id")) + (" (secret: only its members know)" if m.get("secret") else "")
                 for m in value if isinstance(m, dict)]
    if field == "conditions":
        from conditions import words
        return "; ".join(words(c) for c in value)
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return ", ".join(f"{k} {v}" for k, v in value.items()) if isinstance(value, dict) else value


def _stat_lines(stats: dict[str, Any]) -> list[str]:
    """Attributes, skills, traits, perks and luck, as far as there are any."""
    lines, attrs = [], stats.get("attributes") or {}
    if attrs:
        order = [a for a in (*ATTRIBUTES, "default") if a in attrs]
        lines.append("attributes: " + ", ".join(f"{a} d{attrs[a]}" for a in order))
    if stats.get("skills"):
        lines.append("skills: " + ", ".join(f"{k} {v}" for k, v in stats["skills"].items()))
    for kind in ("traits", "perks"):
        lines += [f"{kind[:-1]}: {key}" + (f": {effect}" if effect else "") for key, effect in (stats.get(kind) or {}).items()]
    if stats.get("luck"):
        lines.append(f"luck: {stats['luck'].get('current')}/{stats['luck'].get('max')}")
    return lines


def describe(sheet: dict[str, Any], names: dict[str, str] | None = None,
             skip=()) -> list[str]:
    """The sheet as readable lines, section by section; empty fields left out.
    `names`: {faction id: name}, so memberships read by name. `skip`: fields left
    out too, as "section.field" or a whole "section" (what the caller shows
    otherwise)."""
    lines = []
    for sec in ("identity", "look", "personality", "status", "places", "possessions", "progress"):
        for field, value in (sheet.get(sec) or {}).items():
            if not (value in ("", [], {}, None) or (sec, field) == ("identity", "name")
                    or sec in skip or f"{sec}.{field}" in skip):
                lines.append(f"{field.replace('_', ' ')}: {_in_words(field, value, names or {})}")
    lines += _stat_lines(sheet.get("stats") or {})
    if "wounds" in (sheet.get("body") or {}):
        lines.append(f"as an enemy, taken out by: {sheet['body']['wounds']} wounds")
    for place in ITEM_PLACES:
        listed = items(sheet, place)
        if listed:
            lines.append(f"{place}: " + "; ".join(_item_text(i) for i in listed))
    return lines
