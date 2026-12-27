"""Places (locations.json): sites, the locations in them, and the exits between them."""

from typing import Any

import sites
from entity_manager import EntityManager
from sheet import add_weapon_flags
from validators import refused
from world_ids import WorldIds


class LocationError(ValueError):
    """A change to a place that can't be made. The message says how to fix it."""


class LocationManager(EntityManager):
    """The active campaign's places. What can't be done raises ValueError, and then nothing has changed."""

    def places(self) -> dict[str, Any]:
        return self.json_ops.load_json("locations.json") or {}

    def _save(self, places: dict[str, Any]) -> None:
        self.json_ops.save_json("locations.json", places)

    def key(self, name: str) -> str:
        """The key of a recorded place: by its full name (a location in a site too, "The Gilt
        House#The Kitchens"), in any case, by an alias, or by a location's own name while no other
        location has it."""
        return WorldIds(self.json_ops).key(name, "location")

    def add_location(self, name: str, position: str, description: str = "", aliases=None,
                     another: bool = False, exits=()) -> str:
        """Add a new place. `position`: where it is ("two streets down from Lantern Row");
        `description`: what it is like, a sentence or two. A place named in the story but not yet
        seen can be a sketch, without one: `gm-session.sh move` refuses it until it is described
        (set_description), so a place is on disk before it is narrated. `aliases`: shorter names the
        story will use ("the Yard" for "Old Iron's Yard"), each checked (world_ids.check_alias). A
        name close to an existing place's (world_ids.close_names) is refused unless `another`.
        `exits`: its ways to places on record, [(place, how one gets there)], written at both ends; a
        new site needs one (_ways_in). Returns its name."""
        description, places = str(description or "").strip(), self.places()
        aliases, dropped = WorldIds.drop_needless_aliases([a.strip() for a in aliases or []], name)
        if name in places:
            raise refused([f'{name} is on record already. What it is like: bash tools/gm-location.sh describe "{name}" "<...>"',
                           f'Another way there: bash tools/gm-location.sh connect "{name}" "<place>" "<how one gets there>"'])
        ids = WorldIds(self.json_ops)
        errors = [e for a in aliases if (e := ids.check_alias(a, f"location:{name}"))]
        errors += sites.name_errors(name, places)
        exits, wrong = self._ways_in(name, exits)
        if not errors and not another and (like := self._like_another(ids, name, position, description)):
            errors.append(like)
        if errors + wrong:
            raise refused(errors + wrong)
        places[name] = {'position': position, 'connections': [{'to': place, 'path': how} for place, how in exits],
                        'description': description, 'discovered': self.get_timestamp()}
        if aliases := list(dict.fromkeys(aliases)):
            places[name]['aliases'] = aliases
        for place, how in exits:
            places[place].setdefault('connections', []).append({'to': name, 'path': how})
        self._save(places)
        # One line; "(sketch)" while it has no description (a move there says what to do).
        print(f"[SUCCESS] Added location: {name} ({position})"
              + (f"; also called {', '.join(aliases)}" if aliases else "") + ("" if description else " (sketch)"))
        for note in dropped:
            print(f"  [NOTE] {note}")
        return name

    def _ways_in(self, name: str, exits) -> tuple[list[tuple[str, str]], list[str]]:
        """(the exits a new place comes with, as [(place, how)], what is wrong with them).
        Every site has a way to another one from the start (ways.py), so a new one needs an
        exit as soon as there is another; the locations of a site reach each other."""
        ids, found, errors = WorldIds(self.json_ops), {}, []
        for place, how in exits or ():
            cid, error = ids.resolve_as(place, ("location",))
            how = " ".join(str(how or "").split())
            if error or not how:
                errors.append(error or f"How does one get from {name} to {place}? Say it in a "
                                       f"few words: --exit \"{place}\" \"<how>\".")
            else:
                found[cid.partition(":")[2]] = how
        others = any(not sites.in_site(key) for key in self.places())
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

    def connect_locations(self, from_loc: str, to_loc: str, path: str) -> tuple[str, str]:
        """A way between two recorded places, at both ends: sites, locations in a site (a site's
        layout, or a location's own way out of its site), or one of each. For one that was forgotten,
        or that an event in play made; a way that exists already gets the new words. Returns its ends."""
        a, b = self.key(from_loc), self.key(to_loc)
        if a == b:
            raise LocationError(f"'{a}' can't be connected to itself")
        places, was = self.places(), ""
        for here, there in ((a, b), (b, a)):
            exits = places[here].setdefault('connections', [])
            old = next((c for c in exits if c['to'] == there), None)
            if old is None:
                exits.append({'to': there, 'path': path})
            else:
                was = old.get('path') or ""
                old['path'] = path
        self._save(places)
        print(f"[SUCCESS] Connected {a} and {b}: {path}" + (f" (was: {was})" if was else ""))
        return a, b

    def _exit_between(self, places: dict, here: str, there: str) -> tuple[str, str]:
        """The ends of the exit that joins two places: they themselves, or the ends of the
        only exit between their sites."""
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
        its path."""
        ends, places = [self.key(here), self.key(there)], self.places()
        a, b = self._exit_between(places, *ends)
        path = ""
        for x, y in ((a, b), (b, a)):
            for c in places[x].get('connections') or []:
                if c['to'] == y:
                    path = c.get('path') or ""
                    c.pop('blocked', None)
                    if why:
                        c['blocked'] = why
        self._save(places)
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
        now)."""
        from consequence_manager import sentence
        text = " ".join(str(description or "").split())
        if not text:
            raise LocationError("An empty description: write what the place is like.")
        key, places = self.key(name), self.places()
        before = str(places[key].get("description") or "").strip()
        now = f"{sentence(before)} {text}" if add and before else text
        places[key]["description"] = now
        self._save(places)
        return key, before, now


def list_lines(keys: list[str]) -> list[str]:
    """The places as a list, sorted by name without a leading "The": each site,
    with its locations indented under it ("The Keel#Scrubber Plant" under "The
    Keel")."""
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


def _described(manager: LocationManager, name: str) -> str:
    """A place as the GM reads it: where it is, its other names, then its card, the
    one a move there prints (cards.py)."""
    from cards import Cards
    key = manager.key(name)
    place = manager.places()[key]
    return "\n".join([f"=== {key} ===", *([f"where: {place['position']}"] if place.get("position") else []),
                      *([f"also called: {', '.join(place['aliases'])}"] if place.get("aliases") else []),
                      *Cards(manager.json_ops).location_card(key)])


def build_parser():
    import argparse

    from cli_output import Parser
    parser = Parser(
        "gm-location.sh", "places: sites, the locations in them, and the exits between them.", manager=LocationManager,
        notes='A location in a site is "<Site>#<Location>" ("The Saffron House#Ilaria\'s Room"); its own '
              "name is enough while no other has it.")
    sub = parser.add_subparsers(dest='action')
    p = sub.add_parser(
        'add', run=_cmd_add, help="a new place, with its exits",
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
        'describe', run=_cmd_describe, help="what a place is like: one more detail, or all of it anew",
        description="What is there every time one comes to a place: one more detail (--add), or all of it "
                    "anew, which replaces the old text and prints it.")
    p.add_argument('name', metavar="place", help="which")
    p.add_argument('description', nargs='?', metavar="all of it", help="what it is like, all of it anew")
    p.add_argument('--add', metavar="detail", help="one more detail, after what is there")
    p = sub.add_parser('alias', run=_cmd_alias, help="shorter names")
    p.add_argument('name', metavar="place", help="which")
    p.add_argument('aliases', nargs='*', metavar="name", help="each to add")
    p.add_argument('--remove', action='append', metavar="name", default=[], help="one to take off")
    p = sub.add_parser(
        'connect', run=_cmd_connect, help="a way between two places that was forgotten, or that an event made",
        description="A way between two places, at both ends: one that was forgotten, or that an event in "
                    "play made (a wall blown open), never because the player needs it. A way that "
                    "exists already gets the new words.")
    p.add_argument('from_loc', metavar="place", help="one end")
    p.add_argument('to_loc', metavar="other place", help="the other")
    p.add_argument('path', metavar="how", help="how one gets from one to the other")
    p = sub.add_parser('block', run=_cmd_blocked, help="nobody can take an exit for now: a trip stops before it")
    p.add_argument('from_loc', metavar="place", help="one end")
    p.add_argument('to_loc', metavar="other place", help="the other")
    p.add_argument('why', help='what one finds there ("a bulkhead has sealed itself")')
    p = sub.add_parser('unblock', run=_cmd_blocked, help="the exit is open again")
    p.add_argument('from_loc', metavar="place", help="one end")
    p.add_argument('to_loc', metavar="other place", help="the other")
    p = sub.add_parser('presence', run=_cmd_presence, help="how strong each faction is at a site",
                       description="How strong each faction is at a site, and so in all its locations: from 0 "
                                   "(not there: an enemy's headquarters) to 5 (they run it). Without "
                                   "values: what is written.")
    p.add_argument('name', metavar="site", help="which")
    p.add_argument('values', nargs='*', metavar="[<faction>=N...]", help="each to write")
    p.add_argument('--remove', action='append', metavar="faction", default=[], help="one to forget here")
    p = sub.add_parser('item', run=_cmd_item, help="what the story left or hid at a place",
                       description="What the story left or hid at a place, not all that is there. From a "
                                   "person's hands: gm-item.sh give.")
    p.add_argument('name', metavar="place", help="where")
    p.add_argument('item_action', choices=['add', 'remove'], help="put it there, or take it away")
    p.add_argument('item', help='add: "<name>: <note>" ("rusted key: opens the crypt"); remove: its name')
    p.add_argument('--concealed', action='store_true', help="hidden there")
    p.add_argument('--where', metavar="text", default='', help='where in the place ("behind the mirror")')
    add_weapon_flags(p)
    p = sub.add_parser('show', run=_cmd_show, help="a place's card: where it is, its exits, what a move there prints")
    p.add_argument('names', nargs='+', metavar="place", help="which")
    p = sub.add_parser('connections', run=_cmd_connections, help="a place's exits, in one line")
    p.add_argument('name', metavar="place", help="which")
    sub.add_parser('list', run=_cmd_list, help="every place, the locations under their site")
    return parser


def _cmd_add(manager, args) -> None:
    if args.aliases and args.no_alias:
        raise LocationError("Give --alias or --no-alias, not both.")
    manager.add_location(args.name, args.position, args.description,
                         aliases=args.aliases, another=args.another, exits=args.exits)


def _cmd_describe(manager, args) -> None:
    if bool(args.description) == bool(args.add):
        raise LocationError("Give what the place is like, all of it, or --add with one more detail.")
    key, before, now = manager.set_description(args.name, args.add or args.description, bool(args.add))
    print(f"[SUCCESS] Added to the description of {key}\n  It is now: {now}" if args.add else
          f"[SUCCESS] Updated description for {key}" + (f"\n  It was: {before}" if before else ""))


def _cmd_alias(manager, args) -> None:
    from world_ids import change_aliases, print_aliases
    print_aliases(*change_aliases(manager.json_ops, "location", args.name, args.aliases, args.remove))


def _cmd_connect(manager, args) -> None:
    manager.connect_locations(args.from_loc, args.to_loc, args.path)


def _cmd_blocked(manager, args) -> None:
    """An exit is blocked, or open again."""
    if args.action == 'block':
        a, b, path = manager.block_exit(args.from_loc, args.to_loc, args.why)
    else:
        a, b, path = manager.unblock_exit(args.from_loc, args.to_loc)
    way = f"between {a} and {b}" + (f" ({path})" if path else "")
    print(f"[SUCCESS] Blocked {way}: {args.why}" if args.action == 'block' else f"[SUCCESS] Open again {way}")


def _cmd_presence(manager, args) -> None:
    from factions import FactionManager, known
    m = FactionManager(manager.json_ops)
    key, here = m.set_presence(args.name, args.values, args.remove)
    for note in m.notes:
        print(f"[NOTE] {note}")
    names = known(manager.json_ops)
    print(f"{key}: " + (", ".join(f"{names.get(f, {}).get('name', f)} {n}" for f, n in here.items())
                        or "no presence written"))


def _cmd_item(manager, args) -> None:
    import items
    print(items.add_to_place(manager.json_ops, args.name, args.item, args.concealed, args.where, args.bonus, args.damage)
          if args.item_action == 'add' else items.remove_from_place(manager.json_ops, args.name, args.item))


def _cmd_show(manager, args) -> int:
    from cli_output import show_each
    return show_each(args.names, lambda name: _described(manager, name))


def _cmd_connections(manager, args) -> None:
    from ways import exit_text
    key = manager.key(args.name)
    exits = manager.places()[key].get('connections') or []
    print(f"Exits of {key}: " + "; ".join(exit_text(c) for c in exits) if exits else f"{key} has no recorded exits.")


def _cmd_list(manager, _args) -> None:
    print("\n".join(list_lines(list(manager.places()))) or "No locations found")
