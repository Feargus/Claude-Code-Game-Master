"""Whether anything got lost: the story as it was told, against what is on record.

The GM records what happens while it is told. What it misses is mostly what has changed for good: a
place still described with the lake that was drained, somebody's old post, a fact that says how
something stands though it doesn't any more. So the agent `scribe` (.claude/agents/scribe.md) reads
the story as the player read it, `story.md` in the campaign's folder (.claude/hooks/story.py writes
it along), and beside it what is on record of all that comes up in it (`view`, gm-session.sh story).

It changes nothing itself. It answers with what got lost, each with the command that puts it right,
and the GM runs those that are right: the GM knows more than was told, and the scribe can be wrong.
Plots, clocks and what waits aren't its business: the GM goes through those with every turn of the
story (CLAUDE.md, The plot check).

It is asked when a session ends, if there are NEW turns or more that nobody has looked through, else
the next time (`do_line`). `done` marks how far it has come: `looked_through` in campaign-overview.json.
"""

from pathlib import Path
from typing import Any

import facts as fact_file
import sheet as sheet_mod
from cast import Cast

MESSAGE = "Look whether anything got lost."
NEW = 10                    # turns: fewer aren't worth the reading
PART = 90_000               # characters: Claude Code cuts an output that is longer than 100,000
FACTS = 300                 # at most, the newest of those that concern what comes up


def _story(json_ops) -> Path:
    return Path(json_ops.world_state_dir) / "story.md"


def _mark(json_ops) -> dict[str, int]:
    """How far the story has been looked through: {"story": characters, "facts": the newest one's number}."""
    return (json_ops.load_json("campaign-overview.json") or {}).get("looked_through") or {}


def unread(json_ops) -> str:
    """What has been told since then; all of it, if the player has shortened the file."""
    path, read = _story(json_ops), _mark(json_ops).get("story", 0)
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return text[read if read <= len(text) else 0:]


def turns(text: str) -> int:
    """How often the player has typed something."""
    lines = ["", *text.splitlines()]
    return sum(line.startswith(">") and not before.startswith(">") for before, line in zip(lines, lines[1:], strict=False))


def do_line(json_ops, when: str) -> list[str]:
    """The [DO] that asks for the agent, if there is enough to look through."""
    return [f"[DO] {when}: ask the agent `scribe`, \"{MESSAGE}\", in one message with any other agent you ask now. It compares the "
            f"story with the records, and answers with what got lost, each with its command: run those that are right, all in one "
            f"call, and leave out what you know better."] if turns(unread(json_ops)) >= NEW else []


def done(json_ops) -> int:
    """All that has been told is looked through. Returns how many turns that was."""
    new, overview, path = turns(unread(json_ops)), json_ops.load_json("campaign-overview.json") or {}, _story(json_ops)
    told = len(path.read_text(encoding="utf-8")) if path.is_file() else 0
    json_ops.save_json("campaign-overview.json", {**overview, "looked_through": {"story": told, "facts": fact_file.newest(json_ops)}})
    return new


# ---------- what the agent reads ----------

class Records(Cast):
    """What is on record of everything that comes up in a stretch of the story: the places with all
    their rooms, the people, the character, the facts that concern them or are new, and what is
    still to come. Nothing sealed: the GM couldn't put that right either."""

    IDS = True                  # what it corrects, it names by its id

    def __init__(self, json_ops, text: str):
        import sites
        from world_ids import WorldIds
        super().__init__(json_ops)
        self.places = json_ops.load_json("locations.json") or {}
        named = set(WorldIds(json_ops).mentioned(text))
        heads = {line.partition(" · ")[0].strip() for line in text.splitlines() if " · " in line}      # each reply ends with one
        came_up = {sites.site_of(k) for k in self.places if f"location:{k}" in named or sites.own_name(k) in heads}
        self.here = [k for k in self.places if sites.site_of(k) in came_up]
        self.who = [name for name in self.npcs if f"npc:{name}" in named]
        self.concerns = {*named, *(f"location:{k}" for k in self.here)} - {"player"}

    def lines(self) -> list[str]:
        me = self.json_ops.load_json("character.json") or {}
        parts = [["The character:", *self._sheet(self.player, me)],
                 ["The places:", *(line for name in self.here for line in self._place_on_record(name))],
                 ["The people:", *(line for name in self.who for line in self._sheet(name, self.npcs[name]))],
                 ["The factions:", *(f"- {row.get('name', fid)}: {row.get('description', '')}" for fid, row in self.factions.items()
                                     if f"faction:{fid}" in self.concerns)], self._words(), self._known_facts(), self._to_come()]
        return [line for part in parts if len(part) > 1 for line in [*part, ""]][:-1]

    def _sheet(self, name: str, sheet: dict[str, Any]) -> list[str]:
        import body
        sides = {fid: row.get("name", fid) for fid, row in self.factions.items()}
        return [f"- {name}", *(f"    {line}" for line in [*sheet_mod.describe(sheet, sides, skip=("progress",)), *body.on_record(sheet)])]

    def _place_on_record(self, name: str) -> list[str]:
        import items
        place = self.places[name]
        return [f"- {name}: {place.get('description') or 'no description yet'}",
                *([f"    where: {place['position']}"] if place.get("position") else []), *items.card_lines(place, "    ")]

    def _words(self) -> list[str]:
        import glossary
        return ["The world's own words, each with its meaning on record:", ", ".join(glossary.glossary(self.json_ops)) or "none"]

    def _known_facts(self) -> list[str]:
        """Those that are new, that concern what comes up, or that are about the character alone or nobody."""
        new, fits = _mark(self.json_ops).get("facts", 0), []
        for f in self._facts():
            about = {*(f.get("about") or [])} - {"player"}
            if not (f.get("sealed") or fact_file.is_state(f)) and (
                    fact_file.number(f) > new or not about or self.concerns & {*about, f.get("at")}):
                fits.append(f)
        more = f" (the newest {FACTS} of {len(fits)}; for older ones ask by meaning)" if len(fits) > FACTS else ""
        return [f"The facts, oldest first{more}:", *self._by_day(sorted(fits, key=fact_file.number)[-FACTS:], self._beside)]

    def _to_come(self) -> list[str]:
        """What is planned or due: shown so that it isn't called missing, the GM keeps it up itself."""
        from consequence_manager import sentence, when_words
        waits = (self.json_ops.load_json("consequences.json") or {}).get("active", [])
        return ["What is planned or still to come, which the GM keeps up itself:", *self._plots()[1:],
                *(f"- When {when_words(c, self.json_ops)}: {sentence(c['consequence'])}" for c in waits if not (c.get("fired") or c.get("sealed")))]


def _parts(json_ops, text: str) -> list[str]:
    """What the agent reads, cut between lines into pieces that Claude Code hands over whole."""
    whole = "\n".join(["THE STORY since it was last looked through. After > stands what the player typed; the rest is what they read.",
                       "", text, "", "WHAT IS ON RECORD now of what comes up in it. Some of it the character doesn't know: that is as it "
                       "should be.", "", *Records(json_ops, text).lines()])
    parts, size = [[]], 0
    for line in whole.split("\n"):
        if size + len(line) > PART and parts[-1]:
            parts.append([])
            size = 0
        parts[-1].append(line)
        size += len(line) + 1
    return ["\n".join(part) for part in parts]


def view(json_ops, part: int = 1) -> str:
    """One part of what the agent reads, and how it goes on."""
    text = unread(json_ops).strip()
    if not turns(text):
        return "Nothing has been told since the story was last looked through. Answer that nothing got lost."
    parts = _parts(json_ops, text)
    if not 1 <= part <= len(parts):
        raise ValueError(f"There {'is one part' if len(parts) == 1 else f'are {len(parts)} parts'}, no part {part}.")
    on = f"Go on: bash tools/gm-session.sh story {part + 1}" if part < len(parts) else \
        "That is all. With your list ready: bash tools/gm-session.sh story done"
    return "\n".join([*([f"Part {part} of {len(parts)}.", ""] if len(parts) > 1 else []), parts[part - 1], "", on])


def add_command(sub) -> None:
    p = sub.add_parser("story", run=_cmd_story, help="the new part of the story, with what is on record of it, for the agent `scribe`", description=(
        "What has been told since the story was last looked through, as the player read it, and what is on record of all that "
        "comes up in it. Read by the agent `scribe`, who looks whether anything got lost, never by you: you know it."))
    p.add_argument("part", nargs="?", default="1", metavar="part|done", help="which part, if there are several; done: all of it is looked through")


def _cmd_story(args) -> None:
    from campaign_manager import active_files
    ops = active_files()
    if args.part == "done":
        print(f"[SUCCESS] Looked through: {done(ops)} turns")
    elif args.part.isdigit():
        print(view(ops, int(args.part)))
    else:
        raise ValueError(f"\"{args.part}\" is neither the number of a part nor done.")
