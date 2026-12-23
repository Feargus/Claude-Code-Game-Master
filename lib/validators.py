#!/usr/bin/env python3
"""The check of a new name (a person, a place)."""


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
