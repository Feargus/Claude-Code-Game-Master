#!/usr/bin/env python3
"""A faction's plan. The agent who decides for a faction (.claude/agents/faction.md) makes it, from
what the faction knows and where it stands (its view: mind.py): the first one when the campaign
opens, or when a new faction comes up, and a new one whenever the last has succeeded or failed.
It hands the plan to the script:

    bash tools/gm-faction.sh plan "The Tallow Court" <<'EOF'
    {"name": "Ferry Rights", "goal": "Every ferry on the river pays the Tallow Court.",
     "plan": "The Tallow Court buys up the ferrymen's debts through a draper, ...", "steps": 3,
     "signs": [{"after": 1, "fact": "A draper pays good money for old debts.", "truth": "partial"}],
     "then": "Every ferry on the river belongs to the Tallow Court or pays it."}
    EOF

The script makes everything that belongs to a faction's plot, or nothing:

- the plot, which follows the last one that ended;
- its plan clock: each successful action for it is a step (faction_turns.py);
- the plan itself, how the faction means to get there: a fact of its own, sealed (facts.shown);
- the signs: what others hear when that many steps are done, a fact of theirs from then on;
- what has changed once it has worked, which everyone learns when the clock is full.

So the GM reads what a faction is after, what would come of it and what will be heard on the
way, and can judge when the character has put it out of reach. How the faction goes about it,
the GM doesn't know, and can't let slip.
"""

import contextlib
import io
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import facts as fact_file
from faction_decisions import noticed
from faction_turns import TurnError, base_folder

TEXTS = {"name": "what the plan is called, one to three words", "goal": "what it is after, a line",
         "plan": "how it means to get there", "then": "what has changed for everyone once it has worked"}
FIELDS = (*TEXTS, "steps", "signs")
STEPS = range(2, 7)


def own(json_ops, fid: str, ended: bool = False) -> list[str]:
    """The names of a faction's open plots; with `ended`, of those that are over, oldest first."""
    plots = {key: plot for key, plot in (json_ops.load_json("plots.json") or {}).items()
             if plot.get("owner") == f"faction:{fid}" and ((plot.get("status") or "open") != "open") == ended}
    return sorted(plots, key=lambda key: plots[key].get("ended_at", ""))


def wanted(json_ops) -> list[str]:
    """The factions that have no plan, once the campaign is open: each is asked for one."""
    import factions
    if not (json_ops.load_json("campaign-overview.json") or {}).get("opened"):
        return []
    return [fid for fid in factions.known(json_ops) if not own(json_ops, fid)]


def after(json_ops, key: str) -> list[str]:
    """What the end of a faction's plot asks of the GM: to have the faction make its next plan, and
    first, when it has failed, to see that the faction knows how, since its agent has nothing else
    to go by."""
    import faction_rules
    plot = (json_ops.load_json("plots.json") or {})[key]
    fid = str(plot.get("owner") or "").partition("faction:")[2]
    if fid not in wanted(json_ops):
        return []
    return (_what_it_knows(json_ops, fid, key) if plot["status"] == "failed" else []) + faction_rules.owed_lines(json_ops)


def _what_it_knows(json_ops, fid: str, key: str) -> list[str]:
    from factions import known, knows
    facts = [f for f in fact_file.load(json_ops) if key in (f.get("plots") or []) and not fact_file.is_state(f)
             and knows(f"faction:{fid}", f.get("holders"), {})]
    newest = f"The newest in this plot: {facts[-1]['id']} {fact_file.shown(facts[-1])}" if facts else "In this plot: nothing."
    return [f"[CHECK] Does {known(json_ops)[fid].get('name', fid)} know how it ended? Its agent goes by what the faction "
            f"knows. {newest}",
            f"  If that doesn't say it: bash tools/gm-note.sh \"<what they know of it>\" --holders faction:{fid} "
            f"--plot \"{key}\""]


# ---------- the plan ----------

def write(json_ops, raw_faction, spec: Any) -> str:
    """Check the plan that a faction makes, and record all that belongs to it. Returns the
    faction's name; raises TurnError with what to put right, and then nothing is recorded."""
    import factions
    fid = factions.FactionManager(json_ops).key(raw_faction)
    name = factions.known(json_ops)[fid].get("name", fid)
    if have := own(json_ops, fid):
        raise TurnError(f"{name} has a plan already, \"{have[0]}\". It makes a new one when that one has ended.")
    plan = _checked(json_ops, spec)
    with json_ops.all_or_nothing():
        _record(json_ops, fid, plan)
    return name


def _checked(json_ops, spec: Any) -> dict[str, Any]:
    """The plan with its texts tidied, or TurnError with everything that is wrong with it."""
    if isinstance(spec, list) or (isinstance(spec, dict) and "action" in spec):
        raise TurnError("That is what it does in a turn, not a plan: bash tools/gm-faction.sh decide \"<name>\".")
    if not isinstance(spec, dict):
        raise TurnError("A plan is one JSON object: {\"name\": ..., \"goal\": ..., \"plan\": ..., \"steps\": ..., "
                        "\"signs\": [...], \"then\": ...}.")
    unknown = [k for k in spec if k not in FIELDS]
    problems = [f"No field {', '.join(unknown)} (fields: {', '.join(FIELDS)})."] if unknown else []
    plan = {k: " ".join(str(spec.get(k) or "").split()) for k in TEXTS}
    problems += [f"Give \"{k}\": {what}." for k, what in TEXTS.items() if not plan[k]]
    if plan["name"]:
        problems += _taken(json_ops, plan["name"])
    if spec.get("steps") not in STEPS:
        problems.append(f"\"steps\" is how many successful actions it takes, {STEPS[0]} to {STEPS[-1]}.")
        raise TurnError(" ".join(problems))
    plan["steps"] = spec["steps"]
    try:
        plan["signs"] = [_sign(json_ops, raw, plan["steps"]) for raw in spec.get("signs") or [None]]
    except TurnError as error:
        problems.append(str(error))
    if problems:
        raise TurnError(" ".join(problems))
    return plan


def _taken(json_ops, name: str) -> list[str]:
    """Why a plan can't be called this: its plot and its clock share the name for good."""
    from plot_manager import PlotError, PlotManager
    from threat_clocks import check_name
    from world_ids import find_clock
    try:
        check_name(name)
    except ValueError:
        return ["\"name\" is short: one to three words, at most 30 characters, without a colon."]
    try:
        PlotManager(base_folder(json_ops)).new_key(name)
        free = not find_clock(json_ops.load_json("threat-clocks.json") or {}, name)
    except PlotError:
        free = False
    return [] if free else [f"Something is called \"{name}\" already, or nearly so: choose another name."]


def _sign(json_ops, raw: Any, steps: int) -> dict[str, Any]:
    """One sign: after how many steps, and what someone notices then."""
    if not isinstance(raw, dict) or raw.get("after") not in range(1, steps):
        raise TurnError(f"\"signs\" is a list of what others hear on the way, at least one: {{\"after\": <1 to {steps - 1}, "
                        f"how many steps are done by then>, \"fact\": \"<what they hear>\", \"truth\": \"partial|wrong\"}}.")
    return {"after": raw["after"], **noticed(json_ops, {k: v for k, v in raw.items() if k != "after"}, "\"signs\"")}


def _record(json_ops, fid: str, plan: dict[str, Any]) -> None:
    """The plot, its clock, the sealed plan and what waits on the way and at the end. What it
    involves is what the texts that the GM can read name."""
    from consequence_manager import ConsequenceManager
    from note_manager import NoteManager
    from plot_manager import PlotManager
    from threat_clocks import ThreatClockManager
    from world_ids import WorldIds
    base, key, me = base_folder(json_ops), plan["name"], f"faction:{fid}"
    said = " ".join([plan["goal"], plan["then"], *(sign["fact"] for sign in plan["signs"])])
    involves = [cid for cid in WorldIds(json_ops).mentioned(said) if cid.startswith(("npc:", "location:", "faction:")) and cid != me]
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as errors:
        PlotManager(base).add(key, plan["goal"], owner=me, kind="background", involves=involves,
                              follows=next(reversed(own(json_ops, fid, ended=True)), ""))
        ThreatClockManager(base).add_clock(key, plan["steps"], advance_on="event", plots=[key])
        truth = NoteManager(base).add_fact(plan["plan"], check=False, holders=[me], nowhere=True, plots=[key],
                                           sealed=True, news=False)
        waits = [(sign["after"], sign["fact"], {"holders": sign["holders"], **(
            {"truth": sign["truth"], "version_of": truth} if sign.get("truth") else {})}) for sign in plan["signs"]]
        made = [ConsequenceManager(base).add_consequence(
            text, trigger_type="on_clock", match=f"{key}:{step}", effects=[{"type": "fact", **fact}], plots=[key], offscreen=True)
            for step, text, fact in [*waits, (plan["steps"], plan["then"], {"holders": ["public"]})]]
    if not truth or not all(made):
        raise TurnError(errors.getvalue().replace("[ERROR] ", "").strip() or "The plan could not be recorded.")
