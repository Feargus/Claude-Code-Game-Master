#!/usr/bin/env python3
"""What people are after now, and the next step they take (gm-npc.sh aim).

When a scene ends, its people go on living. The actor who has just played someone says what
they want now and what they do about it (.claude/agents/actor.md), so an aim comes from what
this person knows and has been through, never from the GM's plans. It is kept like an
attitude: a fact flagged `aim`, held by them alone, and the newest one counts. Their card
shows it to the GM, and their own view (mind.py) to whoever plays them next.

A step has a time, so it is a clock with one segment and the consequence waiting on it; the
aim's `clock` names it. It happens off-screen, unless it names the character: then time
stops for it. What comes of it is decided when it falls due. A new aim takes a step that
hasn't come yet away, and so does the person's death.

`parting` is the moment to ask: the party leaves people behind, or someone leaves the scene.
"""

import contextlib
import io
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import facts as fact_file
import sheet as sheet_mod
from entity_manager import is_dead, is_party_member

QUESTION = ("The scene is over. What do you want now, and what do you do about it in the days to "
            "come? One aim, one or two steps, and by when.")


def current(facts: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """{holder id: fact} for the newest aim of each person: the one that counts. Older ones
    stay as the record of what they were after before."""
    newest: dict[str, dict[str, Any]] = {}
    for f in facts:
        if f.get("aim") and f.get("holders"):
            who = f["holders"][0]
            if who not in newest or fact_file.number(f) > fact_file.number(newest[who]):
                newest[who] = f
    return newest


def step(json_ops, aim: dict[str, Any] | None) -> dict[str, str] | None:
    """The step of an aim that is still to come: {"clock", "by": its time in words, "what",
    "id": the consequence}, or None."""
    from threat_clocks import ThreatClockManager, outcomes
    clocks = json_ops.load_json("threat-clocks.json") or {}
    name = (aim or {}).get("clock") or ""
    clock = clocks.get(name)
    if not clock or int(clock.get("current", 0)) >= int(clock.get("max", 1)):
        return None
    waiting = outcomes(json_ops.load_json("consequences.json") or {}, clocks).get(name)
    if not waiting:
        return None
    return {"clock": name, "by": ThreatClockManager.due_text(clock).removeprefix(", due "),
            "what": waiting[0]["consequence"], "id": waiting[0]["id"]}


# ---------- a new aim ----------

def _base(json_ops) -> str:
    """The world-state folder of a campaign's JsonOperations, for the managers."""
    return str(Path(json_ops.world_state_dir).parent.parent)


def set_aim(ops, who: str, text: str, what: str = "", due_at=None,
            due_in: int | None = None, plots=None) -> dict[str, Any]:
    """Record what someone is after now and, with `what`, their next step, due at `due_at` or
    in `due_in` minutes. Returns {"who", "fact", "step" (as `step`, or None), "stops": whether
    time stops for it, "dropped": the step before that no longer comes}; raises ValueError
    and changes nothing."""
    from game_time import current_time
    from note_manager import NoteManager
    from plot_manager import resolve_plots
    from world_ids import WorldIds
    ids = WorldIds(ops)
    cid, error = ids.resolve_as(who, ("npc",))
    if error:
        raise ValueError(error)
    key = cid[len("npc:"):]
    sheet = (ops.load_json("npcs.json") or {})[key]
    text, what = " ".join(str(text or "").split()), " ".join(str(what or "").split())
    timed = due_at is not None or due_in is not None
    now = current_time(ops)
    if is_dead(sheet):
        raise ValueError(f"{key} is dead and wants nothing any more.")
    if len(text.split()) < 3:
        raise ValueError(f"An aim is a sentence, by name and in the third person, not \"{text}\".")
    if what and not timed:
        raise ValueError("A step needs a time: --due \"YYYY-MM-DD HH:MM\", or --due-in 2d.")
    if timed and not what:
        raise ValueError("A time is for a step: --step \"<what they do then>\".")
    if due_at is not None and now is not None and due_at <= now:
        raise ValueError(f"{due_at:%Y-%m-%d %H:%M} is past already: it is {now:%Y-%m-%d %H:%M}.")
    keys, errors = resolve_plots(ops, plots)
    if errors:
        raise ValueError(" ".join(errors))
    import antagonist
    if (against := antagonist.find(ops)) and against[1] == key and against[0] not in keys:
        keys.append(against[0])                 # what the antagonist does belongs to their plot
    dropped = drop_step(ops, cid)
    stops = "player" in ids.mentioned(what)
    clock = _start(_base(ops), key, sheet, text, what, keys, not stops,
                   due_at=due_at, due_in_minutes=due_in) if what else ""
    about = [cid, *(i for i in ids.mentioned(f"{text} {what}") if i != cid)]
    fid = NoteManager(_base(ops)).record_state("aim", cid, text, about, **({"clock": clock} if clock else {}),
                             **({"plots": keys} if keys else {}))
    return {"who": key, "fact": fid, "stops": bool(what) and stops, "dropped": dropped,
            "step": step(ops, fact_file.by_id(fact_file.load(ops), fid))}


def _start(world_state_dir: str, key: str, sheet: dict[str, Any], aim: str, what: str, plots: list[str],
           offscreen: bool, **due) -> str:
    """The step's clock, with the consequence it brings. Returns the clock's name."""
    from consequence_manager import ConsequenceManager
    from threat_clocks import ThreatClockManager
    clocks = ThreatClockManager(world_state_dir)
    name = _clock_name(key, sheet, clocks.get_clocks())
    clocks.add_clock(name, 1, text=aim, plots=plots or None, **due)
    said = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(said):
        made = ConsequenceManager(world_state_dir).add_consequence(
            what, trigger_type="on_clock", match=f"{name}:1", plots=plots or None, offscreen=offscreen)
    if not made:
        clocks.remove_clock(name)
        raise ValueError(said.getvalue().replace("[ERROR] ", "").strip())
    return name


def _clock_name(key: str, sheet: dict[str, Any], taken) -> str:
    """"Tolland's Aim", by the shortest name the story uses for them."""
    from threat_clocks import check_name
    short = min([key, *sheet_mod.aliases(sheet)], key=len)
    for name in (f"{short}'s Aim", f"{key.split()[-1]}'s Aim", f"{key.split()[-1][:20]}'s Aim 2"):
        with contextlib.suppress(ValueError):
            if check_name(name).lower() not in {t.lower() for t in taken}:
                return name
    raise ValueError(f"No name is free for the clock of {key}'s step.")


def drop_step(json_ops, cid: str) -> str:
    """Take away what someone was about to do, and its clock. Returns what no longer comes
    ('' if nothing was still to come)."""
    from threat_clocks import ThreatClockManager
    aim = current(fact_file.load(json_ops)).get(cid) or {}
    coming = step(json_ops, aim)
    if aim.get("clock"):
        ThreatClockManager(_base(json_ops)).remove_clock(aim["clock"])
    return coming["what"] if coming else ""


# ---------- whom to ask ----------

def _due(json_ops, names, party: bool = False) -> list[str]:
    """Those of `names` with whom something has happened since their last aim: alive, and
    unless `party` not in it, since a companion comes along."""
    facts, npcs = fact_file.load(json_ops), json_ops.load_json("npcs.json") or {}
    aims = current(facts)
    out = []
    for name in names:
        sheet, cid = npcs.get(name), f"npc:{name}"
        if not isinstance(sheet, dict) or is_dead(sheet) or (is_party_member(sheet) and not party):
            continue
        last = fact_file.number(aims.get(cid) or {})
        if any(fact_file.number(f) > last and {cid, "player"} <= set(f.get("holders") or [])
               and not fact_file.is_state(f) for f in facts):
            out.append(name)
    return out


def parting(json_ops, names, gone: bool = False) -> list[str]:
    """The [DO] line for people the party leaves behind, or (`gone`) who leave the scene; []
    if none of them has been through anything new."""
    return farewell(json_ops, _due(json_ops, names), gone)


def since(json_ops, names, number: int) -> list[str]:
    """Those of `names` who are alive and have no aim newer than the fact of that number."""
    aims, npcs = current(fact_file.load(json_ops)), json_ops.load_json("npcs.json") or {}
    return [name for name in names if name in npcs and not is_dead(npcs[name])
            and fact_file.number(aims.get(f"npc:{name}") or {}) <= number]


def farewell(json_ops, asked: list[str], gone: bool = False) -> list[str]:
    """The [DO] line to ask each of `asked`, and what else to ask whoever is badly hurt."""
    if not asked:
        return []
    who = " and ".join([", ".join(asked[:-1]), asked[-1]] if len(asked) > 1 else asked)
    verb = ("has gone" if len(asked) == 1 else "have gone") if gone else \
        ("stays behind" if len(asked) == 1 else "stay behind")
    return [f"[DO] {who} {verb}. Ask the actor of each who may come into the story again: "
            f"\"{QUESTION}\" Then, for each: {_record('<name>')}", *_badly_hurt(json_ops, asked)]


def ask(json_ops, name: str) -> list[str]:
    """The [DO] line for one person, whatever has happened since they were last asked."""
    return [f"[DO] Ask the actor of {name}: \"{QUESTION}\" Then: {_record(name)}", *_badly_hurt(json_ops, [name])]


def _record(name: str) -> str:
    return (f"bash tools/gm-npc.sh aim \"{name}\" \"<what they want>\" --step \"<what they do about it>\" "
            f"--due \"YYYY-MM-DD HH:MM\"")


def _badly_hurt(json_ops, names) -> list[str]:
    """What else to ask those with a critical wound: they decide what becomes of it, and
    chrome is how an enemy comes back stronger."""
    import body
    npcs = json_ops.load_json("npcs.json") or {}
    return [f"  {name}'s {part} is badly hurt; ask that too: \"Do you let your {part} heal, or have chrome put in "
            f"overnight, and what?\" If chrome: bash tools/gm-body.sh cyberware \"<what it is>\" {zone} 2 "
            f"{'--replaces ' if zone in body.LIMBS else ''}--effect \"<the one new thing it lets them do>\" --of \"{name}\""
            for name in names for zone in body.critical(npcs[name]) for part in [zone.replace("_", " ")]]


# ---------- showing ----------

def lines(json_ops, aim: dict[str, Any]) -> list[str]:
    """An aim and the step still to come, for the GM."""
    out = [f"{aim['fact']} ({aim['id']})"]
    if coming := step(json_ops, aim):
        out.append(f"  next, by {coming['by']}: {coming['what']} ({coming['id']})")
    return out


def everyone(json_ops) -> list[str]:
    """Everyone's aim, and who has been through something since theirs or has none yet."""
    npcs = json_ops.load_json("npcs.json") or {}
    out = []
    for cid, aim in current(fact_file.load(json_ops)).items():
        name = cid.partition(":")[2]
        if name in npcs and not is_dead(npcs[name]):
            first, *rest = lines(json_ops, aim)
            out += [f"{name}: {first}", *rest]
    if since := _due(json_ops, npcs, party=True):
        out.append(f"None yet, or something has happened since: {', '.join(since)}")
    return out or ["Nobody has an aim yet."]
