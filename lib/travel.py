"""A trip: the party goes from one place to another (gm-session.sh move).

From one site to another it takes the shortest way over the exits on record (ways.py),
and the output says which: how the party went, what the places it passed are like, and
the factions with eyes there. For the GM that is mostly a sentence or two of colour. The
trip stops where something happens on the way:

- a consequence that waits at a place it passes fires: the party is at that place;
- the next exit is blocked: the party is at the place before it;
- time stops between two places (time_stops.py): the party is at the last one it passed.

The output then says what is left of the journey and how to go on. The travel time
(`--takes`) passes in equal parts from place to place, before each arrival, so that clocks
and hours fit; on the way the character is at no place, with the party alone.

`--through` as in gm-time.sh advance: what doesn't stop the trip. `--around`: the character
knows what is blocked and goes another way. `--together`: everyone in the scene comes along,
so the scene goes on, as in the next room of a house. `--cut`: no trip at all, the story goes
on there (a new character, a jump).

What refuses a trip does so before anything changes: a place that isn't recorded or not
described (the destination, or one on the way), no way on record, a duration or a name that
can't be read.
"""

import contextlib
import sys
from typing import Any

import sites
import time_stops
import ways
from session_manager import SessionManager
from time_manager import (
    TimeManager,
    add_through,
    describe,
    format_duration,
    parse_duration,
    print_moments,
    through,
)


class TravelError(ValueError):
    """A trip that can't be made. The message says what to do."""


class Trip:
    """The way to `goal`, checked; `go` makes the trip as far as it gets and prints it."""

    def __init__(self, world_state_dir=None, goal: str = "", takes: str = "", through=None,
                 through_all: bool = False, around: bool = False, cut: bool = False,
                 together: bool = False):
        self.session = SessionManager(world_state_dir)
        self.ops = self.session.json_ops
        self.goal = self.session.check_destination(goal)
        self.places = self.ops.load_json("locations.json") or {}
        self.start = self.session.location()
        if not self.start:
            raise TravelError("The story hasn't begun yet: bash tools/gm-session.sh begin \"<place>\" \"<who is there>\"...")
        from net_run import jacked_in
        if system := jacked_in(self.ops):
            raise TravelError(f"The character is plugged in here, and in {system}: first out of it, bash tools/gm-net.sh out.")
        self.takes, self.around, self.cut, self.together = takes, around, cut, together
        if cut and takes:
            raise TravelError("--cut has no journey, so no travel time: let time pass with "
                              "bash tools/gm-time.sh advance.")
        self.legs = self._way()
        self.minutes = parse_duration(takes) if takes else 0
        self.clock = TimeManager(world_state_dir)
        self.clock.begin(on_the_way=True, through=through, through_all=through_all)
        if takes:
            self.clock.now()                      # a campaign without a game time has no journeys' time
        self.passed: list[str] = []               # the places behind the party
        scene = self.session._scene() or {}
        here = str(scene.get("location", "")).lower() == self.start.lower()
        self.company = list(scene.get("present") or []) if here and not together else []
        self.after = scene.get("after") if here else None

    def _way(self) -> list[ways.Leg]:
        """The legs of the trip; none within a site, for a cut, or from a place that is gone."""
        if self.cut or self.start not in self.places or sites.same_site(self.start, self.goal):
            return []
        legs = ways.find(self.places, self.start, self.goal, self.around)
        if legs is None and self.around and ways.find(self.places, self.start, self.goal):
            raise TravelError(f"There is no way around: every way there is blocked, from {self.start} "
                              f"to {self.goal}. The party hasn't moved.")
        if legs is None:
            raise TravelError(
                f"There is no way on record from {self.start} to {self.goal}. If one was forgotten: "
                f"bash tools/gm-location.sh connect \"{sites.site_of(self.goal)}\" \"<the place next "
                f"to it>\" \"<how one gets there>\", then move. The party hasn't moved.")
        for i in range(len(legs) - 1):
            self.session.check_destination(self._between(legs, i))
        return legs

    @staticmethod
    def _between(legs: list[ways.Leg], i: int) -> str:
        """The place after leg i of a longer trip: where the party arrives, or the location
        of that site by whose own exit it goes on."""
        onward = legs[i + 1].start
        return onward if sites.in_site(onward) else legs[i].end

    # ---------- the trip ----------

    def go(self) -> None:
        """Make the trip and print it."""
        parts = max(1, len(self.legs))
        for i in range(parts):
            if self.legs and self.legs[i].blocked:
                return self._blocked(i)
            share = self.minutes * (i + 1) // parts - self.minutes * i // parts
            if share:
                self.clock.walk(share)
                if self.clock.stopped:
                    return self._stopped_between(i)
            place = self.goal if i == parts - 1 else self._between(self.legs, i)
            self.session.place_party(place, self.together)
            if i < parts - 1:
                if self._stops_at(place):
                    return self._stopped_at(i, place)
                self.passed.append(place)
        return self._arrived()

    def _stops_at(self, place: str) -> bool:
        """Whether the trip ends for now at a place it passes. The consequences waiting there
        are a moment of the journey, judged as any (time_stops.judge); what time brought in
        the minute of the arrival counts too, since the trip isn't over with this leg."""
        now = self.clock.get_game_time()
        if fired := self._fire():
            moment: dict[str, Any] = {"at": now, "clocks": {}, "rules": [], "fired": fired}
            moment["stops"] = time_stops.judge(self.ops, moment, self.clock.through, place, set())
            self.clock.moments.append(moment)
        stops = not self.clock.through.everything and any(
            m["stops"] for m in self.clock.moments if m["at"] == now)
        if stops:
            self.clock.stopped = now
        return stops

    def _fire(self) -> list[dict[str, Any]]:
        from consequence_manager import ConsequenceManager
        with contextlib.redirect_stdout(sys.stderr):        # the manager announces itself
            return ConsequenceManager(self.session._wsd).tick_from_session()["fired"]

    # ---------- how it ended ----------

    def _time(self, before: str = ", ") -> str:
        return f"{before}{describe(self.clock.get_game_time())}" if self.takes else ""

    def _left(self) -> str:
        """What is left of the travel time."""
        gone = int((self.clock.get_game_time() - self.clock.start).total_seconds() // 60)
        return format_duration(self.minutes - gone)

    def _go_on(self, left: str) -> str:
        flags = (self.clock.through.args() + (" --around" if self.around else "")
                 + (" --together" if self.together else ""))
        return (f"  To go on: bash tools/gm-session.sh move \"{self.goal}\""
                + (f" --takes \"{left}\"" if left else "") + flags)

    def _company(self) -> str:
        """" with Tally and Old Iron": who came along (--together), beside the party."""
        from cli_output import in_words
        present = (self.session._scene() or {}).get("present") if self.together else []
        return f" with {in_words(present)}" if present else ""

    def _arrived(self) -> None:
        self._print(f"[SUCCESS] Moved to {self.goal}{self._company()}{self._time()}", self.legs)
        import news
        from consequence_manager import print_fired
        print_fired(self._fire())
        for line in news.along(self.ops) if self.legs else []:
            print(line)
        self._scene(self.goal)

    def _stopped_at(self, i: int, place: str) -> None:
        left = self._left() if self.takes else ""
        self._print(f"[STOPPED] At {place}, on the way to {self.goal}{self._time()}"
                    + (f": {left} of the journey left" if left else ""),
                    self.legs[:i + 1], self._go_on(left))
        self._scene(place)

    def _stopped_between(self, i: int) -> None:
        past = f", past {self.passed[-1]}" if self.passed else ""
        left = self._left()
        self._print(f"[STOPPED] On the way to {self.goal}{past}{self._time(', at ')}: {left} of the "
                    f"journey left", self.legs[:i + 1], self._go_on(left))

    def _blocked(self, i: int) -> None:
        leg, place = self.legs[i], self.passed.pop() if self.passed else self.start
        by = f" ({leg.path})" if leg.path else ""
        other = ways.find(self.places, place, self.goal, around=True)
        what_now = (
            f"  Another way: {ways.words(other)}: bash tools/gm-session.sh move \"{self.goal}\" --around"
            + (" --together" if self.together else "")
            + (" --takes \"<travel time>\"" if self.takes else "") if other else
            f"  No other way is on record. Once it is open: bash tools/gm-location.sh unblock "
            f"\"{leg.start}\" \"{leg.end}\"")
        if i == 0:
            print(f"[STOPPED] At {place}: the way to {self.goal}{by} is blocked: {leg.blocked}\n{what_now}")
            return
        self._print(f"[STOPPED] At {place}, on the way to {self.goal}{self._time()}: the way on{by} is "
                    f"blocked: {leg.blocked}", self.legs[:i], what_now)
        self._scene(place)

    def _print(self, first: str, legs: list[ways.Leg], *details: str) -> None:
        """The first line, what to do, the way so far with the places passed, then what
        happened as the time passed."""
        print("\n".join([first, *details]))
        if legs:
            print(f"  The way: {ways.words(legs)}")
        for place in self.passed:
            print(self._passed_line(place))
        if self.takes:
            print_moments(self.clock)
        else:
            from consequence_manager import print_fired
            print_fired([c for m in self.clock.moments for c in m["fired"]])
        if self.session.location().lower() != self.start.lower():
            import aims
            import regard
            for line in [*aims.parting(self.ops, self.company), *regard.may_have_seen(self.ops, self.start, self.after)]:
                print(line)

    def _passed_line(self, place: str) -> str:
        """What the GM needs to pass a place in a sentence: what it is like, who has eyes there."""
        import factions
        names = factions.known(self.ops)
        eyes = [f"{names.get(f, {}).get('name', f)} (faction:{f})"
                for f, _ in factions.eyes(self.ops, f"location:{place}")]
        like = str(self.places[place].get("description") or "").strip()
        return f"  Passed {place}: {like}" + (f" Eyes there: {', '.join(eyes)}." if eyes else "")

    def _scene(self, place: str) -> None:
        """The new scene: the jobs and asks that wait for a moment (this one may fit), and the
        place's card; within the site it left, only the location's own lines. Then what the
        source book says of it, in a campaign made from one."""
        import faction_rules
        from cards import Cards
        from loremaster import scene_lines
        for line in faction_rules.offer_lines(self.ops):
            print(line)
        cards = Cards(self.ops)
        within = sites.same_site(self.start, place) and self.start.lower() != place.lower()
        print()
        print("\n".join(cards.location_lines(place) if within else cards.location_card(place)))
        for line in scene_lines(self.session.campaign_dir, place, arriving=True):
            print(line)


def add_command(sub) -> None:
    p = sub.add_parser(
        "move", run=_cmd_move, help="the party goes to a place, the shortest way over the exits on record", description=(
            "The party goes to a recorded, described place, the shortest way over the exits on record; "
            "the output says which way. The trip stops where something happens: a consequence waiting at "
            "a place it passes, a blocked exit, something to play now."))
    p.add_argument("location", nargs="+", metavar="<place>", help="where to, by its name or an alias")
    p.add_argument("--takes", metavar="duration", default="",
                   help="the travel time (20m, 2h); without it no time passes")
    add_through(p)
    p.add_argument("--around", action="store_true",
                   help="the character knows what is blocked and goes another way")
    p.add_argument("--together", action="store_true",
                   help="everyone in the scene comes along (whoever stays: gm-scene.sh leave first)")
    p.add_argument("--cut", action="store_true",
                   help="no trip, the story goes on there (a new character, a jump)")


def _cmd_move(args) -> None:
    Trip(goal=" ".join(args.location), takes=args.takes, **through(args), around=args.around,
         cut=args.cut, together=args.together).go()
