"""What a roll (skill_contest.py) does to counters (rule_counter.py) by itself, in the same step.

**A contest over several rolls** (--part-of): a chase, a hack while somebody traces it, an argument
before the council. The qualities of its rolls add up, seen from the character's side, until one side
is ENOUGH ahead. The first roll never decides it: everyone gets to see how it goes, and to try something
else. It is a counter for the moment, held by the world and hidden. Its first roll makes it, with what
each end brings; the roll that decides it takes it away again:

    {"name": "Roof chase", "block": "counter", "contest": true, "held_by": ["world"], "known": false,
     "range": [-10, 10], "start": 0, "summary": "...", "when": "...",
     "results": [{"from": 10, "text": "over the canal and gone"},
                 {"from": -10, "to": -10, "text": "cornered on the last roof"}]}

So a consequence can wait for a value on the way (on_rule: "Roof chase:-5").

**What a try takes** (--active-cost, --reactive-cost): mana, charge, ammunition. The side that pays
holds the counter, or the world does. Where there isn't enough, nothing is rolled.
"""

from typing import Any

import world_rules
from rule_common import RulesError

# How far ahead one side has to be to win a contest over several rolls: as far as makes a single
# success a clean one (the gm-skills skill, "Narrate by quality").
ENOUGH = 10

NOTHING = "Nothing was rolled."


# ---------- a contest over several rolls ----------

def part_of(json_ops, args, active: dict[str, Any], reactive: dict[str, Any]) -> dict[str, Any] | None:
    """The contest over several rolls that this roll belongs to, checked and not yet saved, or None:
    {"rule", "new", "before": how it stands, "ours": the character's side of the roll}."""
    if not args.part_of:
        if args.won or args.lost:
            raise RulesError(f"--won and --lost are the two ends of a contest over several rolls: name it too, "
                             f"--part-of \"<name>\". {NOTHING}")
        return None
    rule = _running(json_ops, args.part_of)
    if rule and (args.won or args.lost):
        raise RulesError(f"{rule['name']} is running already, and its ends are settled: leave --won and --lost out. If "
                         f"it has broken off: gm-rule.sh remove \"{rule['name']}\". {NOTHING}")
    new = rule is None
    rule = rule or _begun(json_ops, args.part_of, args.won, args.lost)
    return {"rule": rule, "new": new, "before": _stands(json_ops, rule),
            "ours": "reactive" if _is_ours(json_ops, reactive) and not _is_ours(json_ops, active) else "active"}


def _running(json_ops, raw: str) -> dict[str, Any] | None:
    name = " ".join(raw.split()).lower()
    return next((r for r in world_rules.own_rules(json_ops) if r.get("contest") and r["name"].lower() == name), None)


def _begun(json_ops, raw: str, won: str | None, lost: str | None) -> dict[str, Any]:
    """The counter of a contest that begins with this roll."""
    if not (won and lost):
        running = ", ".join(f"\"{r['name']}\"" for r in world_rules.own_rules(json_ops) if r.get("contest"))
        raise RulesError(f"No contest \"{raw}\" is running{f' (but {running})' if running else ''}. A new one begins with "
                         f"what each end brings: --won \"<if the character's side wins>\" --lost \"<if it loses>\". {NOTHING}")
    if any(r["name"].lower() == " ".join(raw.split()).lower() for r in world_rules.rules(json_ops)):
        raise RulesError(f"\"{raw}\" is one of the world's rules: the contest needs a name of its own. {NOTHING}")
    return world_rules.check_rule({
        "name": raw, "block": "counter", "contest": True, "held_by": "world", "known": False,
        "range": [-ENOUGH, ENOUGH], "start": 0,
        "summary": f"A contest over several rolls, seen from the character's side: won at {ENOUGH:+d}, lost at {-ENOUGH:+d}.",
        "when": "Every roll that belongs to it moves it by itself (gm-skill-contest.sh --part-of).",
        "results": [{"from": ENOUGH, "text": won}, {"from": -ENOUGH, "to": -ENOUGH, "text": lost}]})


def _stands(json_ops, rule: dict[str, Any]) -> int:
    return int(world_rules.entry(json_ops, rule, "world")["value"])


def _is_ours(json_ops, side: dict[str, Any]) -> bool:
    """Whether a side of a roll is the character's: they themselves, or a companion."""
    from entity_manager import is_party_member
    from world_ids import WorldIds
    if side.get("is_player") or "dc" in side:
        return bool(side.get("is_player"))
    npc = WorldIds(json_ops).resolve_as(side["name"], ("npc",))[0].partition(":")[2]
    return bool(npc) and is_party_member((json_ops.load_json("npcs.json") or {}).get(npc))


def lost_by_a_hair(contest: dict[str, Any]) -> int:
    """The quality, as the active side rolls it, with which the character's side loses by a single point:
    there, and not at a single lost roll, their luck holds them up (never at the first, which can't lose it)."""
    return -ENOUGH - contest["before"] if contest["ours"] == "active" else ENOUGH + contest["before"]


def count(json_ops, contest: dict[str, Any], quality: int) -> dict[str, Any]:
    """Add a roll's quality. Returns {"name", "before", "after", "over": won, lost or "", "lines"}."""
    rule, gained = contest["rule"], quality if contest["ours"] == "active" else -quality
    if contest["new"]:
        world_rules.define(json_ops, rule)
        gained = max(1 - ENOUGH, min(ENOUGH - 1, gained))
    report = world_rules.change(json_ops, rule["name"], by=gained, cause="a roll")
    before, after = report["before"], report["after"]
    over = {ENOUGH: "won", -ENOUGH: "lost"}.get(after, "")
    if over:
        said = [f"[DO] {rule['name']} is {over}: {_brings(rule, over)}"]
        world_rules.remove(json_ops, rule["name"])
    else:
        said = [f"[NOTE] {rule['name']}: {before:+d} → {after:+d}, not decided yet (won at {ENOUGH:+d}, lost at {-ENOUGH:+d})"]
    return {"name": rule["name"], "before": before, "after": after, "over": over,
            "lines": said + world_rules._fired_lines(report["fired"], "  ")}


def _brings(rule: dict[str, Any], over: str) -> str:
    return rule["results"][0 if over == "won" else 1]["text"]


def running_line(json_ops, rule: dict[str, Any]) -> str:
    """A contest over several rolls that isn't decided yet, in the brief."""
    return (f"{rule['name']}, a contest over several rolls that isn't decided yet: {_stands(json_ops, rule):+d}. At {ENOUGH:+d} it is "
            f"won ({_brings(rule, 'won')}), at {-ENOUGH:+d} lost ({_brings(rule, 'lost')}). Its next roll takes "
            f"--part-of \"{rule['name']}\" (gm-skills)")


# ---------- what a try takes ----------

def costs(json_ops, args, active: dict[str, Any], reactive: dict[str, Any]) -> list[dict[str, Any]]:
    """What the sides pay for this roll, checked and not yet taken: [{"rule", "holder", "by"}]."""
    return [_cost(json_ops, side, raw, amount) for side, given in ((active, args.active_cost), (reactive, args.reactive_cost))
            for raw, amount in given or []]


def _cost(json_ops, side: dict[str, Any], raw: str, amount: str) -> dict[str, Any]:
    if amount[:1] not in ("+", "-") or not amount[1:].isdigit():
        raise RulesError(f"What a try takes is written as a change: -3, or +1 where it makes something grow, not "
                         f"'{amount}'. {NOTHING}")
    rule, by = world_rules.counter(json_ops, raw), int(amount)
    holder = "world" if rule["held_by"] == ["world"] else _payer(json_ops, rule, side)
    value = int(world_rules.entry(json_ops, rule, holder)["value"])
    if value + by < rule["range"][0]:
        raise RulesError(f"{rule['name']} ({world_rules.holder_name(json_ops, holder)}) is at {value}, and this takes {-by}: "
                         f"there isn't enough. {NOTHING}")
    return {"rule": rule["name"], "holder": holder, "by": by}


def _payer(json_ops, rule: dict[str, Any], side: dict[str, Any]) -> str:
    if "dc" in side:
        raise RulesError(f"{side['label']} is a difficulty, nobody who could pay with {rule['name']}. {NOTHING}")
    return world_rules.resolve_holder(json_ops, rule, "player" if side.get("is_player") else f"npc:{side['name']}")


def pay(json_ops, costs: list[dict[str, Any]]) -> list[str]:
    """Take what the roll costs. Returns the lines: how each counter stands now, and what that brings."""
    return [line for cost in costs for line in world_rules.change_lines(json_ops, world_rules.change(
        json_ops, cost["rule"], cost["holder"], by=cost["by"], cause="what a roll takes"))]
