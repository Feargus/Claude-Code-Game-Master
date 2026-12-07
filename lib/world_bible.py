#!/usr/bin/env python3
"""
The Book Bible — the structured fidelity spine of a world.

world-bible.json is what makes "playing Dune" feel unmistakably like Dune rather
than d20-fantasy-in-a-desert. It captures VOICE, TONE, THEMES, (the FACTIONS
and their ties are in factions.json), GEOGRAPHY (as a place graph), and TIMELINE, and is the canonical spine loaded at session start. The import pipeline
(import-longcontext-read) auto-drafts it; here we define + validate the shape and
ship a hand-authored DCC bible to prove it.
"""

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import world_rules
from campaign_manager import CampaignManager
from json_ops import JsonOperations

_REQUIRED = ('name', 'voice', 'tone', 'themes', 'geography')   # factions: factions.json


def _is_graph(g: Any) -> bool:
    return isinstance(g, dict) and isinstance(g.get('nodes'), list) and isinstance(g.get('edges'), list)


def validate_bible(bible: dict[str, Any]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not isinstance(bible, dict):
        return False, ['world-bible must be an object']
    for key in _REQUIRED:
        if key not in bible:
            errors.append(f'missing required key: {key}')
    if not isinstance(bible.get('themes', []), list):
        errors.append('themes must be a list')
    if 'geography' in bible and not _is_graph(bible['geography']):
        errors.append('geography must be a graph {nodes:[], edges:[]}')
    voice = bible.get('voice')
    if voice is not None and not isinstance(voice, dict):
        errors.append('voice must be an object (narration/style/sample_passages)')
    elif voice and 'narration' in voice and not (isinstance(voice['narration'], str)
                                                 and voice['narration'].strip()):
        errors.append('voice.narration is the person and tense the story is told in '
                      '("second person, present tense")')
    if 'glossary' in bible:
        from glossary import check_entries
        errors.extend(check_entries(bible['glossary']))
    if 'currency' in bible and not (isinstance(bible['currency'], str)
                                    and bible['currency'].strip()):
        errors.append('currency is the word for the money, plural ("tallies", "gold pieces")')
    return (len(errors) == 0), errors


DEFAULT_CURRENCY = "credits"


def currency(json_ops) -> str:
    """The world's word for its money, plural (the bible's `currency`): what every
    amount is shown in. The data and the commands keep calling it credits
    (`possessions.credits`, `gm-player.sh credits`)."""
    bible = json_ops.load_json("world-bible.json") or {}
    word = bible.get("currency") if isinstance(bible, dict) else None
    return word.strip() if isinstance(word, str) and word.strip() else DEFAULT_CURRENCY


class WorldBible:
    """Loads + exposes a campaign's world-bible.json."""

    def __init__(self, world_state_dir: str = None):
        base = world_state_dir or "world-state"
        cm = CampaignManager(base)
        self.campaign_dir = cm.get_active_campaign_dir()
        self.json_ops = JsonOperations(str(self.campaign_dir))
        self.bible = self.json_ops.load_json("world-bible.json") or {}

    def exists(self) -> bool:
        return bool(self.bible)

    def validate(self) -> tuple[bool, list[str]]:
        return validate_bible(self.bible)

    def voice(self) -> dict[str, Any]:
        return self.bible.get('voice', {})

    def geography(self) -> dict[str, Any]:
        return self.bible.get('geography', {'nodes': [], 'edges': []})

    # --- draft-then-confirm gate ---
    def is_confirmed(self) -> bool:
        """A newly-drafted bible is `confirmed: false` until a human approves it.

        A bible without the flag (written by /new-game, or by hand) counts as
        confirmed, so the gate only blocks a world drafted from a book.
        """
        return bool(self.bible.get('confirmed', True))

    def confirm(self) -> bool:
        """Mark the drafted world approved + persist."""
        self.bible['confirmed'] = True
        return self.json_ops.save_json("world-bible.json", self.bible)

    def _faction_names(self) -> list[str]:
        """The names of the campaign's factions (factions.json)."""
        import factions
        return [f.get('name', fid) for fid, f in factions.load(self.json_ops).items()]

    def review_summary(self) -> dict[str, Any]:
        """The human-facing draft to review before play (voice, factions, the world's
        own rules: those are the ruleset's, world_rules.py)."""
        return {
            'name': self.bible.get('name'),
            'tone': self.bible.get('tone'),
            'narration': self.voice().get('narration'),
            'voice_style': self.voice().get('style'),
            'themes': self.bible.get('themes', []),
            'factions': self._faction_names(),
            'rules': [r['name'] for r in world_rules.own_rules(self.json_ops)],
            'confirmed': self.is_confirmed(),
        }


def bible_lines(bible: dict[str, Any]) -> list[str]:
    """The world bible as text, to read and to show the player for approval: its
    name, tone, themes, voice, money, the world's own words and its places."""
    lines = [str(bible.get("name") or "(no name yet)")
             + ("" if bible.get("confirmed", True) else " (a draft, not confirmed yet)")]
    if bible.get("tone"):
        lines.append(f"Tone: {bible['tone']}")
    themes = [t for t in bible.get("themes") or [] if str(t).strip()]
    if themes:
        lines.append("Themes:")
        lines += [f"  - {t}" for t in themes]
    voice = bible.get("voice") if isinstance(bible.get("voice"), dict) else {}
    if voice.get("narration"):
        lines.append(f"Narration: {voice['narration']}")
    if voice.get("style"):
        lines.append(f"Voice: {voice['style']}")
    lines += [f"  | {p}" for p in voice.get("sample_passages") or []]
    money = bible.get("currency")
    lines.append(f"Money: {money.strip() if isinstance(money, str) and money.strip() else DEFAULT_CURRENCY}")
    glossary = bible.get("glossary") if isinstance(bible.get("glossary"), dict) else {}
    if glossary:
        lines.append("The world's own words:")
        lines += [f"  {term}: {(entry or {}).get('description', '')}" for term, entry in glossary.items()]
    geography = bible.get("geography") if _is_graph(bible.get("geography")) else None
    if geography and geography["nodes"]:
        names = {n.get("id"): n.get("name") or n.get("id") for n in geography["nodes"] if isinstance(n, dict)}
        lines.append("Places: " + ", ".join(str(n) for n in names.values()))
        lines += [f"  {names.get(e.get('from'), e.get('from'))} – {names.get(e.get('to'), e.get('to'))}: "
                  f"{e.get('adjacency', '')}" for e in geography["edges"] if isinstance(e, dict)]
    return lines


def review_lines(summary: dict[str, Any]) -> list[str]:
    """The draft to show the player before play (WorldBible.review_summary)."""
    lines = [f"{summary.get('name') or '(no name yet)'}: "
             f"{'confirmed' if summary.get('confirmed') else 'a draft, not confirmed yet'}"]
    for label, key in (("Tone", "tone"), ("Narration", "narration"), ("Voice", "voice_style")):
        if summary.get(key):
            lines.append(f"{label}: {summary[key]}")
    if summary.get("themes"):
        lines.append("Themes:")
        lines += [f"  - {t}" for t in summary["themes"]]
    for label, key in (("Factions", "factions"), ("The world's own rules", "rules")):
        if summary.get(key):
            lines.append(f"{label}: {', '.join(str(x) for x in summary[key])}")
    return lines


def main():
    from cli_output import Parser, emit_error
    parser = Parser(description="The world bible: check it, show it, confirm it")
    parser.add_argument('action', choices=['validate', 'show', 'review', 'confirm'])
    args = parser.parse_args()

    wb = WorldBible()
    if not wb.exists():
        sys.exit(emit_error("No world-bible.json in this campaign yet: write it first "
                            "(/new-game, Phase B; /import: gm-extract.sh draft-bible)."))
    if args.action == 'validate':
        ok, errs = wb.validate()
        if not ok:
            for error in errs:
                print(f"[ERROR] world-bible.json: {error}", file=sys.stderr)
            sys.exit(1)
        print(f"[SUCCESS] The world bible of {wb.bible.get('name')} is complete")
    elif args.action == 'review':
        # The human-facing draft. A drafted world is `confirmed: false` until the
        # PLAYER approves what this prints — never confirm on their behalf.
        print("\n".join(review_lines(wb.review_summary())))
    elif args.action == 'confirm':
        wb.confirm()
        print(f"[SUCCESS] World bible confirmed: {wb.bible.get('name')}")
    else:
        print("\n".join(bible_lines(wb.bible)))


if __name__ == "__main__":
    main()
