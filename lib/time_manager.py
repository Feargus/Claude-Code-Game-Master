#!/usr/bin/env python3
"""
In-game time: one real date and time, advanced by durations.

`game_time` in campaign-overview.json is the single source of truth, e.g.
"2187-10-26T04:30", on the real (Gregorian) calendar. The date and the time of day in
words are worked out from it wherever they are shown (`describe`). The GM estimates how
long something takes; this script does the arithmetic, the same way the dice script does.

Every change, `advance` or `set`, recomputes the time clocks from the new time
(see threat_clocks.py).
"""

import contextlib
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import time_walk  # noqa: E402
from campaign_manager import CampaignManager
from game_time import STORED_FORMAT, TimeError, current_time  # TimeError: one class
from json_ops import JsonOperations
from threat_clocks import ThreatClockManager

# (first hour of the day, word), in order. Midnight
# wraps around 00:00, so it appears at both ends; "Small hours" keeps the night
# from being cut in two.
MAX_MOMENTS = 5000                   # moments in one step, at most (a runaway guard)

TIMES_OF_DAY = [
    (0, "Midnight"),
    (1, "Small hours"),
    (5, "Dawn"),
    (7, "Morning"),
    (11, "Noon"),
    (13, "Afternoon"),
    (17, "Evening"),
    (19, "Dusk"),
    (21, "Night"),
    (23, "Midnight"),
]

# Spelled out rather than taken from the system locale, so the date always reads
# the same.
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")

MINUTES_PER_UNIT = {
    "m": 1, "min": 1, "mins": 1, "minute": 1, "minutes": 1,
    "h": 60, "hr": 60, "hrs": 60, "hour": 60, "hours": 60,
    "d": 1440, "day": 1440, "days": 1440,
    "w": 10080, "week": 10080, "weeks": 10080,
}
_DURATION_PART = re.compile(r"(\d+)\s*([a-z]+)")


def parse_duration(text: str) -> int:
    """Turn "10m", "4h", "2 days" or "1h 30m" into minutes. Refuses to guess."""
    cleaned = str(text).strip().lower().replace(",", " ")
    parts = _DURATION_PART.findall(cleaned)
    leftover = _DURATION_PART.sub(" ", cleaned).replace(" and ", " ").strip()
    if not parts or leftover:
        raise TimeError(f"Can't read the duration '{text}'. Use e.g. 10m, 4h, 2d, 1w or \"1h 30m\".")

    minutes = 0
    for number, unit in parts:
        if unit not in MINUTES_PER_UNIT:
            raise TimeError(f"Unknown unit '{unit}' in '{text}'. Use m, h, d or w.")
        minutes += int(number) * MINUTES_PER_UNIT[unit]
    if minutes <= 0:
        raise TimeError("A duration must be longer than zero.")
    return minutes


def parse_time(text: str) -> datetime:
    """Read an absolute time such as "2187-10-26 04:30"."""
    try:
        return datetime.fromisoformat(str(text).strip()).replace(second=0, microsecond=0)
    except ValueError:
        raise TimeError(f"Can't read the time '{text}'. Use \"YYYY-MM-DD HH:MM\".") from None


def derive_time_of_day(moment: datetime) -> str:
    return [word for start, word in TIMES_OF_DAY if start <= moment.hour][-1]


def next_time_of_day(after: datetime, words) -> tuple[datetime, str] | None:
    """The first moment after `after` at which one of `words` (time-of-day words, any
    case) holds: the next start of its hours, or the next minute if it holds now (a
    consequence waiting on it is due at once). None for no word."""
    wanted = {str(w).strip().lower() for w in words}
    if not wanted:
        return None
    now_word = derive_time_of_day(after)
    if now_word.lower() in wanted:
        return after + timedelta(minutes=1), now_word
    day = after.replace(hour=0, minute=0, second=0, microsecond=0)
    for days in range(2):
        for start, word in TIMES_OF_DAY:
            moment = day + timedelta(days=days, hours=start)
            if moment > after and word.lower() in wanted and derive_time_of_day(moment) == word:
                return moment, word
    return None


def hours_of(word: str) -> str:
    """The hours a time-of-day word covers on the game clock: "11:00–12:59" for
    Noon, "23:00–00:59" for Midnight (it wraps around 00:00); '' if unknown."""
    spans = [(start, TIMES_OF_DAY[i + 1][0] if i + 1 < len(TIMES_OF_DAY) else 24)
             for i, (start, w) in enumerate(TIMES_OF_DAY)
             if w.lower() == str(word).strip().lower()]
    if not spans:
        return ""
    if len(spans) == 2 and spans[0][0] == 0 and spans[-1][1] == 24:  # across midnight
        spans = [(spans[-1][0], spans[0][1])]
    start, end = spans[0]
    return f"{start:02d}:00–{(end - 1) % 24:02d}:59"


def all_hours() -> str:
    """Every time-of-day word with its hours, for help texts and errors."""
    words = list(dict.fromkeys(w for _, w in TIMES_OF_DAY))
    return ", ".join(f"{w.lower()} {hours_of(w)}" for w in words)


def derive_date(moment: datetime) -> str:
    return f"{DAYS[moment.weekday()]}, {moment.day} {MONTHS[moment.month - 1]} {moment.year}"


def describe(moment: datetime) -> str:
    return f"{moment:%H:%M} ({derive_time_of_day(moment)}), {derive_date(moment)}"


class TimeManager:
    """Read and change a campaign's game time."""

    def __init__(self, world_state_dir: str | None = None):
        self.world_state_dir = world_state_dir
        manager = CampaignManager(world_state_dir) if world_state_dir else CampaignManager()
        self.campaign_dir = manager.get_active_campaign_dir()
        if self.campaign_dir is None:
            raise TimeError("No active campaign. Run /new-game or /import first.")
        self.json_ops = JsonOperations(str(self.campaign_dir))
        self.rule_changes: list = []

    def get_game_time(self) -> datetime | None:
        return current_time(self.json_ops)

    def now(self) -> datetime:
        """The game time; TimeError if the campaign has none yet."""
        moment = self.get_game_time()
        if moment is None:
            raise TimeError("The campaign has no game time yet. "
                            "Set it once with: gm-time.sh set \"YYYY-MM-DD HH:MM\"")
        return moment

    def _write(self, moment: datetime) -> None:
        data = self.json_ops.load_json("campaign-overview.json") or {}
        data["game_time"] = moment.strftime(STORED_FORMAT)
        if not self.json_ops.save_json("campaign-overview.json", data):
            raise TimeError("Failed to save the time.")

    def _update_clocks(self, moment: datetime) -> dict[str, dict]:
        return ThreatClockManager(self.world_state_dir).update_time_clocks(moment)

    def _apply_rates(self, before, after) -> None:
        """The world's rules with a rate move by the time passed (rule_time.py); what
        they did is kept in `self.rule_changes` for the output."""
        import rule_time
        self.rule_changes = rule_time.apply(self.json_ops, before, after)

    def set_time(self, moment: datetime) -> dict[str, dict]:
        """Set the time outright: one jump (a campaign's start, a correction), with no
        consequence check (main does one). Returns the time clocks that moved."""
        before = self.get_game_time()
        self._write(moment)
        moved = self._update_clocks(moment)
        self._apply_rates(before, moment)
        self.moments = [{"at": moment, "clocks": moved, "rules": self.rule_changes, "fired": [],
                         "stops": []}]
        return moved

    def advance(self, minutes: int, on_the_way: bool = False, through: list[str] | None = None,
                through_all: bool = False, resting: bool = False) -> dict[str, dict]:
        """Let time pass, from one moment at which something changes by itself to the
        next (time_walk.py): at each, the time is set, the time clocks move, the
        world's rules move, and the consequences are checked, so that each sees the
        time at which it happens. What each moment did is kept in `self.moments`
        ({"at", "clocks", "rules", "fired", "stops"}); `self.fired_before` holds the
        ids of the consequences that had fired already and weren't resolved.

        Time stops at the first moment with something to play now (time_stops.py),
        before the end: `self.stopped` is that moment, `self.end` where the step
        would have ended. `through`: names (a rule, "<rule>:<outcome>", a
        consequence's id, a clock) that don't stop it; `through_all`: nothing does.
        `on_the_way`: a journey's time (no place, only the party present). `resting`:
        the character lies still (asleep, a hospital bed): wounds heal faster
        (body_time.py). Returns
        the time clocks that moved, as they stand at the end."""
        self.now()
        self.begin(on_the_way, through, through_all, resting)
        return self.walk(minutes)

    def begin(self, on_the_way: bool = False, through: list[str] | None = None,
              through_all: bool = False, resting: bool = False) -> None:
        """What holds for a whole step, before its time passes (walk): what doesn't stop
        it, where the character is and with whom, what had fired before. A
        trip through several places (travel.py) is one step of several walks."""
        import time_stops
        from consequence_manager import unresolved
        self.through = time_stops.Through(self.world_state_dir, self.json_ops, through, through_all)
        self.here = time_stops.here(self.json_ops, on_the_way)
        self.start, self.stopped = self.get_game_time(), None
        self.journey, self.resting = on_the_way, resting and not on_the_way
        self.moments, self.rule_changes = [], []
        self.fired_before = {c.get("id") for c in unresolved(self.json_ops)}

    def walk(self, minutes: int) -> dict[str, dict]:
        """Let the minutes pass from moment to moment, as `advance` says, within the step
        that `begin` began. Returns the time clocks that moved."""
        import faction_rules
        moved = self._walk(minutes)
        faction_rules.let_pass(self.json_ops, self.get_game_time())
        return moved

    def _walk(self, minutes: int) -> dict[str, dict]:
        import time_stops
        moment, moved = self.now(), {}
        end = self.end = moment + timedelta(minutes=minutes)
        place, present = self.here
        for _ in range(MAX_MOMENTS):
            nxt = time_walk.next_moment(self.world_state_dir, self.json_ops, moment)
            to = end if nxt is None or nxt[0] >= end else max(nxt[0], moment + timedelta(minutes=1))
            step = self._step(moment, to, self.journey)
            step["stops"] = time_stops.judge(self.json_ops, step, self.through, place, present)
            self.moments.append(step)
            self.rule_changes += step["rules"]
            for name, clock in step["clocks"].items():
                fired = (moved.get(name) or {}).get("fired", []) + clock.get("fired", [])
                moved[name] = dict(clock, fired=fired)
            moment = to
            if moment >= end:
                return moved
            if step["stops"] and not self.through.everything:
                self.stopped = moment
                return moved
        raise TimeError(f"Time stopped at {describe(moment)}: more than {MAX_MOMENTS} moments "
                        f"in one step. Advance in shorter steps.")

    def _step(self, before: datetime, after: datetime, on_the_way: bool) -> dict[str, Any]:
        """One moment of the walk: everything that happens at `after`."""
        import rule_time
        from consequence_manager import ConsequenceManager
        self._write(after)
        with contextlib.redirect_stdout(sys.stderr):        # the managers announce themselves
            clocks = self._update_clocks(after)
        rules = rule_time.apply(self.json_ops, before, after)
        with contextlib.redirect_stdout(sys.stderr):
            fired = ConsequenceManager(self.world_state_dir).tick_from_session(on_the_way)["fired"]
        import body_time
        healed = body_time.recover(self.json_ops, before, after, getattr(self, "resting", False))
        return {"at": after, "clocks": clocks, "rules": rules, "fired": fired, "healed": healed}


def print_rule_changes(manager: "TimeManager") -> None:
    """What the world's rules did as time passed (rates, states, bags, budgets)."""
    import world_rules
    for report in manager.rule_changes:
        print("\n".join(world_rules.report_lines(manager.json_ops, report)))


def format_duration(minutes: int) -> str:
    """'3d 4h 20m', the zero parts left out; parse_duration reads it back."""
    days, rest = divmod(int(minutes), 24 * 60)
    parts = [f"{days}d"] if days else []
    parts += [f"{rest // 60}h"] if rest // 60 else []
    parts += [f"{rest % 60}m"] if rest % 60 else []
    return " ".join(parts) or "0m"


def first_line(manager: "TimeManager") -> list[str]:
    """The step's first line: the new time; where time stopped before the end,
    [STOPPED] with what is left and the command to go on."""
    if not manager.stopped:
        return [f"[SUCCESS] {describe(manager.get_game_time())}"]
    passed = int((manager.get_game_time() - manager.start).total_seconds() // 60)
    whole = int((manager.end - manager.start).total_seconds() // 60)
    left = format_duration(whole - passed)
    flags = manager.through.args() + (" --rest" if manager.resting else "")
    return [f"[STOPPED] {describe(manager.stopped)}: {left} of the {format_duration(whole)} left",
            f"  To go on: bash tools/gm-time.sh advance \"{left}\"{flags} "
            f"(add --through \"<name>\" for what shouldn't stop it again)"]


def print_moments(manager: "TimeManager") -> None:
    """What happened as time passed, after first_line. The moments with something
    to play now are printed in full, each under its time; the rest is the timeline,
    identical lines grouped with their times (time_stops.py); then the consequences
    that fired earlier and still aren't resolved."""
    import antagonist
    import faction_rules
    import news
    import time_stops
    import world_rules
    from consequence_manager import print_fired
    place, present = manager.here
    full = [m for m in manager.moments if m["stops"]]
    routine = [m for m in manager.moments if not m["stops"]]
    lines = time_stops.timeline_lines(manager.json_ops, routine, place, present, manager.through)
    if lines:
        print("\nMeanwhile (routine; narrate later what the character would notice):")
        print("\n".join(lines))
    for c in time_stops.routine_fired(routine):
        print()
        print_fired([c])
    healed = [f"  {describe(m['at'])}: {line}" for m in manager.moments for line in m.get("healed") or []]
    if healed:
        print("\nWhat healed, the character's where no name is given (narrate it when they'd notice: a bruise "
              "faded, a stiff arm working again):")
        print("\n".join(healed))
    for m in full:
        # the first line gave the time it stopped
        print("" if m["at"] == manager.stopped else f"\nAt {describe(m['at'])}:")
        print_clocks(m["clocks"])
        for report in m["rules"]:
            print("\n".join(world_rules.report_lines(manager.json_ops, report)))
        print_fired(m["fired"])
    # On a journey an ask waits for the arrival, and the new scene (travel.py).
    offers = time_stops.drew_an_ask(manager.moments) and not manager.journey
    owed = (faction_rules.owed_lines(manager.json_ops)
            + (faction_rules.offer_lines(manager.json_ops) if offers else [])
            + antagonist.next_step(manager.json_ops))
    if owed:
        print("\n" + "\n".join(owed))
    from consequence_manager import unresolved_lines
    # A piece of the news comes along; on a journey, with the arrival (travel.py).
    comes = [] if manager.journey or manager.stopped else news.along(manager.json_ops)
    for lines in (unresolved_lines(manager.json_ops, manager.fired_before), comes, news.do_line(manager.json_ops)):
        if lines:
            print("\n" + "\n".join(lines))


def print_clocks(moved: dict[str, dict]) -> None:
    """The clocks that moved; one that set something off is announced by that alone, since
    the consequence says which clock fired it."""
    from consequence_manager import print_fired
    for name, clock in moved.items():
        if clock.get("fired"):
            continue
        print(f"Clock {name}: {clock['current']}/{clock['max']}"
              + (f" — {clock['text']}" if clock.get("text") else ""))
        if clock["current"] >= clock["max"]:
            print(f"[DO] {name} is full and brings nothing by itself: play what that means")
    print_fired([c for clock in moved.values() for c in clock.get("fired", [])])


def add_through(parser) -> None:
    """--through, as `advance` and a trip (travel.py) take it; `through` reads it."""
    parser.add_argument("--through", action="append", nargs="?", metavar="name", default=[],
                        help='don\'t stop for this: a world rule ("<rule>", or "<rule>:<outcome>"), a '
                             "consequence's id or a clock. Without a name: stop for nothing (a montage)")


def through(args) -> dict[str, Any]:
    return {"through": [name for name in args.through if name], "through_all": None in args.through}


def build_parser():
    from cli_output import Parser
    parser = Parser("gm-time.sh", "the in-game time, a real date and time.", default="show")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("show", help="what time it is; gm-time.sh alone shows it too")
    p = sub.add_parser("advance", help="let time pass, up to the first moment with something to play now",
                       description="Let time pass. It goes from one moment at which something changes to "
                                   "the next (a clock, a world rule, a consequence), each printed with its "
                                   "time, and stops at the first one with something to play now.")
    p.add_argument("duration", nargs="+", metavar="<duration>", help="10m, 4h, 2d, 1w, 1h 30m")
    add_through(p)
    p.add_argument("--rest", action="store_true",
                   help="the character lies still (asleep, in a hospital bed): wounds heal twice as fast")
    p = sub.add_parser("set", help="put the clock at a time: a campaign's start, or a correction",
                       description="Put the clock at a time, in one jump: a campaign's start, or a "
                                   "correction. Time clocks are recomputed, and what matches the new time "
                                   "fires.")
    p.add_argument("time", nargs="+", metavar="<time>", help='"YYYY-MM-DD HH:MM"')
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        manager = TimeManager()
        if args.action == "advance":
            manager.advance(parse_duration(" ".join(args.duration)), **through(args), resting=args.rest)
            print("\n".join(first_line(manager)))
            print_moments(manager)
        elif args.action == "set":
            from consequence_manager import (
                ConsequenceManager,
                print_fired,
                unresolved,
                unresolved_lines,
            )
            before = {c.get("id") for c in unresolved(manager.json_ops)}
            moved = manager.set_time(parse_time(" ".join(args.time)))
            print(f"Time set: {describe(manager.get_game_time())}")
            print_clocks(moved)
            print_rule_changes(manager)
            with contextlib.redirect_stdout(sys.stderr):
                result = ConsequenceManager(manager.world_state_dir).tick_from_session()
            print_fired(result['fired'])
            for line in unresolved_lines(manager.json_ops, before):
                print(line)
        else:
            moment = manager.get_game_time()
            print(f"Time: {describe(moment)}" if moment else
                  "No game time yet. Set it once with: gm-time.sh set \"YYYY-MM-DD HH:MM\"")
    except TimeError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
