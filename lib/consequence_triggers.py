"""What a consequence can wait for (consequence_manager.py). Each kind of trigger has here how its
match is checked when the consequence is made (CHECKS), and how it reads (WORDS).

on_location, on_npc and on_time are states: `reason_now` compares them with the scene on every
move, entrance and step of time. The others are events, which fire once, inside the command that
makes them happen (ConsequenceManager.fire_event). on_fact is the GM's: semantic recall names the
consequences a recorded fact may trigger (recall_notes.py), and the GM fires one by hand. A
trigger either matches or it doesn't; there is no word matching.
"""

import re
from datetime import datetime
from typing import Any

import facts as fact_file
import sites
from game_time import STORED_FORMAT

# ---------- checking a match ----------


def _an_id(trigger: str, kinds: tuple[str, ...], what: str):
    """The check of a match that is an id (world_ids.py): the kinds it may be, and what it matches."""
    def check(json_ops, match: str) -> str:
        from world_ids import WorldIds
        cid, error = WorldIds(json_ops).resolve_as(match, kinds)
        if error:
            raise ValueError(f"{trigger}: {error} It matches {what}.")
        return cid
    return check


def _a_time_of_day(_json_ops, match: str) -> str:
    from time_manager import all_hours, hours_of
    if not hours_of(match):
        raise ValueError(f"on_time matches a time-of-day word, which means its hours on the game clock "
                         f"({all_hours()}), not '{match}'. For a deadline at a date and time, use a clock: "
                         f"gm-clock.sh add \"<name>\" 1 --due \"YYYY-MM-DD HH:MM\" --consequence \"<what happens>\"")
    return match


LEARNS = ('on_learn matches "<who> learns <fact id>" or "<who> learns about <id>", e.g. "npc:Wren learns f42", '
          '"street learns about player", "anyone learns f17"')


def _someone_learning(json_ops, match: str) -> str:
    """"<who> learns <fact id>" or "<who> learns about:<id>". <who> is a holder id (player,
    npc:<name>, street, public) or `anyone`; the fact exists, or the id is of any kind, places too."""
    from world_ids import WorldIds
    parts = re.split(r"\s+learns\s+", str(match).strip(), maxsplit=1, flags=re.IGNORECASE)
    if len(parts) != 2 or not all(parts):
        raise ValueError(LEARNS)
    ids, (who, what) = WorldIds(json_ops), parts
    who, error = ("anyone", "") if who.lower() == "anyone" else ids.resolve_holder(who)
    if error:
        raise ValueError(f"on_learn: {error}")
    if about := re.match(r"about[\s:]+(.+)$", what, flags=re.IGNORECASE):
        cid, error = ids.resolve(about.group(1))
        if error:
            raise ValueError(f"on_learn: {error}")
        return f"{who} learns about:{cid}"
    if not fact_file.by_id(fact_file.load(json_ops), what):
        raise ValueError(f"on_learn: no fact '{what}'. {LEARNS}")
    return f"{who} learns {what}"


def _a_clock(json_ops, match: str) -> str:
    """"clock:<name>:<segment>" for "<clock>", which means when it is full, or "<clock>:<segment>",
    a sign on the way. A clock that doesn't exist yet counts if a waiting consequence starts it."""
    from world_ids import WorldIds, find_clock
    name, segment = str(match).strip(), None
    head, colon, tail = name.rpartition(":")
    if colon and tail.strip().isdigit():
        name, segment = head.strip(), int(tail)
    cid, error = WorldIds(json_ops).resolve_as(name, ("clock",))
    key = cid.partition(":")[2]
    if not key:
        starting = _starting(json_ops)
        key = find_clock(starting, name)
        if not key:
            also = f" Waiting to start: {', '.join(starting)}." if starting else ""
            raise ValueError(f"on_clock matches a clock's short name, or \"<name>:<segment>\". {error}{also} "
                             f"Create it first (gm-clock.sh add).")
    last = int(_segments(json_ops, key))
    segment = last if segment is None else segment
    if not 1 <= segment <= last:
        raise ValueError(f"Clock '{key}' has segments 1 to {last}, not {segment}.")
    return f"clock:{key}:{segment}"


def _starting(json_ops) -> dict[str, dict[str, Any]]:
    """The clocks that waiting consequences start when they fire, by name."""
    found: dict[str, dict[str, Any]] = {}
    for c in (json_ops.load_json("consequences.json") or {}).get("active", []):
        for e in c.get("effects") or []:
            if e.get("type") == "start_clock":
                found.setdefault(e["name"], {"max": int(e.get("segments", 1)), "text": e.get("text")})
    return found


def _segments(json_ops, clock: str) -> int | None:
    """How many segments a clock has, or will have once it is started; None if there is none."""
    if json_ops is None:
        return None
    found = (json_ops.load_json("threat-clocks.json") or {}).get(clock) or _starting(json_ops).get(clock)
    return found.get("max", 1) if found else None


def _a_rule_value(json_ops, match: str) -> str:
    from rule_effects import on_rule_target
    return on_rule_target(json_ops, match)


CHECKS = {
    "on_location": _an_id("on_location", ("location",), "a known place; add a new one with gm-location.sh add"),
    "on_npc": _an_id("on_npc", ("npc",), "a known NPC; create a new one with gm-npc.sh create"),
    "on_time": _a_time_of_day,
    "on_fact": lambda _json_ops, match: match,                 # free text, for the GM to judge
    "on_death": _an_id("on_death", ("player", "npc"),
                       "the player or a known NPC; create a new one with gm-npc.sh create"),
    "on_clock": _a_clock,
    "on_learn": _someone_learning,
    "on_rule": _a_rule_value,
}
TYPES = tuple(CHECKS)


def checked(json_ops, trigger: dict[str, str]) -> dict[str, str]:
    """A trigger with its match in the form it is stored and compared in; raises ValueError."""
    kind, match = trigger.get("type"), trigger.get("match")
    if kind not in CHECKS:
        raise ValueError(f"Unknown trigger type '{kind}'. Use one of: {', '.join(TYPES)}")
    if not match:
        raise ValueError(f"Trigger {kind} needs a --match value.")
    return {**trigger, "match": CHECKS[kind](json_ops, match)}


# ---------- comparing it with the scene ----------

def reason_now(trigger: dict[str, str], now: dict[str, Any]) -> str:
    """Why a state trigger matches now, in words, or ''. `now`: the scene, with the place (a site's
    trigger matches in each of its locations: sites.at), the NPCs present and the game time (its
    word: "noon" is 11:00 to 12:59)."""
    kind, match = trigger["type"], str(trigger["match"]).lower()
    if kind == "on_location" and now.get("location") and sites.at(now["location"], match):
        return trigger_words(trigger)
    if kind == "on_npc" and match in {f"npc:{name}".lower() for name in now.get("present_npcs") or []}:
        return trigger_words(trigger)
    if kind == "on_time" and (word := _time_word(now)) and match.strip() == word.lower():
        return trigger_words({"type": kind, "match": word})
    return ""


def _time_word(now: dict[str, Any]) -> str:
    """The time-of-day word now, or '' in a campaign without a game time."""
    from time_manager import derive_time_of_day
    stored = now.get("game_time")
    return derive_time_of_day(datetime.strptime(stored, STORED_FORMAT)) if stored else ""


# ---------- how it reads ----------

def _name(json_ops, holder: str) -> str:
    from world_rules import holder_name
    return holder_name(json_ops, holder)


def _clock_words(match: str, json_ops) -> str:                 # clock:<name>:<segment>
    key, _, segment = match.partition(":")[2].rpartition(":")
    last = _segments(json_ops, key)
    return f"clock {key} at {segment}" + (f"/{last}" if last else "")


def _time_words(match: str, _json_ops) -> str:
    from time_manager import hours_of
    return f"it is {match} ({hours_of(match)})"


def _learn_words(match: str, json_ops) -> str:                 # <who> learns <fact>, or about:<id>
    who, _, what = match.partition(" learns ")
    if what.startswith("about:"):
        what = f"about {_name(json_ops, what[6:])}"
    return f"{'anyone' if who == 'anyone' else _name(json_ops, who)} learns {what}"


def _rule_words(match: str, json_ops) -> str:                  # <rule>:<value>@<holder>
    head, _, holder = match.partition("@")
    rule, _, value = head.rpartition(":")
    whose = f" of {_name(json_ops, holder)}" if holder and holder != "world" else ""
    return f"{rule}{whose} {'at' if value.lstrip('-').isdigit() else 'is'} {value}"


WORDS = {
    "on_location": lambda match, _json_ops: f"at {match.partition(':')[2] or match}",
    "on_npc": lambda match, json_ops: f"{_name(json_ops, match)} is here",
    "on_time": _time_words,
    "on_death": lambda match, json_ops: f"{_name(json_ops, match)} dies",
    "on_clock": _clock_words,
    "on_learn": _learn_words,
    "on_rule": _rule_words,
}


def trigger_words(trigger: dict[str, str], json_ops=None) -> str:
    """One trigger in words, as short as it goes and the same words as the reason it fires with:
    "clock Sealing at 2/3", "at The Saffron House", "Wren is here", "it is dusk (19–21)",
    "Wren dies", "the street learns f12", "Hunger of Ilaria at 4"; an on_fact trigger is its own
    text. Without json_ops a holder is named by its key."""
    kind, match = trigger.get("type"), str(trigger.get("match", "")).strip()
    return WORDS[kind](match, json_ops) if kind in WORDS else match
