#!/usr/bin/env python3
"""Ids for what a fact can be about or held by.

    player                  the player character
    npc:<key>               an NPC, by its key in npcs.json
    location:<key>          a location, by its key in locations.json
    faction:<id>            a faction, by its id in factions.json; its name and
                            aliases find it too (lib/factions.py)
    street, public          rungs of the knowledge ladder
    clock:<key>             a threat clock, by its short name in threat-clocks.json;
                            only where a clock is asked for (on_clock triggers,
                            gm-clock.sh): a fact is never about or held by one

Item ids come with items that have ids. The stored id uses the exact
existing key ("npc:Auntie Ro"), so there is no separate table to keep in sync.
Input is forgiving: "npc:auntie-ro", "Auntie Ro" or an alias resolve to the same
id, the player's name resolves to `player`, and `here` to the place the character is at.
Anything unknown is refused with close matches, so a typo never becomes a new, empty id.
Every command finds people, places and factions through this module, so each takes the same
names (docs/conventions/tool-wrapper-contract.md).
"""

import difflib
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from entity_aliases import aliases_of, normalize_entity_name, resolve_entity_name
from sheet import aliases as sheet_aliases
from sheet import name as sheet_name

RUNGS = ("street", "public")
KINDS = ("npc", "location", "faction")
LATER = {"item": "items with ids"}
TABLE_FILES = {"npc": "npcs.json", "location": "locations.json", "faction": "factions.json",
               "player": "character.json"}
HERE = "here"
RESERVED = ("player", "anyone", HERE) + RUNGS  # words ids and triggers use
CLOCKS_FILE = "threat-clocks.json"


def find_clock(clocks: dict[str, Any], raw) -> str:
    """The key of the clock `raw` names, or '': its short name (case ignored,
    with or without a leading "clock:"), or failing that its whole text."""
    wanted = " ".join(str(raw or "").split())
    if wanted.lower().startswith("clock:"):
        wanted = wanted[6:].strip()
    low = wanted.lower()
    if not low:
        return ""
    for key in clocks:
        if key.lower() == low:
            return key
    for key, clock in clocks.items():
        if isinstance(clock, dict) and str(clock.get("text") or "").strip().lower() == low:
            return key
    return ""


class WorldIds:
    """Resolve ids against one campaign's files (a JsonOperations on its folder)."""

    def __init__(self, json_ops, player: dict[str, Any] = None):
        """`player`: a sheet to take as the player's instead of character.json
        (a character that is being created and isn't saved yet)."""
        self.json_ops = json_ops
        self._tables = None
        self._pc = player

    def _load(self) -> dict[str, dict]:
        if self._tables is None:
            from factions import resolver_table
            self._tables = {
                "npc": self.json_ops.load_json("npcs.json") or {},
                "location": self.json_ops.load_json("locations.json") or {},
                "faction": resolver_table(self.json_ops),   # by id, name and aliases
            }
        return self._tables

    def _player(self) -> dict[str, Any]:
        if self._pc is None:
            self._pc = self.json_ops.load_json("character.json") or {}
        return self._pc

    def player_name(self) -> str:
        return sheet_name(self._player())

    def _player_aliases(self) -> list[str]:
        return sheet_aliases(self._player())

    def all_ids(self) -> list[str]:
        """Every id that exists now, in a fixed order."""
        tables = self._load()
        return (["player"] + [f"{kind}:{key}" for kind in KINDS for key in tables[kind]]
                + list(RUNGS) + [f"clock:{key}" for key in self._clocks()])

    def _clocks(self) -> dict[str, Any]:
        """The clocks as they are now (not kept: commands add and remove them)."""
        clocks = self.json_ops.load_json(CLOCKS_FILE) or {}
        return clocks if isinstance(clocks, dict) else {}

    def resolve_clock(self, raw: str) -> tuple[str, str]:
        """("clock:<key>", '') or ('', why not, with close matches)."""
        clocks = self._clocks()
        key = find_clock(clocks, raw)
        if key:
            return f"clock:{key}", ""
        text = " ".join(str(raw or "").split())
        if text.lower().startswith("clock:"):
            text = text[6:].strip()
        if not text:
            return "", "An empty clock name."
        if not clocks:
            return "", f"No clock '{text}': there are no clocks yet (gm-clock.sh add)."
        by_low = {key.lower(): key for key in clocks}
        close = difflib.get_close_matches(text.lower(), list(by_low), n=3, cutoff=0.6)
        close += [k for k in by_low if text.lower() in k.split() and k not in close]
        if close:
            return "", f"No clock '{text}'; did you mean: {', '.join(by_low[k] for k in close[:3])}?"
        return "", f"No clock '{text}'. Clocks: {', '.join(clocks)}."

    def _is_player(self, text: str) -> bool:
        name = self.player_name()
        low = text.strip().lower()
        if low == "player":
            return True
        for known in ([name] if name else []) + self._player_aliases():
            if low == known.lower() or normalize_entity_name(text) == normalize_entity_name(known):
                return True
        return False

    def _suggest(self, text: str, kinds=KINDS) -> str:
        """', did you mean: …?' with up to three close ids, or ''."""
        tables = self._load()
        choices = {}
        for kind in kinds:
            for key in tables[kind]:
                choices[normalize_entity_name(key) or key.lower()] = f"{kind}:{key}"
        query = normalize_entity_name(text) or text.lower()
        close = difflib.get_close_matches(query, list(choices), n=3, cutoff=0.75)
        # Part of a key ("Ilse" or "Ilse Varga" for "Doc Ilse Varga") counts too.
        close += [n for n in choices if query and set(query.split()) <= set(n.split()) and n not in close]
        return f"; did you mean: {', '.join(choices[n] for n in close[:3])}?" if close else ""

    def close_names(self, name: str, kind: str) -> list[str]:
        """Existing records of `kind` ("npc" or "location") whose name or alias is
        close to `name`: nearly the same spelling ("Ilse Vargas"), or one name
        inside the other word by word ("Ilse Varga" and "Director Ilse Varga",
        "Seo" and "Mama Seo"). For a warning when a new record is made: the same
        person or place under a second name splits what is known about them.
        A place is compared with those it could be (sites.comparable: not "Cell 2"
        with "Cell 1"), a location in a site by its own name: the site's in front
        makes all of them look alike.
        Returns ids, best match first; [] if none."""
        import sites
        place = kind == "location"
        own = sites.own_name(name) if place else str(name).strip()
        query = normalize_entity_name(own) or own.lower()
        words = set(query.split())
        if not words:
            return []
        scored = []
        for key, data in self._load()[kind].items():
            if place and not sites.comparable(key, name):
                continue
            best = 0.0
            for known in [sites.own_name(key) if place else key, *aliases_of(data)]:
                other = normalize_entity_name(known) or known.lower()
                ratio = difflib.SequenceMatcher(None, query, other).ratio()
                theirs = set(other.split())
                inside = words <= theirs or theirs <= words
                if inside or ratio >= 0.8:
                    best = max(best, 1.0 if other == query else max(ratio, 0.9 if inside else 0))
            if best:
                scored.append((-best, key))
        return [f"{kind}:{key}" for _, key in sorted(scored)]

    def resolve(self, raw: str) -> tuple[str, str]:
        """(canonical id, '') or ('', why it was refused)."""
        text = str(raw or "").strip()
        if not text:
            return "", "An empty id."
        kind, sep, rest = text.partition(":")
        kind = kind.strip().lower()
        if not sep:
            return self._resolve_bare(text)
        rest = rest.strip()
        if kind in LATER:
            return "", f"'{text}': {kind} ids come once there are {LATER[kind]}."
        if kind == "clock":
            return "", (f"'{text}' is a clock: a fact is about or known to people and "
                        f"places. A clock is named in on_clock triggers and gm-clock.sh.")
        if kind not in KINDS:
            return "", (f"'{text}': unknown kind '{kind}'. Use player, "
                        f"{', '.join(k + ':<name>' for k in KINDS)}, street or public.")
        key = resolve_entity_name(rest, self._load()[kind])
        if key is None and kind == "npc" and self._is_player(rest):
            return "player", ""  # a canon character: the NPC is the player now
        if key is None:
            return "", f"No {kind} '{rest}'{self._suggest(rest, kinds=(kind,))}"
        return f"{kind}:{key}", ""

    def here(self) -> str:
        """The key of the place the character is at, or ''."""
        position = (self.json_ops.load_json("campaign-overview.json") or {}).get("player_position") or {}
        return (position.get("current_location") or "") if isinstance(position, dict) else ""

    def _resolve_bare(self, text: str) -> tuple[str, str]:
        low = text.lower()
        if low in RUNGS:
            return low, ""
        if low == HERE:
            here = self.here()
            return (f"location:{here}", "") if here else ("", "The character is nowhere yet, so 'here' is no place.")
        if self._is_player(text):
            return "player", ""
        hits = [f"{kind}:{key}" for kind in KINDS
                if (key := resolve_entity_name(text, self._load()[kind])) is not None]
        if len(hits) == 1:
            return hits[0], ""
        if hits:
            return "", f"'{text}' fits several: {', '.join(hits)}. Give the kind."
        return "", f"Nothing called '{text}'{self._suggest(text)}"

    def _names(self):
        """(id, name) for every name the text can mention: keys, aliases, the player's name."""
        out = []
        player = self.player_name()
        if player:
            out.append(("player", player))
        out += [("player", a) for a in self._player_aliases()]
        for kind in KINDS:
            for key, data in self._load()[kind].items():
                if kind != "faction":            # a faction's id is no name ("psm")
                    out.append((f"{kind}:{key}", key))
                if kind == "location" and "#" in key:    # its own name in its site
                    out.append((f"{kind}:{key}", key.split("#", 1)[1].strip()))
                out += [(f"{kind}:{key}", a) for a in aliases_of(data)]
        return out

    def mentioned(self, text: str) -> list[str]:
        """Ids whose name appears in `text`, in the order found.

        A name counts only as a whole: case and punctuation may differ, but the
        first letter must be a capital, so "Tally" counts and "keep a tally"
        doesn't. Leading titles and parentheticals are ignored ("the Stalled
        Car" finds "The Stalled Car (Mags Teller)"). A name inside a longer one
        that is also found ("Lantern" in "the Lantern noodle stall") is skipped.
        """
        import re
        found = []  # (start, end, id)
        for cid, name in self._names():
            words = (normalize_entity_name(name) or name).split()
            if not words:
                continue
            pattern = r"(?<!\w)" + r"[\W_]+".join(re.escape(w) for w in words) + r"(?!\w)"
            for m in re.finditer(pattern, text, flags=re.IGNORECASE):
                if m.group(0)[0].isupper():
                    found.append((m.start(), m.end(), cid))
        found.sort(key=lambda f: (f[0], -(f[1] - f[0])))
        ids, covered = [], []
        for start, end, cid in found:
            if any(s <= start and end <= e for s, e in covered):
                continue
            covered.append((start, end))
            if cid not in ids:
                ids.append(cid)
        return ids

    def resolve_as(self, raw: str, kinds) -> tuple[str, str]:
        """Like resolve, limited to some kinds ("player", "npc", "location"), as
        a trigger type needs: a bare name is looked up only among those kinds,
        and an id of another kind is refused."""
        text = str(raw or "").strip()
        wanted = " or ".join({"player": "the player", "npc": "an NPC", "location": "a place",
                              "faction": "a faction", "clock": "a clock"}.get(k, k) for k in kinds)
        if "clock" in kinds and (text.lower().startswith("clock:") or tuple(kinds) == ("clock",)):
            return self.resolve_clock(text)
        if ":" in text:
            cid, error = self.resolve(text)
        elif "player" in kinds and self._is_player(text):
            return "player", ""
        else:
            named = tuple(k for k in kinds if k in KINDS)
            hits = [f"{kind}:{key}" for kind in named
                    if (key := resolve_entity_name(text, self._load()[kind])) is not None]
            if len(hits) > 1:
                return "", f"'{text}' fits several: {', '.join(hits)}. Give the kind."
            if hits:
                cid, error = hits[0], ""
            else:
                cid, error = self.resolve(text)  # something of another kind?
                if not cid:
                    hint = self._suggest(text, named)
                    return "", f"No {' or '.join(named) or 'player'} '{text}'{hint or '.'}"
        if error:
            return "", error
        if cid.partition(":")[0] not in kinds:
            return "", (f"'{text}' is the player's character, not {wanted} (gm-player.sh, gm-body.sh)."
                        if cid == "player" else f"'{text}' is {cid}, not {wanted}.")
        return cid, ""

    @staticmethod
    def drop_needless_aliases(aliases, name: str) -> tuple[list[str], list[str]]:
        """(the aliases worth keeping, a note for each one left out) for a record
        being made: an alias the name check already finds as `name` (case,
        punctuation, a leading 'the' or 'Saint') adds nothing, and a common word
        ("the flat") is no name (check_alias). A record is made without them rather
        than refused: one such alias ("the Underpass", "Ayo's", "the flat") would
        throw away a whole opening. Added later (change_aliases), a
        common word is refused."""
        own = normalize_entity_name(name)
        kept, notes = [], []
        for a in aliases:
            if own and normalize_entity_name(a) == own:
                notes.append(f"'{a}' is not kept as an alias: the name check already "
                             f"finds '{name}' by it (case, punctuation and a leading title "
                             f"such as 'the' or 'Saint' are ignored).")
            elif is_common_words(a) and normalize_entity_name(a) not in RESERVED:
                notes.append(f"'{a}' is not kept as an alias: it is a common word, which "
                             f"the name check would find wherever the word is written. An "
                             f"alias is a shorter proper name, with a capital letter.")
            else:
                kept.append(a)
        return kept, notes

    def check_alias(self, alias: str, owner: str) -> str:
        """Why `alias` can't be a short name of `owner` (`player`, npc:<key> or
        location:<key>; an NPC or place needn't exist yet), or '' if it can.

        The name check finds aliases in a fact's text as it finds names, so an
        alias must point at one thing only: not the name or alias of another NPC
        or place, not the player's name, not a word ids use."""
        text = str(alias or "").strip()
        norm = normalize_entity_name(text)
        if not norm:
            return f"'{text}' is not a name."
        if text.lower() in RESERVED or norm in RESERVED:
            return f"'{text}' is a word ids use ({', '.join(RESERVED)})."
        if is_common_words(text):
            return (f"'{text}' is a common word, not a name: the name check would find it "
                    f"wherever the word is written, and take other names that contain it "
                    f"for this one. An alias is a shorter proper name, with a capital letter "
                    f"('the Yard' for Old Iron's Yard, 'Ish's flat', a number like '4419'), "
                    f"or there is none.")
        own = self.player_name() if owner == "player" else owner.partition(":")[2]
        if owner.startswith("faction:"):
            names = aliases_of(self._load()["faction"].get(own))
            own = names[0] if names else ""            # its name, not its id
        if norm == normalize_entity_name(own):
            if text.lower() == own.lower():
                return f"'{text}' is {owner}'s own name; an alias is another name for it."
            return (f"'{text}' needs no alias: the name check already finds it as '{own}' "
                    f"(case, punctuation and a leading title such as 'the' or 'Saint' "
                    f"are ignored).")
        for cid, name in self._names():
            if cid != owner and (normalize_entity_name(name) or name.lower()) == norm:
                return f"'{text}' already names {cid}."
        return ""

    def resolve_holder(self, raw: str) -> tuple[str, str]:
        """Like resolve, for who can know a fact: a place can't."""
        cid, error = self.resolve(raw)
        if cid.startswith("location:"):
            return "", (f"'{raw}' is a place, and a place can't know a fact. Use street, "
                        f"public, or the NPCs there.")
        return cid, error

    def present(self, listening: bool = True) -> list[str]:
        """Default holders in a scene: the player plus the NPCs present (party
        members and the scene list; never the dead), and the scene's listeners
        unless `listening` is False (who is really here)."""
        from entity_manager import is_dead, npcs_present, scene_listeners
        overview = self.json_ops.load_json("campaign-overview.json") or {}
        pos = overview.get("player_position") or {}
        here = pos.get("current_location", "") if isinstance(pos, dict) else ""
        npcs = self._load()["npc"]
        present = ["player"] + [f"npc:{name}" for name in
                                npcs_present(npcs, here, overview.get("scene"))]
        if listening:
            present += [h for h in scene_listeners(here, overview.get("scene"))
                        if h not in present and not (h.startswith("npc:")
                                                     and is_dead(npcs.get(h[4:]) or {}))]
        return present

    def resolve_all(self, raws, holders: bool = False) -> tuple[list[str], list[str]]:
        """(ids, errors) for several; duplicates collapse, order is kept.
        `holders` refuses places (see resolve_holder)."""
        ids, errors = [], []
        for raw in raws or []:
            cid, error = self.resolve_holder(raw) if holders else self.resolve(raw)
            if error:
                errors.append(error)
            elif cid not in ids:
                ids.append(cid)
        return ids, errors


_ARTICLES = {"the", "a", "an"}


def is_common_words(text: str) -> bool:
    """Whether `text` is only common words: apart from an article, no word has a
    capital letter or a digit ("the flat", "next door"; not "the Yard", "Ish's flat",
    "4419")."""
    words = [w for w in re.findall(r"[^\W_]+", str(text or "")) if w.lower() not in _ARTICLES]
    return bool(words) and not any(c.isupper() or c.isdigit() for w in words for c in w)


def close_name_refusal(close: list[str], kind: str, name: str) -> str:
    """Why a new record with a name close to existing ones is refused, or ''."""
    if not close:
        return ""
    tool = {"npc": "gm-npc.sh show", "location": "gm-location.sh show",
            "faction": "gm-faction.sh show"}[kind]
    first = close[0].partition(":")[2]
    what = {"npc": "person", "location": "place", "faction": "faction"}[kind]
    part = _part_of(close, name) if kind == "location" else ""
    return (f"'{name}' is close to {', '.join(close[:3])}. The same {what} under two names "
            f"splits what is known about them, so this is refused: look at bash tools/{tool} "
            f"\"{first}\". A second name for them is an alias. {part}If it really is another "
            f"{what}, add --another.")


def _part_of(close: list[str], name: str) -> str:
    """For a new place whose name holds a close site's ("Velvet Room Alley" beside
    The Velvet Room): the site form, as a sentence, or ''."""
    words = str(name).split()
    for cid in close:
        site = cid.partition(":")[2]
        if "#" in site:
            continue
        own = set(normalize_entity_name(site).split())
        rest = [w for w in words if normalize_entity_name(w) and normalize_entity_name(w) not in own]
        if own and own <= set(normalize_entity_name(name).split()) and rest:
            return (f"If it is part of {site} (a room, a yard, an alley), it is a location in "
                    f"that site: \"{site}#{' '.join(rest)}\". ")
    return ""


def needs_short_name(name: str) -> bool:
    """A name of several words, titles aside, needs aliases: the story will say
    "Dogen", not "Dogen Mabuchi", and facts, triggers and rolls find people only by
    a name they know."""
    return len(normalize_entity_name(name).split()) > 1


def short_name_example(name: str) -> str:
    """The first word of a name that isn't a title ("Ishbel" for "Lady Ishbel Rue"),
    for an example."""
    words = str(name).split()
    return next((w for w in words if normalize_entity_name(w)), words[0] if words else name)


def check_player_aliases(json_ops, character: dict[str, Any], given: bool,
                         canon: str = None) -> list[str]:
    """The aliases of a player character that is being created, tidied, or
    ValueError. A name of several words needs them: the story will say "Dogen",
    not "Dogen Mabuchi", and facts, triggers and rolls find the character only by
    a name they know. `given` says whether the interview gave any (an empty list
    is an answer: there is no shorter name). `canon` is the NPC who becomes this
    character: their own names don't count as taken."""
    name = sheet_name(character)
    aliases = list(dict.fromkeys(str(a).strip() for a in sheet_aliases(character) if str(a).strip()))
    if not given and needs_short_name(name):
        first = short_name_example(name)
        raise ValueError(
            f"'{name}' needs \"aliases\" under identity: the shorter names the story will use "
            f"(e.g. [\"{first}\"]), since facts, triggers and rolls find the character only by "
            f"a name they know. Never a family name others share. If there is none: [].")
    ids = WorldIds(json_ops, player=dict(character, identity=dict(character.get("identity") or {},
                                                                  aliases=[])))
    if canon:
        ids._load()["npc"].pop(canon, None)   # this NPC is the character from now on
    errors = [e for a in aliases if (e := ids.check_alias(a, "player"))]
    if errors:
        raise ValueError(" ".join(errors))
    return aliases


def change_aliases(json_ops, kind: str, name: str, add=(), remove=()) -> tuple[str, list[str]]:
    """Add aliases to an NPC, a place or the player (kind "npc", "location" or
    "player"; the player needs no `name`), or remove them, and save. Returns
    (key, aliases); raises ValueError for an unknown name, an alias it doesn't
    have, or a refused alias (see check_alias)."""
    ids = WorldIds(json_ops)
    if kind == "player":
        table = json_ops.load_json(TABLE_FILES[kind]) or {}
        if not table:
            raise ValueError("No character yet.")
        cid, key, entry = "player", ids.player_name(), table
    else:
        cid, error = ids.resolve_as(name, (kind,))
        if error:
            raise ValueError(error)
        key = cid.partition(":")[2]
        table = json_ops.load_json(TABLE_FILES[kind]) or {}
        entry = table[key]
    holder = entry if kind in ("location", "faction") else entry.setdefault("identity", {})
    have = {a.lower() for a in holder.get("aliases") or []}
    gone = {r.strip().lower() for r in remove}
    errors = [f"{key} has no alias '{r}'." for r in remove if r.strip().lower() not in have]
    errors += [e for a in add if (e := ids.check_alias(a, cid))]
    if errors:
        raise ValueError(" ".join(errors))
    aliases = [a for a in holder.get("aliases") or [] if a.lower() not in gone]
    for a in add:
        if a.strip().lower() not in {x.lower() for x in aliases}:
            aliases.append(a.strip())
    if aliases:
        holder["aliases"] = aliases
    else:
        holder.pop("aliases", None)
    json_ops.save_json(TABLE_FILES[kind], table)
    return key, aliases


def main():
    """`world_ids.py check <id>…` or `world_ids.py list`: for the GM and for testing."""
    from campaign_manager import CampaignManager
    from json_ops import JsonOperations
    args = sys.argv[1:]
    campaign = CampaignManager().get_active_campaign_dir()
    if campaign is None:
        print("No active campaign.", file=sys.stderr)
        return 1
    ids = WorldIds(JsonOperations(str(campaign)))
    if args[:1] == ["list"]:
        print("\n".join(ids.all_ids()))
        return 0
    if args[:1] == ["check"] and args[1:]:
        bad = 0
        for raw in args[1:]:
            cid, error = ids.resolve(raw)
            print(f"{raw} → {cid}" if cid else f"{raw}: {error}")
            bad += bool(error)
        return 1 if bad else 0
    print("Usage: world_ids.py list | check <id>…", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
