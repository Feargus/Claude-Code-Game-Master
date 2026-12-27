"""The checks of a new name: of a person or a place, and the short one of what commands,
triggers and facts point at (a plot, a clock, a world rule, a term, an item). And the error
that says all that is wrong at once."""

import re

WORDS, CHARS = 4, 40
SHORT = f"short, one to four words, at most {CHARS} characters, without a colon"


def short_name(raw) -> str:
    """A short name, tidied (single spaces), or '' if it isn't one (SHORT)."""
    name = " ".join(str(raw or "").split())
    return name if ":" not in name and len(name.split()) <= WORDS and len(name) <= CHARS else ""


def refused(errors, outcome: str = "") -> ValueError:
    """An error for all of `errors`, each a sentence, and what came of it: "Nothing was recorded." That
    takes the place of what they say themselves of what came of it."""
    said = [" ".join(str(e).split()) for e in errors if e]
    if outcome:
        said = [re.sub(r"\s*Nothing (?:was|of|from)\b[^.]*\.$", "", e) for e in said] + [outcome]
    return ValueError(" ".join(e if re.search(r"[.!?]\)?$", e) else f"{e}." for e in dict.fromkeys(said)))


def name_error(name: str) -> str:
    """Why this is no name for a person or place, or ''. A name has letters of any alphabet (Kostić,
    Inês), digits, spaces, hyphens, apostrophes and full stops (Dr. Strand). No colon: it separates
    the kind from the name in an id (npc:<name>)."""
    if not name or not name.strip():
        return "Name cannot be empty"
    if len(name) > 100:
        return "Name too long (max 100 characters)"
    bad = sorted({c for c in name if not (c.isalnum() or c.isspace() or c in "-'’.")})
    return (f"Invalid name '{name}': it can't contain {' '.join(bad)}. Use letters, numbers, spaces, hyphens, "
            f"apostrophes and full stops.") if bad else ""
