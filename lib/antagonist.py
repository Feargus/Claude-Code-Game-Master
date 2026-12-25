#!/usr/bin/env python3
"""The antagonist: the one person who works against the character on their own account.

An open plot of the kind `antagonist` with an NPC as its owner (gm-plot.sh add --kind
antagonist). There is never more than one, and it takes a reason: `because` names a recorded
fact about the character that this person holds, how the character wronged them, or why the
two can't both have their way. Someone who has only just come along has none.

Everyone else is asked what they want next when a scene with them ends (aims.py). The
antagonist is asked whenever the steps they named have played out, whether the character was
there or not: `next_step` is that reminder, given when the last one is resolved, as time
passes, and in the brief. Their steps belong to their plot, so the plot check covers them.
"""

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import facts as fact_file
import sheet as sheet_mod

KIND = "antagonist"


def find(json_ops) -> tuple[str, str] | None:
    """(their plot, their name), or None while there is no antagonist."""
    for key, plot in (json_ops.load_json("plots.json") or {}).items():
        if isinstance(plot, dict) and plot.get("kind") == KIND and (plot.get("status") or "open") == "open":
            kind, _, name = str(plot.get("owner") or "").partition(":")
            if kind == "npc":
                return key, name
    return None


def check(json_ops, owner: str, because: str) -> str:
    """Whether `owner` (an id) can be the antagonist `because` of a fact. Returns the fact's
    id; raises ValueError with what is missing."""
    from entity_manager import is_dead
    from factions import knows
    if found := find(json_ops):
        raise ValueError(f"{found[1]} is the antagonist, and there is never more than one. Once \"{found[0]}\" "
                         f"has ended (gm-plot.sh complete|fail), the place is free; until then, give this "
                         f"plot another kind.")
    npcs = json_ops.load_json("npcs.json") or {}
    kind, _, name = owner.partition(":")
    if kind != "npc":
        raise ValueError("The antagonist is a person: --owner \"<npc>\".")
    if is_dead(npcs.get(name) or {}):
        raise ValueError(f"{name} is dead.")
    fact = fact_file.by_id(fact_file.load(json_ops), str(because or "").strip())
    why = (f"--because names a recorded fact about the character that {name} holds: how the character "
           f"wronged them, or why the two can't both have their way. Without one, they aren't the antagonist.")
    if not fact:
        raise ValueError(why)
    if fact_file.is_state(fact) or not knows(owner, fact.get("holders"), npcs) \
            or "player" not in (fact.get("about") or []):
        raise ValueError(f"{fact['id']} is no such reason. {why}")
    return fact["id"]


def next_step(json_ops) -> list[str]:
    """The [DO] line to ask the antagonist for their next step: when none is to come and the
    last one has played out, unless they are in the scene and act for themselves."""
    import aims
    from entity_manager import is_dead, npcs_present
    found = find(json_ops)
    if not found:
        return []
    plot, name = found
    npcs = json_ops.load_json("npcs.json") or {}
    if is_dead(npcs.get(name) or {}):
        return [f"[DO] {name}, the antagonist, is dead: bash tools/gm-plot.sh fail \"{plot}\" "
                f"\"<what came of it>\""]
    overview = json_ops.load_json("campaign-overview.json") or {}
    position = overview.get("player_position") or {}
    here = position.get("current_location", "") if isinstance(position, dict) else ""
    aim = aims.current(fact_file.load(json_ops)).get(f"npc:{name}")
    if name in npcs_present(npcs, here, overview.get("scene")) or aims.steps(json_ops, aim) \
            or _playing_out(json_ops, aim):
        return []
    player = sheet_mod.name(json_ops.load_json("character.json") or {}) or "the character"
    return [f"[DO] {name}, the antagonist, has no next step. Ask their actor: \"You are {name}. <Where and "
            f"when; what came of your last step, as far as you know.> What do you do next against {player}? "
            f"One or two steps, and by when.\" Then: bash tools/gm-npc.sh aim \"{name}\" \"<what they want now>\" "
            f"--step \"<what they do next>\" --due \"YYYY-MM-DD HH:MM\" [--step \"<the second>\" --due \"...\"]"]


def _playing_out(json_ops, aim: dict[str, Any] | None) -> bool:
    """Whether a step of the aim has fallen due and isn't resolved yet."""
    from aims import step_clocks
    from threat_clocks import clock_of
    theirs = step_clocks(aim)
    return any(c.get("fired") and any(clock_of(t)[0] in theirs for t in c.get("triggers") or [])
               for c in (json_ops.load_json("consequences.json") or {}).get("active", []))


def view(json_ops, name: str, player: str) -> list[str]:
    """What the antagonist's actor reads about it (mind.py); [] for anyone else."""
    found = find(json_ops)
    if not found or found[1] != name:
        return []
    plot = (json_ops.load_json("plots.json") or {})[found[0]]
    why = fact_file.by_id(fact_file.load(json_ops), plot.get("because") or "") or {}
    return [f"You work against {player}, for reasons of your own: {plot.get('goal', '')}",
            *([f"Why: {why['fact']}"] if why.get("fact") else [])]
