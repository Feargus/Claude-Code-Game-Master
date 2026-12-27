"""
Threat clocks — felt, mounting pressure (a crackdown, an eviction, air running out).

Named segmented clocks that advance on time or events, surfaced in the session
context so stakes are visible and trustworthy. A time clock runs on the in-game
wall clock: it stores when it started and when it is due, and every time change
recomputes how many segments are filled. An event clock is advanced by hand.
A clock only counts. What it brings are consequences waiting on its segments:
signs on the way, and its outcome on the last segment (made with the clock from
its `consequence` text, add_clock); each fires when the clock reaches its
segment. Tone-respecting: a campaign that wants no doom clock simply declares
none.
"""

from datetime import datetime, timedelta
from typing import Any

from entity_manager import EntityManager
from game_time import STORED_FORMAT, current_time
from validators import SHORT, short_name

# A clock is named by a short key ("Tracker", "Slow scrub"): triggers, commands
# and the brief use it, so it must stay as it is. What the clock is about goes
# into its `text`, which can be reworded freely.


def clock_of(trigger) -> tuple[str, int | None]:
    """(clock name, segment or None) of an on_clock trigger ("clock:<name>:<segment>"),
    ('', None) for any other trigger."""
    if not isinstance(trigger, dict) or trigger.get("type") != "on_clock":
        return "", None
    match = str(trigger.get("match", ""))
    rest = match[len("clock:"):] if match.lower().startswith("clock:") else match
    name, _, segment = rest.rpartition(":")
    return (name, int(segment)) if segment.isdigit() and name else (rest, None)


def waiting_on(store, clocks) -> dict[str, list[tuple[int, dict[str, Any]]]]:
    """{clock name: (segment, consequence) for each one still waiting on it, in the order of
    the segments}: the signs on its way, and on the last segment what it brings."""
    out: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    lower = {str(k).lower(): k for k in (clocks or {})}
    for c in (store or {}).get("active", []) if isinstance(store, dict) else []:
        if not isinstance(c, dict) or c.get("fired"):
            continue
        for t in c.get("triggers") or []:
            name, segment = clock_of(t)
            key = lower.get(name.lower())
            if key is not None and segment is not None:
                out.setdefault(key, []).append((segment, c))
    return {key: sorted(waiting, key=lambda pair: pair[0]) for key, waiting in out.items()}


def outcomes(store, clocks) -> dict[str, list[dict[str, Any]]]:
    """{clock name: the consequences still waiting on its last segment}: what each
    clock brings when it is full."""
    full = {key: [c for segment, c in waiting if segment == int(clocks[key].get("max", 1))]
            for key, waiting in waiting_on(store, clocks).items()}
    return {key: waiting for key, waiting in full.items() if waiting}


def due_times(json_ops) -> list[datetime]:
    """When each time clock that still runs is due."""
    return [datetime.strptime(c["due_at"], STORED_FORMAT)
            for c in (json_ops.load_json("threat-clocks.json") or {}).values()
            if c.get("advance_on", "time") == "time" and c.get("due_at")
            and int(c.get("current", 0)) < int(c.get("max", 1))]


def played_out(store, clocks) -> set[str]:
    """The full clocks of `clocks` with nothing left to play: what waited on them has
    fired and is resolved. One that nothing ever waited on isn't among them."""
    lower = {str(k).lower(): k for k in (clocks or {})}
    waited_on = {section: {lower.get(clock_of(t)[0].lower())
                           for c in (store or {}).get(section) or [] for t in c.get("triggers") or []}
                 for section in ("active", "resolved")}
    return {name for name in waited_on["resolved"] - waited_on["active"] - {None}
            if clocks[name].get("current", 0) >= clocks[name].get("max", 1)}


def clock_lines(clocks, store, signs: bool = False) -> list[str]:
    """Clocks, most urgent first: how far and when due, and what happens when one
    fills: the consequences waiting on its last segment (`store`, consequences.json);
    with `signs`, also what waits on the segments before it. What a clock is about is
    its plot's; a full one has fired already, and once that has played out it is left out."""
    from consequence_manager import sentence, shown
    waiting, over = waiting_on(store, clocks), played_out(store, clocks)
    lines = []
    for name, c in ThreatClockManager.by_urgency(clocks):
        if name in over:
            continue
        cur, mx = int(c.get("current", 0)), int(c.get("max", 1))
        if cur >= mx:
            lines.append(f"  clock {name} at {cur}/{mx}: full")
            continue
        lines.append(f"  clock {name} at {cur}/{mx}{ThreatClockManager.due_text(c)}")
        for segment, brings in waiting.get(name, []):
            if segment == mx or signs:
                when = "When full" if segment == mx else f"At {segment}/{mx}"
                lines.append(f"    {when} ({brings['id']}): {sentence(shown(brings))}")
    return lines


def check_name(raw) -> str:
    """A new clock's short name, tidied (single spaces), or ValueError."""
    name = short_name(raw)
    if not name:
        raise ValueError(f"A clock's name is {SHORT} (\"Tracker\", \"Slow scrub\"): triggers and commands use "
                         f"it, so it has to stay the same. Put what the clock is about into its text "
                         f"(gm-clock.sh add \"<short name>\" N --text \"...\"); got '{raw}'.")
    return name


def checked_clock(given: dict[str, Any]) -> dict[str, Any]:
    """A clock written as JSON, with its defaults: "name", "segments" (1), "on" (time, or event), "due_in"
    ("3d") or "due" ("YYYY-MM-DD HH:MM"), "text", "consequence". Raises ValueError."""
    from time_manager import parse_duration, parse_time
    clock = {"on": "time", "segments": 1, **given, "name": check_name(given.get("name"))}
    if not str(clock["segments"]).isdigit() or int(clock["segments"]) < 1:
        raise ValueError(f"segments is a whole number from 1 on, not {clock['segments']!r}.")
    clock["segments"] = int(clock["segments"])
    if clock["on"] not in ("time", "event"):
        raise ValueError(f"'on' is time or event, not {clock['on']!r}.")
    if clock.get("due") and clock.get("due_in"):
        raise ValueError("give due or due_in, not both.")
    if (clock.get("due") or clock.get("due_in")) and clock["on"] != "time":
        raise ValueError("only a time clock has a due time.")
    for field, parse in (("due_in", parse_duration), ("due", parse_time)):
        if clock.get(field):
            parse(clock[field])
    return clock


def _due(due, due_in) -> dict[str, Any]:
    """A due time as add_clock takes it, from what was written: a date and time, or a duration."""
    from time_manager import parse_duration, parse_time
    return {"due_at": parse_time(due) if due else None, "due_in_minutes": parse_duration(due_in) if due_in else None}


class ThreatClockManager(EntityManager):
    def __init__(self, world_state_dir: str | None = None):
        super().__init__(world_state_dir)
        self._wsd = world_state_dir
        self.clocks_file = "threat-clocks.json"

    def _load(self) -> dict[str, Any]:
        return self.json_ops.load_json(self.clocks_file) or {}

    @staticmethod
    def _find(data: dict[str, Any], raw) -> str | None:
        """The key of the clock `raw` names: its short name (case ignored, with or
        without a leading "clock:"), or failing that its whole text. None if none."""
        from world_ids import find_clock  # the one lookup, shared with on_clock triggers
        return find_clock(data, raw) or None

    def key(self, raw, data: dict[str, Any] | None = None) -> str:
        """The key of the clock `raw` names (_find); raises ValueError, with those that are close."""
        if key := self._find(self._load() if data is None else data, raw):
            return key
        from world_ids import WorldIds
        raise ValueError(WorldIds(self.json_ops).resolve_as(raw, ("clock",))[1] or f"No clock '{raw}'.")

    @staticmethod
    def _schedule(clock: dict[str, Any], now: datetime) -> None:
        """Give a time clock the start and due time it lacks: now, and one day per
        segment from now. One made before the campaign has a game time gets them
        when the time is first set."""
        due_at = now + timedelta(days=int(clock.get("max", 1)))
        clock.setdefault("starts_at", now.strftime(STORED_FORMAT))
        clock.setdefault("due_at", due_at.strftime(STORED_FORMAT))

    def add_clock(self, name: str, segments: int, advance_on: str = "time",
                  consequence: str | None = None, plots=None,
                  due_at: datetime | None = None, due_in_minutes: int | None = None,
                  text: str | None = None) -> dict[str, Any]:
        """Add a clock. `name` is its short key (check_name), `text` what it is
        about. A time clock is due at `due_at`, or `due_in_minutes` from now, or
        by default one day per segment from now."""
        name = check_name(name)
        if int(segments) < 1:
            raise ValueError(f"A clock needs at least 1 segment, not {segments}.")
        if advance_on not in ("time", "event"):
            raise ValueError(f"A clock advances on time or event, not {advance_on!r}.")
        if advance_on == "event" and (due_at is not None or due_in_minutes is not None):
            raise ValueError("Only a time clock has a due time: an event clock fills when "
                             "the story advances it (gm-clock.sh advance). Drop --due/--due-in, "
                             "or make it a time clock (--on time).")
        data = self._load()
        taken = self._find(data, name)
        if taken is not None:
            c = data[taken]
            raise ValueError(
                f"A clock '{taken}' exists already ({c.get('current', 0)}/{c.get('max', 1)}); "
                f"adding it again would reset it. Advance it or move its due time "
                f"(gm-clock.sh advance / due), or remove it first (gm-clock.sh remove).")
        entry = {**({"text": str(text).strip()} if str(text or "").strip() else {}),
                 "current": 0, "max": int(segments), "advance_on": advance_on}
        if plots:
            from plot_manager import resolve_plots
            entry["plots"], errors = resolve_plots(self.json_ops, plots)
            if errors:
                raise ValueError(" ".join(errors))
        if advance_on == "time":
            self._set_due(entry, due_at, due_in_minutes)
        data[name] = entry
        self.json_ops.save_json(self.clocks_file, data)
        if str(consequence or "").strip():
            return dict(data[name], outcome=self._add_outcome(name, entry, consequence))
        return data[name]

    def add_written(self, given: dict[str, Any], plots=None) -> dict[str, Any]:
        """Add a clock written as JSON (checked_clock)."""
        clock = checked_clock(given)
        return self.add_clock(clock["name"], clock["segments"], advance_on=clock["on"], text=clock.get("text"),
                              consequence=clock.get("consequence"), plots=plots, **_due(clock.get("due"), clock.get("due_in")))

    def _set_due(self, clock: dict[str, Any], due_at: datetime | None, due_in_minutes: int | None) -> None:
        """When a new time clock starts, and when it is due."""
        now = current_time(self.json_ops)
        if due_in_minutes is not None:
            if now is None:
                raise ValueError("The campaign has no game time yet, so a clock can't "
                                 "be due in a duration. Set the time first, or use --due.")
            due_at = now + timedelta(minutes=due_in_minutes)
        if due_at is not None:
            clock["due_at"] = due_at.strftime(STORED_FORMAT)
        if now is not None:
            self._schedule(clock, now)

    def _add_outcome(self, name: str, clock: dict[str, Any], text: str) -> str:
        """The clock's outcome: a consequence waiting on its last segment, made now,
        so what the clock brings is a consequence like any other (shown, compared,
        fired and resolved the same way). Returns its id; removes the clock and
        raises ValueError if it is refused."""
        import contextlib
        import io

        from consequence_manager import ConsequenceManager
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                return ConsequenceManager(self._wsd).add_consequence(
                    str(text).strip(), trigger_type="on_clock", match=f"{name}:{clock['max']}",
                    plots=clock.get("plots"))
        except ValueError as error:
            self.remove_clock(name)
            raise ValueError(f"The clock's outcome was refused, so the clock wasn't added: {error}") from error

    def _fire_on_clock(self, name: str, before: int, clock: dict[str, Any]) -> list:
        """Fire the on_clock consequences for every segment the clock just reached.

        Called after the clocks file is saved, since a fired consequence may start
        a clock of its own. Returns the fired consequences.
        """
        from consequence_manager import ConsequenceManager
        cm = ConsequenceManager(self._wsd)
        mx = int(clock.get("max", 1))
        fired = []
        for segment in range(before + 1, int(clock.get("current", 0)) + 1):
            fired += cm.fire_event("on_clock", [f"clock:{name}:{segment}"],
                                   f"clock {name} at {segment}/{mx}")
        return fired

    def advance(self, name: str, ticks: int = 1) -> dict[str, Any]:
        """Advance an event clock by hand. The returned clock lists the on_clock
        consequences this fired under `fired` (not saved).

        A time clock is refused: game time fills it, and a push by hand would
        only stall it until time caught up, full at the same moment as before.
        """
        data = self._load()
        name = self.key(name, data)
        c = data[name]
        if c.get("advance_on", "time") == "time":
            raise ValueError(f"'{name}' is a time clock: it fills as game time passes "
                             f"(gm-time.sh), not by hand.")
        if int(ticks) < 1:
            raise ValueError(f"--ticks must be at least 1, not {ticks}.")
        before = int(c.get("current", 0))
        c["current"] = min(c["max"], before + int(ticks))
        self.json_ops.save_json(self.clocks_file, data)
        return dict(c, fired=self._fire_on_clock(name, before, c))

    def move_due(self, name: str, due_at: datetime | None = None, due_in_minutes: int | None = None,
                 shift_minutes: int | None = None) -> dict[str, Any]:
        """Move a time clock's due time; give exactly one of the three.

        `shift_minutes` moves the current due time (negative = earlier),
        `due_in_minutes` counts from the game time, `due_at` is the moment itself.
        The start stays, so the clock is recomputed at once: brought forward, it may
        fill segments now (and fire them); pushed back, it keeps what it has filled
        and waits for time to catch up, since clocks never empty. Returns the clock
        with the on_clock consequences it fired under `fired` (not saved).
        """
        if sum(x is not None for x in (due_at, due_in_minutes, shift_minutes)) != 1:
            raise ValueError("Give exactly one of --earlier, --later, --due-in or --due.")
        data = self._load()
        name = self.key(name, data)
        c = data[name]
        if c.get("advance_on", "time") != "time":
            raise ValueError(f"'{name}' is an event clock: it has no due time. "
                             f"Advance it by hand instead.")
        if int(c.get("current", 0)) >= int(c.get("max", 1)):
            raise ValueError(f"'{name}' is already full.")
        now = current_time(self.json_ops)
        if now is None and due_at is None:
            raise ValueError("The campaign has no game time yet. Set it first, or use --due.")
        if now is not None:
            self._schedule(c, now)
        if shift_minutes is not None:
            due_at = datetime.strptime(c["due_at"], STORED_FORMAT) + timedelta(minutes=shift_minutes)
        elif due_in_minutes is not None:
            due_at = now + timedelta(minutes=due_in_minutes)
        if "starts_at" in c and due_at <= datetime.strptime(c["starts_at"], STORED_FORMAT):
            raise ValueError(f"'{name}' started {c['starts_at'].replace('T', ' ')}; "
                             f"it can't be due before that.")
        c["due_at"] = due_at.strftime(STORED_FORMAT)
        self.json_ops.save_json(self.clocks_file, data)
        moved = self.update_time_clocks(now) if now is not None else {}
        return moved.get(name) or dict(self._load()[name], fired=[])

    def next_moment(self, after: datetime) -> tuple[datetime, list[str]] | None:
        """The earliest moment after `after` at which a time clock reaches its next
        segment (the time `update_time_clocks` would first move it), with the clocks
        due then. Segment k of m is reached when k/m of the time from start to due
        has passed, to the minute; the last at the due time."""
        import math
        due_at: dict[datetime, list[str]] = {}
        for name, c in self._load().items():
            if c.get("advance_on", "time") != "time" or "starts_at" not in c or "due_at" not in c:
                continue
            cur, mx = int(c.get("current", 0)), int(c.get("max", 1))
            if cur >= mx:
                continue
            starts = datetime.strptime(c["starts_at"], STORED_FORMAT)
            due = datetime.strptime(c["due_at"], STORED_FORMAT)
            span = int((due - starts).total_seconds() // 60)
            moment = min(due, starts + timedelta(minutes=math.ceil((cur + 1) * span / mx)))
            due_at.setdefault(max(moment, after + timedelta(minutes=1)), []).append(name)
        if not due_at:
            return None
        first = min(due_at)
        return first, due_at[first]

    def update_time_clocks(self, now: datetime) -> dict[str, Any]:
        """Recompute every time clock from the game time.

        Filled segments are the share of the time between start and due that has
        passed, so a 4-segment clock due in 4 days fills one segment a day, and is
        full once the due time is reached. Clocks only ever fill up: setting the
        time back never empties one. `gm-time.sh` calls this after every change.
        Event clocks (advance_on != 'time') are untouched — the GM advances those
        by hand. Returns {name: clock} for the clocks that moved; each lists the
        on_clock consequences it fired under `fired` (not saved).
        """
        data = self._load()
        moved = {}
        changed = False
        for name, c in data.items():
            if c.get("advance_on", "time") != "time":
                continue
            if "starts_at" not in c or "due_at" not in c:
                self._schedule(c, now)
                changed = True
            cur, mx = int(c.get("current", 0)), int(c.get("max", 1))
            if cur >= mx:
                continue
            starts = datetime.strptime(c["starts_at"], STORED_FORMAT)
            due = datetime.strptime(c["due_at"], STORED_FORMAT)
            if now >= due:
                filled = mx
            else:
                span = int((due - starts).total_seconds() // 60)
                elapsed = int((now - starts).total_seconds() // 60)
                filled = mx * elapsed // span if span > 0 else 0
            if filled <= cur:
                continue
            c["current"] = filled
            moved[name] = (cur, c)
            changed = True
        if changed:
            self.json_ops.save_json(self.clocks_file, data)
        return {name: dict(c, fired=self._fire_on_clock(name, before, c))
                for name, (before, c) in moved.items()}

    def set_text(self, name: str, text: str) -> dict[str, Any]:
        """Reword what a clock is about; its short name, which triggers use,
        stays. An empty text removes it. Returns the clock; raises ValueError."""
        data = self._load()
        key = self.key(name, data)
        rest = {k: v for k, v in data[key].items() if k != "text"}
        data[key] = {"text": text.strip(), **rest} if str(text or "").strip() else rest
        self.json_ops.save_json(self.clocks_file, data)
        return data[key]

    def remove_clock(self, name: str) -> list[str] | None:
        """Remove a clock and what still waits on it: a consequence waiting only on
        this clock (a sign, its outcome) goes to the `removed` list of
        consequences.json, with the time, so its id is never given again; one that
        also waits on something else keeps its other triggers. What has fired stays.
        Returns the ids of the consequences removed, or None if there is no such
        clock."""
        data = self._load()
        name = self._find(data, name)
        if name is None:
            return None
        del data[name]
        self.json_ops.save_json(self.clocks_file, data)
        store = self.json_ops.load_json("consequences.json") or {}
        removed, kept, changed = [], [], False
        for c in store.get("active", []):
            mine = [t for t in c.get("triggers") or [] if clock_of(t)[0].lower() == name.lower()]
            if c.get("fired") or not mine:
                kept.append(c)
                continue
            rest = [t for t in c["triggers"] if t not in mine]
            changed = True
            if rest:
                kept.append(dict(c, triggers=rest))
            else:
                removed.append(dict(c, removed=self.json_ops.get_timestamp(),
                                    removed_with=f"clock {name}"))
        if changed:
            store["active"] = kept
            if removed:
                store["removed"] = (store.get("removed") or []) + removed
            self.json_ops.save_json("consequences.json", store)
        return [c.get("id") for c in removed]

    def show(self, raw: str) -> str:
        """One clock in full: how far it is, its plots, and what waits on each of its segments. Raises
        ValueError for one that isn't on record."""
        from consequence_manager import sentence, shown
        clocks = self.get_clocks()
        key = self.key(raw, clocks)
        clock, plots = clocks[key], clocks[key].get("plots") or []
        waits = waiting_on(self.json_ops.load_json("consequences.json"), {key: clock}).get(key, [])
        return "\n".join([self.render({key: clock}), *([f"  Plot: {', '.join(plots)}"] if plots else []),
                          *(f"  {'When full' if segment == clock.get('max') else f'At {segment}'} ({c['id']}): "
                            f"{sentence(shown(c))}" for segment, c in waits)])

    def get_clocks(self) -> dict[str, Any]:
        return self._load()

    @staticmethod
    def due_text(clock: dict[str, Any]) -> str:
        """', due <time and date>' for a time clock that has a due time, else ''."""
        if clock.get("advance_on", "time") != "time" or not clock.get("due_at"):
            return ""
        from time_manager import derive_date  # here: time_manager imports this module
        due = datetime.strptime(clock["due_at"], STORED_FORMAT)
        return f", due {due:%H:%M}, {derive_date(due)}"

    @staticmethod
    def by_urgency(clocks: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
        """(name, clock) pairs, most urgent first: full clocks (a beat is due),
        then time clocks by due time, soonest first, then event clocks (no due
        time), fullest first. Ties keep the order the clocks were made in."""
        def key(item):
            c = item[1]
            cur, mx = int(c.get("current", 0)), max(1, int(c.get("max", 1)))
            if cur >= mx:
                return (0, "", 0.0)
            if c.get("advance_on", "time") == "time" and c.get("due_at"):
                return (1, str(c["due_at"]), 0.0)
            return (2, "", -cur / mx)
        return sorted(clocks.items(), key=key)

    @staticmethod
    def render(clocks: dict[str, Any]) -> str:
        """Render clocks as filled/empty segment bars for the GM-visible context,
        most urgent first."""
        lines = []
        for name, c in ThreatClockManager.by_urgency(clocks):
            cur, mx = int(c.get("current", 0)), int(c.get("max", 1))
            bar = "●" * cur + "○" * max(0, mx - cur)
            flag = "  full" if cur >= mx else ""
            due = ThreatClockManager.due_text(c)
            about = f" — {c['text']}" if c.get("text") else ""
            lines.append(f"{name}: [{bar}] {cur}/{mx} (on {c.get('advance_on', 'time')}{due})"
                         f"{flag}{about}")
        return "\n".join(lines)


def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-clock.sh", "clocks: segments that fill, as time passes or by hand.", manager=ThreatClockManager,
        notes="A clock only counts. What it brings are consequences waiting on its segments "
              "(gm-consequence.sh add ... --trigger-type on_clock --match \"<clock>:<segment>\"): signs "
              "on the way, and its outcome on the last one.")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("list", run=_cmd_list, help="the clocks, the most urgent first; those that have played out as a number")
    p.add_argument("--all", action="store_true", help="those that have played out too")
    p = sub.add_parser("show", run=_cmd_show, help="one in full: how far it is, and what it brings on the way")
    p.add_argument("names", nargs="+", metavar="clock", help="which")
    p = sub.add_parser("add", run=_cmd_add, help="a new clock", description=(
        "A new clock. A time clock (the default) fills evenly as game time passes and is full when it "
        "is due (--due-in, --due; neither: one day per segment); an event clock (--on event) moves "
        "only by hand. --consequence is its outcome, fired the moment it fills. For an outcome that "
        "becomes a fact, leave it out and add the consequence with gm-consequence.sh add ... "
        "--trigger-type on_clock --match \"<name>\" --fact; a sign on the way with --match "
        "\"<name>:<segment>\"."))
    p.add_argument("name", help='a short key of one to four words ("Tracker", "Slow scrub"): '
                   "triggers and commands use it, so it never changes")
    p.add_argument("segments", type=int, help="how many steps until it is full")
    p.add_argument("--text", help="what the clock is about")
    p.add_argument("--on", default="time", choices=("time", "event"),
                   help="time: fills as game time passes (the default); event: moves by hand")
    p.add_argument("--consequence", metavar="text", help="its outcome: what happens in the world when it fills")
    p.add_argument("--plot", action="append", dest="plots", metavar="plot", default=[],
                   help="the plot it belongs to")
    due = p.add_mutually_exclusive_group()
    due.add_argument("--due-in", dest="due_in", metavar="duration", help="a time clock: due after this long (3d, 12h)")
    due.add_argument("--due", metavar="time", help='a time clock: due at "YYYY-MM-DD HH:MM"')
    p = sub.add_parser("advance", run=_cmd_advance, help="move an event clock by hand", description=(
        "Move an event clock by hand, when what it counts happens. A time clock fills only "
        "as time passes: move its due time instead (due)."))
    p.add_argument("name", help="the clock")
    p.add_argument("--ticks", type=int, metavar="N", default=1, help="how many segments (1)")
    p = sub.add_parser("due", run=_cmd_due, help="move a time clock's due time", description=(
        "Move a time clock's due time when the fiction speeds it up or slows it down. It is "
        "recomputed at once, and may fill and fire."))
    p.add_argument("name", help="the clock")
    when = p.add_mutually_exclusive_group(required=True)
    when.add_argument("--earlier", metavar="duration", help="due this much sooner (1d, 6h)")
    when.add_argument("--later", metavar="duration", help="due this much later")
    when.add_argument("--due-in", dest="due_in", metavar="duration", help="due this long from now")
    when.add_argument("--due", metavar="time", help='due at "YYYY-MM-DD HH:MM"')
    p = sub.add_parser("text", run=_cmd_text, help="reword what a clock is about; its name stays")
    p.add_argument("name", help="the clock")
    p.add_argument("text", help="what it is about")
    p = sub.add_parser("remove", run=_cmd_remove, help="remove a clock, and what waits only on it", description=(
        "Remove a clock, and with it what waits only on it (its signs, its outcome); a "
        "consequence that also waits on something else keeps its other triggers."))
    p.add_argument("name", help="the clock")
    return parser


def _line(m: ThreatClockManager, name: str) -> str:
    key = m.key(name)
    return m.render({key: m.get_clocks()[key]})


def _moved(m: ThreatClockManager, name: str, fired) -> None:
    """The clock as it stands now, and what it has brought."""
    from consequence_manager import print_fired
    print(_line(m, name))
    print_fired(fired)


def _cmd_list(m, args) -> None:
    clocks = m.get_clocks()
    over = set() if args.all else played_out(m.json_ops.load_json("consequences.json"), clocks)
    if shown := {name: clock for name, clock in clocks.items() if name not in over}:
        print(m.render(shown))
    elif not over:
        print("No clocks yet (gm-clock.sh add).")
    if over:
        print(f"+{len(over)} played out (gm-clock.sh list --all)")


def _cmd_show(m, args) -> int:
    from cli_output import show_each
    return show_each(args.names, m.show)


def _cmd_add(m, args) -> None:
    clock = m.add_clock(args.name, args.segments, advance_on=args.on, consequence=args.consequence,
                        plots=args.plots, text=args.text, **_due(args.due, args.due_in))
    due, outcome = m.due_text(clock), clock.get("outcome")         # computed: news to the GM
    print(f"[SUCCESS] Added clock {m.key(args.name)}" + (f" ({due[2:]})" if due else "")
          + (f", with its outcome {outcome}" if outcome else ""))
    if outcome:
        from recall_notes import event_lines
        for line in event_lines(m.campaign_dir, [f"consequence:{outcome}"]):
            print(line)


def _cmd_advance(m, args) -> None:
    _moved(m, args.name, m.advance(args.name, args.ticks)["fired"])


def _cmd_due(m, args) -> None:
    from time_manager import parse_duration
    shift = -parse_duration(args.earlier) if args.earlier else parse_duration(args.later) if args.later else None
    _moved(m, args.name, m.move_due(args.name, shift_minutes=shift, **_due(args.due, args.due_in))["fired"])


def _cmd_text(m, args) -> None:
    m.set_text(args.name, args.text)
    print(f"[SUCCESS] {_line(m, args.name)}")


def _cmd_remove(m, args) -> None:
    key = m.key(args.name)
    gone = m.remove_clock(key)
    print(f"[SUCCESS] Removed clock {key}" + (f", and what waited on it: {', '.join(gone)}" if gone else ""))
