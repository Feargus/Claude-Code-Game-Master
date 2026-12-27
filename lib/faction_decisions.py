"""What a faction does in its turns, decided by an agent that knows only what the faction knows.

When a faction owes turns (the faction bag), the GM asks the agent `faction`
(.claude/agents/faction.md) once for all of them. It reads the faction's view (mind.py) and
hands its decision to the script, `gm-faction.sh decide`: one action for each turn (a list, for
several), and beforehand, since the dice come after it, what really happens if it succeeds and
if it fails, and who notices what of it:

    {"action": "spy", "power": "Covert", "rival": "The Wardens",
     "success": {"happens": "...", "noticed": [{"fact": "...", "holders": "street", "truth": "wrong"}]},
     "failure": {"happens": "...", "noticed": [{"fact": "...", "holders": "faction:The Wardens"}]}}

Then the GM has the turns played (`gm-faction.sh turn`): the script rolls them in the order
they were drawn, each on what the ones before it have changed (faction_turns.py; a joker is a
turn of every faction at once), and records what came of them. What can't be done any more
when its turn comes becomes a `build`. What really happened is a fact of the
faction's own, and sealed (facts.shown); what others noticed are facts of theirs. The GM
reads only what someone noticed, so it can't let slip what a faction is up to. A spy who
succeeds learns something the rival knows.
"""

import contextlib
import io
import random
from typing import Any

import faction_turns
import facts as fact_file
from faction_turns import COMPLEX, TurnError

FILE = "faction-decisions.json"             # the decisions made and not played yet: {faction id: [decision, ...]}
CASES = ("success", "failure")
OUTCOME = ("happens", "noticed")
NOTICED = ("fact", "holders", "truth")
SHOWS = ("take", "expose")              # these can't succeed without anyone noticing


def ask(names: list[str]) -> str:
    """How the GM gets the decisions of these factions: one agent for each, side by side."""
    each = [f"\"You decide for {name}.\"" for name in names]
    return (f"ask the agent `faction`, {each[0]}" if len(each) == 1 else
            f"ask the agent `faction` once for each, all in one message ({', '.join(each)})")


# ---------- the decision ----------

def decide(json_ops, faction: str, spec: Any) -> str:
    """Check what a faction does in the turns it owes, one decision or a list of them, and keep
    it until they are played. Returns the faction's name; raises TurnError with what to put
    right."""
    import faction_rules
    from factions import FactionManager, load
    fid = FactionManager(json_ops).key(faction)
    name = load(json_ops)[fid].get("name", fid)
    turns, specs = len(faction_rules.turns_of(json_ops, fid)), spec if isinstance(spec, list) else [spec]
    if not turns:
        raise TurnError(f"{name} has no turn to decide at the moment.")
    if len(specs) != turns:
        raise TurnError(f"{name} has {turns} turns to decide, and you gave {len(specs)}: " + (
            "a list with one decision for each, in their order: [{\"action\": ...}, {\"action\": ...}]."
            if turns > 1 else "one decision."))
    decided, problems = [], []
    for i, one in enumerate(specs):
        try:
            decided.append(decision(json_ops, fid, one, funds=not i))
        except ValueError as error:
            problems.append(f"Turn {i + 1}: {error}" if turns > 1 else str(error))
    if problems:
        raise TurnError(" ".join(problems))
    json_ops.save_json(FILE, {**(json_ops.load_json(FILE) or {}), fid: decided})
    return name


def decision(json_ops, fid: str, spec: Any, funds: bool) -> dict[str, Any]:
    """One decision, checked; without `funds`, whether the faction can pay for it is left to
    the moment it is played (a later turn: others come first; a job: someone else may do it)."""
    if not isinstance(spec, dict):
        raise TurnError("A decision is one JSON object: {\"action\": ..., \"power\": ..., \"success\": {...}, ...}.")
    if "goal" in spec:
        raise TurnError("That is a plan, not what it does in a turn: bash tools/gm-faction.sh plan \"<name>\".")
    fields = [f for f in faction_turns.FIELDS if f != "faction"]
    if unknown := [k for k in spec if k not in (*fields, *CASES)]:
        raise TurnError(f"No field {', '.join(unknown)} (fields: {', '.join((*fields, *CASES))}).")
    action = {"faction": fid, **{k: spec[k] for k in fields if spec.get(k)}}
    kind = _checked(json_ops, action, funds)["action"]
    decided = {case: _outcome(json_ops, spec[case], case) for case in CASES if spec.get(case)}
    if kind in COMPLEX and not all((decided.get(case) or {}).get("happens") for case in CASES):
        raise TurnError("Say beforehand what really happens in both cases: \"success\": {\"happens\": \"...\"}, "
                        "\"failure\": {\"happens\": \"...\"}.")
    if kind in SHOWS and not decided["success"].get("noticed"):
        raise TurnError(f"Somebody notices when a {kind} succeeds: add \"noticed\" to \"success\".")
    return {"action": action, **decided}


def _checked(json_ops, action: dict[str, Any], funds: bool = True) -> dict[str, Any]:
    """The action as the referee takes it (faction_turns.check); nobody is taken who is dead
    or with the character right now. Raises TurnError."""
    from entity_manager import is_dead, npcs_present
    checked = faction_turns.check(json_ops, [action], funds)[0]
    if "who" in checked:
        name = checked["who"].partition(":")[2]
        npcs = json_ops.load_json("npcs.json") or {}
        scene = (json_ops.load_json("campaign-overview.json") or {}).get("scene")
        if is_dead(npcs.get(name) or {}) or name in npcs_present(npcs, faction_turns.here(json_ops), scene):
            raise TurnError(f"{name} is out of reach at the moment. Choose something else.")
    return checked


def _outcome(json_ops, raw: Any, case: str) -> dict[str, Any]:
    """One case of a decision, checked: what happens, and who notices what of it."""
    if not isinstance(raw, dict) or set(raw) - set(OUTCOME):
        raise TurnError(f"\"{case}\" is an object with \"happens\" and \"noticed\".")
    seen = raw.get("noticed") or []
    seen = [noticed(json_ops, item, f"\"noticed\" in \"{case}\"") for item in (seen if isinstance(seen, list) else [seen])]
    return {k: v for k, v in {"happens": " ".join(str(raw.get("happens") or "").split()), "noticed": seen}.items() if v}


def noticed(json_ops, raw: Any, where: str) -> dict[str, Any]:
    """What someone notices of something hidden, checked: {"fact", "holders": [ids], "truth":
    "partial", if not so}; `where` names the place for the error."""
    from world_ids import WorldIds
    if not isinstance(raw, dict) or not raw.get("fact") or set(raw) - set(NOTICED):
        raise TurnError(f"{where} is a list of {{\"fact\": \"<what they see or hear>\", \"holders\": "
                        f"\"<who>\", \"truth\": \"partial|wrong\"}}.")
    given = raw.get("holders") or "street"
    ids, errors = WorldIds(json_ops).resolve_all([given] if isinstance(given, str) else given, holders=True)
    if "player" in ids:
        errors.append("What the player's character notices is the GM's to say.")
    if errors:
        raise TurnError(f"{where}, \"holders\": street, public, faction:<name> or npc:<name>. {' '.join(errors)}")
    truth = str(raw.get("truth") or "true").lower()
    if truth not in ("true", "partial", "wrong"):
        raise TurnError(f"{where}, \"truth\": partial or wrong; left out when it is so.")
    return {"fact": " ".join(str(raw["fact"]).split()), "holders": ids, **({"truth": truth} if truth != "true" else {})}


# ---------- playing it ----------

def play(json_ops, rng=None) -> list[str]:
    """Play what the factions have decided: how they regard the character now (regard.py), then
    every turn that is owed, in the order they were drawn. Returns the lines for the GM: what
    someone noticed, and what fired. A turn that fails halfway is still owed, and leaves nothing
    behind."""
    import faction_rules
    import regard
    from consequence_manager import fired_lines
    from factions import load
    rng = rng or random.Random()
    names = {fid: row.get("name", fid) for fid, row in load(json_ops).items()}
    queue, decided = faction_rules.turns_owed(json_ops), json_ops.load_json(FILE) or {}
    turns = {fid: len(faction_rules.turns_of(json_ops, fid)) for fid in names}
    open_yet = [fid for fid in names if turns[fid] and len(decided.get(fid) or []) != turns[fid]]
    if not queue and not regard.handed_in(json_ops):
        open_yet = regard.unjudged(json_ops)
    if missing := [names[fid] for fid in open_yet]:
        raise TurnError(f"No decision yet from {', '.join(missing)}: {ask(missing)}, then run this again.")
    judged = regard.take_effect(json_ops)
    if not queue:
        if not judged:
            raise TurnError("No faction owes a turn. The faction bag draws them as game time passes.")
        return [f"[SUCCESS] {judged[0]}", *judged[1:]]
    decided = json_ops.load_json(FILE) or {}
    entries, fired = [], []
    for owed in queue:
        acting = list(names) if owed["kind"] == faction_rules.JOKER else [owed["kind"]]
        with json_ops.all_or_nothing():
            came, went_off = _one_turn(json_ops, names, {fid: decided[fid].pop(0) for fid in acting}, owed.get("at", ""), rng)
            faction_rules.settle(json_ops, owed["kind"])
            json_ops.save_json(FILE, {fid: left for fid, left in decided.items() if left})
        entries, fired = entries + came, fired + went_off
    return _report(queue, entries) + [line for c in fired for line in fired_lines(c)] + judged


def do_now(json_ops, fid: str, decided: dict[str, Any], rng=None) -> list[str]:
    """A faction does something at once, outside its turns (a job the character didn't do).
    Returns what shows of it, for the GM."""
    from consequence_manager import fired_lines
    from factions import load
    names = {key: row.get("name", key) for key, row in load(json_ops).items()}
    [(_, shows, truth)], fired = _one_turn(json_ops, names, {fid: decided}, "", rng or random.Random())
    return [*(f"  {line}" for line in shows or ["Nothing of it shows."]),
            *([f"  What really happened: {truth} {fact_file.SEAL}"] if truth else []),
            *(line for c in fired for line in fired_lines(c))]


def _one_turn(json_ops, names: dict[str, str], decided: dict[str, dict], at: str, rng) -> tuple[list, list]:
    """One turn, of one faction or of all at once: rolled, carried out and recorded. Returns ([(whose, the
    lines of what shows, the id of what really happened)], the consequences that went off)."""
    decided = {fid: _as_it_can(json_ops, one) for fid, one in decided.items()}
    results = faction_turns.resolve(json_ops, [one["action"] for one in decided.values()], rng)
    changed = faction_turns.carry_out(json_ops, results)
    turn = _Turn(json_ops, names, changed["places"], at.replace("T", " "), rng)
    came = [(f"{names[r['faction']]}{f' ({turn.when})' if turn.when else ''}", *turn.come_of(r, decided[r["faction"]]))
            for r in results]
    return came, turn.fired + [c for kind in ("powers", "relations") for *_, more in changed[kind].values() for c in more]


def _as_it_can(json_ops, one: dict[str, Any]) -> dict[str, Any]:
    """A decision as it can be carried out now: the world has moved on since it was made, and
    what can't be done any more leaves the faction the time to gather strength instead."""
    try:
        return {**one, "action": _checked(json_ops, one["action"])}
    except ValueError:
        action = {"faction": one["action"]["faction"], "action": "build", "power": one["action"]["power"]}
        return {"action": _checked(json_ops, action)}


def _report(queue: list, entries: list[tuple[str, list[str], str]]) -> list[str]:
    """What shows of the turns played, for the GM; those of which nothing shows only as a number."""
    seal = lambda ids: f"What really happened: {', '.join(ids)} {fact_file.SEAL}"    # noqa: E731
    if len(entries) == 1:
        [(whose, shows, truth)] = entries
        lines = shows or ["Nothing of it shows."]
        return [f"[SUCCESS] Played the turn of {whose}", *(f"  {line}" for line in [*lines, *([seal([truth])] if truth else [])])]
    lines = ["[SUCCESS] Played " + (f"{len(queue)} turns, in the order they were drawn" if len(queue) > 1 else
                                    "a turn of every faction")]
    for whose, shows, truth in entries:
        if shows:
            lines += [f"{whose}:", *(f"  {line}" for line in [*shows, *([seal([truth])] if truth else [])])]
    quiet = [truth for _, shows, truth in entries if not shows]
    if quiet:
        hidden = [truth for truth in quiet if truth]
        lines.append(f"Of {len(quiet)} more nothing shows." + (f" {seal(hidden)}" if hidden else ""))
    return lines


class _Turn:
    """What comes of the actions of a turn: recorded, and said as far as it shows. `places`:
    how presence changed (faction_turns.carry_out); `when`: when the turn was drawn, if it was
    owed. `fired` gathers the consequences that went off."""

    def __init__(self, json_ops, names: dict[str, str], places: dict, when: str, rng):
        from note_manager import NoteManager
        self.json_ops, self.names, self.places, self.when = json_ops, names, places, when
        self.rng = rng
        self.notes = NoteManager(faction_turns.base_folder(json_ops))
        self.fired: list[dict[str, Any]] = []

    def come_of(self, r: dict[str, Any], decided: dict[str, Any]) -> tuple[list[str], str]:
        """Record what came of one faction's action. Returns what shows of it, a line each, and
        the id of what really happened, '' if nothing is on record of it."""
        done = bool(r["effect"])
        outcome = decided.get("success" if done else "failure") or {}
        truth = ""
        if outcome.get("happens"):
            partners = {"deal": f"faction:{r.get('rival')}", "take": r.get("who")}
            knows = [f"faction:{r['faction']}"] + ([partners[r["action"]]] if done and r["action"] in partners else [])
            truth, _ = self._record(r, outcome["happens"], knows, at=r.get("at"), sealed=True)
        lines = []
        for item in outcome.get("noticed") or []:
            lines += self._others_notice(r, item, truth)
        if r["action"] == "spy" and done:
            self._found_out(r)
        self.fired += (r.get("clock_after") or {}).get("fired") or []
        return lines + self._shows(r), truth

    def _others_notice(self, r: dict[str, Any], item: dict[str, Any], truth: str) -> list[str]:
        """What someone notices, recorded for them; a version of what really happened, where
        it isn't so. The lines say who, and what recall makes of it."""
        from note_manager import fact_text
        from world_rules import holder_name
        version = {"truth": item["truth"], "version_of": truth or None} if item.get("truth") else {}
        at = r["at"] if faction_turns.on_ground(r) else None       # a place it is about: anyone sees where
        fid, entry = self._record(r, item["fact"], item["holders"], at=at, **version)
        who = ", ".join(holder_name(self.json_ops, h) for h in item["holders"])
        if "public" in item["holders"]:
            who += f", {faction_turns.character(self.json_ops)} too"
        text = fact_text(entry).replace("[HIDDEN FROM PLAYER] ", "")
        with contextlib.redirect_stdout(io.StringIO()):
            checks = self.notes.check([fid], twins=False)
        return [f"Noticed by {who} ({fid}): {text}", *checks]

    def _record(self, r: dict[str, Any], text: str, holders, at=None, **more) -> tuple[str, dict[str, Any]]:
        """A fact of the turn, at the time it was drawn: (its id, the fact)."""
        with contextlib.redirect_stdout(io.StringIO()):
            fid = self.notes.add_fact(text, check=False, when=self.when or None, holders=holders, at=at,
                                      nowhere=not at, plots=[r["plot"]] if r.get("plot") else None, **more)
        self.fired += self.notes.last_fired
        return fid, next(f for f in fact_file.load(self.json_ops) if f["id"] == fid)

    def _found_out(self, r: dict[str, Any]) -> None:
        """A spy who succeeds learns one thing the rival knows: one that only the rival knows,
        if there is one."""
        from factions import knows
        me, rival = f"faction:{r['faction']}", f"faction:{r['rival']}"
        theirs = [f for f in fact_file.load(self.json_ops) if rival in (f.get("holders") or [])
                  and not fact_file.is_state(f) and not knows(me, f["holders"], {})]
        if theirs:
            alone = [f for f in theirs if f["holders"] == [rival]]
            self.notes.tell(self.rng.choice(alone or theirs)["id"], [me], found_out=True)
            self.fired += self.notes.last_fired

    def _shows(self, r: dict[str, Any]) -> list[str]:
        """What shows without being told: presence at a place (and that the character is there),
        an asset that changed hands, a plan that has succeeded."""
        import sites
        lines = []
        if faction_turns.on_ground(r) and r["effect"] != 0:
            site = sites.site_of(r["at"])
            lines += [f"Presence at {site}: {self.names[fid]} {before} → {after}"
                      for (place, fid), (before, after) in self.places.items()
                      if place == site and fid in (r["faction"], r.get("rival")) and before != after]
            if sites.at(faction_turns.here(self.json_ops), r["at"]):
                lines.append(f"HERE: {faction_turns.character(self.json_ops)} is at {r['at']}: narrate what shows.")
        if r["effect"] and "asset" in r:
            lines.append(f"{r['asset']} belongs to {self.names[r['faction']]} now")
        return lines + succeeded(r.get("plot"), r.get("clock_after"))


def succeeded(plot: str | None, clock: dict[str, Any] | None) -> list[str]:
    """A plan whose clock is full now (after a turn, or a job the character did)."""
    return [f"Its plan has succeeded: play out what it brings, then bash tools/gm-plot.sh complete \"{plot}\" "
            f"\"<what came of it>\""] if clock and clock["current"] >= clock["max"] else []
