"""Factions: a group of people with a shared goal, impulses and values.

factions.json, keyed by a short id ("lull"), which is how the rest of the world
names the faction: `faction:lull` holds facts and world-rule values, is what a
fact is about, and learns things (on_learn). The record only describes the faction:

    "lull": {"name": "Lull Corporation", "aliases": ["Lull"], "kind": "megacorp",
             "description": "…", "impulses": ["…"], "values": ["…"],
             "leader": "npc:…", "successor": "npc:…",
             "assets": [{"name": "The Mesh", "note": "…"}], "tags": ["corp"],
             "ties": {"psm": "pays the building's bills; one creature, two logos"},
             "regard": {"line": "…", "standing": -3, "weighed": ["f12"]}}

`ties`: how this faction sees each other one it has history with, a line of text;
the Relation (faction_rules.py) is the number, the tie says why. `regard`: how it last
judged the player's character (regard.py); the number is the Standing, a world rule.

Everything else lives where it already has a home: its goal is a plot it owns, its
secrets are facts it holds, the world's own numbers for it (Patience, Alert) are
world rules held by factions.

Membership is on the NPC's sheet: `identity.factions`, [{"id": "lull"}, {"id":
"coven", "secret": true}]. What a faction knows, every member knows: an NPC knows a
fact they hold, or one held by a faction they belong to (`knows`). Joining is
learning (the member's on_learn consequences fire), leaving loses the faction's
knowledge. A secret membership is known only to the faction's members: the GM sees
it marked; anyone else finding out is a fact ("Jax is in the Coven").
"""

import re
from pathlib import Path
from typing import Any

FILE = "factions.json"
TEXT_FIELDS = ("name", "kind", "description")
PEOPLE_FIELDS = ("leader", "successor")
LIST_FIELDS = ("impulses", "values", "tags")
FIELDS = TEXT_FIELDS + PEOPLE_FIELDS + LIST_FIELDS
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class FactionError(ValueError):
    """A faction change that can't be made. The message says how to fix it."""


# ---------- reading ----------

def has_file(json_ops) -> bool:
    return (Path(json_ops.world_state_dir) / FILE).exists()


def load(json_ops) -> dict[str, dict[str, Any]]:
    """The factions of factions.json ({} if there is none)."""
    data = json_ops.load_json(FILE) or {}
    if not isinstance(data, dict):
        raise FactionError(f"{FILE} must be an object of factions by id.")
    return {k: v for k, v in data.items() if isinstance(v, dict)}


def known(json_ops) -> dict[str, dict[str, Any]]:
    """The campaign's factions (factions.json)."""
    return load(json_ops)


def make_id(name: str) -> str:
    """'lull-corporation' for "Lull Corporation", 'combine' for "The Combine"."""
    words = re.sub(r"[^a-z0-9]+", " ", str(name).lower()).split()
    if len(words) > 1 and words[0] == "the":
        words = words[1:]
    return "-".join(words)


def resolver_table(json_ops) -> dict[str, dict[str, Any]]:
    """{id: {"aliases": [name, *aliases]}}: the factions as the id resolver matches
    them, by id, name or alias (world_ids.py)."""
    return {fid: {"aliases": [f.get("name", fid), *(f.get("aliases") or [])]}
            for fid, f in load(json_ops).items()}


# ---------- members ----------

def memberships(sheet) -> list[dict[str, Any]]:
    """A sheet's memberships: [{"id": ..., "secret": True}] ("secret" only when true)."""
    found = ((sheet or {}).get("identity") or {}).get("factions") or []
    return [m for m in found if isinstance(m, dict) and m.get("id")]


def knowers(holder: str, npcs: dict[str, Any]) -> set[str]:
    """The holders whose knowledge `holder` draws on: themselves, and for an NPC each
    faction they belong to (what a faction knows, every member knows)."""
    out = {holder}
    kind, _, key = holder.partition(":")
    if kind == "npc":
        out |= {f"faction:{m['id']}" for m in memberships(npcs.get(key))}
    return out


def knows(holder: str, holders, npcs: dict[str, Any]) -> bool:
    """Whether `holder` knows a fact held by `holders` (`public`: everyone)."""
    return isinstance(holders, list) and ("public" in holders
                                          or bool(knowers(holder, npcs) & set(holders)))


def members(npcs: dict[str, Any], fid: str, living: bool = True) -> list[tuple[str, bool]]:
    """(NPC key, secret) of a faction's members; the dead too unless `living`."""
    from entity_manager import is_dead
    return [(key, bool(m.get("secret"))) for key, npc in npcs.items()
            if isinstance(npc, dict) and (not living or not is_dead(npc))
            for m in memberships(npc) if m["id"] == fid]


# ---------- presence ----------

PRESENCE = (0, 5)     # 0 not there (an enemy's headquarters), 1 a few, 3 a strong hand, 5 they run it
EYES = 4              # from here they have eyes at the place: its card names them, and so does a trip that passes


def presence(json_ops, place: str) -> dict[str, int]:
    """{faction id: 0–5} at a place (its key); a faction not listed: never written.
    A location in a site has its site's (sites.py)."""
    import sites
    loc = (json_ops.load_json("locations.json") or {}).get(sites.site_of(place)) or {}
    found = loc.get("presence") if isinstance(loc, dict) else None
    return dict(found) if isinstance(found, dict) else {}


def eyes(json_ops, place_id: str) -> list[tuple[str, int]]:
    """(faction id, presence) of the factions with eyes at `location:<key>`, most first."""
    here = presence(json_ops, place_id.partition(":")[2])
    return sorted(((f, n) for f, n in here.items() if n >= EYES), key=lambda x: -x[1])


def presence_of(json_ops, fid: str) -> list[tuple[str, int]]:
    """(place key, presence) of one faction, most first."""
    places = json_ops.load_json("locations.json") or {}
    found = [(k, (v.get("presence") or {}).get(fid)) for k, v in places.items() if isinstance(v, dict)]
    return sorted(((k, n) for k, n in found if n is not None), key=lambda x: -x[1])


# ---------- the manager ----------

class FactionManager:
    """Create and change the factions of one campaign (a JsonOperations on its folder)."""

    def __init__(self, json_ops):
        self.json_ops = json_ops
        self.notes: list[str] = []

    def _ids(self):
        from world_ids import WorldIds
        return WorldIds(self.json_ops)

    def _save(self, table: dict[str, Any]) -> None:
        self.json_ops.save_json(FILE, table)

    def key(self, raw) -> str:
        """The id of the faction `raw` names (id, name or alias), or FactionError."""
        text = " ".join(str(raw or "").split())
        cid, error = self._ids().resolve_as(text if text.lower().startswith("faction:")
                                            else f"faction:{text}", ("faction",))
        if error:
            raise FactionError(f"{error.rstrip('.')} (bash tools/gm-faction.sh list).")
        return cid.partition(":")[2]

    def _person(self, raw) -> str:
        if not str(raw or "").strip():
            return ""
        cid, error = self._ids().resolve_as(raw, ("npc",))
        if error:
            raise FactionError(f"{error} A faction's leader or successor is a known NPC "
                               f"(gm-npc.sh create).")
        return cid

    def _check_name(self, name: str, fid: str, another: bool) -> None:
        """A name no other faction, person or place has, and not close to another
        faction's unless `another`."""
        from world_ids import close_name_refusal
        ids = self._ids()
        problem = ids.check_alias(name, f"faction:{fid}")
        if problem and "already names" in problem:
            raise FactionError(problem)
        close = [c for c in ids.close_names(name, "faction") if c != f"faction:{fid}"]
        refusal = "" if another else close_name_refusal(close, "faction", name)
        if refusal:
            raise FactionError(refusal)

    def create(self, name: str, description: str, fid: str = "", kind: str = "",
               impulses=(), values=(), aliases=(), tags=(), leader: str = "",
               successor: str = "", another: bool = False, power=()) -> str:
        """A new faction; returns its id. `description` is required: what it is, a
        sentence or two (on disk before it is narrated, like a place). `power`: how strong
        it is, "<power>=N" each (_strength)."""
        name = " ".join(str(name or "").split())
        description = " ".join(str(description or "").split())
        if not name:
            raise FactionError("A faction needs a name.")
        if not description:
            raise FactionError(f"{name} needs a description: what it is, in a sentence or two.")
        fid, strength = _check_id((fid or make_id(name)).strip().lower()), _strength(power)
        table = load(self.json_ops)
        if fid in table:
            raise FactionError(f"There is a faction '{fid}' already ({table[fid].get('name')}). "
                               f"Give another id with --id.")
        self._check_name(name, fid, another)
        row = {"name": name}
        if aliases := self._checked_aliases(name, fid, aliases):
            row["aliases"] = aliases
        if kind.strip():
            row["kind"] = " ".join(kind.split())
        row["description"] = description
        row.update({field: items for field, given in (("impulses", impulses), ("values", values))
                    if (items := _lines(given))})
        row.update({field: who for field, raw in (("leader", leader), ("successor", successor))
                    if (who := self._person(raw))})
        if tags := _tags(tags):
            row["tags"] = tags
        table[fid] = row
        self._save(table)
        self._into_bag(fid)
        for which, value in strength.items():
            import world_rules
            world_rules.change(self.json_ops, which, f"faction:{fid}", to=value, cause="a new faction")
        for field in PEOPLE_FIELDS:
            if row.get(field):
                self._ensure_member(fid, row[field], field)
        return fid

    def _into_bag(self, fid: str) -> None:
        """A new faction gets its full share of the faction bag at once, as if it had
        been there from the start: 3 tokens of its own, 1 job token and 2 blanks. A bag never
        drawn yet holds them already (its start is built from the factions)."""
        import faction_rules
        import rule_bag
        import world_rules
        if faction_rules.BAG not in (world_rules.load_state(self.json_ops).get("world") or {}):
            return
        for kind, n in ((fid, faction_rules.OWN_TOKENS),
                        (faction_rules.job_kind(fid), faction_rules.JOB_TOKENS),
                        (faction_rules.BLANK, faction_rules.BLANKS)):
            rule_bag.put(self.json_ops, faction_rules.BAG, "world", kind, n, cause="a new faction")
        self.notes.append(f"{faction_rules.BAG}: {fid} gets its share of the bag, "
                          f"{faction_rules.OWN_TOKENS} tokens, a job token and "
                          f"{faction_rules.BLANKS} blanks.")

    def _checked_aliases(self, name: str, fid: str, aliases) -> list[str]:
        aliases = list(dict.fromkeys(a.strip() for a in aliases if a.strip()))
        from world_ids import WorldIds
        aliases, dropped = WorldIds.drop_needless_aliases(aliases, name)
        self.notes += dropped
        problems = [p for a in aliases if (p := self._ids().check_alias(a, f"faction:{fid}"))]
        if problems:
            raise FactionError(" ".join(problems))
        return aliases

    def set_field(self, raw, field: str, given: list[str]) -> tuple[str, Any]:
        """Replace one field (a list field: all of it; nothing given clears it).
        Returns (id, the value before)."""
        if field not in FIELDS:
            raise FactionError(f"A faction's fields are {', '.join(FIELDS)} (aliases: "
                               f"gm-faction.sh alias; assets: gm-faction.sh asset); "
                               f"not '{field}'.")
        fid = self.key(raw)
        table = load(self.json_ops)
        row = table[fid]
        before = row.get(field)
        if field in LIST_FIELDS:
            value = _tags(given) if field == "tags" else _lines(given)
        else:
            value = " ".join(given[0].split()) if given else ""
            if field in ("name", "description") and not value:
                raise FactionError(f"A faction's {field} can't be empty.")
            if field == "name":
                self._check_name(value, fid, another=True)
            if field in PEOPLE_FIELDS:
                value = self._person(value)
        if value:
            row[field] = value
        else:
            row.pop(field, None)
        self._save(table)
        if field in PEOPLE_FIELDS and value:
            self._ensure_member(fid, value, field)
        return fid, before

    def asset(self, raw, name: str, note: str = "", remove: bool = False) -> tuple[str, list]:
        """Add a named asset (or replace its note), or remove it. Returns (id, assets)."""
        fid = self.key(raw)
        table = load(self.json_ops)
        row = table[fid]
        name = " ".join(str(name or "").split())
        assets = [a for a in row.get("assets") or [] if isinstance(a, dict)]
        mine = [a for a in assets if str(a.get("name", "")).lower() == name.lower()]
        if remove:
            if not mine:
                raise FactionError(f"{row['name']} has no asset '{name}' (it has: "
                                   f"{', '.join(a['name'] for a in assets) or 'none'}).")
            assets = [a for a in assets if a not in mine]
        else:
            note = " ".join(str(note or "").split())
            if not name or not note:
                raise FactionError("An asset needs a name and a note: what it is, one sentence.")
            if mine:
                mine[0]["note"] = note
            else:
                assets.append({"name": name, "note": note})
        if assets:
            row["assets"] = assets
        else:
            row.pop("assets", None)
        self._save(table)
        return fid, assets

    def tie(self, raw, raw_other, text: str = "") -> tuple[str, str, str]:
        """How faction `raw` sees `raw_other`, one line; an empty text removes it.
        Returns (id, other id, the text before)."""
        fid, other = self.key(raw), self.key(raw_other)
        if fid == other:
            raise FactionError("A tie is between two factions.")
        table = load(self.json_ops)
        ties = dict(table[fid].get("ties") or {})
        before = ties.pop(other, "")
        text = " ".join(str(text or "").split())
        if text:
            ties[other] = text
        elif not before:
            raise FactionError(f"{fid} has no tie to {other} to remove; give the text.")
        if ties:
            table[fid]["ties"] = ties
        else:
            table[fid].pop("ties", None)
        self._save(table)
        return fid, other, before

    # ---------- membership ----------

    def _npc(self, raw) -> tuple[str, str]:
        cid, error = self._ids().resolve_as(raw, ("npc",))
        if error:
            raise FactionError(f"{error.rstrip('.')}. Only NPCs belong to factions for now; the "
                               f"character's memberships come with what the character knows.")
        return cid, cid.partition(":")[2]

    def _ensure_member(self, fid: str, cid: str, why: str) -> None:
        npcs = self.json_ops.load_json("npcs.json") or {}
        key = cid.partition(":")[2]
        if not any(m["id"] == fid for m in memberships(npcs.get(key))):
            self.join(fid, cid)
            self.notes.append(f"{key} is its {why}, so a member now.")

    def join(self, raw_faction, raw_npc, secret: bool | None = None) -> dict[str, Any]:
        """An NPC joins a faction, and learns what it knows: their on_learn consequences
        fire for each fact. `secret`: only the faction's members know. For a member
        already, `secret` True or False changes only the flag. Returns {"faction",
        "npc", "learned": fact ids, "fired": consequences, "changed": flag only}."""
        from entity_manager import is_dead
        fid = self.key(raw_faction)
        cid, key = self._npc(raw_npc)
        npcs = self.json_ops.load_json("npcs.json") or {}
        npc = npcs[key]
        name = load(self.json_ops)[fid]["name"]
        had = next((m for m in memberships(npc) if m["id"] == fid), None)
        if had:
            if secret is None or bool(had.get("secret")) == secret:
                raise FactionError(f"{key} is a member of {name} already"
                                   + (" (secret)." if had.get("secret") else ".")
                                   + " --secret or --open changes who knows it.")
            if secret:
                had["secret"] = True
            else:
                had.pop("secret", None)
            self.json_ops.save_json("npcs.json", npcs)
            return {"faction": fid, "npc": key, "learned": [], "fired": [], "changed": True}
        if is_dead(npc):
            raise FactionError(f"{key} is dead and joins nothing.")
        import facts as fact_file
        facts = fact_file.load(self.json_ops)
        knew = {f["id"] for f in facts if knows(cid, f.get("holders"), npcs)}
        identity = npc.setdefault("identity", {})
        identity["factions"] = memberships(npc) + [{"id": fid, **({"secret": True} if secret else {})}]
        self.json_ops.save_json("npcs.json", npcs)
        learned = [f for f in facts if f["id"] not in knew and knows(cid, f.get("holders"), npcs)]
        return {"faction": fid, "npc": key, "learned": [f["id"] for f in learned],
                "fired": self._learn(cid, learned), "changed": False}

    def _learn(self, cid: str, learned: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Fire `cid`'s on_learn consequences for facts they just learned, oldest first."""
        if not learned:
            return []
        from note_manager import NoteManager
        from rule_effects import _base
        base = _base(self.json_ops)
        if base is None:
            self.notes.append("Not the active campaign: on_learn consequences weren't checked.")
            return []
        notes, fired = NoteManager(base), []
        for f in learned:
            fired += notes._learned(f["id"], f, [cid])
        return fired

    def leave(self, raw_faction, raw_npc) -> dict[str, Any]:
        """An NPC leaves a faction and no longer knows what only it knew. Returns
        {"faction", "npc", "lost": fact ids}."""
        import facts as fact_file
        fid = self.key(raw_faction)
        cid, key = self._npc(raw_npc)
        npcs = self.json_ops.load_json("npcs.json") or {}
        mine = memberships(npcs[key])
        if not any(m["id"] == fid for m in mine):
            raise FactionError(f"{key} is no member of {load(self.json_ops)[fid]['name']}.")
        facts = fact_file.load(self.json_ops)
        knew = [f["id"] for f in facts if knows(cid, f.get("holders"), npcs)]
        npcs[key]["identity"]["factions"] = [m for m in mine if m["id"] != fid]
        if not npcs[key]["identity"]["factions"]:
            del npcs[key]["identity"]["factions"]
        self.json_ops.save_json("npcs.json", npcs)
        by_id = {f["id"]: f for f in facts}
        lost = [i for i in knew if not knows(cid, by_id[i].get("holders"), npcs)]
        return {"faction": fid, "npc": key, "lost": lost}

    def set_presence(self, raw_place, given: list[str], remove=()) -> tuple[str, dict[str, int]]:
        """Presence at a site: "<faction>=N" each (0–5), `remove` forgets one. Returns
        (place key, presence). A location in a site shows its site's, and a change for it
        is refused; without a change nothing is written."""
        import sites
        cid, error = self._ids().resolve_as(raw_place, ("location",))
        if error:
            raise FactionError(error)
        place = cid.partition(":")[2]
        here = presence(self.json_ops, place)
        if not given and not remove:
            return place, here
        if sites.in_site(place):
            site = sites.site_of(place)
            raise FactionError(f"{place} is part of {site}, and a faction's presence is the whole "
                               f"site's: bash tools/gm-location.sh presence \"{site}\" <faction>=N, "
                               f"if it changed there.")
        for raw in given:
            name, sep, number = str(raw).rpartition("=")
            if not sep or not number.strip().lstrip("-").isdigit():
                raise FactionError(f"Presence is <faction>=N, N from {PRESENCE[0]} to "
                                   f"{PRESENCE[1]} (\"kin=4\"); got '{raw}'.")
            n = int(number)
            if not PRESENCE[0] <= n <= PRESENCE[1]:
                raise FactionError(f"Presence goes from {PRESENCE[0]} (not there) to "
                                   f"{PRESENCE[1]} (they run it), not {n}.")
            here[self.key(name)] = n
        for raw in remove:
            fid = self.key(raw)
            if fid not in here:
                raise FactionError(f"{place} has no presence of faction:{fid} written.")
            del here[fid]
        places = self.json_ops.load_json("locations.json") or {}
        if here:
            places[place]["presence"] = dict(sorted(here.items(), key=lambda x: -x[1]))
        else:
            places[place].pop("presence", None)
        self.json_ops.save_json("locations.json", places)
        return place, presence(self.json_ops, place)

    # ---------- showing ----------

    def line(self, fid: str, row: dict[str, Any]) -> str:
        kind = f", {row['kind']}" if row.get("kind") else ""
        return f"faction:{fid} — {row.get('name', fid)}{kind}: {row.get('description', '')}".rstrip(": ")

    def show(self, raw) -> str:
        """The faction in full, its world-rule values, and the facts it knows (by id)."""
        fid = self.key(raw)
        row = known(self.json_ops)[fid]
        return "\n".join([f"{row['name']} (faction:{fid})", *_record_lines(row, self.json_ops),
                          *self._member_lines(fid), *self._presence_lines(fid),
                          *self._plot_lines(f"faction:{fid}"), *self._job_lines(fid),
                          *self._world_lines(f"faction:{fid}")])

    def _job_lines(self, fid: str) -> list[str]:
        from faction_jobs import job_lines
        return job_lines(self.json_ops, fid)

    def _presence_lines(self, fid: str) -> list[str]:
        found = presence_of(self.json_ops, fid)
        return [f"  Presence: {', '.join(f'{k} {n}' for k, n in found)}"] if found else []

    def _plot_lines(self, cid: str) -> list[str]:
        plots = self.json_ops.load_json("plots.json") or {}
        lines = [f"  Plot {k} ({p.get('status', 'open')}), goal: {p.get('goal', '')}"
                 for k, p in plots.items() if isinstance(p, dict) and p.get("owner") == cid]
        involved = [k for k, p in plots.items() if isinstance(p, dict) and p.get("owner") != cid
                    and cid in (p.get("involves") or [])]
        if involved:
            lines.append(f"  In plots: {', '.join(involved)}")
        return lines

    def _member_lines(self, fid: str) -> list[str]:
        from entity_aliases import surname_order
        from entity_manager import is_dead
        npcs = self.json_ops.load_json("npcs.json") or {}
        listed = [key + (" (secret: only its members know)" if secret else "")
                  + (" (dead)" if is_dead(npcs[key]) else "")
                  for key, secret in sorted(members(npcs, fid, living=False),
                                            key=lambda m: surname_order(m[0]))]
        return [f"  Members: {'; '.join(listed)}" if listed else "  Members: none named"]

    def _world_lines(self, cid: str) -> list[str]:
        import faction_rules
        import facts as fact_file
        import regard
        import world_rules
        lines = [f"  {line[0].upper()}{line[1:]}" for line in faction_rules.card_lines(
            self.json_ops, cid.partition(":")[2])] if has_file(self.json_ops) else []
        if rules := world_rules.holder_lines(self.json_ops, cid):
            lines += ["  World rules:", *(f"    {r}" for r in rules)]
        if told := regard.last(self.json_ops, cid.partition(":")[2]).get("line"):
            lines.append(f"  What its people are told of the character: {told}")
        facts = fact_file.load(self.json_ops)
        held = [f["id"] for f in facts if cid in (f.get("holders") or [])]
        about = [f["id"] for f in facts if cid in (f.get("about") or [])]
        lines.append(f"  Knows: {', '.join(held)} (gm-note.sh find --held-by {cid})" if held
                     else "  Knows: nothing recorded")
        if about:
            lines.append(f"  Facts about it: {', '.join(about)} (gm-note.sh find --about {cid})")
        return lines

    def list_lines(self) -> list[str]:
        return [self.line(fid, row) for fid, row in known(self.json_ops).items()]


def _notes(m) -> None:
    for note in m.notes:
        print(f"[NOTE] {note}")


def _cmd_create(m, args):
    fid = m.create(args.name, args.description, args.id, args.kind or "", args.impulses or [], args.values or [],
                   args.alias, args.tags or [], args.leader or "", args.successor or "", args.another, args.power)
    print(f"[SUCCESS] Faction faction:{fid} ({args.name})")
    _notes(m)


def _cmd_set(m, args):
    given = {option: value for option in ("name", *FIELD_OPTIONS) if (value := getattr(args, option)) is not None}
    if not given:
        raise FactionError("Say what changes: --name, " + ", ".join(f"--{option}" for option in FIELD_OPTIONS) + ".")
    for option, value in given.items():
        fid, before = m.set_field(args.faction, option, value if option in LIST_FIELDS else [value])
        was = "; ".join(before) if isinstance(before, list) else before
        print(f"[SUCCESS] faction:{fid} {option} set" + (f" (was: {was})" if was else ""))
    _notes(m)


def _cmd_alias(m, args):
    from world_ids import change_aliases
    if not args.aliases and not args.remove:
        raise FactionError("Give the aliases to add, or --remove <alias>.")
    key, aliases = change_aliases(m.json_ops, "faction", args.faction, args.aliases, args.remove)
    print(f"faction:{key} is also called: {', '.join(aliases) or 'nothing else'}")


def _cmd_asset(m, args):
    if not args.name and not args.remove:
        raise FactionError("Give the asset and what it is, or --remove <name>.")
    for name in args.remove:
        fid, assets = m.asset(args.faction, name, remove=True)
    if args.name:
        fid, assets = m.asset(args.faction, args.name, args.note)
    print(f"faction:{fid} assets: {', '.join(a['name'] for a in assets) or 'none'}")


def _cmd_tie(m, args):
    fid, other, _ = m.tie(args.faction, args.other, args.text)
    print(f"[SUCCESS] How faction:{fid} sees {other} is updated" if args.text.strip()
          else f"[SUCCESS] faction:{fid} has no tie to {other} now")


def _cmd_leave(m, args):
    done = m.leave(args.faction, args.npc)
    print(f"[SUCCESS] npc:{done['npc']} left faction:{done['faction']}")
    if done["lost"]:
        print(f"  No longer knows (only the faction did): {', '.join(done['lost'])}. What they "
              f"take along is told with gm-note.sh tell <id> \"npc:{done['npc']}\".")


def _cmd_show(m, args):
    from cli_output import show_each
    return show_each(args.factions, m.show)


def _cmd_mind(m, args):
    from mind import mind
    print(mind(m.json_ops, f"faction:{m.key(args.faction)}"))


def _cmd_decide(m, args):
    import faction_decisions
    from cli_output import json_input
    name = faction_decisions.decide(m.json_ops, args.faction, json_input(args.decision, "the decision"))
    print(f"[SUCCESS] Decided for {name}")


def _cmd_plan(m, args):
    import faction_plan
    from cli_output import json_input
    name = faction_plan.write(m.json_ops, args.faction, json_input(args.spec, "the plan"))
    print(f"[SUCCESS] The plan of {name} is on record")


def _cmd_regard(m, args):
    import regard
    from cli_output import json_input
    name = regard.write(m.json_ops, args.faction, json_input(args.spec, "how it regards them"))
    print(f"[SUCCESS] How {name} regards the character is on record")


def _cmd_turn(m, args):
    import faction_decisions
    print("\n".join(faction_decisions.play(m.json_ops)))


def _cmd_job(m, args):
    import faction_jobs
    from cli_output import json_input
    if args.what == "write":
        name = faction_jobs.write(m.json_ops, args.faction, json_input(args.spec, "the offer"))
        lines = [f"[SUCCESS] The offer of {name} is written"]
    elif args.what in ("offer", "wanted"):
        lines = getattr(faction_jobs, args.what)(m.json_ops, args.faction)
    else:
        lines = faction_jobs.outcome(m.json_ops, args.faction, args.what)
    print("\n".join(lines))


def _cmd_owed(m, args):
    """What the faction bag has drawn and nobody has played yet, with the commands."""
    import faction_rules
    lines = faction_rules.owed_lines(m.json_ops) + faction_rules.offer_lines(m.json_ops)
    print("\n".join(lines) or "Nothing is owed.")


def _cmd_ask(m, args):
    import faction_jobs
    print("\n".join(faction_jobs.ask(m.json_ops, again=args.again)))


def _cmd_list(m, args):
    lines = m.list_lines()
    print("\n".join(lines) if lines else
          "No factions yet (bash tools/gm-faction.sh create \"<name>\" --description \"…\").")


def _cmd_join(m, args):
    print_join(m.join(args.faction, args.npc, args.secret), args.secret)
    _notes(m)


def print_join(done: dict[str, Any], secret) -> None:
    from consequence_manager import print_fired
    who, fid = f"npc:{done['npc']}", f"faction:{done['faction']}"
    if done["changed"]:
        print(f"[SUCCESS] {who}'s membership of {fid} is "
              + ("secret now: only its members know" if secret else "open now"))
        return
    print(f"[SUCCESS] {who} joined {fid}" + (" (secret: only its members know)" if secret else ""))
    if done["learned"]:
        print(f"  Now knows what the faction knows: {', '.join(done['learned'])}")
    print_fired(done["fired"])


def _check_id(fid: str) -> str:
    import faction_rules
    if fid in (faction_rules.BLANK, faction_rules.JOKER, faction_rules.PEOPLE):
        raise FactionError(f"'{fid}' is a kind of token in the faction bag; give the faction "
                           f"another id with --id.")
    if not ID_RE.match(fid):
        raise FactionError(f"A faction's id is short, lowercase letters, digits and "
                           f"dashes (\"lull\", \"red-hand\"); got '{fid}'. Give one with --id.")
    return fid


def _dead_mark(json_ops, cid: str) -> str:
    from entity_manager import is_dead
    npc = (json_ops.load_json("npcs.json") or {}).get(cid.partition(":")[2]) if json_ops else None
    return " (dead)" if isinstance(npc, dict) and is_dead(npc) else ""


def succession(json_ops, cid: str) -> list[str]:
    """After `cid` died: the factions it led or was to lead, and what to do."""
    out = []
    for fid, row in load(json_ops).items():
        if row.get("leader") == cid:
            heir = row.get("successor", "")
            out.append(f"{cid.partition(':')[2]} led {row.get('name', fid)}: " + (
                f"{heir.partition(':')[2]} takes over (bash tools/gm-faction.sh set {fid} --leader "
                f"\"{heir}\", then set a new successor); its impulses may shift with the new leader."
                if heir else f"it has no successor: who takes over is a plot of its own "
                f"(gm-faction.sh set {fid} --leader <npc>)."))
        elif row.get("successor") == cid:
            out.append(f"{cid.partition(':')[2]} was to lead {row.get('name', fid)}: name another "
                       f"successor (gm-faction.sh set {fid} --successor <npc>).")
    return out


def _record_lines(row: dict[str, Any], json_ops=None) -> list[str]:
    lines = [f"  Also called: {', '.join(row['aliases'])}"] if row.get("aliases") else []
    lines += [f"  {field.capitalize()}: {row[field]}" for field in ("kind", "description")
              if row.get(field)]
    for field in ("impulses", "values"):
        if row.get(field):
            lines += [f"  {field.capitalize()}:", *(f"    - {item}" for item in row[field])]
    lines += [f"  {field.capitalize()}: {row[field].partition(':')[2]}{_dead_mark(json_ops, row[field])}"
              for field in PEOPLE_FIELDS if row.get(field)]
    lines += [f"  Asset: {a['name']}: {a['note']}" for a in row.get("assets") or []]
    if row.get("tags"):
        lines.append(f"  Tags: {', '.join(row['tags'])}")
    return lines


def _lines(given) -> list[str]:
    return [" ".join(str(i).split()) for i in given if str(i).strip()]


def _tags(given) -> list[str]:
    return list(dict.fromkeys(" ".join(str(t).lower().split()) for t in given if str(t).strip()))


# ---------- the command line ----------

JOB_HELP = """gm-faction.sh job "<faction>" write <<'EOF'
{
  "action": "<a complex action>", "power": "...", and what it needs (gm-faction.sh decide --help),
  "asks": "<what the character is told they want done>", "pays": "<what they get for it>",
  "by": "<who brings it, and how>", "due_in": "2d", "hides": "<what they aren't told>",
  "success": {"happens": "...", "noticed": [...]}, "failure": {"happens": "...", "noticed": [...]}
}
EOF
"success" and "failure" are for the case that the faction does it itself, as in a turn of its own;
"hides" is left out when nothing is kept back."""

PLAN_HELP = """gm-faction.sh plan "<faction>" <<'EOF'
{
  "name": "<one to four words>", "goal": "<what it is after, a line>",
  "plan": "<how it means to get there; only the faction knows it>", "steps": <2 to 6>,
  "signs": [{"after": <steps done by then>, "fact": "<what others hear>", "truth": "partial|wrong",
             "holders": "street|public|faction:<name>|npc:<name>"}],
  "then": "<what has changed for everyone once it has worked>"
}
EOF
"truth" is left out when what they hear is so; "holders" left out is the street. Each complex
action that succeeds for the plan is one step."""

REGARD_HELP = """gm-faction.sh regard "<faction>" <<'EOF'
{
  "by": <how much the number changes, 0 if it doesn't>,
  "line": "<what its people are told of them now; left out if that stays as it was>",
  "toward": <where the number comes back to by itself, if that changes>,
  "deed": {"triggers": [{"type": "on_location|on_npc|on_time", "match": "<place|npc|time of day>"}],
           "shows": "<what the character comes upon>",
           "happens": "<who was sent, or what was arranged, and what for>",
           "noticed": [{"fact": "<what others see or hear of it>", "truth": "partial|wrong",
                        "holders": "street|public|faction:<name>|npc:<name>"}]}
}
EOF
"deed" is for an enemy or a friend, from -3 or +3 on: what the faction does about them unasked,
one at a time. It says what it sets out to do, never how it ends."""

DECIDE_HELP = """gm-faction.sh decide "<faction>" <<'EOF'
{
  "action": "<action>", "power": "Military|Economic|Political|Covert",
  "rival": "<faction>", "at": "<place>", "asset": "<name>", "who": "<npc>", "plot": "<plot>",
  "success": {"happens": "<what really happens>",
              "noticed": [{"fact": "<what someone sees or hears>", "truth": "partial|wrong",
                           "holders": "street|public|faction:<name>|npc:<name>"}]},
  "failure": {"happens": "<what really happens>", "noticed": []}
}
EOF
"truth" is left out when what they notice is so; "holders" left out is the street.
For several turns a list, one decision for each, in their order: [{...}, {...}].
Simple actions (numbers only; "success" with "noticed" where there is something to see):
  build: more of a power
  reinforce: more presence at a place ("at")
  push: less presence for a rival there ("rival", "at")
Complex actions (they cost 2 of the power used, 3 when they fail; "success" and "failure",
each with "happens"; "at" where it happens, if that is a place on record):
  strike: a rival's presence at a place, by force ("rival", "at")
  seize: a rival's asset, or a place ("rival", "asset" or "at")
  take: kidnap, arrest or blackmail someone ("who")
  spy: learn a fact the rival holds ("rival")
  expose: make a fact about the rival known ("rival")
  deal: a pact, a truce, a bribe ("rival")
A complex action that succeeds moves the plan clock of the faction's plot: its one open plot, or
"plot"; none with "plot": "none"."""


# The options that write a faction's fields, the same for a new one and for a change.
FIELD_OPTIONS = {"description": ("text", "what it is, a sentence or two"), "kind": ("text", "gang, syndicate, megacorp, ..."),
                 "impulses": ("text", "what drives it"), "values": ("text", "what it stands for, or never does"),
                 "tags": ("word", "corp, gang, police, ..."), "leader": ("npc", "who runs it"),
                 "successor": ("npc", "who takes over after them")}


def _strength(given) -> dict[str, int]:
    """{power: value} of a new faction, from "<power>=N" each."""
    from faction_rules import POWERS
    out = {}
    for raw in given or ():
        name, _, number = str(raw).rpartition("=")
        which = next((p for p in POWERS if p.lower() == name.strip().lower()), None)
        if not which or not number.strip().isdigit() or int(number) > 10:
            raise FactionError(f"--power is one or more of {', '.join(POWERS)}, each with a number from 0 to 10 "
                               f"(--power Military=6 Economic=4); got '{raw}'.")
        out[which] = int(number)
    return out


def _add_fields(p, new: bool) -> None:
    for option, (metavar, what) in FIELD_OPTIONS.items():
        if option in LIST_FIELDS:
            p.add_argument(f"--{option}", action="append", metavar=metavar, help=what)
        else:
            p.add_argument(f"--{option}", metavar=metavar, required=new and option == "description", help=what)


def _manager() -> "FactionManager":
    from campaign_manager import active_files
    return FactionManager(active_files())


def build_parser():
    from cli_output import JSON_AFTER, Parser
    parser = Parser(
        "gm-faction.sh", "factions: groups with a goal, impulses and values.", manager=_manager,
        notes="A faction is named by its id, its name or an alias. Its goal is a plot it owns, its "
              "secrets are facts it holds (gm-note.sh ... --holders faction:<id>), its power and "
              "relations are rules (gm-rule.sh), its presence at a place is the place's "
              "(gm-location.sh presence).")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("create", run=_cmd_create, help="a new faction")
    p.add_argument("name", help="its name")
    p.add_argument("--id", default="", help='its short id, which never changes ("lull"); without it, made '
                                            "from the name")
    _add_fields(p, new=True)
    p.add_argument("--power", action="append", metavar="power=N", default=[],
                   help="how strong it is, 0 to 10: Military=6 Economic=4 Political=4 Covert=2 (3 if left out); later gm-rule.sh")
    p.add_argument("--alias", action="append", metavar="name", default=[], help="a shorter name")
    p.add_argument("--another", action="store_true", help="another faction, though the name is close")
    p = sub.add_parser("set", run=_cmd_set, help="replace fields of a faction",
                       description="Replace fields of a faction. Of impulses, values and tags the whole list: "
                                   "--impulses \"never pay twice\" \"keep the harbour\". \"\" clears one.")
    p.add_argument("faction", help="which")
    p.add_argument("--name", metavar="text", help="another name; its id stays")
    _add_fields(p, new=False)
    p = sub.add_parser("alias", run=_cmd_alias, help="shorter names")
    p.add_argument("faction", help="which")
    p.add_argument("aliases", nargs="*", metavar="name", help="each to add")
    p.add_argument("--remove", action="append", metavar="name", default=[], help="one to take off")
    p = sub.add_parser("asset", run=_cmd_asset, help="something of its own with a name: a ship, a patent, a safe house")
    p.add_argument("faction", help="whose")
    p.add_argument("name", nargs="?", help="what it is called")
    p.add_argument("note", nargs="?", default="", help="what it is, one sentence")
    p.add_argument("--remove", action="append", metavar="name", default=[], help="one that is gone")
    p = sub.add_parser("tie", run=_cmd_tie, help="how one faction sees another, in a line",
                       description="How one faction sees another, in a line: a history between them. The "
                                   "number of it is the Relation (gm-rule.sh).")
    p.add_argument("faction", help="who sees")
    p.add_argument("other", help="whom")
    p.add_argument("text", nargs="?", default="", help="how; without it the tie is removed")
    p = sub.add_parser("join", run=_cmd_join, help="an NPC becomes a member, and knows what the faction knows")
    p.add_argument("faction", help="which")
    p.add_argument("npc", help="who")
    flag = p.add_mutually_exclusive_group()
    flag.add_argument("--secret", dest="secret", action="store_const", const=True,
                      help="only its members know it; for a member already: from now on")
    flag.add_argument("--open", dest="secret", action="store_const", const=False,
                      help="for a member already: no longer secret")
    p = sub.add_parser("leave", run=_cmd_leave, help="an NPC leaves, and no longer knows what only the faction knew")
    p.add_argument("faction", help="which")
    p.add_argument("npc", help="who")
    p = sub.add_parser("show", run=_cmd_show, help="a faction in full: its rule values, members, presence, facts")
    p.add_argument("factions", nargs="+", metavar="faction", help="which")
    sub.add_parser("list", run=_cmd_list, help="every faction, one line each")
    sub.add_parser("turn", run=_cmd_turn, help="play what the factions have decided: their turns, how they regard the character",
                   description="Play what the agents of the factions have decided. How they regard the character now "
                               "takes effect; and every turn that is owed is played in the order they were drawn: the "
                               "script rolls it, records it, and says what others notice of it.")
    p = sub.add_parser("mind", run=_cmd_mind, help="the world as a faction knows it, for the one who decides for it",
                       description="The world as a faction knows it: what it is after and how far along it is, "
                                   "its strength, who is where, and all it knows. Read by the agent who decides "
                                   "for it, never by you.")
    p.add_argument("faction", help="which")
    p = sub.add_parser("decide", run=_cmd_decide, help="what a faction does in the turns it owes, from the one who decides for it",
                       description="What a faction does in the turn it owes, and beforehand what comes of it; for "
                                   "several turns a list, in their order. Written by the agent who decides for "
                                   "it; played with turn.", notes=DECIDE_HELP)
    p.add_argument("faction", help="which")
    p.add_argument("decision", nargs="?", metavar="JSON", default="-", help=JSON_AFTER)
    p = sub.add_parser("plan", run=_cmd_plan, help="a faction's plan, when it has none, from the one who decides for it",
                       description="A faction's plan: the first one, or a new one once the last has succeeded or "
                                   "failed. Written by the agent who decides for it, or by you when a book or the "
                                   "player says what it is: the script makes the plot, its clock, the signs on the "
                                   "way and what comes of it; how the faction means to get there is sealed.",
                       notes=PLAN_HELP)
    p.add_argument("faction", help="which")
    p.add_argument("spec", nargs="?", metavar="JSON", default="-", help=JSON_AFTER)
    p = sub.add_parser("regard", run=_cmd_regard, help="how a faction regards the character, from the one who decides for it",
                       description="How a faction regards the player's character (its Standing), judged by what it "
                                   "knows of them, what its people are told, and from -3 or +3 on what it does about "
                                   "them. Written by the agent who decides for it; takes effect with turn.",
                       notes=REGARD_HELP)
    p.add_argument("faction", help="which")
    p.add_argument("spec", nargs="?", metavar="JSON", default="-", help=JSON_AFTER)
    p = sub.add_parser("job", run=_cmd_job, help="a faction's job for the character: the offer, and how it ended",
                       description="A faction's job for the character. The agent who decides for the faction writes "
                                   "the offer (write); you make it when a moment fits (offer), and its deadline "
                                   "runs from then. Then how it ended: done, failed or refused. When the character "
                                   "asks a faction for work: wanted.", notes=JOB_HELP)
    p.add_argument("faction", help="whose job")
    p.add_argument("what", choices=("offer", "done", "failed", "refused", "wanted", "write"),
                   help="make the offer, say how the job ended, or have one written")
    p.add_argument("spec", nargs="?", metavar="JSON", default="-", help="write: " + JSON_AFTER)
    p = sub.add_parser("ask", run=_cmd_ask, help="one of the character's people, drawn at random, wants something: what to ask their actor")
    p.add_argument("--again", action="store_true", help="draw someone else, once: the first can't fit")
    sub.add_parser("owed", run=_cmd_owed, help="what the bag has drawn and nobody has played yet, with the commands")
    return parser
