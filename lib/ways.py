#!/usr/bin/env python3
"""The ways between places: the exits on record, and the shortest way over them.

A place's `connections` are its exits, recorded at both ends (locations.json):

    {"to": "The Upper Floors", "path": "a rope bridge", "blocked": "the ropes are cut"}

`path` is how one gets from one to the other; `blocked`, only while it is, why nobody can.
One whose `path` begins with "hidden" is there, but no trip takes it until it is found and
gets new words (`connect`). Every site has a way to another one from the moment it is recorded (`gm-location.sh add
--exit`). A new way later puts an oversight right or follows an event in play
(`connect`); none is there because the player needs it.

A trip (travel.py) goes the shortest way, over the fewest sites. The locations of a site
reach each other, so a site counts as one place on the way, and an exit of one of its
locations as an exit of the site.
"""

import sys
from collections import deque
from pathlib import Path
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).parent))

import sites


class Leg(NamedTuple):
    """One exit on the way, from the place it leaves to the place it reaches."""
    start: str
    end: str
    path: str
    blocked: str


def find(places: dict[str, Any], here: str, goal: str, around: bool = False) -> list[Leg] | None:
    """The legs of the shortest way from `here` to `goal`; [] within one site, None if no
    way is on record but hidden ones. A blocked exit is a way too (a trip gets as far as
    it), unless `around`: then only the open ones count."""
    exits: dict[str, list[Leg]] = {}
    for key, place in places.items():
        for c in (place or {}).get("connections") or []:
            leg = Leg(key, c["to"], c.get("path") or "", c.get("blocked") or "")
            if leg.end in places and not (around and leg.blocked) \
                    and not leg.path.lower().startswith("hidden"):
                exits.setdefault(sites.site_of(key), []).append(leg)
    first, last = sites.site_of(here), sites.site_of(goal)
    came: dict[str, Leg | None] = {first: None}
    todo = deque([first])
    while todo and last not in came:
        # of several exits to one site: an open one, then the one where the party is or goes
        for leg in sorted(exits.get(todo.popleft(), []),
                          key=lambda x: (bool(x.blocked), x.start != here, x.end != goal)):
            site = sites.site_of(leg.end)
            if site not in came:
                came[site] = leg
                todo.append(site)
    if last not in came:
        return None
    legs = []
    while (leg := came[last]) is not None:
        legs.append(leg)
        last = sites.site_of(leg.start)
    return legs[::-1]


def words(legs: list[Leg]) -> str:
    """The way in words, without its ends: "the tide stair → The Stair → a rope bridge"."""
    out = []
    for leg in legs:
        out += [leg.path or "the way on", sites.site_of(leg.end)]
    return " → ".join(out[:-1])


def exit_text(exit_: dict[str, Any], seen_from: str = "") -> str:
    """An exit in words: "The Upper Floors (a rope bridge)", and why it is blocked while it
    is. A location of the same site as `seen_from` goes by its own name."""
    to = exit_["to"]
    name = sites.own_name(to) if seen_from and sites.same_site(to, seen_from) else to
    said = [exit_["path"]] if exit_.get("path") else []
    said += [f"BLOCKED: {exit_['blocked']}"] if exit_.get("blocked") else []
    return f"{name} ({'; '.join(said)})" if said else name
