"""The player character's sheet (character.json, in sheet.py's format): show it, change its fields,
items, credits and conditions, XP and growth, death. (The world's own rules, Bleed and the like,
are world_rules.py: gm-rule.sh.)

Creation is new_character.py; wounds, armor and cyberware are body.py; the commands for conditions
are conditions.py. A campaign has one player character, so no command takes a name: they all work
on the active one.
"""

import contextlib
import io
from typing import Any

import sheet as sheet_mod
from entity_manager import EntityManager

OWNED = {"lodging": "where they live", "vehicles": "what they drive or fly",
         "stashes": "a place where they keep things, and what lies there"}


class PlayerManager(EntityManager):
    """The active campaign's player character. What can't be done raises ValueError, and then nothing
    has changed."""

    def _sheet(self) -> dict[str, Any]:
        if char := self.json_ops.load_json("character.json"):
            return char
        raise ValueError("No character yet. Create one: gm-player.sh create")

    def _save(self, char: dict[str, Any]) -> None:
        self.json_ops.save_json("character.json", char)

    # ---------- showing ----------

    def summary_line(self, char: dict[str, Any]) -> str:
        from body import summary as wound_summary
        from growth import level
        identity = char.get("identity") or {}
        who = " ".join(x for x in (identity.get("race"), identity.get("role")) if x)
        line = (f"{sheet_mod.name(char)}" + (f" - {who}" if who else "")
                + f" - Level {level(char)} (Wounds: {wound_summary(char)}, "
                  f"{self._money().capitalize()}: "
                  f"{sheet_mod.get(char, 'possessions', 'credits', 0)})")
        import world_rules
        rules = world_rules.summary(self.json_ops)
        if rules:
            line += f" | {rules}"
        if sheet_mod.is_dead(char):
            line += " | DEAD"
        if sheet_mod.conditions(char):
            line += f" | Conditions: {', '.join(sheet_mod.conditions(char))}"
        return line

    def show_player(self) -> str:
        char = self._sheet()
        return "\n".join([self.summary_line(char), *sheet_mod.describe(char)])

    # ---------- fields ----------

    def set_fields(self, values: dict[str, str], owned: dict[str, list[str]] | None = None) -> list[str]:
        """Text fields of the sheet (identity, look, personality), by flag name, and what they
        own without carrying it (`owned`: OWNED), each as its whole new list. Returns their names."""
        if not values and not owned:
            raise ValueError(f"Give at least one field, e.g. --style \"...\" (fields: "
                             f"{', '.join([*sheet_mod.TEXT_FIELDS, *OWNED])}).")
        char = self._sheet()
        changed = sheet_mod.set_fields(char, values) if values else []
        for field, things in (owned or {}).items():
            sheet_mod.section(char, "possessions")[field] = [t for t in map(str.strip, things) if t]
            changed.append(field)
        sheet_mod.check(char, "player")
        self._save(char)
        print(f"[SUCCESS] {sheet_mod.name(char)}: set {', '.join(changed)}")
        return changed

    # ---------- XP and growth ----------

    def award_xp(self, amount: int, source: str = "correction", reason: str = "") -> dict[str, Any]:
        """Book XP (growth.add_xp: logged in xp.log). XP only makes growth due; the level rises
        when it is applied (`grow`) at a quiet moment. Prints the XP in all, and a [DO] when a
        level has become due. Returns {"xp_gained", "current_xp", "growth_due"}."""
        from growth import add_xp
        char = self._sheet()
        result = add_xp(self.campaign_dir, char, int(amount), source, reason)
        self._save(char)
        print(f"[SUCCESS] {result['total']} XP in all")
        if result['due']:
            print(f"[DO] Growth due ({result['due']} level{'s' if result['due'] > 1 else ''}): at "
                  f"the next quiet moment (rest, sleep, time alone), gm-growth.")
        return {'xp_gained': int(amount), 'current_xp': result['total'], 'growth_due': result['due']}

    def award(self, size: str, reason: str) -> dict[str, Any]:
        """XP for an achievement the GM judges: small, medium or large, i.e. 20, 50
        or 100 % of the current level's span (growth.py)."""
        from growth import achievement_xp
        if not str(reason or '').strip():
            raise ValueError("Give --reason: what was achieved (it goes into xp.log).")
        return self.award_xp(achievement_xp(self._sheet(), size), f"achievement ({size})", reason)

    def _skill_key(self, skills: dict[str, int], name: str) -> str:
        """The skill's key on the sheet: as the sheet has it, else as the skill
        list spells it. Raises SkillError for a name that is no skill (skills.py),
        so growth can't put a skill on the sheet that no roll would ever find."""
        import skills as skill_list
        known = skill_list.find(self.campaign_dir, name)["name"]
        return next((k for k in skills if k.lower() == known.lower()), known)

    @staticmethod
    def _attribute(char: dict[str, Any], name: str) -> str:
        """An attribute they have a die for, by its key."""
        key = str(name or '').strip().upper()
        if key not in sheet_mod.ATTRIBUTES:
            raise ValueError(f"Unknown attribute '{name}'. Use one of: {', '.join(sheet_mod.ATTRIBUTES)}.")
        if not isinstance(sheet_mod.section(char, "stats").setdefault('attributes', {}).get(key), int):
            raise ValueError(f"{sheet_mod.name(char)} has no die for {key} yet.")
        return key

    @staticmethod
    def _one_better(skills: dict[str, int], key: str) -> int | None:
        """A skill +1; an untrained one, on the sheet or not, becomes 0. Returns what it was."""
        old = skills.get(key)
        skills[key] = 0 if old is None else max(old, 0) + 1
        return old

    def raise_stat(self, kind: str, target: str) -> dict[str, Any]:
        """A correction: one attribute one die size up, or one skill +1. Growth goes through
        `grow`. Returns {"name", "previous", "current"}."""
        char = self._sheet()
        table = sheet_mod.section(char, "stats").setdefault(f"{kind}s", {})
        if kind == 'attribute':
            key = self._attribute(char, target)
            old = table[key]
            table[key] += 1
        else:
            if target.strip().lower() == 'default':
                raise ValueError("'default' is not a skill")
            key = self._skill_key(table, target.strip())
            old = self._one_better(table, key)
        self._save(char)
        print(f"[SUCCESS] {key} is {'d' if kind == 'attribute' else ''}{table[key]} now")
        return {'name': key, 'previous': old, 'current': table[key]}

    def set_perk(self, perk: str, function: str) -> bool:
        """A correction: rewrite a perk, or add one by hand. Returns whether it was there."""
        char = self._sheet()
        perks = sheet_mod.section(char, "stats").setdefault('perks', {})
        key = next((k for k in perks if k.lower() == perk.lower()), perk)
        replaced = key in perks
        perks[key] = function
        self._save(char)
        print(f"[SUCCESS] {'Rewrote' if replaced else 'Added'} perk {key}")
        return replaced

    def grow(self, attribute: str, skills: list[str], perk: str, effect: str) -> int:
        """Apply one level of growth that XP has made due: exactly one attribute one die size
        up, two different skills +1 (an untrained one becomes 0) and one new perk. Raises the
        level by one, logs it, and returns it."""
        from growth import growth_due, level, log_growth
        char = self._sheet()
        if growth_due(char) < 1:
            raise ValueError("No growth is due: the XP hasn't reached the next level.")
        key, stats = self._attribute(char, attribute), sheet_mod.section(char, "stats")
        table, perks = stats.setdefault('skills', {}), stats.setdefault('perks', {})
        names = [self._skill_key(table, str(name).strip()) for name in skills or []]
        if len(names) != 2 or names[0] == names[1]:
            raise ValueError("Growth raises exactly two different skills (--skill twice).")
        perk, effect = str(perk or '').strip(), str(effect or '').strip()
        if not perk or not effect:
            raise ValueError('Growth brings one new perk: --perk "<name>" "<what it does>".')
        if any(k.lower() == perk.lower() for k in perks):
            raise ValueError(f"{sheet_mod.name(char)} has a perk '{perk}' already; name the new one differently.")

        stats['attributes'][key] += 1
        changes = [f"{key} d{stats['attributes'][key] - 1} -> d{stats['attributes'][key]}"]
        for skill in names:
            old = self._one_better(table, skill)
            changes.append(f"{skill} {old if old is not None else 'new'} -> {table[skill]}")
        perks[perk] = effect
        sheet_mod.section(char, "progress")["level"] = level(char) + 1
        self._save(char)
        log_growth(self.campaign_dir, char, "; ".join([*changes, f"perk {perk}: {effect}"]))
        print(f"[SUCCESS] {sheet_mod.name(char)} is level {level(char)} now")
        if growth_due(char):
            print(f"[DO] Growth due ({growth_due(char)} more): run grow again with new choices.")
        return level(char)

    # ---------- death ----------

    def kill_character(self, cause: str | None = None) -> dict[str, Any]:
        """Mark the player character dead, record it as a fact, fire on_death player. Returns
        {"fact": its id, "fired": the consequences}."""
        from consequence_manager import ConsequenceManager
        from note_manager import NoteManager
        char = self._sheet()
        name, status = sheet_mod.name(char), sheet_mod.section(char, "status")
        if status.get('state') == 'dead':
            raise ValueError(
                f"{name} is dead already" + (f" ({status['cause']})" if status.get('cause') else "")
                + ": a death is recorded once. Go on with the Death Protocol (gm-death): the "
                "hand-off to the next character.")
        status.update(state='dead', died_at=self.get_timestamp(), **({'cause': cause} if cause else {}))
        self._save(char)
        report = io.StringIO()                    # the fact's lines, after the first line
        with contextlib.redirect_stdout(report):
            fact_id = NoteManager(self.base_dir).add_fact(
                f"{name} (the player character) died" + (f": {cause}" if cause else "."), first_line=False)
        print(f"[SUCCESS] {name} is dead ({fact_id})")
        print(report.getvalue(), end="")
        return {'fact': fact_id, 'fired': ConsequenceManager(self.base_dir).fire_event(
            'on_death', 'player', f"{name} died" + (f" ({cause})" if cause else ""))}

    # ---------- credits and items ----------

    def _money(self) -> str:
        """The world's word for credits (world_bible.currency)."""
        from world_bible import currency
        return currency(self.json_ops)

    def modify_credits(self, amount: int | None = None) -> int:
        """Gained or spent; None only shows them. Returns what they have."""
        char = self._sheet()
        possessions = sheet_mod.section(char, "possessions")
        current = int(possessions.get('credits', 0) or 0)
        if amount is None:
            print(f"{sheet_mod.name(char)}: {current} {self._money()}")
            return current
        if current + amount < 0:
            # Refused, so the GM never narrates a purchase the character can't pay.
            raise ValueError(f"{sheet_mod.name(char)} has {current} {self._money()}, not the {abs(amount)} "
                             f"this would spend. Nothing was spent.")
        possessions['credits'] = current + amount
        self._save(char)
        print(f"[SUCCESS] {current + amount} {self._money()} now")
        return current + amount

    def item(self, action: str, place: str | None = None, name: str | None = None,
             concealed: bool = False, bonus: int | None = None, damage: int | None = None) -> None:
        """add ("<name>: <note>", to gear or inventory, with a weapon's numbers), remove (by name, from
        `place` or either), move (to `place`, or the other one)."""
        char = self._sheet()
        if action == 'add':
            entry = sheet_mod.add_item(char, place, sheet_mod.new_item(name, concealed, bonus, damage))
            done = f"Added \"{entry['name']}\" to {place}"
        elif action == 'remove':
            entry = sheet_mod.remove_item(char, name, place)
            done = f"Removed \"{entry['name']}\" from {entry['place']}"
        else:
            entry = sheet_mod.remove_item(char, name)
            target = place or ('inventory' if entry['place'] == 'gear' else 'gear')
            sheet_mod.add_item(char, target, {**sheet_mod.keeps(entry), 'concealed': concealed or entry.get('concealed')})
            done = f"Moved \"{entry['name']}\" to {target}"
        self._save(char)
        print(f"[SUCCESS] {done}")

    def item_lines(self) -> list[str]:
        char = self._sheet()
        return [f"{place}: " + ("; ".join(sheet_mod._item_text(i) for i in sheet_mod.items(char, place)) or "(nothing)")
                for place in sheet_mod.ITEM_PLACES]

    def apply_loot(self, items: list[str], credit_amount: int = 0) -> None:
        """Loot ("<name>: <note>" each) into the inventory, plus credits, in one save."""
        if not items and not credit_amount:
            raise ValueError("Provide --items and/or --credits")
        if credit_amount < 0:
            raise ValueError("Loot is a gain: --credits can't be negative. Spending is gm-player.sh credits -N.")
        char = self._sheet()
        try:
            for new in items:
                sheet_mod.add_item(char, 'inventory', sheet_mod.new_item(new))
        except sheet_mod.SheetError as error:
            raise sheet_mod.SheetError(f"{error} Nothing of the loot was kept.") from error
        possessions = sheet_mod.section(char, "possessions")
        if credit_amount:
            possessions['credits'] = int(possessions.get('credits', 0) or 0) + credit_amount
        self._save(char)
        print("[SUCCESS] Loot into the inventory"
              + (f"; {possessions['credits']} {self._money()} now" if credit_amount else ""))

    # ---------- conditions ----------

    def conditions(self) -> list[str]:
        return sheet_mod.conditions(self._sheet())

    def modify_condition(self, action: str, condition: str) -> None:
        """A condition comes (add) or goes (remove)."""
        char = self._sheet()
        have = sheet_mod.section(char, "status").setdefault("conditions", [])
        found = next((c for c in have if c.lower() == condition.strip().lower()), None)
        if not condition.strip():
            raise ValueError(f"Which condition? gm-condition.sh {action} \"<condition>\"")
        if action == 'add' and found:
            print(f"[SUCCESS] Nothing to do: {sheet_mod.name(char)} is {found} already")
            return
        if action == 'add':
            have.append(condition.strip())
        elif found:
            have.remove(found)
        else:
            raise ValueError(f"{sheet_mod.name(char)} has no condition '{condition}'. They have: "
                             f"{', '.join(have) or 'none'}.")
        self._save(char)
        print(f"[SUCCESS] {found or condition.strip()} {'added' if action == 'add' else 'removed'}")


def _int(text: str, what: str) -> int:
    try:
        return int(str(text).replace('+', ''))
    except ValueError:
        raise ValueError(f"Invalid {what}: {text}") from None


def build_parser():
    from cli_output import JSON_AFTER, Parser
    parser = Parser(
        "gm-player.sh", "the player character: their sheet, items, credits and growth.", manager=PlayerManager,
        notes="No command takes a name: a campaign has one player character. Wounds, armor and cyberware: "
              "gm-body.sh. Conditions: gm-condition.sh.")
    sub = parser.add_subparsers(dest='action')
    p = sub.add_parser('create', run=_cmd_create, help="save a new character, from a finished interview", description=(
        "Save a new character, from a finished interview (/create-character). Only a name is needed, with "
        "aliases if it has several words: what is left out gets its default (attributes d12, luck 7, "
        "credits 20, the common skills at 0)."),
        notes="""gm-player.sh create <<'EOF'
{"identity": {"name": "Mara Voss", "aliases": ["Mara"], "race": "...", "role": "courier",
              "background": "..."},
 "look": {"physique": "...", "style": "...", "presence": "..."},
 "personality": {"big_five": "O1 C-1 E1 A0 N1", "demeanor": "...", "voice": "...", "mannerisms": "...",
                 "tells": "...", "drive": "...", "values": "...", "fears": "..."},
 "stats": {"attributes": {"STR": 11, "AGI": 14}, "skills": {"Piloting": 4}, "luck": 7,
           "traits": {"<name>": "<what it does>"}},
 "untrained": ["<a common skill they lack>"],
 "body": {"armor": [{"name": "Padded jacket", "zones": {"chest": 1, "left_arm": 1}}],
          "cyberware": [{"name": "Reflex wire", "zone": "chest", "effect": "quick starts"}]},
 "items": {"gear": ["<name>: <note>", {"name": "holdout pistol", "note": "two shots", "damage": 5, "concealed": true}],
           "inventory": ["..."]},
 "possessions": {"credits": 20, "vehicles": ["..."], "lodging": ["..."]},
 "rules": {"<a world rule>": 1}}
EOF""")
    p.add_argument('character', nargs='?', metavar="JSON", help=JSON_AFTER)
    p.add_argument('--canon', metavar="npc",
                   help="the character is this NPC: their sheet is the base, and what they know becomes "
                        "the player's")
    p.add_argument('--replace', action='store_true',
                   help="they take the story over from the character before, whose sheet goes to fallen/")
    sub.add_parser('show', run=_cmd_show, help="the whole sheet")
    p = sub.add_parser('set', run=_cmd_set, help="fill in or change fields of the sheet, or where they live")
    sheet_mod.add_field_flags(p)
    group = p.add_options("[--lodging <text>]... [--vehicles <text>]... [--stashes <text>]...",
                          'What they own without carrying it, all of it anew, an option for each ("" for nothing):')
    for flag, what in OWNED.items():
        group.add_argument(f'--{flag}', action='append', metavar="text", help=what)
    p = sub.add_parser('alias', run=_cmd_alias, help="shorter names the story uses for them")
    p.add_argument('aliases', nargs='*', metavar="name", help="each to add")
    p.add_argument('--remove', action='append', metavar="name", default=[], help="one to take off")

    p = sub.add_parser('item', run=_cmd_item, help="what they carry")
    p.add_argument('item_action', choices=['add', 'remove', 'move', 'list'],
                   help="they have it, don't have it any more, or keep it elsewhere now; or list everything")
    p.add_argument('words', nargs='*', metavar="[[gear|inventory] <item>]",
                   help='add: where they keep it and "<name>: <note>" (gear "slim pistol: two shots left"); '
                        "remove: its name; move: its name and where to. gear: worn or within reach; "
                        "inventory: packed away")
    p.add_argument('--concealed', action='store_true', help="hidden on them")
    sheet_mod.add_weapon_flags(p)
    p = sub.add_parser('loot', run=_cmd_loot, help="several items at once into the inventory, and credits")
    p.add_argument('--credits', type=int, metavar="N", default=0, help="how many they gain")
    p.add_argument('--items', nargs='+', metavar="item", default=[], help='each "<name>: <note>"')
    p = sub.add_parser('credits', run=_cmd_credits, help="their credits: gained, spent or shown")
    p.add_argument('amount', nargs='?', metavar="+N|-N", help="gained or spent; without it: what they have")

    p = sub.add_parser('award', run=_cmd_award, help="XP for an achievement; skills and fights pay XP by themselves")
    p.add_argument('--size', required=True, choices=['small', 'medium', 'large'],
                   help="20, 50 or 100 % of the current level")
    p.add_argument('--reason', metavar="text", required=True, help="what was achieved")
    p = sub.add_parser('grow', run=_cmd_grow, help="a level of growth that is due: one attribute, two skills, a perk")
    p.add_argument('--attribute', metavar="attribute", required=True, help="one die size up")
    p.add_argument('--skill', action='append', metavar="skill", required=True,
                   help="+1; an untrained one becomes 0. Two different ones")
    p.add_argument('--perk', nargs=2, required=True, metavar=('name', 'what it does'), help="a new one")
    p = sub.add_parser('kill', run=_cmd_kill, help="they die: a fact, and what waited for their death", description=(
        "They die. The death is recorded as a fact and the consequences waiting for it fire. Then: the "
        "Death Protocol (the gm-death skill)."))
    p.add_argument('--cause', metavar="text", help='how, without "died" ("shot on the Spine")')

    p = sub.add_parser('xp', run=_cmd_xp, help="a correction: XP by hand")
    p.add_argument('amount', metavar="+N|-N", help="how much")
    p.add_argument('--reason', metavar="text", default='', help="why, for the log")
    p = sub.add_parser('raise', run=_cmd_raise, help="a correction: an attribute one die size up, or a skill +1")
    p.add_argument('kind', choices=['attribute', 'skill'], help="which of the two")
    p.add_argument('target', metavar="name", help="its name")
    p = sub.add_parser('perk', run=_cmd_perk, help="a correction: add a perk, or reword one")
    p.add_argument('perk', metavar="name", help="its name")
    p.add_argument('function', metavar="what it does", help="in a sentence")
    return parser


def _cmd_create(manager, args) -> None:
    """A new character from the interview's JSON (new_character.py)."""
    from cli_output import json_input
    from new_character import CharacterCreator
    result = CharacterCreator().create(json_input(args.character, "the character"), canon=args.canon, replace=args.replace)
    print(f"[SUCCESS] {sheet_mod.name(result['character'])} enters the world")
    for warning in result["warnings"]:
        print(f"Note: {warning}")
    if result["archived"]:
        print(f"Archived the outgoing hero to: {result['archived']}")


def _cmd_show(manager, _args) -> None:
    print(manager.show_player())


def _cmd_set(manager, args) -> None:
    manager.set_fields(sheet_mod.fields_from_args(args),
                       {field: getattr(args, field) for field in OWNED if getattr(args, field) is not None})


def _cmd_alias(manager, args) -> None:
    from world_ids import change_aliases, print_aliases
    print_aliases(*change_aliases(manager.json_ops, "player", "", args.aliases, args.remove))


def _cmd_item(manager, args) -> None:
    if args.item_action == 'list':
        print("\n".join(manager.item_lines()))
    else:
        manager.item(args.item_action, *sheet_mod.item_words(args.item_action, args.words), args.concealed,
                     args.bonus, args.damage)


def _cmd_loot(manager, args) -> None:
    manager.apply_loot(args.items, args.credits)


def _cmd_credits(manager, args) -> None:
    manager.modify_credits(None if args.amount is None else _int(args.amount, "credits amount"))


def _cmd_award(manager, args) -> None:
    manager.award(args.size, args.reason)


def _cmd_grow(manager, args) -> None:
    manager.grow(args.attribute, args.skill, *args.perk)


def _cmd_kill(manager, args) -> None:
    from consequence_manager import print_fired
    print_fired(manager.kill_character(args.cause)['fired'])


def _cmd_xp(manager, args) -> None:
    manager.award_xp(_int(args.amount, "XP amount"), "correction", args.reason)


def _cmd_raise(manager, args) -> None:
    manager.raise_stat(args.kind, args.target)


def _cmd_perk(manager, args) -> None:
    manager.set_perk(args.perk, args.function)
