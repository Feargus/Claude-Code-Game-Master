"""Plots: someone's goal with progress, or the problem the story turns on.

plots.json, keyed by a short name that is the plot's id (`plot:<key>`), like a
clock's. A plot holds:

    goal          what it is after, one line: the owner's aim, or for a plot nobody
                  owns, what solving its problem means
    owner         whose goal it is (player, npc:<key>, faction:<id>); may be empty
    kind          one of PLOT_KINDS (main, antagonist, side, background)
    status        open, completed or failed
    stands        where it stands now, one line, replaced by each update
    stands_at     the game time of that update
    involves      ids of the people, places and factions it involves (npc:, location:, faction:)
    because       the antagonist's plot only: the id of the fact they hold it for (antagonist.py)
    follows       the plot this one replaces, if any (goals get replaced)
    outcome       what came of it, written when it ends
    game_time, created   when it began, in the game and in real time

Its history is its facts: facts, consequences, clocks and glossary entries
point at their plots (`plots`, a list of keys). People and places don't: the
plot lists who and what it involves.

Open plots are sorted most pressing first (plot_order); the brief, `list` and
the cards use the same order.
"""

from datetime import datetime
from typing import Any

import facts as fact_file
from entity_manager import EntityManager, npcs_present
from game_time import STORED_FORMAT, stored_time
from validators import SHORT, short_name

PLOTS = "plots.json"
OWNERS = ("player", "npc", "faction")              # whose goal a plot can be
INVOLVED = ("npc", "location", "faction")          # who and what it can involve
# The kinds of plot, in the order the brief and gm-plot.sh list sort them (the
# last tie-breaker). Add a kind here, where it belongs; nowhere else lists them.
PLOT_KINDS = {
    "main": "the character's own trouble, which carries the campaign (never more than one)",
    "antagonist": "the one person who works against the character on their own account "
                  "(never more than one; needs --because)",
    "side": "a small story of its own, done in an evening or two",
    "background": "a faction's or the world's own business, going on beside the character",
}
PLOT_KIND_ORDER = {kind: i for i, kind in enumerate(PLOT_KINDS)}
PLOT_STATUSES = ("open", "completed", "failed")


class PlotError(ValueError):
    """A plot change that can't be made. The message says how to fix it."""


def check_key(raw) -> str:
    """A new plot's short name, tidied, or PlotError."""
    key = short_name(raw)
    if not key:
        raise PlotError(f"A plot's name is {SHORT} (\"Eleventh Question\"): facts, clocks and consequences "
                        f"point at it, so it has to stay the same. What the plot is after goes into --goal. "
                        f"Got '{raw}'.")
    return key


def find_plot(plots: dict[str, Any], raw) -> str:
    """The key of the plot `raw` names (case ignored, with or without "plot:"), or ''."""
    wanted = " ".join(str(raw or "").split())
    if wanted.lower().startswith("plot:"):
        wanted = wanted[5:].strip()
    return next((k for k in plots if k.lower() == wanted.lower()), "") if wanted else ""


def owner_name(json_ops, owner: str) -> str:
    """How an owner is named: the character's name, an NPC's key, a faction's name."""
    import world_rules
    return world_rules.holder_name(json_ops, owner)


def plot_name(json_ops, key: str, plot: dict[str, Any], status: bool = False) -> str:
    """A plot as the lists name it: "The Sold Contract (main, Cantor Aurel Strake)",
    with its status too when asked ("…, open)")."""
    parts = [plot.get("kind", "?")]
    if plot.get("owner"):
        parts.append(owner_name(json_ops, plot["owner"]))
    if status:
        parts.append(plot.get("status", "open"))
    return f"{key} ({', '.join(parts)})"


def resolve_plots(json_ops, raws) -> tuple[list[str], list[str]]:
    """(plot keys, errors) for names given on a command line; duplicates collapse."""
    import difflib
    plots = json_ops.load_json(PLOTS) or {}
    keys, errors = [], []
    for raw in raws or []:
        key = find_plot(plots, raw)
        if not key:
            close = difflib.get_close_matches(str(raw).lower(), [k.lower() for k in plots],
                                              n=3, cutoff=0.6)
            hint = (f"; did you mean: {', '.join(k for k in plots if k.lower() in close)}?"
                    if close else f". Plots: {', '.join(plots) or 'none yet'}.")
            errors.append(f"No plot '{raw}'{hint}")
        elif key not in keys:
            keys.append(key)
    return keys, errors


def _when(stamp: str) -> datetime | None:
    try:
        return datetime.strptime(str(stamp), STORED_FORMAT) if stamp else None
    except ValueError:
        return None


def goal_check(key: str, plot: dict[str, Any]) -> str:
    """After `stands`: the goal beside where the plot now stands, so a goal reached
    or lost ends the plot."""
    return (f"[CHECK] Its goal: {plot.get('goal', '').rstrip('.')}. If it is reached or lost: bash tools/gm-plot.sh "
            f"complete|fail \"{key}\" \"<what came of it>\"")


def main_plot(plots: dict[str, Any], ended: bool = False) -> str:
    """The open main plot, or ''; with `ended`, the last one that is over."""
    keys = [k for k, p in plots.items() if p.get("kind") == "main" and ((p.get("status") or "open") != "open") == ended]
    return max(keys, key=lambda k: str(plots[k].get("ended_at") or ""), default="")


def without_main(json_ops) -> list[str]:
    """What the brief says as long as the character has no main plot, once the story has begun."""
    from begin import begun
    from time_manager import derive_date
    plots = json_ops.load_json(PLOTS) or {}
    if main_plot(plots) or not begun(json_ops):
        return []
    last = main_plot(plots, ended=True)
    when = _when(plots.get(last, {}).get("ended_at", ""))
    return [f"[DO] The character has no main plot{f' since {derive_date(when)}' if when else ''}"
            + (f" ({last}, {plots[last]['status']})" if last else "")
            + ". A quiet time is good; when it is over, make the next one: load the skill `gm-plots`."]


ENDED = ("[DO] That was the main plot. Its end gets a scene of its own, and then some quiet; the skill `gm-plots` says "
         "how, and how the next one comes about.")

ACHIEVEMENT = ("[CHECK] If the character brought this about, it is an achievement: bash tools/"
               "gm-player.sh award --size large --reason \"<what>\"")


def loose_ends(waiting: list[str]) -> list[str]:
    """After a plot's end: what still waits in it (`waiting`, its lines), with what to do
    about each; [] when nothing does."""
    return ["[CHECK] Still waiting in it: does each still come, now that the plot has ended? If so, leave it.",
            *waiting,
            "  If it comes another way: bash tools/gm-consequence.sh edit <id> \"<what happens>\"",
            "  If nothing brings it about any more, or it has played out: bash tools/gm-consequence.sh "
            "resolve <id>, or the whole clock: bash tools/gm-clock.sh remove \"<clock>\""] if waiting else []


def _fired_last(json_ops) -> dict[str, str]:
    """{plot: when the newest of its consequences fired that isn't resolved}."""
    fired: dict[str, str] = {}
    for c in (json_ops.load_json("consequences.json") or {}).get("active", []):
        for key in (c.get("plots") or []) if c.get("fired") else []:
            fired[key] = max(fired.get(key, ""), str(c["fired"].get("at", "")))
    return fired


def _due_next(json_ops) -> dict[str, tuple]:
    """{plot: the rank of its most pressing clock}: a time clock by its due time, then an event clock,
    the fullest first."""
    due: dict[str, tuple] = {}
    for clock in (json_ops.load_json("threat-clocks.json") or {}).values():
        now, full = int(clock.get("current", 0)), int(clock.get("max", 1))
        timed = clock.get("advance_on", "time") == "time" and clock.get("due_at")
        rank = (0, str(clock["due_at"]), 0.0) if timed else (1, "", -now / max(1, full))
        for key in (clock.get("plots") or []) if now < full else []:
            due[key] = min(due.get(key, NO_CLOCK), rank)
    return due


NO_CLOCK = (2, "", 0.0)


def _newest_fact(json_ops) -> dict[str, str]:
    """{plot: the game time of its newest fact}."""
    newest: dict[str, str] = {}
    for f in fact_file.load(json_ops):
        for key in f.get("plots") or []:
            newest[key] = max(newest.get(key, ""), str(f.get("game_time") or ""))
    return newest


def plot_order(json_ops, plots: dict[str, Any] | None = None) -> list[str]:
    """The open plots' keys, most pressing first:

    1. a consequence linked to it has fired and is not resolved (newest firing first);
    2. it involves the current place or someone in the scene;
    3. the soonest due time of a time clock linked to it; then event clocks, fullest first;
    4. the game time of its newest linked fact or update (newer first);
    5. its kind (PLOT_KINDS order).
    """
    plots = plots if plots is not None else (json_ops.load_json(PLOTS) or {})
    overview = json_ops.load_json("campaign-overview.json") or {}
    pos = overview.get("player_position") or {}
    here = pos.get("current_location", "") if isinstance(pos, dict) else ""
    npcs = json_ops.load_json("npcs.json") or {}
    scene = {f"npc:{n}" for n in npcs_present(npcs, here, overview.get("scene"))}
    scene.add(f"location:{here}")
    import sites
    scene.add(f"location:{sites.site_of(here)}")          # the site it is in

    fired, due, newest = _fired_last(json_ops), _due_next(json_ops), _newest_fact(json_ops)

    def rank(key):
        p = plots[key]
        moved = max(newest.get(key, ""), str(p.get("stands_at") or ""))
        return (0 if key in fired else 1, _negate(fired.get(key, "")),
                0 if scene & set(p.get("involves") or []) else 1,
                due.get(key, NO_CLOCK), _negate(moved),
                PLOT_KIND_ORDER.get(p.get("kind"), len(PLOT_KIND_ORDER)))

    open_keys = [k for k, p in plots.items()
                 if isinstance(p, dict) and (p.get("status") or "open") == "open"]
    return sorted(open_keys, key=rank)


def _negate(text: str) -> tuple:
    """A sort key that puts later texts (times) first."""
    return tuple(-ord(ch) for ch in text) + (0,)


class PlotManager(EntityManager):
    """The active campaign's plots."""

    def __init__(self, world_state_dir: str | None = None):
        super().__init__(world_state_dir)
        self.plots_file = PLOTS

    # ---------- helpers ----------

    def plots(self) -> dict[str, Any]:
        data = self.json_ops.load_json(self.plots_file) or {}
        return data if isinstance(data, dict) else {}

    def _save(self, plots: dict[str, Any]) -> None:
        self.json_ops.save_json(self.plots_file, plots)

    def key(self, raw) -> str:
        """The key of an existing plot, or PlotError with close matches."""
        keys, errors = resolve_plots(self.json_ops, [raw])
        if errors:
            raise PlotError(errors[0])
        return keys[0]

    def _ids(self, raws, kinds=("player", "npc", "location")) -> list[str]:
        from world_ids import WorldIds
        ids = WorldIds(self.json_ops)
        out, errors = [], []
        for raw in raws or []:
            cid, error = ids.resolve_as(raw, kinds)
            if error:
                errors.append(error)
            elif cid not in out:
                out.append(cid)
        if errors:
            raise PlotError(" ".join(errors))
        return out

    def _close(self, key: str) -> list[str]:
        """Existing plots whose key is close to `key` (as world_ids.close_names)."""
        import difflib
        words = set(key.lower().split())
        close = []
        for other in self.plots():
            theirs = set(other.lower().split())
            if words <= theirs or theirs <= words or \
                    difflib.SequenceMatcher(None, key.lower(), other.lower()).ratio() >= 0.8:
                close.append(other)
        return close

    def new_key(self, raw_key: str, another: bool = False) -> str:
        """A name for a new plot that no other one has, nor a close one unless `another`."""
        key = check_key(raw_key)
        if taken := find_plot(self.plots(), key):
            raise PlotError(f"There is a plot '{taken}' already.")
        close = [] if another else self._close(key)
        if close:
            raise PlotError(f"'{key}' is close to the plot {', '.join(close)}: one plot under "
                            f"two names splits its story. If it really is another plot, add --another.")
        return key

    def _reason(self, kind: str, owner: str, because: str) -> dict[str, str]:
        """{"because": fact id} for the antagonist's plot, checked (antagonist.py); {} for others."""
        if kind != "antagonist":
            if because:
                raise PlotError("--because is the antagonist's reason: --kind antagonist.")
            return {}
        import antagonist
        try:
            return {"because": antagonist.check(self.json_ops, owner, because)}
        except ValueError as error:
            raise PlotError(str(error)) from None

    def _involved(self, names) -> list[str]:
        """The ids of whom and what a plot involves. The character may be named too, and isn't kept:
        the story is about them anyway."""
        return [cid for cid in self._ids(names, ("player", *INVOLVED)) if cid != "player"]

    # ---------- making and changing ----------

    def add(self, raw_key: str, goal: str, owner: str = "",
            kind: str = "side", involves=(), follows: str = "", stands: str = "",
            another: bool = False, because: str = "") -> str:
        """A new plot. Returns its key; raises PlotError. A main plot follows the last one."""
        key, plots = self.new_key(raw_key, another), self.plots()
        if kind not in PLOT_KINDS:
            raise PlotError(f"A plot's kind is one of {', '.join(PLOT_KINDS)}, not '{kind}'.")
        if kind == "main" and (now := main_plot(plots)):
            raise PlotError(f"'{now}' is the main plot, and there is never more than one. This one is a side plot, or "
                            f"the next main plot once that one has ended (gm-plot.sh complete|fail).")
        if not str(goal or "").strip():
            raise PlotError("Say what the plot is after, in a line: --goal \"...\" (the "
                            "owner's aim, or what solving its problem means).")
        row = {"goal": " ".join(str(goal).split()), "kind": kind,
               "status": "open", "involves": self._involved(involves)}
        if owner:
            row["owner"] = self._ids([owner], OWNERS)[0]
        row.update(self._reason(kind, row.get("owner", ""), because))
        if follows := follows or (main_plot(plots, ended=True) if kind == "main" else ""):
            row["follows"] = self.key(follows)
        now = stored_time(self.json_ops)
        if str(stands or "").strip():
            row["stands"] = " ".join(stands.split())
            if now:
                row["stands_at"] = now
        if now:
            row["game_time"] = now
        row["created"] = self.get_timestamp()
        plots[key] = row
        self._save(plots)
        if row.get("because"):
            from note_manager import NoteManager
            NoteManager(self.base_dir).set_plots(row["because"], add=[key])
        return key

    def set_stands(self, raw_key: str, stands: str) -> tuple[str, str]:
        """Where the plot stands now. Returns (key, what it said before)."""
        key = self.key(raw_key)
        if not str(stands or "").strip():
            raise PlotError("Say where the plot stands now, in a line.")
        plots = self.plots()
        if plots[key].get("status", "open") != "open":
            raise PlotError(f"'{key}' is {plots[key]['status']}; it has its outcome.")
        before = plots[key].get("stands", "")
        plots[key]["stands"] = " ".join(stands.split())
        now = stored_time(self.json_ops)
        if now:
            plots[key]["stands_at"] = now
        self._save(plots)
        return key, before

    def involve(self, raw_key: str, add=(), remove=()) -> list[str]:
        """Add people, places and factions to what a plot involves, or remove them."""
        key = self.key(raw_key)
        plots = self.plots()
        have = list(plots[key].get("involves") or [])
        gone = self._ids(remove, INVOLVED) if remove else []
        missing = [g for g in gone if g not in have]
        if missing:
            raise PlotError(f"'{key}' doesn't involve {', '.join(missing)}.")
        have = [i for i in have if i not in gone]
        have += [i for i in self._involved(add) if i not in have]
        plots[key]["involves"] = have
        self._save(plots)
        return have

    def set_goal(self, raw_key: str, goal: str) -> tuple[str, str]:
        """Reword what a plot is after. Returns (key, what it said before)."""
        key = self.key(raw_key)
        if not str(goal or "").strip():
            raise PlotError("Say what the plot is after, in a line.")
        plots = self.plots()
        before = plots[key].get("goal", "")
        plots[key]["goal"] = " ".join(goal.split())
        self._save(plots)
        return key, before

    def end(self, raw_key: str, status: str, outcome: str) -> str:
        """Complete or fail a plot with its outcome."""
        if status not in ("completed", "failed"):
            raise PlotError(f"A plot ends completed or failed, not '{status}'.")
        key = self.key(raw_key)
        if not str(outcome or "").strip():
            raise PlotError("Say what came of it: the outcome is what stays of the plot.")
        plots = self.plots()
        if plots[key].get("status", "open") != "open":
            raise PlotError(f"'{key}' is {plots[key]['status']} already.")
        plots[key].update(status=status, outcome=" ".join(outcome.split()))
        now = stored_time(self.json_ops)
        if now:
            plots[key]["ended_at"] = now
        self._save(plots)
        return key

    # ---------- showing ----------

    def line(self, key: str) -> str:
        """One plot on one line: kind, key, where it stands (or what it is after)."""
        p = self.plots()[key]
        text = p.get("stands") or p.get("goal", "")
        return f"{plot_name(self.json_ops, key, p)}: {text}"

    def _clocks(self, key: str) -> dict[str, Any]:
        return {n: c for n, c in (self.json_ops.load_json("threat-clocks.json") or {}).items()
                if key in (c.get("plots") or [])}

    def waiting(self, key: str) -> list[str]:
        """What still waits in a plot, in lines: its clocks with what they bring on their
        segments, the other consequences with what each waits for, and those that fired and
        aren't resolved. The plot check goes through them."""
        from consequence_manager import sentence, then_line, when_words
        from threat_clocks import clock_lines, clock_of
        store, clocks = self.json_ops.load_json("consequences.json") or {}, self._clocks(key)
        lines, under = clock_lines(clocks, store, signs=True), {name.lower() for name in clocks}
        for c in store.get("active", []):
            if key not in (c.get("plots") or []):
                continue
            if c.get("fired"):
                lines.append(f"  {c['id']} fired and isn't resolved: {sentence(c['consequence'])}")
            elif any(clock_of(t)[0].lower() not in under for t in c["triggers"]):
                lines += [f"  {c['id']} waits for: {when_words(c, self.json_ops)}",
                          f"{then_line(c)} The agent plot-weaver keeps it up: leave it." if c.get("sealed") else then_line(c)]
        return lines

    def show(self, raw_key: str) -> str:
        """The plot in full, with what waits in it and its facts."""
        from note_manager import fact_line
        key = self.key(raw_key)
        p = self.plots()[key]
        lines = [f"=== {plot_name(self.json_ops, key, p, status=True)} ===",
                 f"goal: {p.get('goal', '')}"]
        for field in ("stands", "involves", "because", "follows", "outcome"):
            if value := p.get(field):
                lines.append(f"{field}: {', '.join(value) if isinstance(value, list) else value}")
        if waiting := self.waiting(key):
            lines += ["still waiting:", *waiting]
        from threat_clocks import played_out
        if over := played_out(self.json_ops.load_json("consequences.json"), self._clocks(key)):
            lines.append(f"+{len(over)} clock{'s' if len(over) > 1 else ''} played out")
        facts = [f for f in fact_file.newest_first(fact_file.load(self.json_ops))
                 if key in (f.get("plots") or [])]
        if facts:
            lines.append("facts, newest first:")
            lines += [f"  {fact_line(f)}" for f in facts[:10]]
            if len(facts) > 10:
                lines.append(f"  +{len(facts) - 10} more (gm-note.sh find --plot \"{key}\")")
        return "\n".join(lines)


def _suggest_facts(key: str) -> None:
    """After gm-plot.sh add: the recorded facts that look part of the new plot."""
    from note_manager import NoteManager, fact_text
    from recall import suggest_for_plot
    for f in suggest_for_plot(NoteManager(), key):
        print(f"[CHECK] {f['id']} may be part of it: {fact_text(f)}"
              + (f" (in {', '.join(f['plots'])})" if f.get("plots") else ""))
        print(f'  If it is: bash tools/gm-note.sh plot {f["id"]} --add "{key}"')


PLAN_HELP = """gm-plot.sh plan <<'EOF'
{
  "name": "<one to four words>", "kind": "main|side",
  "goal": "<what it is after, a line>", "stands": "<where it stands now, the problem that won't wait>",
  "owner": "<whose goal it is: an NPC, a faction or player>", "involves": ["<who or where>"],
  "behind": [{"fact": "<what is really behind it>", "holders": ["<who knows it>"]}],
  "branches": [{"if": "<what would have to happen>", "then": "<what comes of it>"}],
  "due_in": "3d", "steps": 4, "then": "<what happens when nobody stops it>",
  "signs": [{"after": <steps done by then>, "fact": "<what somebody notices>", "truth": "partial|wrong", "holders": "street"}],
  "way_in": {"triggers": [{"type": "on_npc", "match": "<who>"}], "shows": "<what the character comes upon>"}
}
EOF
A main plot needs all but "owner", "involves" and "way_in"; a side plot only its name and its goal.
"behind": facts as gm-note.sh beat takes them; "holders" is [] while nobody knows it yet.
"due_in": when it comes to a head if nobody interferes, or "due": "YYYY-MM-DD HH:MM"; "steps" alone: a
clock that you move by hand.
"signs", "truth": left out when it is so; "holders" left out is the street.
"way_in": any triggers that a consequence can wait for, or a piece of the news, which comes next:
{"on": "<channel>", "text": "<a line or two>"}."""


WEAVE_HELP = """gm-plot.sh weave <<'EOF'
{
  "crossings": [
    {"between": ["<plot>", "<plot>"],
     "triggers": [{"type": "<what it waits for>", "match": "<which>"}],
     "shows": "<what there is to see, hear or hold>", "happens": "<what is behind it>",
     "holders": ["<who knows what is behind it>"],
     "noticed": [{"fact": "<what others get of it>", "holders": "street", "truth": "partial|wrong"}]}
  ],
  "drop": ["<id of an earlier one that no longer fits>"]
}
EOF
"triggers": any that a consequence can wait for (gm-consequence.sh add --help). "noticed" and "drop"
may be left out; an empty list of crossings says that nothing crosses."""


def build_parser():
    from cli_output import JSON_AFTER, Parser
    parser = Parser(
        "gm-plot.sh", "plots: someone's goal, or the problem the story turns on.", manager=PlotManager,
        notes="Facts, clocks, consequences and glossary terms join a plot with --plot \"<plot>\".\n"
              "Kinds:\n" + "\n".join(f"  {kind}: {what}" for kind, what in PLOT_KINDS.items()))
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("add", run=_cmd_add, help="a new plot",
                       notes="Kinds:\n" + "\n".join(f"  {k}: {v}" for k, v in PLOT_KINDS.items()))
    p.add_argument("key", metavar="plot", help='its name, one to four words that never change '
                                               '("Eleventh Question")')
    p.add_argument("--goal", metavar="text", required=True,
                   help="what it is after, one line: the owner's aim, or what solving it means")
    p.add_argument("--owner", metavar="who", default="", help="whose goal it is: player, an NPC or a faction")
    p.add_argument("--kind", default="side", choices=list(PLOT_KINDS), help="what kind of plot (side)")
    p.add_argument("--involves", action="append", metavar="who or where", default=[],
                   help="a person, place or faction it involves")
    p.add_argument("--stands", metavar="text", default="", help="where it stands at the start")
    p.add_argument("--follows", metavar="plot", default="", help="the plot this one replaces")
    p.add_argument("--another", action="store_true", help="another plot, though the name is close")
    p.add_argument("--because", metavar="fact id", default="",
                   help="the antagonist's reason: a recorded fact about the character that they hold, how "
                        "the character wronged them or why the two can't both have their way")
    p = sub.add_parser("plan", run=_cmd_plan, help="a whole plot at once: the main plot, or a side plot", description=(
        "A whole plot at once, with all that belongs to it: the character's main plot or a side plot. How to make a good "
        "one: the skill gm-plots."), notes=PLAN_HELP)
    p.add_argument("spec", nargs="?", metavar="JSON", default="-", help=JSON_AFTER)
    p = sub.add_parser("stands", run=_cmd_stands, help="where a plot stands now: its one sentence")
    p.add_argument("key", metavar="plot", help="its name")
    p.add_argument("stands", metavar="text", help="where it stands")
    p = sub.add_parser("involve", run=_cmd_involve, help="people, places and factions a plot involves")
    p.add_argument("key", metavar="plot", help="its name")
    p.add_argument("ids", nargs="*", metavar="who or where", help="each to add")
    p.add_argument("--remove", action="append", metavar="who or where", default=[], help="one to take out")
    p = sub.add_parser("goal", run=_cmd_goal, help="reword what a plot is after")
    p.add_argument("key", metavar="plot", help="its name")
    p.add_argument("goal", metavar="text", help="the owner's aim, or what solving it means")
    for action, how in (("complete", "a plot ends: its goal was reached"),
                        ("fail", "a plot ends: its goal can't be reached any more")):
        p = sub.add_parser(action, run=_cmd_end, help=how)
        p.add_argument("key", metavar="plot", help="its name")
        p.add_argument("outcome", metavar="text", help="what came of it")
    p = sub.add_parser("show", run=_cmd_show, help="a plot in full: its clocks, consequences and facts")
    p.add_argument("keys", nargs="+", metavar="plot", help="which")
    sub.add_parser("threads", run=_cmd_threads, help="all the plots, the hidden parts too, for the one who weaves them together",
                   description="All the plots with everything on record of them, the hidden parts too. Read by the "
                               "agent plot-weaver, never by you.")
    p = sub.add_parser("weave", run=_cmd_weave, help="what happens where two plots cross, from the one who weaves them together",
                       description="What happens where two plots cross. Written by the agent plot-weaver; each waits in "
                                   "both plots, sealed until it happens.", notes=WEAVE_HELP)
    p.add_argument("crossings", nargs="?", metavar="JSON", default="-", help=JSON_AFTER)
    p = sub.add_parser("list", run=_cmd_list, help="the open plots, most pressing first")
    p.add_argument("--status", choices=list(PLOT_STATUSES), default="open", help="others than the open ones")
    return parser


def _cmd_add(m, args) -> None:
    key = m.add(args.key, args.goal, args.owner, args.kind,
                args.involves, args.follows, args.stands, args.another, args.because)
    print(f"[SUCCESS] Plot {key} ({args.kind})")
    if args.kind == "antagonist":
        from antagonist import next_step
        print("\n".join(next_step(m.json_ops)))
    elif args.owner:
        print(f"[NOTE] Nothing moves {key} yet: give it a clock, bash tools/gm-clock.sh "
              f"add \"<short name>\" 4 --text \"<what it is about>\" --consequence "
              f"\"<what happens when it fills>\" --plot \"{key}\", with --on event for a "
              f"faction's plan (its successful actions move it) or --due-in <when> for "
              f"anyone else's goal; or a consequence with --plot \"{key}\".")
    _suggest_facts(key)


def _cmd_plan(m, args) -> None:
    import plot_plan
    from begin import begun
    from cli_output import json_input
    spec = json_input(args.spec, "the plot")
    key, lines = plot_plan.write(m.json_ops, spec)
    print("\n".join([f"[SUCCESS] Plot {key} ({m.plots()[key]['kind']})", *lines]))
    if begun(m.json_ops) and not spec.get("way_in"):
        print(f"[CHECK] Is the character in it already? If not, it needs a way in: bash tools/gm-consequence.sh add "
              f"\"<what they come upon>\" --trigger-type on_npc --match \"<who>\" --fact --plot \"{key}\"")
    _suggest_facts(key)


def _cmd_stands(m, args) -> None:
    key, _ = m.set_stands(args.key, args.stands)
    print(f"[SUCCESS] Where {key} stands is updated\n{goal_check(key, m.plots()[key])}")


def _cmd_involve(m, args) -> None:
    have = m.involve(args.key, args.ids, args.remove)
    print(f"{m.key(args.key)} involves: {', '.join(have) or 'nobody yet'}")


def _cmd_goal(m, args) -> None:
    key, before = m.set_goal(args.key, args.goal)
    print(f"[SUCCESS] {key}'s goal reworded (was: {before})")


def _cmd_end(m, args) -> None:
    """A plot is completed, or has failed."""
    from faction_plan import after
    key = m.end(args.key, "completed" if args.action == "complete" else "failed", args.outcome)
    print("\n".join([f"[SUCCESS] {key} {'completed' if args.action == 'complete' else 'failed'}", ACHIEVEMENT,
                     *loose_ends(m.waiting(key)), *after(m.json_ops, key),
                     *([ENDED] if m.plots()[key].get("kind") == "main" else [])]))


def _cmd_show(m, args) -> int:
    from cli_output import show_each
    return show_each(args.keys, m.show)


def _cmd_threads(m, _args) -> None:
    import weave
    print(weave.view(m.json_ops))


def _cmd_weave(m, args) -> None:
    import weave
    from cli_output import json_input
    new, gone = weave.weave(m.json_ops, json_input(args.crossings, "what crosses"))
    print(f"[SUCCESS] {new} new, {gone} dropped" if new or gone else "[SUCCESS] Nothing crosses at the moment")


def _cmd_list(m, args) -> None:
    plots = m.plots()
    keys = (plot_order(m.json_ops, plots) if args.status == "open" else
            [k for k, p in plots.items() if p.get("status") == args.status])
    print("\n".join(m.line(key) for key in keys) or f"No {args.status} plots.")
