"""The world bible: what a world is and how it is told (world-bible.json).

    {"name": "Saltmere",
     "premise": "...",       what the world is, in a few sentences: where, who lives there,
                             how much magic or chrome there is
     "genre_bend": "...",    what sets it apart from its genre, in a sentence or two
     "tone": "...", "themes": ["..."],
     "voice": {"narration": "second person, present tense", "style": "...",
               "sample_passages": ["..."]},
     "glossary": {"a low": {"description": "..."}},    the world's own words (glossary.py)
     "currency": "tallies",  its word for money, plural; without it, credits
     "packages": ["world-dystopia", "system-firearms"]}    what it plays with (packages.py);
                             without it, all that a cyberpunk world has

/new-game and /import write it with `gm-bible.sh write`, some of the fields or all of
them. The brief shows what the world is, and its voice, at the start of every session
(brief.py). The factions, the places and the world's own rules are records of their own:
factions.json, locations.json, ruleset.json.

An imported book is told in its author's voice: in a campaign with a book's text, only
the sample passages that are in the book word for word are kept (book_bible.verbatim).
"""

from typing import Any

import packages
import world_rules
from book_bible import verbatim
from campaign_manager import CampaignManager
from json_ops import JsonOperations

FILE = "world-bible.json"
TEXTS = ("name", "premise", "genre_bend", "tone")                # a text each
FIELDS = (*TEXTS, "themes", "voice", "glossary", "currency", "packages")     # what `write` takes
VOICE = ("narration", "style", "sample_passages")
DEFAULT_CURRENCY = "credits"


class BibleError(ValueError):
    """A bible that can't be written or shown. The message says how to fix it."""


def lacking(bible: dict[str, Any]) -> list[str]:
    """What a world needs before play and this bible doesn't have yet (the glossary and
    the currency can wait)."""
    voice = bible.get("voice")
    return [key for key in (*TEXTS, "themes") if not bible.get(key)] + (
        [] if isinstance(voice, dict) and voice.get("style") else ["voice.style"])


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _are_texts(value: Any) -> bool:
    return isinstance(value, list) and all(_is_text(v) for v in value)


def problems(bible: dict[str, Any]) -> list[str]:
    """What is wrong with the fields a bible has, each with what it should be. One it
    doesn't have, or has empty, is `lacking`."""
    found = [f"{key} is a text" for key in TEXTS if not isinstance(bible.get(key, ""), str)]
    if not _are_texts(bible.get("themes", [])):
        found.append('themes is a list of texts: ["...", "..."]')
    found += _voice_problems(bible.get("voice", {}))
    if "glossary" in bible:
        from glossary import check_entries
        found += check_entries(bible["glossary"])
    if "currency" in bible and not _is_text(bible["currency"]):
        found.append('currency is the word for the money, plural ("tallies", "gold pieces")')
    return found + (packages.problems(bible["packages"]) if "packages" in bible else [])


def _voice_problems(voice: Any) -> list[str]:
    if not isinstance(voice, dict):
        return [f"voice is an object: {', '.join(VOICE)}"]
    found = [f"voice has no '{key}' (it has {', '.join(VOICE)})"
             for key in voice if key not in VOICE]
    if "narration" in voice and not _is_text(voice["narration"]):
        found.append('voice.narration is the person and tense the story is told in '
                     '("second person, present tense")')
    if not isinstance(voice.get("style", ""), str):
        found.append("voice.style is a text")
    if not _are_texts(voice.get("sample_passages", [])):
        found.append('voice.sample_passages is a list of texts: ["...", "..."]')
    return found


def currency(json_ops) -> str:
    """The world's word for its money, plural (the bible's `currency`): what every
    amount is shown in. The data and the commands keep calling it credits
    (`possessions.credits`, `gm-player.sh credits`)."""
    bible = json_ops.load_json(FILE) or {}
    word = bible.get("currency") if isinstance(bible, dict) else None
    return word.strip() if _is_text(word) else DEFAULT_CURRENCY


class WorldBible:
    """The active campaign's world bible."""

    def __init__(self, world_state_dir: str | None = None):
        self.campaign_dir = CampaignManager(world_state_dir or "world-state").get_active_campaign_dir()
        self.json_ops = JsonOperations(str(self.campaign_dir))
        self.bible = self.json_ops.load_json(FILE) or {}

    def exists(self) -> bool:
        return bool(self.bible)

    def voice(self) -> dict[str, Any]:
        return self.bible.get('voice', {})

    def write(self, fields: dict[str, Any]) -> list[str]:
        """Write the given fields; the others stay, and so do the other entries of `voice`
        and `glossary`. Returns the sample passages left out because they aren't in the
        campaign's book word for word. Raises BibleError, and writes nothing, for a field
        there isn't or one that is wrong."""
        if not isinstance(fields, dict) or not fields:
            raise BibleError(f"Give the bible as an object with these fields: {', '.join(FIELDS)}.")
        strange = [key for key in fields if key not in FIELDS]
        if strange:
            raise BibleError(
                f"The bible has no field '{strange[0]}'. It has: {', '.join(FIELDS)}. The "
                f"factions, the places and the world's own rules are records of their own "
                f"(gm-faction.sh create, gm-location.sh add, gm-rule.sh define). Nothing "
                f"was written.")
        bible = {**self.bible, **fields}
        for key in ("voice", "glossary"):
            old, new = self.bible.get(key), fields.get(key)
            if isinstance(old, dict) and isinstance(new, dict):
                bible[key] = {**old, **new}
        if found := problems(bible):
            raise BibleError(f"{'; '.join(found)}. Nothing was written.")
        left_out = self._keep_the_books_words(bible) if "sample_passages" in fields.get("voice", {}) else []
        self.json_ops.save_json(FILE, bible)
        self.bible = bible
        return left_out

    def _keep_the_books_words(self, bible: dict[str, Any]) -> list[str]:
        """In a campaign with a book's text, keep only the sample passages that are in it;
        returns the others."""
        source = self.campaign_dir / "source" / "current-document.txt"
        if not source.exists():
            return []
        given = bible["voice"]["sample_passages"]
        kept = verbatim(given, source.read_text(encoding="utf-8", errors="replace"))
        bible["voice"] = {**bible["voice"], "sample_passages": kept}
        return [p for p in given if p.strip() not in kept]

    def _faction_names(self) -> list[str]:
        """The names of the campaign's factions (factions.json)."""
        import factions
        return [f.get('name', fid) for fid, f in factions.load(self.json_ops).items()]

    def review_summary(self) -> dict[str, Any]:
        """What the player approves before play: what the world is, how it is told, its
        factions and its own rules (the ruleset's, world_rules.py)."""
        return {
            **{key: self.bible.get(key) for key in (*TEXTS, "themes")},
            'narration': self.voice().get('narration'),
            'voice_style': self.voice().get('style'),
            'packages': packages.of(self.campaign_dir),
            'factions': self._faction_names(),
            'rules': [r['name'] for r in world_rules.own_rules(self.json_ops)],
        }


def world_lines(bible: dict[str, Any]) -> list[str]:
    """What the world is, as text: its premise, genre bend, tone and themes. The brief
    shows it, and the player reads it for approval."""
    lines = [f"{label}: {bible[key]}" for label, key in
             (("Premise", "premise"), ("Genre bend", "genre_bend"), ("Tone", "tone")) if bible.get(key)]
    themes = [t for t in bible.get("themes") or [] if str(t).strip()]
    return lines + (["Themes:", *(f"  - {t}" for t in themes)] if themes else [])


def bible_lines(bible: dict[str, Any]) -> list[str]:
    """All of the bible as text: its name, what the world is, its voice, its money and
    its own words."""
    lines = [str(bible.get("name") or "(no name yet)"), *world_lines(bible)]
    voice = bible.get("voice") if isinstance(bible.get("voice"), dict) else {}
    if voice.get("narration"):
        lines.append(f"Narration: {voice['narration']}")
    if voice.get("style"):
        lines.append(f"Voice: {voice['style']}")
    lines += [f"  | {p}" for p in voice.get("sample_passages") or []]
    lines.append(f"Money: {bible['currency'].strip() if _is_text(bible.get('currency')) else DEFAULT_CURRENCY}")
    lines.append(f"Plays with: {', '.join(bible.get('packages', packages.CYBERPUNK)) or 'what every world has'}")
    glossary = bible.get("glossary") if isinstance(bible.get("glossary"), dict) else {}
    if glossary:
        lines.append("The world's own words:")
        lines += [f"  {term}: {(entry or {}).get('description', '')}" for term, entry in glossary.items()]
    return lines


def review_lines(summary: dict[str, Any]) -> list[str]:
    """What to show the player for approval, before play (WorldBible.review_summary)."""
    lines = [str(summary.get("name") or "(no name yet)"), *world_lines(summary)]
    for label, key in (("Narration", "narration"), ("Voice", "voice_style")):
        if summary.get(key):
            lines.append(f"{label}: {summary[key]}")
    for label, key in (("Plays with", "packages"), ("Factions", "factions"), ("The world's own rules", "rules")):
        if summary.get(key):
            lines.append(f"{label}: {', '.join(str(x) for x in summary[key])}")
    return lines


def _cmd_write(wb: WorldBible, args) -> None:
    from cli_output import json_input
    left_out = wb.write(json_input(args.fields, "the bible"))
    print(f"[SUCCESS] Wrote the world bible of {wb.bible.get('name') or 'this campaign'}")
    for passage in left_out:
        print(f"[NOTE] Left out, since the book doesn't have it word for word: \"{passage.strip()}\"")
    if short := lacking(wb.bible):
        print(f"[NOTE] It still lacks: {', '.join(short)}")
    if "packages" not in wb.bible:
        print(f"[CHECK] It doesn't say what it plays with (packages), so it has all that a cyberpunk world has: "
              f"{', '.join(packages.CYBERPUNK)}. Say so, or choose: bash tools/gm-bible.sh write '{{\"packages\": [...]}}'")


def build_parser():
    from cli_output import JSON_AFTER, Parser
    parser = Parser("gm-bible.sh", "the world bible: what the world is and how it is told.", manager=WorldBible)
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser(
        "write", run=_cmd_write, help="write some of its fields or all of them, as JSON; the others stay",
        description="Write the bible, or change some of its fields. A field given replaces the old "
                    "one, but voice and glossary keep their other entries. The output says what is "
                    "still lacking. In a campaign with a book's text, only the sample passages that "
                    "are in it word for word are kept.",
        notes="""gm-bible.sh write <<'EOF'
{"name": "...",
 "premise": "<what the world is: where, who lives there, how much magic or chrome>",
 "genre_bend": "<what sets it apart from its genre>", "tone": "...", "themes": ["..."],
 "voice": {"narration": "second person, present tense", "style": "...", "sample_passages": ["..."]},
 "glossary": {"<term>": {"description": "..."}}, "currency": "<the money, plural>",
 "packages": ["world-dystopia", "system-firearms"]}
EOF
The packages there are, of which a world takes those that fit: """ + ", ".join(packages.there_are()) + ".")
    p.add_argument("fields", nargs="?", metavar="JSON", help=JSON_AFTER)
    sub.add_parser("show", run=_cmd_show, help="all of it, as text")
    sub.add_parser("review", run=_cmd_review, help="what to show the player for approval, with the factions and rules")
    return parser


def _written(wb: WorldBible) -> WorldBible:
    if not wb.exists():
        raise BibleError("This campaign has no world bible yet. Write it: bash tools/gm-bible.sh write")
    return wb


def _cmd_show(wb: WorldBible, _args) -> None:
    print("\n".join(bible_lines(_written(wb).bible)))


def _cmd_review(wb: WorldBible, _args) -> None:
    print("\n".join(review_lines(_written(wb).review_summary())))
