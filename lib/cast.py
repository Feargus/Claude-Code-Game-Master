#!/usr/bin/env python3
"""What the people of a story keep to themselves, and what ties them to each other.

The agent `secret-keeper` (.claude/agents/secret-keeper.md) gives both to the whole cast at
once: before a campaign's first scene, and when a session ends to whoever has come into the
story since (`do_line`). It reads what is on record of them, what is sealed too (`view`,
gm-npc.sh cast), and hands in (`give`, gm-npc.sh secrets):

    {"private": [{"who": "Tod", "fact": "...", "at": "The Dry Quay", "also": ["Wren"],
                  "noticed": [{"fact": "...", "holders": "street", "truth": "partial"}]}],
     "ties": [{"between": ["Tod", "Wren"], "fact": "...", "known": "street",
               "regards": {"Tod": "fond, exasperated", "Wren": "protective"}}]}

- What someone keeps to themselves is a fact flagged `private`: its first holder is the one
  who keeps it, the flag lists who else is in on it. It is sealed: the GM sees that it is
  there, not what it is (facts.shown); their actor reads it (mind.py). Everyone gets one, by
  lot something harmless or something that weighs, so that a seal by itself says nothing.
  What somebody else has noticed of it is a fact of theirs, and the thread to it.
- A tie is a fact both know, sealed if nobody else does, and how each regards the other: an
  attitude.

All of it was so before the story came to it. It is no news, so nothing that waits for
someone to learn something fires.
"""

import contextlib
import io
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import facts as fact_file
import sheet as sheet_mod
from entity_manager import is_dead, npcs_present
from game_time import STORED_FORMAT
from mind import Mind

MOST = 15                               # people at once: more of them would be done carelessly
LOT = ("harmless", "weighs")
MESSAGE = "Give the cast what is theirs."
FIELDS = {"private": ("who", "fact", "at", "also", "noticed"),
          "ties": ("between", "fact", "known", "regards")}


def lot(name: str) -> str:
    """Whether what someone keeps to themselves is harmless or weighs, drawn from their name."""
    return random.Random(f"{name} keeps").choice(LOT)


def keeps(fact: dict[str, Any]) -> str:
    """The id of whoever keeps this fact to themselves ('' for any other fact)."""
    return fact["holders"][0] if "private" in fact and fact.get("holders") else ""


# ---------- who has nothing yet ----------

def lacking(json_ops) -> list[str]:
    """The living who have nothing of their own yet, MOST at once, those first who are most
    in the story. As a campaign begins that is everyone on record; later, whoever has come
    into the story."""
    npcs, facts = json_ops.load_json("npcs.json") or {}, fact_file.load(json_ops)
    overview = json_ops.load_json("campaign-overview.json") or {}
    done = {keeps(f) for f in facts}
    weight = _in_story(json_ops, npcs, facts, overview)
    begins = bool(overview.get("opened")) and overview["opened"] == overview.get("game_time")
    names = [name for name, sheet in npcs.items() if isinstance(sheet, dict) and not is_dead(sheet)
             and f"npc:{name}" not in done and (weight.get(name) or begins)]
    return sorted(names, key=lambda name: -weight.get(name, 0))[:MOST]


def _in_story(json_ops, npcs, facts, overview) -> dict[str, int]:
    """How much each person is in the story: in how many facts and plots, and above all
    whether they are with the character right now."""
    weight: dict[str, int] = {}
    where = (overview.get("player_position") or {}).get("current_location", "")
    plots = (json_ops.load_json("plots.json") or {}).values()
    found = [name for f in facts for name in {*(f.get("holders") or []), *(f.get("about") or [])}]
    found += [name for p in plots for name in {p.get("owner"), *(p.get("involves") or [])} if name]
    for cid in found:
        if cid.startswith("npc:"):
            weight[cid[4:]] = weight.get(cid[4:], 0) + 1
    for name in npcs_present(npcs, where, overview.get("scene")):
        weight[name] = weight.get(name, 0) + len(facts) + 1
    return weight


def do_line(json_ops, when: str) -> list[str]:
    """The [DO] line that asks for the agent, if someone has nothing of their own yet; `when`:
    the moment for it, in words."""
    names = lacking(json_ops)
    if not names:
        return []
    return [f"[DO] {when}: ask the agent `secret-keeper`, \"{MESSAGE}\" It gives {', '.join(names)} "
            f"something they keep to themselves, which you don't get to read, and ties to each other."]


# ---------- what the agent reads ----------

class Cast(Mind):
    """What is on record, sealed or not, for whoever gives the cast what is theirs: the world,
    everybody in short, and the facts that concern those who have nothing yet (they, their
    side or everyone knows them, or they are about them). A long campaign's record would be
    too long to hand over whole, so of the others there is more only by name (`one`)."""

    def __init__(self, json_ops):
        super().__init__(json_ops, "")
        self.lacking = lacking(json_ops)

    def lines(self) -> list[str]:
        out: list[str] = []
        for part in (self._world(), self._character(), self._factions(), self._people(), self._plots(),
                     self._record(), self._map(), self._time()):
            if part:
                out += [*part, ""]
        return out[:-1]

    def _character(self) -> list[str]:
        import book_search
        me = self.json_ops.load_json("character.json") or {}
        who = ". ".join(x for x in (sheet_mod.get(me, "identity", f) for f in ("role", "background")) if x)
        return [f"The player's character: {self.player or 'not made yet'}{f', {who}' if who else ''}",
                *(["This world is from a book. Whoever you know from it keeps what the book gives them."]
                  if book_search.has_book(self.json_ops.world_state_dir) else [])]

    def _factions(self) -> list[str]:
        lines = []
        for row in self.factions.values():
            drives = "; ".join([*(row.get("impulses") or []), *(row.get("values") or [])])
            lines.append(f"- {row.get('name')}: {row.get('description', '')}" + (f" ({drives})" if drives else ""))
        return ["The factions:", *lines] if lines else []

    def _people(self) -> list[str]:
        """Those who have nothing yet, with their lot, then everyone else who is alive."""
        others = [name for name, sheet in self.npcs.items() if name not in self.lacking and not is_dead(sheet)]
        lines = ["These have nothing of their own yet, with the lot drawn for each:"]
        for name in self.lacking:
            lines += self._person(name, f" (lot: {lot(name)})")
        if others:
            lines += ["", "The others, for ties (what is on record of one: bash tools/gm-npc.sh cast \"<name>\"):"]
            for name in others:
                lines += self._person(name)
        return lines

    def _person(self, name: str, mark: str = "") -> list[str]:
        from factions import memberships
        from note_manager import current_attitudes
        sheet, cid = self.npcs[name], f"npc:{name}"
        sides = [self._name(f"faction:{m['id']}") + (" in secret" if m.get("secret") else "") for m in memberships(sheet)]
        usual = sheet_mod.get(sheet, "places", "usual") or []
        feels = [f"{self._name(whom)}: {f['fact']}" for (holder, whom), f in current_attitudes(self.facts).items()
                 if holder == cid]
        found = [("who", sheet_mod.get(sheet, "identity", "role")),
                 ("background", sheet_mod.get(sheet, "identity", "background")),
                 ("belongs to", ", ".join(sides)), ("usually at", "; ".join(usual)),
                 ("look", sheet_mod.look_line(sheet)),
                 *((label, sheet_mod.get(sheet, "personality", field)) for label, field in (
                     ("Big Five", "big_five"), ("demeanor", "demeanor"), ("strives all their life", "drive"),
                     ("values", "values"), ("fears", "fears"))),
                 ("regards", "; ".join(feels))]
        return [f"{name}{mark}", *(f"  {label}: {value}" for label, value in found if value)]

    def _plots(self) -> list[str]:
        lines = [f"- {p.get('goal', '')}" + (f" ({self._name(p['owner'])} is behind it)" if p.get("owner") else "")
                 for p in (self.json_ops.load_json("plots.json") or {}).values() if (p.get("status") or "open") == "open"]
        return ["The plots, which are the GM's:", *lines] if lines else []

    def _record(self) -> list[str]:
        from factions import knowers
        near = {"public", "street"}.union(*(knowers(f"npc:{name}", self.npcs) for name in self.lacking))
        facts = [f for f in self._facts() if near & {*(f.get("holders") or []), *(f.get("about") or [])}]
        return ["What is on record of them, their sides and the world, oldest first:",
                *self._by_day(facts, self._beside)] if facts else []

    def one(self, name: str) -> list[str]:
        """One of the others: who they are, and every fact they know themselves or that is about
        them."""
        cid = f"npc:{name}"
        facts = [f for f in self._facts() if cid in {*(f.get("holders") or []), *(f.get("about") or [])}]
        return [*self._person(name), *(["On record of them, oldest first:"] if facts else []),
                *self._by_day(facts, self._beside)]

    def _facts(self) -> list[dict[str, Any]]:
        return [f for f in self.facts if f.get("fact") and not f.get("attitude")]

    def _beside(self, f: dict[str, Any]) -> str:
        """Whom a fact is about, where its text doesn't say, whether it is so, and who knows it."""
        words = set(f["fact"].replace("'s", "").split())
        about = [name for name in (self._name(cid) for cid in f.get("about") or [] if cid.startswith("npc:"))
                 if not set(name.split()) & words]
        said = [f"about {', '.join(about)}" if about else "",
                {"wrong": "not so", "partial": "not the whole of it"}.get(f.get("truth"), ""),
                f"what {self._name(f['holders'][0])} was after then" if f.get("aim") else "",
                f"{self._name(keeps(f))} keeps it quiet" if keeps(f) else "",
                "known to " + (", ".join(self._name(h) for h in f.get("holders") or []) or "nobody")]
        return f" ({'; '.join(x for x in said if x)})"

    def _map(self) -> list[str]:
        """The places: what those are like where the new people are usually found, then every name."""
        places = self.json_ops.load_json("locations.json") or {}
        usual = dict.fromkeys(place for name in self.lacking for place in sheet_mod.get(self.npcs[name], "places", "usual") or [])
        lines = [f"- {place}: {places[place]['description']}" for place in usual if (places.get(place) or {}).get("description")]
        return [*(["Where they are usually found:", *lines] if lines else []), f"Every place on record: {'; '.join(places)}"]


def view(json_ops, name: str = "") -> str:
    """The cast as the agent reads it, or one of them by name (a key in npcs.json)."""
    cast = Cast(json_ops)
    if name:
        return "\n".join(cast.one(name))
    return "\n".join(cast.lines()) if cast.lacking else "Nobody lacks anything of their own. Answer that you are done."


# ---------- what it hands in ----------

def give(json_ops, spec: Any) -> tuple[list[str], int]:
    """Check it all, then record it. Returns (who has something of their own now, how many
    ties); raises ValueError with everything that is wrong, and then nothing is recorded."""
    if not isinstance(spec, dict) or set(spec) - set(FIELDS) or not all(isinstance(v, list) for v in spec.values()):
        raise ValueError('Give one JSON object with two lists: {"private": [...], "ties": [...]}.')
    check = _Check(json_ops)
    private = [check.private(raw, f"private {n}") for n, raw in enumerate(spec.get("private") or [], 1)]
    ties = [check.tie(raw, f"tie {n}") for n, raw in enumerate(spec.get("ties") or [], 1)]
    if missing := [name for name in check.lacking if f"npc:{name}" not in check.seen]:
        check.errors.append(f"Nothing yet for {', '.join(missing)}.")
    if check.errors:
        raise ValueError(" ".join(check.errors) + " Nothing was recorded.")
    _Record(json_ops).all(private, ties)
    return [p["who"].partition(":")[2] for p in private], len(ties)


class _Check:
    """What the agent hands in, made canonical (ids); `errors` gathers what is wrong."""

    def __init__(self, json_ops):
        from world_ids import WorldIds
        self.json_ops, self.ids = json_ops, WorldIds(json_ops)
        self.npcs = json_ops.load_json("npcs.json") or {}
        self.lacking = lacking(json_ops)
        self.seen: set[str] = set()
        self.errors: list[str] = []

    def _entry(self, raw: Any, kind: str, where: str) -> dict[str, Any]:
        if not isinstance(raw, dict) or set(raw) - set(FIELDS[kind]) or not str(raw.get("fact") or "").strip():
            self.errors.append(f"{where}: an object with {', '.join(FIELDS[kind])}, and a \"fact\" with a text.")
            return {}
        return raw

    def _living(self, raw: Any, where: str) -> str:
        """The id of someone alive on record, or ''."""
        cid, error = self.ids.resolve_as(str(raw or ""), ("npc",))
        if not error and is_dead(self.npcs.get(cid[4:]) or {}):
            error = f"{cid[4:]} is dead."
        if error:
            self.errors.append(f"{where}: {error}")
        return "" if error else cid

    def _holders(self, raw: Any, where: str) -> list[str]:
        """Who else knows: people, factions or the street, never the character."""
        ids, errors = self.ids.resolve_all([raw] if isinstance(raw, str) else raw or [], holders=True)
        if {"player", "public"} & set(ids):
            errors.append("the character finds out for themselves: not the player, not everyone.")
        self.errors += [f"{where}: {error}" for error in errors]
        return ids

    def private(self, raw: Any, where: str) -> dict[str, Any]:
        from faction_decisions import noticed
        raw = self._entry(raw, "private", where)
        if not raw:
            return {}
        who = self._living(raw.get("who"), where)
        if who and (who in self.seen or who[4:] not in self.lacking):
            self.errors.append(f"{where}: {who[4:]} has something of their own already.")
        self.seen.add(who)
        place, error = self.ids.resolve_as(str(raw["at"]), ("location",)) if raw.get("at") else ("", "")
        if error:
            self.errors.append(f"{where}, \"at\": {error}")
        hints = []
        for item in raw.get("noticed") or []:
            try:
                hints.append(noticed(self.json_ops, item, f"{where}, \"noticed\""))
            except ValueError as problem:
                self.errors.append(str(problem))
        if not raw.get("noticed"):
            self.errors.append(f"{where}: say what somebody has noticed of it (\"noticed\").")
        if any({"public", who} & set(hint["holders"]) for hint in hints):
            self.errors.append(f"{where}, \"noticed\": by somebody else, and not by everyone.")
        return {"who": who, "fact": _text(raw["fact"]), "at": place.partition(":")[2], "noticed": hints,
                "also": [h for h in self._holders(raw.get("also"), f"{where}, \"also\"") if h != who]}

    def tie(self, raw: Any, where: str) -> dict[str, Any]:
        from note_manager import check_attitude
        raw = self._entry(raw, "ties", where)
        between = raw.get("between")
        if raw and not (isinstance(between, list) and len(between) == 2):
            self.errors.append(f"{where}: \"between\" names two people.")
        if not raw or not isinstance(between, list):
            return {}
        both = [self._living(name, where) for name in between]
        if len(set(both)) < 2 and all(both):
            self.errors.append(f"{where}: a tie is between two different people.")
        given, regards = raw.get("regards") or {}, {}
        if not isinstance(given, dict):
            self.errors.append(f"{where}: \"regards\" is an object, {{\"<name>\": \"<adjectives>\"}}.")
            given = {}
        for name, words in given.items():
            cid, (words, error) = self._living(name, where), check_attitude(words)
            if error or cid and cid not in both:
                self.errors.append(f"{where}, \"regards\": {error or f'{name} is not one of the two.'}")
            regards[cid] = words
        known = [h for h in self._holders(raw.get("known"), f"{where}, \"known\"") if h not in both]
        return {"between": both, "fact": _text(raw["fact"]), "known": known, "regards": regards}


class _Record:
    """Writes it down: facts from before the story, and attitudes."""

    def __init__(self, json_ops):
        from note_manager import NoteManager
        self.notes = NoteManager(str(Path(json_ops.world_state_dir).parent.parent))
        overview = json_ops.load_json("campaign-overview.json") or {}
        self.when = _story_time(overview.get("opened")) or None

    def _fact(self, text: str, holders: list[str], **more) -> str:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as problem:
            fid = self.notes.add_fact(text, holders=holders, check=False, news=False, when=self.when, **more)
        if not fid:
            raise ValueError(problem.getvalue().replace("[ERROR] ", "").strip())
        return fid

    def all(self, private: list[dict[str, Any]], ties: list[dict[str, Any]]) -> None:
        for p in private:
            truth = self._fact(p["fact"], [p["who"], *p["also"]], at=p["at"] or None, nowhere=not p["at"],
                               sealed=True, private=p["also"])
            for hint in p["noticed"]:
                version = {"truth": hint["truth"], "version_of": truth} if hint.get("truth") else {}
                self._fact(hint["fact"], hint["holders"], nowhere=True, **version)
        for t in ties:
            self._fact(t["fact"], [*t["between"], *t["known"]], nowhere=True, sealed=not t["known"])
            for who, words in t["regards"].items():
                if words:
                    other = next(cid for cid in t["between"] if cid != who)
                    self.notes.set_attitude(who, words, other)


def _text(raw: Any) -> str:
    return " ".join(str(raw).split())


def _story_time(raw: Any) -> str:
    """'2189-06-14 18:40' for a stored time of the story, '' for anything else."""
    from datetime import datetime
    try:
        return f"{datetime.strptime(str(raw), STORED_FORMAT):%Y-%m-%d %H:%M}"
    except ValueError:
        return ""
