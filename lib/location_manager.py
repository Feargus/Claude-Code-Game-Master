#!/usr/bin/env python3
"""
Location management module for GM tools
Handles location creation, connections, and descriptions
"""

import sys
from pathlib import Path
from typing import Any

# Add lib directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from entity_manager import EntityManager


class LocationError(ValueError):
    """A change to a place that can't be made. The message says how to fix it."""


class LocationManager(EntityManager):
    """Manage location operations. Inherits from EntityManager for common functionality."""

    def __init__(self, world_state_dir: str = None):
        super().__init__(world_state_dir)
        self.locations_file = "locations.json"

    @staticmethod
    def _report_added(name: str, position: str, aliases, description: str, notes=()) -> None:
        """What add_location prints once the place is saved: one line, "(sketch)"
        while it has no description (a move there says what to do)."""
        called = f"; also called {', '.join(aliases)}" if aliases else ""
        print(f"[SUCCESS] Added location: {name} ({position}){called}"
              + ("" if description else " (sketch)"))
        for note in notes:
            print(f"  [NOTE] {note}")

    def add_location(self, name: str, position: str, description: str = "", aliases=None,
                     another: bool = False, exits=()) -> bool:
        """
        Add a new location. `position`: where it is ("two streets down from
        Lantern Row"); `description`: what it is like, a sentence or two. A place
        named in the story but not yet seen can be a sketch, without one:
        `gm-session.sh move` refuses it until it is described (set_description),
        so a place is on disk before it is narrated. `aliases`: shorter names the story will use ("the Yard"
        for "Old Iron's Yard"), each checked (world_ids.check_alias). A name close
        to an existing place's (world_ids.close_names) is refused unless `another`.
        `exits`: its ways to places on record, [(place, how one gets there)], written
        at both ends; a new site needs one (_ways_in).
        Returns True on success, False on failure
        """
        from world_ids import WorldIds
        description = str(description or "").strip()
        aliases, dropped = WorldIds.drop_needless_aliases([a.strip() for a in aliases or []], name)
        ids = WorldIds(self.json_ops)
        if self._refused([e for a in aliases if (e := ids.check_alias(a, f"location:{name}"))]):
            return False
        # Validate name: a site, or "<site>#<location>" (sites.py)
        import sites
        if self._refused(sites.name_errors(name, self.json_ops.load_json(self.locations_file) or {})):
            return False

        # Check if location already exists
        if self._entity_exists(self.locations_file, name):
            print(f"[ERROR] Location '{name}' already exists", file=sys.stderr)
            return False

        exits, errors = self._ways_in(name, exits)
        if not another and (refusal := self._like_another(ids, name, position, description)):
            errors.insert(0, refusal)
        if self._refused(errors):
            return False
        # Create location data
        location_data = {
            'position': position,
            'connections': [{'to': place, 'path': how} for place, how in exits],
            'description': description,
            'discovered': self.get_timestamp()
        }
        if aliases:
            location_data['aliases'] = list(dict.fromkeys(aliases))

        places = self._load_entities(self.locations_file)
        places[name] = location_data
        for place, how in exits:
            places[place].setdefault('connections', []).append({'to': name, 'path': how})
        if self._save_entities(self.locations_file, places):
            self._report_added(name, position, location_data.get('aliases'), description, dropped)
            return True
        return False

    @staticmethod
    def _refused(errors: list[str]) -> bool:
        """Print what is wrong, and whether anything is."""
        for error in errors:
            print(f"[ERROR] {error}", file=sys.stderr)
        return bool(errors)

    def _ways_in(self, name: str, exits) -> tuple[list[tuple[str, str]], list[str]]:
        """(the exits a new place comes with, as [(place, how)], what is wrong with them).
        Every site has a way to another one from the start (ways.py), so a new one needs an
        exit as soon as there is another; the locations of a site reach each other."""
        import sites
        from world_ids import WorldIds
        ids, found, errors = WorldIds(self.json_ops), {}, []
        for place, how in exits or ():
            cid, error = ids.resolve_as(place, ("location",))
            how = " ".join(str(how or "").split())
            if error or not how:
                errors.append(error or f"How does one get from {name} to {place}? Say it in a "
                                       f"few words: --exit \"{place}\" \"<how>\".")
            else:
                found[cid.partition(":")[2]] = how
        others = any(not sites.in_site(key) for key in self._load_entities(self.locations_file))
        if others and not found and not errors and not sites.in_site(name):
            errors.append(f"How does one get to {name}? Every place has a way to another one: add "
                          f"--exit \"<a place on record>\" \"<how one gets from one to the other>\" "
                          f"(bash tools/gm-location.sh list shows them).")
        return list(found.items()), errors

    def _like_another(self, ids, name: str, position: str, description: str) -> str:
        """Why a new place reads like one that exists ('' if it doesn't): a close
        name (world_ids.close_names) or, once play has begun, a close meaning.
        Compared with the places it could be (sites.comparable). The rooms of a site
        share where they are and what they are like, so a room needs SAME_SITE_MEANING to
        read like another, and is compared only with those something is known of: a site
        being laid out has nothing yet that a second name would split."""
        import sites
        from world_ids import close_name_refusal
        refusal = close_name_refusal(ids.close_names(name, "location"), "location", name)
        if refusal:
            return refusal
        from embedding_store import location_text
        from recall import SAME_MEANING, SAME_SITE_MEANING, close_in_meaning, meaning_refusal
        room = sites.in_site(name)
        needed, known = (SAME_SITE_MEANING, self._known_of()) if room else (SAME_MEANING, None)
        hit = close_in_meaning(self.json_ops, "location", location_text(
            name, {"description": description, "position": position}),
            among=lambda other: sites.comparable(other, name) and (known is None or other in known),
            needed=lambda other: needed)
        return meaning_refusal("location", name, hit) if hit else ""

    def _known_of(self) -> set[str]:
        """The places something is known of: a fact happened there or is about them, or the
        character is there."""
        import facts as fact_file
        overview = self.json_ops.load_json("campaign-overview.json") or {}
        here = (overview.get("player_position") or {}).get("current_location", "")
        ids = {cid for f in fact_file.load(self.json_ops) for cid in (f.get("at"), *(f.get("about") or []))}
        return {here} | {cid.partition(":")[2] for cid in ids if cid and cid.startswith("location:")}

    def _key(self, name: str) -> str | None:
        """The key of a recorded place, found as `show` finds it: the full name (a
        location in a site too, "The Gilt House#The Kitchens"), any case, an alias,
        or a location's own name while no other location has it. None, with the
        error printed, if there is no such place."""
        from world_ids import WorldIds
        cid, error = WorldIds(self.json_ops).resolve_as(name, ("location",))
        if error:
            print(f"[ERROR] {error}", file=sys.stderr)
            return None
        return cid.partition(":")[2]

    def connect_locations(self, from_loc: str, to_loc: str, path: str) -> bool:
        """
        A way between two recorded places, at both ends: sites, locations in a site (a
        site's layout, or a location's own way out of its site), or one of each. For one
        that was forgotten, or that an event in play made; a way that exists already gets
        the new words.
        """
        from_loc, to_loc = self._key(from_loc), self._key(to_loc)
        if from_loc is None or to_loc is None:
            return False
        if from_loc == to_loc:
            print(f"[ERROR] '{from_loc}' can't be connected to itself", file=sys.stderr)
            return False
        places = self._load_entities(self.locations_file)
        was = ""
        for here, there in ((from_loc, to_loc), (to_loc, from_loc)):
            exits = places[here].setdefault('connections', [])
            old = next((c for c in exits if c['to'] == there), None)
            if old is None:
                exits.append({'to': there, 'path': path})
            else:
                was = old.get('path') or ""
                old['path'] = path
        if not self._save_entities(self.locations_file, places):
            return False
        print(f"[SUCCESS] Connected {from_loc} and {to_loc}: {path}" + (f" (was: {was})" if was else ""))
        return True

    def _exit_between(self, places: dict, here: str, there: str) -> tuple[str, str]:
        """The ends of the exit that joins two places: they themselves, or the ends of the
        only exit between their sites. Raises LocationError."""
        import sites
        from ways import exit_text
        if any(c['to'] == there for c in places[here].get('connections') or []):
            return here, there
        found = [] if sites.same_site(here, there) else [
            (key, c['to']) for key, place in places.items() for c in place.get('connections') or []
            if sites.same_site(key, here) and sites.same_site(c['to'], there)]
        if len(found) == 1:
            return found[0]
        if found:
            raise LocationError(f"Several exits join {here} and {there}: "
                                + "; ".join(f"{a} and {b}" for a, b in found)
                                + ". Give the two ends of the one you mean.")
        exits = "; ".join(exit_text(c) for c in places[here].get('connections') or [])
        raise LocationError(f"No exit joins {here} and {there}. {here}'s exits: {exits or 'none'}.")

    def _set_blocked(self, here: str, there: str, why: str) -> tuple[str, str, str]:
        """Block an exit at both ends (`why`), or open it again (''). Returns its ends and
        its path. Raises LocationError."""
        from world_ids import WorldIds
        ids, ends = WorldIds(self.json_ops), []
        for name in (here, there):
            cid, error = ids.resolve_as(name, ("location",))
            if error:
                raise LocationError(error)
            ends.append(cid.partition(":")[2])
        places = self._load_entities(self.locations_file)
        a, b = self._exit_between(places, *ends)
        path = ""
        for x, y in ((a, b), (b, a)):
            for c in places[x].get('connections') or []:
                if c['to'] == y:
                    path = c.get('path') or ""
                    c.pop('blocked', None)
                    if why:
                        c['blocked'] = why
        self._save_entities(self.locations_file, places)
        return a, b, path

    def block_exit(self, here: str, there: str, why: str) -> tuple[str, str, str]:
        """Nobody can take the exit between two places until it is open again: a trip stops
        before it (travel.py). `why` is what one finds there."""
        why = " ".join(str(why or "").split())
        if not why:
            raise LocationError("Say why the exit is blocked: what one finds there.")
        return self._set_blocked(here, there, why)

    def unblock_exit(self, here: str, there: str) -> tuple[str, str, str]:
        return self._set_blocked(here, there, "")

    def set_description(self, name: str, description: str, add: bool = False) -> tuple[str, str, str]:
        """What a place is like, written before it is narrated: all of it anew, or with
        `add` one more detail after what is there. Returns (key, the text before, the text
        now); raises LocationError."""
        from consequence_manager import sentence
        from world_ids import WorldIds
        text = " ".join(str(description or "").split())
        if not text:
            raise LocationError("An empty description: write what the place is like.")
        cid, error = WorldIds(self.json_ops).resolve_as(name, ("location",))
        if error:
            raise LocationError(error)
        key = cid.partition(":")[2]
        before = str((self._get_entity(self.locations_file, key) or {}).get("description") or "").strip()
        now = f"{sentence(before)} {text}" if add and before else text
        if not self._update_entity(self.locations_file, key, {"description": now}):
            raise LocationError(f"The description of {key} couldn't be saved.")
        return key, before, now

    def get_location(self, name: str) -> dict[str, Any] | None:
        """A recorded place's data, found as `_key` finds it; None, with the error
        printed, if there is no such place."""
        key = self._key(name)
        return None if key is None else self._load_entities(self.locations_file).get(key)

    def list_locations(self) -> list[str]:
        """
        List all location names
        """
        locations = self._load_entities(self.locations_file)
        return list(locations.keys())

    def get_connections(self, name: str) -> list[dict[str, str]]:
        """
        Get connections for a location
        """
        location = self.get_location(name)
        if location:
            return location.get('connections', [])
        return []


def list_lines(keys: list[str]) -> list[str]:
    """The places as a list, sorted by name without a leading "The": each site,
    with its locations indented under it ("The Keel#Scrubber Plant" under "The
    Keel")."""
    import sites
    from entity_aliases import list_order
    groups: dict[str, list[str]] = {}
    for key in keys:
        groups.setdefault(sites.site_of(key), []).append(key)
    lines = []
    for site in sorted(groups, key=list_order):
        inside = sorted((k for k in groups[site] if sites.in_site(k)),
                        key=lambda k: list_order(sites.own_name(k)))
        lines.append(f"  - {site}")
        lines += [f"    - {key}" for key in inside]
    return lines


def _show(manager, name: str) -> str | None:
    """A place as the GM reads it: where it is, its other names, then its card, the
    one a move there prints (cards.py). None, with the error printed, if unknown."""
    from cards import Cards
    from world_ids import WorldIds
    cid, error = WorldIds(manager.json_ops).resolve_as(name, ("location",))
    if error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return None
    key = cid.partition(":")[2]
    place = (manager.json_ops.load_json(manager.locations_file) or {}).get(key) or {}
    lines = [f"=== {key} ==="]
    if place.get("position"):
        lines.append(f"where: {place['position']}")
    if place.get("aliases"):
        lines.append(f"also called: {', '.join(place['aliases'])}")
    return "\n".join(lines + Cards(manager.json_ops).location_card(key))


def _presence(manager, args) -> None:
    """gm-location.sh presence <site> [<faction>=N ...] [--remove <faction>]."""
    from factions import FactionError, FactionManager, known
    m = FactionManager(manager.json_ops)
    try:
        key, here = m.set_presence(args.name, args.values, args.remove)
    except FactionError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        sys.exit(1)
    for note in m.notes:
        print(f"[NOTE] {note}")
    names = known(manager.json_ops)
    print(f"{key}: " + (", ".join(f"{names.get(f, {}).get('name', f)} {n}" for f, n in here.items())
                        or "no presence written"))


def build_parser():
    import argparse

    from cli_output import Parser
    parser = Parser(
        "gm-location.sh", "places: sites, the locations in them, and the exits between them.",
        notes='A location in a site is "<Site>#<Location>" ("The Saffron House#Ilaria\'s Room"); its own '
              "name is enough while no other has it.")
    sub = parser.add_subparsers(dest='action')
    p = sub.add_parser(
        'add', help="a new place, with its exits",
        description="A new place, written before it is narrated. Every site but the first comes with an "
                    "--exit to a place on record, one for each place it leads to; the locations of a "
                    "site reach each other and need none.",
        notes='gm-location.sh add "Volcano Temple" "north of the village" "Black obsidian steps climb '
              'into fog." --exit "The Village" "a rocky path"')
    p.add_argument('name', help="its name")
    p.add_argument('position', metavar="where", help='where it is ("two streets down from Lantern Row")')
    p.add_argument('description', nargs='?', default='',
                   help="what it is like, a sentence or two; left out for a place only talked about, "
                        "which nobody can go to until it is described")
    p.add_argument('--exit', action='append', nargs=2, dest='exits', default=[], metavar=('place', 'how'),
                   help='a way to a place on record, and how one gets there; one that begins with '
                        '"hidden" is taken by no trip until it is found')
    p.add_argument('--alias', action='append', dest='aliases', metavar="name",
                   help='a shorter name the story will use ("the Yard")')
    p.add_argument('--no-alias', action='store_true', dest='no_alias', help=argparse.SUPPRESS)
    p.add_argument('--another', action='store_true', help="another place, though it reads like one on record")
    p = sub.add_parser(
        'describe', help="what a place is like: one more detail, or all of it anew",
        description="What is there every time one comes to a place: one more detail (--add), or all of it "
                    "anew, which replaces the old text and prints it.")
    p.add_argument('name', metavar="place", help="which")
    p.add_argument('description', nargs='?', metavar="all of it", help="what it is like, all of it anew")
    p.add_argument('--add', metavar="detail", help="one more detail, after what is there")
    p = sub.add_parser('alias', help="shorter names")
    p.add_argument('name', metavar="place", help="which")
    p.add_argument('aliases', nargs='*', metavar="name", help="each to add")
    p.add_argument('--remove', action='append', metavar="name", default=[], help="one to take off")
    p = sub.add_parser(
        'connect', help="a way between two places that was forgotten, or that an event made",
        description="A way between two places, at both ends: one that was forgotten, or that an event in "
                    "play made (a wall blown open), never because the player needs it. A way that "
                    "exists already gets the new words.")
    p.add_argument('from_loc', metavar="place", help="one end")
    p.add_argument('to_loc', metavar="other place", help="the other")
    p.add_argument('path', metavar="how", help="how one gets from one to the other")
    p = sub.add_parser('block', help="nobody can take an exit for now: a trip stops before it")
    p.add_argument('from_loc', metavar="place", help="one end")
    p.add_argument('to_loc', metavar="other place", help="the other")
    p.add_argument('why', help='what one finds there ("a bulkhead has sealed itself")')
    p = sub.add_parser('unblock', help="the exit is open again")
    p.add_argument('from_loc', metavar="place", help="one end")
    p.add_argument('to_loc', metavar="other place", help="the other")
    p = sub.add_parser('presence', help="how strong each faction is at a site",
                       description="How strong each faction is at a site, and so in all its locations: from 0 "
                                   "(not there: an enemy's headquarters) to 5 (they run it). Without "
                                   "values: what is written.")
    p.add_argument('name', metavar="site", help="which")
    p.add_argument('values', nargs='*', metavar="[<faction>=N...]", help="each to write")
    p.add_argument('--remove', action='append', metavar="faction", default=[], help="one to forget here")
    p = sub.add_parser('item', help="what the story left or hid at a place",
                       description="What the story left or hid at a place, not all that is there. From a "
                                   "person's hands: gm-item.sh give.")
    p.add_argument('item_action', choices=['add', 'remove'], help="put it there, or take it away")
    p.add_argument('name', metavar="place", help="where")
    p.add_argument('item', help='add: "<name>: <note>" ("rusted key: opens the crypt"); remove: its name')
    p.add_argument('--concealed', action='store_true', help="hidden there")
    p.add_argument('--where', metavar="text", default='', help='where in the place ("behind the mirror")')
    p = sub.add_parser('show', help="a place's card: where it is, its exits, what a move there prints")
    p.add_argument('name', metavar="place", help="which")
    p = sub.add_parser('connections', help="a place's exits, in one line")
    p.add_argument('name', metavar="place", help="which")
    sub.add_parser('list', help="every place, the locations under their site")
    return parser


def main():
    args = build_parser().parse_args()
    manager = LocationManager()

    if args.action == 'add':
        if args.aliases and args.no_alias:
            print("[ERROR] Give --alias or --no-alias, not both.", file=sys.stderr)
            sys.exit(1)
        if not manager.add_location(args.name, args.position, args.description,
                                    aliases=args.aliases, another=args.another, exits=args.exits):
            sys.exit(1)

    elif args.action == 'alias':
        from world_ids import change_aliases
        try:
            key, aliases = change_aliases(manager.json_ops, "location", args.name,
                                          args.aliases, args.remove)
        except ValueError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            sys.exit(1)
        print(f"{key}: also called {', '.join(aliases)}" if aliases else f"{key}: no aliases")

    elif args.action == 'connect':
        if not manager.connect_locations(args.from_loc, args.to_loc, args.path):
            sys.exit(1)

    elif args.action in ('block', 'unblock'):
        try:
            a, b, path = (manager.block_exit(args.from_loc, args.to_loc, args.why)
                          if args.action == 'block' else manager.unblock_exit(args.from_loc, args.to_loc))
        except LocationError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            sys.exit(1)
        way = f"between {a} and {b}" + (f" ({path})" if path else "")
        print(f"[SUCCESS] Blocked {way}: {args.why}" if args.action == 'block' else
              f"[SUCCESS] Open again {way}")

    elif args.action == 'describe':
        try:
            if bool(args.description) == bool(args.add):
                raise LocationError("Give what the place is like, all of it, or --add with one more detail.")
            key, before, now = manager.set_description(args.name, args.add or args.description, bool(args.add))
        except LocationError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            sys.exit(1)
        if args.add:
            print(f"[SUCCESS] Added to the description of {key}\n  It is now: {now}")
        else:
            print(f"[SUCCESS] Updated description for {key}" + (f"\n  It was: {before}" if before else ""))

    elif args.action == 'presence':
        _presence(manager, args)

    elif args.action == 'show':
        text = _show(manager, args.name)
        if text is None:
            sys.exit(1)
        print(text)

    elif args.action == 'item':
        import items
        try:
            print(items.add_to_place(manager.json_ops, args.name, args.item, args.concealed,
                                     args.where) if args.item_action == 'add' else
                  items.remove_from_place(manager.json_ops, args.name, args.item))
        except items.ItemError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            sys.exit(1)

    elif args.action == 'list':
        lines = list_lines(manager.list_locations())
        print("\n".join(lines) if lines else "No locations found")

    elif args.action == 'connections':
        key = manager._key(args.name)
        if key is None:
            sys.exit(1)
        from ways import exit_text
        exits = manager.get_connections(key)
        print(f"Exits of {key}: " + "; ".join(exit_text(c) for c in exits)
              if exits else f"{key} has no recorded exits.")


if __name__ == "__main__":
    main()
