#!/usr/bin/env python3
"""Note/fact management module for GM tools."""

import contextlib
import io
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

# Add lib directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

import facts as fact_file
import sites
from campaign_manager import CampaignManager
from game_time import STORED_FORMAT, current_time, stored_time
from json_ops import JsonOperations

TRUTH_VALUES = ("partial", "wrong")  # a missing `truth` means true
BEAT_FIELDS = ("fact", "about", "not_about", "holders", "also", "secret", "truth", "version_of",
               "at", "nowhere", "plot", "when", "from")          # of a fact given as JSON


def with_plot(item: dict) -> dict:
    """A fact or a development given as JSON, with the plots named under "plots" in its
    field "plot"."""
    if "plots" not in item:
        return item
    named = []
    for value in (item.get("plot"), item["plots"]):
        named += [value] if isinstance(value, str) else list(value or [])
    return {**{k: v for k, v in item.items() if k != "plots"}, "plot": list(dict.fromkeys(named))}


def check_attitude(raw) -> tuple:
    """(attitude, '') or ('', why it was refused). An attitude is one or more
    adjectives, comma separated ("wary", "fond, exasperated"), never a sentence:
    a whole relationship written into it ("a regular at Seo's, polite; does not know
    Dogen beyond sight") would hide plain facts from the player. Empty is fine: not everyone has an attitude."""
    words = [w.strip() for w in str(raw or "").strip().rstrip(".").split(",")]
    words = [w for w in words if w]
    if any(re.search(r"[.;:!?]", w) or len(w.split()) > 2 for w in words):
        return "", (f"The attitude is one or more adjectives, comma separated (\"wary\", "
                    f"\"fond, exasperated\"), not a sentence: '{raw}'. Leave it out for someone "
                    f"with no attitude; what they know, remember or do is its own fact "
                    f"(gm-note.sh).")
    return ", ".join(words), ""


def _person(cid: str, player: str) -> str:
    """An id as a name in a sentence: npc:Mama Seo -> Mama Seo, player -> the player's name."""
    return player if cid == "player" else cid.partition(":")[2] or cid


def current_attitudes(facts: list) -> dict:
    """{(holder id, about id): fact} for the newest attitude of each pair: the one
    that counts. Older ones stay as the record of how it changed."""
    newest = {}
    for f in facts:
        if f.get('attitude') and f.get('holders') and f.get('about'):
            key = (f['holders'][0], f['about'][0])
            if key not in newest or fact_file.number(f) > fact_file.number(newest[key]):
                newest[key] = f
    return newest


def fact_text(entry, player: str = "the character") -> str:
    """A fact's text as the GM should read it, wherever it is shown or searched:
    a secret (holders recorded and empty: nobody knows it yet) is marked [SECRET], one
    that others know but the player character doesn't is marked [HIDDEN FROM PLAYER],
    a wrong or partial version is marked with the id of the truth. An attitude,
    stored as its adjectives only, is written out: "Mama Seo regards Dogen: fond"
    (`player` is the player character's name; "the character" if not given). A sealed fact
    is only its mark (facts.shown)."""
    if entry.get('sealed'):
        return fact_file.shown(entry)
    text = str(entry.get('fact', ''))
    if entry.get('attitude') and entry.get('holders') and entry.get('about'):
        text = (f"{_person(entry['holders'][0], player)} regards "
                f"{_person(entry['about'][0], player)}: {text}")
    holders = entry.get('holders')
    if holders == []:
        text = f"[SECRET] {text}"
    elif isinstance(holders, list) and not {'player', 'public'} & set(holders):
        text = f"[HIDDEN FROM PLAYER] {text}"     # who knows it: the NPC block
    truth, of = entry.get('truth'), entry.get('version_of')
    if truth == 'wrong':
        return f"[WRONG; the truth is {of}] {text}" if of else f"[WRONG] {text}"
    if truth == 'partial':
        return f"[PARTIAL; fuller: {of}] {text}" if of else f"[PARTIAL] {text}"
    return text


_WEEKDAYS = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
_NUMBERS = "one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august",
           "september", "october", "november", "december")
DAY_WORDS = re.compile(        # words that point ahead
    rf"\b(?:(?:{_WEEKDAYS})(?:\s+(?:morning|afternoon|evening|night|noon|midnight))?"
    rf"|tomorrow|tonight|after dark|next (?:week|month)|noon|midnight"
    rf"|in (?:\d+|an?|{_NUMBERS}) (?:minutes?|hours?|days?|weeks?))\b", re.IGNORECASE)
CLOCK_TIMES = re.compile(      # "at 23:40", "07:39", "by 9", "four o'clock"
    rf"\b(?:(?:at|by|until|before) )?(?P<hour>\d{{1,2}}):(?P<minute>\d{{2}})\b"
    rf"|\b(?:at|by|until|before) (?P<bare>\d{{1,2}})\b(?!:)"
    rf"|\b(?P<said>{_NUMBERS}|\d{{1,2}}) o.clock\b", re.IGNORECASE)
_MONTH = "|".join(_MONTHS)
DATES = re.compile(rf"\b(?P<year>\d{{4}})-(?P<month>\d{{2}})-(?P<day>\d{{2}})\b"
                   rf"|\b(?P<day2>\d{{1,2}}) (?P<month2>{_MONTH})\b"
                   rf"|\b(?P<month3>{_MONTH}) (?P<day3>\d{{1,2}})\b", re.IGNORECASE)
AHEAD = timedelta(minutes=30)  # a clock time this close is the fact's own moment


def _dates(text: str, year: int) -> list:
    """The days a text names ("2189-06-11", "15 June", "June 15"), the year the game's
    when it gives none."""
    found = []
    for m in DATES.finditer(text):
        try:
            if m["year"]:
                found.append(datetime(int(m["year"]), int(m["month"]), int(m["day"])).date())
            else:
                month, day = (m["month2"], m["day2"]) if m["month2"] else (m["month3"], m["day3"])
                found.append(datetime(year, _MONTHS.index(month.lower()) + 1, int(day)).date())
        except ValueError:
            continue
    return found


def _times_of_day(m: re.Match) -> list[tuple[int, int]]:
    """The times of day a clock time can mean ("four o'clock": 4 and 16; "at 9": 9 and 21)."""
    if m["hour"]:
        hours, minute = [int(m["hour"])], int(m["minute"])
    else:
        said = (m["bare"] or m["said"]).lower()
        hour = int(said) if said.isdigit() else _NUMBERS.split("|").index(said) + 1
        hours, minute = ([hour, hour + 12] if hour < 12 else [hour]), 0
    return [(h, minute) for h in hours if h <= 23 and minute <= 59]


def _ahead(m: re.Match, now: datetime) -> bool:
    """Whether a clock time lies more than AHEAD after `now`, that day."""
    return any(now.replace(hour=h, minute=minute) > now + AHEAD for h, minute in _times_of_day(m))


def _has_clock(words: str, due) -> bool:
    """Whether a clock is `due` at the time of day these words name. A day alone
    ("tomorrow") names none."""
    times = [t for m in CLOCK_TIMES.finditer(words) for t in _times_of_day(m)]
    times += [(hour, 0) for word, hour in (("noon", 12), ("midnight", 0))
              if re.search(rf"\b{word}\b", words, re.IGNORECASE)]
    return any((d.hour, d.minute) in times for d in due)


def times_named(text: str, now: datetime | None = None) -> list[str]:
    """The times ahead a fact's text names ("Thursday noon", "at 23:40", "four
    o'clock", "tomorrow"), each once, in the text's order: a deadline or a meeting set
    in play is a clock due then, or nothing fires when it comes. Words that point
    ahead always count. A clock time counts when the text names no earlier day than
    `now` (the game time) and it lies more than AHEAD after it, or the text names a
    later day: the time of what the fact tells, or of something on an earlier day, is
    past. Without `now`, every clock time counts."""
    text = str(text or "")
    found = [(m.start(), m.group(0)) for m in DAY_WORDS.finditer(text)]
    days = _dates(text, now.year) if now else []
    if not (now and any(d < now.date() for d in days)):
        later = bool(now) and any(d > now.date() for d in days)
        found += [(m.start(), m.group(0)) for m in CLOCK_TIMES.finditer(text)
                  if not now or later or _ahead(m, now)]
    return list(dict.fromkeys(words for _, words in sorted(found)))


def time_note(fact_id: str, text: str, plots=(), now: datetime | None = None, due=()) -> str:
    """The [CHECK] text for a fact that names a time ahead of `now` (the game time) at
    which no clock is `due` (threat_clocks.due_times), or ''; the clock goes into the
    fact's plots."""
    named = [words for words in times_named(text, now) if not _has_clock(words, due)]
    if not named:
        return ""
    return (f"{fact_id} names a time ({', '.join(named)}): if it is a deadline or a meeting "
            f"with no clock yet: bash tools/gm-clock.sh add \"<name>\" 1 --due "
            f"\"YYYY-MM-DD HH:MM\" --consequence \"<what happens then>\""
            + "".join(f" --plot \"{p}\"" for p in plots))


FACT_ID = re.compile(r"f\d+")


def tell_words(words) -> tuple[list[str], list[str]]:
    """`tell`'s words split: the leading fact ids (f and a number: no one is called
    that), then who learns them. Raises ValueError."""
    words = list(words)
    count = next((i for i, w in enumerate(words) if not FACT_ID.fullmatch(w)), len(words))
    if count == 0:
        raise ValueError(f"'{words[0]}' is no fact: gm-note.sh tell <fact id>... <holder>..., "
                         f"the facts first. Nothing was told.")
    if count == len(words):
        raise ValueError("Who learns it? gm-note.sh tell <fact id>... <holder>... "
                         "Nothing was told.")
    return words[:count], words[count:]


def told_line(told: dict) -> str:
    """One line for a `tell` of one or more facts: who is new to each, the facts with
    the same new holders together, and the facts they all knew already."""
    groups: dict[tuple, list[str]] = {}
    for fact_id, new in told.items():
        groups.setdefault(tuple(new), []).append(fact_id)
    knew = groups.pop((), [])
    if not groups:
        return f"[SUCCESS] Nothing to tell: they knew {', '.join(knew)} already"
    line = "; ".join(f"{', '.join(ids)} to {', '.join(new)}" for new, ids in groups.items())
    return f"[SUCCESS] Told {line}" + (f"; they knew {', '.join(knew)} already" if knew else "")


NOBODY_KNOWS = "is known to nobody, though it is about"


def nobody_knows_note(fact_id: str, holders, about, skip=()) -> str:
    """For a fact nobody holds: the people and factions it is about (but `skip`),
    who may well know it, since whoever did it or saw it does; with the command
    that tells them. '' when someone holds it or it names nobody."""
    if holders:
        return ""
    named = [i for i in about or [] if i.startswith(("npc:", "faction:")) and i not in skip]
    if not named:
        return ""
    return (f"{fact_id} {NOBODY_KNOWS} {', '.join(named)}: whoever did it or saw it "
            f"knows it. If they do: bash tools/gm-note.sh tell {fact_id} "
            + " ".join(f'"{i}"' for i in named))


class NoteManager:
    """Manage campaign facts and notes."""

    def __init__(self, world_state_dir: str = "world-state"):
        self.world_state_dir = world_state_dir
        self.last_fired = []  # on_learn consequences fired by the last add_fact / tell
        self.campaign_mgr = CampaignManager(world_state_dir)
        self.campaign_dir = self.campaign_mgr.get_active_campaign_dir()

        if self.campaign_dir is None:
            raise RuntimeError("No active campaign. Run /new-game or /import first.")

        self.json_ops = JsonOperations(str(self.campaign_dir))

        # Ensure facts file exists
        if not (self.campaign_dir / fact_file.FILE).exists():
            fact_file.save(self.json_ops, [])

    def _about(self, fact: str, about=None, not_about=None):
        """(about ids, ids found in the text, errors) for a new fact.

        The ids given are checked; names found in the text are added, except those
        in `not_about`. That is the cross-check: the GM needn't remember who a
        fact names.
        """
        from world_ids import WorldIds
        ids = WorldIds(self.json_ops)
        given, errors = ids.resolve_all(about)
        dropped, more = ids.resolve_all(not_about)
        errors += more
        found = [i for i in ids.mentioned(fact) if i not in given and i not in dropped]
        return [i for i in given if i not in dropped] + found, found, errors

    def _where(self, at=None, nowhere: bool = False, auto: bool = True):
        """(location id or None, errors): where a fact happened. `at` names a
        place; `nowhere` means none (a truth about the world, a secret, something
        off-screen); otherwise, with `auto`, the current location."""
        from world_ids import WorldIds
        if at and nowhere:
            return None, ["Give --at or --nowhere, not both."]
        ids = WorldIds(self.json_ops)
        if at:
            cid, error = ids.resolve_as(at, ("location",))
            return (cid or None), ([f"at: {error}"] if error else [])
        if nowhere or not auto:
            return None, []
        pos = (self.json_ops.load_json("campaign-overview.json") or {}).get("player_position") or {}
        here = pos.get("current_location") if isinstance(pos, dict) else None
        cid, _ = ids.resolve_as(here, ("location",)) if here else ("", "")
        return (cid or None), []

    def _when(self, when) -> tuple[str, list[str]]:
        """(the stored game time, errors) for a fact's `when`: not later than now. What is
        still to come is a consequence with `--fact`: the error gives its commands."""
        if not when:
            return "", []
        from time_manager import TimeError, parse_time
        try:
            moment = parse_time(when)
        except TimeError as error:
            return "", [f"when: {error}"]
        now = stored_time(self.json_ops)
        stored = moment.strftime(STORED_FORMAT)
        if now and stored > now:
            due = stored.replace("T", " ")
            return "", [f"when: {due} is later than now ({now.replace('T', ' ')}); a fact is "
                        f"something that has happened. What is still to come is a consequence, "
                        f"which becomes a fact when its clock is due: bash tools/gm-clock.sh add "
                        f"\"<name>\" 1 --due \"{due}\", then bash tools/gm-consequence.sh add "
                        f"\"<the fact>\" --trigger-type on_clock --match \"<name>\" --fact "
                        f"--holders <id> (--offscreen if the character isn't there)."]
        return stored, []

    def _holders(self, holders=None, secret: bool = False, also=None):
        """(holder ids, errors) for a new fact. None = the default: the player and
        the NPCs present; `also` adds to the default. `secret` = nobody: what
        nobody knows yet."""
        from world_ids import WorldIds
        if sum([holders is not None, secret, bool(also)]) > 1:
            return [], ["Give one of --holders (instead of the default), --also (on top "
                        "of it) or --secret (nobody)."]
        if secret:
            return [], []
        ids = WorldIds(self.json_ops)
        if holders is not None:
            return ids.resolve_all(holders, holders=True)
        extra, errors = ids.resolve_all(also, holders=True)
        default = ids.present()
        return default + [h for h in extra if h not in default], errors

    def add_fact(self, fact: str, *, check: bool = True,
                 about=None, not_about=None, holders=None, secret: bool = False,
                 also=None, truth=None, version_of=None, at=None, nowhere: bool = False,
                 auto_at: bool = True, plots=None,
                 when=None, by=None, first_line: bool = True, unaware=(),
                 sealed: bool = False, private=None, news: bool = True) -> str:
        """Record a fact. Returns its id, or "" on failure. Everything but the
        text is given by name (a fact has no category: facts.py).

        Each fact carries an id, the in-game time it was recorded (`game_time`,
        copied from campaign-overview.json; left out if the campaign has none)
        and the real-world `timestamp`. `about` lists who or what it concerns:
        the ids given plus the names found in the text, minus `not_about`; an
        unknown id refuses the fact. `holders` lists who knows it: by default
        the player and the NPCs present (`also` adds to that); a list given
        replaces it; `secret`
        (or an empty list) means nobody: what nobody knows yet. A fact nobody holds
        that is about people or factions names them, since whoever did it or saw it
        knows it (nobody_knows_note; `unaware`: ids that can't, such as the dead
        about their own death). A fact that names a time ahead (times_named) gets
        the clock command, unless it happened earlier (`when`). Afterwards semantic
        recall compares it with the waiting triggers, the plots and the people
        (recall_notes.py), unless `check` is False (a caller that records several
        and checks them together).
        `at` is where it happened: the place given, else the current location
        (with `auto_at`), or none with `nowhere`. `plots`: the plots it belongs to
        (with none, semantic recall suggests or links one: recall_notes.py). `when`: the game
        time it happened ("YYYY-MM-DD HH:MM"), if earlier than now (a faction turn
        owed since it was drawn, something recorded after the fact). `by`: who said
        it (`--from`): they hold it too, and a version they tell needs them to hold
        a version of its truth; the fact keeps the telling under `told`. `first_line`:
        False when the caller prints the first line (a beat for all its facts, a
        death); the [CHECK] line then names the fact. `sealed`: the GM isn't to read it
        (facts.shown). `private`: what its first holder keeps to themselves, a list of
        who else is in on it (cast.py). `news`: False for what was so before the story came to
        it: nobody learns it now, so no on_learn fires.
        """
        about_ids, _, errors = self._about(fact, about, not_about)
        where, more = self._where(at, nowhere, auto_at)
        errors += more
        holder_ids, more = self._holders(holders, secret, also)
        errors += more
        facts = fact_file.load(self.json_ops)
        truth, version_of, version_notes, more = self._check_version(facts, truth, version_of)
        errors += more
        from plot_manager import resolve_plots
        plot_keys, more = resolve_plots(self.json_ops, plots)
        errors += more
        happened, more = self._when(when)
        errors += more
        teller = None
        if by and secret:
            errors.append("A fact someone tells is no secret: leave out --secret or --from.")
        elif by:
            try:
                if version_of:
                    teller = self._teller(facts, by, version_of, any_version=True)
                else:
                    from world_ids import WorldIds
                    teller, error = WorldIds(self.json_ops).resolve_holder(by)
                    if error:
                        errors.append(f"--from: {error}")
            except ValueError as error:
                errors.append(str(error).replace(" Nothing was changed.", ""))
        if teller and teller not in holder_ids:
            holder_ids = holder_ids + [teller]
        if errors:
            for error in errors:
                print(f"[ERROR] {error}", file=sys.stderr)
            print("[ERROR] Fact not recorded.", file=sys.stderr)
            return ""
        if version_of and not plot_keys:          # a version belongs where its truth does
            plot_keys = list(self._entry(facts, version_of).get('plots') or [])
        elsewhere = bool(where and not at and holder_ids and not self._held_here(holder_ids))
        if elsewhere:                              # nobody here knows it: it happened elsewhere
            where = None
        fact_id = fact_file.next_id(facts, fact_file.load_removed(self.json_ops))
        entry = {'id': fact_id, 'fact': fact}
        if about_ids:
            entry['about'] = about_ids
        entry['holders'] = holder_ids
        if truth:
            entry['truth'] = truth
        if version_of:
            entry['version_of'] = version_of
        if where:
            entry['at'] = where
        if teller:
            entry['told'] = [{'to': [h for h in holder_ids if h != teller], 'by': teller}]
        if plot_keys:
            entry['plots'] = plot_keys
        entry |= {k: v for k, v in {'sealed': sealed or None, 'private': private}.items() if v is not None}
        game_time = happened or stored_time(self.json_ops)
        if game_time:
            entry['game_time'] = game_time
        entry['timestamp'] = datetime.now(UTC).isoformat()
        facts.append(entry)
        fact_file.save(self.json_ops, facts)

        if first_line:
            print(f"[SUCCESS] Recorded {fact_id}")
        check_line = [f"holders: {', '.join(holder_ids) if holder_ids else 'nobody (secret)'}"]
        if about_ids:
            check_line.append(f"about: {', '.join(about_ids)}")
        if where:
            check_line.append(f"at: {where}")
        elif elsewhere:
            check_line.append(f"at: nowhere, since none of its holders is here; if it happened "
                              f"at a known place: bash tools/gm-note.sh at {fact_id} \"<place>\"")
        print(f"[CHECK] {'' if first_line else fact_id + ' '}{'; '.join(check_line)}")
        nobody = nobody_knows_note(fact_id, holder_ids, about_ids,
                                   skip=set(unaware) | self._dead(about_ids))
        if nobody:
            print(f"[CHECK] {nobody}")
        from threat_clocks import due_times
        due = "" if happened else time_note(fact_id, fact, plot_keys,      # recorded late: past
                                            current_time(self.json_ops), due_times(self.json_ops))
        if due:
            print(f"[CHECK] {due}")
        for note in version_notes:
            print(f"[NOTE] {note}")
        from consequence_manager import print_fired
        print_fired(self._learned(fact_id, entry, holder_ids if news else []))
        if check:
            self.check([fact_id])
        return fact_id

    def set_attitude(self, owner: str, adjectives: str, towards: str = "player") -> str:
        """Record how `owner` (an NPC) regards `towards` (the player or another
        NPC) now: a fact flagged as an attitude, holding only the adjectives,
        known only to the owner. The newest one per pair counts. It is a state,
        not news: no on_learn fires, and it happened nowhere. Returns its id;
        raises ValueError."""
        from world_ids import WorldIds
        ids = WorldIds(self.json_ops)
        who, error = ids.resolve_as(owner, ("npc",))
        if error:
            raise ValueError(error)
        whom, error = ids.resolve_as(towards, ("player", "npc"))
        if error:
            raise ValueError(error)
        if who == whom:
            raise ValueError("An attitude is towards someone else.")
        adjectives, error = check_attitude(adjectives)
        if error or not adjectives:
            raise ValueError(error or "Give the attitude: one or more adjectives (\"wary\").")
        return self.record_state('attitude', who, adjectives, [whom])

    def record_state(self, flag: str, owner: str, text: str, about: list, **more) -> str:
        """Record a state of `owner` (an id): a fact with `flag` set (`attitude`, `aim`), known
        only to them. It is no news: no on_learn fires, and it happened nowhere. `more`:
        further fields. Returns its id."""
        facts = fact_file.load(self.json_ops)
        fact_id = fact_file.next_id(facts, fact_file.load_removed(self.json_ops))
        entry = {'id': fact_id, 'fact': text, flag: True, 'about': about, 'holders': [owner], **more}
        game_time = stored_time(self.json_ops)
        if game_time:
            entry['game_time'] = game_time
        entry['timestamp'] = datetime.now(UTC).isoformat()
        facts.append(entry)
        fact_file.save(self.json_ops, facts)
        return fact_id

    @staticmethod
    def _state(entry: dict) -> str:
        return "an aim" if entry.get('aim') else "an attitude"

    def attitudes(self, owner: str) -> dict:
        """{towards id: the current attitude fact} for an NPC; raises ValueError."""
        from world_ids import WorldIds
        who, error = WorldIds(self.json_ops).resolve_as(owner, ("npc",))
        if error:
            raise ValueError(error)
        return {whom: f for (holder, whom), f in
                current_attitudes(fact_file.load(self.json_ops)).items()
                if holder == who}

    def _held_here(self, holder_ids) -> bool:
        """Whether someone in the scene holds a fact with these holders: the
        character, an NPC present, a faction one of them belongs to, or everyone
        (`public`). A listener is not in the scene."""
        import factions
        from world_ids import WorldIds
        npcs = self.json_ops.load_json("npcs.json") or {}
        return any(factions.knows(h, list(holder_ids), npcs)
                   for h in WorldIds(self.json_ops).present(listening=False))

    def _dead(self, ids) -> set[str]:
        """The NPCs among `ids` who are dead."""
        from sheet import is_dead
        npcs = self.json_ops.load_json("npcs.json") or {}
        return {i for i in ids or [] if i.startswith("npc:") and is_dead(npcs.get(i[4:]) or {})}

    def set_at(self, fact_id: str, place: str | None = None,
               nowhere: bool = False) -> tuple[str | None, str | None]:
        """Where a recorded fact happened: a known place, or none (`nowhere`).
        Returns (the place before, the place now); raises ValueError."""
        if bool(place) == bool(nowhere):
            raise ValueError("Give the place, or --nowhere.")
        where = None
        if place:
            where, errors = self._where(place)
            if errors:
                raise ValueError(" ".join(errors))
        facts = fact_file.load(self.json_ops)
        entry = self._entry(facts, fact_id)
        if fact_file.is_state(entry):
            raise ValueError(f"{fact_id} is {self._state(entry)}: it happened nowhere in particular.")
        before = entry.get('at')
        if where:
            entry['at'] = where
        else:
            entry.pop('at', None)
        fact_file.save(self.json_ops, facts)
        return before, where

    def set_plots(self, fact_id: str, add=None, remove=None) -> list:
        """Add plots to a recorded fact, or remove them. Returns the new list."""
        from plot_manager import resolve_plots
        adding, errors = resolve_plots(self.json_ops, add)
        removing, more = resolve_plots(self.json_ops, remove)
        if errors + more:
            raise ValueError(" ".join(errors + more))
        facts = fact_file.load(self.json_ops)
        entry = self._entry(facts, fact_id)
        keys = [k for k in entry.get('plots', []) if k not in removing]
        keys += [k for k in adding if k not in keys]
        if keys:
            entry['plots'] = keys
        else:
            entry.pop('plots', None)
        fact_file.save(self.json_ops, facts)
        return keys

    def set_about(self, fact_id: str, add=None, remove=None) -> list:
        """Add ids to, or remove them from, a recorded fact's `about`.
        Returns the new list; raises ValueError for an unknown fact or id."""
        from world_ids import WorldIds
        ids = WorldIds(self.json_ops)
        adding, errors = ids.resolve_all(add)
        removing, more = ids.resolve_all(remove)
        if errors + more:
            raise ValueError("; ".join(errors + more))
        facts = fact_file.load(self.json_ops)
        entry = self._entry(facts, fact_id)
        about = [i for i in entry.get('about', []) if i not in removing]
        about += [i for i in adding if i not in about]
        if about:
            entry['about'] = about
        else:
            entry.pop('about', None)
        fact_file.save(self.json_ops, facts)
        return about

    def remove_holders(self, fact_id: str, remove) -> list:
        """Take holders off a recorded fact who were put there by mistake (an NPC
        still in the scene list after they had left), with them out of its
        tellings. Someone who learned a fact can't unlearn it: this corrects the
        record. Returns the holders left; raises ValueError for an unknown fact or
        id, or one who doesn't hold it, and changes nothing."""
        from world_ids import WorldIds
        removing, errors = WorldIds(self.json_ops).resolve_all(remove, holders=True)
        facts = fact_file.load(self.json_ops)
        entry = self._entry(facts, fact_id) if not errors else None
        held = (entry or {}).get('holders') or []
        errors += [f"{h} doesn't hold {fact_id}" for h in removing if entry and h not in held]
        if errors:
            raise ValueError("; ".join(errors) + ". Nothing was changed.")
        entry['holders'] = [h for h in held if h not in removing]
        told = [dict(t, to=[h for h in t.get('to') or [] if h not in removing])
                for t in entry.get('told') or []]
        if any(t['to'] for t in told):
            entry['told'] = [t for t in told if t['to']]
        else:
            entry.pop('told', None)
        fact_file.save(self.json_ops, facts)
        return entry['holders']

    def _learned(self, fact_id: str, entry: dict, new_holders) -> list:
        """Fire the on_learn consequences for holders who just learned a fact. A fact
        that becomes public is learned by everyone who didn't know it: the player,
        the street, every living NPC and every faction. What a
        faction learns, its living members learn (factions.py). Returns the fired
        consequences (also kept in `last_fired`)."""
        from consequence_manager import ConsequenceManager
        from factions import knows, members
        self.last_fired = []
        if not new_holders:
            return []
        about = entry.get('about') or []
        learners = list(new_holders)
        before = [h for h in entry.get('holders') or [] if h not in new_holders]
        npcs = self.json_ops.load_json("npcs.json") or {}
        if 'public' in learners:                  # public is everyone: all of them learn it
            from entity_manager import is_dead
            from factions import load as factions
            everyone = ['player', 'street'] + [f"npc:{k}" for k, v in npcs.items()
                                               if isinstance(v, dict) and not is_dead(v)]
            everyone += [f"faction:{k}" for k in factions(self.json_ops)]
            learners += [w for w in everyone if not knows(w, before, npcs) and w not in learners]
        for faction in [w for w in learners if w.startswith('faction:')]:
            learners += [f"npc:{k}" for k, _ in members(npcs, faction.partition(':')[2])
                         if not knows(f"npc:{k}", before, npcs) and f"npc:{k}" not in learners]
        values = []
        for who in learners + ['anyone']:
            values.append(f"{who} learns {fact_id}")
            values += [f"{who} learns about:{a}" for a in about]
        try:
            cm = ConsequenceManager(self.world_state_dir)
        except RuntimeError:
            return []
        from world_rules import holder_name
        who = ("everyone" if 'public' in new_holders
               else ", ".join(holder_name(self.json_ops, h) for h in new_holders))
        self.last_fired = cm.fire_event('on_learn', values,
                                        f"{who} learned {fact_id}: {fact_file.shown(entry)}")
        return self.last_fired

    def _check_version(self, facts: list, truth=None, version_of=None, fact_id=None):
        """(truth, version_of, notes, errors) for a fact, checked.

        `truth`: None (true), partial or wrong. `version_of`: the fullest true
        version. A version of a version points at its root instead, so the truth
        is always one step away. It can't point at itself, or at a wrong fact
        with no truth behind it. A version needs a truth (partial or wrong).
        """
        errors, notes = [], []
        if truth in ('true', ''):
            truth = None
        if truth is not None and truth not in TRUTH_VALUES:
            errors.append(f"truth is partial or wrong (or true), not {truth!r}.")
        if version_of and truth is None and not errors:
            errors.append("A version of another fact is partial or wrong; give --truth too "
                          "(a true, full version would be the same fact twice).")
        if version_of:
            try:
                target = self._entry(facts, version_of)
            except ValueError as error:
                return truth, None, notes, [str(error)]
            root = target.get('version_of')
            if root:
                notes.append(f"{version_of} is itself a version of {root}; pointing at {root}.")
                version_of, target = root, self._entry(facts, root)
            if version_of == fact_id:
                errors.append("A fact can't be a version of itself.")
            elif target.get('truth') == 'wrong':
                errors.append(f"{version_of} is marked wrong; version_of points at the truth.")
        return truth, version_of, notes, errors

    def set_truth(self, fact_id: str, truth=None, version_of=None, keep_version=True) -> dict:
        """Mark a recorded fact true (None), partial or wrong, and/or link it to
        the fullest true version. Returns the entry; raises ValueError."""
        facts = fact_file.load(self.json_ops)
        entry = self._entry(facts, fact_id)
        if keep_version and version_of is None:
            version_of = entry.get('version_of')
        truth, version_of, notes, errors = self._check_version(facts, truth, version_of, fact_id)
        if any(f.get('version_of') == fact_id for f in facts) and (truth == 'wrong' or version_of):
            errors.append(f"Other facts are versions of {fact_id}; it is their truth.")
        if errors:
            raise ValueError(" ".join(errors))
        for key, value in (('truth', truth), ('version_of', version_of)):
            if value:
                entry[key] = value
            else:
                entry.pop(key, None)
        if version_of and not entry.get('plots') and self._entry(facts, version_of).get('plots'):
            entry['plots'] = list(self._entry(facts, version_of)['plots'])    # as its truth
        fact_file.save(self.json_ops, facts)
        for note in notes:
            print(f"  {note}")
        return entry

    def _entry(self, facts: list, fact_id: str) -> dict:
        entry = fact_file.by_id(facts, fact_id)
        if entry is None:
            raise ValueError(f"No fact '{fact_id}'.")
        return entry

    def _teller(self, facts: list, by, fact_id: str, any_version: bool = False) -> str:
        """The holder id of who tells a fact (`--from`), checked: they hold it; with
        `any_version` (a version they tell), it or any version of it (the truth, a
        partial or a wrong one). Raises ValueError."""
        from factions import knowers
        from world_ids import WorldIds
        teller, error = WorldIds(self.json_ops).resolve_holder(by)
        if error:
            raise ValueError(f"--from: {error}")
        entry = self._entry(facts, fact_id)
        root = entry.get('version_of') or fact_id
        family = ([f for f in facts if f.get('id') == root or f.get('version_of') == root]
                  if any_version else [entry])
        npcs = self.json_ops.load_json("npcs.json") or {}
        mine = knowers(teller, npcs)
        if not any(mine & set(f.get('holders') or []) or 'public' in (f.get('holders') or [])
                   for f in family):
            what = f"{fact_id} or any version of it" if any_version else fact_id
            raise ValueError(f"{teller} doesn't know {what}, so can't "
                             f"tell it. If they learned it, tell them first: bash "
                             f"tools/gm-note.sh tell {fact_id} \"{teller}\". Nothing was changed.")
        return teller

    def tell(self, fact_id: str, holders, by=None, found_out: bool = False) -> list:
        """Someone learns a recorded fact: add holders. Returns those who are new
        (already knowing isn't learning: a member knows what their faction knows).
        `by`: who told them (they must hold it or a version of it), or `found_out`: they
        came by it themselves; the fact keeps it under `told`, with the game time and,
        for a telling, the place. Raises
        ValueError for an unknown fact or id."""
        from factions import knowers
        from world_ids import WorldIds
        adding, errors = WorldIds(self.json_ops).resolve_all(holders, holders=True)
        if errors:
            raise ValueError("; ".join(errors))
        facts = fact_file.load(self.json_ops)
        entry = self._entry(facts, fact_id)
        teller = self._teller(facts, by, fact_id) if by else None
        known = entry.setdefault('holders', [])
        npcs = self.json_ops.load_json("npcs.json") or {}
        new = [h for h in adding if not knowers(h, npcs) & set(known)]   # they or their faction
        self.last_fired, self.opened = [], None
        if new:
            known.extend(new)
            if entry.get('sealed') and {'player', 'street', 'public'} & set(new):
                del entry['sealed']                  # it is out: the GM may read it
                self.opened = entry
            if teller or found_out:
                told = {'to': new, **({'by': teller} if teller else {})}
                where, _ = self._where()
                if where and teller:
                    told['at'] = where
                game_time = stored_time(self.json_ops)
                if game_time:
                    told['game_time'] = game_time
                entry.setdefault('told', []).append(told)
            fact_file.save(self.json_ops, facts)
            self._learned(fact_id, entry, new)
        return new

    def open_fact(self, fact_id: str) -> dict:
        """Break the seal of a fact: the character is about to find it out. Returns the fact;
        raises ValueError."""
        facts = fact_file.load(self.json_ops)
        entry = self._entry(facts, fact_id)
        if not entry.pop('sealed', None):
            raise ValueError(f"{fact_id} isn't sealed.")
        fact_file.save(self.json_ops, facts)
        return entry

    def tell_many(self, fact_ids, holders, by=None) -> dict:
        """Several facts told at once to the same holders (`tell`, each in turn),
        all or nothing: every fact, holder and teller is checked first. Returns
        {fact id: who is new}; `last_fired` holds what all of them fired. Raises
        ValueError with every problem found, and nothing is changed."""
        from world_ids import WorldIds
        fact_ids = list(dict.fromkeys(fact_ids))
        errors = list(WorldIds(self.json_ops).resolve_all(holders, holders=True)[1])
        facts = fact_file.load(self.json_ops)
        for fact_id in fact_ids:
            try:
                self._entry(facts, fact_id)
                if by:
                    self._teller(facts, by, fact_id)
            except ValueError as error:
                errors.append(str(error))
        if errors:
            said = (e.removesuffix("Nothing was changed.").strip().rstrip(".") for e in errors)
            raise ValueError("; ".join(dict.fromkeys(said)) + ". Nothing was told.")
        told, fired, opened = {}, [], []
        for fact_id in fact_ids:
            told[fact_id] = self.tell(fact_id, holders, by=by)
            fired += self.last_fired
            opened += [self.opened] if self.opened else []
        self.last_fired, self.opened = fired, opened
        return told

    def edit_fact(self, fact_id: str, text: str) -> dict:
        """Give a recorded fact a new text (a mistake, or what is left of it once
        the part someone told is a `tell` of the fact it repeats). Names that only
        the old text had leave its `about`, names the new one has join it.
        Returns {"entry", "old", "added", "dropped"}; raises ValueError."""
        text = " ".join(str(text or "").split())
        if len(text.split()) < 2:
            raise ValueError(f"A fact is a sentence, not \"{text}\"; nothing was changed.")
        from world_ids import WorldIds
        facts = fact_file.load(self.json_ops)
        entry = self._entry(facts, fact_id)
        if fact_file.is_state(entry):
            raise ValueError(f"{fact_id} is {self._state(entry)}: record the new one with gm-npc.sh "
                             f"{'aim' if entry.get('aim') else 'attitude'}. Nothing was changed.")
        if entry.get('sealed'):
            raise ValueError(f"{fact_id} is sealed; nothing was changed.")
        old = entry.get('fact', '')
        if text == old:
            raise ValueError(f"{fact_id} says that already; nothing was changed.")
        ids = WorldIds(self.json_ops)
        was, now = set(ids.mentioned(old)), ids.mentioned(text)
        about = list(entry.get('about') or [])
        dropped = [i for i in about if i in was and i not in now]
        added = [i for i in now if i not in about]
        about = [i for i in about if i not in dropped] + added
        entry['fact'] = text
        if about:
            entry['about'] = about
        else:
            entry.pop('about', None)
        fact_file.save(self.json_ops, facts)
        return {'entry': entry, 'old': old, 'added': added, 'dropped': dropped}

    def pointing_at(self, fact_id: str) -> tuple[list[str], list[str]]:
        """What points at a fact: (what keeps it from being removed, what only
        names it in a record). Versions of it, waiting consequences that tell it
        or wait for someone to learn it, an NPC's death; fired consequences it
        fired keep its id in their record."""
        blocking, records = [], []
        for f in fact_file.load(self.json_ops):
            if f.get('version_of') == fact_id:
                blocking.append(f"{f['id']} is a version of it: give {f['id']} another "
                                f"truth first (gm-note.sh truth {f['id']} ...), or remove it")
        store = self.json_ops.load_json("consequences.json") or {}
        for c in store.get('active', []):
            cid = c.get('id', '?')
            if any(e.get('type') == 'tell' and e.get('fact') == fact_id
                   for e in c.get('effects') or []):
                blocking.append(f"consequence {cid} tells it when it fires: resolve it first")
            if any(t.get('type') == 'on_learn' and str(t.get('match', '')).endswith(f" learns {fact_id}")
                   for t in c.get('triggers') or []):
                blocking.append(f"consequence {cid} waits for someone to learn it: resolve it first")
            if (c.get('fired') or {}).get('fact') == fact_id:
                records.append(f"consequence {cid} was fired by it")
        for key, npc in (self.json_ops.load_json("npcs.json") or {}).items():
            if isinstance(npc, dict) and (npc.get('status') or {}).get('death_fact') == fact_id:
                blocking.append(f"it is {key}'s death: edit it instead (gm-note.sh edit {fact_id} ...)")
        return blocking, records

    def remove_fact(self, fact_id: str) -> dict:
        """Take a fact recorded by mistake (or twice) out of play. It moves to
        removed-facts.json with the time it was removed, and its id is never given
        again. Refused while something points at it (pointing_at). Returns
        {"entry", "records"}; raises ValueError."""
        facts = fact_file.load(self.json_ops)
        entry = dict(self._entry(facts, fact_id))
        blocking, records = self.pointing_at(fact_id)
        if blocking:
            raise ValueError(f"{fact_id} can't be removed: " + "; ".join(blocking)
                             + ". Nothing was removed.")
        removed = fact_file.load_removed(self.json_ops)
        removed.append(dict(entry, removed=datetime.now(UTC).isoformat()))
        fact_file.save_removed(self.json_ops, removed)
        self.remove_facts([fact_id])
        return {'entry': entry, 'records': records}

    def remove_facts(self, fact_ids) -> int:
        """Delete the facts with these ids, leaving no trace (undoing a world tick;
        the GM's removal is remove_fact). Returns how many."""
        ids = set(fact_ids)
        facts = fact_file.load(self.json_ops)
        kept = [f for f in facts if f.get('id') not in ids]
        if len(kept) != len(facts):
            fact_file.save(self.json_ops, kept)
        return len(facts) - len(kept)

    def check(self, fact_ids, skip=(), twins: bool = True) -> list[str]:
        """Semantic recall on new facts, printed: the consequences they may trigger,
        a plot they look part of, a person they read like they are about, an
        earlier fact they repeat (not with `twins` False: after an edit)
        (recall_notes.py); a plot or person it is confident of is linked at once.
        Returns the lines. `skip`: consequence ids not to name."""
        from embedder import get_embedder
        from recall_notes import check_facts
        lines, links = check_facts(self.campaign_dir, fact_ids, get_embedder(), skip, twins)
        for kind, fact_id, target in links:
            if kind == "plot":
                self.set_plots(fact_id, add=[target])
            else:
                self.set_about(fact_id, add=[target])
        for line in lines:
            print(line)
        return lines

    # ---------- looking facts up ----------

    def _all(self) -> list:
        """Every fact, newest first (by the number in its id); copies, so a
        lookup can mark them without changing the file's."""
        return [dict(f) for f in fact_file.newest_first(fact_file.load(self.json_ops))]

    def show(self, fact_ids) -> list:
        """The facts with these ids, each with `versions`: the ids of the facts
        that are versions of it. Raises ValueError for an unknown id."""
        everything = self._all()
        by_id = {f.get('id'): f for f in everything}
        out = []
        for fid in fact_ids:
            if fid not in by_id:
                raise ValueError(f"No fact '{fid}'.")
            entry = dict(by_id[fid])
            entry['versions'] = [f['id'] for f in everything if f.get('version_of') == fid]
            out.append(entry)
        return out

    def find(self, held_by=None, about=None, secret=False, hidden=False, truth=None,
             text=None, at=None, since=None, until=None, plot=None) -> list:
        """Facts matching every filter given, newest first.

        held_by: holder ids (or names); each must know it: an NPC knows what their
        factions know, and a fact held by `public` counts as known to everyone
        (`street` doesn't: who belongs to the street isn't recorded). about: ids it must be about, a site with its
        locations, as for `at`. secret: nobody
        knows it. hidden: the player doesn't. truth: wrong or partial. text:
        every word must occur. Matching facts get `public: True` when only
        `public` made a held_by match. Raises ValueError for an unknown id.
        """
        from world_ids import WorldIds
        ids = WorldIds(self.json_ops)
        holders, errors = ids.resolve_all(held_by, holders=True)
        abouts, more = ids.resolve_all(about)
        errors += more
        place = None
        if at:
            place, error = ids.resolve_as(at, ("location",))
            errors += [error] if error else []
        plot_key = ""
        if plot:
            from plot_manager import resolve_plots
            keys, more = resolve_plots(self.json_ops, [plot])
            errors += more
            plot_key = keys[0] if keys else ""
        if errors:
            raise ValueError("; ".join(errors))
        words = [w.lower() for w in str(text or '').split()]
        from factions import knowers
        npcs = self.json_ops.load_json("npcs.json") or {}
        mine = {h: knowers(h, npcs) for h in holders}     # an NPC and their factions
        out = []
        for f in self._all():
            known = f.get('holders') or []
            if holders:
                if not all(mine[h] & set(known) or 'public' in known for h in holders):
                    continue
                if any(not mine[h] & set(known) for h in holders):
                    f = dict(f, public=True)
            if not all(any(c == a or a.startswith("location:") and sites.at(c, a) for c in f.get('about') or [])
                       for a in abouts):
                continue
            if secret and known != []:
                continue
            if hidden and {'player', 'public'} & set(known):
                continue
            if truth and f.get('truth') != truth:
                continue
            if words and not all(w in str(f.get('fact', '')).lower() for w in words):
                continue
            if place and not sites.at(f.get('at') or '', place):
                continue
            if plot_key and plot_key not in (f.get('plots') or []):
                continue
            when = str(f.get('game_time') or '')
            if (since or until) and not when:
                continue
            if since and when < since or until and when > until:
                continue
            out.append(f)
        return out

    def witness(self, who: str, at=None, since=None, until=None, include=None,
                dry_run: bool = False) -> dict:
        """Someone was there: they learn the facts recorded at a place (default:
        the current location), optionally within a game-time window.

        Taught by default: what happened in the open there, the facts the player
        or the public holds (except the player's wrong beliefs). Not taught, only
        suggested: secrets, facts only others hold, wrong beliefs; `include`
        adds chosen ones (the GM decides what this person could have perceived).
        Facts they hold already are skipped. Returns {"who", "taught",
        "suggested"} as lists of facts; with `dry_run` nothing is changed.
        Raises ValueError.
        """
        from time_manager import parse_time
        from world_ids import WorldIds
        cid, error = WorldIds(self.json_ops).resolve_as(who, ("npc",))
        if error:
            raise ValueError(error)
        if at is None:
            place, errors = self._where()
            if not place:
                raise ValueError("Where were they? The current location is unknown; give --at.")
            at = place
        window = [parse_time(t).strftime(STORED_FORMAT) if t else None for t in (since, until)]
        from factions import knowers
        theirs = knowers(cid, self.json_ops.load_json("npcs.json") or {})   # and their factions'
        candidates = [f for f in self.find(at=at, since=window[0], until=window[1])
                      if not theirs & set(f.get('holders') or [])]
        def seen(f):
            known = f.get('holders')
            return (isinstance(known, list) and bool({'player', 'public'} & set(known))
                    and f.get('truth') != 'wrong')
        chosen = set(include or [])
        unknown = chosen - {f['id'] for f in candidates}
        if unknown:
            raise ValueError(f"Not among the facts at that place (or known already): "
                             f"{', '.join(sorted(unknown))}.")
        taught = [f for f in candidates if seen(f) or f['id'] in chosen]
        suggested = [f for f in candidates if f not in taught]
        self.last_fired = []
        if not dry_run:
            fired = []
            for f in reversed(taught):  # oldest first, as they happened
                self.tell(f['id'], [cid])
                fired += self.last_fired
            self.last_fired = fired
        return {"who": cid, "taught": taught, "suggested": suggested}

    def beat(self, items, plots=()) -> list:
        """Several facts of one beat at once, all checked before any is written; each belongs to
        `plots` too.

        Each item is a fact as `add` takes it (BEAT_FIELDS; "plot", or "plots", is one
        plot's name or a list, as in the opening and the world tick);
        `version_of` may name an earlier item of the same call as
        "#1", "#2", ... (a deception: the truth first, then the false impression
        the fooled one holds). Returns the new ids; raises ValueError and writes
        nothing if any item is refused.
        """
        def as_list(value):
            return None if value is None else [value] if isinstance(value, str) else list(value)
        if not isinstance(items, list) or not items:
            raise ValueError("A beat is a JSON list of facts.")
        items = [with_plot(item) if isinstance(item, dict) else item for item in items]
        if plots:
            items = [with_plot({**item, "plots": list(plots)}) if isinstance(item, dict) else item for item in items]
        facts = fact_file.load(self.json_ops)
        errors = []
        for n, item in enumerate(items, 1):
            where = f"fact #{n}"
            if not isinstance(item, dict) or not str(item.get("fact") or "").strip():
                errors.append(f"{where} needs a \"fact\".")
                continue
            if extra := set(item) - set(BEAT_FIELDS):
                errors.append(f"{where}: unknown field(s) {', '.join(sorted(extra))}.")
            _, _, more = self._about(item["fact"], as_list(item.get("about")),
                                     as_list(item.get("not_about")))
            errors += [f"{where}: {e}" for e in more]
            _, more = self._holders(as_list(item.get("holders")), bool(item.get("secret")),
                                    as_list(item.get("also")))
            errors += [f"{where}: {e}" for e in more]
            _, more = self._where(item.get("at"), bool(item.get("nowhere")))
            errors += [f"{where}: {e}" for e in more]
            _, more = self._when(item.get("when"))
            errors += [f"{where}: {e}" for e in more]
            ref = str(item.get("version_of") or "")
            if ref.startswith("#"):
                k = int(ref[1:]) if ref[1:].isdigit() else 0
                if not 1 <= k < n:
                    errors.append(f"{where}: version_of {ref} must name an earlier fact of this beat.")
                elif not item.get("truth"):
                    errors.append(f"{where}: a version is partial or wrong; give \"truth\".")
                elif (items[k - 1] or {}).get("truth") == "wrong":
                    errors.append(f"{where}: {ref} is marked wrong; version_of points at the truth.")
            else:
                _, _, _, more = self._check_version(facts, item.get("truth"), ref or None)
                errors += [f"{where}: {e}" for e in more]
        if errors:
            raise ValueError(" ".join(errors))
        written = []
        report = io.StringIO()        # each fact's lines, printed after the beat's first line
        for item in items:
            ref = str(item.get("version_of") or "")
            if ref.startswith("#"):
                ref = written[int(ref[1:]) - 1]
            with contextlib.redirect_stdout(report):
                fid = self.add_fact(item["fact"], check=False, about=as_list(item.get("about")),
                                    not_about=as_list(item.get("not_about")),
                                    holders=as_list(item.get("holders")),
                                    secret=bool(item.get("secret")), also=as_list(item.get("also")),
                                    truth=item.get("truth"), version_of=ref or None,
                                    at=item.get("at"), nowhere=bool(item.get("nowhere")),
                                    plots=as_list(item.get("plot")), when=item.get("when"),
                                    by=item.get("from"), first_line=False)
            if not fid:
                self.remove_facts(written)
                raise ValueError("A fact was refused (see above); none of this beat was kept.")
            written.append(fid)
        print(f"[SUCCESS] Recorded {', '.join(written)}")
        print(report.getvalue(), end="")
        self.check(written)
        return written


def fact_line(f: dict) -> str:
    """One fact on one line: id, game time, the marked text in full (a fact cut
    short can drop its turn), who it's about and who knows it."""
    text = fact_text(f)
    when = str(f.get('game_time', '')).replace('T', ' ')
    who = f"known to: {', '.join(f.get('holders') or []) or 'nobody'}"
    if f.get('public'):
        who += " (public: everyone)"
    about = f"about: {', '.join(f['about'])}; " if f.get('about') and not f.get('sealed') else ""
    at = f"at: {f['at']}; " if f.get('at') else ""
    return f"{f.get('id')} [{when or 'no game time'}] {text}  ({at}{about}{who})"


def fact_details(f: dict) -> str:
    """A fact in full, with its truth and its versions."""
    lines = [f"{f.get('id')} ({str(f.get('game_time') or 'no game time').replace('T', ' ')})",
             f"  {fact_text(f)}"]
    if f.get('at'):
        lines.append(f"  at: {f['at']}")
    if f.get('sealed'):
        lines.append(f"  when the character looks into it, first: bash tools/gm-note.sh open {f['id']}")
    elif f.get('about'):
        lines.append(f"  about: {', '.join(f['about'])}")
    lines.append("  known to: " + (', '.join(f.get('holders') or []) or "nobody (a secret)"))
    if f.get('truth'):
        lines.append(f"  truth: {f['truth']}" + (f", a version of {f['version_of']}"
                                                  if f.get('version_of') else ""))
    if f.get('versions'):
        lines.append(f"  versions of it: {', '.join(f['versions'])}")
    for t in f.get('told') or []:
        place = f" at {t['at']}" if t.get('at') else ""
        when = f", {t['game_time'].replace('T', ' ')}" if t.get('game_time') else ""
        lines.append((f"  told by {t['by']} to " if t.get('by') else "  found out by ")
                     + f"{', '.join(t.get('to') or [])}{place}{when}")
    return "\n".join(lines)


NARROW = ('gm-note.sh find --about "npc:<who>" --at "<where>" (or --plot "<plot>", '
          '--held-by "<who>"; filters combine)')


def _print_found(found: list, limit: int, filtered: bool = True) -> None:
    """The facts, newest first, at most `limit` (0: all). A longer list ends
    with how to narrow it: lists stay short when lookups are filtered."""
    shown = found if limit <= 0 else found[:limit]
    for f in shown:
        print(fact_line(f))
    if not found:
        print("No facts match.")
    elif len(found) > len(shown):
        more = len(found) - len(shown)
        if filtered:
            print(f"+{more} more: add another filter, or --limit 0 for all")
        else:
            print(f"+{more} older: narrow it with {NARROW}")


def build_parser():

    from cli_output import JSON_AFTER, Parser
    parser = Parser(
        "gm-note.sh", "facts: what is true or has happened, each with who knows it.",
        notes='The word add may be left out: gm-note.sh "Wren paid off Dekker" --about location:Lanternside\n'
              "Who or what a fact is about: player, npc:<name>, location:<name>, faction:<name>. Its holders, "
              "who know it: player, npc:<name>, street (the word on the street), public (everyone).")
    sub = parser.add_subparsers(dest="action")
    truth = "partial (true, but it leaves things out) or wrong"
    nowhere = "it happened nowhere in particular (a truth, a secret, something off-screen)"

    p = sub.add_parser("add", help="record a fact, a sentence or two", description=(
        "Record a fact: a sentence or two on what is true or has happened. The word add may be left out. "
        "Without --holders, --also or --secret, those present know it: the player, the party and the "
        "scene list (gm-scene.sh). Without --at or --nowhere it happened here if someone here knows it, "
        "else nowhere in particular."))
    p.add_argument("fact", help="the sentence, in quotes")
    p.add_argument("--about", action="append", metavar="who or what", default=[],
                   help="who or what it concerns; the names found in the text are added by themselves")
    p.add_argument("--not-about", dest="not_about", action="append", metavar="who or what", default=[],
                   help="a name found in the text that it isn't about")
    knows = p.add_mutually_exclusive_group()
    knows.add_argument("--holders", action="append", metavar="holder",
                       help="who knows it, instead of those present")
    knows.add_argument("--also", action="append", metavar="holder",
                       help="who else knows it, besides those present")
    knows.add_argument("--secret", action="store_true",
                       help="nobody knows it yet (a clue nobody has found); what only others know is "
                            "theirs: --holders")
    p.add_argument("--truth", choices=TRUTH_VALUES, help=truth)
    p.add_argument("--version-of", dest="version_of", metavar="fact id",
                   help="the fullest true version of it")
    where = p.add_mutually_exclusive_group()
    where.add_argument("--at", metavar="place", help="where it happened, if not here")
    where.add_argument("--nowhere", action="store_true", help=nowhere)
    p.add_argument("--plot", action="append", dest="plots", metavar="plot", default=[],
                   help="a plot it belongs to")
    p.add_argument("--when", metavar="time", help='when it happened, if earlier than now: "YYYY-MM-DD HH:MM"')
    p.add_argument("--from", dest="by", metavar="npc",
                   help="who said it (what they told, a lie, half of it): they know it too. A version they "
                        "tell needs them to know a version of its truth")

    p = sub.add_parser("beat", help="record several facts of one beat at once, all or none", notes=(
        """gm-note.sh beat <<'EOF'
[{"fact": "<what everyone saw>"},
 {"fact": "<the hidden part>", "holders": ["player", "npc:Tod"]},
 {"fact": "<what the fooled one now believes>", "holders": ["npc:Benno Rusk"],
  "truth": "wrong", "version_of": "#2"}]
EOF
"#2" is the second fact of this call. The fields are the options of gm-note.sh add: """
        + ", ".join(BEAT_FIELDS) + "."))
    p.add_argument("facts", nargs="?", metavar="JSON", help=JSON_AFTER)
    p.add_argument("--plot", action="append", dest="plots", metavar="plot", default=[],
                   help="all of them belong to it")

    p = sub.add_parser("tell", help="someone learns recorded facts")
    p.add_argument("words", nargs="+", metavar="<fact id>... <holder>...",
                   help="the facts, then who learns them")
    p.add_argument("--from", dest="by", metavar="npc", help="who told them, if someone did; they must know it")
    p = sub.add_parser("witness", help="someone was there: they learn what happened at a place", description=(
        "Someone was there, before they had a name perhaps: they learn what happened there in the open. "
        "Secrets, facts only others hold and wrong beliefs are listed, not taught."))
    p.add_argument("who", metavar="npc", help="who was there")
    p.add_argument("--at", metavar="place", help="where, if not here")
    p.add_argument("--since", metavar="time", help='only from then on: "YYYY-MM-DD HH:MM"')
    p.add_argument("--until", metavar="time", help='only until then: "YYYY-MM-DD HH:MM"')
    p.add_argument("--include", action="append", metavar="fact id", default=[],
                   help="one of the facts only listed that they could have perceived: they learn it too")
    p.add_argument("--dry-run", dest="dry_run", action="store_true", help="only list what they would learn")

    p = sub.add_parser("open", help="read a sealed fact, when the character looks into it", description=(
        "Read a sealed fact, one an agent recorded for its own side, once the character looks into it: "
        "they search the place where it happened, follow someone who knows it, go after what others "
        "noticed of it. From then on it is a fact like any other."))
    p.add_argument("fact_id", help="the fact")
    p = sub.add_parser("edit", help="give a fact a new text")
    p.add_argument("fact_id", help="the fact")
    p.add_argument("text", help="what it says now")
    p = sub.add_parser("truth", help="mark a fact true, partial or wrong")
    p.add_argument("fact_id", help="the fact")
    p.add_argument("truth", choices=("true", *TRUTH_VALUES), help=f"true, {truth}")
    version = p.add_mutually_exclusive_group()
    version.add_argument("--version-of", dest="version_of", metavar="fact id",
                         help="the fullest true version of it")
    version.add_argument("--no-version", dest="no_version", action="store_true",
                         help="it is a version of no other fact any more")
    p = sub.add_parser("at", help="change where a fact happened")
    p.add_argument("fact_id", help="the fact")
    where = p.add_mutually_exclusive_group(required=True)
    where.add_argument("place", nargs="?", help="where it happened")
    where.add_argument("--nowhere", action="store_true", help=nowhere)
    p = sub.add_parser("about", help="change who or what a fact is about, or show it")
    p.add_argument("fact_id", help="the fact")
    p.add_argument("--add", action="append", metavar="who or what", default=[], help="it concerns them too")
    p.add_argument("--remove", action="append", metavar="who or what", default=[], help="it doesn't concern them")
    p = sub.add_parser("plot", help="add facts to a plot, or take them out")
    p.add_argument("fact_id", nargs="+", help="each fact")
    p.add_argument("--add", action="append", metavar="plot", default=[], help="they belong to it")
    p.add_argument("--remove", action="append", metavar="plot", default=[], help="they don't")
    p = sub.add_parser("holders", help="take off who was put on a fact by mistake; who learns it: tell")
    p.add_argument("fact_id", help="the fact")
    p.add_argument("--remove", action="append", metavar="holder", required=True, help="who doesn't know it")
    p = sub.add_parser("remove", help="take out a fact recorded by mistake, or twice")
    p.add_argument("fact_id", help="the fact")

    p = sub.add_parser("show", help="facts in full: who knows them, their truth and versions")
    p.add_argument("fact_ids", nargs="+", metavar="fact id", help="each fact")
    p = sub.add_parser("find", help="facts by who knows them, what they are about, or their meaning",
                       description="Facts by who knows them, who or what they are about, where they "
                                   "happened; the newest first. The options combine.")
    p.add_argument("--held-by", dest="held_by", action="append", metavar="holder", default=[],
                   help="known to them (what is public counts, what is on the street doesn't)")
    p.add_argument("--about", action="append", metavar="who or what", default=[], help="concerning them")
    hidden = p.add_mutually_exclusive_group()
    hidden.add_argument("--secret", action="store_true", help="known to nobody")
    hidden.add_argument("--hidden", action="store_true", help="not known to the player")
    p.add_argument("--truth", choices=TRUTH_VALUES, help="only the partial, or the wrong ones")
    p.add_argument("--words", dest="text", metavar="words", help="with all of these words in it")
    p.add_argument("--at", metavar="place", help="that happened there")
    p.add_argument("--plot", metavar="plot", help="that belong to it")
    p.add_argument("--like", metavar="text",
                   help="ranked by meaning, the best first (\"have we met a clown before?\"); --about, --at "
                        "and --plot then exclude nothing, they raise a fact's rank")
    p.add_argument("-n", "--limit", type=int, metavar="N", default=10, help="how many at most (10); 0: all")
    p = sub.add_parser("recent", help="the newest facts")
    p.add_argument("count", type=int, metavar="N", nargs="?", default=10, help="how many (10)")
    return parser


def _words(parser) -> list[str]:
    """The words of the command line. Whatever begins with no command is a fact to add, the
    word `add` left out; a single word there is a slip (a mistyped command), and refused."""
    words = sys.argv[1:]
    first = words[0] if words else ""
    commands = parser._commands()
    if not first or first in (*commands, "help", "-h", "--help"):
        return words
    if not first.startswith("-") and len(first.split()) == 1:
        raise ValueError(f"gm-note.sh: no command '{first}'. It has: {', '.join(commands)}. A fact is a "
                         f"sentence in quotes. Nothing was recorded.")
    return ["add", *words]


def main():
    parser = build_parser()
    try:
        args = parser.parse_args(_words(parser))
    except ValueError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        sys.exit(1)

    try:
        manager = NoteManager()
        if args.action == 'add':
            if len(args.fact.split()) < 2:
                raise ValueError(f"A fact is a sentence, and \"{args.fact}\" is one word; nothing was "
                                 f"recorded.")
            if not manager.add_fact(args.fact,
                                    about=args.about, not_about=args.not_about,
                                    holders=args.holders, secret=args.secret,
                                    also=args.also, truth=args.truth,
                                    version_of=args.version_of, at=args.at,
                                    nowhere=args.nowhere, plots=args.plots, when=args.when,
                                    by=args.by):
                sys.exit(1)
        elif args.action == 'open':
            entry = manager.open_fact(args.fact_id)
            print(f"[SUCCESS] Opened {entry['id']}")
            print(fact_details(entry))
        elif args.action == 'edit':
            done = manager.edit_fact(args.fact_id, args.text)
            print(f"[SUCCESS] Edited fact {args.fact_id}")
            print(f"  It said: {done['old']}")
            if done['added']:
                print(f"  about, found in the text: {', '.join(done['added'])}")
            for gone in done['dropped']:
                print(f"  about: {gone} left with the old text; if it still belongs: "
                      f"bash tools/gm-note.sh about {args.fact_id} --add \"{gone}\"")
            manager.check([args.fact_id], twins=False)
        elif args.action == 'remove':
            done = manager.remove_fact(args.fact_id)
            print(f"[SUCCESS] Removed fact {args.fact_id}")
            print(f"  It said: {done['entry'].get('fact', '')}")
            for record in done['records']:
                print(f"  [NOTE] {record}; its record keeps the id")
        elif args.action == 'truth':
            entry = manager.set_truth(args.fact_id, args.truth, args.version_of,
                                      keep_version=not args.no_version)
            print(f"{args.fact_id}: {fact_text(entry)}")
        elif args.action == 'tell':
            fact_ids, holders = tell_words(args.words)
            print(told_line(manager.tell_many(fact_ids, holders, by=args.by)))
            for entry in manager.opened:
                print(f"[NOTE] {entry['id']} was sealed and is open now: {entry['fact']}")
            from consequence_manager import print_fired
            print_fired(manager.last_fired)
        elif args.action == 'plot':
            for fact_id in args.fact_id:
                keys = manager.set_plots(fact_id, args.add, args.remove)
                print(f"{fact_id} plots: {', '.join(keys) or '(none)'}")
        elif args.action == 'at':
            before, now = manager.set_at(args.fact_id, args.place, args.nowhere)
            print(f"[SUCCESS] {args.fact_id} happened "
                  f"{'at ' + now if now else 'nowhere in particular'} (was: {before or 'nowhere'})")
        elif args.action == 'about':
            about = manager.set_about(args.fact_id, args.add, args.remove)
            print(f"{args.fact_id} about: {', '.join(about) or '(nothing)'}")
        elif args.action == 'holders':
            left = manager.remove_holders(args.fact_id, args.remove)
            print(f"{args.fact_id} holders: {', '.join(left) or 'nobody (secret)'}")
        elif args.action == 'beat':
            from cli_output import json_input
            manager.beat(json_input(args.facts, "the beat"), args.plots)
        elif args.action == 'witness':
            result = manager.witness(args.who, args.at, args.since, args.until,
                                     args.include, args.dry_run)
            verb = "would learn" if args.dry_run else "learned"
            print(f"{result['who']} {verb} {len(result['taught'])} fact(s):")
            for f in result['taught']:
                print(f"  {fact_line(f)}")
            if result['suggested']:
                print("Not taught (secrets, facts only others hold, wrong beliefs): add any this "
                      "person could have perceived with --include <id>, or later gm-note.sh tell:")
                for f in result['suggested']:
                    print(f"  {fact_line(f)}")
            from consequence_manager import print_fired
            print_fired(manager.last_fired)
        elif args.action in ('show', 'find', 'recent'):
            if args.action == 'show':
                found = manager.show(args.fact_ids)
            elif args.action == 'find' and args.like:
                from recall import find_like, print_found
                result = find_like(manager, args.like, args.limit, args.held_by, args.about,
                                   args.secret, args.hidden, args.truth,
                                   args.text, args.at, plot=args.plot)
                print_found(result, fact_line)
                return
            elif args.action == 'find':
                found = manager.find(args.held_by, args.about, args.secret, args.hidden,
                                     args.truth, args.text, args.at, plot=args.plot)
            else:
                found = manager.find()
            if args.action == 'show':
                print("\n\n".join(fact_details(f) for f in found))
            elif args.action == 'recent':
                _print_found(found, max(1, args.count), filtered=False)
            else:
                given = (args.held_by, args.about, args.secret, args.hidden, args.truth,
                         args.text, args.at, args.plot)
                _print_found(found, args.limit, filtered=any(given))
    except (RuntimeError, ValueError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
