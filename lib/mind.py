"""The world as one NPC or one faction knows it: what the agent who plays them reads
(gm-npc.sh mind, gm-faction.sh mind).

An NPC who talks is played by an agent of their own (.claude/agents/actor.md), and an
agent decides what a faction does next (.claude/agents/faction.md), so that nobody acts on
what only the GM knows. This text is all the agent gets of the records, so it holds nothing
its side doesn't know, and no sign that there is something:

- What they know is the facts they hold, a person also those of their factions, and the
  public ones, without ids or marks. What they believe wrongly stands there like the rest;
  only a lie of their own, or one they have seen through, says that it isn't so. A fact
  about them that they don't know is left out without a word.

A person (Person):
- Of the place, what is in plain sight: no security, no hidden things, no hidden ways.
- Not who else is there: the character may be hiding. What the person sees and hears at
  the moment is told by the GM, who calls the agent.
- No plot, clock or consequence: those are the GM's plans. A plan of the person's own is
  a fact they hold.

A faction (Faction):
- Its own plan and how far along it is, its own strength in numbers.
- How it regards the player's character, and what it has learned of them since it last judged
  them (regard.py). Its members know what they have been told.
- Of the others what anyone can see: how present they are at each place, and how strong
  they look, in words; their covert strength is nobody's to know. Never what they know or
  are after.
"""

import re
from datetime import datetime
from typing import Any

import facts as fact_file
import sheet as sheet_mod
from entity_manager import is_party_member, npcs_present
from game_time import STORED_FORMAT, current_time

ABILITIES = {"STR": "strength", "AGI": "agility", "DFT": "deft hands", "VIG": "stamina",
             "LOG": "logic", "ITU": "intuition", "NRV": "nerve", "PRS": "presence",
             "EMP": "empathy"}
AVERAGE, STRONG, WEAK = 10, 13, 7      # die sizes: an average person, and from where it shows
SKILLED = 3                            # the skills worth naming
WOUND_FELT = ("bruised: it hurts, nothing more", "injured: it is hard to use", "badly wounded: you can hardly use it",
              "destroyed: gone, or useless for good")

# What a laid-out place says to the GM alone comes after what can be seen (site-architect).
GM_NOTES = re.compile(r"\s*\b(?:Security|Enemies|Hazards?|Valuables|HIDDEN)\s*:.*", re.DOTALL)


class Mind:
    """What someone knows: `holder` is their id, npc:<name> or faction:<id>."""

    def __init__(self, json_ops, holder: str):
        from factions import knowers, known
        self.json_ops = json_ops
        self.id = holder
        self.key = holder.partition(":")[2]
        self.npcs = json_ops.load_json("npcs.json") or {}
        self.overview = json_ops.load_json("campaign-overview.json") or {}
        self.player = sheet_mod.name(json_ops.load_json("character.json") or {})
        self.factions = known(json_ops)
        self.facts = fact_file.load(json_ops)
        self.mine = knowers(self.id, self.npcs)      # a person knows what their factions know

    def parts(self) -> list[list[str]]:
        raise NotImplementedError

    def lines(self) -> list[str]:
        parts = self.parts()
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
        held = [f for f in self.facts if f.get("fact") and knows(self.id, f.get("holders"), self.npcs)
                and not (f.get("attitude") or (("aim" in f or "private" in f) and f["holders"][0] == self.id))]
        return ["What you know, oldest first. It is told from outside: you are in it by name.",
                *self._by_day(held, self._aside)] if held else []

    def _by_day(self, facts: list[dict[str, Any]], aside) -> list[str]:
        """Facts as lines, oldest first, under their day, each with what `aside` adds to it."""
        from time_manager import derive_date
        lines, opened, day = [], str(self.overview.get("opened") or ""), None
        for f in sorted(facts, key=lambda f: (f.get("game_time") or "", fact_file.number(f))):
            when = f.get("game_time") or ""
            moment = datetime.strptime(when, STORED_FORMAT) if when > opened else None
            under = derive_date(moment) if moment else "From before"
            if under != day:
                lines.append(f"{under}:")
                day = under
            lines.append(f"- {f'{moment:%H:%M} ' if moment else ''}{f['fact']}{aside(f)}")
        return lines

    def _street(self) -> list[str]:
        """What only the street knows, with the place it is said at: they may have heard it."""
        from factions import knows
        talk = [f for f in self.facts if f.get("fact") and "street" in (f.get("holders") or [])
                and not knows(self.id, f["holders"], self.npcs)]
        return ["Talk in the streets, which you may have heard or not:",
                *(f"- {self._said_at(f)}{f['fact']}{self._aside(f)}" for f in talk)] if talk else []

    def _said_at(self, fact: dict[str, Any]) -> str:
        return f"{self._place(fact['at'].partition(':')[2])}: " if fact.get("at") else ""

    def _aside(self, fact: dict[str, Any]) -> str:
        """What they know of a fact beyond its text: that it isn't so, that someone keeps it
        quiet, who told them, and whom they told."""
        from cast import keeps
        said = []
        if fact.get("truth") and fact_file.seen_through(fact, self.facts, self.mine):
            said.append("not so, as you know" if fact["truth"] == "wrong" else
                        "not the whole of it, as you know")
        if (owner := keeps(fact)) and owner != self.id:
            said.append(f"{self._name(owner)} keeps this quiet")
        elif fact.get("sealed") and not owner:
            said.append("hardly anyone knows this")
        for told in fact.get("told") or []:
            if told.get("by") == self.id:
                said.append("you told " + ", ".join(self._name(who) for who in told["to"]))
            elif self.id in told["to"]:
                said.append(f"{self._name(told['by'])} told you" if told.get("by") else "you found this out")
        return f" ({'; '.join(said)})" if said else ""

    @staticmethod
    def _place(place: str) -> str:
        """'The Air Bank (The Keel)' for a location in a site."""
        import sites
        return f"{sites.own_name(place)} ({sites.site_of(place)})" if sites.in_site(place) else place

    def _time(self) -> list[str]:
        from time_manager import describe
        moment = current_time(self.json_ops)
        return [f"It is {describe(moment)}."] if moment else []

    def _here(self) -> str:
        position = self.overview.get("player_position") or {}
        return position.get("current_location", "") if isinstance(position, dict) else ""


class Person(Mind):
    """One NPC's view."""

    def __init__(self, json_ops, holder: str):
        super().__init__(json_ops, holder)
        self.sheet = self.npcs.get(self.key) or {}

    def parts(self) -> list[list[str]]:
        return [self._self(), self._sides(), self._world(), self._known(), self._street(), self._news(),
                self._kept(), self._feelings(), self._aim(), self._now()]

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
        lines += self._abilities() + self._carried() + self._body()
        import conditions
        if has := conditions.on(sheet, current_time(self.json_ops)):
            lines.append(f"How you are: {'; '.join(conditions.felt(c) for c in has)}")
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

    def _body(self) -> list[str]:
        """Their wounds, and what they have in them and on them against more (body.py)."""
        own = self.sheet.get("body") or {}
        zones = [(zone.replace("_", " "), part) for zone, part in (own.get("zones") or {}).items() if part.get("wounds")]
        wounds = [f"{zone} {WOUND_FELT[min(part['wounds'], len(WOUND_FELT)) - 1]}" + (f" ({part['note']})" if part.get("note") else "")
                  for zone, part in zones]
        chrome = [item["name"] + (f" in the {item['zone'].replace('_', ' ')}" if item.get("zone") else "")
                  + (", broken" if item.get("damage", 0) >= item.get("boxes", 1) else "") for item in own.get("cyberware") or []]
        found = (("Your wounds", wounds), ("Armor you wear", [item["name"] for item in own.get("armor") or []]),
                 ("Chrome in you", chrome))
        return [f"{label}: {'; '.join(things)}" for label, things in found if things]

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
            lines += self._its_line(m["id"])
        return lines

    def _its_line(self, fid: str) -> list[str]:
        """What a member has been told of the player's character."""
        import regard
        value, line = regard.standing(self.json_ops, fid), regard.last(self.json_ops, fid).get("line")
        if not (value or line):
            return []
        return [f"  How it stands with {self.player}: {signed(value or 0)}, from -5 (an enemy) over 0 (a stranger) to +5 (one of its own)."
                + (f" What you have been told: {line}" if line else "")
                + " It counts when you know who you have before you. What you think of them yourself is your own affair, "
                  "and to go against the line has its price."]

    def _kept(self) -> list[str]:
        """What they keep to themselves (cast.py), and who else they know to be in on it."""
        from cast import keeps
        lines = []
        for f in self.facts:
            if keeps(f) == self.id:
                others = " and ".join(self._name(who) for who in f["private"])
                shared = f" ({others} {'know' if len(f['private']) > 1 else 'knows'} it too)" if others else ""
                lines.append(f"- {f['fact']}{shared}{self._aside(f)}")
        return ["What you keep to yourself:", *lines] if lines else []

    def _news(self) -> list[str]:
        """Some of the day's news, which they have caught like everybody else."""
        import news
        caught = news.caught(self.json_ops, self.key)
        return ["What you have caught of the news lately:", *(f"- {text}" for text in caught)] if caught else []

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
            lines += [f"{'Then' if i else 'What you mean to do about it'}, by {coming['by']}: {coming['what']}"
                      for i, coming in enumerate(aims.steps(self.json_ops, aim))]
        return lines

    # ---------- here and now ----------

    def _now(self) -> list[str]:
        """The time, and the place as anyone in it sees it, if they are in the scene."""
        lines, here = self._time(), self._here()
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


class Faction(Mind):
    """One faction's view, for whoever decides what it does next."""

    def parts(self) -> list[list[str]]:
        return [self._self(), self._world(), self._plans(), self._strength(), self._places(),
                self._known(), self._street(), self._character(), self._now()]

    def _self(self) -> list[str]:
        import faction_rules
        row = self.factions[self.key]
        lines = [f"You decide for {row.get('name', self.key)}" + (f", {row['kind']}" if row.get("kind") else "")
                 + f". {row.get('description', '')}".rstrip()]
        for label, field in (("What drives it", "impulses"), ("What it holds to", "values")):
            if row.get(field):
                lines.append(f"{label}: {'; '.join(row[field])}")
        lines += [f"It has {a['name']}" + (f": {a['note']}" if a.get("note") else "") for a in row.get("assets") or []]
        if people := self._people(row):
            lines.append(f"Its people: {'; '.join(people)}")
        own = ", ".join(f"{name} {value}" for name, value in faction_rules.power(self.json_ops, self.key).items())
        return [*lines, f"Its strength (0 to 10): {own}"]

    def _people(self, row: dict[str, Any]) -> list[str]:
        """Its living members on record, and who of them isn't at hand: with the character now."""
        from factions import members
        busy = npcs_present(self.npcs, self._here(), self.overview.get("scene"))
        out = []
        for name, secret in members(self.npcs, self.key):
            said = [sheet_mod.get(self.npcs[name], "identity", "role") or "",
                    *(f"its {word}" for word in ("leader", "successor") if row.get(word) == f"npc:{name}"),
                    "a member in secret" if secret else "", "not at hand now" if name in busy else ""]
            out.append(name + (f" ({', '.join(x for x in said if x)})" if any(said) else ""))
        return out

    def _plans(self) -> list[str]:
        """What it is after: its open plots, and how many steps of each are done; without one, how
        its last plan ended. What waits on a plan clock is the GM's: more may hang on it than the
        faction can know; and so is what the GM wrote of a plan's end."""
        from faction_plan import own
        clocks, plots = self.json_ops.load_json("threat-clocks.json") or {}, self.json_ops.load_json("plots.json") or {}
        lines = []
        for key in own(self.json_ops, self.key):
            lines.append(f"What it is after (its plan \"{key}\"): {plots[key].get('goal', '')}")
            lines += [f"  Done so far: {clock.get('current', 0)} of {clock.get('max', 1)} steps."
                      for clock in clocks.values()
                      if key in (clock.get("plots") or []) and clock.get("advance_on") == "event"]
        ended = own(self.json_ops, self.key, ended=True)
        if lines or not ended:
            return lines or ["It has no plan yet, only what drives it."]
        last = plots[ended[-1]]
        return [f"Its plan \"{ended[-1]}\" has {'succeeded' if last['status'] == 'completed' else 'failed'}. "
                f"What it was after: {last.get('goal', '')}"]

    def _strength(self) -> list[str]:
        """How it stands with each other faction, and how strong that one looks from outside."""
        import faction_rules
        ties = self.factions[self.key].get("ties") or {}
        relations = faction_rules.relations(self.json_ops, self.key)
        lines = ["The others: how it stands with them (−5 war to +5 allies), and how strong they look from "
                 "outside. How strong they are in secret, nobody can say."]
        for other in self.factions:
            if other == self.key:
                continue
            looks = ", ".join(f"{name} {rough(value)}" for name, value in
                              faction_rules.power(self.json_ops, other).items() if name != "Covert")
            tie = f" {ties[other]}" if ties.get(other) else ""
            lines.append(f"- {self._name('faction:' + other)}: {signed(relations.get(other, 0))}.{tie} {looks}")
        return lines if len(lines) > 1 else []

    def _places(self) -> list[str]:
        """Who is where, as anyone can see."""
        lines = []
        for name, place in (self.json_ops.load_json("locations.json") or {}).items():
            there = [f"{self._name('faction:' + fid)} {n}" for fid, n in ((place or {}).get("presence") or {}).items() if n]
            if there:
                lines.append(f"- {name}: {', '.join(there)}")
        return ["Who is where, for anyone to see (0 to 5, 5: they run it):", *lines] if lines else []

    def _character(self) -> list[str]:
        """The player's character as it regards them: the number, what its people are told, what it has
        on the way for them, and what is new to judge them by."""
        import regard
        from consequence_manager import sentence, when_words
        if not self.player:
            return []
        if (found := regard.rule(self.json_ops)) is None:
            return [f"{self.player} is the player's character."]
        value, before = regard.standing(self.json_ops, self.key), regard.last(self.json_ops, self.key)
        lines = [*self._scale(found, value), f"What its people are told of them: {before['line']}" if before.get("line") else
                 "Its people have been told nothing of them so far."]
        if deed := regard.waiting(self.json_ops, self.key):
            lines.append(f"What it has on the way for them, once {when_words(deed, self.json_ops)}: {sentence(deed['consequence'])}")
        if new := regard.to_weigh(self.json_ops, self.key):
            lines += ["New to it since it last judged them:" if "standing" in before else "It has never judged them. What it knows of them"
                      + (" (some of it may be in that number already)" if value else "") + ":", *self._by_day(new, self._aside)]
        return lines

    def _scale(self, found: dict[str, Any], value: int) -> list[str]:
        """The number, what it means in this world, and how such things are weighed here."""
        import rule_counter
        import rule_time
        import world_rules
        (low, high), rate = found["range"], rule_time.rate_of(found, world_rules.entry(self.json_ops, found, self.id))
        return [f"{self.player} is the player's character. How it regards them: {signed(value)}, from {low} (an enemy) over 0 (a stranger) "
                f"to {signed(high)} (one of its own)." + (f" Left alone, that moves by itself: {rule_time.describe(rate)}." if rate else ""),
                *(f"  In this world, {label}: {r['text']}" for label, r in rule_counter.outcomes(found)),
                *(f"  For example: {c['case']} → {c['then']}" for c in found.get("cases") or [] if world_rules.written(c))]

    def _now(self) -> list[str]:
        return [*self._time(), *self._turns()]

    def _turns(self) -> list[str]:
        """What it is asked for: a plan, if it has none, to judge the character, the turns to decide, if
        it isn't one, and a job."""
        import faction_rules
        import regard
        from faction_plan import own
        from time_stops import stamp
        turns = faction_rules.turns_of(self.json_ops, self.key)
        plan = [] if own(self.json_ops, self.key) else ["It needs a plan. That comes first, before anything else."]
        job = self.key in faction_rules.jobs_owed(self.json_ops)
        if self.player and regard.judges(self.json_ops, self.key):
            plan.append(f"It judges {self.player} now, by what is new" + (", before its turns." if turns else "."))
        elif (turns or job) and regard.standing(self.json_ops, self.key) is not None and regard.to_weigh(self.json_ops, self.key):
            plan.append(f"If what is new about {self.player} changes how it regards them, it judges them too.")
        if len(turns) > 1:
            when = ", ".join(stamp(datetime.strptime(at, STORED_FORMAT)) if at else "?" for at in turns)
            lines = [f"Time has gone by. It has {len(turns)} turns to decide, one action each, in this order: {when}."]
        else:
            lines = ["It has one turn to decide."] if turns and (job or plan) else [] if turns or job else [
                "It has no turn to decide at the moment."]
        return plan + lines + ([f"It has a job to give to {self.player or 'the character'}, the player's character."] if job else [])


def signed(value: int) -> str:
    return f"{value:+d}" if value else "0"


def rough(value: int) -> str:
    """How strong a faction looks from outside."""
    words = ((1, "hardly any"), (3, "weak"), (5, "middling"), (7, "strong"))
    return next((word for most, word in words if value <= most), "overwhelming")


def mind(json_ops, name: str) -> str:
    """The view as text: of an NPC by name, or of `faction:<id>`."""
    view = Faction(json_ops, name) if name.startswith("faction:") else Person(json_ops, f"npc:{name}")
    return "\n".join(view.lines())
