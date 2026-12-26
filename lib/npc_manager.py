#!/usr/bin/env python3
"""NPCs: their sheets in npcs.json (sheet.py's format, keyed by name).

Create them, fill in fields when play needs them, give them stats, usual places,
aliases and items, take them into the party, kill them. What an NPC knows, feels
about the player, remembers or hides is not on the sheet: it is facts they hold
(`gm-note.sh ... --holders npc:<name>`), and `show` lists them.
"""

import contextlib
import io
import sys
from itertools import zip_longest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import sheet as sheet_mod
from entity_aliases import list_order, surname_order
from entity_manager import EntityManager, is_dead, is_party_member, npcs_usually_at
from game_time import stored_time
from note_manager import check_attitude


class NPCManager(EntityManager):
    """The active campaign's NPCs."""

    def __init__(self, world_state_dir: str = None):
        super().__init__(world_state_dir)
        self.npcs_file = "npcs.json"

    # ---------- helpers ----------

    def _npcs(self) -> dict[str, Any]:
        return self._load_entities(self.npcs_file)

    def _save(self, npcs: dict[str, Any]) -> bool:
        return self._save_entities(self.npcs_file, npcs)

    def _npc_key(self, name: str) -> str:
        """The NPC's key through the shared resolver, or '' (error printed)."""
        from world_ids import WorldIds
        raw = str(name).strip()
        cid, error = WorldIds(self.json_ops).resolve(
            raw if raw.lower().startswith("npc:") else f"npc:{raw}")
        if error:
            print(f"[ERROR] {error}", file=sys.stderr)
            return ""
        return cid[4:]

    def _usual_places(self, locations) -> tuple:
        """(location keys, errors) for where an NPC is usually found."""
        from world_ids import WorldIds
        ids = WorldIds(self.json_ops)
        keys, errors = [], []
        for raw in locations or []:
            raw = str(raw).strip()
            cid, error = ids.resolve(raw if raw.lower().startswith("location:") else f"location:{raw}")
            if error:
                errors.append(f"{error} (a new place: gm-location.sh add \"<name>\" \"<where>\" --exit \"<place>\" \"<how>\" first)")
            elif cid[9:] not in keys:
                keys.append(cid[9:])
        return keys, errors

    # ---------- creating ----------

    def _like_another(self, name: str, sheet: dict) -> str:
        """Why a new person reads like one who exists, once play has begun ('' if
        they don't)."""
        from embedding_store import npc_text
        from recall import close_in_meaning, meaning_refusal
        hit = close_in_meaning(self.json_ops, "npc", npc_text(name, sheet))
        return meaning_refusal("npc", name, hit) if hit else ""

    def create_npc(self, name: str, role: str = "", attitude: str | None = None,
                   locations=None, nowhere: bool = False, aliases=None,
                   fields: dict[str, str] | None = None, another: bool = False, hint: bool = True) -> bool:
        """Create an NPC sheet. Returns True on success, False on failure (printed).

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
        `hint`: whether to point at what they may have witnessed here.
        """
        from world_ids import WorldIds, close_name_refusal
        places, errors = self._usual_places(locations)
        aliases, dropped = WorldIds.drop_needless_aliases([a.strip() for a in aliases or [] if a.strip()],
                                                   name)
        ids = WorldIds(self.json_ops)
        errors += [e for a in aliases if (e := ids.check_alias(a, f"npc:{name}"))]
        if nowhere and places:
            errors.append("Give --location or --nowhere, not both.")
        valid, error = self.validators.validate_name(name)
        if not valid:
            errors.append(error)
        if self._entity_exists(self.npcs_file, name):
            errors.append(f"NPC {name} already exists")
        attitude, error = check_attitude(attitude)
        if error:
            errors.append(error)
        if not another and not self._entity_exists(self.npcs_file, name):
            refusal = close_name_refusal(ids.close_names(name, "npc"), "npc", name)
            if refusal:
                errors.append(refusal)
        sheet = sheet_mod.blank("npc", name)
        try:
            sheet_mod.set_fields(sheet, dict(fields or {}, **({"role": role} if role else {})))
            if aliases:
                sheet["identity"]["aliases"] = list(dict.fromkeys(aliases))
            sheet["places"] = {"usual": places}
            sheet_mod.check(sheet, "npc")
            if not any(sheet.get(sec) for sec in ("look", "personality")) and \
                    set(sheet["identity"]) <= {"name", "aliases"}:
                errors.append(f"Say who {name} is in at least one field: a role (\"a fixer\"), "
                              f"or e.g. --fears, --background, --physique.")
        except sheet_mod.SheetError as problem:
            errors.append(str(problem))
        if not errors and not another:            # someone like this exists (recall.py)
            errors = [e for e in [self._like_another(name, sheet)] if e]
        if errors:
            for error in errors:
                print(f"[ERROR] {error}", file=sys.stderr)
            return False
        if not self._add_entity(self.npcs_file, name, sheet):
            return False

        # One line. What is still missing is said where it is first needed: the
        # NPC card when they enter, the roll that needs stats.
        sketch = "" if sheet.get("look") or sheet.get("personality") else " (sketch)"
        feeling = f"; attitude {self._first_feeling(name, attitude)}" if attitude else ""
        print(f"[SUCCESS] Created NPC {name}{sketch}{feeling}")
        for note in dropped:
            print(f"[NOTE] {note}")
        from world_ids import needs_short_name
        if dropped and not aliases and needs_short_name(name):
            print(f"[NOTE] {name} has no short name now, and facts and triggers find people "
                  f"only by a name they know: bash tools/gm-npc.sh alias \"{name}\" "
                  f"\"<short name>\"")
        if hint:
            self._witness_hint(name)
        return True

    def _first_feeling(self, name: str, attitude: str) -> str:
        """How the NPC regards the player at first: an attitude (a flagged fact).
        Returns its id."""
        from note_manager import NoteManager
        return NoteManager(self.base_dir).set_attitude(name, attitude, "player")

    def _witness_hint(self, name: str) -> None:
        """A new NPC may have seen what happened here before they had a name (Lord
        Thane in the gallery, a guard who was a mob): point at gm-note.sh witness
        when facts were recorded at the current location. Not for someone usually
        found at another site."""
        import sites
        from note_manager import NoteManager
        try:
            notes = NoteManager(self.base_dir) if self.base_dir else NoteManager()
            place, _ = notes._where()
            here = notes.find(at=place) if place else []
        except (RuntimeError, ValueError):
            return
        usual = ((self._npcs().get(name) or {}).get("places") or {}).get("usual") or []
        elsewhere = usual and not any(sites.same_site(where, place) for where in usual)
        if here and not elsewhere:
            print(f"[CHECK] Was {name} here for what happened before ({len(here)} fact(s) at "
                  f"{place[9:]})? bash tools/gm-note.sh witness \"{name}\" [--from \"YYYY-MM-DD HH:MM\"] "
                  f"(--dry-run to see what they would learn)")

    # ---------- changing ----------

    def set_fields(self, name: str, values: dict[str, str]) -> bool:
        key = self._npc_key(name)
        if not key:
            return False
        if not values:
            print(f"[ERROR] Give at least one field (fields: {', '.join(sheet_mod.TEXT_FIELDS)}).", file=sys.stderr)
            return False
        npcs = self._npcs()
        try:
            changed = sheet_mod.set_fields(npcs[key], values)
            sheet_mod.check(npcs[key], "npc")
        except sheet_mod.SheetError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            return False
        if not self._save(npcs):
            return False
        print(f"[SUCCESS] {key}: set {', '.join(changed)}")
        return True

    def set_stats(self, name: str, attrs=None, skills=None, remove_skills=None,
                  wounds: int | None = None) -> dict[str, Any]:
        """Set or update an NPC's stats (attributes, skills, wounds), checked
        (stat_block.py). Merges into what is there. Returns {"name", "entry",
        "warnings"}; raises stat_block.StatError, or ValueError for an unknown NPC."""
        from stat_block import check, merged
        key = self._find_entity_name(self.npcs_file, name)
        if not key:
            raise ValueError(f"NPC '{name}' not found")
        npcs = self._npcs()
        entry = merged(npcs[key], attrs, skills, remove_skills, wounds)
        warnings = check(entry, self.campaign_dir)
        if attrs or skills or remove_skills or wounds is not None:
            npcs[key] = entry
            self._save(npcs)
        return {"name": key, "entry": entry, "warnings": warnings}

    def tag_location(self, name: str, *locations: str) -> bool:
        """Add usual places (known locations only, close matches suggested)."""
        key = self._npc_key(name)
        if not key:
            return False
        places, errors = self._usual_places(locations)
        if errors or not places:
            for error in errors or ["Give at least one place."]:
                print(f"[ERROR] {error}", file=sys.stderr)
            return False
        npcs = self._npcs()
        usual = sheet_mod.section(npcs[key], "places").setdefault("usual", [])
        added = [p for p in places if p.lower() not in {t.lower() for t in usual}]
        usual.extend(added)
        if not self._save(npcs):
            return False
        print(f"[SUCCESS] {key} usually found: {', '.join(usual)}" + ("" if added else " (no change)"))
        return True

    def untag_location(self, name: str, *locations: str) -> bool:
        """Remove usual places (matched loosely: case, punctuation, titles)."""
        from entity_aliases import normalize_entity_name
        key = self._npc_key(name)
        if not key:
            return False
        npcs = self._npcs()
        usual = sheet_mod.section(npcs[key], "places").setdefault("usual", [])

        def same(a, b):
            return a.lower() == b.lower() or (
                normalize_entity_name(a) and normalize_entity_name(a) == normalize_entity_name(b))

        missing = [raw for raw in locations if not any(same(raw, t) for t in usual)]
        if missing:
            print(f"[ERROR] {key} has no usual place {', '.join(repr(m) for m in missing)}; "
                  f"usually found: {', '.join(usual) or 'nowhere yet'}", file=sys.stderr)
            return False
        npcs[key]["places"]["usual"] = [t for t in usual if not any(same(r, t) for r in locations)]
        if not self._save(npcs):
            return False
        left = npcs[key]["places"]["usual"]
        print(f"[SUCCESS] {key} usually found: {', '.join(left) or 'nowhere (no usual place left)'}")
        return True

    def item(self, name: str, action: str, place: str | None = None,
             item_name: str | None = None, concealed: bool = False) -> bool:
        key = self._npc_key(name)
        if not key:
            return False
        npcs = self._npcs()
        try:
            if action == "add":
                entry = sheet_mod.add_item(npcs[key], place, **sheet_mod.new_item(item_name, concealed))
                message = f"[SUCCESS] Added \"{entry['name']}\" to {key}'s {place}"
            elif action == "remove":
                entry = sheet_mod.remove_item(npcs[key], item_name, place)
                message = f"[SUCCESS] Removed \"{entry['name']}\" from {key}'s {entry['place']}"
            else:
                print(f"[ERROR] item add|remove, not {action}", file=sys.stderr)
                return False
        except sheet_mod.SheetError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            return False
        if not self._save(npcs):
            return False
        print(message)
        return True

    def kill_npc(self, name: str, cause: str | None = None, **fact) -> dict[str, Any]:
        """Mark an NPC dead, record the death as a fact, and fire the on_death
        consequences waiting for it. Refuses an NPC who is already dead, so
        on_death fires only once. A dead NPC is no longer present anywhere.

        `fact`: where, when and who knows, as for any fact (NoteManager.add_fact:
        at, nowhere, when, holders, secret, also). By default here, now, the people
        present; a death elsewhere or earlier says so. The death fact is recorded
        first: if it is refused, nobody dies. A cover story ("old age" for a
        poisoning) is a wrong version of this fact, recorded with gm-note.sh."""
        key = self._find_entity_name(self.npcs_file, name)
        if not key:
            print(f"[ERROR] NPC {name} not found", file=sys.stderr)
            return {'success': False, 'error': f"NPC {name} not found"}
        npcs = self._npcs()
        if is_dead(npcs[key]):
            print(f"[ERROR] {key} is already dead", file=sys.stderr)
            return {'success': False, 'error': f"{key} is already dead"}

        import facts as fact_file
        from note_manager import NoteManager
        notes = NoteManager(self.base_dir)
        if fact.get("holders") is None and not fact.get("secret"):
            holders, errors = notes._holders(None, False, fact.pop("also", None))
            if not errors:                         # the dead don't hold their own death
                fact["holders"] = [h for h in holders if h != f"npc:{key}"]
        report = io.StringIO()                    # the fact's lines, after the first line
        with contextlib.redirect_stdout(report):
            fact_id = notes.add_fact(f"{key} died" + (f": {cause}" if cause else "."),
                                     first_line=False, unaware=(f"npc:{key}",), **fact)
        self.death_lines = report.getvalue()
        if not fact_id:
            return {'success': False, 'error': f"the death of {key} was not recorded"}
        entry = fact_file.by_id(fact_file.load(notes.json_ops), fact_id) or {}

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
        if not self._save(npcs):
            return {'success': False, 'error': 'failed to save'}
        from scene_manager import SceneManager
        SceneManager(self.base_dir).leave([key], strict=False)
        from aims import drop_steps
        if plans := drop_steps(self.json_ops, f"npc:{key}"):
            self.death_lines += f"[NOTE] What {key} was about to do no longer comes: {plans}\n"

        from consequence_manager import ConsequenceManager
        fired = ConsequenceManager(self.base_dir).fire_event(
            'on_death', f"npc:{key}", f"{key} died" + (f" ({cause})" if cause else ""))
        return {'success': True, 'name': key, 'status': 'dead', 'cause': cause,
                'fact': fact_id, 'fired': fired}

    # ---------- the party ----------

    def set_party(self, name: str, member: bool) -> bool:
        key = self._npc_key(name)
        if not key:
            return False
        npcs = self._npcs()
        if member and is_dead(npcs[key]):
            print(f"[ERROR] {key} is dead", file=sys.stderr)
            return False
        status = sheet_mod.section(npcs[key], "status")
        if bool(status.get("party_member")) == member:
            print(f"[SUCCESS] Nothing to do: {key} is {'already' if member else 'not'} a party member")
            return True
        if member:
            status["party_member"] = True
        else:
            status.pop("party_member", None)
        if not self._save(npcs):
            return False
        print(f"[SUCCESS] {key} " + ("joined the party: present wherever the player is"
                                     if member else "left the party"))
        return True

    def get_party_members(self) -> dict[str, dict]:
        return {k: v for k, v in self._npcs().items() if is_party_member(v)}

    # ---------- showing ----------

    def show(self, name: str) -> str | None:
        """The whole sheet, readable, plus what they know and feel about the player."""
        key = self._npc_key(name)
        if not key:
            return None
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
        try:
            from note_manager import NoteManager, fact_line
            notes = NoteManager(self.base_dir)
            known = [f for f in notes.find(held_by=[f"npc:{key}"], about=["player"])
                     if not is_state(f)]
            feelings = notes.attitudes(key)
        except (RuntimeError, ValueError):
            known, feelings = [], {}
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

    def list_npcs(self, filter_location: str | None = None) -> dict[str, dict]:
        """Every NPC, or those usually found at a place (a site: in its locations too)."""
        npcs = self._npcs()
        return npcs_usually_at(npcs, filter_location) if filter_location else npcs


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
    """(faction id, secret) for gm-npc.sh create's --faction flags, or exit 1."""
    from factions import FactionError, FactionManager
    m = FactionManager(manager.json_ops)
    try:
        return [(m.key(f), False) for f in open_ones] + [(m.key(f), True) for f in secret_ones]
    except FactionError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        sys.exit(1)


def _was_an_enemy(args):
    """The fight that `create --was` takes someone from, checked before anything is made; None
    without it. Exits 1 if it won't do."""
    if not args.was and not args.remembers:
        return None
    from combat_manager import CombatManager
    fight = CombatManager()
    try:
        if not (args.was and str(args.remembers or "").strip()):
            raise ValueError("--was and --remembers go together: who they were in the fight, and what the character "
                             "did to them.")
        fight.nameless(args.was)
    except ValueError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        sys.exit(1)
    return fight


def _join(manager, name: str, joins) -> None:
    from factions import FactionError, FactionManager, _print_join
    m = FactionManager(manager.json_ops)
    for fid, secret in joins:
        try:
            _print_join(m.join(fid, f"npc:{name}", secret or None), secret)
        except FactionError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            sys.exit(1)
    for note in m.notes:
        print(f"[NOTE] {note}")


def death_fact(args) -> dict[str, Any]:
    """The kill command's where, when and who knows, for the death fact."""
    return {k: v for k, v in {"at": args.at, "nowhere": args.nowhere, "when": args.when,
                              "holders": args.holders, "also": args.also,
                              "secret": args.secret}.items() if v}


def create_command(manager: "NPCManager", args) -> None:
    """`create`: a new NPC; exits 1 if it won't do."""
    from world_ids import needs_short_name, short_name_example
    if args.aliases and args.no_alias:
        print("[ERROR] Give --alias or --no-alias, not both.", file=sys.stderr)
        sys.exit(1)
    if not args.aliases and not args.no_alias and needs_short_name(args.name):
        print(f"[ERROR] '{args.name}' needs --alias: the shorter name the story will use "
              f"(e.g. --alias \"{short_name_example(args.name)}\"), since facts, triggers "
              f"and rolls find people only by a name they know. Never a family name "
              f"others share. If there is none: --no-alias.", file=sys.stderr)
        sys.exit(1)
    fields = sheet_mod.fields_from_args(args)
    if refusal := sheet_mod.habits_given(fields):
        print(f"[ERROR] {refusal}", file=sys.stderr)
        sys.exit(1)
    joins = _faction_ids(manager, args.faction, args.secret_factions)   # checked first
    fight = _was_an_enemy(args)
    if not manager.create_npc(args.name, args.role, args.attitude, locations=args.locations,
                              nowhere=args.nowhere, aliases=args.aliases, fields=fields,
                              another=args.another, hint=not fight):
        sys.exit(1)
    _join(manager, args.name, joins)
    if fight:
        print("\n".join(fight.becomes(args.was, args.name, args.remembers)))


def aim_command(manager: "NPCManager", args) -> None:
    """`aim`: record what someone is after now, or show it; ValueError if it won't do."""
    import aims
    import facts as fact_file
    from time_manager import parse_duration, parse_time
    if not args.name:
        import cast
        import weave
        ends = "When the session ends, before your farewell"
        print("\n".join([*aims.everyone(manager.json_ops), *cast.do_line(manager.json_ops, ends),
                         *weave.do_line(manager.json_ops, ends)]))
        return
    if not args.text:
        if args.steps or args.times:
            raise ValueError("Say what they want first: gm-npc.sh aim \"<name>\" \"<what they want>\" --step ….")
        key = manager._npc_key(args.name)
        if not key:
            sys.exit(1)
        aim = aims.current(fact_file.load(manager.json_ops)).get(f"npc:{key}")
        print("\n".join(aims.lines(manager.json_ops, aim)) if aim else "No aim recorded.")
        return
    times = [parse_time(when) if at else parse_duration(when) for at, when in args.times]
    done = aims.set_aim(manager.json_ops, args.name, args.text,
                        list(zip_longest(args.steps, times)), plots=args.plots)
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
            "known": ["<who else knows it: street, npc:<name>, faction:<name>>"],
            "regards": {"<npc>": "<adjectives>", "<npc>": "<adjectives>"}}]
}
EOF
"at" and "also" may be left out, "known" too: then only the two know of the tie, and it is sealed.
"truth" is left out when what somebody noticed is so."""


def build_parser():
    from cli_output import JSON_AFTER, Parser
    from stat_block import add_stat_options
    parser = Parser(
        "gm-npc.sh", "NPCs: everyone in the world but the character.",
        notes="What an NPC knows, feels, remembers or hides is not on the sheet: it is facts they hold "
              "(gm-note.sh ... --holders npc:<name>). Who is here now: gm-scene.sh.")
    sub = parser.add_subparsers(dest='action')
    p = sub.add_parser(
        'create', help="a new NPC; a name and one field are enough",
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
    p = sub.add_parser('set', help="fill in or change fields of the sheet")
    p.add_argument('name', help="who")
    sheet_mod.add_field_flags(p)
    p = sub.add_parser('attitude', help="how they regard the character, or another NPC, now",
                       description="How they regard the character, or another NPC, now: the newest counts. "
                                   "What caused it is a fact of its own. Without adjectives: show it.")
    p.add_argument('name', help="who")
    p.add_argument('adjectives', nargs='?', help='one or more, comma separated ("fond, exasperated")')
    p.add_argument('--towards', metavar="npc", default='player', help="whom, if not the character")
    p = sub.add_parser('aim', help="what they are after now, and the one or two steps they take next",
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
    p.add_argument('--plot', action='append', dest='plots', metavar="plot", help="a plot it belongs to")
    p = sub.add_parser('stats', help="attributes, skills and wounds: set them, or show them")
    p.add_argument('name', help="who")
    add_stat_options(p)
    p.add_argument('--remove-skill', dest='remove_skill', action='append', metavar="skill", default=[],
                   help="a skill they don't list any more")
    p = sub.add_parser('alias', help="shorter names")
    p.add_argument('name', help="who")
    p.add_argument('aliases', nargs='*', metavar="name", help="each to add")
    p.add_argument('--remove', action='append', metavar="name", default=[], help="one to take off")
    for action, how in (('tag-location', "a place where they are usually found"),
                        ('untag-location', "a place where they aren't any more")):
        p = sub.add_parser(action, help=how)
        p.add_argument('name', help="who")
        p.add_argument('locations', nargs='+', metavar="place", help="each place on record")
    p = sub.add_parser('item', help="what they carry")
    p.add_argument('name', help="who")
    p.add_argument('item_action', choices=['add', 'remove'], help="they have it, or don't any more")
    p.add_argument('words', nargs='+', metavar="[gear|inventory] <item>",
                   help='add: where they keep it, then "<name>: <note>" (gear "slim pistol: two shots left"); '
                        'remove: its name')
    p.add_argument('--concealed', action='store_true', help="hidden on them")
    p = sub.add_parser('kill', help="they die: a fact, and what waited for their death",
                       description="They die. The death is a fact, by default here, now and known to the "
                                   "people present, and the consequences waiting for it fire.")
    p.add_argument('name', help="who")
    p.add_argument('--cause', metavar="text", help='how, without "died" ("in his sleep", "shot on the Spine")')
    where = p.add_mutually_exclusive_group()
    where.add_argument('--at', metavar="place", help="where it happened, if not here")
    where.add_argument('--nowhere', action='store_true', help="nowhere in particular")
    p.add_argument('--when', metavar="time", help='when, if earlier than now: "YYYY-MM-DD HH:MM"')
    knows = p.add_mutually_exclusive_group()
    knows.add_argument('--holders', action='append', metavar="id",
                       help="who knows of it, instead of the people present")
    knows.add_argument('--also', action='append', metavar="id", help="who else knows of it")
    knows.add_argument('--secret', action='store_true', help="nobody knows of it yet")
    for action, how in (('promote', "they join the party: present wherever the character is"),
                        ('demote', "they leave the party")):
        p = sub.add_parser(action, help=how)
        p.add_argument('name', help="who")
    p = sub.add_parser('show', help="the whole sheet, and what they know and feel about the character")
    p.add_argument('name', help="who")
    p = sub.add_parser('mind', help="the world as they know it, for the one who plays them",
                       description="The world as they know it: who they are, all they know, what they "
                                   "believe wrongly as if it were so, and the place as they see it. Read "
                                   "by the actor who plays them, never by you: it says nothing of what "
                                   "they don't know, nor who else is here.")
    p.add_argument('name', help="who")
    p = sub.add_parser('cast', help="what is on record of the people, for the agent who gives them their secrets",
                       description="What is on record of those who have nothing of their own yet, sealed facts "
                                   "too, and who else there is; or everything on one person. Read by the agent "
                                   "who gives the cast what they keep to themselves, never by you.")
    p.add_argument('name', nargs='?', default="", help="one person")
    p = sub.add_parser('secrets', help="what people keep to themselves, and what ties them, from the agent who gives it",
                       description="What people keep to themselves, sealed, and what ties them to each other. "
                                   "Written by the agent who gives the cast their secrets.", notes=SECRETS_HELP)
    p.add_argument('given', nargs='?', metavar="JSON", default="-", help=JSON_AFTER)
    p = sub.add_parser('list', help="every NPC, by faction and then by surname")
    p.add_argument('--location', metavar="place", help="only those usually found there")
    sub.add_parser('party', help="who is in the party")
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


def main():
    args = build_parser().parse_args()

    manager = NPCManager()

    if args.action == 'show':
        text = manager.show(args.name)
        if text is None:
            sys.exit(1)
        print("\n".join([text, *book_lines(manager, args.name)]))
    elif args.action == 'cast':
        from cast import view
        key = manager._npc_key(args.name) if args.name else ""
        if args.name and not key:
            sys.exit(1)
        print(view(manager.json_ops, key))
    elif args.action == 'secrets':
        from cast import give
        from cli_output import emit_error, json_input
        try:
            people, ties = give(manager.json_ops, json_input(args.given, "the secrets"))
        except ValueError as error:
            sys.exit(emit_error(error))
        print(f"[SUCCESS] Recorded something of their own for {len(people)}, and {ties} ties")
    elif args.action == 'mind':
        from mind import mind
        key = manager._npc_key(args.name)
        if not key:
            sys.exit(1)
        if is_dead(manager._npcs()[key]):
            print(f"[ERROR] {key} is dead: nobody plays them any more.", file=sys.stderr)
            sys.exit(1)
        print(mind(manager.json_ops, key))
    elif args.action == 'create':
        create_command(manager, args)
    elif args.action == 'attitude':
        from note_manager import NoteManager, fact_text
        notes = NoteManager()
        player = sheet_mod.name(notes.json_ops.load_json("character.json") or {}) or "the player"
        try:
            if args.adjectives is None:
                feelings = notes.attitudes(args.name)
                for f in feelings.values():
                    print(f"{f['id']} {fact_text(f, player)}")
                if not feelings:
                    print("No attitude recorded.")
            else:
                fid = notes.set_attitude(args.name, args.adjectives, args.towards)
                print(f"[SUCCESS] Recorded attitude {fid}")
        except ValueError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            sys.exit(1)
    elif args.action == 'set':
        if not manager.set_fields(args.name, sheet_mod.fields_from_args(args)):
            sys.exit(1)
    elif args.action == 'aim':
        from game_time import TimeError
        try:
            aim_command(manager, args)
        except (ValueError, TimeError) as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            sys.exit(1)
    elif args.action == 'stats':
        from stat_block import StatError, not_ready, parse_pairs
        try:
            result = manager.set_stats(args.name, parse_pairs(args.attr, 'attr'),
                                       parse_pairs(args.skill, 'skill'), args.remove_skill,
                                       args.wounds)
        except (StatError, ValueError) as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            sys.exit(1)
        if not (args.attr or args.skill or args.remove_skill or args.wounds is not None):
            from stat_block import describe
            print(describe(result['name'], {"stats": result['entry'].get("stats"),
                                            "body": result['entry'].get("body")}))
            return
        print("\n".join([f"[SUCCESS] Stats of {result['name']} set"]
                        + [f"[NOTE] {line}" for line in
                           not_ready(result['name'], result['entry'], "gm-npc.sh")]
                        + [f"[CHECK] {w}" for w in result['warnings']]))
    elif args.action == 'alias':
        from world_ids import change_aliases
        try:
            key, aliases = change_aliases(manager.json_ops, "npc", args.name,
                                          args.aliases, args.remove)
        except ValueError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            sys.exit(1)
        print(f"{key}: also called {', '.join(aliases)}" if aliases else f"{key}: no aliases")
    elif args.action == 'tag-location':
        if not manager.tag_location(args.name, *args.locations):
            sys.exit(1)
    elif args.action == 'untag-location':
        if not manager.untag_location(args.name, *args.locations):
            sys.exit(1)
    elif args.action == 'item':
        words = args.words
        if args.item_action == 'add':
            if len(words) != 2 or words[0] not in sheet_mod.ITEM_PLACES:
                print('[ERROR] item "<npc>" add gear|inventory "<name>: <note>" [--concealed]', file=sys.stderr)
                sys.exit(1)
            ok = manager.item(args.name, 'add', words[0], words[1], args.concealed)
        elif len(words) == 2 and words[0] in sheet_mod.ITEM_PLACES:
            ok = manager.item(args.name, 'remove', words[0], words[1])
        else:
            ok = manager.item(args.name, 'remove', None, " ".join(words))
        if not ok:
            sys.exit(1)
    elif args.action == 'kill':
        result = manager.kill_npc(args.name, args.cause, **death_fact(args))
        if not result.get('success'):
            sys.exit(1)
        print(f"[SUCCESS] {result['name']} is dead ({result.get('fact')})")
        print(manager.death_lines, end="")
        from factions import succession
        for note in succession(manager.json_ops, f"npc:{result['name']}"):
            print(f"[NOTE] {note}")
        from consequence_manager import print_fired
        print_fired(result.get('fired'))
        from antagonist import find, next_step
        if (find(manager.json_ops) or ("", ""))[1] == result['name']:
            print("\n".join(next_step(manager.json_ops)))
    elif args.action == 'list':
        from factions import known
        lines = list_lines(manager.list_npcs(args.location), known(manager.json_ops))
        print("\n".join(lines) if lines else
              "No NPC is usually found there." if args.location else "No NPCs yet.")
    elif args.action in ('promote', 'demote'):
        if not manager.set_party(args.name, args.action == 'promote'):
            sys.exit(1)
    elif args.action == 'party':
        party = manager.get_party_members()
        print(", ".join(party) if party else "No party members.")


if __name__ == "__main__":
    main()
