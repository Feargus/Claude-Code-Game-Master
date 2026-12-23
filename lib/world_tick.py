"""
Off-screen developments (/gm world): the world keeps living when you look away.

The GM proposes a few small developments (a model call in /gm). This module
owns the deterministic machinery. Each development is something that HAPPENED,
recorded as a fact; it may also set something in motion: a consequence with a
real trigger, and/or a threat clock. A tick is all-or-nothing (an invalid part
undoes the whole tick), warns past an advisory cap (default 3), is logged, and
the last one can be rolled back. A development's form is the command's help
(`add_commands`).

The opening (opening.py) records its developments through `record` too.
"""

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import facts as fact_file
from consequence_manager import ConsequenceManager

CAP = 3               # more than so many developments in a tick get a note: a few, small ones
FIELDS = ("fact", "holders", "about", "at", "truth", "version_of", "plot", "clock", "consequence")


class WorldTickError(ValueError):
    """A development is malformed; nothing from the tick was kept."""


class WorldTick:
    def __init__(self, world_state_dir: str = None):
        self.world_state_dir = world_state_dir
        self.cm = ConsequenceManager(world_state_dir)
        self.json_ops = self.cm.json_ops
        self.log_file = "world-tick-log.json"
        self.last_overflow: list[dict[str, Any]] = []

    # ---------- validation ----------

    @staticmethod
    def _check(d: Any, i: int) -> None:
        """Refuse a malformed development before anything is written."""
        where = f"development {i + 1}"
        if not isinstance(d, dict):
            raise WorldTickError(f"{where} must be a JSON object")
        if not str(d.get("fact") or "").strip():
            raise WorldTickError(f"{where} needs a \"fact\": what happened off-screen")
        if "plots" in d:
            raise WorldTickError(f"{where}: the field is \"plot\" (one name, or a list), "
                                 f"as on the command line (--plot).")
        if extra := set(d) - set(FIELDS):
            raise WorldTickError(f"{where}: unknown field(s) {', '.join(sorted(extra))} (it has "
                                 f"{', '.join(FIELDS)})")
        con = d.get("consequence")
        if con is not None:
            if not isinstance(con, dict) or not str(con.get("text", "")).strip():
                raise WorldTickError(f"{where}: \"consequence\" needs a \"text\"")
            if not con.get("triggers"):
                raise WorldTickError(
                    f"{where}: \"consequence\" needs \"triggers\", e.g. "
                    f"[{{\"type\": \"on_location\", \"match\": \"...\"}}]. For a time "
                    f"limit, use a \"clock\" instead.")
        clock = d.get("clock")
        if clock is not None:
            if not isinstance(clock, dict) or not str(clock.get("name", "")).strip():
                raise WorldTickError(f"{where}: \"clock\" needs a \"name\"")
            from threat_clocks import check_name
            try:
                check_name(clock["name"])
            except ValueError as error:
                raise WorldTickError(f"{where}: clock: {error} In a development: "
                                     f"{{\"name\": \"<short name>\", \"text\": \"...\"}}.") from error
            try:
                if int(clock.get("segments", 0)) < 1:
                    raise ValueError
            except (TypeError, ValueError):
                raise WorldTickError(f"{where}: \"clock\" needs \"segments\" of 1 or more") from None

    # ---------- apply / undo ----------

    def _undo(self, facts: list[str], consequences: list[str], clocks: list[str]) -> bool:
        """Remove what a tick wrote. Returns False if a write failed."""
        from note_manager import NoteManager
        from threat_clocks import ThreatClockManager
        if facts:
            NoteManager(self.world_state_dir or "world-state").remove_facts(facts)
        if consequences:
            ids = set(consequences)
            data = self.json_ops.load_json("consequences.json") or {}
            data["active"] = [c for c in data.get("active", []) if c.get("id") not in ids]
            if not self.json_ops.save_json("consequences.json", data):
                return False
        if clocks:
            tcm = ThreatClockManager(self.world_state_dir)
            for name in clocks:
                tcm.remove_clock(name)
        return True

    def apply(self, developments: list[dict[str, Any]], cap: int = CAP) -> list[dict[str, Any]]:
        """Record every development.

        Returns one entry per development: {"text", "fact", and "consequence" /
        "clock" when it set one up}. Raises WorldTickError and keeps nothing if
        any part is malformed or refused. `cap` is advisory: all apply, and
        anything past it is kept in `last_overflow` (the CLI names it).
        """
        self.last_overflow = []
        if not developments:
            return []
        applied, written = self.record(developments)

        if len(applied) > cap:
            self.last_overflow = applied[cap:]

        log = self.json_ops.load_json(self.log_file) or {"ticks": []}
        log["ticks"].append({
            "facts": written["facts"],
            "added": written["consequences"],
            "clocks": written["clocks"],
            "at": self.json_ops.get_timestamp(),
            "developments": [a["text"] for a in applied],
        })
        if not self.json_ops.save_json(self.log_file, log):
            # Without the log entry the tick could not be rolled back: undo it now.
            self._undo(written["facts"], written["consequences"], written["clocks"])
            return []
        return applied

    def record(self, developments: list[dict[str, Any]]):
        """Validate and write developments, without the tick's cap and log.

        Returns (applied, written): one entry per development as `apply`
        describes, and {"facts", "consequences", "clocks"} written. Raises
        WorldTickError and keeps nothing if any part is malformed or refused.
        """
        from note_manager import NoteManager

        for i, d in enumerate(developments):
            self._check(d, i)

        notes = NoteManager(self.world_state_dir or "world-state")
        def as_list(value):
            return [value] if isinstance(value, str) else list(value or [])

        for i, d in enumerate(developments):
            _, _, errors = notes._about("", as_list(d.get("about")))
            if errors:
                raise WorldTickError(f"development {i + 1}: about: {'; '.join(errors)}")
            _, errors = notes._holders(as_list(d.get("holders")))
            if errors:
                raise WorldTickError(f"development {i + 1}: holders: {'; '.join(errors)}")
            _, errors = notes._where(d.get("at"), auto=False)
            if errors:
                raise WorldTickError(f"development {i + 1}: {'; '.join(errors)}")
            _, _, _, errors = notes._check_version(
                fact_file.load(notes.json_ops), d.get("truth"), d.get("version_of"))
            if errors:
                raise WorldTickError(f"development {i + 1}: {' '.join(errors)}")
        written = {"facts": [], "consequences": [], "clocks": []}
        applied = []
        clock_names = {}
        try:
            # Two passes: every clock first, so a consequence can wait on a clock
            # that comes later in the list (the GM writes them in any order).
            for i, d in enumerate(developments):
                if d.get("clock"):
                    clock_names[i] = self._add_clock(i, d["clock"], as_list(d.get("plot")))
                    written["clocks"].append(clock_names[i])
            for i, d in enumerate(developments):
                text = str(d["fact"]).strip()
                plots = as_list(d.get("plot"))
                fid = notes.add_fact(text, check=False, about=as_list(d.get("about")),
                                     plots=plots,
                                     holders=as_list(d.get("holders")),
                                     truth=d.get("truth"), version_of=d.get("version_of"),
                                     at=d.get("at"), auto_at=False, first_line=False)
                if not fid:
                    raise WorldTickError(f"development {i + 1}: the fact could not be saved")
                written["facts"].append(fid)
                entry = {"text": text, "fact": fid}

                con = d.get("consequence")
                if con:
                    cid = self.cm.add_consequence(con["text"], triggers=con["triggers"],
                                                  plots=plots)
                    if not cid:
                        raise WorldTickError(f"development {i + 1}: the consequence was "
                                             f"refused (see the error above)")
                    written["consequences"].append(cid)
                    entry["consequence"] = cid

                if d.get("clock"):
                    entry["clock"] = clock_names[i]
                applied.append(entry)
        except WorldTickError:
            self._undo(written["facts"], written["consequences"], written["clocks"])
            raise
        return applied, written

    def _add_clock(self, i: int, clock: dict[str, Any], plots: list[str]) -> str:
        """Make development i's clock. Returns its name; raises WorldTickError."""
        from threat_clocks import ThreatClockManager
        from time_manager import TimeError, parse_duration, parse_time
        name = " ".join(clock["name"].split())
        try:
            ThreatClockManager(self.world_state_dir).add_clock(
                name, int(clock["segments"]),
                advance_on=clock.get("on", "time"),
                consequence=clock.get("consequence"),
                plots=plots, text=clock.get("text"),
                due_at=parse_time(clock["due"]) if clock.get("due") else None,
                due_in_minutes=(parse_duration(clock["due_in"]) if clock.get("due_in") else None))
        except (TimeError, ValueError) as error:
            raise WorldTickError(f"development {i + 1}: clock: {error}") from error
        return name

    def check(self, applied: list[dict[str, Any]]) -> list[str]:
        """Semantic recall on the tick's facts, printed: the consequences they may
        trigger (not the ones this tick just created), plots, people; and on its new
        consequences and clocks: the same event waiting already (check_events)."""
        from note_manager import NoteManager
        from recall_notes import event_lines
        own = {a.get("consequence") for a in applied}
        notes = NoteManager(self.world_state_dir or "world-state")
        lines = notes.check([a["fact"] for a in applied], skip=own)
        from threat_clocks import outcomes
        clocks = notes.json_ops.load_json("threat-clocks.json") or {}
        full_at = outcomes(notes.json_ops.load_json("consequences.json") or {}, clocks)
        made = ([f"consequence:{a['consequence']}" for a in applied if a.get("consequence")]
                + [f"consequence:{c['id']}" for a in applied if a.get("clock")
                   for c in full_at.get(a["clock"], [])])
        events = event_lines(notes.campaign_dir, made)
        for line in events:
            print(line)
        return lines + events

    def rollback_last(self) -> bool:
        """Undo the most recent world tick: its facts, consequences and clocks."""
        log = self.json_ops.load_json(self.log_file) or {"ticks": []}
        if not log["ticks"]:
            return False
        last = log["ticks"][-1]
        # Only pop the log entry if the removal persisted, so a failed write
        # never leaves the log and state inconsistent.
        if not self._undo(last.get("facts", []), last.get("added", []), last.get("clocks", [])):
            return False
        log["ticks"].pop()
        self.json_ops.save_json(self.log_file, log)
        return True

    def history(self) -> list[dict[str, Any]]:
        return (self.json_ops.load_json(self.log_file) or {}).get("ticks", [])


def add_commands(sub) -> None:
    from cli_output import JSON_AFTER
    p = sub.add_parser(
        "world-tick", help="record what has happened off-screen, each as a fact", description=(
            "Record what has happened off-screen (/gm world): a list of developments, each a fact, and "
            "what it sets in motion. If any part is refused, nothing of the tick is kept."),
        notes="""gm-session.sh world-tick <<'EOF'
[{"fact": "Meridian has posted foreclosure notices across Level 40.", "holders": ["street"]},
 {"fact": "Dekker has hired a tracker who hunts the grey sleeve.", "holders": ["npc:Dekker"],
  "plot": "Vey Inheritance",
  "clock": {"name": "Tracker", "text": "The tracker closes in", "segments": 3, "due_in": "3d",
            "consequence": "The tracker finds Fearghas"}},
 {"fact": "...",
  "consequence": {"text": "<what happens>",
                  "triggers": [{"type": "on_location", "match": "Old Iron's Yard"}]}}]
EOF
  fact         what has happened, in a sentence or two
  holders      who knows it, first whoever did it or saw it (npc:<name>, faction:<name>, street, public, player); left out: nobody yet
  about        who or what it concerns, besides the names in it
  at           where it happened; left out: nowhere in particular
  truth        "partial" or "wrong", with "version_of": "<fact id>": a cover story, a planted lie
  plot         the plot it belongs to, with its clock and its consequence; several: a list
  clock        a time limit: name (one to three words), text (what it is about), segments, and due_in ("3d") or due ("YYYY-MM-DD HH:MM"), or "on": "event" for one that moves by hand; consequence: what happens when it is full
  consequence  what waits to happen: text, and triggers, each a type and its match as in gm-consequence.sh add --help
All are optional but fact.""")
    p.add_argument("developments", nargs="?", metavar="JSON", help=JSON_AFTER)
    p.set_defaults(run=tick)
    p = sub.add_parser("world-tick-rollback", help="undo the newest world tick: its facts, clocks and consequences")
    p.set_defaults(run=rollback)
    p = sub.add_parser("world-tick-log", help="every world tick so far, and what it made")
    p.set_defaults(run=log)


def tick(args) -> int:
    import contextlib
    import io

    from cli_output import emit_error, json_input
    wt = WorldTick()
    report = io.StringIO()                    # each fact's lines, after the first line
    try:
        given = json_input(args.developments, "the developments")
        if not isinstance(given, list):
            return emit_error("The developments are a JSON list: gm-session.sh world-tick --help.")
        with contextlib.redirect_stdout(report):
            applied = wt.apply(given)
    except WorldTickError as error:
        return emit_error(f"{str(error).rstrip('.')}. Nothing from this tick was kept.")
    except ValueError as error:                                  # no valid JSON
        return emit_error(error)
    made = ["".join([a["fact"]] + [f" and {k} {a[k]}" for k in ("consequence", "clock") if a.get(k)])
            for a in applied]
    print(f"[SUCCESS] Applied {'; '.join(made)}" if made else "[SUCCESS] Nothing to apply")
    if wt.last_overflow:
        print(f"[NOTE] More than the cap of {CAP}: {', '.join(a['fact'] for a in wt.last_overflow)} too")
    print(report.getvalue(), end="")
    wt.check(applied)
    return 0


def rollback(_args) -> int:
    if WorldTick().rollback_last():
        print("[SUCCESS] Rolled back the last world tick")
        return 0
    from cli_output import emit_error
    return emit_error("There is no world tick to roll back.")


def log(_args) -> int:
    ticks = WorldTick().history()
    for t in ticks:
        made = [*t.get("facts", []), *t.get("added", []), *(f"clock {name}" for name in t.get("clocks", []))]
        print("\n".join([f"{t.get('at', '?')}: {', '.join(made)}",
                         *(f"  {text}" for text in t.get("developments", []))]))
    if not ticks:
        print("No world tick yet.")
    return 0
