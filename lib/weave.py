"""Where the plots cross. Each plot is made by somebody who knows their own side of it: a faction,
a person, the GM. How a faction means to get there is sealed even from the GM, so nobody would
see where two of them touch. The agent `plot-weaver` does (.claude/agents/plot-weaver.md): it
alone reads all of them, the hidden parts too (`view`, gm-plot.sh threads). It writes what
happens where two of them cross, and tells nobody:

    bash tools/gm-plot.sh weave <<'EOF'
    {"crossings": [
       {"between": ["Ferry Rights", "The Green Ledger"],
        "triggers": [{"type": "on_location", "match": "Cooper's Bend"}],
        "shows": "The notice at the landing is written on the back of a page of green ledger paper.",
        "happens": "A clerk of the Tallow Court took the last pages of the green ledger for it.",
        "holders": ["Tomas Reik"],
        "noticed": [{"fact": "The notices are on good green paper.", "holders": "street"}]}],
     "drop": ["c31"]}
    EOF

A crossing is a consequence that belongs to both plots. It waits for whatever a consequence can
wait for, and is sealed until it fires (consequence_manager.shown). Then the script records what
is behind it (a sealed fact of those who know it), what there is to see, and what others noticed.
What they do about it, the factions and the people decide for themselves, through their own agents.

The agent is asked before the story begins (begin.py), and when a session ends, if the plots have moved
since the last time (`wanted`).
It also keeps up what it wrote: what no longer fits it drops.

For a new plot of the character's (the skill gm-plots) it has ideas, from what goes on and nobody looks at, and
new ones. It tells the GM with each what it grows from, by id, and how it could reach the character.
"""

import contextlib
import io
from typing import Any

import facts as fact_file
from cast import Cast, keeps
from consequence_manager import ConsequenceManager, sentence, when_words

MESSAGE = "Weave the plots."
AT_ONCE, WAITING = 2, 4         # crossings at most: new ones at once, and waiting in all
FACTS = 12                      # how many of a plot's facts are read: the newest
PATH = 8                        # how many of the character's places and people
HARDLY = 3                      # so few facts shared since the story began: hardly met
FIELDS = ("between", "triggers", "shows", "happens", "holders", "noticed")
THERE = ("on_location", "on_npc")            # the character is there when these fire


class WeaveError(ValueError):
    """Crossings that can't be taken. The message says what to put right."""


# ---------- when it is asked for ----------

def _state(json_ops) -> dict[str, str]:
    """Every plot with how far it is, by its clocks and by the GM's note on where it stands: by this
    one tells whether they have moved."""
    clocks, state = (json_ops.load_json("threat-clocks.json") or {}).values(), {}
    for key, plot in (json_ops.load_json("plots.json") or {}).items():
        steps = sum(int(c.get("current", 0)) for c in clocks if key in (c.get("plots") or []))
        state[key] = f"{plot.get('status') or 'open'} {steps} {plot.get('stands') or ''}".rstrip()
    return state


def several(json_ops) -> bool:
    """There are two open plots or more, that could cross."""
    return sum(how.startswith("open") for how in _state(json_ops).values()) > 1


def wanted(json_ops) -> bool:
    """Once the story has begun: one of several plots has begun, ended or moved since the last time."""
    from begin import begun
    overview = json_ops.load_json("campaign-overview.json") or {}
    return begun(json_ops) and several(json_ops) and _state(json_ops) != overview.get("woven")


def do_line(json_ops, when: str = "The plots have moved") -> list[str]:
    """The [DO] that asks for the agent, if the plots have moved."""
    return [f"[DO] {when}: ask the agent `plot-weaver`, \"{MESSAGE}\", in one message with any other agent you ask now. "
            f"It writes what happens where they cross; you read it when it does."] if wanted(json_ops) else []


# ---------- what the agent reads ----------

def _mine(json_ops) -> list[dict[str, Any]]:
    """The crossings that still wait; what is sealed and has an owner is a faction's deed (regard.py)."""
    return [c for c in (json_ops.load_json("consequences.json") or {}).get("active", [])
            if c.get("sealed") and not c.get("fired") and not c.get("owner")]


class Threads(Cast):
    """All the plots, with everything on record of them, for the one who weaves them together."""

    def lines(self) -> list[str]:
        plots = self.json_ops.load_json("plots.json") or {}
        parts = [self._world(), [*self._character(), *self._path()], self._ended(plots),
                 *(self._plot(key, plot) for key, plot in plots.items() if (plot.get("status") or "open") == "open"),
                 self._everybody(), self._places(), self._woven(), self._time()]
        return [line for part in parts if part for line in [*part, ""]][:-1]

    def _path(self) -> list[str]:
        """Where the character comes by, and whom they know: what waits elsewhere never happens."""
        import sites
        me = self.json_ops.load_json("character.json") or {}
        shared = [f for f in fact_file.newest_first(self.facts) if "player" in (f.get("holders") or [])]
        here, site = self._here(), sites.site_of(self._here())
        now = f"{here} (what waits at {site} goes off at once, right where they are)" if here else ""
        been = dict.fromkeys(sites.site_of(f["at"].partition(":")[2]) for f in shared if f.get("at"))
        met = dict.fromkeys(self._name(h) for f in shared for h in f["holders"] if h.startswith("npc:"))
        home = (me.get("possessions") or {}).get("lodging") or []
        strangers, elsewhere = self._new_to_them(shared, {site, *been, *home})
        found = (("Lives at", home), ("Is now at", [now]), ("Has been at lately", [p for p in been if p != site][:PATH]),
                 ("Has lately been with", list(met)[:PATH]), ("Has hardly met so far in this story", strangers[:PATH]),
                 ("Hasn't been to so far", elsewhere[:PATH]))
        return [f"  {label}: {'; '.join(x for x in things if x)}" for label, things in found if any(things)]

    def _new_to_them(self, shared: list[dict[str, Any]], been: set[str]) -> tuple[list[str], list[str]]:
        """(people, places) that the character hardly knows since the story began, the least known first: a way
        in to something new."""
        import sites
        from entity_manager import is_dead, is_party_member
        opened, met = str(self.overview.get("opened") or ""), {}
        for f in shared:
            for holder in f["holders"] if f.get("at") and str(f.get("game_time") or "") >= opened else ():
                met[holder] = met.get(holder, 0) + 1
        people = [name for name, sheet in self.npcs.items() if not is_dead(sheet) and not is_party_member(sheet)
                  and met.get(f"npc:{name}", 0) < HARDLY]
        places = [p for p in self.json_ops.load_json("locations.json") or {} if not sites.in_site(p) and p not in been]
        return sorted(people, key=lambda name: met.get(f"npc:{name}", 0)), places

    def _ended(self, plots: dict[str, Any]) -> list[str]:
        """The last main plot, as long as there is no new one: what came of it, and what never came out."""
        from plot_manager import main_plot
        if main_plot(plots) or not (key := main_plot(plots, ended=True)):
            return []
        kept = [f for f in self._facts() if key in (f.get("plots") or []) and not fact_file.is_state(f)
                and not {"player", "public"} & {*(f.get("holders") or [])}]
        return [f"The character has no main plot. The last one, \"{key}\", has {plots[key]['status'].replace('completed', 'succeeded')}: "
                f"{plots[key].get('outcome', '')} It was after: {plots[key].get('goal', '')}",
                *(["What the character never learned of it:", *self._by_day(kept[-FACTS:], self._beside)] if kept else [])]

    def _beside(self, f: dict[str, Any]) -> str:
        """With the fact's id: the GM looks up by it what an idea grows from."""
        return f" ({f['id']}; {super()._beside(f)[2:]}"

    def _plot(self, key: str, plot: dict[str, Any]) -> list[str]:
        """One plot: what it is after and where it stands, how far it is, what waits in it, and the
        newest of its facts, with who knows each."""
        whose = f", {self._name(plot['owner'])} is behind it" if plot.get("owner") else ""
        facts = [f for f in self._facts() if key in (f.get("plots") or [])]
        waits = [c for c in (self.json_ops.load_json("consequences.json") or {}).get("active", [])
                 if key in (c.get("plots") or []) and not c.get("fired") and not c.get("sealed")]
        involved = [self._name(cid) for cid in plot.get("involves") or []]
        return [f"The plot \"{key}\" ({plot.get('kind', '')}{whose}). What it is after: {plot.get('goal', '')}",
                *([f"  Where it stands: {plot['stands']}"] if plot.get("stands") else []),
                *([f"  It involves: {', '.join(involved)}"] if involved else []),
                *self._how_far(key),
                *(f"  Waits until {when_words(c, self.json_ops)}: {sentence(c['consequence'])}" for c in waits),
                *([f"  On record of it, oldest first{f' (the newest {FACTS} of {len(facts)})' if len(facts) > FACTS else ''}:",
                   *(f"  {line}" for line in self._by_day(sorted(facts, key=fact_file.number)[-FACTS:], self._beside))]
                  if facts else [])]

    def _how_far(self, key: str) -> list[str]:
        lines = []
        for clock in (self.json_ops.load_json("threat-clocks.json") or {}).values():
            if key in (clock.get("plots") or []) and clock.get("current", 0) < clock.get("max", 1):
                due = f"comes to a head {clock['due_at'].replace('T', ' ')}" if clock.get("due_at") else \
                    f"done so far: {clock.get('current', 0)} of {clock.get('max', 1)} steps"
                lines.append(f"  How far it is: {due}")
        return lines

    def _everybody(self) -> list[str]:
        """Everyone who is alive: who they are, what they are after now, what they keep to themselves."""
        import aims
        import sheet as sheet_mod
        from entity_manager import is_dead
        from factions import memberships
        now, lines = aims.current(self.facts), []
        for name, sheet in self.npcs.items():
            if is_dead(sheet):
                continue
            who = [sheet_mod.get(sheet, "identity", "role") or sheet_mod.get(sheet, "identity", "background") or "",
                   *(self._name(f"faction:{m['id']}") + (" in secret" if m.get("secret") else "") for m in memberships(sheet)),
                   "usually at " + ", ".join(usual) if (usual := sheet_mod.get(sheet, "places", "usual")) else ""]
            lines.append(f"- {name}: {'; '.join(x for x in who if x)}")
            if aim := now.get(f"npc:{name}"):
                lines.append(f"    Is after: {aim['fact']}" + "".join(
                    f" By {step['by']}: {step['what']}" for step in aims.steps(self.json_ops, aim)))
            lines += [f"    Keeps quiet ({f['id']}): {f['fact']}" for f in self.facts if keeps(f) == f"npc:{name}"]
        return ["The people:", *lines] if lines else []

    def _places(self) -> list[str]:
        """The places, what each is like, who is there how much (0 to 5), and the rooms in it."""
        import sites
        places, lines = self.json_ops.load_json("locations.json") or {}, []
        for name, place in places.items():
            if not sites.in_site(name):
                there = ", ".join(f"{self._name('faction:' + fid)} {n}" for fid, n in ((place or {}).get("presence") or {}).items() if n)
                lines.append(f"- {name}{f' ({there})' if there else ''}: {(place or {}).get('description') or 'not described yet'}")
                if rooms := [p for p in places if sites.in_site(p) and sites.same_site(p, name)]:
                    lines.append(f"    In it: {'; '.join(rooms)}")
        return ["The places, and who is there how much (0 to 5):", *lines] if lines else []

    def _woven(self) -> list[str]:
        """What it wrote before and still waits, and how much more there may be."""
        mine = _mine(self.json_ops)
        lines = [f"- {c['id']} ({' and '.join(c.get('plots') or [])}), waits until {when_words(c, self.json_ops)}: "
                 f"{sentence(c['consequence'])} Behind it: {behind(c)}" for c in mine]
        room = max(0, min(AT_ONCE, WAITING - len(mine)))
        return [*(["What you wrote before, and still waits:", *lines] if lines else []),
                f"You may write {room} new one{'s' if room != 1 else ''} at most."]


def behind(c: dict[str, Any]) -> str:
    return next((fact["fact"] for e in c.get("effects") or [] if e.get("type") == "facts" for fact in e["facts"]), "")


def view(json_ops) -> str:
    return "\n".join(Threads(json_ops).lines())


# ---------- what it hands in ----------

def weave(json_ops, spec: Any) -> tuple[int, int]:
    """Check the crossings, and let them wait; drop the earlier ones that no longer fit. Returns how
    many are new and how many went; raises WeaveError with everything that is wrong, and then
    nothing is changed."""
    from faction_turns import base_folder
    if not isinstance(spec, dict) or not isinstance(spec.get("crossings"), list) or set(spec) - {"crossings", "drop"}:
        raise WeaveError("Hand in one JSON object: {\"crossings\": [{" + ", ".join(f"\"{f}\": ..." for f in FIELDS)
                         + "}], \"drop\": [\"<id>\"]}. If nothing crosses, \"crossings\" is an empty list.")
    mine, drop = {c["id"] for c in _mine(json_ops)}, list(spec.get("drop") or [])
    problems = [f"\"drop\": {cid} isn't one of yours that waits." for cid in drop if cid not in mine]
    room = max(0, min(AT_ONCE, WAITING - len(mine - set(drop))))
    if len(spec["crossings"]) > room:
        problems.append(f"There is room for {room} at the moment, and you gave {len(spec['crossings'])}: keep the best.")
    checked = []
    for i, raw in enumerate(spec["crossings"], 1):
        try:
            checked.append(_crossing(json_ops, raw))
        except ValueError as error:
            problems.append(f"Crossing {i}: {error}")
    if problems:
        raise WeaveError(" ".join(problems) + " Nothing was changed.")
    with json_ops.all_or_nothing():
        let_go(json_ops, drop)
        for i, crossing in enumerate(checked, 1):
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    ConsequenceManager(base_folder(json_ops)).add_consequence(**crossing)
            except ValueError as error:
                raise WeaveError(f"Crossing {i}: {error} Nothing was changed.") from error
        overview = json_ops.load_json("campaign-overview.json") or {}
        json_ops.save_json("campaign-overview.json", {**overview, "woven": _state(json_ops)})
    return len(checked), len(drop)


def _crossing(json_ops, raw: Any) -> dict[str, Any]:
    """One crossing as the consequence it becomes (add_consequence), or WeaveError."""
    from plot_manager import resolve_plots
    from world_ids import WorldIds
    if not isinstance(raw, dict) or set(raw) - set(FIELDS):
        raise WeaveError(f"it is an object with {', '.join(FIELDS)}.")
    plots = json_ops.load_json("plots.json") or {}
    keys, errors = resolve_plots(json_ops, raw.get("between") or [])
    if len(keys) != 2 or any((plots[key].get("status") or "open") != "open" for key in keys):
        raise WeaveError(" ".join(errors) or "\"between\" names two plots that are open.")
    given = raw.get("holders") or []
    known, errors = WorldIds(json_ops).resolve_all([given] if isinstance(given, str) else given, holders=True)
    if errors or not known or not all(cid.startswith(("npc:", "faction:")) for cid in known):
        raise WeaveError("\"holders\" lists the people and factions who know what is behind it. " + " ".join(errors))
    return {**waits(json_ops, raw, {"holders": known, "sealed": True}), "plots": keys}


def waits(json_ops, raw: dict[str, Any], behind_it: dict[str, Any]) -> dict[str, Any]:
    """Something sealed that waits to be come upon, as the consequence it becomes (add_consequence): `raw` has
    what sets it off, what there is to see of it, what is behind it, and what others have noticed.
    `behind_it`: who knows what is behind it, as a fact's fields. Raises ValueError."""
    from consequence_triggers import checked as checked_trigger
    from faction_decisions import noticed
    text = {k: " ".join(str(raw.get(k) or "").split()) for k in ("shows", "happens")}
    if not all(text.values()):
        raise WeaveError("\"shows\" says what there is to see, hear or hold, \"happens\" what is behind it.")
    triggers = raw.get("triggers")
    if not isinstance(triggers, list) or not triggers or not all(isinstance(t, dict) and t.get("type") and t.get("match") for t in triggers):
        raise WeaveError("\"triggers\" is a list: [{\"type\": \"on_location\", \"match\": \"<place>\"}].")
    seen = raw.get("noticed") or []
    seen = [noticed(json_ops, item, "\"noticed\"") for item in (seen if isinstance(seen, list) else [seen])]
    there = all(t["type"] in THERE for t in triggers)            # else it happens off-screen, and the street sees it
    facts = [{"fact": text["happens"], **behind_it},
             {"fact": text["shows"], "truth": "partial", "version_of": "#1", **({} if there else {"holders": ["street"]})},
             *({**item, **({"version_of": "#1"} if item.get("truth") else {})} for item in seen)]
    return {"description": text["shows"], "triggers": [checked_trigger(json_ops, {"type": t["type"], "match": t["match"]}) for t in triggers],
            "effects": [{"type": "facts", "facts": facts}], "offscreen": not there, "sealed": True}


def let_go(json_ops, ids: list[str]) -> None:
    """What was sealed and no longer fits is over without having happened."""
    store = json_ops.load_json("consequences.json") or {}
    gone = [dict(c, resolved=json_ops.get_timestamp()) for c in store.get("active", []) if c["id"] in ids]
    if gone:
        store["active"] = [c for c in store["active"] if c["id"] not in ids]
        store["resolved"] = [*(store.get("resolved") or []), *gone]
        json_ops.save_json("consequences.json", store)
