#!/usr/bin/env python3
"""The checks of a new name: of a person or a place, and the short one of what commands,
triggers and facts point at (a plot, a clock, a world rule, a term, an item)."""

WORDS, CHARS = 4, 40
SHORT = f"short, one to four words, at most {CHARS} characters, without a colon"


def short_name(raw) -> str:
    """A short name, tidied (single spaces), or '' if it isn't one (SHORT)."""
    name = " ".join(str(raw or "").split())
    return name if ":" not in name and len(name.split()) <= WORDS and len(name) <= CHARS else ""


class Validators:
    """Input validation for the GM system."""

    @staticmethod
    def validate_name(name: str) -> tuple[bool, str | None]:
        """A name for a person or place: letters of any alphabet (Kostić, Inês),
        digits, spaces, hyphens, apostrophes and full stops (Dr. Strand).
        No colon: it separates the kind from the name in an id (npc:<name>).
        Returns: (is_valid, error_message)
        """
        if not name or not name.strip():
            return False, "Name cannot be empty"
        if len(name) > 100:
            return False, "Name too long (max 100 characters)"
        bad = sorted({c for c in name if not (c.isalnum() or c.isspace() or c in "-'’.")})
        if bad:
            return False, (f"Invalid name '{name}': it can't contain {' '.join(bad)}. Use letters, "
                           "numbers, spaces, hyphens, apostrophes and full stops.")
        return True, None
