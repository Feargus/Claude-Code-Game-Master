"""
Persisted fight state: each enemy's wounds, notes and conditions. Companions, and anyone else
hurt on the character's side, have a body of their own (body.py) and are listed with it.

Kept in `combat_state.json` so a fight survives turns, compaction and resume: the
brief shows it while it is on.
Fights are OPTIONAL: a narrated skirmish that never calls `start` still works.

Each enemy instance has its own line ("street thug 1", "street thug 2") with the
number of wounds that takes it out, from its sheet, and where it was hit: a wound in a limb
disables it. The player's wounds live on the sheet (`gm-body.sh`).

An enemy with a name (`npc` on the line) is somebody after the fight too: its wounds go onto
their sheet as they fall (body.fought), and the chrome they have counts on top of the wounds
that take them out. The nameless are forgotten when the fight ends, but for one at most who
won't forget the character: that one gets a name (`gm-npc.sh create --was`, `becomes`), and so
an actor, who decides when they come back.
"""

import contextlib
import copy
import io
from typing import Any

import body
from entity_manager import EntityManager

ADD_ENEMY = 'bash tools/gm-combat.sh add-enemy "<name>" --as "<NPC or mob>"'
STRANGERS = ('[CHECK] Did strangers see it? Then the street talks about it: bash tools/gm-note.sh "<what they tell, without '
             'names they can\'t know>" --holders street --truth partial --version-of <the fact of the fight>')


class CombatManager(EntityManager):

    def __init__(self, world_state_dir: str | None = None):
        super().__init__(world_state_dir)
        self.combat_file = "combat_state.json"

    def _load(self) -> dict[str, Any]:
        return self.json_ops.load_json(self.combat_file) or {}

    def _save(self, data: dict[str, Any]) -> None:
        self.json_ops.save_json(self.combat_file, data)

    def running(self) -> bool:
        """Whether a fight is on."""
        return bool(self._load().get('active'))

    def start(self) -> dict[str, Any]:
        """A new, empty fight. Refused (ValueError) while one with enemies is
        running: starting over would wipe it, and `end` would pay no XP for those
        already taken out."""
        running = [c['name'] for c in self._load().get('combatants') or []]
        if running:
            raise ValueError(
                f"A fight is running ({', '.join(running)}). Add to it with add-enemy, or end "
                f"it first: gm-combat.sh end (it pays XP for those taken out).")
        import facts
        newest = max((facts.number(f) for f in facts.load(self.json_ops)), default=0)
        data = {'active': True, 'combatants': [], 'after': newest}     # the facts there were before it
        self._save(data)
        return data

    def add_combatant(self, name: str, wounds: int | None = None,
                      sheet: str | None = None, faction: str | None = None) -> dict[str, Any]:
        """Add an enemy line. `sheet` names the NPC or mob it is an instance of
        ("street thug 2" as "street thug"): its wounds come from that sheet, and
        contests use that name. The factions it fights for come from the sheet too
        (a mob's, an NPC's open memberships), or `faction` names one. Raises ValueError."""
        if (wounds is None) == (sheet is None):
            raise ValueError("Give the wounds, or --as <NPC or mob> to read them from its sheet.")
        sides = []
        if sheet is not None:
            wounds, sides = self._from_sheet(sheet)
        if faction:
            from world_ids import WorldIds
            cid = WorldIds(self.json_ops).one(faction, "faction")
            sides = [cid.partition(":")[2]]
        if int(wounds) < 1:
            raise ValueError("wounds: at least 1.")
        data = self._load()
        if not data.get('active'):
            data = self.start()
        if self._find(data, name):
            raise ValueError(f"There is already a line '{name}'; number them ('{name} 2').")
        line = self._line(name, int(wounds), sheet, sides)
        data.setdefault('combatants', []).append(line)
        self._save(data)
        return line

    def _line(self, name: str, wounds: int, sheet: str | None, sides: list[str]) -> dict[str, Any]:
        """A new enemy's line; for one with a name, who it is and what hurts them already."""
        line = {'name': name, 'wounds': wounds, 'taken': 0, 'zones': {}, 'notes': [], 'conditions': []}
        if npc := self._npc(sheet or '') or self._npc(name):
            line['npc'] = npc
            if before := body.hurt(self._npcs()[npc]):
                line['before'] = before
        if sheet is not None:
            line['as'] = sheet
        if sides:
            line['factions'] = sides
        return line

    def _npcs(self) -> dict[str, Any]:
        return self.json_ops.load_json("npcs.json") or {}

    def _npc(self, name: str) -> str:
        """The living NPC called so, or ''."""
        from entity_manager import is_dead
        from world_ids import WorldIds
        cid = WorldIds(self.json_ops).resolve_as(name, ("npc",))[0] if name else ""
        key = cid.partition(":")[2]
        return key if key and not is_dead(self._npcs()[key]) else ""

    def _from_sheet(self, sheet: str) -> tuple[int, list[str]]:
        """(wounds that take it out, factions it fights for) from an NPC's or a mob's sheet:
        its chrome counts on top; a mob's faction, an NPC's open memberships. Raises ValueError."""
        from factions import memberships
        from skill_contest import find_sheet
        found = find_sheet(self.campaign_dir, sheet)
        if found.get('is_player'):
            raise ValueError("The player's wounds live on the sheet (gm-body.sh), not here.")
        wounds = (found.get('body') or {}).get('wounds')
        if not isinstance(wounds, int) or wounds < 1:
            raise ValueError(f"'{sheet}' has no wounds on its sheet; set them with "
                             f"gm-npc.sh stats / gm-mob.sh stats --wounds N.")
        return wounds + body.chrome_boxes(found), [m["id"] for m in memberships(found) if not m.get("secret")]

    def _find(self, data, name):
        for c in data.get('combatants', []):
            if c['name'].lower() == name.lower():
                return c
        return None

    def _enemy(self, data, name) -> dict[str, Any]:
        """An enemy of this fight, or ValueError."""
        if c := self._find(data, name):
            return c
        names = ", ".join(c['name'] for c in data.get('combatants') or []) or "nobody yet"
        raise ValueError(f"'{name}' isn't in the fight (in it: {names}).")

    def wound(self, name: str, zone: str, count: int = 1, note: str | None = None) -> dict[str, Any]:
        """Deal wounds to a zone; those of someone with a name go onto their sheet too. A note
        says what else they did. Raises ValueError for a zone that isn't one, or somebody who
        isn't in the fight."""
        zone, data = body.zone_key(zone), self._load()
        c = self._enemy(data, name)
        c['taken'] = min(c['wounds'], c['taken'] + count)
        zones = c.setdefault('zones', {})
        zones[zone] = zones.get(zone, 0) + count
        if note:
            c['notes'].append(note)
        self._save(data)
        if c.get('npc'):
            npcs = self._npcs()
            body.fought(npcs[c['npc']], zone, count)
            self.json_ops.save_json("npcs.json", npcs)
        return c

    def set_condition(self, name: str, action: str, condition: str) -> dict[str, Any]:
        """Raises ValueError for somebody who isn't in the fight."""
        data = self._load()
        c = self._enemy(data, name)
        others = [x for x in c['conditions'] if x != condition]
        c['conditions'] = [*others, condition] if action == 'add' else others
        self._save(data)
        return c

    def end(self) -> dict[str, Any]:
        """Close the fight. Each enemy taken out earns the player its wounds² × 10
        XP (growth.py), booked and logged here; driving one off or escaping is an
        achievement the GM awards instead (gm-growth)."""
        data = self._load()
        defeated = [c for c in data.get('combatants', []) if c['taken'] >= c['wounds']]
        sides = {}                               # faction: who fought for it, who is down
        for c in data.get('combatants', []):
            for fid in c.get('factions') or []:
                side = sides.setdefault(fid, {'in': [], 'down': []})
                side['in'].append(c['name'])
                if c['taken'] >= c['wounds']:
                    side['down'].append(c['name'])
        nameless = [c for c in data.get('combatants', []) if not c.get('npc')]
        named = [c['npc'] for c in data.get('combatants', []) if c.get('npc')]
        summary = {
            'combatants': [c['name'] for c in data.get('combatants', [])],
            'defeated': [c['name'] for c in defeated],
            'xp': 0,
            'sides': sides,
            'nameless': [] if data.get('became') else [c['name'] for c in nameless],
            'named': named,
            'after': data.get('after', 0),
        }
        # The fight is over. Its nameless stay on record until the next one, for `becomes`.
        self._save({'last': {'combatants': nameless, **({'became': data['became']} if data.get('became') else {})}}
                   if nameless else {})
        if defeated and self.json_ops.load_json("character.json"):
            from growth import add_xp, fight_xp
            character = self.json_ops.load_json("character.json")
            for c in defeated:
                xp = fight_xp(c['wounds'])
                result = add_xp(self.campaign_dir, character, xp, "fight",
                                f"defeated {c['name']} ({c['wounds']} wounds)")
                summary['xp'] += xp
            self.json_ops.save_json("character.json", character)
            summary['growth_due'] = result['due']
        return summary

    # ---------- a nameless one gets a name ----------

    def nameless(self, name: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        """(everything on record, the fight, the line) of a nameless enemy of the fight that is
        on, or else of the last one. Raises ValueError."""
        data = self._load()
        fight = data if data.get('combatants') else data.get('last') or {}
        line = self._find(fight, name)
        if line is None or line.get('npc'):
            others = ", ".join(c['name'] for c in fight.get('combatants') or [] if not c.get('npc'))
            raise ValueError(f"No nameless enemy '{name}' in the last fight" + (f" (there were: {others})." if others else "."))
        if fight.get('became'):
            raise ValueError(f"{fight['became']} got their name out of this fight, and it is one at most. For "
                             f"someone else you need, leave out --was and --remembers.")
        return data, fight, line

    def becomes(self, name: str, npc: str, memory: str) -> list[str]:
        """The nameless enemy `name` is `npc` from now on, a sheet just made: it gets the stats of
        its kind, its side, the wounds of the fight, and `memory`, a fact only they hold. Returns
        what came along and what the GM does next."""
        import aims
        from factions import FactionError, FactionManager
        from note_manager import NoteManager
        from skill_contest import find_sheet
        data, fight, line = self.nameless(name)
        npcs = self._npcs()
        sheet = npcs[npc]
        kind = find_sheet(self.campaign_dir, line['as']) if line.get('as') else {}
        if kind.get('stats'):
            sheet['stats'] = copy.deepcopy(kind['stats'])
        sheet.setdefault('body', {})['wounds'] = line['wounds']
        for zone, count in (line.get('zones') or {}).items():
            body.fought(sheet, zone, count)
        self.json_ops.save_json("npcs.json", npcs)
        line['npc'] = fight['became'] = npc
        self._save(data)
        sides = FactionManager(self.json_ops)
        for fid in line.get('factions') or []:
            with contextlib.suppress(FactionError):         # a member already: --faction said so
                sides.join(fid, f"npc:{npc}")
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            fact = NoteManager(self.base_dir).add_fact(memory, holders=[f"npc:{npc}"], about=[f"npc:{npc}", "player"])
        names = self._faction_names()
        came = [*(["the stats of their kind"] if kind.get('stats') else []), f"{line['wounds']} wounds take them out",
                *(names.get(fid, fid) for fid in line.get('factions') or []), *self._hits(line), f"remembers {fact}"]
        return [f"  They were {line['name']}: {', '.join(came)}", *aims.ask(self.json_ops, npc)]

    def after_the_nameless(self, names: list[str]) -> list[str]:
        """Whether one of them won't forget the character, for the GM to judge."""
        import sheet as sheet_mod
        player = sheet_mod.name(self.json_ops.load_json("character.json") or {})
        if not names or not player:
            return []
        return [f"[CHECK] Is one of the nameless ({', '.join(names)}) still alive, and won't forget {player}: maimed, "
                f"made a fool of, the last one left? Mostly nobody is; never more than one. If so, give them a name, "
                f"and they keep what they were: bash tools/gm-npc.sh create \"<name>\" \"<who they are>\" \"<how they regard "
                f"{player}>\" --alias \"<short name>\" --was \"<which of them>\" --remembers \"<what {player} did to "
                f"them, by name>\""]

    def after_the_named(self, npcs: list[str], after: int) -> list[str]:
        """Those with a name who aren't there any more: what they do next, unless their actor
        said so since the fight began (`after`, the newest fact before it)."""
        import aims
        from entity_manager import npcs_present
        overview = self.json_ops.load_json("campaign-overview.json") or {}
        where = (overview.get("player_position") or {}).get("current_location", "")
        here = npcs_present(self._npcs(), where, overview.get("scene"))
        away = [npc for npc in npcs if npc not in here]
        return aims.farewell(self.json_ops, aims.since(self.json_ops, away, after), gone=True)

    # ---------- showing ----------

    @staticmethod
    def _hits(c: dict[str, Any]) -> list[str]:
        """Where an enemy was hit: "right arm disabled", "hit in the chest"."""
        return [f"{zone.replace('_', ' ')} disabled" if zone in body.LIMBS else f"hit in the {zone}"
                for zone in c.get('zones') or {}]

    @staticmethod
    def _brings(c: dict[str, Any], npcs: dict[str, Any]) -> list[str]:
        """What someone with a name brings into the fight: chrome and what it does, old wounds."""
        chrome = ((npcs.get(c.get('npc')) or {}).get("body") or {}).get("cyberware") or []
        return [item["name"] + (f": {item['effect']}" if item.get("effect") else "") for item in chrome] \
            + ([f"hurt before the fight: {c['before']}"] if c.get('before') else [])

    def _armed(self, c: dict[str, Any]) -> list[str]:
        """The weapons on an enemy's sheet, by the names an attack calls them (attack.py)."""
        from sheet import weapons
        from skill_contest import find_sheet
        with contextlib.suppress(ValueError):                   # no sheet: nothing to say
            if names := [i["name"] for i in weapons(find_sheet(self.campaign_dir, c.get('npc') or c.get('as') or c['name']))]:
                return [f"armed: {', '.join(names)}"]
        return []

    def _faction_names(self) -> dict[str, str]:
        import factions
        return {fid: f.get('name', fid) for fid, f in factions.known(self.json_ops).items()}

    def _companion_lines(self) -> list[str]:
        """Who stands with the character: the party, and anyone else there who is hurt and no
        enemy, each with their wounds."""
        from entity_manager import is_party_member, npcs_present
        enemies = {c.get('npc') for c in self._load().get('combatants') or []}
        overview = self.json_ops.load_json("campaign-overview.json") or {}
        where = (overview.get("player_position") or {}).get("current_location", "")
        here = npcs_present(self._npcs(), where, overview.get("scene"))
        with_them = [f"{name} ({body.hurt(sheet) or 'unhurt'})" for name, sheet in here.items()
                     if name not in enemies and (is_party_member(sheet) or body.hurt(sheet))]
        return [f"  With the character: {', '.join(with_them)}"] if with_them else []

    def fighter_lines(self) -> list[str]:
        """One indented line per enemy: who they fight for, their wounds as boxes, where they
        were hit, their notes and conditions, their weapons, and what someone with a name
        brings; then who stands with the character."""
        lines, npcs = [], self._npcs()
        names = self._faction_names()
        for c in self._load().get('combatants') or []:
            boxes = '●' * c['taken'] + '○' * (c['wounds'] - c['taken'])
            out = ', out' if c['taken'] >= c['wounds'] else ''
            extra = ', '.join(self._hits(c) + c['notes'] + c['conditions'] + self._armed(c) + self._brings(c, npcs))
            sheet = f" [rolls as {c['as']}]" if c.get('as') and c['as'].lower() != c['name'].lower() else ""
            side = "".join(f", {names.get(fid, fid)}" for fid in c.get('factions') or [])
            lines.append(f"  {c['name']}{side}{sheet}: {boxes}{out}" + (f" ({extra})" if extra else ""))
        return lines + self._companion_lines() if lines else []

    def after_fight_lines(self, sides: dict) -> list[str]:
        """For each faction whose people were in the fight: who, who is down, and the
        two things a fight can change, its Standing and its presence here."""
        import sites
        names = self._faction_names()
        overview = self.json_ops.load_json("campaign-overview.json") or {}
        pos = overview.get("player_position") or {}
        here = sites.site_of(pos.get("current_location", "")) if isinstance(pos, dict) else ""
        places = self.json_ops.load_json("locations.json") or {}
        lines = []
        for fid, side in sides.items():
            away = [n for n in side['in'] if n not in side['down']]   # the end line names the down
            escaped = (f"{', '.join(away[:-1])} and {away[-1]}" if len(away) > 1 else
                       away[0]) + " got away. " if away else ""
            lines.append(f"[CHECK] {escaped}If {names.get(fid, fid)} learns of this fight, its "
                         f"Standing will change: bash tools/gm-rule.sh change \"Standing\" "
                         f"\"faction:{fid}\" -N (word not there yet: a consequence with "
                         f"--rule-effect)")
            if here in places:
                now = (places[here].get("presence") or {}).get(fid)
                lines.append(f"  Its hold on {here} may change too (presence "
                             f"{'now ' + str(now) if now is not None else 'not set'}): bash tools/"
                             f"gm-location.sh presence \"{here}\" {fid}=N")
        return lines

    def header(self) -> str:
        if not self.running():
            return "No fight running."
        if not self._load().get('combatants'):
            return f"A fight has begun, with no enemies yet: {ADD_ENEMY}"
        return "\n".join(["FIGHT", *self.fighter_lines()])


def build_parser():
    from cli_output import Parser
    parser = Parser("gm-combat.sh", "a fight's state: each enemy's wounds, notes and conditions.",
                    manager=CombatManager,
                    notes="The wounds of the character and of those on their side: gm-body.sh. The rolls: "
                          "gm-skill-contest.sh.")
    sub = parser.add_subparsers(dest='action')
    sub.add_parser('start', run=_cmd_start, help="a fight begins")
    p = sub.add_parser('add-enemy', run=_cmd_add_enemy, help="an enemy joins, one line for each",
                       description="An enemy joins the fight. Of several alike, each has a line of its "
                                   "own (\"street thug 1\", \"street thug 2\").",
                       notes='gm-combat.sh add-enemy "street thug 1" --as "street thug"\n'
                             'gm-combat.sh add-enemy "something odd" 2')
    p.add_argument('name', help="what to call this one")
    p.add_argument('wounds', type=int, nargs='?', help="how many wounds take it out; left out with --as")
    p.add_argument('--as', dest='sheet', metavar="NPC or mob", help="who or what it is: its wounds come from that sheet")
    p.add_argument('--faction', metavar="faction", help="who it fights for, if its sheet says none")
    p = sub.add_parser('wound', run=_cmd_wound, help="an enemy is wounded")
    p.add_argument('name', help="which one")
    p.add_argument('zone', help=f"where it lands: {', '.join(body.ZONES)}; a limb is disabled by it")
    p.add_argument('count', type=int, nargs='?', default=1, metavar="wounds", help="how many (1)")
    p.add_argument('--note', metavar="text", help='what else it does to them ("his knife is gone")')
    p = sub.add_parser('condition', run=_cmd_condition, help="an enemy's condition comes or goes")
    p.add_argument('name', help="which one")
    p.add_argument('op', choices=['add', 'remove'], help="whether it comes or goes")
    p.add_argument('condition', help="prone, blinded, ...")
    sub.add_parser('show', run=_cmd_show, help="the fight as it stands")
    sub.add_parser('end', run=_cmd_end, help="the fight is over: XP for each enemy taken out (wounds squared, times 10)")
    return parser


def _done(fight: CombatManager, what: str) -> None:
    """A [SUCCESS] line, then the enemies."""
    print("\n".join([f"[SUCCESS] {what}", *fight.fighter_lines()]))


def _cmd_start(fight: CombatManager, _args) -> None:
    fight.start()
    print(f"[SUCCESS] A fight has begun; add each enemy: {ADD_ENEMY}")


def _cmd_add_enemy(fight: CombatManager, args) -> None:
    c = fight.add_combatant(args.name, args.wounds, args.sheet, args.faction)
    _done(fight, f"{c['name']} joins the fight ({c['wounds']} wound{'s' if c['wounds'] != 1 else ''} take them out)")


def _cmd_wound(fight: CombatManager, args) -> None:
    c = fight.wound(args.name, args.zone, args.count, args.note)
    _done(fight, f"{c['name']}: {c['taken']} of {c['wounds']} wounds" + (", out" if c['taken'] >= c['wounds'] else ""))


def _cmd_condition(fight: CombatManager, args) -> None:
    c = fight.set_condition(args.name, args.op, args.condition)
    _done(fight, f"{args.condition} {'added to' if args.op == 'add' else 'removed from'} {c['name']}")


def _cmd_show(fight: CombatManager, _args) -> None:
    print(fight.header())


def _cmd_end(fight: CombatManager, _args) -> None:
    out = fight.end()
    lines = [f"[SUCCESS] The fight is over. Taken out: {', '.join(out['defeated']) or 'nobody'}"
             + (f"; +{out['xp']} XP" if out['xp'] else "")]
    if due := out.get('growth_due'):
        lines.append(f"[DO] Growth due ({due} level{'s' if due > 1 else ''}): at the next quiet moment (rest, sleep, "
                     f"time alone), gm-growth. Don't tell the player.")
    print("\n".join([*lines, STRANGERS, *fight.after_fight_lines(out['sides']),
                     *fight.after_the_named(out['named'], out['after']), *fight.after_the_nameless(out['nameless'])]))
