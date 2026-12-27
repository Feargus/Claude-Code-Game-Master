"""What people are after now, and the one or two steps they take next (gm-npc.sh aim).

When a scene ends, its people go on living. The actor who has just played someone says what
they want now and what they do about it (.claude/agents/actor.md), so an aim comes from what
this person knows and has been through, never from the GM's plans. It is kept like an
attitude: a fact flagged `aim`, held by them alone, and the newest one counts. Their card
shows it to the GM, and their own view (mind.py) to whoever plays them next.

A step has a time, so it is a clock with one segment and the consequence waiting on it; the
aim's `clock` names the first, its `then` the second. It happens off-screen, unless it names
the character: then time stops for it. What comes of it is decided when it falls due. A new
aim takes the steps that haven't come yet away, and so does the person's death.

`parting` is the moment to ask: the party leaves people behind, or someone leaves the scene.
Whoever belongs to a faction is asked then, too, what they tell it of the character: so a
faction learns what its people want it to learn, and the character can still stop them.
Telling is a step like any other (`reports`), and off-screen.
"""

import contextlib
import io
from pathlib import Path
from typing import Any

import facts as fact_file
import sheet as sheet_mod
from cli_output import in_words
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


def step_clocks(aim: dict[str, Any] | None) -> list[str]:
    """The clocks of an aim's steps, come already or not."""
    return [name for name in ((aim or {}).get("clock"), (aim or {}).get("then")) if name]


def steps(json_ops, aim: dict[str, Any] | None) -> list[dict[str, str]]:
    """The steps of an aim that are still to come, the next one first: {"clock", "by": its time
    in words, "what", "id": the consequence} for each."""
    from threat_clocks import ThreatClockManager, outcomes
    clocks = json_ops.load_json("threat-clocks.json") or {}
    waiting = outcomes(json_ops.load_json("consequences.json") or {}, clocks)
    theirs = {name: clocks[name] for name in step_clocks(aim) if name in clocks and name in waiting}
    return [{"clock": name, "by": ThreatClockManager.due_text(clock).removeprefix(", due "),
             "what": waiting[name][0]["consequence"], "id": waiting[name][0]["id"]}
            for name, clock in ThreatClockManager.by_urgency(theirs)]


# ---------- a new aim ----------

def _base(json_ops) -> str:
    """The world-state folder of a campaign's JsonOperations, for the managers."""
    return str(Path(json_ops.world_state_dir).parent.parent)


def set_aim(ops, who: str, text: str, planned=(), plots=None, reports=None) -> dict[str, Any]:
    """Record what someone is after now and the one or two steps they take: `planned`, (what they
    do, when: a time, or how many minutes from now) for each; `reports`: what they tell in a step,
    {its number, from 0: (fact ids, who learns them)}. Returns {"who", "fact", "steps" (as
    `steps`), "stops": those that time stops for, by consequence, "dropped": what they were about
    to do and no longer do}; raises ValueError and changes nothing."""
    from game_time import current_time
    from note_manager import NoteManager
    from plot_manager import resolve_plots
    from world_ids import WorldIds
    ids = WorldIds(ops)
    cid = ids.one(who, "npc")
    key = cid[len("npc:"):]
    sheet = (ops.load_json("npcs.json") or {})[key]
    text, planned = " ".join(str(text or "").split()), _checked(planned, current_time(ops))
    if is_dead(sheet):
        raise ValueError(f"{key} is dead and wants nothing any more.")
    if len(text.split()) < 3:
        raise ValueError(f"An aim is a sentence, by name and in the third person, not \"{text}\".")
    keys, errors = resolve_plots(ops, plots)
    if errors:
        raise ValueError(" ".join(errors))
    tells = {n: _tells(ops, cid, *what) for n, what in (reports or {}).items()}
    import antagonist
    if (against := antagonist.find(ops)) and against[1] == key and against[0] not in keys:
        keys.append(against[0])                 # what the antagonist does belongs to their plot
    dropped = drop_steps(ops, cid)
    with_character = [what for n, (what, _) in enumerate(planned) if n not in tells and "player" in ids.mentioned(what)]
    names: list[str] = []
    for _ in planned:
        names.append(_clock_name(key, sheet, [*(ops.load_json("threat-clocks.json") or {}), *names], names))
    for n, (name, (what, when)) in enumerate(zip(names, planned, strict=True)):
        _start(_base(ops), name, text, what, when, keys, offscreen=what not in with_character, effects=tells.get(n))
    about = [cid, *(i for i in ids.mentioned(" ".join([text, *(what for what, _ in planned)])) if i != cid)]
    fid = NoteManager(_base(ops)).record_state("aim", cid, text, about, **dict(zip(("clock", "then"), names, strict=False)),
                                               **({"plots": keys} if keys else {}))
    coming = steps(ops, fact_file.by_id(fact_file.load(ops), fid))
    return {"who": key, "fact": fid, "steps": coming, "dropped": dropped,
            "stops": [s["id"] for s in coming if s["what"] in with_character]}


def _checked(planned, now) -> list[tuple[str, Any]]:
    """The steps, tidied; ValueError if one won't do."""
    out = [(" ".join(str(what or "").split()), when) for what, when in planned or ()]
    if len(out) > 2:
        raise ValueError(f"One or two steps, not {len(out)}: what comes after them is decided when they have come.")
    if any(not what or when is None for what, when in out):
        raise ValueError("Each step needs its time, and each time its step: --step \"<what they do>\" --due "
                         "\"YYYY-MM-DD HH:MM\" (or --due-in 2d), in the same order.")
    for _, when in out:
        if not isinstance(when, int) and now is not None and when <= now:
            raise ValueError(f"{when:%Y-%m-%d %H:%M} is past already: it is {now:%Y-%m-%d %H:%M}.")
    return out


def _tells(ops, cid: str, facts, holders) -> list[dict[str, Any]]:
    """What someone tells in a step, as effects of its consequence; ValueError if they can't."""
    from consequence_effects import checked
    from factions import knows
    if not facts or not holders:
        raise ValueError("What they tell and who learns it go together: --tell <fact id>... --to <holder>..., after the --step.")
    known, npcs = {f["id"]: f.get("holders") for f in fact_file.load(ops)}, ops.load_json("npcs.json") or {}
    effects = [checked(ops, {"type": "tell", "fact": fact, "holders": list(holders), "by": cid}) for fact in facts]
    if unknown := [e["fact"] for e in effects if not knows(cid, known[e["fact"]], npcs)]:
        raise ValueError(f"{cid.partition(':')[2]} doesn't know {', '.join(unknown)}, and can't tell it.")
    return effects


def _start(world_state_dir: str, name: str, aim: str, what: str, when, plots: list[str], offscreen: bool,
           effects: list[dict[str, Any]] | None = None) -> None:
    """A step's clock, with the consequence it brings."""
    from consequence_manager import ConsequenceManager
    from threat_clocks import ThreatClockManager
    clocks = ThreatClockManager(world_state_dir)
    due = {"due_in_minutes": when} if isinstance(when, int) else {"due_at": when}
    clocks.add_clock(name, 1, text=aim, plots=plots or None, **due)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            ConsequenceManager(world_state_dir).add_consequence(
                what, trigger_type="on_clock", match=f"{name}:1", plots=plots or None, offscreen=offscreen, effects=effects)
    except ValueError:
        clocks.remove_clock(name)
        raise


def _clock_name(key: str, sheet: dict[str, Any], taken, first=()) -> str:
    """"Tolland's Aim", by the shortest name the story uses for them; "Tolland's Aim 2" for the
    second step, after the `first`."""
    from threat_clocks import check_name
    short, last = min([key, *sheet_mod.aliases(sheet)], key=len), key.split()[-1]
    for name in (*(f"{name} 2" for name in first), *(() if first else (f"{short}'s Aim", f"{last}'s Aim")),
                 f"{last[:20]}'s Aim 2", f"{last[:20]}'s Aim 3"):
        with contextlib.suppress(ValueError):
            if check_name(name).lower() not in {t.lower() for t in taken}:
                return name
    raise ValueError(f"No name is free for the clock of {key}'s step.")


def drop_steps(json_ops, cid: str) -> str:
    """Take away what someone was about to do, and its clocks. Returns what no longer comes
    ('' if nothing was still to come)."""
    from consequence_manager import sentence
    from threat_clocks import ThreatClockManager
    aim = current(fact_file.load(json_ops)).get(cid)
    coming = " ".join(sentence(s["what"]) for s in steps(json_ops, aim))
    for name in step_clocks(aim):
        ThreatClockManager(_base(json_ops)).remove_clock(name)
    return coming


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
    who = in_words(asked)
    verb = ("has gone" if len(asked) == 1 else "have gone") if gone else \
        ("stays behind" if len(asked) == 1 else "stay behind")
    return [f"[DO] {who} {verb}. Ask the actor of each who may come into the story again: "
            f"\"{QUESTION}\" Then, for each: {_record('<name>')}", *_to_their_side(json_ops, asked), *_badly_hurt(json_ops, asked)]


def ask(json_ops, name: str) -> list[str]:
    """The [DO] line for one person, whatever has happened since they were last asked."""
    return [f"[DO] Ask the actor of {name}: \"{QUESTION}\" Then: {_record(name)}", *_to_their_side(json_ops, [name]),
            *_badly_hurt(json_ops, [name])]


def _record(name: str) -> str:
    return (f"bash tools/gm-npc.sh aim \"{name}\" \"<what they want>\" --step \"<what they do about it>\" "
            f"--due \"YYYY-MM-DD HH:MM\" [--step \"<the second>\" --due \"...\"]")


def _to_their_side(json_ops, names) -> list[str]:
    """What else to ask those who belong to a faction, and have learned something of the character since
    their last aim that it doesn't know: whether they tell it, what and when."""
    import factions
    from faction_turns import character
    facts, npcs, sides = fact_file.load(json_ops), json_ops.load_json("npcs.json") or {}, factions.known(json_ops)
    aims, lines = current(facts), []
    for name in names:
        cid = f"npc:{name}"
        last = fact_file.number(aims.get(cid) or {})
        new = [f for f in facts if fact_file.number(f) > last and cid in (f.get("holders") or [])
               and "player" in (f.get("about") or []) and not fact_file.is_state(f) and "private" not in f]
        for m in factions.memberships(npcs.get(name)):
            side = sides.get(m["id"], {}).get("name", m["id"])
            if ids := " ".join(f["id"] for f in new if not factions.knows(f"faction:{m['id']}", f["holders"], npcs)):
                lines.append(f"  {name} belongs to {side}{' in secret' if m.get('secret') else ''}, which doesn't know {ids}. Ask them in "
                             f"any case: \"What of it do you tell {side}, and when?\" At once: bash tools/gm-note.sh tell {ids} "
                             f"faction:{m['id']} --from \"{name}\". Later, so that it can still be stopped: a step, with --tell {ids} "
                             f"--to faction:{m['id']}")
    return lines + ([f"  If they tell less, or something else, or don't know {character(json_ops)}'s name, that is a version of theirs "
                     "first: bash tools/gm-note.sh \"<what they tell>\" --holders \"npc:<name>\" --truth partial --version-of <id>"] if lines else [])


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
    """An aim and the steps still to come, for the GM."""
    return [f"{aim['fact']} ({aim['id']})",
            *(f"  {'then' if i else 'next'}, by {coming['by']}: {coming['what']} ({coming['id']})"
              for i, coming in enumerate(steps(json_ops, aim)))]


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
