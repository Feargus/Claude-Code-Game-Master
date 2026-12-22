#!/usr/bin/env python3
"""The opening: a new campaign's first scene, set up in one go.

One JSON object, applied all-or-nothing through the same functions play uses, so
everything it makes is an ordinary record afterwards: places, NPCs, the scene
list, a plot, facts, clocks, consequences. Nothing is kept as a separate "pack"
that could go stale. Run it once,
after the character exists and the player has said where and when to start.

  {"time": "2187-10-25 19:00",                       optional: the start, as gm-time.sh set
   "place": {"name": "Lanternside", "position": "Level 40 of the Spine",
             "description": "...", "aliases": ["..."]},
   "exits": [{"name": "The Lantern noodle stall", "position": "...",
              "description": "...", "path": "visible from here",
              "aliases": ["the Lantern"]}],
   "npcs": [{"name": "Auntie Ro", "who": "...", "attitude": "friendly",
             "aliases": ["Ro"], "location": ["The Lantern noodle stall"],
             "present": true, "physique": "...", "big_five": "O0 C2 E1 A1 N-1",
             "voice": "..."}],
   "plot": {"name": "The Writ", "kind": "main",
            "hook": "Dekker's crew walks into the market with a writ ...",
            "owner": "Dekker", "goal": "clear the market by the end of the week",
            "involves": ["Dekker", "Seraphine Halcyon-Vey", "The Chrome"]},
   "developments": [...]}

- A place or NPC that already exists (an import made it) is given by its name
  alone and used as it is; a place with no description yet needs one given. A new place, exits included, needs a `description`
  (what it is like, a sentence or two: on disk before it is narrated) and a
  `position` (an exit's defaults to "next to <the place>"). A new place needs a way to
  the world made before it: once any place is on record, one of its exits is such a
  place, with the `path` there. An exit inside the
  place (a room upstairs, its back alley) is a location in its site:
  "<the place>#<the room>", with no path, since every location in a site
  reaches every other. A new NPC needs
  `who`, and `aliases` when the name has several words (`[]` if there is no
  shorter name: check_short_names), and is usually found in the place unless `location` or
  `"nowhere": true` says otherwise. NPCs are in the
  scene unless `"present": false`. Any sheet text field can be given too
  (sheet.TEXT_FIELDS: physique, style, presence, big_five, voice, tells, want,
  fears, ...). `attitude`, their attitude towards the player as one or more adjectives
  ("wary", "fond, exasperated"; leave it out if they have none), becomes a fact
  they hold. `character_knows`: what the character knows of them, a sentence
  ("Rook has known Mother Sable since he was nineteen: she runs the Velvet
  Concern"), becomes a fact only the character holds, so it is on their card;
  leave it out for someone the character has never heard of. A new NPC or place
  whose name is close to an existing one is refused unless the entry has
  `"another": true`.
- The plot is required: every campaign starts with at least one. Its `name` is a
  short key (plot_manager.check_key); its `hook`, the problem that won't wait, is
  where it stands at the start; its `goal` is what it is after (the owner's aim,
  or what solving its problem means); `owner` says whose goal it is, if
  anyone's; `kind` is one of schemas.PLOT_KINDS (default main). `involves` names
  people and places that exist already, sketches included (/new-game step 2c);
  those still sketches are the horizon: named, and not built until play walks
  there. An existing plot can be given by name ("plot": "<name>", plus "hook").
- `developments`: the premise, the secrets, the antagonist's clock and any
  consequences, in the form /gm world takes (world_tick.py): each a fact with its
  holders, whoever did it or saw it ("Nausicaa hid the chip": Nausicaa; none
  given: nobody, for what nobody knows yet), optionally a consequence and a clock.
  Each belongs to the opening's plot unless it names another ("plot").
"""

import contextlib
import io
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from entity_manager import EntityManager
from sheet import TEXT_FIELDS
from sheet import name as sheet_name


class OpeningError(ValueError):
    """The opening can't be set up. Nothing of it was kept."""


def _as_list(value) -> list[Any]:
    if value is None:
        return []
    return [value] if isinstance(value, (str, dict)) else list(value)


def _entry(raw) -> dict[str, Any]:
    """A place or NPC given as a bare name or as an object."""
    return raw if isinstance(raw, dict) else {"name": raw}


class Opening:
    def __init__(self, world_state_dir: str = None):
        self.wsd = world_state_dir
        base = EntityManager(world_state_dir)
        if base.campaign_dir is None:
            raise OpeningError("No active campaign.")
        self.campaign_dir = Path(base.campaign_dir)
        self.json_ops = base.json_ops

    # ---------- checks before anything is written ----------

    @staticmethod
    def check(spec: Any) -> None:
        if not isinstance(spec, dict):
            raise OpeningError("The opening is a JSON object (see opening.py).")
        unknown = set(spec) - {"time", "place", "exits", "npcs", "plot", "hook", "developments"}
        if unknown:
            raise OpeningError(f"Unknown field(s): {', '.join(sorted(unknown))}.")
        if not str(_entry(spec.get("place") or {}).get("name") or "").strip():
            raise OpeningError('The opening needs a "place": where the first scene is.')
        for key in ("exits", "npcs"):
            for raw in _as_list(spec.get(key)):
                if not str(_entry(raw).get("name") or "").strip():
                    raise OpeningError(f'Every entry in "{key}" needs a "name".')
        plot = spec.get("plot")
        if isinstance(plot, str):
            name, hook = plot, spec.get("hook")
        elif isinstance(plot, dict):
            name, hook = plot.get("name"), plot.get("hook")
            if spec.get("hook"):
                raise OpeningError('Give the hook inside "plot" (or "plot" as a name plus "hook").')
        else:
            raise OpeningError('The opening needs a "plot": every campaign starts with at '
                               'least one, and the hook is its first beat.')
        if not str(name or "").strip():
            raise OpeningError('The plot needs a "name".')
        if not str(hook or "").strip():
            raise OpeningError('The plot needs a "hook": the problem that won\'t wait.')
        if isinstance(plot, dict) and not str(plot.get("goal") or "").strip():
            raise OpeningError('The plot needs a "goal": what it is after, in a line (the '
                               'owner\'s aim, or what solving its problem means).')
        if not isinstance(spec.get("developments") or [], list):
            raise OpeningError('"developments" is a list, as /gm world takes it.')

    def refuse_if_started(self) -> None:
        overview = self.json_ops.load_json("campaign-overview.json") or {}
        if overview.get("opened"):
            raise OpeningError(f"This campaign's opening was set up already ({overview['opened']}).")
        if not sheet_name(self.json_ops.load_json("character.json") or {}):
            raise OpeningError("Create the character first (/create-character): the "
                               "opening is built for them.")

    def check_short_names(self, spec: dict[str, Any]) -> None:
        """A new NPC whose name has several words needs "aliases", as the player
        does (world_ids.needs_short_name): all of them named at once, before
        anything is written. `[]` says there is none."""
        from world_ids import needs_short_name, short_name_example
        missing = []
        for raw in _as_list(spec.get("npcs")):
            entry = _entry(raw)
            name = str(entry["name"]).strip()
            if entry.get("aliases") is None and needs_short_name(name) \
                    and not self._resolve(name, "npc"):
                missing.append(name)
        if missing:
            raise OpeningError(
                f"A new NPC whose name has several words needs \"aliases\", the shorter "
                f"names the story will use (e.g. \"aliases\": "
                f"[\"{short_name_example(missing[0])}\"]), since facts, triggers and rolls "
                f"find people only by a name they know; none given for {', '.join(missing)}. "
                f"Never a family name others share. If there is none: []. Nothing was written.")

    # ---------- all or nothing ----------

    def _snapshot(self) -> dict[str, bytes]:
        return {p.name: p.read_bytes() for p in self.campaign_dir.iterdir() if p.is_file()}

    def _restore(self, snapshot: dict[str, bytes]) -> None:
        for p in self.campaign_dir.iterdir():
            if p.is_file() and p.name not in snapshot:
                p.unlink()
        for name, data in snapshot.items():
            (self.campaign_dir / name).write_bytes(data)

    def apply(self, spec: dict[str, Any]) -> dict[str, Any]:
        """Set up the opening. Returns what it made (see `summary`). Raises
        OpeningError and keeps nothing if any part is malformed or refused:
        every campaign file goes back to what it was."""
        self.check(spec)
        self.refuse_if_started()
        self.check_short_names(spec)
        snapshot = self._snapshot()
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                result = self._apply(spec)
        except Exception as error:
            self._restore(snapshot)
            said = [ln.strip() for ln in (out.getvalue() + err.getvalue()).splitlines()
                    if "[ERROR]" in ln]
            detail = f" ({'; '.join(said)})" if said else ""
            if isinstance(error, ValueError):
                # The refusals give the command line's flag; here it is the entry's key.
                text = f"{str(error).rstrip('.')}{detail}".replace(
                    "add --another", 'add "another": true to its entry')
                raise OpeningError(f"{text}. Nothing of the opening was kept.") from error
            raise
        from note_manager import NOBODY_KNOWS
        result["notes"] = [ln.strip() for ln in out.getvalue().splitlines()
                           if "[NOTE]" in ln or NOBODY_KNOWS in ln
                           or (" alias " in ln and "bash tools/" in ln)]
        result["notes"] += self._unset_relations()
        return result

    def _unset_relations(self) -> list[str]:
        """Once, as play begins: tied factions whose Relation was never written."""
        import faction_rules
        import factions
        names = factions.known(self.json_ops)
        return [f"[NOTE] Tied but no Relation set: {names.get(a, {}).get('name', a)} and "
                f"{names.get(b, {}).get('name', b)} (bash tools/gm-rule.sh set \"Relation\" "
                f"\"{a}+{b}\" N, −5 war … +5 allies)"
                for a, b in faction_rules.ties_without_relation(self.json_ops)]

    # ---------- the parts, in order ----------

    def _resolve(self, name: str, kind: str) -> str:
        """The key of an existing NPC or place, or ''."""
        from world_ids import WorldIds
        cid, _ = WorldIds(self.json_ops).resolve_as(name, (kind,))
        return cid.partition(":")[2]

    def _place(self, raw, near: str = None, exits=()) -> tuple[str, bool]:
        """(key, created) for a place: an existing one, or a new one made with
        gm-location.sh add's function, with its `exits` to places on record."""
        from location_manager import LocationManager
        entry = _entry(raw)
        name = str(entry["name"]).strip()
        key = self._resolve(name, "location")
        description = str(entry.get("description") or "").strip()
        if key:
            stored = (self.json_ops.load_json("locations.json") or {}).get(key) or {}
            if not str(stored.get("description") or "").strip():
                if not description:
                    raise OpeningError(f"'{key}' has no description yet: give one, "
                                       f"{{\"name\": \"{key}\", \"description\": \"...\"}}.")
                LocationManager(self.wsd).set_description(key, description)
            return key, False
        position = entry.get("position") or (f"next to {near}" if near else "")
        if not position:
            raise OpeningError(f"The new place '{name}' needs a \"position\": where it is.")
        if not description:
            raise OpeningError(f"The new place '{name}' needs a \"description\": what it is "
                               f"like, a sentence or two.")
        locations = LocationManager(self.wsd)
        if not locations.add_location(name, position, description,
                                      aliases=_as_list(entry.get("aliases")),
                                      another=bool(entry.get("another")), exits=exits):
            raise OpeningError(f"The place '{name}' was refused")
        return name, True

    def _ways_out(self, spec: dict[str, Any]) -> list[tuple[str, str]]:
        """[(place on record, path)] among the opening's exits. A new opening place needs
        one as soon as there is a place on record: the map is one piece (ways.py)."""
        import sites
        name = str(_entry(spec["place"])["name"]).strip()
        found = [(key, _entry(raw).get("path") or "visible from here")
                 for raw in _as_list(spec.get("exits"))
                 if (key := self._resolve(str(_entry(raw)["name"]).strip(), "location"))]
        if not found and not self._resolve(name, "location") and not sites.in_site(name) \
                and self.json_ops.load_json("locations.json"):
            raise OpeningError(f"The new place '{name}' has no way to a place on record: name the "
                               f"nearest one among its \"exits\", with the \"path\" there (bash "
                               f"tools/gm-location.sh list shows them).")
        return found

    def _connect(self, a: str, b: str, path: str) -> None:
        from location_manager import LocationManager
        locations = self.json_ops.load_json("locations.json") or {}
        if any(c.get("to") == b for c in locations.get(a, {}).get("connections", [])):
            return
        if not LocationManager(self.wsd).connect_locations(a, b, path):
            raise OpeningError(f"Could not connect {a} and {b}")

    def _npc(self, raw, place: str) -> str:
        """The key of an NPC: an existing one, or a new one made with
        gm-npc.sh create's function."""
        from npc_manager import NPCManager
        entry = _entry(raw)
        name = str(entry["name"]).strip()
        key = self._resolve(name, "npc")
        if key:
            return key
        if not str(entry.get("who") or "").strip():
            raise OpeningError(f"The new NPC '{name}' needs \"who\": who they are.")
        nowhere = bool(entry.get("nowhere"))
        usual = _as_list(entry.get("location")) or ([] if nowhere else [place])
        fields = {flag: str(entry[key]) for flag in TEXT_FIELDS
                  for key in (flag, flag.replace("-", "_")) if entry.get(key)}
        if not NPCManager(self.wsd).create_npc(
                name, entry["who"], entry.get("attitude"), locations=usual,
                nowhere=nowhere, aliases=_as_list(entry.get("aliases")), fields=fields,
                another=bool(entry.get("another"))):
            raise OpeningError(f"The NPC '{name}' was refused")
        return name

    def _people(self, spec: dict[str, Any], place: str):
        """(who is in the scene, [(NPC, what the character knows of them)]), each
        NPC made or found."""
        present, known = [], []
        for raw in _as_list(spec.get("npcs")):
            key = self._npc(raw, place)
            if _entry(raw).get("present", True) and key not in present:
                present.append(key)
            if str(_entry(raw).get("character_knows") or "").strip():
                known.append((key, str(_entry(raw)["character_knows"]).strip()))
        return present, known

    def _character_knows(self, known: list[tuple[str, str]]) -> list[str]:
        """What the character knows of each person ("character_knows"): a fact only
        the character holds, about them, true nowhere in particular, recorded once
        everyone exists so the names in it link. Their card shows it."""
        from note_manager import NoteManager
        notes = NoteManager(self.wsd or "world-state")
        ids = []
        for key, text in known:
            fid = notes.add_fact(text, check=False, about=[f"npc:{key}"], holders=["player"],
                                 nowhere=True, first_line=False)
            if not fid:
                raise OpeningError(f"What the character knows of {key} could not be recorded")
            ids.append(fid)
        return ids

    def _plot(self, spec: dict[str, Any]) -> tuple[str, str]:
        """(plot key, hook): the opening's plot, made or found; the hook is where it
        stands at the start."""
        from plot_manager import PlotError, PlotManager
        plots = PlotManager(self.wsd)
        plot = spec["plot"]
        try:
            if isinstance(plot, str):
                key, hook = plots.key(plot), str(spec["hook"]).strip()
                plots.set_stands(key, hook)
                return key, hook
            hook = str(plot["hook"]).strip()
            key = plots.add(plot["name"], plot["goal"], owner=plot.get("owner") or "",
                            kind=plot.get("kind") or "main",
                            involves=_as_list(plot.get("involves")), stands=hook,
                            another=bool(plot.get("another")))
        except PlotError as error:
            raise OpeningError(str(error)) from error
        return key, hook

    def horizon(self, plot_key: str) -> list[str]:
        """The plot's people and places that are still sketches: a person with no
        look or personality, a place with no description."""
        plot = (self.json_ops.load_json("plots.json") or {}).get(plot_key) or {}
        npcs = self.json_ops.load_json("npcs.json") or {}
        places = self.json_ops.load_json("locations.json") or {}
        out = []
        for cid in plot.get("involves") or []:
            kind, _, key = cid.partition(":")
            if kind == "npc" and not (npcs.get(key, {}).get("look") or npcs.get(key, {}).get("personality")) or kind == "location" and not str(places.get(key, {}).get("description") or "").strip():
                out.append(key)
        return out

    def _apply(self, spec: dict[str, Any]) -> dict[str, Any]:
        from scene_manager import SceneManager
        from session_manager import SessionManager
        from time_manager import TimeManager, describe, parse_time
        from world_tick import WorldTick

        if spec.get("time"):
            TimeManager(self.wsd).set_time(parse_time(spec["time"]))

        place, _ = self._place(spec["place"], exits=self._ways_out(spec))
        exits = []
        import sites
        for raw in _as_list(spec.get("exits")):
            path = _entry(raw).get("path") or "visible from here"
            room = sites.same_site(place, str(_entry(raw)["name"]))   # needs no path
            key, _ = self._place(raw, near=place, exits=() if room else [(place, path)])
            if not room:
                self._connect(place, key, path)
            exits.append(key)
        SessionManager(self.wsd).move_party(place)

        present, known = self._people(spec, place)
        if present:
            SceneManager(self.wsd).enter(present)
        known_facts = self._character_knows(known)

        plot, hook = self._plot(spec)
        developments = [dict(d) for d in spec.get("developments") or [] if isinstance(d, dict)]
        if len(developments) != len(spec.get("developments") or []):
            raise OpeningError("Every development is a JSON object")
        for d in developments:                # they belong to the opening's plot
            if not d.get("plot"):
                d["plot"] = plot
        try:
            applied, written = WorldTick(self.wsd).record(developments)
        except ValueError as error:
            raise OpeningError(str(error)) from error

        overview = self.json_ops.load_json("campaign-overview.json") or {}
        overview["opened"] = overview.get("game_time") or self.json_ops.get_timestamp()
        self.json_ops.save_json("campaign-overview.json", overview)

        now = TimeManager(self.wsd).get_game_time()
        return {"time": describe(now) if now else "", "place": place, "exits": exits,
                "present": present, "plot": plot, "hook": hook,
                "horizon": self.horizon(plot), "facts": known_facts + written["facts"],
                "clocks": written["clocks"], "consequences": written["consequences"]}


def summary(result: dict[str, Any]) -> str:
    lines = ["[SUCCESS] The opening is set up. Narrate the first scene from this:"]
    if result["time"]:
        lines.append(f"  Time: {result['time']}")
    lines.append(f"  Place: {result['place']}"
                 + (f"; exits: {', '.join(result['exits'])}" if result["exits"] else ""))
    lines.append(f"  Here: {', '.join(result['present']) or 'nobody but the character'}")
    lines.append(f"  Plot: {result['plot']}")
    lines.append(f"  Hook: {result['hook']}")
    if result["horizon"]:
        lines.append(f"  On the horizon (named, not built until play walks there): "
                     f"{', '.join(result['horizon'])}")
    made = [f"facts {', '.join(result['facts'])}" if result["facts"] else "",
            f"clocks: {', '.join(result['clocks'])}" if result["clocks"] else "",
            f"consequences {', '.join(result['consequences'])}" if result["consequences"] else ""]
    if any(made):
        lines.append(f"  Recorded: {'; '.join(m for m in made if m)}")
    lines += result.get("notes") or []
    return "\n".join(lines)


def main() -> int:
    """opening.py '<json>' (see the module docstring)."""
    from cli_output import emit_error
    args = sys.argv[1:]
    if len(args) > 1:
        print("Usage: gm-session.sh opening <<'EOF' (the JSON) EOF   (the fields: lib/opening.py)",
              file=sys.stderr)
        return 1
    from cli_output import json_input
    try:
        spec = json_input(args[0] if args else None, "the opening")
    except ValueError as error:
        return emit_error(str(error))
    try:
        result = Opening().apply(spec)
    except OpeningError as error:
        return emit_error(str(error))
    print(summary(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
