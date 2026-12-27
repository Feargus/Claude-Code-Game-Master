#!/usr/bin/env python3
"""Jobs and asks: what the faction bag gives the character to do.

A **job** is a faction's: one of each faction's tokens is a job token (`job:<id>`). Drawn, it
is owed, and the agent who decides for the faction (.claude/agents/faction.md) writes the
offer, from what the faction knows and how it stands with the character: a complex action for
its plan, what they are told, what it pays, who brings it, by when, and what they aren't told.

    bash tools/gm-faction.sh job lazarus write <<'EOF'
    {"action": "take", "power": "Covert", "who": "Fen",
     "asks": "Bring Fen to the back door of the clinic. He is behind on his payments.",
     "pays": "Three hundred, on the spot.", "by": "a call from a clinic number", "due_in": "2d",
     "hides": "Fen has seen who pays the clinic.",
     "success": {"happens": "..."}, "failure": {"happens": "..."}}
    EOF

It waits in faction-decisions.json for a moment that fits (a day at most: faction_rules.let_pass).
`job <id> offer` makes it: a time clock, `<id> job`, runs to the deadline, which the character
knows. The offer is a fact of the faction's, so that whoever of its people brings it knows it,
and what the character isn't told is another, sealed (facts.shown). Then one of:

    job <id> done       the character did it: it counts as the faction's success (its
                        plan clock moves one segment), and Standing with it +1
    job <id> failed     the character failed, or the deadline passed (the clock's
                        consequence says so): Standing −1, and the faction does it itself
    job <id> refused    the character said no: the faction does it itself, at once

What it does itself is what it had decided for that case, rolled and recorded like a turn
(faction_decisions.py). `job <id> wanted`: the character asks a faction for work, and it owes an
offer now.

An **ask** is a person's: the bag holds 4 `people` tokens and 2 blanks more, a
faction's share. Drawn, it is owed; `gm-faction.sh ask` draws one person at random from
everyone with an attitude toward the character (hostile ones too, and the party), living, and
their actor says what they want and how they go about it. It stays owed (`who` on the token)
until something has happened between the two, or a day has passed. A favour is a beat;
anything larger is a small side plot.
"""

import contextlib
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import faction_decisions
import faction_rules
import faction_turns
import factions

OUTCOMES = ("done", "failed", "refused")
STANDING_STEP = 1
TOLD = {"asks": "what the character is told they want done", "pays": "what they get for it",
        "by": "who brings it, and how", "due_in": "a deadline they are told: \"2d\", \"6h\", \"1w\""}
HIDES = "hides"         # what they aren't told; may be left out


class JobError(ValueError):
    """A job or ask that can't be played. The message says how to fix it."""


def _clock_name(fid: str) -> str:
    return f"{fid} job"


def _base(json_ops) -> str:
    from rule_effects import _base as base
    found = base(json_ops)
    if found is None:
        raise JobError("Not the active campaign: jobs are played in the active campaign.")
    return found


def _name(json_ops, fid: str) -> str:
    return factions.known(json_ops).get(fid, {}).get("name", fid)


def _player(json_ops) -> str:
    return faction_turns.character(json_ops)


# ---------- the offer ----------

def write(json_ops, raw_faction, spec: Any) -> str:
    """Check the offer of the job a faction owes, and keep it for a moment that fits. Returns
    the faction's name; raises JobError with what to put right."""
    from time_manager import TimeError, parse_duration
    fid = factions.FactionManager(json_ops).key(raw_faction)
    name = _name(json_ops, fid)
    if fid not in faction_rules.jobs_owed(json_ops):
        raise JobError(f"{name} has no job to give at the moment.")
    if not isinstance(spec, dict):
        raise JobError('An offer is one JSON object: {"action": ..., "asks": ..., "pays": ..., "by": ..., "due_in": ...}.')
    told = {k: " ".join(str(spec.get(k) or "").split()) for k in (*TOLD, HIDES)}
    if missing := [f"\"{k}\" ({what})" for k, what in TOLD.items() if not told[k]]:
        raise JobError(f"An offer says {', '.join(missing)}.")
    try:
        parse_duration(told["due_in"])
    except (ValueError, TimeError) as error:
        raise JobError(f'"due_in": {error}') from error
    if spec.get("action") not in faction_turns.COMPLEX:
        raise JobError(f"A job is a complex action ({', '.join(faction_turns.COMPLEX)}), not {spec.get('action')}.")
    try:
        decided = faction_decisions.decision(json_ops, fid, {k: v for k, v in spec.items() if k not in told}, funds=False)
    except faction_turns.TurnError as error:
        raise JobError(str(error)) from error
    written = json_ops.load_json(faction_decisions.FILE) or {}
    json_ops.save_json(faction_decisions.FILE, {**written, faction_rules.job_kind(fid): {
        **decided, **{k: v for k, v in told.items() if v}}})
    return name


def offer(json_ops, raw_faction) -> list[str]:
    """Make the offer a faction has written: its deadline runs from now. Returns the lines."""
    from game_time import STORED_FORMAT, current_time
    from threat_clocks import ThreatClockManager
    from time_manager import parse_duration
    fid = factions.FactionManager(json_ops).key(raw_faction)
    name, kind = _name(json_ops, fid), faction_rules.job_kind(fid)
    table, written = factions.load(json_ops), json_ops.load_json(faction_decisions.FILE) or {}
    if job := table[fid].get("job"):
        raise JobError(f"{name} has a job out already ({job['asks']}): gm-faction.sh job {fid} done|failed|refused first.")
    if fid not in faction_rules.jobs_owed(json_ops):
        raise JobError(f"{name} has no job to give now. If the character asks it for work: bash tools/gm-faction.sh "
                       f"job {fid} wanted")
    if kind not in written:
        raise JobError(f"{name} hasn't written its offer yet: {faction_decisions.ask([name])}, then run this again.")
    now = current_time(json_ops)
    if now is None:
        raise JobError("The campaign has no game time yet (gm-time.sh set).")
    job = written.pop(kind)
    with contextlib.redirect_stdout(sys.stderr):
        clock = ThreatClockManager(_base(json_ops)).add_clock(
            _clock_name(fid), 1, advance_on="time", due_in_minutes=parse_duration(job["due_in"]),
            text=f"{name}'s job for the character: {job['asks']}",
            consequence=f"The deadline for {name}'s job has passed: bash tools/gm-faction.sh job {fid} failed")
    when = clock.get("due_at", "").replace("T", " ")
    known = _faction_fact(json_ops, fid, f"{name} has a job for {_player(json_ops)}. What they are told: {job['asks']} "
                          f"It pays: {job['pays']} Who brings it: {job['by']} The deadline: {when}.")
    hidden = _faction_fact(json_ops, fid, job.pop(HIDES, ""), sealed=True)
    table[fid]["job"] = {**job, "offered_at": now.strftime(STORED_FORMAT), "due_at": clock.get("due_at", ""),
                         **({"hidden": hidden} if hidden else {})}
    json_ops.save_json(factions.FILE, table)
    json_ops.save_json(faction_decisions.FILE, written)
    faction_rules.settle(json_ops, kind)
    lines = [f"[SUCCESS] {name} has a job for {_player(json_ops)}. It comes: {job['by']}",
             f"  They are told: {job['asks']}", f"  It pays: {job['pays']}",
             f"  The deadline, which they know: {when} (clock {_clock_name(fid)})",
             f"  In the faction's terms: {_describe(job['action'])}",
             f"  The faction's people know it ({known}), so whoever brings it is played by their actor. Once "
             f"{_player(json_ops)} has heard it: bash tools/gm-note.sh tell {known} player"]
    if hidden:
        lines.append(f"  What they aren't told: {hidden} [SEALED] (when {_player(json_ops)} looks into it, first: "
                     f"bash tools/gm-note.sh open {hidden})")
    return [*lines, f"  How it ends: bash tools/gm-faction.sh job {fid} done|failed|refused"]


def _faction_fact(json_ops, fid: str, text: str, sealed: bool = False) -> str:
    """Something the faction, and so each of its people, knows. Its id, '' without a text."""
    import io

    from note_manager import NoteManager
    if not text:
        return ""
    with contextlib.redirect_stdout(io.StringIO()):
        return NoteManager(_base(json_ops)).add_fact(text, check=False, holders=[f"faction:{fid}"], nowhere=True, sealed=sealed)


def wanted(json_ops, raw_faction) -> list[str]:
    """The character asks a faction for work: it owes an offer now. Returns what to do."""
    fid = factions.FactionManager(json_ops).key(raw_faction)
    if factions.load(json_ops)[fid].get("job"):
        raise JobError(f"{_name(json_ops, fid)} has a job out already.")
    if fid not in faction_rules.jobs_owed(json_ops):
        faction_rules.owe(json_ops, faction_rules.job_kind(fid))
    return faction_rules.owed_lines(json_ops) + faction_rules.offer_lines(json_ops)


def _describe(action: dict[str, Any]) -> str:
    head = faction_turns.NAMES[action["action"]]
    if action.get("who"):
        head += f": {str(action['who']).partition(':')[2] or action['who']}"
    return " ".join([head] + [f"{word} {action[key]}" for key, word in
                              (("rival", "against"), ("at", "at"), ("asset", "for")) if action.get(key)])


def job_lines(json_ops, fid: str) -> list[str]:
    """A faction's job out, for its card."""
    job = factions.load(json_ops).get(fid, {}).get("job")
    if not job:
        return []
    return [f"  Job out for the character: {job['asks']} It pays: {job['pays']} Due {job.get('due_at', '?').replace('T', ' ')}; "
            f"came by: {job['by']}"]


# ---------- how it ended ----------

def outcome(json_ops, raw_faction, result: str, rng=None) -> list[str]:
    """How the job ended: done, failed (or the deadline passed) or refused."""
    from threat_clocks import ThreatClockManager
    if result not in OUTCOMES:
        raise JobError(f"A job ends {', '.join(OUTCOMES)}, not {result!r}.")
    fid = factions.FactionManager(json_ops).key(raw_faction)
    table = factions.load(json_ops)
    job = table[fid].pop("job", None)
    if not job:
        raise JobError(f"{_name(json_ops, fid)} has no job out (gm-faction.sh job {fid} offer).")
    json_ops.save_json(factions.FILE, table)
    with contextlib.redirect_stdout(sys.stderr):
        ThreatClockManager(_base(json_ops)).remove_clock(_clock_name(fid))
    name = _name(json_ops, fid)
    if result == "done":
        lines = [f"[SUCCESS] {_player(json_ops)} did {name}'s job: {_describe(job['action'])}"]
        lines += _plan_step(json_ops, fid, job["action"])
        lines += _standing(json_ops, fid, +STANDING_STEP, f"did {name}'s job")
        return [*lines, "  Record what they did as facts (gm-note.sh beat): the truth for those who saw it, "
                        "versions for the others."]
    lines = [f"[SUCCESS] {name}'s job was {'refused' if result == 'refused' else 'not done'}: {name} does it itself."]
    if result == "failed":
        lines += _standing(json_ops, fid, -STANDING_STEP, f"failed {name}'s job")
    return lines + faction_decisions.do_now(json_ops, fid, job, rng)


def _plan_step(json_ops, fid: str, action: dict[str, Any]) -> list[str]:
    """The plan clock one segment on, as a faction's own success would move it."""
    if action.get("plot", "").lower() == faction_turns.NO_PLOT:
        return []
    plot, clock = faction_turns.plan_of(json_ops, {**action, "faction": fid}, f"the job ({fid})")
    if not clock:
        return []
    after = faction_turns.advance(json_ops, clock) or {}
    from consequence_manager import fired_lines
    return [f"  Its plan {plot} is one step closer: clock {clock} at {after.get('current')}/{after.get('max')}",
            *(line for c in after.get("fired") or [] for line in fired_lines(c)),
            *(f"  {line}" for line in faction_decisions.succeeded(plot, after))]


def _standing(json_ops, fid: str, by: int, why: str) -> list[str]:
    import world_rules
    try:
        report = world_rules.change(json_ops, world_rules.STANDING, f"faction:{fid}", by=by,
                                    cause=why)
    except world_rules.RulesError:
        return ["  (this world has no Standing rule: nothing to change)"]
    return [f"  Standing of {_name(json_ops, fid)}: {report.get('before')} → {report.get('after')}"]


# ---------- asks ----------

def askers(json_ops) -> list[str]:
    """Everyone who could ask: the living NPCs with an attitude toward the character,
    hostile ones and the party included."""
    import facts as fact_file
    from entity_manager import is_dead
    from note_manager import current_attitudes
    npcs = json_ops.load_json("npcs.json") or {}
    held = current_attitudes(fact_file.load(json_ops))
    names = [holder.partition(":")[2] for (holder, about) in held
             if about == "player" and holder.startswith("npc:")]
    return sorted({n for n in names if isinstance(npcs.get(n), dict) and not is_dead(npcs[n])})


def ask(json_ops, rng=None, again: bool = False) -> list[str]:
    """One person, drawn at random, wants something of the character: what, their actor says. The
    same one until it has been brought; `again`: someone else instead, once."""
    import facts as fact_file
    import rule_bag
    queue = faction_rules.owed(json_ops)
    i = next((i for i, o in enumerate(queue) if o["kind"] == faction_rules.PEOPLE and
              not faction_rules.brought(json_ops, o)), None)
    if i is None:
        raise JobError("Nobody wants anything of the character at the moment.")
    token = queue[i]
    if again and token.get("again"):
        raise JobError(f"Somebody else was drawn already: {token['who']}.")
    if again or not token.get("who"):
        people = [name for name in askers(json_ops) if name != token.get("who")]
        if not people:
            raise JobError("Nobody has an attitude toward the character yet, so nobody can ask "
                           "(gm-npc.sh attitude \"<npc>\" \"<adjectives>\").")
        newest = max((fact_file.number(f) for f in fact_file.load(json_ops)), default=0)
        token = {**token, "who": (rng or random).choice(people), "after": newest, **({"again": True} if again else {})}
        rule_bag.set_owed(json_ops, faction_rules.BAG, "world", [*queue[:i], token, *queue[i + 1:]],
                          f"{token['who']} wants something of the character")
    who, player = token["who"], _player(json_ops)
    return [f"[DO] {who} wants something of {player}. Ask their actor: \"You are {who}. <Where you are, and when.> There "
            f"is something you want of {player}, and you mean to get it. What is it, what would you give for it, and how "
            f"do you go about it: in person, by a message, by a call?\" Bring it as they say, at the next quiet moment.",
            f"  A favour is a beat; anything larger is a small side plot: bash tools/gm-plot.sh add \"<short name>\" "
            f"--kind side --owner \"{who}\" --goal \"<what they want>\"",
            *([] if token.get("again") else ["  If it can't fit, draw someone else once: bash tools/gm-faction.sh ask --again"])]
