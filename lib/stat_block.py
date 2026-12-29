"""Stat blocks for NPCs and mobs: what the dice script rolls for anyone but the player.

The stat parts of a sheet (sheet.py), read by skill_contest.py and the combat
tracker:

    "stats":    {"attributes": {"STR": 12, "AGI": 11, "default": 10},  default = the rest
                 "skills": {"Handguns": 4, "Guard": 3, "default": 0}}  default = not listed
    "body":     {"wounds": 3}                       how many take them out
    "identity": {"background": "one line"}          a mob's note
    "items":    {"gear": [{"name": "pipe", "damage": 5}]}   a mob's weapons (attack.py)

A skill not listed counts the block's `default` if it has one, else 0 for the
common skills (the Common column of the gm-skills index) and −3 for the rest
(skill_contest.untrained_value). A weakness in a common skill is listed
explicitly, at any value. Player sheets are different: their common skills are
written onto the sheet at creation (new_character.py).

`gm-npc.sh stats` writes it onto an NPC in npcs.json, `gm-mob.sh` onto a mob in the
campaign's mobs.json (the repo's, in gm-skills and in the world's packages, are the scale, read-only).
Everything is checked before it is saved; the GM never edits these files by hand.

    gm-mob.sh list [--faction <faction>]
    gm-mob.sh show "<mob>"
    gm-mob.sh add "<mob>" --note "..." [--faction <faction>] [--attr STR=14]... [--skill Brawling=3]... [--wounds N]
              [--weapon "<name>" <bonus> <damage>]...
    gm-mob.sh stats "<mob>" [any of these] [--remove-skill X] [--remove-weapon X]

A kind of enemy can be one faction's people (`--faction`, in identity.factions): the
fight names it, and its end asks about that faction's Standing and presence.
"""

import difflib
import json
from pathlib import Path
from typing import Any

import packages
import sheet as sheet_mod
import skills as skill_list
from sheet import ATTRIBUTES, SheetError, check_die
from sheet import check as sheet_check
from skills import IMPROVISED_FILE

COMMON_VALUE = 0   # a common skill an NPC or mob doesn't list, unless it has a default
NOT_LISTED = f"common skills {COMMON_VALUE}, the rest untrained −3"
USUAL_DIE = (4, 24)  # outside: a warning, not a refusal (power creep is fine)


class StatError(ValueError):
    """A stat block that can't be saved. The message says how to fix it."""


def repo_mobs(campaign_dir) -> dict[str, Any]:
    """The repo's example enemies for a campaign's world: those of every world, and its packages'."""
    files = [skill_list.SKILLS_DIR / "mobs.json", *(packages.SKILLS / name / "mobs.json" for name in packages.of(campaign_dir))]
    return {name: mob for path in files if path.exists() for name, mob in json.loads(path.read_text(encoding="utf-8")).items()}


def canon_skills() -> list[str]:
    """The canon skills, in the order of the gm-skills index (skills.py reads it)."""
    return [skill["name"] for skill in skill_list.canon().values()]


def common_skills() -> list[str]:
    """The skills every new character starts with at 0 or more: the index rows
    marked in the Common column."""
    return [skill["name"] for skill in skill_list.canon().values() if skill["common"]]


def parse_pairs(pairs, what: str) -> dict[str, int]:
    """["STR=12", "Long guns=3"] -> {"STR": 12, "Long guns": 3}."""
    out = {}
    for raw in pairs or []:
        name, sep, value = str(raw).partition("=")
        name = name.strip()
        if not sep or not name:
            raise StatError(f"--{what} takes NAME=VALUE, e.g. --{what} "
                            f"{'STR=12' if what == 'attr' else 'Handguns=3'}; got '{raw}'.")
        try:
            out[name] = int(value.strip())
        except ValueError:
            raise StatError(f"--{what} {name}: the value is a whole number, not '{value.strip()}'.") from None
    return out


def _attribute_key(name: str) -> str:
    key = name.strip().upper()
    if key == "DEFAULT":
        return "default"
    if key not in ATTRIBUTES:
        raise StatError(f"Unknown attribute '{name}'. Use one of: {', '.join(ATTRIBUTES)} "
                        f"(or default).")
    return key


def _skill_key(name: str, known: list[str]) -> str:
    """The skill's canon spelling if it is a canon skill, else the name as given."""
    if name.strip().lower() == "default":
        return "default"
    return next((k for k in known if k.lower() == name.strip().lower()), name.strip())


def check(block: dict[str, Any], campaign_dir: Path | None = None) -> list[str]:
    """Warnings for a block that is valid but unusual. Raises StatError if invalid."""
    warnings = []
    attributes = (block.get("stats") or {}).get("attributes") or {}
    for key, size in attributes.items():
        try:
            check_die(key, size)
        except SheetError as error:
            raise StatError(str(error)) from error
        if not USUAL_DIE[0] <= size <= USUAL_DIE[1]:
            warnings.append(f"{key} d{size} is outside the usual d{USUAL_DIE[0]}–d{USUAL_DIE[1]} "
                            f"(fine if meant).")
    known = canon_skills()
    table = skill_list.table(campaign_dir)       # the same list the dice script checks
    for name, value in ((block.get("stats") or {}).get("skills") or {}).items():
        if not isinstance(value, int):
            raise StatError(f"{name}: a skill value is a whole number, not {value!r}.")
        entry = table.get(" ".join(name.split()).lower())
        if name == "default" or (entry and entry["status"] != "banned"):
            continue
        if entry:
            warnings.append(f"'{name}' is banned in this campaign ({IMPROVISED_FILE}): "
                            f"it can't be rolled.")
            continue
        close = difflib.get_close_matches(name, known, n=1, cutoff=0.6)
        hint = f" Did you mean {close[0]}?" if close else ""
        warnings.append(f"'{name}' is not a canon skill.{hint} It can't be rolled until it is a "
                        f"skill: if it is improvised, add it to the campaign's {IMPROVISED_FILE} "
                        f"(gm-skills, Improvised skills).")
    wounds = (block.get("body") or {}).get("wounds")
    if wounds is not None and (not isinstance(wounds, int) or wounds < 1):
        raise StatError(f"wounds: at least 1, not {wounds!r}.")
    return warnings


def _without(table: dict[str, Any], name: str) -> bool:
    """Take a skill off, whatever its case. Whether it was there."""
    old = next((key for key in table if key.lower() == name.lower()), None)
    return old is not None and table.pop(old, None) is not None


def merged(entry: dict[str, Any], attrs=None, skills=None, remove_skills=None,
           wounds: int | None = None, note: str | None = None) -> dict[str, Any]:
    """A copy of the sheet `entry` with the changes merged in. Raises StatError."""
    known = canon_skills()
    out = json.loads(json.dumps(entry or {}))
    stats = out.setdefault("stats", {})
    if attrs:
        stats["attributes"] = {**(stats.get("attributes") or {}), **{_attribute_key(k): v for k, v in attrs.items()}}
    table = stats.get("skills") or {}
    for name in remove_skills or []:
        if not _without(table, name.strip()):
            raise StatError(f"There is no skill '{name}' to remove.")
    for name, value in (skills or {}).items():
        key = _skill_key(name, known)
        _without(table, key)
        table[key] = value
    if table or "skills" in stats:
        stats["skills"] = table
    if not stats:
        del out["stats"]
    if wounds is not None:
        out.setdefault("body", {})["wounds"] = wounds
    if note is not None:
        out.setdefault("identity", {})["background"] = note
    return out


def set_weapons(entry: dict[str, Any], given, gone=()) -> None:
    """The weapons of a kind of enemy: each given one, [name, bonus, damage], is added or takes the
    place of one by that name; those in `gone` go. Raises StatError."""
    if not (given or gone):
        return
    have = {i["name"].lower(): i for i in sheet_mod.items(entry, "gear")}
    for name in gone or []:
        if have.pop(name.strip().lower(), None) is None:
            raise StatError(f"There is no weapon '{name}' to remove.")
    for name, *numbers in given or []:
        try:
            weapon = sheet_mod.new_item(name, False, *(int(n) for n in numbers))
        except SheetError as error:
            raise StatError(str(error)) from error
        except ValueError:
            raise StatError(f"--weapon \"{name}\": its bonus and its damage are whole numbers, not "
                            f"{' and '.join(numbers)}.") from None
        have[weapon["name"].lower()] = weapon
    entry["items"] = {**(entry.get("items") or {}), "gear": list(have.values())}
    if not have:
        del entry["items"]


def is_sketch(entry: dict[str, Any]) -> bool:
    """A mob without attributes or wounds yet: it can't be rolled or fought."""
    return not ((entry.get("stats") or {}).get("attributes")
                and "wounds" in (entry.get("body") or {}))


def mob_faction(entry: dict[str, Any]) -> str:
    """The faction a kind of enemy belongs to, by id, or '': whose people they are.
    Not a membership as an NPC's: a mob knows nothing (it holds no facts)."""
    found = ((entry or {}).get("identity") or {}).get("factions") or []
    return next((m["id"] for m in found if isinstance(m, dict) and m.get("id")), "")


def set_faction(entry: dict[str, Any], json_ops, faction: str) -> None:
    """Make the kind of enemy the people of `faction` (name, alias or id); '' for
    none. Raises StatError for an unknown faction."""
    identity = entry.setdefault("identity", {})
    if not str(faction).strip():
        identity.pop("factions", None)
        return
    from world_ids import WorldIds
    cid, error = WorldIds(json_ops).resolve_as(faction, ("faction",))
    if error:
        raise StatError(error)
    identity["factions"] = [{"id": cid.partition(":")[2]}]


def describe(name: str, entry: dict[str, Any], factions: dict | None = None,
             listed: bool = False) -> str:
    """One readable block; `factions`: {id: record}, so a faction reads by name.
    `listed`: one of a list, which says once what a skill not listed counts; only a mob
    with a default of its own says it then."""
    stats = entry.get("stats") or {}
    attrs = stats.get("attributes") or {}
    order = [a for a in ATTRIBUTES if a in attrs] + (["default"] if "default" in attrs else [])
    skills = stats.get("skills") or {}
    lines = [f"{name}:"]
    note = (entry.get("identity") or {}).get("background")
    if note:
        lines.append(f"  {note}")
    fid = mob_faction(entry)
    if fid:
        lines.append(f"  people of: {((factions or {}).get(fid) or {}).get('name', fid)} "
                     f"(faction:{fid})")
    lines.append("  attributes: " + (", ".join(f"{a} d{attrs[a]}" for a in order) or "(none: can't roll)"))
    lines.append("  skills: " + (", ".join(f"{k} {v}" for k, v in skills.items()) or "(none listed)"))
    if "default" in skills:
        lines.append(f"  not listed: {skills['default']} (the default, common skills included)")
    elif not listed:
        lines.append(f"  not listed: {NOT_LISTED}")
    if armed := sheet_mod.items(entry, "gear"):
        lines.append("  weapons: " + ", ".join(f"{i['name']} ({sheet_mod.weapon_words(i) or 'no numbers'})" for i in armed))
    lines.append(f"  wounds: {(entry.get('body') or {}).get('wounds', '(not set)')}")
    lines += [f"  {line}" for line in not_ready(name, entry)]
    return "\n".join(lines)


def saved_lines(key: str, entry: dict, warnings, create: bool) -> list[str]:
    """After a mob is added or its stats set: the one line, then what it still
    needs ([NOTE]: a sketch may wait) and what looks wrong ([CHECK])."""
    if create and is_sketch(entry):               # a roll will say what it needs
        lines = [f"[SUCCESS] Added mob {key} (sketch)"]
    else:
        lines = [f"[SUCCESS] {'Added' if create else 'Updated'} mob {key}"]
        lines += [f"[NOTE] {line}" for line in not_ready(key, entry)]
    return lines + [f"[CHECK] {w}" for w in warnings]


def not_ready(name: str, entry: dict, tool: str = "gm-mob.sh") -> list[str]:
    """What a sheet still needs before it is rolled or fought (attributes, wounds),
    as one line with the command; [] if nothing. A sketch may lack them on purpose."""
    attrs = (entry.get("stats") or {}).get("attributes") or {}
    missing = [what for what, have in (("attributes", attrs),
                                       ("wounds", "wounds" in (entry.get("body") or {})))
               if not have]
    if not missing:
        return []
    return [f"not ready: give it {' and '.join(missing)} before it is rolled or fought "
            f"({tool} stats \"{name}\" --attr ... --wounds N)"]


# ---------- mobs ----------

class Mobs:
    """The campaign's mobs.json, checked; the repo's mobs are the scale."""

    def __init__(self, world_state_dir: str | None = None):
        from entity_manager import EntityManager
        base = EntityManager(world_state_dir)
        if base.campaign_dir is None:
            raise StatError("No active campaign.")
        self.campaign_dir = Path(base.campaign_dir)
        self.json_ops = base.json_ops

    def campaign(self) -> dict[str, Any]:
        return self.json_ops.load_json("mobs.json") or {}

    def repo(self) -> dict[str, Any]:
        return repo_mobs(self.campaign_dir)

    def _key(self, mobs: dict[str, Any], name: str) -> str | None:
        return next((k for k in mobs if k.lower() == name.strip().lower()), None)

    def find(self, name: str) -> tuple[str, dict[str, Any], str]:
        """(key, entry, where) for a mob, campaign first; raises StatError."""
        for where, mobs in (("campaign", self.campaign()), ("repo", self.repo())):
            key = self._key(mobs, name)
            if key:
                return key, mobs[key], where
        raise StatError(f"No mob '{name}'. gm-mob.sh list shows them.")

    def _refuse_taken(self, name: str) -> list[str]:
        """A mob's name must not be the player's or an NPC's: the dice script looks
        those up first, so the mob would never be rolled."""
        from world_ids import WorldIds
        cid, _ = WorldIds(self.json_ops).resolve_as(name, ("player", "npc"))
        if cid:
            raise StatError(f"'{name}' is {cid}: the dice script would roll them, never "
                            f"the mob. Give the mob another name.")
        warnings = []
        if self._key(self.repo(), name):
            warnings.append(f"'{name}' also names one of the repo's example mobs; this "
                            f"campaign's version wins.")
        return warnings

    def save(self, name: str, entry: dict[str, Any], create: bool) -> list[str]:
        mobs = self.campaign()
        key = self._key(mobs, name)
        if create and key:
            raise StatError(f"The mob '{key}' exists already; change it with gm-mob.sh stats.")
        if not create and not key:
            if self._key(self.repo(), name):
                raise StatError(f"'{name}' is one of the repo's example mobs, which stay as "
                                f"they are. Add a campaign version: gm-mob.sh add.")
            raise StatError(f"No mob '{name}' in this campaign. Add it: gm-mob.sh add.")
        warnings = self._refuse_taken(name) if create else []
        if create and not str((entry.get("identity") or {}).get("background") or "").strip():
            raise StatError("A new mob needs --note: one line on what it is.")
        warnings += check(entry, self.campaign_dir)
        entry.setdefault("identity", {})["name"] = key or name.strip()
        try:
            sheet_check(entry, "mob")
        except SheetError as error:
            raise StatError(str(error)) from error
        mobs[key or name.strip()] = entry
        self.json_ops.save_json("mobs.json", mobs)
        return warnings


def _cmd_list(mobs: "Mobs", args) -> None:
    """The campaign's kinds of enemy (with --faction, only its people), then the
    repo's examples, the scale; with none of a faction's, how to make one. Last, once for
    all of them, what a skill not listed counts."""
    from factions import known
    campaign, names = mobs.campaign(), known(mobs.json_ops)
    if args.faction:
        from world_ids import WorldIds
        cid, error = WorldIds(mobs.json_ops).resolve_as(args.faction, ("faction",))
        if error:
            raise StatError(error)
        fid = cid.partition(":")[2]
        name = (names.get(fid) or {}).get("name", fid)
        campaign = {k: e for k, e in campaign.items() if mob_faction(e) == fid}
        print(f"Kinds of enemy that belong to {name}:" if campaign else
              f"No kind of enemy belongs to {name} yet. If one appears, make it, fitted to the scene: "
              f"bash tools/gm-mob.sh add \"<kind>\" --note \"<one line>\" --faction {fid} "
              f"--attr ... --wounds N")
    else:
        print("This campaign's mobs:" if campaign else "This campaign has no mobs of its own.")
    for key, entry in campaign.items():
        print(describe(key, entry, names, listed=True))
    print("\nThe repo's example mobs (the scale for new ones):")
    for key, entry in mobs.repo().items():
        print(describe(key, entry, names, listed=True))
    print(f"\nSkills not listed, unless the mob says otherwise: {NOT_LISTED}")


def add_stat_options(p) -> None:
    """The options that write a stat block, an NPC's or a mob's."""
    p.add_argument("--attr", action="append", metavar="<ATTR>=<die>", default=[],
                   help="an attribute's die, STR=12; default=10 is every attribute not given")
    p.add_argument("--skill", action="append", metavar="<skill>=N", default=[],
                   help="a skill's value, Brawling=3; default=N is every skill not given (without it "
                        "0 for the common ones, −3 for the rest)")
    p.add_argument("--wounds", type=int, metavar="N", help="how many wounds take them out")


def _add_weapon_option(p) -> None:
    p.add_argument("--weapon", nargs=3, action="append", metavar=("name", "bonus", "damage"), default=[],
                   help="a weapon and its two numbers, an ordinary one 0 5 (gm-combat, Weapons)")


def build_parser():
    from cli_output import Parser
    parser = Parser("gm-mob.sh", "kinds of enemy: interchangeable, with stats and no personality.", manager=Mobs,
                    notes="Make one when it first appears, fitted to the scene, with its stats.\n"
                          'gm-mob.sh add "street thug" --note "hired muscle with a pipe" --attr STR=10 '
                          "--attr default=8 --skill Bludgeons=2 --wounds 2 --weapon \"pipe\" 0 5")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("list", run=_cmd_list, help="this campaign's kinds of enemy, and the repo's examples (the scale)")
    p.add_argument("--faction", help="only the kinds that are this faction's people")
    p = sub.add_parser("show", run=_cmd_show, help="one of them in full")
    p.add_argument("names", nargs="+", metavar="mob", help="which")
    p = sub.add_parser("add", run=_cmd_save, help="a new kind of enemy")
    p.add_argument("name", metavar="mob", help="what they are called")
    p.add_argument("--note", metavar="text", help="one line on what they are (needed)")
    p.add_argument("--faction", help="whose people they are")
    add_stat_options(p)
    _add_weapon_option(p)
    p = sub.add_parser("stats", run=_cmd_save, help="change one: only what is given changes")
    p.add_argument("name", metavar="mob", help="its name")
    p.add_argument("--note", metavar="text", help="one line on what they are")
    p.add_argument("--faction", help='whose people they are ("" for nobody\'s)')
    add_stat_options(p)
    _add_weapon_option(p)
    p.add_argument("--remove-weapon", dest="remove_weapon", action="append", metavar="weapon", default=[],
                   help="a weapon they don't have any more")
    p.add_argument("--remove-skill", dest="remove_skill", action="append", metavar="skill", default=[],
                   help="a skill they don't list any more")
    return parser


def _cmd_show(mobs: "Mobs", args) -> int:
    from cli_output import show_each
    from factions import known

    def one(name: str) -> str:
        key, entry, where = mobs.find(name)
        return describe(key, entry, known(mobs.json_ops)) + ("" if where == "campaign" else "\n  (a repo example mob)")
    return show_each(args.names, one)


def _cmd_save(mobs: "Mobs", args) -> None:
    """A new kind of enemy, or what changes about one."""
    create = args.action == "add"
    current = {} if create else mobs.campaign().get(mobs._key(mobs.campaign(), args.name) or "", {})
    entry = merged(current, parse_pairs(args.attr, "attr"), parse_pairs(args.skill, "skill"),
                   getattr(args, "remove_skill", []), args.wounds, args.note)
    set_weapons(entry, args.weapon, getattr(args, "remove_weapon", []))
    if args.faction is not None:
        set_faction(entry, mobs.json_ops, args.faction)
    warnings = mobs.save(args.name, entry, create)
    print("\n".join(saved_lines(mobs._key(mobs.campaign(), args.name), entry, warnings, create)))
