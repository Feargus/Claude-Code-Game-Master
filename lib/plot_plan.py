"""A whole plot in one form (gm-plot.sh plan): the character's main plot or a side plot, as the GM makes
it (the skill gm-plots). A faction's plan has a form of its own (faction_plan.py), of the same parts.

    bash tools/gm-plot.sh plan <<'EOF'
    {"name": "The Salt Clock", "kind": "side",
     "goal": "Hanne is rid of the paper from the clock.", "stands": "Nobody has told her yet whose names are on it.",
     "owner": "Aldous Pell", "involves": ["The Causeway"],
     "behind": [{"fact": "The paper names everyone the Pells let drown.", "holders": ["Aldous Pell"]}],
     "branches": [{"if": "the Brotherhood reads the paper", "then": "No boat pays its toll any more."}],
     "due_in": "3d", "steps": 4, "then": "The Warden's men find where Hanne sleeps.",
     "signs": [{"after": 2, "fact": "The Warden pays for word of a clockmaker.", "holders": "street"}],
     "way_in": {"triggers": [{"type": "on_npc", "match": "Isolde Pell"}], "shows": "Isolde slips a note under the tray."}}
    EOF

Each part becomes something that exists anyway, and the script makes all of it or nothing:

- what is really behind it: facts, with who knows them;
- the ways it can go: consequences that wait for a recorded fact (on_fact), for the GM to judge;
- what moves it: a clock of the plot's name, by time (`due_in` or `due`) or by hand (`steps` alone), with what
  others notice on the way and what happens when it is full and nobody has stopped it;
- how it reaches the character: a consequence where they come by, or a piece of the news, which comes next.
"""

import contextlib
import io
from typing import Any

from faction_decisions import noticed
from faction_turns import base_folder

KINDS = ("main", "side")
TEXTS = {"name": "what it is called, one to four words", "goal": "what it is after, a line",
         "stands": "where it stands now, the problem that won't wait", "then": "what happens when nobody stops it"}
LISTS = {"behind": "what is really behind it, each with who knows it",
         "branches": "how it can go, at least two ways", "signs": "what somebody notices on the way"}
OTHERS = ("kind", "owner", "involves", "due_in", "due", "steps", "way_in")
FIELDS = (*TEXTS, *LISTS, *OTHERS)
MOST = 6                        # steps of a clock
USUAL = 4                       # when only the time is given


class PlanError(ValueError):
    """A plot that can't be taken. The message says everything that is wrong with it."""


# ---------- the parts that a faction's plan has too ----------

def taken(json_ops, name: str) -> list[str]:
    """Why a plot can't be called this: it shares its name with its clock, for good."""
    from plot_manager import PlotError, PlotManager
    from validators import SHORT, short_name
    from world_ids import find_clock
    if not short_name(name):
        return [f"\"name\" is {SHORT}."]
    try:
        PlotManager(base_folder(json_ops)).new_key(name)
        free = not find_clock(json_ops.load_json("threat-clocks.json") or {}, name)
    except PlotError:
        free = False
    return [] if free else [f"Something is called \"{name}\" already, or nearly so: choose another name."]


def sign(json_ops, raw: Any, steps: int) -> dict[str, Any]:
    """What somebody notices once so many steps are done: {"after", "fact", "holders", "truth"}."""
    if not isinstance(raw, dict) or raw.get("after") not in range(1, steps):
        raise PlanError(f"\"signs\" is a list of what others hear on the way, at least one: {{\"after\": <1 to {steps - 1}, "
                        f"how many steps are done by then>, \"fact\": \"<what they hear>\", \"truth\": \"partial|wrong\"}}.")
    return {"after": raw["after"], **noticed(json_ops, {k: v for k, v in raw.items() if k != "after"}, "\"signs\"")}


def let_wait(json_ops, key: str, signs: list[dict[str, Any]], truth: str = "") -> list[str]:
    """The signs wait on the plot's clock, each to become a fact of those who notice it; one that isn't the
    whole of it is a version of `truth`. Returns their ids."""
    from consequence_manager import ConsequenceManager
    manager = ConsequenceManager(base_folder(json_ops))
    return [manager.add_consequence(
        given["fact"], trigger_type="on_clock", match=f"{key}:{given['after']}", plots=[key], offscreen=True,
        effects=[{"type": "fact", "holders": given["holders"], **(
            {"truth": given["truth"], **({"version_of": truth} if truth else {})} if given.get("truth") else {})}])
        for given in signs]


# ---------- the form ----------

def write(json_ops, spec: Any) -> tuple[str, list[str]]:
    """Check a plot, and record all that belongs to it. Returns its name, and what the GM doesn't know yet of
    what was made; raises PlanError with everything that is wrong, and then nothing is recorded."""
    plan, problems = _tidied(json_ops, spec)
    if problems:
        raise PlanError(" ".join(problems) + " Nothing was recorded.")
    with json_ops.all_or_nothing():
        made = _Making(json_ops, plan)
        made.all()
        if made.problems:
            raise PlanError(" ".join(made.problems) + " Nothing was recorded.")
    return made.key, made.lines()


def _tidied(json_ops, spec: Any) -> tuple[dict[str, Any], list[str]]:
    """The plot with its texts tidied, and what is wrong with its form."""
    if not isinstance(spec, dict):
        return {}, ["A plot is one JSON object; its form: bash tools/gm-plot.sh plan --help."]
    unknown = [k for k in spec if k not in FIELDS]
    problems = [f"No field {', '.join(unknown)} (fields: {', '.join(FIELDS)})."] if unknown else []
    plan = {**{k: _text(spec.get(k)) for k in (*TEXTS, "kind", "owner", "due_in", "due")}, "involves": _list(spec.get("involves"))}
    if plan["kind"] not in KINDS:
        problems.append("\"kind\" is \"main\", the character's own trouble that carries the campaign, or \"side\".")
    needed = (*TEXTS, *LISTS) if plan["kind"] == "main" else ("name", "goal")
    problems += [f"Give \"{k}\": {(TEXTS | LISTS)[k]}." for k in needed if not (plan.get(k) or spec.get(k))]
    if plan["name"]:
        problems += taken(json_ops, plan["name"])
    problems += _clock(plan, spec)
    for field, check in (("signs", lambda raw: sign(json_ops, raw, plan["steps"] or 1)), ("behind", _hidden), ("branches", _branch)):
        plan[field] = []
        for raw in _list(spec.get(field)):
            try:
                plan[field].append(check(raw))
            except ValueError as error:
                problems.append(str(error))
    if plan["kind"] == "main" and len(plan["branches"]) == 1:
        problems.append("One way is no choice: give at least two \"branches\".")
    plan["way_in"], wrong = _way_in(spec.get("way_in"))
    return plan, list(dict.fromkeys(problems + wrong))


def _text(raw: Any) -> str:
    return " ".join(str(raw or "").split())


def _list(raw: Any) -> list:
    return list(raw) if isinstance(raw, list | tuple) else [raw] if raw else []


def _clock(plan: dict[str, Any], spec: dict[str, Any]) -> list[str]:
    """What moves the plot: how many steps, and by when; `plan` gets "steps" (0 for no clock)."""
    steps = spec.get("steps") or (USUAL if plan["due_in"] or plan["due"] else 0)
    plan["steps"] = steps if steps in range(1, MOST + 1) else 0
    if steps and not plan["steps"]:
        return [f"\"steps\" is how many the plot's clock has, 1 to {MOST}."]
    if steps and not plan["then"]:
        return ["Give \"then\": what happens when the clock is full, and nobody has stopped it."]
    if not steps and (plan["then"] or spec.get("signs") or plan["kind"] == "main"):
        return ["Give what moves it: \"due_in\", how long until it comes to a head if nobody interferes (\"3d\", \"2w\"), "
                "\"due\", the point in time (\"YYYY-MM-DD HH:MM\"), or \"steps\" alone for a clock that you move by hand."]
    return []


def _hidden(raw: Any) -> dict[str, Any]:
    """A fact behind the plot, as gm-note.sh beat takes one: it says who knows it, since nobody learns it now."""
    if not isinstance(raw, dict) or not raw.get("fact") or "holders" not in raw:
        raise PlanError("\"behind\" is a list of facts, each with who knows it: {\"fact\": \"<...>\", \"holders\": "
                        "[\"<who>\"]}, an empty list if nobody does yet.")
    return {**raw, **({} if raw.get("at") else {"nowhere": True})}


def _branch(raw: Any) -> dict[str, str]:
    given = {k: _text(raw.get(k)) for k in ("if", "then")} if isinstance(raw, dict) and set(raw) <= {"if", "then"} else {}
    if not given or not all(given.values()):
        raise PlanError("\"branches\" is a list: {\"if\": \"<what would have to happen>\", \"then\": \"<what comes of it>\"}.")
    return given


def _way_in(raw: Any) -> tuple[dict[str, Any], list[str]]:
    """How it reaches the character: where they come by, or in the news."""
    if not raw:
        return {}, []
    if isinstance(raw, dict) and set(raw) == {"triggers", "shows"} and isinstance(raw["triggers"], list) and raw["triggers"] \
            and all(isinstance(t, dict) and t.get("type") and t.get("match") for t in raw["triggers"]) and _text(raw["shows"]):
        return {"triggers": [{"type": t["type"], "match": t["match"]} for t in raw["triggers"]], "shows": _text(raw["shows"])}, []
    if isinstance(raw, dict) and set(raw) == {"on", "text"} and _text(raw["on"]) and _text(raw["text"]):
        return {"on": _text(raw["on"]), "text": _text(raw["text"])}, []
    return {}, ["\"way_in\" is where the character comes upon it, {\"triggers\": [{\"type\": \"on_npc\", \"match\": \"<who>\"}], "
                "\"shows\": \"<what they come upon>\"}, or a piece of the news, {\"on\": \"<channel>\", \"text\": \"<a line or two>\"}."]


class _Making:
    """Records a plot, part by part; `problems` gathers what is refused of any of them."""

    def __init__(self, json_ops, plan: dict[str, Any]):
        from consequence_manager import ConsequenceManager
        self.json_ops, self.plan, self.base = json_ops, plan, base_folder(json_ops)
        self.consequences = ConsequenceManager(self.base)
        self.key, self.problems, self.ids, self.clock = "", [], {}, {}
        self.said = self.heard = self.due = ""          # what the last part printed; of the facts; when the clock is due

    def _part(self, where: str, make, *args, **given) -> Any:
        """What `make` returns; what it prints is kept, what it refuses is a problem."""
        heard = io.StringIO()
        try:
            with contextlib.redirect_stdout(heard):
                done = make(*args, **given)
        except ValueError as error:
            self.problems.append(f"\"{where}\": {error}")
            return None
        self.said = heard.getvalue()
        return done

    def all(self) -> None:
        from plot_manager import PlotManager
        plan = self.plan
        self.key = self._part("name", PlotManager(self.base).add, plan["name"], plan["goal"], owner=plan["owner"],
                              kind=plan["kind"], involves=plan["involves"], stands=plan["stands"]) or ""
        if not self.key:
            return                                                        # nothing else can belong to it
        truth = self._behind()
        if plan["steps"]:
            self._clock()
            self.ids["signs"] = self._part("signs", let_wait, self.json_ops, self.key, plan["signs"], truth) or []
        self.ids["branches"] = [cid for branch in plan["branches"] if (cid := self._part(
            "branches", self.consequences.add_consequence, branch["then"], branch["if"], plots=[self.key]))]
        if plan["way_in"]:
            self._way_in(truth)

    def _behind(self) -> str:
        """The facts behind it. Returns the first one's id, which the signs are versions of."""
        from note_manager import NoteManager
        if not self.plan["behind"]:
            return ""
        ids = self._part("behind", NoteManager(self.base).beat, self.plan["behind"], plots=[self.key], news=False) or [""]
        self.heard = self.said
        return ids[0]

    def _clock(self) -> None:
        from threat_clocks import ThreatClockManager
        manager, plan = ThreatClockManager(self.base), self.plan
        when = {k: plan[k] for k in ("due_in", "due") if plan[k]}
        self.clock = self._part("due" if "due" in when else "due_in", manager.add_written, {
            "name": self.key, "segments": plan["steps"], "on": "time" if when else "event", "consequence": plan["then"], **when},
            plots=[self.key]) or {}
        self.due = manager.due_text(self.clock) if self.clock else ""

    def _way_in(self, truth: str) -> None:
        way = self.plan["way_in"]
        if "triggers" in way:
            self.ids["way in"] = [self._part("way_in", self.consequences.add_consequence, way["shows"], triggers=way["triggers"],
                                             plots=[self.key], effects=[{"type": "fact"}])]
        else:
            self._part("way_in", self._in_the_news, way, truth)

    def _in_the_news(self, way: dict[str, str], truth: str) -> None:
        """What is said in the street, and the next piece of the news."""
        import news
        from note_manager import NoteManager
        fact = NoteManager(self.base).add_fact(way["text"], check=False, holders=["street"], nowhere=True, plots=[self.key],
                                               **({"truth": "partial", "version_of": truth} if truth else {}))
        news.next_up(self.json_ops, way["on"], way["text"], fact)

    def lines(self) -> list[str]:
        waits = {**self.ids, "the end": [self.clock["outcome"]] if self.clock.get("outcome") else []}
        said = ", ".join(f"{what} {' '.join(ids)}" for what, ids in waits.items() if ids)
        return [*([f"  Its clock is {self.due.lstrip(', ')}"] if self.due else []),
                *([f"  Waiting in it: {said}"] if said else []), *self.heard.splitlines()]
