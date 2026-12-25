#!/usr/bin/env python3
"""
Persisted fight state: each enemy's wounds, notes and conditions. Companions, and anyone else
hurt on the character's side, have a body of their own (body.py) and are listed with it.

Kept in `combat_state.json` so a fight survives turns, compaction and resume: the
brief shows it while it is on.
Fights are OPTIONAL: a narrated skirmish that never calls `start` still works.

Each enemy instance has its own line ("street thug 1", "street thug 2") with the
number of wounds that takes it out, from its sheet. Notes record disabled parts
("right arm disabled"). The player's wounds live on the sheet (`gm-body.sh`).
"""

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from entity_manager import EntityManager

ADD_ENEMY = 'bash tools/gm-combat.sh add-enemy "<name>" --as "<NPC or mob>"'


class CombatManager(EntityManager):

    def __init__(self, world_state_dir: str = None):
        super().__init__(world_state_dir)
        self.combat_file = "combat_state.json"

    def _load(self) -> dict[str, Any]:
        return self.json_ops.load_json(self.combat_file) or {}

    def _save(self, data: dict[str, Any]) -> bool:
        return self.json_ops.save_json(self.combat_file, data)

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
        data = {'active': True, 'combatants': []}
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
            cid, error = WorldIds(self.json_ops).resolve_as(faction, ("faction",))
            if error:
                raise ValueError(error)
            sides = [cid.partition(":")[2]]
        if int(wounds) < 1:
            raise ValueError("wounds: at least 1.")
        data = self._load()
        if not data.get('active'):
            data = self.start()
        if self._find(data, name):
            raise ValueError(f"There is already a line '{name}'; number them ('{name} 2').")
        combatant = {'name': name, 'wounds': int(wounds), 'taken': 0,
                     'notes': [], 'conditions': []}
        if sheet is not None:
            combatant['as'] = sheet
        if sides:
            combatant['factions'] = sides
        data.setdefault('combatants', []).append(combatant)
        self._save(data)
        return combatant

    def _from_sheet(self, sheet: str) -> tuple[int, list[str]]:
        """(wounds, factions it fights for) from an NPC's or a mob's sheet: a mob's
        faction, an NPC's open memberships. Raises ValueError."""
        from factions import memberships
        from skill_contest import ContestError, find_sheet
        try:
            found = find_sheet(self.campaign_dir, sheet)
        except ContestError as error:
            raise ValueError(str(error)) from error
        if found.get('is_player'):
            raise ValueError("The player's wounds live on the sheet (gm-body.sh), not here.")
        wounds = (found.get('body') or {}).get('wounds')
        if not isinstance(wounds, int) or wounds < 1:
            raise ValueError(f"'{sheet}' has no wounds on its sheet; set them with "
                             f"gm-npc.sh stats / gm-mob.sh stats --wounds N.")
        return wounds, [m["id"] for m in memberships(found) if not m.get("secret")]

    def _find(self, data, name):
        for c in data.get('combatants', []):
            if c['name'].lower() == name.lower():
                return c
        return None

    def wound(self, name: str, count: int = 1, note: str | None = None) -> dict[str, Any] | None:
        """Deal wounds. A note records what they did, e.g. "right arm disabled"."""
        data = self._load()
        c = self._find(data, name)
        if c is None:
            return None
        c['taken'] = min(c['wounds'], c['taken'] + count)
        if note:
            c['notes'].append(note)
        self._save(data)
        return c

    def set_condition(self, name: str, action: str, condition: str) -> dict[str, Any] | None:
        data = self._load()
        c = self._find(data, name)
        if c is None:
            return None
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
        summary = {
            'combatants': [c['name'] for c in data.get('combatants', [])],
            'defeated': [c['name'] for c in defeated],
            'xp': 0,
            'sides': sides,
        }
        self._save({})  # clear — the fight is over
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

    def _faction_names(self) -> dict[str, str]:
        import factions
        return {fid: f.get('name', fid) for fid, f in factions.known(self.json_ops).items()}

    def _companion_lines(self) -> list[str]:
        """Who stands with the character: the party, and anyone else there who is hurt and no
        enemy, each with their wounds."""
        import body
        from entity_manager import is_party_member, npcs_present
        enemies = {str(c.get(field, '')).lower() for c in self._load().get('combatants') or [] for field in ('as', 'name')}
        overview = self.json_ops.load_json("campaign-overview.json") or {}
        where = (overview.get("player_position") or {}).get("current_location", "")
        here = npcs_present(self.json_ops.load_json("npcs.json") or {}, where, overview.get("scene"))
        with_them = [f"{name} ({body.hurt(sheet) or 'unhurt'})" for name, sheet in here.items()
                     if name.lower() not in enemies and (is_party_member(sheet) or body.hurt(sheet))]
        return [f"  With the character: {', '.join(with_them)}"] if with_them else []

    def fighter_lines(self) -> list[str]:
        """One indented line per enemy: who they fight for, their wounds as boxes,
        their notes and conditions; then who stands with the character."""
        lines = []
        names = self._faction_names()
        for c in self._load().get('combatants') or []:
            boxes = '●' * c['taken'] + '○' * (c['wounds'] - c['taken'])
            out = ', out' if c['taken'] >= c['wounds'] else ''
            extra = ', '.join(c['notes'] + c['conditions'])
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
                    notes="The wounds of the character and of those on their side: gm-body.sh. The rolls: "
                          "gm-skill-contest.sh.")
    sub = parser.add_subparsers(dest='action')
    sub.add_parser('start', help="a fight begins")
    p = sub.add_parser('add-enemy', help="an enemy joins, one line for each",
                       description="An enemy joins the fight. Of several alike, each has a line of its "
                                   "own (\"street thug 1\", \"street thug 2\").",
                       notes='gm-combat.sh add-enemy "street thug 1" --as "street thug"\n'
                             'gm-combat.sh add-enemy "something odd" 2')
    p.add_argument('name', help="what to call this one")
    p.add_argument('wounds', type=int, nargs='?', help="how many wounds take it out; left out with --as")
    p.add_argument('--as', dest='sheet', metavar="NPC or mob", help="who or what it is: its wounds come from that sheet")
    p.add_argument('--faction', metavar="faction", help="who it fights for, if its sheet says none")
    p = sub.add_parser('wound', help="an enemy is wounded")
    p.add_argument('name', help="which one")
    p.add_argument('count', type=int, nargs='?', default=1, metavar="wounds", help="how many (1)")
    p.add_argument('--note', metavar="text", help='what it does to them ("right arm disabled")')
    p = sub.add_parser('condition', help="an enemy's condition comes or goes")
    p.add_argument('name', help="which one")
    p.add_argument('op', choices=['add', 'remove'], help="whether it comes or goes")
    p.add_argument('condition', help="prone, blinded, ...")
    sub.add_parser('header', help="the fight as it stands")
    sub.add_parser('end', help="the fight is over: XP for each enemy taken out (wounds squared, times 10)")
    return parser


def main():
    from cli_output import emit_error
    args = build_parser().parse_args()

    m = CombatManager()
    if args.action == 'header':
        print(m.header())
        return
    actions = {
        'start': lambda: m.start(),
        'add-enemy': lambda: m.add_combatant(args.name, args.wounds, args.sheet, args.faction),
        'wound': lambda: m.wound(args.name, args.count, args.note),
        'condition': lambda: m.set_condition(args.name, args.op, args.condition),
        'end': lambda: m.end(),
    }
    try:
        out = actions[args.action]()
    except ValueError as error:
        sys.exit(emit_error(str(error)))
    if out is None:
        names = ", ".join(c['name'] for c in m._load().get('combatants') or []) or "nobody yet"
        sys.exit(emit_error(f"'{args.name}' isn't in the fight (in it: {names})."))
    print("\n".join(_report(m, args, out)))


def _report(m: CombatManager, args, out) -> list[str]:
    """What a command did: a [SUCCESS] line, then the enemies (or what is due)."""
    if args.action == 'start':
        return [f"[SUCCESS] A fight has begun; add each enemy: {ADD_ENEMY}"]
    if args.action == 'end':
        defeated = ", ".join(out['defeated']) or "nobody"
        lines = [f"[SUCCESS] The fight is over. Taken out: {defeated}"
                 + (f"; +{out['xp']} XP" if out['xp'] else "")]
        due = out.get('growth_due')
        if due:
            lines.append(f"[DO] Growth due ({due} level{'s' if due > 1 else ''}): at the next "
                         f"quiet moment (rest, sleep, time alone), gm-growth. Don't tell the "
                         f"player.")
        return lines + m.after_fight_lines(out.get('sides') or {})
    if args.action == 'add-enemy':
        first = (f"[SUCCESS] {out['name']} joins the fight ({out['wounds']} wound"
                 f"{'s' if out['wounds'] != 1 else ''} take them out)")
    elif args.action == 'wound':
        first = (f"[SUCCESS] {out['name']}: {out['taken']} of {out['wounds']} wounds"
                 + (", out" if out['taken'] >= out['wounds'] else ""))
    else:
        done = "added to" if args.op == 'add' else "removed from"
        first = f"[SUCCESS] {args.condition} {done} {out['name']}"
    return [first, *m.fighter_lines()]

if __name__ == "__main__":
    main()
