#!/usr/bin/env python3
"""What a faction does in its turn, decided by an agent that knows only what the faction knows.

When a faction's turn is due (the faction bag, `/gm world`), the GM asks the agent `faction`
(.claude/agents/faction.md). It reads the faction's view (mind.py) and hands its decision to
the script, `gm-faction.sh plan`: one action of a faction turn, and beforehand, since the
dice come after it, what really happens if it succeeds and if it fails, and who notices what
of it:

    {"action": "spy", "power": "Covert", "rival": "The Wardens",
     "success": {"happens": "...", "noticed": [{"fact": "...", "holders": "street", "truth": "wrong"}]},
     "failure": {"happens": "...", "noticed": [{"fact": "...", "holders": "faction:The Wardens"}]}}

Then the GM has the turn played (`gm-faction.sh turn`): the script rolls it
(faction_turns.py) and records what came of it. What really happened is a fact of the
faction's own, and sealed (facts.shown); what others noticed are facts of theirs. The GM
reads only what someone noticed, so it can't let slip what a faction is up to. A spy who
succeeds learns something the rival knows.
"""

import contextlib
import io
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import faction_turns
import facts as fact_file
from faction_turns import COMPLEX, TurnError

FILE = "faction-plans.json"             # the decisions made and not played yet: {faction id: decision}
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

def plan(json_ops, faction: str, spec: Any) -> str:
    """Check a faction's decision and keep it until its turn is played. Returns the
    faction's name; raises TurnError with what to put right."""
    from factions import FactionManager, load
    fid = FactionManager(json_ops).key(faction)
    if not isinstance(spec, dict):
        raise TurnError("A decision is one JSON object: {\"action\": ..., \"power\": ..., \"success\": {...}, ...}.")
    fields = [f for f in faction_turns.FIELDS if f not in ("faction", "note")]
    if unknown := [k for k in spec if k not in (*fields, *CASES)]:
        raise TurnError(f"No field {', '.join(unknown)} (fields: {', '.join((*fields, *CASES))}).")
    action = {"faction": fid, **{k: spec[k] for k in fields if spec.get(k)}}
    kind = _checked(json_ops, action)["action"]
    decided = {case: _outcome(json_ops, spec[case], case) for case in CASES if spec.get(case)}
    if kind in COMPLEX and not all((decided.get(case) or {}).get("happens") for case in CASES):
        raise TurnError("Say beforehand what really happens in both cases: \"success\": {\"happens\": \"...\"}, "
                        "\"failure\": {\"happens\": \"...\"}.")
    if kind in SHOWS and not decided["success"].get("noticed"):
        raise TurnError(f"Somebody notices when a {kind} succeeds: add \"noticed\" to \"success\".")
    plans = json_ops.load_json(FILE) or {}
    json_ops.save_json(FILE, {**plans, fid: {"action": action, **decided}})
    return load(json_ops)[fid].get("name", fid)


def _checked(json_ops, action: dict[str, Any]) -> dict[str, Any]:
    """The action as the referee takes it (faction_turns.check); nobody is taken who is dead
    or with the character right now. Raises TurnError."""
    from entity_manager import is_dead, npcs_present
    checked = faction_turns.check(json_ops, [action])[0]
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
    noticed = raw.get("noticed") or []
    noticed = [_noticed(json_ops, item, case) for item in (noticed if isinstance(noticed, list) else [noticed])]
    return {k: v for k, v in {"happens": " ".join(str(raw.get("happens") or "").split()),
                              "noticed": noticed}.items() if v}


def _noticed(json_ops, raw: Any, case: str) -> dict[str, Any]:
    """What someone notices, checked: {"fact", "holders": [ids], "truth": "partial", if not so}."""
    from world_ids import WorldIds
    where = f"\"noticed\" in \"{case}\""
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

def play(json_ops, only: str | None = None, rng=None) -> list[str]:
    """Play the turn as decided: one faction's (`only`), or every faction's at once. Returns
    the lines for the GM: what someone noticed, and what fired."""
    import faction_rules
    from consequence_manager import fired_lines
    from factions import FactionManager, load
    rng = rng or random.Random()
    table, plans = load(json_ops), json_ops.load_json(FILE) or {}
    acting = [FactionManager(json_ops).key(only)] if only else list(table)
    names = {fid: row.get("name", fid) for fid, row in table.items()}
    ready = {fid: _ready(json_ops, plans.get(fid)) for fid in acting}
    if missing := [names[fid] for fid in acting if not ready[fid]]:
        raise TurnError(f"No decision yet from {', '.join(missing)}: {ask(missing)}, then run this again.")
    results = faction_turns.resolve(json_ops, list(ready.values()), rng)
    changed = faction_turns.carry_out(json_ops, results)
    paid = faction_rules.settle(json_ops, acting[0] if only else faction_rules.JOKER)
    json_ops.save_json(FILE, {fid: p for fid, p in plans.items() if fid not in acting})

    turn = _Turn(json_ops, names, changed["places"], (paid or {}).get("at", "").replace("T", " "), rng)
    drawn = f" ({turn.when})" if turn.when else ""
    whose = f"the turn of {names[acting[0]]}" if only else "a turn of every faction"
    lines = [f"[SUCCESS] Played {whose}{drawn}"]
    for r in results:
        lines += [] if only else [f"{names[r['faction']]}:"]
        lines += [f"  {line}" for line in turn.come_of(r, plans[r["faction"]])]
    fired = [c for kind in ("powers", "relations") for *_, more in changed[kind].values() for c in more]
    return lines + [line for c in turn.fired + fired for line in fired_lines(c)]


def _ready(json_ops, decided: dict[str, Any] | None) -> dict[str, Any] | None:
    """A decision's action, checked again: None if there is none, or the world has moved on
    and it can't be done any more. The GM isn't told what it was."""
    try:
        return _checked(json_ops, decided["action"]) if decided else None
    except ValueError:
        return None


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

    def come_of(self, r: dict[str, Any], decided: dict[str, Any]) -> list[str]:
        """Record what came of one faction's action. Returns what shows of it, a line each, and
        the id of what really happened."""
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
        lines += self._shows(r)
        behind = f"What really happened: {truth} {fact_file.SEAL}" if truth else ""
        if not lines:
            return [f"Nothing of it shows. {behind}".rstrip()]
        return lines + ([behind] if behind else [])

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
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as errors:
            fid = self.notes.add_fact(text, check=False, when=self.when or None, holders=holders, at=at,
                                      nowhere=not at, plots=[r["plot"]] if r.get("plot") else None, **more)
        if not fid:
            raise TurnError(errors.getvalue().replace("[ERROR] ", "").strip())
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
        clock = r.get("clock_after") or {}
        if clock and clock["current"] >= clock["max"]:
            lines.append(f"Its plan has succeeded: play out what it brings, then bash tools/gm-plot.sh complete "
                         f"\"{r['plot']}\" \"<what came of it>\" --next \"<the bigger plot that replaces it>\"")
        return lines
