#!/usr/bin/env python3
"""The world as one NPC knows it: what whoever plays them reads (gm-npc.sh mind).

An NPC who talks is played by an agent of their own (.claude/agents/actor.md), so that
they can't act on what only the GM knows. This text is all the agent gets of the records,
so it holds nothing the person doesn't know, and no sign that there is something:

- What they know is the facts they hold, themselves or through a faction, and the public
  ones, without ids or marks. What they believe wrongly stands there like the rest; only
  a lie of their own, or one they have seen through, says that it isn't so. A fact about
  them that they don't know is left out without a word.
- Of the place, what is in plain sight: no security, no hidden things, no hidden ways.
- Not who else is there: the character may be hiding. What the person sees and hears at
  the moment is told by the GM, who calls the agent.
- No plot, clock or consequence: those are the GM's plans. A plan of the person's own is
  a fact they hold.
"""

import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import facts as fact_file
import sheet as sheet_mod
from entity_manager import is_party_member, npcs_present
from game_time import STORED_FORMAT, current_time

ABILITIES = {"STR": "strength", "AGI": "agility", "DFT": "deft hands", "VIG": "stamina",
             "LOG": "logic", "ITU": "intuition", "NRV": "nerve", "PRS": "presence",
             "EMP": "empathy"}
AVERAGE, STRONG, WEAK = 10, 13, 7      # die sizes: an average person, and from where it shows
SKILLED = 3                            # the skills worth naming

# What a laid-out place says to the GM alone comes after what can be seen (site-architect).
GM_NOTES = re.compile(r"\s*\b(?:Security|Enemies|Hazards?|Valuables|HIDDEN)\s*:.*", re.DOTALL)


class Mind:
    """One NPC's view. `key` is their name in npcs.json."""

    def __init__(self, json_ops, key: str):
        from factions import knowers, known
        self.json_ops = json_ops
        self.key = key
        self.id = f"npc:{key}"
        self.npcs = json_ops.load_json("npcs.json") or {}
        self.sheet = self.npcs.get(key) or {}
        self.overview = json_ops.load_json("campaign-overview.json") or {}
        self.player = sheet_mod.name(json_ops.load_json("character.json") or {})
        self.factions = known(json_ops)
        self.facts = fact_file.load(json_ops)
        self.mine = knowers(self.id, self.npcs)      # they know what their factions know

    def lines(self) -> list[str]:
        parts = [self._self(), self._sides(), self._world(), self._known(), self._street(),
                 self._feelings(), self._aim(), self._now()]
        out: list[str] = []
        for part in parts:
            if part:
                out += [*part, ""]
        return [*out, "That is all you know. What isn't here, you don't know."]

    def _name(self, cid: str) -> str:
        """An id in words: a person, a place or a faction by its name."""
        kind, _, key = str(cid).partition(":")
        if kind == "faction":
            return (self.factions.get(key) or {}).get("name", key)
        return {"player": self.player, "street": "the street", "public": "everyone"}.get(cid) or key

    # ---------- who they are ----------

    def _self(self) -> list[str]:
        sheet = self.sheet
        lines = [f"You are {self.key}."]
        if called := sheet_mod.aliases(sheet):
            lines.append(f"People also call you: {', '.join(called)}")
        for label, section, field in (
                ("Role", "identity", "role"), ("Background", "identity", "background"),
                ("Affiliation", "identity", "affiliation"), ("Race", "identity", "race")):
            if value := sheet_mod.get(sheet, section, field):
                lines.append(f"{label}: {value}")
        if look := sheet_mod.look_line(sheet):
            lines.append(f"Look: {look}")
        for label, field in (
                ("Big Five (−3 to +3, 0 the average person)", "big_five"), ("Demeanor", "demeanor"),
                ("Voice", "voice"), ("Mannerisms, at any time", "mannerisms"),
                ("Tells, only when you lie or hide something", "tells"),
                ("What you strive for all your life", "drive"), ("Values", "values"),
                ("Fears", "fears")):
            if value := sheet_mod.get(sheet, "personality", field):
                lines.append(f"{label}: {value}")
        lines += self._abilities() + self._carried()
        if state := sheet_mod.conditions(sheet):
            lines.append(f"How you are: {', '.join(state)}")
        if usual := sheet_mod.get(sheet, "places", "usual"):
            lines.append(f"Usually found at: {', '.join(self._place(p) for p in usual)}")
        if is_party_member(sheet) and self.player:
            lines.append(f"You go with {self.player}.")
        return lines

    def _abilities(self) -> list[str]:
        dice = sheet_mod.attributes(self.sheet)
        if not dice:
            return []
        size = {a: dice.get(a, dice.get("default", AVERAGE)) for a in ABILITIES}
        skills = sorted(sheet_mod.skills(self.sheet).items(), key=lambda pair: -pair[1])
        found = (("Strong in", [word for a, word in ABILITIES.items() if size[a] >= STRONG]),
                 ("Weak in", [word for a, word in ABILITIES.items() if size[a] <= WEAK]),
                 ("Skilled in", [s for s, value in skills if value >= SKILLED and s != "default"]))
        return [f"{label}: {', '.join(words)}" for label, words in found if words]

    def _carried(self) -> list[str]:
        gear = sheet_mod.items(self.sheet, "gear")
        found = (("On you, in sight", [i for i in gear if not i.get("concealed")]),
                 ("On you, hidden", [i for i in gear if i.get("concealed")]),
                 ("In your bags", sheet_mod.items(self.sheet, "inventory")))
        return [f"{label}: " + "; ".join(i["name"] + (f" ({i['note']})" if i.get("note") else "")
                                         for i in things) for label, things in found if things]

    def _sides(self) -> list[str]:
        """The factions they belong to, as a member knows them."""
        from factions import memberships
        lines = []
        for m in memberships(self.sheet):
            side = self.factions.get(m["id"]) or {}
            secret = " in secret: only its members know" if m.get("secret") else ""
            lines.append(f"You belong to {self._name('faction:' + m['id'])}{secret}. "
                         f"{side.get('description', '')}".rstrip())
            for label, field in (("What drives it", "impulses"), ("What it holds to", "values")):
                if side.get(field):
                    lines.append(f"  {label}: {'; '.join(side[field])}")
            lines += [f"  How it sees {self._name('faction:' + other)}: {tie}"
                      for other, tie in (side.get("ties") or {}).items()]
        return lines

    def _world(self) -> list[str]:
        import glossary
        import world_bible
        premise = (self.json_ops.load_json(world_bible.FILE) or {}).get("premise")
        words = [f"  {term}: {entry.get('description', '')}"
                 for term, entry in glossary.glossary(self.json_ops).items()]
        return [f"The world you live in: {premise or ''}".rstrip(),
                f"Its money: {world_bible.currency(self.json_ops)}",
                *(["Its own words:", *words] if words else [])]

    # ---------- what they know ----------

    def _known(self) -> list[str]:
        """Every fact they hold, oldest first, under its day."""
        from factions import knows
        from time_manager import derive_date
        held = [f for f in self.facts if f.get("fact") and knows(self.id, f.get("holders"), self.npcs)
                and not (f.get("attitude") or (f.get("aim") and f["holders"][0] == self.id))]
        if not held:
            return []
        lines = ["What you know, oldest first. It is told from outside: you are in it by name."]
        opened, day = str(self.overview.get("opened") or ""), None
        for f in sorted(held, key=lambda f: (f.get("game_time") or "", fact_file.number(f))):
            when = f.get("game_time") or ""
            moment = datetime.strptime(when, STORED_FORMAT) if when > opened else None
            under = derive_date(moment) if moment else "From before"
            if under != day:
                lines.append(f"{under}:")
                day = under
            lines.append(f"- {f'{moment:%H:%M} ' if moment else ''}{f['fact']}{self._aside(f)}")
        return lines

    def _street(self) -> list[str]:
        """What only the street knows: they may have heard it."""
        from factions import knows
        talk = [f for f in self.facts if f.get("fact") and "street" in (f.get("holders") or [])
                and not knows(self.id, f["holders"], self.npcs)]
        return ["Talk in the streets, which you may have heard or not:",
                *(f"- {f['fact']}{self._aside(f)}" for f in talk)] if talk else []

    def _aside(self, fact: dict[str, Any]) -> str:
        """What they know of a fact beyond its text: that it isn't so, who told them, and
        whom they told."""
        said = []
        if fact.get("truth") and fact_file.seen_through(fact, self.facts, self.mine):
            said.append("not so, as you know" if fact["truth"] == "wrong" else
                        "not the whole of it, as you know")
        for told in fact.get("told") or []:
            if told.get("by") == self.id:
                said.append("you told " + ", ".join(self._name(who) for who in told["to"]))
            elif self.id in told["to"] and told.get("by"):
                said.append(f"{self._name(told['by'])} told you")
        return f" ({'; '.join(said)})" if said else ""

    def _feelings(self) -> list[str]:
        from note_manager import current_attitudes
        mine = [f"- towards {self._name(whom)}: {f['fact']}"
                for (holder, whom), f in current_attitudes(self.facts).items() if holder == self.id]
        return ["What you feel now:", *mine] if mine else []

    def _aim(self) -> list[str]:
        """What they are after now, and what they mean to do about it (aims.py); first, for
        the antagonist, whom they work against and why (antagonist.py)."""
        import aims
        import antagonist
        lines = antagonist.view(self.json_ops, self.key, self.player)
        if aim := aims.current(self.facts).get(self.id):
            lines.append(f"What you are after now: {aim['fact']}")
            if coming := aims.step(self.json_ops, aim):
                lines.append(f"What you mean to do about it, by {coming['by']}: {coming['what']}")
        return lines

    # ---------- here and now ----------

    @staticmethod
    def _place(place: str) -> str:
        """'The Air Bank (The Keel)' for a location in a site."""
        import sites
        return f"{sites.own_name(place)} ({sites.site_of(place)})" if sites.in_site(place) else place

    def _now(self) -> list[str]:
        """The time, and the place as anyone in it sees it, if they are in the scene."""
        from time_manager import describe
        moment = current_time(self.json_ops)
        lines = [f"It is {describe(moment)}."] if moment else []
        position = self.overview.get("player_position") or {}
        here = position.get("current_location", "") if isinstance(position, dict) else ""
        if self.key not in npcs_present(self.npcs, here, self.overview.get("scene")):
            return lines
        import items
        import sites
        place = (self.json_ops.load_json("locations.json") or {}).get(here) or {}
        seen = GM_NOTES.sub("", str(place.get("description") or "")).strip()
        lines.append(f"You are at {self._place(here)}" + (f": {seen}" if seen else "."))
        ways = [(sites.own_name(c["to"]) if sites.same_site(c["to"], here) else c["to"])
                + (" (no way through now)" if c.get("blocked") else "")
                for c in place.get("connections") or []
                if not str(c.get("path") or "").lower().startswith("hidden")]
        if ways:
            lines.append(f"From here one gets to: {', '.join(ways)}")
        things = [i["name"] + (f", {i['where']}" if i.get("where") else "")
                  for i in items.place_items(place) if not i.get("concealed")]
        if things:
            lines.append(f"Left here, in sight: {'; '.join(things)}")
        return lines


def mind(json_ops, key: str) -> str:
    """The whole view as text, for `gm-npc.sh mind`."""
    return "\n".join(Mind(json_ops, key).lines())
