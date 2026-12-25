#!/usr/bin/env python3
"""Bodies recover as game time passes, and the character's luck.

Every missing point comes back on a half-life: within a time Δt it does with
probability 1 − 2^(−Δt/T). That is memoryless, so one long time step and many short
ones give the same odds, and it works with whole numbers. It runs at every time step
(time_manager.py), never stops time, and what came back goes into the timeline.

- **Wounds:** a zone heals one box at a time, from the top down: a critical wound
  (3) becomes an injury, an injury (2) a bruise, a bruise (1) nothing. Half-lives
  before care: HALF_LIFE_DAYS. Time counts more with care, the factors multiplied:
  lying still (asleep, or in a hospital bed: `gm-time.sh advance … --rest`) ×2, first
  aid ×2, a doctor's treatment ×2 more (body.treat). A critical wound heals only
  after a doctor's treatment or first aid with a medpack or the like; without it, it
  stays critical. A destroyed zone never heals. The care ends when the zone has
  healed or is wounded again.
- **Everyone else** heals by the same rules, a companion above all, and rests when the
  character does. Whoever isn't with the character has their wounds seen to on their own, as
  by a doctor, and nothing is said of it.
- **Luck** (the character's alone): each spent point comes back on its own, half-life
  LUCK_HALF_LIFE_DAYS; rest doesn't speed it up.

The numbers are first guesses, to revise in play.
"""

import math
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

HALF_LIFE_DAYS = {1: 2, 2: 4, 3: 8}        # bruise, injured, critical; before care
LUCK_HALF_LIFE_DAYS = 7
REST, FIRST_AID, DOCTOR = 2, 2, 2          # how much faster the time counts
CRITICAL = 3


def _care_factor(part: dict[str, Any]) -> int:
    import body
    care = part.get("care") or []
    return (FIRST_AID if body.FIRST_AID in care else 1) * (DOCTOR if body.DOCTOR in care else 1)


def _can_heal(part: dict[str, Any]) -> bool:
    import body
    care = part.get("care") or []
    return part["wounds"] < CRITICAL or body.DOCTOR in care or body.SUPPLIED in care


def heal_zone(part: dict[str, Any], days: float, rng) -> int:
    """Let `days` of (care-weighted) time pass for one zone: one box after the other,
    each after an exponentially distributed wait (memoryless, so what is left of one
    step's wait isn't carried over). Returns how many boxes healed."""
    import body
    healed = 0
    while 0 < part["wounds"] < body.FLESH_BOXES and _can_heal(part):
        rate = math.log(2) / HALF_LIFE_DAYS[part["wounds"]]
        wait = rng.expovariate(rate)
        if wait > days:
            break
        days -= wait
        part["wounds"] -= 1
        healed += 1
    if not part["wounds"]:
        part.pop("care", None)
    return healed


def recover(json_ops, before, after, resting: bool = False, rng=None) -> list[str]:
    """Let the time from `before` to `after` pass for every body and the character's luck;
    saves the sheets. Returns what came back where the character sees it, a line each: theirs,
    then "<name>, left arm: …" for those who are with them."""
    from entity_manager import is_dead
    if before is None or after <= before:
        return []
    rng = rng or random
    days = (after - before).total_seconds() / 86400
    lines, sheet = [], json_ops.load_json("character.json") or {}
    if sheet and not is_dead(sheet):
        lines = _heal(sheet, days * (REST if resting else 1), rng) + _luck(sheet, days, rng)
        if lines:
            json_ops.save_json("character.json", sheet)
    return lines + _others(json_ops, days, resting, rng)


def _wounded(sheet: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """The zones with a wound that can heal."""
    import body
    return [(zone, part) for zone, part in ((sheet.get("body") or {}).get("zones") or {}).items()
            if 0 < part.get("wounds", 0) < body.FLESH_BOXES]


def _heal(sheet: dict[str, Any], days: float, rng) -> list[str]:
    """One body heals: "left arm: injured → bruised" for each zone that got better."""
    lines = []
    for zone, part in _wounded(sheet):
        was = part["wounds"]
        if heal_zone(part, days * _care_factor(part), rng):
            lines.append(f"{zone.replace('_', ' ')}: {_word(was)} → {_word(part['wounds'])}")
    return lines


def _others(json_ops, days: float, resting: bool, rng) -> list[str]:
    """Everyone else's wounds; the lines are of those who are with the character."""
    import body
    from entity_manager import is_dead, npcs_present
    npcs = json_ops.load_json("npcs.json") or {}
    hurt = {name: sheet for name, sheet in npcs.items()
            if isinstance(sheet, dict) and not is_dead(sheet) and _wounded(sheet)}
    if not hurt:
        return []
    overview = json_ops.load_json("campaign-overview.json") or {}
    where = (overview.get("player_position") or {}).get("current_location", "")
    here = npcs_present(npcs, where, overview.get("scene"))
    lines = []
    for name, sheet in hurt.items():
        if name in here:
            lines += [f"{name}, {line}" for line in _heal(sheet, days * (REST if resting else 1), rng)]
            continue
        for _, part in _wounded(sheet):
            part["care"] = [body.FIRST_AID, body.DOCTOR]
        _heal(sheet, days, rng)
    json_ops.save_json("npcs.json", npcs)
    return lines


def _word(wounds: int) -> str:
    return {0: "healed", 1: "bruised", 2: "injured", 3: "critical"}[wounds]


def _luck(sheet: dict[str, Any], days: float, rng) -> list[str]:
    luck = (sheet.get("stats") or {}).get("luck")
    if not isinstance(luck, dict):
        return []
    missing = int(luck.get("max", 0)) - int(luck.get("current", 0))
    if missing <= 0:
        return []
    chance = 1 - 2 ** (-days / LUCK_HALF_LIFE_DAYS)
    back = sum(1 for _ in range(missing) if rng.random() < chance)
    if not back:
        return []
    luck["current"] = int(luck["current"]) + back
    return [f"luck: {luck['current'] - back} → {luck['current']} of {luck['max']}"]
