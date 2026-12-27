#!/usr/bin/env python3
"""
Consequence management module for GM tools
Handles tracking future events and consequences
"""

import re
import sys
from pathlib import Path
from typing import Any

# Add lib directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

import facts as fact_file
import sites
from entity_manager import EntityManager, npcs_present
from game_time import STORED_FORMAT


def next_id(data: dict[str, Any]) -> str:
    """The id the next consequence gets: c and one past every number given, waiting,
    resolved or removed with its clock (as facts count: f12), so no id is given twice."""
    numbers = [int(str(c.get('id'))[1:]) for key in ('active', 'resolved', 'removed')
               for c in data.get(key) or []
               if isinstance(c, dict) and re.fullmatch(r"c\d+", str(c.get('id', '')))]
    return f"c{max(numbers, default=0) + 1}"

class ConsequenceManager(EntityManager):
    """The campaign's consequences: things waiting to happen.

    A consequence is in one of three states:
      waiting    in `active`, no `fired`: its triggers are checked;
      fired      in `active`, with `fired` (why, and when in the game): it happened
                 and is to be played out. It matches no trigger, so it fires
                 once, whatever its triggers and however long it stays;
      resolved   moved to `resolved`: played out.
    `rearm` sets back one that fired at the wrong moment: it hasn't happened, and waits.
    """

    def __init__(self, world_state_dir: str = None):
        super().__init__(world_state_dir)
        self.consequences_file = "consequences.json"
        self._ensure_file()

    def _ensure_file(self):
        """Ensure consequences file has proper structure"""
        data = self.json_ops.load_json(self.consequences_file)
        if not isinstance(data, dict) or 'active' not in data:
            data = {'active': [], 'resolved': []}
            self.json_ops.save_json(self.consequences_file, data)

    # Structured trigger types the reactivity engine can evaluate automatically.
    TRIGGER_TYPES = ('on_location', 'on_npc', 'on_time', 'on_fact', 'on_death', 'on_clock',
                     'on_learn', 'on_rule')
    # Event triggers fire once, inside the command that makes the change
    # (fire_event), never on the scene check that moves and time steps run.
    # on_fact is the GM's: semantic recall names the consequences a recorded
    # fact may trigger (recall_notes.py), and the GM fires one by hand.
    EVENT_TRIGGER_TYPES = ('on_death', 'on_fact', 'on_clock', 'on_learn', 'on_rule')
    # A trigger either matches or not. There is no word matching: free-text
    # conditions are on_fact triggers, judged by the GM.
    # Triggers whose match is an id (world_ids.py), checked when added and
    # compared exactly: (the kinds it may be, what to do if it doesn't exist).
    ID_TRIGGERS = {
        'on_location': (('location',), "a known place; add a new one with gm-location.sh add"),
        'on_npc': (('npc',), "a known NPC; create a new one with gm-npc.sh create"),
        'on_death': (('player', 'npc'),
                     "the player or a known NPC; create a new one with gm-npc.sh create"),
    }

    def add_consequence(self, description: str, trigger: str = None,
                        trigger_type: str = None, match: str = None,
                        triggers: list[dict[str, str]] = None,
                        effects: list[dict[str, Any]] = None, plots=None,
                        offscreen: bool = False, sealed: bool = False) -> str:
        """
        Add a new consequence.

        Free-text `trigger` is the fact it waits for: an on_fact trigger, judged
        by the GM when facts are recorded. Or STRUCTURED triggers, any one of which
        fires it:
          triggers:     list of {"type": one of TRIGGER_TYPES, "match": value compared
                        against world state (location/npc/time/event keyword)}
          trigger_type, match: shorthand for a single trigger (added to `triggers`)
        Next to structured triggers the free text is ignored, with a note: they
        are put into words where shown (trigger_words), so a label would only say
        the same thing another way.

        `effects` are carried out by the script each time it fires (see EFFECT_TYPES):
          {"type": "fact", "holders" or "secret", "truth", "version_of", "about", "at"}:
           the consequence's own text becomes a fact (its future fact), _check_fact
          {"type": "start_clock", "name", "segments", "on" (time|event, default time),
           "due_in" ("3d") or "due" ("YYYY-MM-DD HH:MM"), "consequence" (optional)}
          {"type": "tell", "fact", "holders"}
          {"type": "rule", <a world rule's effect>}: change, rate_of, state or tokens
           (rule_effects.py), with "of" its holder, e.g. {"type": "rule", "change":
           "Standing", "of": "faction:police", "by": -3}
          {"type": "facts", "facts": [...]}: several facts at once, each {"fact", "holders",
           "truth", "version_of", "at", "sealed"}; "#1" is the first of them (weave.py)
        A due_in counts from when the consequence fires. `sealed`: the GM isn't to read it
        before it fires (shown).

        Returns the consequence ID, or "" if refused.
        """
        triggers = [dict(t) for t in (triggers or [])]
        if trigger_type:
            triggers.append({'type': trigger_type, 'match': match})
        text = str(trigger or '').strip()
        ignored = bool(triggers and text)
        if not triggers and text:
            triggers = [{'type': 'on_fact', 'match': text}]
        if not triggers:
            print("[ERROR] A consequence needs a trigger: the fact it waits for as text, or "
                  "--trigger-type with --match. Nothing was recorded.", file=sys.stderr)
            return ""
        for t in triggers:
            if t.get('type') not in self.TRIGGER_TYPES:
                print(f"[ERROR] Unknown trigger type '{t.get('type')}'. Use one of: "
                      f"{', '.join(self.TRIGGER_TYPES)}", file=sys.stderr)
                return ""
            if not t.get('match'):
                print(f"[ERROR] Trigger {t['type']} needs a --match value.", file=sys.stderr)
                return ""
            if t['type'] in self.ID_TRIGGERS:
                kinds, what = self.ID_TRIGGERS[t['type']]
                from world_ids import WorldIds
                cid, error = WorldIds(self.json_ops).resolve_as(t['match'], kinds)
                if error:
                    print(f"[ERROR] {t['type']}: {error} It matches {what}.", file=sys.stderr)
                    return ""
                t['match'] = cid
            if t['type'] == 'on_learn':
                canonical, error = self._learn_target(t['match'])
                if error:
                    print(f"[ERROR] {error}", file=sys.stderr)
                    return ""
                t['match'] = canonical
            if t['type'] == 'on_clock':
                canonical, error = self._clock_target(t['match'])
                if error:
                    print(f"[ERROR] {error}", file=sys.stderr)
                    return ""
                t['match'] = canonical
            if t['type'] == 'on_rule':      # a world rule's value (rule_effects.py)
                from rule_effects import on_rule_target
                canonical, error = on_rule_target(self.json_ops, t['match'])
                if error:
                    print(f"[ERROR] {error}", file=sys.stderr)
                    return ""
                t['match'] = canonical
            if t['type'] == 'on_time':
                from time_manager import all_hours, hours_of
                if not hours_of(t['match']):
                    print(f"[ERROR] on_time matches a time-of-day word, which means its hours on the "
                          f"game clock ({all_hours()}), not '{t['match']}'. For a "
                          f"deadline at a date and time, use a clock: gm-clock.sh add \"<name>\" 1 "
                          f"--due \"YYYY-MM-DD HH:MM\" --consequence \"<what happens>\"", file=sys.stderr)
                    return ""

        effects = [dict(e) for e in (effects or [])]
        for e in effects:
            error = self._check_effect(e)
            if error:
                print(f"[ERROR] {error}", file=sys.stderr)
                return ""
        from plot_manager import resolve_plots
        plot_keys, errors = resolve_plots(self.json_ops, plots)
        if errors:
            print(f"[ERROR] {' '.join(errors)}", file=sys.stderr)
            return ""

        data = self.json_ops.load_json(self.consequences_file)

        consequence_id = next_id(data)
        consequence = {
            'id': consequence_id,
            'consequence': description,
            'triggers': triggers,
            'created': self.json_ops.get_timestamp()
        }
        if effects:
            consequence['effects'] = effects
        if plot_keys:
            consequence['plots'] = plot_keys
        if offscreen:                        # happens where the character isn't: never stops time
            consequence['offscreen'] = True
        if sealed:
            consequence['sealed'] = True

        if 'active' not in data:
            data['active'] = []
        data['active'].append(consequence)

        if self.json_ops.save_json(self.consequences_file, data):
            print(f"[SUCCESS] Added consequence {consequence_id}")
            if ignored:
                kinds = ", ".join(dict.fromkeys(t['type'] for t in triggers))
                print(f"[NOTE] Trigger text ignored: {kinds} needs none.")
            return consequence_id
        return ""

    def check_pending(self, world_state: dict[str, Any] = None) -> list[dict[str, Any]]:
        """
        Pending consequences.

        - No world_state  -> every active consequence (gm-consequence.sh list).
        - With world_state -> every consequence a state trigger MATCHES now, each
          annotated with `match_reason`.

        world_state keys (all optional): location (str, a locations.json key),
        present_npcs (list[str], npcs.json keys), game_time ("YYYY-MM-DDTHH:MM"),
        time (str, the time-of-day word, used when there is no game_time),
        events (list[str]), date (str).

        A consequence that has fired matches nothing (see the class).
        """
        data = self.json_ops.load_json(self.consequences_file)
        active = data.get('active', [])

        if world_state is None:
            return active

        matched = []
        for c in active:
            reason = '' if c.get('fired') else self._matches_now(c, world_state)
            if reason:
                hit = dict(c)
                hit['match_reason'] = reason
                matched.append(hit)
        return matched

    EFFECT_TYPES = ('fact', 'facts', 'start_clock', 'tell', 'rule')
    RULE_EFFECTS = ('change', 'rate_of', 'state', 'tokens')    # what a rule effect may be

    def _check_effect(self, effect: dict[str, Any]) -> str:
        """Why `effect` can't be carried out, or '' if it can. Fills in defaults
        and makes names canonical."""
        if effect.get('type') not in self.EFFECT_TYPES:
            return (f"Unknown effect '{effect.get('type')}'. Use one of: "
                    f"{', '.join(self.EFFECT_TYPES)}")
        if effect['type'] == 'fact':
            return self._check_fact(effect)
        if effect['type'] == 'facts':
            return self._check_facts(effect)
        if effect['type'] == 'tell':
            return self._check_tell(effect)
        if effect['type'] == 'rule':
            return self._check_rule(effect)
        return self._check_start_clock(effect)

    def _check_rule(self, effect: dict[str, Any]) -> str:
        """rule: a world rule's effect (change, rate_of, state, tokens), checked as a
        rule's own are; "of" is resolved to its holder (needed unless the rule is
        held only by the player or the world)."""
        import rule_effects
        import world_rules
        from rule_errors import RulesError
        inner = {k: v for k, v in effect.items() if k != 'type'}
        kind = rule_effects.kind_of(inner)
        if kind not in self.RULE_EFFECTS:
            return (f"A rule effect is one of {', '.join(self.RULE_EFFECTS)} (a world rule's "
                    f"effect, gm-rules skill); got {sorted(inner)}. A clock: --starts-clock.")
        problems = [f"rule effect: {p}" for p in rule_effects._check_one(inner)]
        try:
            target = world_rules.find_rule(self.json_ops, inner[kind])
            if not problems and rule_effects.LINKS[kind](inner, {"name": "", "held_by": []},
                                                         target, "rule effect", problems):
                inner[kind] = target["name"]
                inner["of"] = world_rules.resolve_holder(self.json_ops, target, inner.get("of"))
        except RulesError as error:
            problems.append(str(error))
        if problems:
            return "; ".join(problems)
        effect.update(inner)
        return ''

    def _rule(self, e: dict[str, Any]) -> list[str]:
        import rule_effects
        import world_rules
        inner = {k: v for k, v in e.items() if k != 'type'}
        done = rule_effects.run(self.json_ops, inner, inner['of'], rule_effects.new_chain(),
                                "a consequence")
        report = done.get('report') or done.get('states_report')
        lines = [done['line']] if done.get('line') else []
        if isinstance(report, dict):
            lines += world_rules.report_lines(self.json_ops, report)
        for c in done.get('fired') or []:
            lines.append(f"that fired {c['id']}: {c['consequence']}")
        return lines

    def _check_fact(self, effect: dict[str, Any]) -> str:
        """fact: the consequence's own text becomes a fact when it fires (its future
        fact), with a fact's fields: "holders" or "secret" (neither: whoever is in
        the scene then, nobody when it happens off-screen), "truth" with
        "version_of" (a lie, half the story), "about", "at". Checked now; the fact
        itself is recorded only when it fires (_fact)."""
        from note_manager import TRUTH_VALUES
        from world_ids import WorldIds
        ids = WorldIds(self.json_ops)
        if effect.get('holders') and effect.get('secret'):
            return "fact: give --holders or --secret, not both."
        if effect.get('holders'):
            holders, errors = ids.resolve_all(effect['holders'], holders=True)
            if errors:
                return "fact: " + "; ".join(errors)
            effect['holders'] = holders
        if effect.get('about'):
            about, errors = ids.resolve_all(effect['about'])
            if errors:
                return "fact: --about: " + "; ".join(errors)
            effect['about'] = about
        truth = effect.get('truth')
        if truth and truth not in TRUTH_VALUES:
            return f"fact: --truth is partial or wrong, not {truth!r}."
        if effect.get('version_of'):
            if not truth:
                return ("fact: a version of another fact is partial or wrong; give --truth "
                        "too.")
            if not self._find_fact(effect['version_of']):
                return f"fact: no fact '{effect['version_of']}' for --version-of."
        if effect.get('at'):
            cid, error = ids.resolve_as(effect['at'], ('location',))
            if error:
                return f"fact: --at: {error}"
            effect['at'] = cid
        return ''

    def _check_facts(self, effect: dict[str, Any]) -> str:
        """facts: each as _check_fact takes it, with its own text; "#1" is the first of them."""
        given = effect.get('facts')
        if not isinstance(given, list) or not given or not all(isinstance(f, dict) and f.get('fact') for f in given):
            return 'facts: a list of {"fact": ..., "holders": [...]}.'
        for n, item in enumerate(given):
            ref = str(item.get('version_of') or '')
            if ref.startswith('#') and not (ref[1:].isdigit() and 1 <= int(ref[1:]) <= n):
                return f"facts: {ref} isn't an earlier one of them."
            checked = {k: v for k, v in item.items() if not (ref.startswith('#') and k in ('truth', 'version_of'))}
            if error := self._check_fact(checked):
                return error
            item.update(checked)
        return ''

    def _facts(self, e: dict[str, Any], hit: dict[str, Any]) -> list[str]:
        """Record them, now that it has fired: what is behind it, and who noticed what of it."""
        ids: list[str] = []
        lines = []
        for item in e['facts']:
            ref = str(item.get('version_of') or '')
            version = ids[int(ref[1:]) - 1] if ref.startswith('#') else ref
            fid, said = self._record({**item, 'version_of': version or None}, item['fact'], hit)
            ids.append(fid)
            lines += said
        return lines

    def _fact(self, e: dict[str, Any], hit: dict[str, Any]) -> list[str]:
        """Record the consequence's future fact now that it has fired: its text,
        with the fields it was given (_check_fact) and its plots."""
        return self._record(e, hit.get('consequence', ''), hit)[1]

    def _record(self, e: dict[str, Any], text: str, hit: dict[str, Any]) -> tuple[str, list[str]]:
        """A fact that a consequence which has just fired brings. Returns its id, and the lines that
        say so: its text too, where the GM hasn't read it as the consequence's own."""
        import contextlib
        import io

        from note_manager import NoteManager
        notes = NoteManager(self.base_dir) if self.base_dir else NoteManager()
        offscreen = bool(hit.get('offscreen'))
        holders = e.get('holders') or None
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            fid = notes.add_fact(text, check=False, holders=holders, sealed=bool(e.get('sealed')),
                                 secret=bool(e.get('secret')) or (offscreen and not holders),
                                 truth=e.get('truth'), version_of=e.get('version_of'),
                                 about=e.get('about'), at=e.get('at'),
                                 nowhere=offscreen and not e.get('at'),
                                 plots=hit.get('plots'), first_line=False)
        if not fid:
            why = "; ".join(ln.replace("[ERROR] ", "") for ln in err.getvalue().splitlines()
                            if ln.strip() and "not recorded" not in ln)
            return "", [f"its fact could not be recorded: {why}"]
        hit.setdefault('recorded', []).append(fid)
        entry = fact_file.by_id(fact_file.load(self.json_ops), fid) or {}
        known = ", ".join(entry.get('holders') or []) or "nobody (secret)"
        if e.get('sealed'):
            lines = [f"what is behind it: {fid} {fact_file.SEAL}, known to: {known}. When it is looked into, first: "
                     f"bash tools/gm-note.sh open {fid}"]
        else:
            lines = [f"recorded as {fid}, known to: {known}" + (f"; at {entry['at']}" if entry.get('at') else "")
                     + (f": {text}" if text != hit.get('consequence') else "")]
        from note_manager import NOBODY_KNOWS
        lines += [ln.replace("[CHECK] ", "", 1) for ln in out.getvalue().splitlines()
                  if NOBODY_KNOWS in ln]
        for c in notes.last_fired:
            lines.append(f"that fired {c['id']}: {c['consequence']}")
            lines += [f"  {line}" for line in c.get('effects_done', [])]
        return fid, lines

    def _check_tell(self, effect: dict[str, Any]) -> str:
        """tell: {"fact": <id>, "holders": [...]}: who learns which fact."""
        from world_ids import WorldIds
        fact = str(effect.get('fact', '')).strip()
        if not fact or not self._find_fact(fact):
            return f"tell: no fact '{fact}'."
        raw = effect.get('holders') or []
        holders, errors = WorldIds(self.json_ops).resolve_all(
            [raw] if isinstance(raw, str) else raw, holders=True)
        if errors:
            return "tell: " + "; ".join(errors)
        if not holders:
            return "tell: who learns it? Give --to <holder>."
        effect['fact'], effect['holders'] = fact, holders
        return ''

    @staticmethod
    def _check_start_clock(effect: dict[str, Any]) -> str:
        from threat_clocks import check_name
        from time_manager import TimeError, parse_duration, parse_time
        try:
            effect['name'] = check_name(effect.get('name'))
        except ValueError as error:
            return f"start_clock: {error}"
        try:
            effect['segments'] = int(effect.get('segments', 1))
        except (TypeError, ValueError):
            return f"start_clock: segments must be a whole number, not {effect.get('segments')!r}."
        if effect['segments'] < 1:
            return "start_clock: a clock needs at least 1 segment."
        effect.setdefault('on', 'time')
        if effect['on'] not in ('time', 'event'):
            return f"start_clock: 'on' is time or event, not {effect['on']!r}."
        if effect.get('due') and effect.get('due_in'):
            return "start_clock: give due or due_in, not both."
        if (effect.get('due') or effect.get('due_in')) and effect['on'] != 'time':
            return "start_clock: only a time clock has a due time."
        try:
            if effect.get('due_in'):
                parse_duration(effect['due_in'])
            if effect.get('due'):
                parse_time(effect['due'])
        except TimeError as error:
            return f"start_clock: {error}"
        return ''

    def _carry_out(self, hits: list[dict[str, Any]]) -> None:
        """Carry out the effects of consequences that just fired.

        Called after consequences.json is saved. Each hit gets `effects_done`: what
        happened, in words. A clock that already exists is left as it is, so a
        consequence that fires again doesn't restart its clock. A `tell` adds the
        holders through gm-note.sh's own path, so their on_learn consequences
        fire too (and are named in `effects_done`); someone who knew already
        learns nothing, which is what ends a chain.
        """
        for hit in hits:
            done = []
            for e in hit.get('effects') or []:
                if e.get('type') == 'fact':
                    done.extend(self._fact(e, hit))
                elif e.get('type') == 'facts':
                    done.extend(self._facts(e, hit))
                elif e.get('type') == 'start_clock':
                    done.append(self._start_clock(e, hit.get('plots')))
                elif e.get('type') == 'tell':
                    done.extend(self._tell(e))
                elif e.get('type') == 'rule':
                    done.extend(self._rule(e))
            if done:
                hit['effects_done'] = done
            self._keep_recorded(hit)

    def _keep_recorded(self, hit: dict[str, Any]) -> None:
        """Note which facts a firing recorded, for `rearm`, which takes them back."""
        data = self.json_ops.load_json(self.consequences_file)
        c, _ = self._find_active(data, hit['id'])
        if hit.get('recorded') and c and c.get('fired'):
            c['fired']['recorded'] = hit['recorded']
            self.json_ops.save_json(self.consequences_file, data)

    def _tell(self, e: dict[str, Any]) -> list[str]:
        from note_manager import NoteManager
        try:
            notes = NoteManager(self.base_dir) if self.base_dir else NoteManager()
            new = notes.tell(e['fact'], e.get('holders') or [])
        except (RuntimeError, ValueError) as error:
            return [f"could not tell {e.get('fact')}: {error}"]
        if not new:
            return [f"{', '.join(e.get('holders') or [])} knew {e['fact']} already"]
        lines = [f"{', '.join(new)} now know(s) {e['fact']}"
                 + (f", sealed until now: {notes.opened['fact']}" if notes.opened else "")]
        for c in notes.last_fired:
            lines.append(f"that fired {c['id']}: {c['consequence']}")
            lines += [f"  {line}" for line in c.get('effects_done', [])]
        return lines

    def _start_clock(self, e: dict[str, Any], plots=None) -> str:
        """Start the clock an effect names; it belongs to the consequence's plots."""
        from threat_clocks import ThreatClockManager
        from time_manager import parse_duration, parse_time
        tcm = ThreatClockManager(self.base_dir)
        name = e['name']
        if any(k.lower() == name.lower() for k in tcm.get_clocks()):
            return f"clock {name} is already running; left as it is"
        try:
            clock = tcm.add_clock(
                name, e.get('segments', 1), advance_on=e.get('on', 'time'),
                consequence=e.get('consequence'), text=e.get('text'), plots=plots,
                due_at=parse_time(e['due']) if e.get('due') else None,
                due_in_minutes=parse_duration(e['due_in']) if e.get('due_in') else None)
        except ValueError as error:
            return f"could not start clock {name}: {error}"
        return (f"started clock {name} (0/{clock['max']}, on {clock['advance_on']}"
                f"{tcm.due_text(clock)})")

    def _learn_target(self, raw: str):
        """The canonical on_learn match: ("<who> learns <fact id>" or
        "<who> learns about:<id>", "") or ("", why not).

        <who> is a holder id (player, npc:<name>, street, public) or `anyone`.
        The fact must exist; an about id must resolve (any kind, places too).
        """
        import re

        from world_ids import WorldIds
        usage = ('on_learn matches "<who> learns <fact id>" or "<who> learns about <id>", '
                 'e.g. "npc:Wren learns f42", "street learns about player", '
                 '"anyone learns f17"')
        parts = re.split(r"\s+learns\s+", str(raw).strip(), maxsplit=1, flags=re.IGNORECASE)
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            return "", usage
        who_raw, what = parts[0].strip(), parts[1].strip()
        ids = WorldIds(self.json_ops)
        if who_raw.lower() == 'anyone':
            who = 'anyone'
        else:
            who, error = ids.resolve_holder(who_raw)
            if error:
                return "", f"on_learn: {error}"
        about = re.match(r"about[\s:]+(.+)$", what, flags=re.IGNORECASE)
        if about:
            cid, error = ids.resolve(about.group(1))
            if error:
                return "", f"on_learn: {error}"
            return f"{who} learns about:{cid}", ""
        if not self._find_fact(what):
            return "", f"on_learn: no fact '{what}'. {usage}"
        return f"{who} learns {what}", ""

    def _clock_target(self, raw: str):
        """The canonical on_clock match for `raw`: ("clock:<key>:<segment>", "").

        `raw` is a clock's short name, which means "when it is full", or
        "<name>:<segment>" for a grim portent partway. The clock is looked up by
        the shared resolver (world_ids.py); one that doesn't exist yet counts if a
        waiting consequence starts it when it fires. The segment must be on it.
        Returns ("", error) if not.
        """
        from world_ids import WorldIds, find_clock
        raw = str(raw).strip()
        name, segment = raw, None
        head, sep, tail = raw.rpartition(':')
        if sep and tail.strip().isdigit():
            name, segment = head.strip(), int(tail)
        cid, error = WorldIds(self.json_ops).resolve_as(name, ("clock",))
        if cid:
            key = cid.partition(":")[2]
            mx = int((self.json_ops.load_json("threat-clocks.json") or {})[key].get('max', 1))
        else:
            # Clocks a waiting consequence will start when it fires.
            waiting = {}
            for c in (self.json_ops.load_json(self.consequences_file) or {}).get('active', []):
                for e in c.get('effects') or []:
                    if e.get('type') == 'start_clock':
                        waiting.setdefault(e['name'], {'max': int(e.get('segments', 1)),
                                                       'text': e.get('text')})
            key = find_clock(waiting, name)
            if not key:
                also = f" Waiting to start: {', '.join(waiting)}." if waiting else ""
                return "", (f"on_clock matches a clock's short name, or \"<name>:<segment>\". "
                            f"{error}{also} Create it first (gm-clock.sh add).")
            mx = waiting[key]['max']
        if segment is None:
            segment = mx
        if not 1 <= segment <= mx:
            return "", f"Clock '{key}' has segments 1 to {mx}, not {segment}."
        return f"clock:{key}:{segment}", ""

    @staticmethod
    def structured_triggers(consequence: dict[str, Any]) -> list[dict[str, str]]:
        """What the consequence waits for: its triggers, each {"type", "match"}."""
        return consequence.get('triggers') or []

    @staticmethod
    def _evaluate_one(ttype: str, raw_match: str, world_state: dict[str, Any]) -> str:
        """The reason a single structured trigger matches now, or '' if it doesn't.

        on_location and on_npc hold ids (location:<key>, npc:<key>), compared
        with the current location (a site's trigger matches in each of its
        locations: sites.at) and the NPCs present, whose names are keys.
        on_time holds a time-of-day word, compared with the word for the game
        time, so it fires exactly in that word's hours ("noon": 11:00–12:59).
        """
        match = str(raw_match).lower()
        if ttype == 'on_location' and world_state.get('location') \
                and sites.at(world_state['location'], match):
            return trigger_words({'type': ttype, 'match': raw_match})
        if ttype == 'on_npc' and match in {f"npc:{n}".lower()
                                          for n in world_state.get('present_npcs') or []}:
            return trigger_words({'type': ttype, 'match': raw_match})
        if ttype == 'on_time':
            word = ConsequenceManager._time_word(world_state)
            if word and match.strip() == word.lower():
                return trigger_words({'type': ttype, 'match': word})
        return ''

    @staticmethod
    def _time_word(world_state: dict[str, Any]) -> str:
        """The time-of-day word now, or '' in a campaign without a game time."""
        from datetime import datetime

        from time_manager import derive_time_of_day
        stored = world_state.get('game_time')
        return derive_time_of_day(datetime.strptime(stored, STORED_FORMAT)) if stored else ""

    def _matches_now(self, consequence: dict[str, Any], world_state: dict[str, Any]) -> str:
        """Why a state trigger of this consequence matches now, or '' if none does.

        Event triggers (on_death, on_fact, on_clock) never match here; they fire where
        the event is recorded.
        """
        for t in self.structured_triggers(consequence):
            reason = self._evaluate_one(t['type'], t['match'], world_state)
            if reason:
                return reason
        return ''

    def tick(self, world_state: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
        """Fire every waiting consequence a state trigger of which matches now.

        There is no limit on how many fire at once: one left out would miss its
        effects (a clock it starts) until the next check at the same place, which
        may never come. A consequence fires once: afterwards it is `fired` and
        matches nothing, until the GM resolves it or sets it back (`rearm`). One that
        was set back `rests` while the character is still where they were then.
        Returns {"fired": [...]}, each with `match_reason`.
        """
        data = self.json_ops.load_json(self.consequences_file)
        fired, changed = [], False
        for c in data.get('active', []):
            reason = '' if c.get('fired') else self._matches_now(c, world_state)
            if 'rests' in c:
                if reason and c['rests'] == (world_state.get('location') or ''):
                    continue
                del c['rests']
                changed = True
            if reason:
                fired.append(self._stamp_fired(data, c, reason))
        if fired or changed:
            self.json_ops.save_json(self.consequences_file, data)
        self._carry_out(fired)
        return {'fired': fired}

    def _stamp_fired(self, data: dict[str, Any], consequence: dict[str, Any],
                     reason: str, by_fact: str = None) -> dict[str, Any]:
        """Mark `consequence` (a live object in data['active']) as fired and log
        why. The caller saves. Returns a copy with `match_reason`."""
        from game_time import stored_time
        now = self.json_ops.get_timestamp()
        consequence['fired'] = {'reason': reason, 'at': now}
        consequence.pop('rests', None)
        game_time = stored_time(self.json_ops)
        if game_time:
            consequence['fired']['game_time'] = game_time
        if by_fact:
            consequence['fired']['fact'] = by_fact
        entry = {'id': consequence['id'], 'consequence': consequence['consequence'],
                 'reason': reason, 'fired_at': now}
        if by_fact:
            entry['fact'] = by_fact
        data.setdefault('provenance', []).append(entry)
        return dict(consequence, match_reason=reason)

    def fire_event(self, ttype: str, value, reason: str) -> list[dict[str, Any]]:
        """An event happened (e.g. on_death, 'Wren'): fire every active consequence
        waiting consequence with a trigger of that type whose match equals `value`
        (case-insensitive; one that has fired already doesn't fire again).
        `value` may be a list of descriptions of the same event (on_learn: "npc:Wren
        learns f42", "anyone learns f42", ...); a consequence fires once even if
        several fit. Called by the command that makes the change. Returns the fired
        consequences.
        """
        data = self.json_ops.load_json(self.consequences_file)
        values = [str(v).lower() for v in (value if isinstance(value, (list, tuple)) else [value])]
        hits = []
        for c in data.get('active', []):
            if not c.get('fired') and any(t['type'] == ttype and str(t['match']).lower() in values
                                          for t in self.structured_triggers(c)):
                hits.append(c)
        if not hits:
            return []
        fired = [self._stamp_fired(data, c, reason) for c in hits]
        self.json_ops.save_json(self.consequences_file, data)
        self._carry_out(fired)
        return fired

    def waiting_time_words(self) -> set[str]:
        """The time-of-day words (lower case) that consequences still wait on (on_time)."""
        data = self.json_ops.load_json(self.consequences_file)
        return {t['match'].strip().lower() for c in data.get('active', []) if not c.get('fired')
                for t in self.structured_triggers(c) if t['type'] == 'on_time'}

    def _find_fact(self, fact_id: str) -> dict[str, Any]:
        """The fact with this id, or {}."""
        return fact_file.by_id(fact_file.load(self.json_ops), fact_id) or {}

    def _find_active(self, data: dict[str, Any], consequence_id: str):
        """The active consequence with this id (c12). Returns (consequence, error)."""
        cid = str(consequence_id).strip()
        found = next((c for c in data.get('active', []) if str(c.get('id', '')).lower() == cid.lower()),
                     None)
        return (found, '') if found and cid else (None, f"No active consequence '{consequence_id}'")

    def fire(self, consequence_id: str, reason: str = None,
             by_fact: str = None) -> dict[str, Any]:
        """The GM fires a consequence by hand (its condition happened in the story).

        `by_fact` names the recorded fact that fulfilled it; the consequence and
        the log keep the link. Firing is not resolving: it is to be played out,
        then resolved. One that has fired already is refused.
        Returns the fired consequence, or {} if refused.
        """
        data = self.json_ops.load_json(self.consequences_file)
        c, error = self._find_active(data, consequence_id)
        if not c:
            print(f"[ERROR] {error}", file=sys.stderr)
            return {}
        if c.get('fired'):
            print(f"[ERROR] {c['id']} has fired already ({c['fired'].get('reason', '?')}). "
                  f"Play it out and resolve it (gm-consequence.sh resolve {c['id']}); if the "
                  f"moment was wrong, set it back: gm-consequence.sh rearm {c['id']}",
                  file=sys.stderr)
            return {}
        fact = {}
        if by_fact:
            fact = self._find_fact(by_fact)
            if not fact:
                print(f"[ERROR] No fact '{by_fact}'", file=sys.stderr)
                return {}
        if not reason:
            reason = f"fact {by_fact}: {fact_file.shown(fact)}" if fact else "fired by the GM"
        hit = self._stamp_fired(data, c, reason, by_fact)
        self.json_ops.save_json(self.consequences_file, data)
        if by_fact:                                   # the right answer, for tuning
            from recall_notes import log_fired
            log_fired(self.json_ops.world_state_dir, c['id'], by_fact)
        if by_fact and c.get('plots'):
            self._give_plots(by_fact, c['plots'])     # the fact belongs where it led
        self._carry_out([hit])
        return hit

    def _give_plots(self, fact_id: str, plots) -> None:
        """Add plots to a recorded fact (the fact that fired a consequence)."""
        facts = fact_file.load(self.json_ops)
        fact = fact_file.by_id(facts, fact_id)
        if fact is not None:
            fact['plots'] = list(dict.fromkeys(list(fact.get('plots') or []) + list(plots)))
            fact_file.save(self.json_ops, facts)

    def get_provenance(self) -> list[dict[str, Any]]:
        """Return the 'why did this fire' log (newest last)."""
        data = self.json_ops.load_json(self.consequences_file)
        return data.get('provenance', [])

    def rearm(self, consequence_id: str) -> tuple[dict[str, Any], list[str], list[str]]:
        """The moment was wrong (the GM's veto): it hasn't happened, and waits again. The
        facts it recorded are taken back; what else its effects did stays done (a clock it
        started runs on). While what set it off still holds, it `rests` until the character
        has left where they are now, or it would go off again at once. Returns (the
        consequence, the facts taken back, why others stay); raises ValueError."""
        from note_manager import NoteManager
        data = self.json_ops.load_json(self.consequences_file)
        c, error = self._find_active(data, consequence_id)
        if not c:
            raise ValueError(error)
        if not c.get('fired'):
            raise ValueError(f"{c['id']} hasn't fired: it is waiting already.")
        recorded = c.pop('fired').get('recorded') or []
        now = self._scene_now()
        if self._matches_now(c, now):
            c['rests'] = now['location']
        self.json_ops.save_json(self.consequences_file, data)
        notes = NoteManager(self.base_dir) if self.base_dir else NoteManager()
        taken, stay = [], []
        for fid in reversed(recorded):           # a version before the truth it is one of
            if self._find_fact(fid):
                try:
                    notes.remove_fact(fid)
                    taken.insert(0, fid)
                except ValueError as why:
                    stay.append(str(why))
        return c, taken, stay

    def edit(self, consequence_id: str, text: str) -> tuple[dict[str, Any], str]:
        """Reword a waiting consequence (a clock's outcome too), when the story has
        moved on from what it says. One that fired has played out: refused. Its
        triggers and effects stay; with a future fact (--fact), the new text is the
        fact it becomes. Returns (the consequence, its old text); raises ValueError."""
        if not str(text or "").strip():
            raise ValueError("Say what happens, in a sentence.")
        data = self.json_ops.load_json(self.consequences_file)
        c, error = self._find_active(data, consequence_id)
        if not c:
            raise ValueError(error)
        if c.get('fired'):
            raise ValueError(f"{c['id']} has fired already: what happened is its facts now "
                             f"(gm-note.sh edit).")
        if c.get('sealed'):
            raise ValueError(f"{c['id']} is sealed: the agent plot-weaver keeps it up.")
        before = c['consequence']
        c['consequence'] = " ".join(str(text).split())
        self.json_ops.save_json(self.consequences_file, data)
        return c, before

    def tick_from_session(self, on_the_way: bool = False) -> dict[str, list[dict[str, Any]]]:
        """tick() with the campaign as it stands."""
        return self.tick(self._scene_now(on_the_way))

    def _scene_now(self, on_the_way: bool = False) -> dict[str, Any]:
        """Where the character is, who is there and what time it is, for the state triggers.
        `on_the_way` (a journey's time, gm-session.sh move --takes): the character is at no
        place and nobody is present, so only the time can fire a consequence."""
        overview = self.json_ops.load_json("campaign-overview.json") or {}
        pos = overview.get("player_position", {})
        location = pos.get("current_location", "") if isinstance(pos, dict) else ""
        npcs = self.json_ops.load_json("npcs.json") or {}
        present = list(npcs_present(npcs, location, overview.get("scene")).keys())
        if on_the_way:                       # no place; only the party travels along
            location = ""
            present = list(npcs_present(npcs, "", overview.get("scene")).keys())
        return {"location": location, "game_time": overview.get("game_time", ""), "present_npcs": present}

    def resolve(self, consequence_id: str) -> bool:
        """
        Resolve a consequence by ID
        """
        data = self.json_ops.load_json(self.consequences_file)
        target, error = self._find_active(data, consequence_id)
        if not target:
            print(f"[ERROR] {error}", file=sys.stderr)
            return False

        resolved = None
        remaining = []

        for c in data.get('active', []):
            if c is target:
                resolved = c
                resolved['resolved'] = self.json_ops.get_timestamp()
                if 'resolved' not in data:
                    data['resolved'] = []
                data['resolved'].append(resolved)
            else:
                remaining.append(c)

        if resolved:
            data['active'] = remaining
            if self.json_ops.save_json(self.consequences_file, data):
                print(f"[SUCCESS] Resolved: {shown(resolved)}")
                return True
        else:
            print(f"[ERROR] Consequence '{consequence_id}' not found", file=sys.stderr)

        return False

    def show(self, consequence_id: str) -> str:
        """One in full, whether it waits, has fired or is resolved; raises ValueError."""
        every = {c['id'].lower(): c for c in [*self.list_resolved(), *self.check_pending()]}
        if str(consequence_id).lower() not in every:
            raise ValueError(f"No consequence '{consequence_id}' (gm-consequence.sh list has those that wait).")
        return "\n".join(show_lines(every[str(consequence_id).lower()], self.json_ops))

    def list_resolved(self) -> list[dict[str, Any]]:
        """
        Get all resolved consequences
        """
        data = self.json_ops.load_json(self.consequences_file)
        return data.get('resolved', [])


def describe_effects(effects) -> str:
    """What a consequence's effects will do when it fires, in words, or ''.

    Shown wherever pending consequences are listed, so the GM can see that a
    firing starts a clock or spreads a fact before deciding anything about it.
    """
    parts = []
    for e in effects or []:
        if not isinstance(e, dict):
            continue
        if e.get('type') == 'fact':
            parts.append(_fact_words(e))
        elif e.get('type') == 'start_clock':
            n = int(e.get('segments', 1))
            size = f"{n} segment{'s' if n != 1 else ''}"
            if e.get('on') == 'event':
                when = "advanced by hand"
            elif e.get('due_in'):
                when = f"full {e['due_in']} after it fires"
            elif e.get('due'):
                when = f"full at {e['due']}"
            else:  # a time clock without a due time: one day per segment
                when = f"full {n} day{'s' if n != 1 else ''} after it fires"
            text = (f"starts clock '{e.get('name')}'" + (f" ({e['text']})" if e.get('text') else "")
                    + f" ({size}, {when})")
            if e.get('consequence'):
                text += f", and when it is full: {e['consequence']}"
            parts.append(text)
        elif e.get('type') == 'tell':
            parts.append(f"tells {e.get('fact')} to {', '.join(e.get('holders') or [])}")
        elif e.get('type') == 'rule':
            parts.append(_rule_words(e))
    return "; ".join(parts)


def _fact_words(e: dict[str, Any]) -> str:
    """'becomes a fact, known to street, wrong (a version of f4)'."""
    if e.get('holders'):
        who = f"known to {', '.join(e['holders'])}"
    elif e.get('secret'):
        who = "known to nobody"
    else:
        who = "known to whoever is there"
    how = ""
    if e.get('truth'):
        how = f", {e['truth']}" + (f" (a version of {e['version_of']})" if e.get('version_of') else "")
    return f"becomes a fact, {who}{how}"


def _rule_words(e: dict[str, Any]) -> str:
    """'Standing of faction:police -3', 'Standing of faction:kin: point +1'."""
    whose = f" of {e['of']}" if e.get('of') else ""
    if 'change' in e:
        how = f"set to {e['set']}" if 'set' in e else f"{e['by']:+d}"
        return f"{e['change']}{whose}{' ' + e['axis'] if e.get('axis') else ''} {how}"
    if 'rate_of' in e:
        how = [f"rate {e['by']:+d}" if 'by' in e else "",
               f"point {e['toward']}" if 'toward' in e else "",
               f"point {e['shift']:+d}" if 'shift' in e else ""]
        return f"{e['rate_of']}{whose}: {', '.join(h for h in how if h)}"
    if 'state' in e:
        return f"{e['state']}{whose} to {e['to']}"
    field = 'add' if 'add' in e else 'remove'
    return f"{e['tokens']}{whose}: {field} " + ", ".join(f"{n} {k}" for k, n in e[field].items())


def _rule_effects(raws) -> list[dict[str, Any]]:
    """--rule-effect '<json>'...: each a world rule's effect, as a consequence effect."""
    import json

    from cli_output import emit_error
    out = []
    for raw in raws:
        try:
            given = json.loads(raw)
        except ValueError as error:
            sys.exit(emit_error(f"--rule-effect is JSON, e.g. '{{\"change\": \"Standing\", "
                                f"\"of\": \"faction:police\", \"by\": -3}}': {error}"))
        if not isinstance(given, dict):
            sys.exit(emit_error("--rule-effect is one JSON object"))
        out.append({'type': 'rule', **given})
    return out


def sentence(text) -> str:
    """The text with a full stop at the end, if it has none."""
    text = str(text or "").strip()
    return text if not text or text[-1] in ".!?]" else f"{text}."


def shown(c: dict[str, Any]) -> str:
    """What a consequence brings, as the GM may read it: one that the plot-weaver wrote is sealed
    until it fires (weave.py)."""
    return fact_file.SEAL if c.get('sealed') and not c.get('fired') else str(c.get('consequence', '?'))


def fact_trigger(c: dict[str, Any]) -> str:
    """What a consequence waits for from a recorded fact, in words (its on_fact
    triggers, joined); '' when it waits for nothing a fact gives."""
    return " / ".join(t['match'] for t in ConsequenceManager.structured_triggers(c)
                      if t['type'] == 'on_fact')


def _clock_max(json_ops, key: str):
    """A clock's segments: from the clocks file, or from the waiting consequence
    that starts it; None if neither has it."""
    clock = (json_ops.load_json("threat-clocks.json") or {}).get(key) if json_ops else None
    if isinstance(clock, dict):
        return clock.get('max', 1)
    store = (json_ops.load_json("consequences.json") or {}) if json_ops else {}
    for c in store.get('active', []):
        for e in c.get('effects') or []:
            if e.get('type') == 'start_clock' and e.get('name') == key:
                return e.get('segments', 1)
    return None


def trigger_words(t: dict[str, str], json_ops=None) -> str:
    """One trigger in words, as short as it goes and the same words as the reason
    it fires with: "clock Sealing at 2/3", "at The Saffron House", "Wren is
    here", "it is dusk (19–21)", "Wren dies", "the street learns f12", "Hunger of
    Ilaria at 4"; an on_fact trigger is its own text. Without json_ops a holder is
    named by its key."""
    from world_rules import holder_name
    ttype, match = t.get('type'), str(t.get('match', '')).strip()
    if ttype == 'on_clock':                                  # clock:<key>:<segment>
        key, _, segment = match.partition(':')[2].rpartition(':')
        mx = _clock_max(json_ops, key)
        return f"clock {key} at {segment}" + (f"/{mx}" if mx else "")
    if ttype == 'on_location':
        return f"at {match.partition(':')[2] or match}"
    if ttype == 'on_npc':
        return f"{holder_name(json_ops, match)} is here"
    if ttype == 'on_time':
        from time_manager import hours_of
        return f"it is {match} ({hours_of(match)})"
    if ttype == 'on_death':
        return f"{holder_name(json_ops, match)} dies"
    if ttype == 'on_learn':                   # "<who> learns <fact>" / "... learns about:<id>"
        who, _, what = match.partition(' learns ')
        if what.startswith('about:'):
            what = f"about {holder_name(json_ops, what[6:])}"
        return f"{'anyone' if who == 'anyone' else holder_name(json_ops, who)} learns {what}"
    if ttype == 'on_rule':                                   # <rule>:<value>@<holder>
        head, _, holder = match.partition('@')
        rule, _, value = head.rpartition(':')
        whose = f" of {holder_name(json_ops, holder)}" if holder and holder != 'world' else ""
        verb = "at" if value.lstrip('-').isdigit() else "is"
        return f"{rule}{whose} {verb} {value}"
    return match


def when_words(c: dict[str, Any], json_ops=None) -> str:
    """What a consequence waits for, in words: its triggers, any one of which
    fires it, and for one that was set back, what has to happen first."""
    words = " or ".join(trigger_words(t, json_ops) for t in ConsequenceManager.structured_triggers(c)) or "?"
    return words + (f", once the character has left {c['rests']}" if c.get('rests') else "")


def then_line(c: dict[str, Any], indent: str = "    ") -> str:
    """What happens when a consequence fires: its text, and what the script does
    then (starts a clock, tells a fact), so it can be weighed before firing it."""
    also = describe_effects(c.get('effects'))
    return f"{indent}Then: {sentence(shown(c))}" + (
        f" It also {also}." if also else "")


def show_lines(c: dict[str, Any], json_ops) -> list[str]:
    """One consequence, waiting, fired or resolved: what happens, what it waits for or why it fired,
    what the script does then, and its plots."""
    fired = c.get('fired')
    state = "resolved" if c.get('resolved') else "FIRED, not resolved yet" if fired else "waits"
    recorded = ", ".join((fired or {}).get('recorded') or [])
    return [f"{c['id']} ({state}{', off-screen' if c.get('offscreen') else ''}): {c['consequence'] if fired else shown(c)}",
            f"  Because: {fired.get('reason', '?')}" + (f"; recorded {recorded}" if recorded else "")
            if fired else f"  Waits for: {when_words(c, json_ops)}",
            *([f"  When it fires, it also {also}"] if (also := describe_effects(c.get('effects'))) and not fired else []),
            *([f"  Plot: {', '.join(c['plots'])}"] if c.get('plots') else [])]


def fired_lines(c: dict[str, Any], indent: str = "  ") -> list[str]:
    """A fired consequence (docs/conventions/output.md): what happens and what fired
    it, the command that closes it once played out, then what it did by itself (a
    fact told, a clock started)."""
    cid = c.get('id', '?')
    why = c.get('match_reason') or (c.get('fired') or {}).get('reason') or "fired by the GM"
    text = str(c.get('consequence', '?')).strip().rstrip('.')
    return ([f"{indent}[FIRED] {cid} {text} — {str(why).strip().rstrip('.')}",
             f"{indent}  Once played out: bash tools/gm-consequence.sh resolve {cid}"]
            + [f"{indent}  {line}" for line in c.get('effects_done') or []])


def unresolved(json_ops) -> list[dict[str, Any]]:
    """The consequences that fired and aren't resolved yet."""
    store = json_ops.load_json("consequences.json") or {}
    return [c for c in (store.get('active', []) if isinstance(store, dict) else [])
            if c.get('fired')]


def unresolved_lines(json_ops, before) -> list[str]:
    """After time passes: each consequence that had fired before it passed (the ids
    in `before`) and still isn't resolved. Played out and not resolved, or not
    played at all: the GM judges which."""
    lines = []
    for c in unresolved(json_ops):
        if c.get('id') in before:
            text = str(c.get('consequence', '?')).strip().rstrip('.')
            lines += [f"[CHECK] {c['id']} fired and isn't resolved: {text}",
                      f"  Play it out; once it is: bash tools/gm-consequence.sh resolve {c['id']}"]
    return lines


def print_fired(fired: list[dict[str, Any]]) -> None:
    """The consequences that just fired, as fired_lines."""
    for c in fired or []:
        print("\n".join(fired_lines(c, indent="")))


def build_parser():
    from cli_output import Parser
    from time_manager import all_hours
    parser = Parser(
        "gm-consequence.sh", "consequences: what waits to happen until something triggers it.",
        notes="A consequence waits, fires once, and is resolved once it has been played out.")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("add", help="something waits to happen", description=(
        "Something waits to happen. It fires once, when the first of its triggers matches; then you play "
        "it out, and its effects happen by themselves. A time limit (\"in 2 days\") is no trigger: it is "
        "a clock (gm-clock.sh add)."), notes=(
        f"""What --match says for each --trigger-type:
  on_location  "<place>": the party is there; for a site, at any of its locations (the places beside it: a trigger each)
  on_npc       "<npc>": they are in the scene (in the party, or gm-scene.sh enter)
  on_time      a word for the time of day, which means its hours on the game clock: {all_hours()}; any time after dark is three of them, a trigger each
  on_death     "<npc>" or player: gm-npc.sh kill or gm-player.sh kill records it
  on_clock     "<clock>": it is full; "<clock>:<segment>": it reaches that segment, a sign on the way
  on_learn     "<who> learns <fact id>" or "<who> learns about <who or what>": the first time; who is player, npc:<name>, street, public or anyone
  on_rule      "<rule>:<value>" or "<rule>:<value>@<holder>": a world rule reaches the value from either side, or enters the state ("Sea level:5", "Patience:0@faction:lull", "Addiction:hooked@npc:Wren")
  on_fact      "<the fact it waits for, in words>": when a recorded fact may be it, the output says so, and you fire it by judgment
Places, people and clocks must exist, but for a clock that a waiting consequence starts.

A world rule's effect (--rule-effect), as a rule's result has it, with "of":
  '{{"change": "Standing", "of": "faction:police", "by": -4}}'
  '{{"rate_of": "Standing", "of": "faction:kin", "shift": 1}}'

Examples:
  gm-consequence.sh add "Dekker's crew leans on Auntie Ro" --trigger-type on_location --match "The Lantern noodle stall"
  gm-consequence.sh add "The bolts on the tank hatch are new, and the paint around them is still soft" --trigger-type on_location --match "The Dry Quay" --fact
  gm-consequence.sh add "Patrols double on the Mile and the stations check IDs" --trigger-type on_clock --match "Crackdown:2" --offscreen --fact --holders street
  gm-consequence.sh add "The Fork bargains" "someone is alone with the chip"
  gm-consequence.sh add "Word gets out" "the job goes loud" --starts-clock "Vendetta" --clock-segments 3 --clock-on event
  gm-consequence.sh add "The witness reaches the Palimpsest" --trigger-type on_clock --match "Witness" --tell f42 --to "npc:Sister Lacuna\""""))
    p.add_argument("description", metavar="what happens", help="what you read when it fires")
    p.add_argument("trigger", metavar="fact it waits for", nargs="?",
                   help="the short form of --trigger-type on_fact --match")
    group = p.add_options("[--trigger-type <type> --match <what>]...",
                          "What fires it, as many as fit (the first to match does):")
    group.add_argument("--trigger-type", dest="trigger_type", action="append", metavar="type",
                       choices=ConsequenceManager.TRIGGER_TYPES,
                       help=", ".join(ConsequenceManager.TRIGGER_TYPES))
    group.add_argument("--match", action="append", metavar="what",
                       help="what of that type (below), one for each --trigger-type, in the same order")
    p.add_argument("--offscreen", action="store_true",
                   help="it happens where the character isn't: time doesn't stop for it, it goes into "
                        "the timeline")
    p.add_argument("--plot", action="append", dest="plots", metavar="plot", default=[],
                   help="a plot it belongs to")
    group = p.add_options("[--fact [<its options>]]",
                          "Its fact: when it fires, its text is recorded as one, so write it as the fact:")
    group.add_argument("--fact", action="store_true",
                       help="record it. One fact for each consequence: versions for different people are "
                            "consequences of their own")
    group.add_argument("--holders", action="append", metavar="holder", default=[],
                       help="who will know it, whoever does it or sees it; without it whoever is there "
                            "when it fires, and off-screen nobody")
    group.add_argument("--secret", action="store_true", help="nobody will know it")
    group.add_argument("--truth", choices=("partial", "wrong"),
                       help="half of a truth, or a lie (a rumour about a plan is a version of the plan's "
                            "fact)")
    group.add_argument("--version-of", dest="version_of", metavar="fact id", help="the fact it is a version of")
    group.add_argument("--about", action="append", metavar="who or what", default=[],
                       help="who or what it concerns, besides the names in it")
    group.add_argument("--at", metavar="place", help="where it will happen")
    group = p.add_options("[--tell <fact id>... --to <holder>...]", "Who learns recorded facts when it fires:")
    group.add_argument("--tell", action="append", metavar="fact id", default=[], help="a fact")
    group.add_argument("--to", action="append", metavar="holder", default=[], help="who learns it, or each of them")
    p.add_argument("--rule-effect", dest="rule_effects", action="append", metavar="JSON", default=[],
                   help="what it does to a world rule (below)")
    group = p.add_options("[--starts-clock <name> [<its options>]]",
                          "A clock that starts when it fires, unless it exists already:")
    group.add_argument("--starts-clock", dest="starts_clock", metavar="name",
                       help="its short name; consequences can wait for it at once")
    group.add_argument("--clock-text", dest="clock_text", metavar="text", help="what it is about")
    group.add_argument("--clock-segments", dest="clock_segments", type=int, metavar="N", default=1,
                       help="how many steps until it is full (1)")
    group.add_argument("--clock-on", dest="clock_on", default="time", choices=("time", "event"),
                       help="time: it fills as game time passes (the default); event: it moves by hand")
    group.add_argument("--clock-due-in", dest="clock_due_in", metavar="duration",
                       help="due this long after the consequence fires (3d)")
    group.add_argument("--clock-due", dest="clock_due", metavar="time", help='or due at "YYYY-MM-DD HH:MM"')
    group.add_argument("--clock-consequence", dest="clock_consequence", metavar="text",
                       help="what happens when it is full")

    sub.add_parser("list", help="what waits, and what has fired and isn't resolved yet")
    sub.add_parser("tick", help="fire what matches the scene now; a move and passing time do it by themselves")
    p = sub.add_parser("fire", help="fire one by hand: what it waits for has happened")
    p.add_argument("id", help="the consequence (c12)")
    p.add_argument("--because", dest="by_fact", metavar="fact id", help="the recorded fact that it waited for")
    p.add_argument("--reason", metavar="text", help="or what happened")
    p = sub.add_parser("show", help="one in full: what it waits for or why it fired, its effects and plots")
    p.add_argument("ids", nargs="+", metavar="id", help="the consequence")
    p = sub.add_parser("resolve", help="it has fired and been played out, or nothing brings it about any more")
    p.add_argument("id", help="the consequence")
    p = sub.add_parser("rearm", help="it fired at the wrong moment: it hasn't happened, and waits again", description=(
        "It fired at the wrong moment: it hasn't happened, and waits again. The facts it recorded are taken "
        "back, and it won't go off before the character has left where they are now."))
    p.add_argument("id", help="the consequence")
    p = sub.add_parser("edit", help="reword one that waits, when the story has moved on", description=(
        "Reword one that waits (a clock's outcome too), when the story has moved on. Its triggers and "
        "effects stay."))
    p.add_argument("id", help="the consequence")
    p.add_argument("text", metavar="what happens", help="as it stands now")
    sub.add_parser("log", help="why each one fired")
    sub.add_parser("list-resolved", help="the resolved ones")
    return parser


def main():
    """CLI interface for consequence management"""
    from cli_output import emit_error
    args = build_parser().parse_args()

    manager = ConsequenceManager()

    triggers, effects = [], []
    if args.action == 'add':
        types, matches = args.trigger_type or [], args.match or []
        if len(types) != len(matches):
            sys.exit(emit_error(f"{len(types)} --trigger-type but {len(matches)} --match: "
                                f"give exactly one --match per --trigger-type, in the same order"))
        triggers = [{'type': t, 'match': m} for t, m in zip(types, matches, strict=True)]
        clock_flags = [args.clock_due_in, args.clock_due, args.clock_consequence, args.clock_text]
        if any(clock_flags) and not args.starts_clock:
            sys.exit(emit_error("--clock-... options describe the clock that --starts-clock starts; "
                                "give --starts-clock \"<name>\" too"))
        effects = []
        fact_fields = {'holders': args.holders, 'secret': args.secret, 'truth': args.truth,
                       'version_of': args.version_of, 'about': args.about, 'at': args.at}
        if args.fact:
            effects.append({'type': 'fact', **{k: v for k, v in fact_fields.items() if v}})
        elif any(fact_fields.values()):
            sys.exit(emit_error("--holders, --secret, --truth, --version-of, --about and --at "
                                "describe the fact it becomes: give --fact too"))
        if bool(args.tell) != bool(args.to):
            sys.exit(emit_error("--tell <fact id> and --to <holder> go together"))
        for fact_id in dict.fromkeys(args.tell):
            effects.append({'type': 'tell', 'fact': fact_id, 'holders': list(args.to)})
        effects += _rule_effects(args.rule_effects)
        if args.starts_clock:
            effect = {'type': 'start_clock', 'name': args.starts_clock,
                      'segments': args.clock_segments, 'on': args.clock_on}
            for key, value in (('due_in', args.clock_due_in), ('due', args.clock_due),
                               ('consequence', args.clock_consequence), ('text', args.clock_text)):
                if value:
                    effect[key] = value
            effects.append(effect)

    if args.action == 'add':
        cid = manager.add_consequence(args.description, args.trigger, triggers=triggers,
                                      effects=effects, plots=args.plots,
                                      offscreen=args.offscreen)
        if not cid:
            sys.exit(1)
        from recall_notes import event_lines
        for line in event_lines(manager.campaign_dir, [f"consequence:{cid}"]):
            print(line)

    elif args.action == 'list':
        pending = manager.check_pending()
        if not pending:
            print("No pending consequences")
        else:
            print(f"{len(pending)} pending consequences:")
            for c in pending:
                then = describe_effects(c.get('effects'))
                if c.get('fired'):
                    print(f"  {c['id']} FIRED, not resolved yet: {c['consequence']} "
                          f"(because: {c['fired'].get('reason', '?')})")
                    continue
                print(f"  {c['id']} {shown(c)} (waits for: {when_words(c, manager.json_ops)})"
                      + (f"; when it fires, {then}" if then else ""))

    elif args.action == 'show':
        from cli_output import show_each
        sys.exit(show_each(args.ids, manager.show))

    elif args.action == 'tick':
        print_fired(manager.tick_from_session()['fired'])

    elif args.action == 'log':
        prov = manager.get_provenance()
        if not prov:
            print("No reactive firings logged")
        else:
            print(f"{len(prov)} reactive firing(s):")
            for p in prov:
                print(f"  {p['id']} {p['consequence']}")
                print(f"      ↳ {p['reason']} @ {p['fired_at']}")

    elif args.action == 'edit':
        try:
            c, before = manager.edit(args.id, args.text)
        except ValueError as error:
            sys.exit(emit_error(str(error)))
        print(f"[SUCCESS] {c['id']} reworded (was: {before})")

    elif args.action == 'rearm':
        try:
            c, taken, stay = manager.rearm(args.id)
        except ValueError as error:
            print(f"[ERROR] {error}", file=sys.stderr)
            sys.exit(1)
        print(f"[SUCCESS] {c['id']} hasn't happened. It waits again for: {when_words(c, manager.json_ops)}")
        if taken:
            print(f"  Taken back, what it had recorded: {', '.join(taken)}")
        for why in stay:
            print(f"  {why}")
        if done := describe_effects([e for e in c.get('effects') or [] if e.get('type') not in ('fact', 'facts')]):
            print(f"  [CHECK] This it also did, and it stays done: {done}")

    elif args.action == 'fire':
        hit = manager.fire(args.id, args.reason, args.by_fact)
        if not hit:
            sys.exit(1)
        print_fired([hit])

    elif args.action == 'resolve':
        import antagonist
        waited = antagonist.next_step(manager.json_ops)
        if not manager.resolve(args.id):
            sys.exit(1)
        for line in [] if waited else antagonist.next_step(manager.json_ops):
            print(line)                     # their step has played out just now

    elif args.action == 'list-resolved':
        resolved = manager.list_resolved()
        for c in resolved:
            fired = c.get('fired') or {}
            print(f"  {c['id']} {c['consequence']} (because: {fired.get('reason', '?')}"
                  f"{', ' + fired['game_time'].replace('T', ' ') if fired.get('game_time') else ''})")
        if not resolved:
            print("No resolved consequences")


if __name__ == "__main__":
    main()
