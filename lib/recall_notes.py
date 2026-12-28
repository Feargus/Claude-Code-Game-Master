"""What semantic recall notices about a fact as it is recorded, printed in the fact's
own output.

The new facts are embedded at once (EmbeddingStore.embed, about a second each with
the model loaded), and each is compared with:

- **the triggers** of the consequences waiting for a fact (`on_fact`): every one that
  scores TRIGGER_NOTE or more is named, with the command to fire it. A recorded fact
  triggers a consequence only when the GM fires it: never by itself;
- **a plot**, when the fact is in none: the open plot it is closest to, if that
  plot is clearly the best (PLOT_NOTE, and PLOT_MARGIN ahead of the next);
- **a person it reads like it is about but isn't linked to** (a missed name
  check: "the clown came back", Pagliacci): ABOUT_NOTE or more, and closer than
  the character and everyone it is linked to already, so a person whose record
  is about the character (a copy of them) isn't suggested for every fact;
- **a consequence still waiting that it reads like** (EVENT_NOTE or more): what
  the consequence is to bring may have happened already, played before its
  trigger, and would then happen twice. The GM resolves it. What a clock brings
  when full needs OUTCOME_NOTE: the facts leading up to it (a faction's plan, the
  meeting set, an offer) read like it by design;
- **an earlier fact it repeats** (TWIN_NOTE or more; SCENE_TWIN_NOTE for one from
  the same scene, whose moments share people, place and things; versions of one truth
  aside): "Seren told Ilaria she is to marry Strake" after the betrothal is on
  record. The GM then tells the earlier fact to those who don't hold it and
  edits the new one down to what is new, or removes it; or, when they have worked
  out only part of it, makes the new one a partial version of it, so they learn no
  more than that. Not after an edit: an edit is mostly the answer to this note,
  and the note would come again;
- **the case written for a world rule that it reads most like** (CASE_NOTE or more):
  how the rule is judged there, so this one is judged alike (world_rules.py,
  "cases"). A case kept from play is left out: it is one of the story's own events,
  with its people and places, and whatever happens around them next reads like it.

A new consequence (a new clock's outcome is one) is compared in the same way with
the consequences still waiting (check_events): one that reads like it may be the
same event, which would then happen twice (the story sped a clock up, and a
consequence now brings what the clock's outcome still will). Two that wait on
the same clock are left out: a sign is meant to resemble the clock's outcome.

A plot from PLOT_LINK up (from PLOT_AHEAD_LINK, if it is far ahead of the next one), or a
person from ABOUT_LINK up, is not suggested but linked
at once, and the output says so with the command to undo it: a wrong link costs less
than a missing one. The thresholds are set from what play showed (recall-check.log below). A
consequence is only ever named: the GM fires it.

Every comparison worth a look goes into `recall-check.log` in the campaign folder,
for tuning the thresholds: each trigger from LOG_FLOOR,
each plot and person suggestion with its score, and, from gm-consequence.sh, each
consequence the GM fired by a fact (`log_fired`), which says which match was right.
"""

import time
from pathlib import Path

TRIGGER_NOTE = 0.65         # nine wrong matches in play scored 0.51–0.62
PLOT_NOTE, PLOT_MARGIN = 0.45, 0.05
PLOT_LINK = 0.60            # a plot linked by itself from here. In play 36 facts scored this much:
                            # 26 ended up in that plot, none in another, and the 10 the GM had left
                            # in none fit it
PLOT_AHEAD, PLOT_AHEAD_LINK = 0.25, 0.55        # so far ahead of the next plot, it is linked from here: in
                            # play 18 facts, 6 of them in that plot, none in another, and the 12 left in
                            # none fit it. Those that didn't fit were 0.16 ahead at most
ABOUT_NOTE = 0.55
ABOUT_LINK = 0.65           # a person linked by itself from here: a first guess, none has scored it
TWIN_NOTE = 0.80            # in play: a repeat 0.83, the next beat of the same scene (no
                            # repeat) 0.70–0.77
SCENE_TWIN_NOTE = 0.85      # in play: moments of one scene (same site, within the hour)
                            # 0.74–0.81 as each other's closest, a repeat from another
                            # scene 0.84; a first guess
SCENE_TIME = 3600           # seconds of game time two facts of one scene lie apart at most
EVENT_NOTE = 0.60           # in play: the report of a man in the lobby and the consequence
                            # that was to bring him 0.63, any other fact and a
                            # waiting consequence at most 0.53; a consequence and the clock
                            # it overtook 0.69, any other pair at most 0.58
OUTCOME_NOTE = 0.75         # in play: what a full clock brings against the facts leading
                            # to it (a faction's plan, the hearing set, an offer to help)
                            # 0.59–0.71, none its event; a first guess above them
CASE_NOTE = 0.50            # a first guess: a campaign's facts against sample cases written
                            # without the character's name, the right ones 0.43–0.54, the
                            # nearest wrong one 0.47; its cases from play matched 27 of the
                            # next 44 facts, up to 0.77 and none rightly
LOG_FLOOR = 0.40            # triggers logged from here, so the misses show too
LOG = "recall-check.log"


def _load(path: Path):
    import json
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    except ValueError:
        return None


def _log(campaign_dir: Path, lines: list[str]) -> None:
    if not lines:
        return
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(campaign_dir / LOG, "a", encoding="utf-8") as log:
            for line in lines:
                log.write(f"{stamp} {line}\n")
    except OSError:
        pass                                       # the log is for tuning, never in the way


def log_fired(campaign_dir, consequence_id: str, fact_id: str) -> None:
    """The GM fired a consequence by a fact: the right answer for that pair."""
    _log(Path(campaign_dir), [f"fired {consequence_id} by {fact_id}"])


def check_facts(campaign_dir, fact_ids, embedder, twins: bool = True) -> tuple[list[str], list[tuple]]:
    """Embed the new facts and the waiting triggers, compare and log. Returns the
    lines to print and the links to make at once, ("plot" | "about", fact id,
    target), which the lines already announce. `twins`: look for an earlier fact
    each repeats (not after an edit)."""
    from facts import is_state
    check = _Check(campaign_dir, embedder, fact_ids)
    for fid in fact_ids:
        fact, v = check.facts.get(fid), check.vectors.get(f"fact:{fid}")
        if fact is None or v is None or is_state(fact):
            continue
        named = check.triggers(fid, v)
        check.happened(fid, v, named)
        check.judged(fact, v)
        check.plot(fact, v)
        check.people(fact, v)
        if twins:
            check.twins(fact, v)
    check.out += _part_of_lines(check.part_of)
    _log(check.folder, check.log)
    return check.out, check.links


def check_events(campaign_dir, keys, embedder) -> list[str]:
    """A new consequence (keys "consequence:<id>"; a new clock's outcome is one)
    compared with the consequences still waiting (_Check.same_event). Returns the lines to
    print; logs the best."""
    check = _Check(campaign_dir, embedder)
    for key in keys:
        check.same_event(key.partition(":")[2])
    _log(check.folder, check.log)
    return check.out


class _Check:
    """New facts, or new consequences, compared by meaning with what is on record. Each comparison
    adds the lines to print to `out`, the links to make at once to `links`, the facts that look part of
    a plot to `part_of` (one command per plot), and what is worth a look to `log`."""

    def __init__(self, campaign_dir, embedder, fact_ids=()):
        from embedding_store import EmbeddingStore, case_texts, event_texts, trigger_texts
        from world_rules import STANDING
        self.folder = Path(campaign_dir)
        self.store = _load(self.folder / "consequences.json") or {}
        self.clocks = _load(self.folder / "threat-clocks.json") or {}
        self.ruleset = _load(self.folder / "ruleset.json") or {}
        self.facts = {f["id"]: f for f in _load(self.folder / "facts.json") or [] if isinstance(f, dict) and f.get("id")}
        self.waiting = {c["id"]: c for c in self.store.get("active", []) if isinstance(c, dict) and c.get("id")}
        self.trigger_texts = trigger_texts(self.store)
        self.events = list(event_texts(self.store))
        self.cases = [k for k in case_texts(self.ruleset, written_only=True) if not k.startswith(f"case:{STANDING}:")]    # the factions judge it
        new = [f"fact:{fid}" for fid in fact_ids]
        self.vectors = EmbeddingStore(self.folder).embed(
            embedder, [*new, *self.trigger_texts, *self.events, *self.cases] if new else self.events)
        self.out: list[str] = []
        self.log: list[str] = []
        self.links: list[tuple] = []
        self.part_of: dict[str, list[tuple[str, float]]] = {}

    def _closest(self, v, keys) -> list[tuple[float, str]]:
        """(score, name) for those of `keys` that have a vector, the closest first. The name is what
        follows the kind in a key: "c5" of "trigger:c5"."""
        return sorted(((float(v @ self.vectors[k]), k.partition(":")[2]) for k in keys if k in self.vectors), reverse=True)

    def triggers(self, fid: str, v) -> set[str]:
        """The consequences waiting for a fact that this one may be, each with the command to fire it.
        Returns the ids of those named."""
        from consequence_manager import shown
        named: set[str] = set()
        for score, cid in self._closest(v, self.trigger_texts):
            if score < LOG_FLOOR:
                break
            self.log.append(f"{fid} trigger {cid} {score:.2f}")
            if score >= TRIGGER_NOTE:
                named.add(cid)
                self.out += [f"  {fid} may trigger {cid} \"{self.trigger_texts[f'trigger:{cid}']}\" "
                             f"({score:.2f}) → {shown(self.waiting[cid])}",
                             f"    If it does: bash tools/gm-consequence.sh fire {cid} --because {fid}"]
        return named

    def happened(self, fid: str, v, named: set[str]) -> None:
        """The consequences still waiting that a new fact reads like: what each is to
        bring may have happened already, and would then happen again when it fires.
        From EVENT_NOTE; what a clock brings when full from OUTCOME_NOTE. `named`:
        consequences this fact may trigger, named already."""
        from threat_clocks import outcomes
        full = {c.get("id") for waiting in outcomes(self.store, self.clocks).values() for c in waiting}
        ranked = self._closest(v, [k for k in self.events if k.partition(":")[2] not in named])
        if ranked and ranked[0][0] >= LOG_FLOOR:
            self.log.append(f"{fid} event {ranked[0][1]} {ranked[0][0]:.2f}")
        for score, cid in [(s, c) for s, c in ranked if s >= (OUTCOME_NOTE if c in full else EVENT_NOTE)][:2]:
            c = self.waiting[cid]
            self.out += [f"[CHECK] {fid} may be what {cid} waits to bring ({score:.2f}): "
                         f"\"{c.get('consequence', '')}\" (waits for {self._waits(c)})",
                         f"  If it has happened, it won't again: bash tools/gm-consequence.sh resolve {cid}"]

    def _waits(self, c) -> str:
        """What a consequence waits for, in words (consequence_triggers.trigger_words)."""
        from consequence_triggers import trigger_words
        from json_ops import JsonOperations
        ops = JsonOperations(str(self.folder))
        return " or ".join(trigger_words(t, ops) for t in c.get("triggers") or []) or "nothing"

    def judged(self, fact, v) -> None:
        """The case written for a world rule that a new fact reads most like, from
        CASE_NOTE: how the rule is judged there, with the command to change it if this
        fact does."""
        import world_rules
        fid, ranked = fact["id"], self._closest(v, self.cases)
        if not ranked or ranked[0][0] < LOG_FLOOR:
            return
        score, case = ranked[0]
        name, _, number = case.rpartition(":")
        self.log.append(f"{fid} case {name}:{number} {score:.2f}")
        if score < CASE_NOTE:
            return
        rule = next(r for r in self.ruleset.get("rules") or [] if isinstance(r, dict) and r.get("name") == name)
        how = world_rules.HOW[rule["block"]].format(name=name)
        if world_rules._kinds(rule) in ("the player", "the world"):
            how = how.replace(" [holder]", "")
        self.out += [f"[CHECK] {fid} reads like a case of {name} ({score:.2f}): "
                     f"{world_rules.case_line(rule['cases'][int(number) - 1])}",
                     f"  If it changes {name}: bash tools/{how} --reason \"<what happened>\""]

    def plot(self, fact, v) -> None:
        """The open plot that a fact in none is closest to, when it is clearly the best."""
        plots = _load(self.folder / "plots.json") or {}
        ranked = self._closest(v, [f"plot:{k}" for k, p in plots.items() if isinstance(p, dict)
                                   and p.get("status", "open") == "open"])
        if fact.get("plots") or not ranked:
            return
        fid, (score, plot) = fact["id"], ranked[0]
        gap = score - ranked[1][0] if len(ranked) > 1 else 1.0
        linked = gap >= PLOT_MARGIN and score >= (PLOT_AHEAD_LINK if gap >= PLOT_AHEAD else PLOT_LINK)
        self.log.append(f"{fid} plot \"{plot}\" {score:.2f} (ahead by {gap:.2f}){' linked' if linked else ''}")
        if linked:
            self.links.append(("plot", fid, plot))
            self.out.append(f"  {fid} put in {plot} by recall ({score:.2f}); if wrong: "
                            f"bash tools/gm-note.sh plot {fid} --remove \"{plot}\"")
        elif score >= PLOT_NOTE and gap >= PLOT_MARGIN:
            self.part_of.setdefault(plot, []).append((fid, score))

    def people(self, fact, v) -> None:
        """The person a fact reads like it is about but isn't linked to, if closer than the character
        and everyone it is linked to."""
        fid, about = fact["id"], set(fact.get("about") or [])
        linked = [k for k in {"player", *about} if k in self.vectors and (k == "player" or k.startswith("npc:"))]
        floor = max([0.0, *(float(v @ self.vectors[k]) for k in linked)])
        ranked = self._closest(v, [k for k in self.vectors if k.startswith("npc:") and k not in about])
        if not ranked:
            return
        score, who = ranked[0][0], f"npc:{ranked[0][1]}"
        sure = score >= ABOUT_LINK and score > floor
        self.log.append(f"{fid} about {who} {score:.2f} (linked best {floor:.2f}){' linked' if sure else ''}")
        if sure:
            self.links.append(("about", fid, who))
            self.out.append(f"  {fid} is about {who} too, by recall ({score:.2f}); if wrong: "
                            f"bash tools/gm-note.sh about {fid} --remove \"{who}\"")
        elif score >= ABOUT_NOTE and score > floor:
            self.out.append(f"  {fid} reads like it is about {who} ({score:.2f}), but isn't "
                            f"linked: bash tools/gm-note.sh about {fid} --add \"{who}\"")

    def twins(self, fact, v) -> None:
        """The earlier facts this one repeats, with what to do: tell the earlier one
        to whoever doesn't hold it, and keep only what is new here; or make this one a
        partial version of it, if they know only part. One from the same scene from
        SCENE_TWIN_NOTE: a scene's moments read alike."""
        from facts import is_state, number, shown
        fid = fact["id"]
        root = fact.get("version_of") or fid
        ranked = self._closest(v, [f"fact:{k}" for k, other in self.facts.items() if number(other) < number(fact)
                                   and not is_state(other) and (other.get("version_of") or k) != root])
        if ranked and ranked[0][0] >= LOG_FLOOR:
            self.log.append(f"{fid} repeats {ranked[0][1]} {ranked[0][0]:.2f}")
        for score, k in [(s, k) for s, k in ranked
                         if s >= (SCENE_TWIN_NOTE if same_scene(fact, self.facts[k]) else TWIN_NOTE)][:2]:
            self.out += [f"[CHECK] {fid} may repeat {k} ({score:.2f}): {shown(self.facts[k])}",
                         *_untwine(fact, self.facts[k])]

    def _clocks_of(self, cid: str) -> set[str]:
        """The clocks a consequence waits on, in lower case."""
        from threat_clocks import clock_of
        return {clock_of(t)[0].lower() for t in (self.waiting.get(cid) or {}).get("triggers") or []} - {""}

    def _outcome_of(self, cid: str) -> str:
        """The clock whose outcome this consequence is (it waits on its last segment), or ''."""
        from threat_clocks import clock_of
        by_lower = {str(k).lower(): k for k in self.clocks}
        for t in (self.waiting.get(cid) or {}).get("triggers") or []:
            name, segment = clock_of(t)
            key = by_lower.get(name.lower())
            if key is not None and segment == int(self.clocks[key].get("max", 1)):
                return key
        return ""

    def same_event(self, mine: str) -> None:
        """The consequences still waiting that a new one reads like: they may be the same event, which
        would then happen twice. Two that wait on the same clock are left out: a sign is meant to
        resemble the clock's outcome. One that is a clock's outcome is named as the clock, with the
        commands to move or remove it."""
        from threat_clocks import ThreatClockManager
        v = self.vectors.get(f"consequence:{mine}")
        if v is None:
            return
        ranked = self._closest(v, [k for k in self.events if (other := k.partition(":")[2]) != mine
                                   and not self._clocks_of(mine) & self._clocks_of(other)])
        if ranked and ranked[0][0] >= LOG_FLOOR:
            self.log.append(f"{mine} same event {ranked[0][1]} {ranked[0][0]:.2f}")
        me = f"clock {clock}'s outcome ({mine})" if (clock := self._outcome_of(mine)) else mine
        for score, cid in [r for r in ranked if r[0] >= EVENT_NOTE][:2]:
            c, clock = self.waiting[cid], self._outcome_of(cid)
            if clock:
                cl = self.clocks[clock]
                self.out += [f"[CHECK] {me} reads like what clock {clock} brings when full "
                             f"({score:.2f}): \"{c.get('consequence', '')}\" (at {cl.get('current', 0)}/"
                             f"{cl.get('max', 1)}{ThreatClockManager.due_text(cl)})",
                             f"  If it speeds that up or replaces it: bash tools/gm-clock.sh due "
                             f"\"{clock}\" --earlier <time>, or bash tools/gm-clock.sh remove \"{clock}\""]
            else:
                self.out += [f"[CHECK] {me} reads like {cid} ({score:.2f}): "
                             f"\"{c.get('consequence', '')}\" (waits for {self._waits(c)})",
                             f"  If they are one event, keep one: bash tools/gm-consequence.sh "
                             f"resolve {cid}, or bash tools/gm-consequence.sh resolve {mine}"]


def _part_of_lines(part_of: dict) -> list[str]:
    """The facts that look part of a plot, one line and one command per plot."""
    lines = []
    for plot, hits in part_of.items():
        ids = " ".join(fid for fid, _ in hits)
        scores = ", ".join(f"{score:.2f}" for _, score in hits)
        who = (f"{hits[0][0]} looks" if len(hits) == 1
               else f"{', '.join(fid for fid, _ in hits)} look")
        lines.append(f"  {who} part of {plot} ({scores}): bash tools/gm-note.sh plot {ids} "
                     f"--add \"{plot}\"")
    return lines


def _untwine(fact, earlier) -> list[str]:
    """What to do with a fact that repeats an earlier one."""
    fid, k, known = fact["id"], earlier["id"], set(earlier.get("holders") or [])
    missing = [] if "public" in known else [h for h in fact.get("holders") or [] if h not in known]
    if not missing:
        return [f"  They know {k} already. If it does: bash tools/gm-note.sh remove {fid}, "
                f"or edit {fid} \"<what is new>\""]
    lines = [f"  If it does, tell it: bash tools/gm-note.sh tell {k} "
             f"{' '.join(_quoted(h) for h in missing)} --from \"<who told them>\"",
             f"  and keep only what is new: bash tools/gm-note.sh edit {fid} "
             f"\"<what is new>\", or remove {fid} if nothing is"]
    if not fact.get("truth") and earlier.get("truth") != "wrong":
        lines.append(f"  If they know only part of it: bash tools/gm-note.sh truth {fid} "
                     f"partial --version-of {k}")
    return lines


def event_lines(campaign_dir, keys) -> list[str]:
    """check_events for the commands that make a consequence (or a clock with its
    outcome): the lines to print. None while the world is still being made."""
    from begin import begun
    from embedder import get_embedder
    from json_ops import JsonOperations
    return check_events(campaign_dir, keys, get_embedder()) if keys and begun(JsonOperations(str(campaign_dir))) else []


def _quoted(holder: str) -> str:
    return f'"{holder}"' if " " in holder else holder


def same_scene(a: dict, b: dict) -> bool:
    """Whether two facts are moments of one scene: at the same site (or place, if it
    is in none) and within SCENE_TIME of game time."""
    from datetime import datetime

    import sites
    if not (a.get("at") and b.get("at") and sites.same_site(a["at"], b["at"])):
        return False
    try:
        apart = datetime.fromisoformat(a["game_time"]) - datetime.fromisoformat(b["game_time"])
    except (KeyError, TypeError, ValueError):
        return False
    return abs(apart.total_seconds()) <= SCENE_TIME
