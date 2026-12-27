"""What a consequence does by itself when it fires (consequence_manager.py). Each kind of effect
has here how it is checked when the consequence is made, how it is carried out, and how it reads
before that (KINDS):

  {"type": "fact", "holders" or "secret", "truth", "version_of", "about", "at"}
      the consequence's own text becomes a fact, its future fact, with a fact's fields. Without
      holders: whoever is in the scene then, nobody when it happens off-screen
  {"type": "facts", "facts": [...]}
      several facts at once, each {"fact", "holders", "truth", "version_of", "at", "sealed"};
      "#1" is the first of them (weave.py)
  {"type": "start_clock", "name", "segments", "on" (time or event), "due_in" ("3d") or "due"
   ("YYYY-MM-DD HH:MM"), "text", "consequence"}
      a clock starts, unless it exists already; due_in counts from then
  {"type": "tell", "fact", "holders"}
      they learn a recorded fact
  {"type": "rule", <a world rule's effect>}
      change, rate_of, state or tokens (rule_effects.py), with "of" its holder:
      {"type": "rule", "change": "Standing", "of": "faction:police", "by": -3}
"""

import contextlib
import io
from typing import Any

import facts as fact_file

Effect = dict[str, Any]


def _on_record(json_ops, fact_id: str) -> bool:
    return bool(fact_file.by_id(fact_file.load(json_ops), fact_id))


# ---------- a fact ----------

def _check_fact(json_ops, effect: Effect) -> Effect:
    from note_manager import TRUTH_VALUES
    from world_ids import WorldIds
    ids, done = WorldIds(json_ops), dict(effect)
    if effect.get("holders") and effect.get("secret"):
        raise ValueError("fact: give --holders or --secret, not both.")
    for field, holders, where in (("holders", True, "fact"), ("about", False, "fact: --about")):
        if effect.get(field):
            done[field], errors = ids.resolve_all(effect[field], holders=holders)
            if errors:
                raise ValueError(f"{where}: {'; '.join(errors)}")
    truth, version = effect.get("truth"), effect.get("version_of")
    if truth and truth not in TRUTH_VALUES:
        raise ValueError(f"fact: --truth is partial or wrong, not {truth!r}.")
    if version and not truth:
        raise ValueError("fact: a version of another fact is partial or wrong; give --truth too.")
    if version and not _on_record(json_ops, version):
        raise ValueError(f"fact: no fact '{version}' for --version-of.")
    if effect.get("at"):
        done["at"], error = ids.resolve_as(effect["at"], ("location",))
        if error:
            raise ValueError(f"fact: --at: {error}")
    return done


def _fact(manager, effect: Effect, hit: dict[str, Any]) -> list[str]:
    return _record(manager, effect, hit.get("consequence", ""), hit)[1]


def _record(manager, effect: Effect, text: str, hit: dict[str, Any]) -> tuple[str, list[str]]:
    """A fact that a consequence which has just fired brings, with its plots. Returns its id, and the
    lines that say so: its text too, where the GM hasn't read it as the consequence's own."""
    from note_manager import NOBODY_KNOWS, NoteManager
    notes, said = NoteManager(manager.base_dir), io.StringIO()
    offscreen, holders = bool(hit.get("offscreen")), effect.get("holders") or None
    try:
        with contextlib.redirect_stdout(said):
            fid = notes.add_fact(text, check=False, holders=holders, sealed=bool(effect.get("sealed")),
                                 secret=bool(effect.get("secret")) or (offscreen and not holders),
                                 truth=effect.get("truth"), version_of=effect.get("version_of"),
                                 about=effect.get("about"), at=effect.get("at"),
                                 nowhere=offscreen and not effect.get("at"),
                                 plots=hit.get("plots"), first_line=False)
    except ValueError as error:
        return "", [f"its fact could not be recorded: {error}"]
    hit.setdefault("recorded", []).append(fid)
    entry = fact_file.by_id(fact_file.load(manager.json_ops), fid) or {}
    known = ", ".join(entry.get("holders") or []) or "nobody (secret)"
    if effect.get("sealed"):
        lines = [f"what is behind it: {fid} {fact_file.SEAL}, known to: {known}. When it is looked into, first: "
                 f"bash tools/gm-note.sh open {fid}"]
    else:
        lines = [f"recorded as {fid}, known to: {known}" + (f"; at {entry['at']}" if entry.get("at") else "")
                 + (f": {text}" if text != hit.get("consequence") else "")]
    lines += [line.replace("[CHECK] ", "", 1) for line in said.getvalue().splitlines() if NOBODY_KNOWS in line]
    return fid, lines + _fired_lines(notes.last_fired)


def _fired_lines(fired) -> list[str]:
    """The consequences that an effect fired in turn, and what they did."""
    lines = []
    for c in fired or []:
        lines += [f"that fired {c['id']}: {c['consequence']}", *(f"  {line}" for line in c.get("effects_done", []))]
    return lines


def _fact_words(effect: Effect) -> str:
    """'becomes a fact, known to street, wrong (a version of f4)'."""
    who = (f"known to {', '.join(effect['holders'])}" if effect.get("holders") else
           "known to nobody" if effect.get("secret") else "known to whoever is there")
    how = f", {effect['truth']}" if effect.get("truth") else ""
    if how and effect.get("version_of"):
        how += f" (a version of {effect['version_of']})"
    return f"becomes a fact, {who}{how}"


# ---------- several facts ----------

def _check_facts(json_ops, effect: Effect) -> Effect:
    given = effect.get("facts")
    if not isinstance(given, list) or not given or not all(isinstance(f, dict) and f.get("fact") for f in given):
        raise ValueError('facts: a list of {"fact": ..., "holders": [...]}.')
    facts = []
    for n, item in enumerate(given):
        ref = str(item.get("version_of") or "")
        if ref.startswith("#") and not (ref[1:].isdigit() and 1 <= int(ref[1:]) <= n):
            raise ValueError(f"facts: {ref} isn't an earlier one of them.")
        alone = {k: v for k, v in item.items() if not (ref.startswith("#") and k in ("truth", "version_of"))}
        facts.append({**item, **_check_fact(json_ops, alone)})
    return {**effect, "facts": facts}


def _facts(manager, effect: Effect, hit: dict[str, Any]) -> list[str]:
    """What is behind it, and who noticed what of it."""
    ids: list[str] = []
    lines = []
    for item in effect["facts"]:
        ref = str(item.get("version_of") or "")
        version = ids[int(ref[1:]) - 1] if ref.startswith("#") else ref
        fid, said = _record(manager, {**item, "version_of": version or None}, item["fact"], hit)
        ids.append(fid)
        lines += said
    return lines


# ---------- a clock ----------

def _check_clock(_json_ops, effect: Effect) -> Effect:
    from threat_clocks import check_name
    from time_manager import parse_duration, parse_time
    done = {"on": "time", "segments": 1, **effect}
    try:
        done["name"] = check_name(effect.get("name"))
        if not str(done["segments"]).isdigit() or int(done["segments"]) < 1:
            raise ValueError(f"segments is a whole number from 1 on, not {done['segments']!r}.")
        done["segments"] = int(done["segments"])
        if done["on"] not in ("time", "event"):
            raise ValueError(f"'on' is time or event, not {done['on']!r}.")
        if done.get("due") and done.get("due_in"):
            raise ValueError("give due or due_in, not both.")
        if (done.get("due") or done.get("due_in")) and done["on"] != "time":
            raise ValueError("only a time clock has a due time.")
        for field, parse in (("due_in", parse_duration), ("due", parse_time)):
            if done.get(field):
                parse(done[field])
    except ValueError as error:
        raise ValueError(f"start_clock: {error}") from error
    return done


def _start_clock(manager, effect: Effect, hit: dict[str, Any]) -> list[str]:
    """Start the clock; it belongs to the consequence's plots."""
    from threat_clocks import ThreatClockManager
    from time_manager import parse_duration, parse_time
    clocks, name = ThreatClockManager(manager.base_dir), effect["name"]
    if any(key.lower() == name.lower() for key in clocks.get_clocks()):
        return [f"clock {name} is already running; left as it is"]
    try:
        clock = clocks.add_clock(
            name, effect.get("segments", 1), advance_on=effect.get("on", "time"),
            consequence=effect.get("consequence"), text=effect.get("text"), plots=hit.get("plots"),
            due_at=parse_time(effect["due"]) if effect.get("due") else None,
            due_in_minutes=parse_duration(effect["due_in"]) if effect.get("due_in") else None)
    except ValueError as error:
        return [f"could not start clock {name}: {error}"]
    return [f"started clock {name} (0/{clock['max']}, on {clock['advance_on']}{clocks.due_text(clock)})"]


def _clock_words(effect: Effect) -> str:
    n = int(effect.get("segments", 1))
    if effect.get("on") == "event":
        when = "advanced by hand"
    elif effect.get("due"):
        when = f"full at {effect['due']}"
    else:                                                # without a due time: one day per segment
        when = f"full {effect.get('due_in') or f'{n} day' + 's' * (n != 1)} after it fires"
    return (f"starts clock '{effect.get('name')}'" + (f" ({effect['text']})" if effect.get("text") else "")
            + f" ({n} segment{'s' if n != 1 else ''}, {when})"
            + (f", and when it is full: {effect['consequence']}" if effect.get("consequence") else ""))


# ---------- someone learns a fact ----------

def _check_tell(json_ops, effect: Effect) -> Effect:
    from world_ids import WorldIds
    fact, raw = str(effect.get("fact", "")).strip(), effect.get("holders") or []
    if not fact or not _on_record(json_ops, fact):
        raise ValueError(f"tell: no fact '{fact}'.")
    holders, errors = WorldIds(json_ops).resolve_all([raw] if isinstance(raw, str) else raw, holders=True)
    if errors:
        raise ValueError("tell: " + "; ".join(errors))
    if not holders:
        raise ValueError("tell: who learns it? Give --to <holder>.")
    return {**effect, "fact": fact, "holders": holders}


def _tell(manager, effect: Effect, _hit) -> list[str]:
    """By the same way as gm-note.sh tell, so what waits for them to learn it fires too; someone
    who knew already learns nothing, which is what ends a chain."""
    from note_manager import NoteManager
    fact, holders = effect["fact"], effect.get("holders") or []
    try:
        notes = NoteManager(manager.base_dir)
        new = notes.tell(fact, holders)
    except ValueError as error:
        return [f"could not tell {fact}: {error}"]
    if not new:
        return [f"{', '.join(holders)} knew {fact} already"]
    return [f"{', '.join(new)} now know(s) {fact}"
            + (f", sealed until now: {notes.opened['fact']}" if notes.opened else ""),
            *_fired_lines(notes.last_fired)]


def _tell_words(effect: Effect) -> str:
    return f"tells {effect.get('fact')} to {', '.join(effect.get('holders') or [])}"


# ---------- a world rule moves ----------

RULE_KINDS = ("change", "rate_of", "state", "tokens")


def _check_rule(json_ops, effect: Effect) -> Effect:
    """Checked as a rule's own effects are; "of" is needed unless only the player or only the world
    can hold the rule."""
    import rule_effects
    import world_rules
    inner = {k: v for k, v in effect.items() if k != "type"}
    kind = rule_effects.kind_of(inner)
    if kind not in RULE_KINDS:
        raise ValueError(f"A rule effect is one of {', '.join(RULE_KINDS)} (a world rule's effect, gm-rules skill); "
                         f"got {sorted(inner)}. A clock: --starts-clock.")
    problems = [f"rule effect: {p}" for p in rule_effects._check_one(inner)]
    try:
        target = world_rules.find_rule(json_ops, inner[kind])
        if not problems and rule_effects.LINKS[kind](inner, {"name": "", "held_by": []}, target, "rule effect", problems):
            inner[kind] = target["name"]
            inner["of"] = world_rules.resolve_holder(json_ops, target, inner.get("of"))
    except ValueError as error:
        problems.append(str(error))
    if problems:
        raise ValueError("; ".join(problems))
    return {**effect, **inner}


def _rule(manager, effect: Effect, _hit) -> list[str]:
    import rule_effects
    import world_rules
    inner = {k: v for k, v in effect.items() if k != "type"}
    done = rule_effects.run(manager.json_ops, inner, inner["of"], rule_effects.new_chain(), "a consequence")
    report = done.get("report") or done.get("states_report")
    return [*([done["line"]] if done.get("line") else []),
            *(world_rules.report_lines(manager.json_ops, report) if isinstance(report, dict) else []),
            *(f"that fired {c['id']}: {c['consequence']}" for c in done.get("fired") or [])]


def _rule_words(effect: Effect) -> str:
    """'Standing of faction:police -3', 'Standing of faction:kin: point +1'."""
    whose = f" of {effect['of']}" if effect.get("of") else ""
    if "change" in effect:
        how = f"set to {effect['set']}" if "set" in effect else f"{effect['by']:+d}"
        return f"{effect['change']}{whose}{' ' + effect['axis'] if effect.get('axis') else ''} {how}"
    if "rate_of" in effect:
        how = [f"rate {effect['by']:+d}" if "by" in effect else "",
               f"point {effect['toward']}" if "toward" in effect else "",
               f"point {effect['shift']:+d}" if "shift" in effect else ""]
        return f"{effect['rate_of']}{whose}: {', '.join(h for h in how if h)}"
    if "state" in effect:
        return f"{effect['state']}{whose} to {effect['to']}"
    field = "add" if "add" in effect else "remove"
    return f"{effect['tokens']}{whose}: {field} " + ", ".join(f"{n} {k}" for k, n in effect[field].items())


# ---------- all of them ----------

KINDS = {                 # how it is checked, how it is carried out, how it reads
    "fact": (_check_fact, _fact, _fact_words),
    "facts": (_check_facts, _facts, lambda _effect: ""),          # sealed: it isn't read before
    "start_clock": (_check_clock, _start_clock, _clock_words),
    "tell": (_check_tell, _tell, _tell_words),
    "rule": (_check_rule, _rule, _rule_words),
}


def checked(json_ops, effect: Effect) -> Effect:
    """An effect with its names in full and its defaults; raises ValueError for one that can't be
    carried out."""
    if effect.get("type") not in KINDS:
        raise ValueError(f"Unknown effect '{effect.get('type')}'. Use one of: {', '.join(KINDS)}")
    return KINDS[effect["type"]][0](json_ops, effect)


def carry_out(manager, hit: dict[str, Any]) -> list[str]:
    """Do what a consequence that has just fired does by itself. Returns what happened, in words."""
    return [line for e in hit.get("effects") or [] if e.get("type") in KINDS
            for line in KINDS[e["type"]][1](manager, e, hit)]


def describe_effects(effects) -> str:
    """What a consequence's effects will do when it fires, in words, or ''. Shown wherever waiting
    consequences are listed, so the GM can see that one starts a clock or spreads a fact."""
    words = [KINDS[e["type"]][2](e) for e in effects or [] if isinstance(e, dict) and e.get("type") in KINDS]
    return "; ".join(w for w in words if w)
