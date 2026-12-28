"""NPCs: their sheets in npcs.json (sheet.py's format, keyed by name).

Create them, fill in fields when play needs them, give them stats, usual places,
aliases and items, take them into the party, kill them. What an NPC knows, feels
about the player, remembers or hides is not on the sheet: it is facts they hold
(`gm-note.sh ... --holders npc:<name>`), and `show` lists them.
"""

import contextlib
import io
from itertools import zip_longest
from typing import Any

import sheet as sheet_mod
from cli_output import Several
from entity_aliases import list_order, surname_order
from entity_manager import EntityManager, is_dead, is_party_member, npcs_usually_at
from game_time import stored_time
from note_manager import check_attitude
from validators import name_error, refused
from world_ids import WorldIds, needs_short_name


class NPCManager(EntityManager):
    """The active campaign's NPCs. What can't be done raises ValueError, and then nothing has changed."""

    # ---------- helpers ----------

    def _npcs(self) -> dict[str, Any]:
        return self.json_ops.load_json("npcs.json") or {}

    def _save(self, npcs: dict[str, Any]) -> None:
        self.json_ops.save_json("npcs.json", npcs)

    def key(self, name: str) -> str:
        """Their key in npcs.json, by any name they go by."""
        return WorldIds(self.json_ops).key(name, "npc")

    def _usual_places(self, locations) -> tuple[list[str], list[str]]:
        """(location keys, errors) for where an NPC is usually found."""
        ids = WorldIds(self.json_ops)
        keys, errors = [], []
        for raw in locations or []:
            cid, error = ids.resolve_as(raw, ("location",))
            if error:
                errors.append(f"{error} (a new place: gm-location.sh add \"<name>\" \"<where>\" --exit \"<place>\" \"<how>\" first)")
            elif cid[9:] not in keys:
                keys.append(cid[9:])
        return keys, errors

    # ---------- creating ----------

    def _name_errors(self, name: str, aliases: list[str], another: bool) -> list[str]:
        """What is wrong with a new person's names: one of these letters, one that is taken, one so
        close to somebody on record that it may be them (unless `another`)."""
        from world_ids import close_name_refusal
        if name in self._npcs():
            return [f'{name} is on record already. What is missing: bash tools/gm-npc.sh set "{name}" --<field> "..."']
        ids = WorldIds(self.json_ops)
        errors = [ids.check_alias(a, f"npc:{name}") for a in aliases]
        errors.append(name_error(name))
        if not another:
            errors.append(close_name_refusal(ids.close_names(name, "npc"), "npc", name))
        return [e for e in errors if e]

    def _like_another(self, name: str, sheet: dict) -> str:
        """Why a new person reads like one who exists, once play has begun ('' if
        they don't)."""
        from embedding_store import npc_text
        from recall import close_in_meaning, meaning_refusal
        hit = close_in_meaning(self.json_ops, "npc", npc_text(name, sheet))
        return meaning_refusal("npc", name, hit) if hit else ""

    @staticmethod
    def _new_sheet(name: str, fields: dict[str, str], aliases: list[str], places: list[str]) -> tuple[dict[str, Any], list[str]]:
        """(the sheet of a new person, what is wrong with it)."""
        sheet = sheet_mod.blank("npc", name)
        try:
            sheet_mod.set_fields(sheet, fields)
            if aliases:
                sheet["identity"]["aliases"] = list(dict.fromkeys(aliases))
            sheet["places"] = {"usual": places}
            sheet_mod.check(sheet, "npc")
        except sheet_mod.SheetError as problem:
            return sheet, [str(problem)]
        if any(sheet.get(sec) for sec in ("look", "personality")) or set(sheet["identity"]) - {"name", "aliases"}:
            return sheet, []
        return sheet, [f"Say who {name} is in at least one field: a role (\"a fixer\"), or e.g. --fears, "
                       f"--background, --physique."]

    def create_npc(self, name: str, role: str = "", attitude: str | None = None,
                   locations=None, nowhere: bool = False, aliases=None,
                   fields: dict[str, str] | None = None, another: bool = False) -> str:
        """Create an NPC sheet. Returns their name.

        A sheet can start as a sketch: a name and any few fields (a role, a
        fear), filled in when play needs the person. At least one field
        is needed, so the record says who they are.

        `role`: who they are in a few words. `attitude`: their attitude towards
        the player at first, as one or more adjectives ("wary", "fond,
        exasperated"), or nothing for someone who has none; it becomes a fact
        they hold about the player, not a field (check_attitude). `locations`:
        where they are usually found (known places), if anywhere; `nowhere` says
        so explicitly. `aliases`: shorter names the story will use, each checked.
        `fields`: any further text fields by flag name (sheet.TEXT_FIELDS), e.g.
        a fear, a look, the Big Five. A name close to an existing NPC's
        (world_ids.close_names) is refused unless `another` says it is someone else.
        """
        places, errors = self._usual_places(locations)
        if nowhere and places:
            errors.append("Give --location or --nowhere, not both.")
        aliases, dropped = WorldIds.drop_needless_aliases([a.strip() for a in aliases or [] if a.strip()], name)
        errors += self._name_errors(name, aliases, another)
        attitude, error = check_attitude(attitude)
        sheet, wrong = self._new_sheet(name, {**(fields or {}), **({"role": role} if role else {})}, aliases, places)
        errors += [*([error] if error else []), *wrong]
        if not errors and not another and (like := self._like_another(name, sheet)):
            errors = [like]                         # someone like this exists (recall.py)
        if errors:
            raise refused(errors)
        self._save({**self._npcs(), name: sheet})

        # One line. What is still missing is said where it is first needed: the
        # NPC card when they enter, the roll that needs stats.
        sketch = "" if sheet.get("look") or sheet.get("personality") else " (sketch)"
        feeling = f"; attitude {self._first_feeling(name, attitude)}" if attitude else ""
        print(f"[SUCCESS] Created NPC {name}{sketch}{feeling}")
        for note in dropped:
            print(f"[NOTE] {note}")
        if dropped and not aliases and needs_short_name(name):
            print(f"[NOTE] {name} has no short name now, and facts and triggers find people "
                  f"only by a name they know: bash tools/gm-npc.sh alias \"{name}\" "
                  f"\"<short name>\"")
        return name

    def _first_feeling(self, name: str, attitude: str) -> str:
        """How the NPC regards the player at first: an attitude (a flagged fact).
        Returns its id."""
        from note_manager import NoteManager
        return NoteManager(self.base_dir).set_attitude(name, attitude, "player")

    def all_along(self, name: str) -> list[str]:
        """Somebody new may have been here before they had a name (a lord in the gallery, a guard who was a
        mob): what has happened here since the scene began, with the command that tells them. The GM leaves out
        what they couldn't have noticed: no script can judge that. Not for someone usually found at another
        site."""
        import facts as fact_file
        import sites
        from factions import knows
        from note_manager import fact_line
        overview, npcs = self.json_ops.load_json("campaign-overview.json") or {}, self._npcs()
        scene, here = overview.get("scene") or {}, (overview.get("player_position") or {}).get("current_location") or ""
        usual = (npcs[name].get("places") or {}).get("usual") or []
        if scene.get("location") != here or usual and not any(sites.same_site(where, here) for where in usual):
            return []
        seen = [f for f in fact_file.since(self.json_ops, scene.get("after"), here)
                if f.get("holders") and not knows(f"npc:{name}", f["holders"], npcs)]
        return [f"[CHECK] Was {name} here all along? Then tell them what has happened since the scene began, "
                f"but for what they couldn't have noticed:", *(f"  {fact_line(f)}" for f in seen),
                f"  bash tools/gm-note.sh tell {' '.join(f['id'] for f in seen)} \"{name}\""] if seen else []

    # ---------- changing ----------

    def set_fields(self, name: str, values: dict[str, str]) -> list[str]:
        """Text fields of the sheet, by flag name. Returns the names of those that changed."""
        key, npcs = self.key(name), self._npcs()
        if not values:
            raise ValueError(f"Give at least one field (fields: {', '.join(sheet_mod.TEXT_FIELDS)}).")
        changed = sheet_mod.set_fields(npcs[key], values)
        sheet_mod.check(npcs[key], "npc")
        self._save(npcs)
        print(f"[SUCCESS] {key}: set {', '.join(changed)}")
        return changed

    def set_stats(self, name: str, attrs=None, skills=None, remove_skills=None,
                  wounds: int | None = None) -> dict[str, Any]:
        """Set or update an NPC's stats (attributes, skills, wounds), checked
        (stat_block.py). Merges into what is there. Returns {"name", "entry",
        "warnings"}."""
        from stat_block import check, merged
        key, npcs = self.key(name), self._npcs()
        entry = merged(npcs[key], attrs, skills, remove_skills, wounds)
        warnings = check(entry, self.campaign_dir)
        if attrs or skills or remove_skills or wounds is not None:
            npcs[key] = entry
            self._save(npcs)
        return {"name": key, "entry": entry, "warnings": warnings}

    def tag_location(self, name: str, *locations: str, remove=()) -> list[str]:
        """Add usual places, and take off those in `remove`. Returns those they have now."""
        key, npcs = self.key(name), self._npcs()
        usual = sheet_mod.section(npcs[key], "places").setdefault("usual", [])
        places, errors = self._usual_places(locations)
        gone, more = self._usual_places(remove)
        errors += more
        if strange := [p for p in gone if p not in usual]:
            errors.append(f"{key} has no usual place {', '.join(repr(p) for p in strange)}; "
                          f"usually found: {', '.join(usual) or 'nowhere yet'}")
        if errors or not (places or gone):
            raise refused(errors or ["Give at least one place, or --remove <place>."])
        now = [p for p in dict.fromkeys([*usual, *places]) if p not in gone]
        npcs[key]["places"]["usual"] = now
        self._save(npcs)
        print(f"[SUCCESS] {key} usually found: {', '.join(now) or 'nowhere (no usual place left)'}"
              + (" (no change)" if now == usual else ""))
        return now

    def item(self, name: str, action: str, place: str | None = None,
             item_name: str | None = None, concealed: bool = False, bonus: int | None = None,
             damage: int | None = None) -> None:
        """add ("<name>: <note>", to gear or inventory, with a weapon's numbers) or remove (by name)."""
        key, npcs = self.key(name), self._npcs()
        if action == "add":
            entry = sheet_mod.add_item(npcs[key], place, sheet_mod.new_item(item_name, concealed, bonus, damage))
            done = f"Added \"{entry['name']}\" to {key}'s {place}"
        else:
            entry = sheet_mod.remove_item(npcs[key], item_name, place)
            done = f"Removed \"{entry['name']}\" from {key}'s {entry['place']}"
        self._save(npcs)
        print(f"[SUCCESS] {done}")

    def kill_npc(self, name: str, cause: str | None = None, **fact) -> dict[str, Any]:
        """Mark an NPC dead, record the death as a fact, and fire the on_death
        consequences waiting for it. Refuses an NPC who is already dead, so
        on_death fires only once. A dead NPC is no longer present anywhere. Returns
        {"name", "fact": its id, "fired": the consequences, "lines": what else to say}.

        `fact`: where, when and who knows, as for any fact (NoteManager.add_fact:
        at, nowhere, when, holders, secret, also). By default here, now, the people
        present; a death elsewhere or earlier says so. The death fact is recorded
        first: if it is refused, nobody dies. A cover story ("old age" for a
        poisoning) is a wrong version of this fact, recorded with gm-note.sh."""
        from aims import drop_steps
        from consequence_manager import ConsequenceManager
        from scene_manager import SceneManager
        key = self.key(name)
        if is_dead(self._npcs()[key]):
            raise ValueError(f"{key} is already dead")
        fact_id, lines = self._death_fact(key, cause, fact)
        import facts as fact_file
        entry = fact_file.by_id(fact_file.load(self.json_ops), fact_id) or {}
        npcs = self._npcs()
        status = sheet_mod.section(npcs[key], "status")
        status.update({'state': 'dead', 'died_at': self.get_timestamp()})
        game_time = entry.get('game_time') or stored_time(self.json_ops)
        if game_time:
            status['died_game_time'] = game_time
        if cause:
            status['cause'] = cause
        status['death_fact'] = fact_id
        status.pop('party_member', None)
        self._save(npcs)
        SceneManager(self.base_dir).leave([key], strict=False)
        if plans := drop_steps(self.json_ops, f"npc:{key}"):
            lines.append(f"[NOTE] What {key} was about to do no longer comes: {plans}")
        fired = ConsequenceManager(self.base_dir).fire_event(
            'on_death', f"npc:{key}", f"{key} died" + (f" ({cause})" if cause else ""))
        return {'name': key, 'fact': fact_id, 'fired': fired, 'lines': lines}

    def _death_fact(self, key: str, cause: str | None, fact: dict[str, Any]) -> tuple[str, list[str]]:
        """The fact of a death: (its id, what is said about it)."""
        from note_manager import NoteManager
        notes = NoteManager(self.base_dir)
        if fact.get("holders") is None and not fact.get("secret"):
            holders, errors = notes._holders(None, False, fact.pop("also", None))
            if errors:
                raise refused(errors)
            fact["holders"] = [h for h in holders if h != f"npc:{key}"]      # the dead don't hold their own death
        report = io.StringIO()
        with contextlib.redirect_stdout(report):
            fact_id = notes.add_fact(f"{key} died" + (f": {cause}" if cause else "."),
                                     first_line=False, unaware=(f"npc:{key}",), **fact)
        return fact_id, report.getvalue().splitlines()

    # ---------- the party ----------

    def set_party(self, name: str, member: bool) -> None:
        """They join the party, or leave it."""
        key, npcs = self.key(name), self._npcs()
        if member and is_dead(npcs[key]):
            raise ValueError(f"{key} is dead")
        status = sheet_mod.section(npcs[key], "status")
        if bool(status.get("party_member")) == member:
            print(f"[SUCCESS] Nothing to do: {key} is {'already' if member else 'not'} a party member")
            return
        if member:
            status["party_member"] = True
        else:
            status.pop("party_member", None)
        self._save(npcs)
        print(f"[SUCCESS] {key} " + ("joined the party: present wherever the player is"
                                     if member else "left the party"))

    def get_party_members(self) -> dict[str, dict]:
        return {k: v for k, v in self._npcs().items() if is_party_member(v)}

    # ---------- showing ----------

    def show(self, name: str) -> str:
        """The whole sheet, readable, plus what they know and feel about the player."""
        key = self.key(name)
        npc = self._npcs()[key]
        lines = [f"=== {key} ==="]
        if sheet_mod.aliases(npc):
            lines.append(f"also called: {', '.join(sheet_mod.aliases(npc))}")
        from factions import known
        lines += sheet_mod.describe(npc, {fid: f.get("name", fid) for fid, f in known(self.json_ops).items()})
        import body
        lines += body.on_record(npc)
        lines += sheet_mod.to_give(key, npc)
        if is_party_member(npc):
            lines.append("party member")
        import aims
        from facts import is_state, load
        from note_manager import NoteManager, fact_line
        notes = NoteManager(self.base_dir)
        known = [f for f in notes.find(held_by=[f"npc:{key}"], about=["player"]) if not is_state(f)]
        feelings = notes.attitudes(key)
        for whom, f in feelings.items():
            towards = "the player" if whom == "player" else whom.partition(":")[2]
            lines.append(f"attitude towards {towards}: {f['fact']} ({f['id']})")
        if aim := aims.current(load(self.json_ops)).get(f"npc:{key}"):
            first, *rest = aims.lines(self.json_ops, aim)
            lines += [f"aim: {first}", *rest]
        if known:
            lines.append("what they know and feel about the player (newest first):")
            lines += [f"  {fact_line(f)}" for f in known[:8]]
        return "\n".join(lines)

    def list_npcs(self, place: str | None = None) -> dict[str, dict]:
        """Every NPC, or those usually found at a place (a site: in its locations too)."""
        if not place:
            return self._npcs()
        return npcs_usually_at(self._npcs(), WorldIds(self.json_ops).key(place, "location"))


def list_lines(npcs: dict[str, Any], factions: dict[str, Any]) -> list[str]:
    """The NPCs as a list, by surname, each under the faction they belong to (`factions`:
    {id: record}; by name, those in none last); just the list if none of them is in one.
    Someone in several stands once, under the first open one, the others on their line; a
    secret membership is marked."""
    from factions import memberships

    def named(fid: str) -> str:
        return (factions.get(fid) or {}).get("name", fid)
    groups: dict[str, list[str]] = {}
    for name in sorted(npcs, key=surname_order):
        npc = npcs[name]
        joined = sorted(memberships(npc), key=lambda m: bool(m.get("secret")))    # open first
        role = sheet_mod.get(npc, "identity", "role", "")
        line = name + (" (secret member: only its members know)"
                       if joined and joined[0].get("secret") else "")
        line += " (dead)" if is_dead(npc) else ""
        line += " (in the party)" if is_party_member(npc) else ""
        line += f" - {role}" if role else ""
        also = [named(m["id"]) + (" (secret: only its members know)" if m.get("secret") else "")
                for m in joined[1:]]
        line += f"; also in {', '.join(also)}" if also else ""
        groups.setdefault(joined[0]["id"] if joined else "", []).append(line)
    alone = groups.pop("", [])
    if not groups:
        return alone
    lines = []
    for fid in sorted(groups, key=lambda f: list_order(named(f))):
        lines += [f"{named(fid)}:", *(f"  {line}" for line in groups[fid])]
    return lines + (["No faction:", *(f"  {line}" for line in alone)] if alone else [])


def _faction_ids(manager, open_ones, secret_ones) -> list[tuple[str, bool]]:
    """(faction id, secret) for gm-npc.sh create's --faction flags."""
    from factions import FactionManager
    m = FactionManager(manager.json_ops)
    return [(m.key(f), False) for f in open_ones] + [(m.key(f), True) for f in secret_ones]


def _was_an_enemy(args):
    """The fight that `create --was` takes someone from, checked before anything is made; None
    without it."""
    if not args.was and not args.remembers:
        return None
    from combat_manager import CombatManager
    fight = CombatManager()
    if not (args.was and str(args.remembers or "").strip()):
        raise ValueError("--was and --remembers go together: who they were in the fight, and what the character "
                         "did to them.")
    fight.nameless(args.was)
    return fight


def _join(manager, name: str, joins) -> None:
    from factions import FactionManager, print_join
    m = FactionManager(manager.json_ops)
    for fid, secret in joins:
        print_join(m.join(fid, f"npc:{name}", secret or None), secret)
    for note in m.notes:
        print(f"[NOTE] {note}")


def death_fact(args) -> dict[str, Any]:
    """The kill command's where, when and who knows, for the death fact."""
    return {k: v for k, v in {"at": args.at, "nowhere": args.nowhere, "when": args.when,
                              "holders": args.holders, "also": args.also,
                              "secret": args.secret}.items() if v}


def _cmd_create(manager: NPCManager, args) -> None:
    from world_ids import short_name_example
    if args.aliases and args.no_alias:
        raise ValueError("Give --alias or --no-alias, not both.")
    if not args.aliases and not args.no_alias and needs_short_name(args.name):
        raise ValueError(f"'{args.name}' needs --alias: the shorter name the story will use (e.g. --alias "
                         f"\"{short_name_example(args.name)}\"), since facts, triggers and rolls find people only by "
                         f"a name they know. Never a family name others share. If there is none: --no-alias.")
    fields = sheet_mod.fields_from_args(args)
    if refusal := sheet_mod.habits_given(fields):
        raise ValueError(refusal)
    joins = _faction_ids(manager, args.faction, args.secret_factions)   # checked first
    fight = _was_an_enemy(args)
    manager.create_npc(args.name, args.role, args.attitude, locations=args.locations, nowhere=args.nowhere,
                       aliases=args.aliases, fields=fields, another=args.another)
    _join(manager, args.name, joins)
    for line in fight.becomes(args.was, args.name, args.remembers) if fight else manager.all_along(args.name):
        print(line)


def _cmd_aim(manager: NPCManager, args) -> None:
    """Record what someone is after now, or show it; without a name, everyone's."""
    import aims
    if not args.name:
        import cast
        import scribe
        import weave
        ends = "When the session ends, before your farewell"
        print("\n".join([*aims.everyone(manager.json_ops), *cast.do_line(manager.json_ops, ends),
                         *weave.do_line(manager.json_ops, ends), *scribe.do_line(manager.json_ops, ends)]))
    elif args.text:
        _set_aim(manager, args)
    elif args.steps or args.times:
        raise ValueError("Say what they want first: gm-npc.sh aim \"<name>\" \"<what they want>\" --step ….")
    else:
        import facts as fact_file
        aim = aims.current(fact_file.load(manager.json_ops)).get(f"npc:{manager.key(args.name)}")
        print("\n".join(aims.lines(manager.json_ops, aim)) if aim else "No aim recorded.")


class _OfStep(Several):
    """An option that belongs to the --step it follows: its values, each with the number of that step."""

    def __call__(self, parser, namespace, values, option_string=None):
        super().__call__(parser, namespace, [(max(len(namespace.steps) - 1, 0), value) for value in values], option_string)


def _set_aim(manager: NPCManager, args) -> None:
    import aims
    from time_manager import parse_duration, parse_time
    times = [parse_time(when) if at else parse_duration(when) for at, when in args.times]
    reports = {n: ([fact for of, fact in args.tell if of == n], [who for of, who in args.to if of == n])
               for n in {of for of, _ in (*args.tell, *args.to)}}
    done = aims.set_aim(manager.json_ops, args.name, args.text,
                        list(zip_longest(args.steps, times)), plots=args.plots, reports=reports)
    print(f"[SUCCESS] Recorded aim {done['fact']}")
    for step in done["steps"]:
        stops = "; it names the character, so time stops for it" if step["id"] in done["stops"] else ""
        print(f"  by {step['by']}: {step['id']} (clock {step['clock']}){stops}")
    if done["dropped"]:
        print(f"[NOTE] No longer comes: {done['dropped']}")


SECRETS_HELP = """gm-npc.sh secrets <<'EOF'
{
  "private": [{"who": "<npc>", "fact": "<what they keep to themselves>",
               "at": "<a place on record, if it can be found at one>", "also": ["<who else is in on it>"],
               "noticed": [{"fact": "<what somebody has seen or heard of it>", "truth": "partial|wrong",
                            "holders": "street|npc:<name>|faction:<name>"}]}],
  "ties": [{"between": ["<npc>", "<npc>"], "fact": "<what is or was between them>",
            "also": ["<who else knows it: street, npc:<name>, faction:<name>>"],
            "regards": {"<npc>": "<adjectives>", "<npc>": "<adjectives>"}}]
}
EOF
"at" and "also" may be left out: without "also" only the one, or the two, know of it, and it is sealed.
"truth" is left out when what somebody noticed is so."""


def build_parser():
    from cli_output import JSON_AFTER, Parser
    from stat_block import add_stat_options
    parser = Parser(
        "gm-npc.sh", "NPCs: everyone in the world but the character.", manager=NPCManager,
        notes="What an NPC knows, feels, remembers or hides is not on the sheet: it is facts they hold "
              "(gm-note.sh ... --holders npc:<name>). Who is here now: gm-scene.sh.")
    sub = parser.add_subparsers(dest='action')
    p = sub.add_parser(
        'create', run=_cmd_create, help="a new NPC; a name and one field are enough",
        description="A new NPC. A name and one field are enough (a role, a fear): a sketch, "
                    "filled in when play needs it.",
        notes='gm-npc.sh create "Mother Sable" "runs the ferry" "fond, wary" --location "The Quay" '
              "--alias Sable")
    p.add_argument('name', help="their name")
    p.add_argument('role', nargs='?', default='', help="who they are, in a few words")
    p.add_argument('attitude', nargs='?',
                   help='how they regard the character: one or more adjectives, comma separated ("wary", '
                        '"fond, exasperated"), never a sentence; left out if they have none. It becomes a '
                        "fact they hold")
    p.add_argument('--location', action='append', dest='locations', metavar="place",
                   help="where they are usually found")
    p.add_argument('--nowhere', action='store_true', help="no usual place")
    p.add_argument('--alias', action='append', dest='aliases', metavar="name",
                   help="a shorter name; a name of several words needs one")
    p.add_argument('--no-alias', action='store_true', dest='no_alias',
                   help="a name of several words has no shorter one")
    p.add_argument('--faction', action='append', default=[], help="a faction they belong to")
    p.add_argument('--secret-faction', action='append', default=[], dest='secret_factions', metavar="faction",
                   help="a faction they belong to in secret: only its members know")
    p.add_argument('--another', action='store_true', help="someone else, though they read like an NPC on record")
    group = p.add_options("[--was <enemy> --remembers <text>]",
                          "An enemy who had no name in the fight that is on, or in the last one, and won't forget "
                          "the character. They keep the stats of their kind, their side and their wounds. One for "
                          "each fight at most:")
    group.add_argument('--was', metavar="enemy", help='their line in the fight ("street thug 2")')
    group.add_argument('--remembers', metavar="text",
                       help="what the character did to them, by name: a fact only they hold")
    sheet_mod.add_field_flags(p, habits=False)
    p = sub.add_parser('set', run=_cmd_set, help="fill in or change fields of the sheet")
    p.add_argument('name', help="who")
    sheet_mod.add_field_flags(p)
    p = sub.add_parser('attitude', run=_cmd_attitude, help="how they regard the character, or another NPC, now",
                       description="How they regard the character, or another NPC, now: the newest counts. "
                                   "What caused it is a fact of its own. Without adjectives: show it.")
    p.add_argument('name', help="who")
    p.add_argument('adjectives', nargs='?', help='one or more, comma separated ("fond, exasperated")')
    p.add_argument('--towards', metavar="npc", default='player', help="whom, if not the character")
    p = sub.add_parser('aim', run=_cmd_aim, help="what they are after now, and the one or two steps they take next",
                       description="What they are after now, in their actor's words, and the one or two steps they "
                                   "take next. A fact only they hold; the newest counts. A step is a clock: "
                                   "it happens off-screen when it is due, unless it names the character "
                                   "(then time stops for it). A new aim takes the steps away that haven't come "
                                   "yet. Without the text: show it; without a name: everyone's.",
                       notes='gm-npc.sh aim "Hessa Tolland" "Hessa wants the copper on record under her crews\' '
                             'names." --step "Hessa goes round the other crew leads and tells them where to look." '
                             '--due "2189-06-18 18:00" --step "Hessa puts the list on the shift lead\'s desk." '
                             '--due "2189-06-20 07:00"')
    p.add_argument('name', nargs='?', help="who")
    p.add_argument('text', nargs='?', metavar="aim", help="what they want, by name and in the third person")
    group = p.add_options("[--step <what they do> --due <time>]...",
                          "What they do about it, one or two steps, each with its time, in the same order:")
    group.add_argument('--step', dest='steps', action='append', metavar="what they do", default=[], help="a step")
    group.add_argument('--due', dest='times', action='append', metavar="time", default=[],
                       type=lambda when: (True, when), help='when it comes: "YYYY-MM-DD HH:MM"')
    group.add_argument('--due-in', dest='times', action='append', metavar="duration", default=[],
                       type=lambda when: (False, when), help="or how long from now (3d, 12h)")
    group = p.add_options("[--tell <fact id>... --to <holder>...]",
                          "What they tell in a step, after that --step; it happens off-screen, whomever it names:")
    group.add_argument('--tell', action=_OfStep, metavar="fact id", default=[], help="a recorded fact they know")
    group.add_argument('--to', action=_OfStep, metavar="holder", default=[], help="who learns it (faction:<id>, npc:<name>)")
    p.add_argument('--plot', action='append', dest='plots', metavar="plot", help="a plot it belongs to")
    p = sub.add_parser('stats', run=_cmd_stats, help="attributes, skills and wounds: set them, or show them")
    p.add_argument('name', help="who")
    add_stat_options(p)
    p.add_argument('--remove-skill', dest='remove_skill', action='append', metavar="skill", default=[],
                   help="a skill they don't list any more")
    p = sub.add_parser('alias', run=_cmd_alias, help="shorter names")
    p.add_argument('name', help="who")
    p.add_argument('aliases', nargs='*', metavar="name", help="each to add")
    p.add_argument('--remove', action='append', metavar="name", default=[], help="one to take off")
    p = sub.add_parser('tag-location', run=_cmd_tag_location, help="where they are usually found")
    p.add_argument('name', help="who")
    p.add_argument('locations', nargs='*', metavar="place", help="each to add, on record")
    p.add_argument('--remove', action='append', metavar="place", default=[], help="one where they aren't any more")
    p = sub.add_parser('item', run=_cmd_item, help="what they carry")
    p.add_argument('name', help="who")
    p.add_argument('item_action', choices=['add', 'remove'], help="they have it, or don't any more")
    p.add_argument('words', nargs='+', metavar="[gear|inventory] <item>",
                   help='add: where they keep it and "<name>: <note>" (gear "slim pistol: two shots left"); '
                        "remove: its name. gear: worn or within reach; inventory: packed away")
    p.add_argument('--concealed', action='store_true', help="hidden on them")
    sheet_mod.add_weapon_flags(p)
    p = sub.add_parser('kill', run=_cmd_kill, help="they die: a fact, and what waited for their death",
                       description="They die. The death is a fact, by default here, now and known to the "
                                   "people present, and the consequences waiting for it fire.")
    p.add_argument('name', help="who")
    p.add_argument('--cause', metavar="text", help='how, without "died" ("in his sleep", "shot on the Spine")')
    where = p.add_mutually_exclusive_group()
    where.add_argument('--at', metavar="place", help="where it happened, if not here")
    where.add_argument('--nowhere', action='store_true', help="nowhere in particular")
    p.add_argument('--when', metavar="time", help='when, if earlier than now: "YYYY-MM-DD HH:MM"')
    knows = p.add_mutually_exclusive_group()
    knows.add_argument('--holders', action='append', metavar="holder",
                       help="who knows of it, instead of the people present")
    knows.add_argument('--also', action='append', metavar="holder", help="who else knows of it")
    knows.add_argument('--secret', action='store_true', help="nobody knows of it yet")
    for action, how in (('promote', "they join the party: present wherever the character is"),
                        ('demote', "they leave the party")):
        p = sub.add_parser(action, run=_cmd_party_member, help=how)
        p.add_argument('name', help="who")
    p = sub.add_parser('show', run=_cmd_show, help="the whole sheet, and what they know and feel about the character")
    p.add_argument('names', nargs='+', metavar="npc", help="who")
    p = sub.add_parser('mind', run=_cmd_mind, help="the world as they know it, for the one who plays them",
                       description="The world as they know it: who they are, all they know, what they "
                                   "believe wrongly as if it were so, and the place as they see it. Read "
                                   "by the actor who plays them, never by you: it says nothing of what "
                                   "they don't know, nor who else is here.")
    p.add_argument('name', help="who")
    p = sub.add_parser('cast', run=_cmd_cast, help="what is on record of the people, for the agent who gives them their secrets",
                       description="What is on record of those who have nothing of their own yet, sealed facts "
                                   "too, and who else there is; or everything on one person. Read by the agent "
                                   "who gives the cast what they keep to themselves, never by you.")
    p.add_argument('name', nargs='?', default="", help="one person")
    p = sub.add_parser('secrets', run=_cmd_secrets, help="what people keep to themselves, and what ties them, from the agent who gives it",
                       description="What people keep to themselves, sealed, and what ties them to each other. "
                                   "Written by the agent who gives the cast their secrets.", notes=SECRETS_HELP)
    p.add_argument('given', nargs='?', metavar="JSON", default="-", help=JSON_AFTER)
    p = sub.add_parser('list', run=_cmd_list, help="every NPC, by faction and then by surname")
    p.add_argument('--location', metavar="place", help="only those usually found there")
    sub.add_parser('party', run=_cmd_party, help="who is in the party")
    return parser


def book_lines(manager: "NPCManager", name: str) -> list[str]:
    """What the source book says of someone, in a campaign made from one (/import)."""
    import book_search
    if not book_search.has_book(manager.campaign_dir):
        return []
    try:
        found = book_search.passages(manager.campaign_dir, f"{name} personality dialogue background")
    except book_search.BookError as error:
        return ["", f"What the book says of them can't be looked up: {error}"]
    return ["", "What the book says of them:", *(f"  | {book_search.excerpt(p['text'])}" for p in found)]


def _cmd_set(manager, args) -> None:
    manager.set_fields(args.name, sheet_mod.fields_from_args(args))


def _cmd_attitude(manager, args) -> None:
    from note_manager import NoteManager, fact_text
    notes = NoteManager(manager.base_dir)
    if args.adjectives is not None:
        print(f"[SUCCESS] Recorded attitude {notes.set_attitude(args.name, args.adjectives, args.towards)}")
        return
    player = sheet_mod.name(notes.json_ops.load_json("character.json") or {}) or "the player"
    feelings = notes.attitudes(args.name).values()
    print("\n".join(f"{f['id']} {fact_text(f, player)}" for f in feelings) or "No attitude recorded.")


def _cmd_stats(manager, args) -> None:
    from stat_block import describe, not_ready, parse_pairs
    result = manager.set_stats(args.name, parse_pairs(args.attr, 'attr'), parse_pairs(args.skill, 'skill'),
                               args.remove_skill, args.wounds)
    if not (args.attr or args.skill or args.remove_skill or args.wounds is not None):
        print(describe(result['name'], {"stats": result['entry'].get("stats"), "body": result['entry'].get("body")}))
        return
    print("\n".join([f"[SUCCESS] Stats of {result['name']} set",
                     *(f"[NOTE] {line}" for line in not_ready(result['name'], result['entry'], "gm-npc.sh")),
                     *(f"[CHECK] {w}" for w in result['warnings'])]))


def _cmd_alias(manager, args) -> None:
    from world_ids import change_aliases, print_aliases
    print_aliases(*change_aliases(manager.json_ops, "npc", args.name, args.aliases, args.remove))


def _cmd_tag_location(manager, args) -> None:
    manager.tag_location(args.name, *args.locations, remove=args.remove)


def _cmd_item(manager, args) -> None:
    manager.item(args.name, args.item_action, *sheet_mod.item_words(args.item_action, args.words), args.concealed,
                 args.bonus, args.damage)


def _cmd_kill(manager, args) -> None:
    from antagonist import find, next_step
    from consequence_manager import print_fired
    from factions import succession
    done = manager.kill_npc(args.name, args.cause, **death_fact(args))
    print("\n".join([f"[SUCCESS] {done['name']} is dead ({done['fact']})", *done['lines'],
                     *(f"[NOTE] {note}" for note in succession(manager.json_ops, f"npc:{done['name']}"))]))
    print_fired(done['fired'])
    if (find(manager.json_ops) or ("", ""))[1] == done['name']:
        print("\n".join(next_step(manager.json_ops)))


def _cmd_party_member(manager, args) -> None:
    manager.set_party(args.name, args.action == 'promote')


def _cmd_show(manager, args) -> int:
    from cli_output import show_each
    return show_each(args.names, lambda name: "\n".join([manager.show(name), *book_lines(manager, name)]))


def _cmd_mind(manager, args) -> None:
    from mind import mind
    key = manager.key(args.name)
    if is_dead(manager._npcs()[key]):
        raise ValueError(f"{key} is dead: nobody plays them any more.")
    print(mind(manager.json_ops, key))


def _cmd_cast(manager, args) -> None:
    from cast import view
    print(view(manager.json_ops, manager.key(args.name) if args.name else ""))


def _cmd_secrets(manager, args) -> None:
    from cast import give
    from cli_output import json_input
    people, ties = give(manager.json_ops, json_input(args.given, "the secrets"))
    print(f"[SUCCESS] Recorded something of their own for {len(people)}, and {ties} ties")


def _cmd_list(manager, args) -> None:
    from factions import known
    lines = list_lines(manager.list_npcs(args.location), known(manager.json_ops))
    print("\n".join(lines) or ("No NPC is usually found there." if args.location else "No NPCs yet."))


def _cmd_party(manager, _args) -> None:
    print(", ".join(manager.get_party_members()) or "No party members.")
