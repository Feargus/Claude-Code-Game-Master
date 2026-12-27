"""How a faction regards the player's character, judged by the faction itself.

The number is the world rule `Standing`: −5 an enemy, 0 a stranger, +5 one of its own; with the
police it is the heat. The agent who decides for a faction (.claude/agents/faction.md) judges it by
what the faction knows of the character, once the scene in which it learned something is over. So
what nobody saw costs nothing until it comes out, and what is forgotten fades: the number goes
back to its resting point by itself (rule_time.py). The agent hands in:

    bash tools/gm-faction.sh regard "The Tallow Court" <<'EOF'
    {"by": -3, "toward": -1,
     "line": "Vessa Morne took the green ledger. Nobody of ours opens a door to her.",
     "deed": {"triggers": [{"type": "on_location", "match": "The Tin Loft"}],
              "shows": "Two men sit on the stairs below her door, and one of them gets up.",
              "happens": "The Tallow Court sent two bailiffs to get the green ledger back."}}
    EOF

- `line`: what the faction's people are told of the character. They go by it: their actors know it
  (mind.py), and it stands on the faction's card (cards.py).
- `toward`: another resting point, for what will still count in a year.
- `deed`: from −3 and from +3 on, what the faction does about them unasked. It is a consequence,
  sealed until it goes off, one at a time. It says what the faction sets out to do, never how it ends.

It waits in faction-decisions.json and takes effect with the turns (`gm-faction.sh turn`), so that
the GM reads what it sets off; while a campaign is made, at once. The faction's record keeps
(`regard`, factions.json) the line, the number as it last judged it, and the facts it has weighed.

What a faction learns of the character is what its people report, which is theirs to decide
(aims.py), and what it sees where it has eyes (`may_have_seen`).
"""

from typing import Any

import facts as fact_file
from faction_decisions import FILE
from faction_turns import TurnError, base_folder, character

FIELDS = ("by", "toward", "line", "deed")
DEED = ("triggers", "shows", "happens", "noticed")
FAR = 3                       # from here on, either way, a faction acts of its own accord


# ---------- how it stands ----------

def rule(json_ops) -> dict[str, Any] | None:
    """The rule `Standing`, if this world has it."""
    import world_rules
    try:
        return world_rules.find_rule(json_ops, world_rules.STANDING)
    except world_rules.RulesError:
        return None


def standing(json_ops, fid: str) -> int | None:
    """The number, as it is now; None in a world without the rule."""
    import world_rules
    found = rule(json_ops)
    return world_rules.entry(json_ops, found, f"faction:{fid}").get("value") if found else None


def last(json_ops, fid: str) -> dict[str, Any]:
    """How the faction judged the last time: {"line", "standing", "weighed"}, {} if it never has."""
    import factions
    return factions.known(json_ops).get(fid, {}).get("regard") or {}


def waiting(json_ops, fid: str) -> dict[str, Any] | None:
    """The deed on its way, if there is one."""
    active = (json_ops.load_json("consequences.json") or {}).get("active", [])
    return next((c for c in active if c.get("owner") == f"faction:{fid}" and not c.get("fired")), None)


def side(value: int | None) -> int:
    """−1 for an enemy, +1 for a friend, 0 between them."""
    return 0 if value is None or abs(value) < FAR else 1 if value > 0 else -1


# ---------- when it judges ----------

def to_weigh(json_ops, fid: str) -> list[dict[str, Any]]:
    """What the faction knows about the character and hasn't weighed yet. What the scene that is still
    running has brought waits: it is weighed as a whole when it is over. A fact that doesn't name
    them ("a woman with a chrome arm") leaves the faction nobody to hold it against."""
    from factions import knows
    from world_ids import WorldIds
    done, scene = set(last(json_ops, fid).get("weighed") or []), (json_ops.load_json("campaign-overview.json") or {}).get("scene")
    until = (scene or {}).get("after", float("inf"))
    new = [f for f in fact_file.load(json_ops) if "player" in (f.get("about") or []) and f["id"] not in done
           and fact_file.number(f) <= until and not fact_file.is_state(f) and knows(f"faction:{fid}", f.get("holders"), {})]
    ids = WorldIds(json_ops) if new else None
    return [f for f in new if "player" in ids.mentioned(f["fact"])]


def judges(json_ops, fid: str) -> bool:
    """Whether it is time that it judges the character: it has learned something about them, the number has
    moved since the last time, or its people haven't been told yet what to make of them. What everyone
    knows and isn't about the faction it weighs when it is asked for something else."""
    now, before, me = standing(json_ops, fid), last(json_ops, fid), f"faction:{fid}"
    return now is not None and bool(now != before.get("standing", 0) or (now and not before.get("line"))
                                    or any(me in (*f["holders"], *f["about"]) for f in to_weigh(json_ops, fid)))


def unjudged(json_ops) -> list[str]:
    """The factions that are to judge the character and haven't handed it in."""
    import factions
    from sheet import name
    if rule(json_ops) is None or not name(json_ops.load_json("character.json") or {}):
        return []
    written = json_ops.load_json(FILE) or {}
    return [fid for fid in factions.known(json_ops) if _kind(fid) not in written and judges(json_ops, fid)]


def handed_in(json_ops) -> list[str]:
    """The factions whose judgement waits to take effect."""
    import factions
    written = json_ops.load_json(FILE) or {}
    return [fid for fid in factions.known(json_ops) if _kind(fid) in written]


def _kind(fid: str) -> str:
    return f"regard:{fid}"


# ---------- the judgement ----------

def write(json_ops, raw_faction, spec: Any) -> str:
    """Check how a faction regards the character now, and keep it until it takes effect. Returns the
    faction's name; raises TurnError with what to put right."""
    import factions
    from begin import begun
    fid = factions.FactionManager(json_ops).key(raw_faction)
    name, found = factions.known(json_ops)[fid].get("name", fid), rule(json_ops)
    if found is None:
        raise TurnError("This world has no Standing: there is nothing to judge.")
    if not isinstance(spec, dict) or set(spec) - set(FIELDS):
        raise TurnError("Hand in one JSON object: {\"by\": <how much it changes, 0 if nothing does>, \"line\": \"<what "
                        "its people are told of them>\"}, with \"toward\" and \"deed\" where they fit.")
    given, now = _numbers(found, spec, standing(json_ops, fid) or 0)
    before = last(json_ops, fid)
    given["line"] = " ".join(str(spec.get("line") or "").split())
    if now and not given["line"] and (now != before.get("standing", 0) or not before.get("line")):
        raise TurnError(f"They stand at {now:+d} with it now: say in \"line\" what its people are told of them.")
    if spec.get("deed"):
        if not begun(json_ops):
            raise TurnError("The story hasn't begun yet, so there is no deed yet: leave it out.")
        if not side(now):
            raise TurnError(f"A deed is for an enemy or a friend, from −{FAR} or +{FAR} on. This leaves them at {now:+d}.")
        given["deed"] = _deed(json_ops, fid, spec["deed"])
    given["weighed"] = [f["id"] for f in to_weigh(json_ops, fid)]
    json_ops.save_json(FILE, {**(json_ops.load_json(FILE) or {}), _kind(fid): given})
    if not begun(json_ops):
        take_effect(json_ops)
    return name


def _numbers(found: dict[str, Any], spec: dict[str, Any], value: int) -> tuple[dict[str, Any], int]:
    """({"by", "toward"}, checked, and where they leave the number)."""
    from rule_common import is_int
    (low, high), by, toward = found["range"], spec.get("by", 0), spec.get("toward")
    if not is_int(by):
        raise TurnError("\"by\" is a whole number: how much the faction's regard changes, 0 if it doesn't.")
    if toward is not None and not (found.get("rate") and is_int(toward) and low <= toward <= high):
        raise TurnError(f"\"toward\" is where the number comes back to by itself, a whole number from {low} to {high}; "
                        "leave it out if that stays as it is.")
    return {"by": by, **({"toward": toward} if toward is not None else {})}, max(low, min(high, value + by))


def _deed(json_ops, fid: str, raw: Any) -> dict[str, Any]:
    """What it does about them, as the consequence it becomes (add_consequence)."""
    import weave
    if not isinstance(raw, dict) or set(raw) - set(DEED):
        raise TurnError(f"\"deed\" is an object with {', '.join(DEED)}.")
    try:
        return {**weave.waits(json_ops, raw, {"holders": [f"faction:{fid}"]}), "owner": f"faction:{fid}"}
    except ValueError as error:
        raise TurnError(f"\"deed\": {error}") from error


# ---------- taking effect ----------

def take_effect(json_ops) -> list[str]:
    """What the factions have handed in takes effect: the number moves, their people are told, and what
    they do about the character is on its way. Returns the lines for the GM, [] if nothing was handed in."""
    import factions
    from cli_output import in_words
    names, lines, judged = factions.known(json_ops), [], handed_in(json_ops)
    for fid in judged:
        with json_ops.all_or_nothing():
            written = json_ops.load_json(FILE) or {}
            given = written.pop(_kind(fid))
            json_ops.save_json(FILE, written)
            lines += _judged(json_ops, fid, given)
    who = in_words(names[fid].get("name", fid) for fid in judged)
    return [f"How {who} regard{'s' if len(judged) == 1 else ''} {character(json_ops)} now:", *lines] if judged else []


def _judged(json_ops, fid: str, given: dict[str, Any]) -> list[str]:
    import factions
    import rule_time
    import world_rules
    from begin import begun
    from faction_rules import rests_there
    holder, old, before = f"faction:{fid}", last(json_ops, fid), standing(json_ops, fid)
    report = world_rules.change(json_ops, world_rules.STANDING, holder, by=given["by"],
                                cause="the faction's own judgement") if given["by"] else None
    if report:
        report["gm"] = {}                           # what it does about them is its own to decide
    now = standing(json_ops, fid)
    if "toward" in given:
        rule_time.set_rate(json_ops, world_rules.STANDING, holder, toward=given["toward"])
    elif not begun(json_ops):
        rests_there(json_ops, world_rules.STANDING, holder, now)
    table = factions.load(json_ops)
    line = given["line"] or (old.get("line", "") if now else "")
    table[fid]["regard"] = {"standing": now, "line": line, "weighed": [*(old.get("weighed") or []), *given["weighed"]]}
    json_ops.save_json(factions.FILE, table)
    _send(json_ops, fid, given.get("deed"), still=side(now) == side(old.get("standing")))
    lines = world_rules.change_lines(json_ops, report, "  ") if report else \
        [f"  {table[fid].get('name', fid)}: {before:+d}, as before" if before else f"  {table[fid].get('name', fid)}: 0, a stranger"]
    return lines + ([f"    Its people are told: {given['line']}"] if given["line"] else [])


def _send(json_ops, fid: str, deed: dict[str, Any] | None, still: bool) -> None:
    """A new deed on its way, in place of the one that waits; `still`: that one fits as before."""
    import contextlib
    import io

    from consequence_manager import ConsequenceManager
    from weave import let_go
    if (deed or not still) and (old := waiting(json_ops, fid)):
        let_go(json_ops, [old["id"]])
    if deed:
        with contextlib.redirect_stdout(io.StringIO()):
            ConsequenceManager(base_folder(json_ops)).add_consequence(**deed)


def weigh(json_ops, fid: str, ids: list[str]) -> None:
    """These facts the faction needn't judge the character by: they are its own doing."""
    import factions
    table = factions.load(json_ops)
    row = table[fid].setdefault("regard", {})
    row["weighed"] = [*(row.get("weighed") or []), *(i for i in ids if i)]
    json_ops.save_json(factions.FILE, table)


def went_off(json_ops, deed: dict[str, Any]) -> str:
    """A deed has just gone off: how the GM plays it, in a line."""
    import factions
    fid = deed["owner"].partition(":")[2]
    weigh(json_ops, fid, deed.get("recorded") or [])
    name = factions.known(json_ops)[fid].get("name", fid)
    return (f"this is what {name} sets out to do, not how it ends: play it like any intention, and roll if somebody stands "
            f"against it. What comes of it, {name} learns if somebody gets back to them: bash tools/gm-note.sh tell <id>... faction:{fid}")


def forget(json_ops) -> None:
    """Somebody else is the player's character now: a stranger to every faction."""
    import factions
    import world_rules
    from weave import let_go
    if not factions.has_file(json_ops):
        return
    table, state = factions.load(json_ops), world_rules.load_state(json_ops)
    let_go(json_ops, [deed["id"] for fid in table if (deed := waiting(json_ops, fid))])
    for fid, row in table.items():
        row.pop("regard", None)
        state.get(f"faction:{fid}", {}).pop(world_rules.STANDING, None)
    json_ops.save_json(factions.FILE, table)
    world_rules.save_state(json_ops, state)


# ---------- what it sees by itself ----------

def may_have_seen(json_ops, place: str, after: int | None) -> list[str]:
    """When the party leaves a place, a [CHECK] for each faction with eyes there, if the scene (the facts
    since `after`, the newest when it began) has brought something about the character that the
    faction doesn't know. What one of its people there knows is theirs to report (aims.py)."""
    import factions
    import sites
    names, npcs, lines = factions.known(json_ops), json_ops.load_json("npcs.json") or {}, []
    new = [f for f in fact_file.load(json_ops) if after is not None and fact_file.number(f) > after and "player" in (f.get("about") or [])
           and f.get("at") and sites.at(f["at"], sites.site_of(place)) and not f.get("sealed") and not fact_file.is_state(f)]
    for fid, _ in factions.eyes(json_ops, f"location:{place}") if new else ():
        its_own = [f"npc:{name}" for name, _ in factions.members(npcs, fid)]
        ids = [f["id"] for f in new if not factions.knows(f"faction:{fid}", f.get("holders"), npcs) and not {*its_own} & {*(f.get("holders") or [])}]
        if ids:
            lines.append(f"[CHECK] {names.get(fid, {}).get('name', fid)} has eyes at {sites.site_of(place)}. What could be seen there of "
                         f"{', '.join(ids)}, it knows: bash tools/gm-note.sh tell <id>... faction:{fid}")
    return lines
