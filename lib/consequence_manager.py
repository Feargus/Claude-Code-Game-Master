"""The campaign's consequences: what waits to happen until something triggers it. What it can wait
for is in consequence_triggers.py, what it does by itself in consequence_effects.py."""

import json
import re
from typing import Any

import facts as fact_file
from consequence_effects import carry_out, describe_effects
from consequence_effects import checked as checked_effect
from consequence_triggers import TYPES, reason_now, trigger_words
from consequence_triggers import checked as checked_trigger
from entity_manager import EntityManager, npcs_present


def next_id(data: dict[str, Any]) -> str:
    """The id the next consequence gets: c and one past every number given, waiting, resolved or
    removed with what it waited on (as facts count: f12), so no id is given twice."""
    numbers = [int(str(c.get('id'))[1:]) for key in ('active', 'resolved', 'removed')
               for c in data.get(key) or []
               if isinstance(c, dict) and re.fullmatch(r"c\d+", str(c.get('id', '')))]
    return f"c{max(numbers, default=0) + 1}"


def no_longer_wait(json_ops, waits_on_it, what: str) -> list[str]:
    """`what` ("clock Tracker", "rule Bleed") is gone, and what waited only on it goes too: to the
    `removed` list of consequences.json, with the time, so its id is never given again. One that also
    waits on something else keeps its other triggers, and what has fired stays. `waits_on_it`: whether a
    trigger is one of those. Returns the ids of the consequences removed."""
    store = json_ops.load_json("consequences.json") or {}
    kept, removed, changed = [], [], False
    for c in store.get("active", []):
        rest = [t for t in c.get("triggers") or [] if not waits_on_it(t)]
        if c.get("fired") or len(rest) == len(c.get("triggers") or []):
            kept.append(c)
            continue
        changed = True
        if rest:
            kept.append(dict(c, triggers=rest))
        else:
            removed.append(dict(c, removed=json_ops.get_timestamp(), removed_with=what))
    if changed:
        json_ops.save_json("consequences.json", {**store, "active": kept,
                                                 **({"removed": [*(store.get("removed") or []), *removed]} if removed else {})})
    return [c.get("id") for c in removed]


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

    def __init__(self, world_state_dir: str | None = None):
        super().__init__(world_state_dir)
        self.consequences_file = "consequences.json"
        self._ensure_file()

    def _ensure_file(self):
        """Ensure consequences file has proper structure"""
        data = self.json_ops.load_json(self.consequences_file)
        if not isinstance(data, dict) or 'active' not in data:
            data = {'active': [], 'resolved': []}
            self.json_ops.save_json(self.consequences_file, data)

    def add_consequence(self, description: str, trigger: str | None = None,
                        trigger_type: str | None = None, match: str | None = None,
                        triggers: list[dict[str, str]] | None = None,
                        effects: list[dict[str, Any]] | None = None, plots=None,
                        offscreen: bool = False, sealed: bool = False, owner: str = "") -> str:
        """Something waits to happen. Returns its id; raises ValueError, and records nothing, when
        any part of it is refused.

        `triggers`: each {"type", "match"} (consequence_triggers.py); the first to match fires it.
        `trigger_type` and `match` are one of them; `trigger` alone is the fact it waits for, an
        on_fact trigger, judged by the GM when facts are recorded. Next to other triggers it is
        ignored, with a note: they are put into words where shown, so a label would only say the
        same thing another way. `effects`: what the script does when it fires
        (consequence_effects.py). `offscreen`: it happens where the character isn't, and never
        stops time. `sealed`: the GM isn't to read it before it fires (shown). `owner`: the faction
        whose deed it is (regard.py)."""
        given = [*(triggers or []), *([{'type': trigger_type, 'match': match}] if trigger_type else [])]
        text = str(trigger or '').strip()
        if not given and not text:
            raise ValueError("A consequence needs a trigger: the fact it waits for as text, or --trigger-type with "
                             "--match. Nothing was recorded.")
        checked = [checked_trigger(self.json_ops, t) for t in given or [{'type': 'on_fact', 'match': text}]]
        does = [checked_effect(self.json_ops, e) for e in effects or []]
        from plot_manager import resolve_plots
        plot_keys, errors = resolve_plots(self.json_ops, plots)
        if errors:
            raise ValueError(" ".join(errors))
        data = self.json_ops.load_json(self.consequences_file)
        new = {'id': next_id(data), 'consequence': description, 'triggers': checked,
               'created': self.json_ops.get_timestamp()}
        for field, value in (('effects', does), ('plots', plot_keys), ('offscreen', offscreen), ('sealed', sealed), ('owner', owner)):
            if value:
                new[field] = value
        data.setdefault('active', []).append(new)
        self.json_ops.save_json(self.consequences_file, data)
        print(f"[SUCCESS] Added consequence {new['id']}")
        if given and text:
            print(f"[NOTE] Trigger text ignored: {', '.join(dict.fromkeys(t['type'] for t in checked))} needs none.")
        return new['id']

    def check_pending(self, world_state: dict[str, Any] | None = None) -> list[dict[str, Any]]:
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

    def _carry_out(self, hits: list[dict[str, Any]]) -> None:
        """Carry out the effects of consequences that just fired, after consequences.json is
        saved. Each hit gets `effects_done`: what happened, in words."""
        for hit in hits:
            done = carry_out(self, hit)
            if hit.get('owner'):
                from regard import went_off
                done.append(went_off(self.json_ops, hit))
            if done:
                hit['effects_done'] = done
            self._keep_recorded(hit)

    def _keep_recorded(self, hit: dict[str, Any]) -> None:
        """Note which facts a firing recorded, for `rearm`, which takes them back."""
        data = self.json_ops.load_json(self.consequences_file)
        c = next((c for c in data.get('active', []) if c.get('id') == hit['id']), None)
        if hit.get('recorded') and c and c.get('fired'):
            c['fired']['recorded'] = hit['recorded']
            self.json_ops.save_json(self.consequences_file, data)

    @staticmethod
    def structured_triggers(consequence: dict[str, Any]) -> list[dict[str, str]]:
        """What the consequence waits for: its triggers, each {"type", "match"}."""
        return consequence.get('triggers') or []

    def _matches_now(self, consequence: dict[str, Any], world_state: dict[str, Any]) -> str:
        """Why a state trigger of this consequence matches now, or '' if none does. An event (on_death,
        on_clock) never matches here; it fires where the event is recorded."""
        return next((reason for t in self.structured_triggers(consequence) if (reason := reason_now(t, world_state))), '')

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
                     reason: str, by_fact: str | None = None) -> dict[str, Any]:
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

    def _find_active(self, data: dict[str, Any], consequence_id: str) -> dict[str, Any]:
        """The consequence with this id that waits, or has fired and isn't resolved; raises ValueError."""
        cid = str(consequence_id).strip().lower()
        found = next((c for c in data.get('active', []) if cid and str(c.get('id', '')).lower() == cid), None)
        if found is None:
            raise ValueError(f"No active consequence '{consequence_id}'")
        return found

    def fire(self, consequence_id: str, reason: str | None = None,
             by_fact: str | None = None) -> dict[str, Any]:
        """The GM fires a consequence by hand (its condition happened in the story).

        `by_fact` names the recorded fact that fulfilled it; the consequence and
        the log keep the link. Firing is not resolving: it is to be played out,
        then resolved. One that has fired already is refused.
        Returns the fired consequence; raises ValueError.
        """
        data = self.json_ops.load_json(self.consequences_file)
        c = self._find_active(data, consequence_id)
        if c.get('fired'):
            raise ValueError(f"{c['id']} has fired already ({c['fired'].get('reason', '?')}). "
                             f"Play it out and resolve it (gm-consequence.sh resolve {c['id']}); if the "
                             f"moment was wrong, set it back: gm-consequence.sh rearm {c['id']}")
        fact = self._find_fact(by_fact) if by_fact else {}
        if by_fact and not fact:
            raise ValueError(f"No fact '{by_fact}'")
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
        c = self._find_active(data, consequence_id)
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
        c = self._find_active(data, consequence_id)
        if c.get('fired'):
            raise ValueError(f"{c['id']} has fired already: what happened is its facts now "
                             f"(gm-note.sh edit).")
        if c.get('sealed'):
            raise ValueError(f"{c['id']} is sealed: the agent who wrote it keeps it up.")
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

    def resolve(self, consequence_id: str) -> dict[str, Any]:
        """It has been played out, or nothing brings it about any more. Returns it; raises ValueError."""
        data = self.json_ops.load_json(self.consequences_file)
        c = self._find_active(data, consequence_id)
        c['resolved'] = self.json_ops.get_timestamp()
        data['active'] = [other for other in data['active'] if other is not c]
        data.setdefault('resolved', []).append(c)
        self.json_ops.save_json(self.consequences_file, data)
        return c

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


def sentence(text) -> str:
    """The text with a full stop at the end, if it has none."""
    text = str(text or "").strip()
    return text if not text or text[-1] in ".!?]" else f"{text}."


def shown(c: dict[str, Any]) -> str:
    """What a consequence brings, as the GM may read it: what an agent wrote is sealed until it
    fires (weave.py, regard.py)."""
    return fact_file.SEAL if c.get('sealed') and not c.get('fired') else str(c.get('consequence', '?'))


def fact_trigger(c: dict[str, Any]) -> str:
    """What a consequence waits for from a recorded fact, in words (its on_fact
    triggers, joined); '' when it waits for nothing a fact gives."""
    return " / ".join(t['match'] for t in ConsequenceManager.structured_triggers(c)
                      if t['type'] == 'on_fact')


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
        "gm-consequence.sh", "consequences: what waits to happen until something triggers it.", manager=ConsequenceManager,
        notes="A consequence waits, fires once, and is resolved once it has been played out.")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("add", run=_cmd_add, help="something waits to happen", description=(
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
  '{{"change": "Relation", "of": "kin+hardtop", "by": -4}}'
  '{{"rate_of": "Relation", "of": "kin+hardtop", "shift": 1}}'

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
                       choices=TYPES,
                       help=", ".join(TYPES))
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

    sub.add_parser("list", run=_cmd_list, help="what waits, and what has fired and isn't resolved yet")
    sub.add_parser("tick", run=_cmd_tick, help="fire what matches the scene now; a move and passing time do it by themselves")
    p = sub.add_parser("fire", run=_cmd_fire, help="fire one by hand: what it waits for has happened")
    p.add_argument("id", help="the consequence (c12)")
    p.add_argument("--because", dest="by_fact", metavar="fact id", help="the recorded fact that it waited for")
    p.add_argument("--reason", metavar="text", help="or what happened")
    p = sub.add_parser("show", run=_cmd_show, help="one in full: what it waits for or why it fired, its effects and plots")
    p.add_argument("ids", nargs="+", metavar="id", help="the consequence")
    p = sub.add_parser("resolve", run=_cmd_resolve, help="it has fired and been played out, or nothing brings it about any more")
    p.add_argument("id", help="the consequence")
    p = sub.add_parser("rearm", run=_cmd_rearm, help="it fired at the wrong moment: it hasn't happened, and waits again", description=(
        "It fired at the wrong moment: it hasn't happened, and waits again. The facts it recorded are taken "
        "back, and it won't go off before the character has left where they are now."))
    p.add_argument("id", help="the consequence")
    p = sub.add_parser("edit", run=_cmd_edit, help="reword one that waits, when the story has moved on", description=(
        "Reword one that waits (a clock's outcome too), when the story has moved on. Its triggers and "
        "effects stay."))
    p.add_argument("id", help="the consequence")
    p.add_argument("text", metavar="what happens", help="as it stands now")
    sub.add_parser("log", run=_cmd_log, help="why each one fired")
    sub.add_parser("list-resolved", run=_cmd_list_resolved, help="the resolved ones")
    return parser


def _cmd_add(manager, args) -> None:
    from recall_notes import event_lines
    cid = manager.add_consequence(args.description, args.trigger, triggers=_triggers(args), plots=args.plots,
                                  effects=[*_fact_effect(args), *_tell_effects(args), *_rule_effects(args.rule_effects),
                                           *_clock_effect(args)], offscreen=args.offscreen)
    for line in event_lines(manager.campaign_dir, [f"consequence:{cid}"]):
        print(line)


def _triggers(args) -> list[dict[str, str]]:
    types, matches = args.trigger_type or [], args.match or []
    if len(types) != len(matches):
        raise ValueError(f"{len(types)} --trigger-type but {len(matches)} --match: give exactly one --match per "
                         f"--trigger-type, in the same order")
    return [{'type': t, 'match': m} for t, m in zip(types, matches, strict=True)]


def _fact_effect(args) -> list[dict[str, Any]]:
    fields = {'holders': args.holders, 'secret': args.secret, 'truth': args.truth,
              'version_of': args.version_of, 'about': args.about, 'at': args.at}
    if any(fields.values()) and not args.fact:
        raise ValueError("--holders, --secret, --truth, --version-of, --about and --at describe the fact it becomes: "
                         "give --fact too")
    return [{'type': 'fact', **{k: v for k, v in fields.items() if v}}] if args.fact else []


def _tell_effects(args) -> list[dict[str, Any]]:
    if bool(args.tell) != bool(args.to):
        raise ValueError("--tell <fact id> and --to <holder> go together")
    return [{'type': 'tell', 'fact': fact_id, 'holders': list(args.to)} for fact_id in dict.fromkeys(args.tell)]


def _rule_effects(raws) -> list[dict[str, Any]]:
    """--rule-effect '<json>'...: each a world rule's effect, as a consequence effect."""
    out = []
    for raw in raws:
        try:
            given = json.loads(raw)
        except ValueError as error:
            raise ValueError(f"--rule-effect is JSON, e.g. '{{\"change\": \"Relation\", \"of\": \"kin+hardtop\", "
                             f"\"by\": -3}}': {error}") from error
        if not isinstance(given, dict):
            raise ValueError("--rule-effect is one JSON object")
        out.append({'type': 'rule', **given})
    return out


def _clock_effect(args) -> list[dict[str, Any]]:
    more = {'due_in': args.clock_due_in, 'due': args.clock_due, 'consequence': args.clock_consequence,
            'text': args.clock_text}
    if any(more.values()) and not args.starts_clock:
        raise ValueError("--clock-... options describe the clock that --starts-clock starts; give --starts-clock "
                         "\"<name>\" too")
    return [{'type': 'start_clock', 'name': args.starts_clock, 'segments': args.clock_segments, 'on': args.clock_on,
             **{k: v for k, v in more.items() if v}}] if args.starts_clock else []


def _cmd_list(manager, _args) -> None:
    pending = manager.check_pending()
    print(f"{len(pending)} pending consequences:" if pending else "No pending consequences")
    for c in pending:
        if c.get('fired'):
            print(f"  {c['id']} FIRED, not resolved yet: {c['consequence']} (because: {c['fired'].get('reason', '?')})")
            continue
        then = describe_effects(c.get('effects'))
        print(f"  {c['id']} {shown(c)} (waits for: {when_words(c, manager.json_ops)})"
              + (f"; when it fires, {then}" if then else ""))


def _cmd_show(manager, args) -> int:
    from cli_output import show_each
    return show_each(args.ids, manager.show)


def _cmd_tick(manager, _args) -> None:
    print_fired(manager.tick_from_session()['fired'])


def _cmd_log(manager, _args) -> None:
    log = manager.get_provenance()
    print(f"{len(log)} reactive firing(s):" if log else "No reactive firings logged")
    for p in log:
        print(f"  {p['id']} {p['consequence']}\n      ↳ {p['reason']} @ {p['fired_at']}")


def _cmd_edit(manager, args) -> None:
    c, before = manager.edit(args.id, args.text)
    print(f"[SUCCESS] {c['id']} reworded (was: {before})")


def _cmd_rearm(manager, args) -> None:
    c, taken, stay = manager.rearm(args.id)
    print(f"[SUCCESS] {c['id']} hasn't happened. It waits again for: {when_words(c, manager.json_ops)}")
    if taken:
        print(f"  Taken back, what it had recorded: {', '.join(taken)}")
    for why in stay:
        print(f"  {why}")
    if done := describe_effects([e for e in c.get('effects') or [] if e.get('type') not in ('fact', 'facts')]):
        print(f"  [CHECK] This it also did, and it stays done: {done}")


def _cmd_fire(manager, args) -> None:
    print_fired([manager.fire(args.id, args.reason, args.by_fact)])


def _cmd_resolve(manager, args) -> None:
    import antagonist
    waited = antagonist.next_step(manager.json_ops)
    print(f"[SUCCESS] Resolved: {shown(manager.resolve(args.id))}")
    for line in [] if waited else antagonist.next_step(manager.json_ops):
        print(line)                              # their step has played out just now


def _cmd_list_resolved(manager, _args) -> None:
    resolved = manager.list_resolved()
    for c in resolved:
        fired = c.get('fired') or {}
        when = f", {fired['game_time'].replace('T', ' ')}" if fired.get('game_time') else ""
        print(f"  {c['id']} {c['consequence']} (because: {fired.get('reason', '?')}{when})")
    if not resolved:
        print("No resolved consequences")
