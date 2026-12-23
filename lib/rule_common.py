#!/usr/bin/env python3
"""What the building blocks of a world's rules share (rule_counter.py, rule_plane.py, ...):
the check for a whole number, and the words in a rule's lines that are the same for every
block. Imports nothing of the game's, so every block can import it at the top."""

from typing import Any

HIDDEN = "[HIDDEN: show only its signs]"


def is_int(value) -> bool:
    """A whole number; True and False, which Python counts as 1 and 0, are none."""
    return isinstance(value, int) and not isinstance(value, bool)


def one_holder(rule: dict[str, Any]) -> bool:
    """Whether only the character, or only the world, holds the rule: then its commands
    name no holder."""
    return rule["held_by"] in (["player"], ["world"])


def holder_word(rule: dict[str, Any]) -> str:
    """The holder in a rule's command: ' "<holder>"', or '' when there is only one."""
    return "" if one_holder(rule) else ' "<holder>"'


def if_hidden(known: bool) -> str:
    """After a value: ' [HIDDEN: show only its signs]', or '' when the player knows it."""
    return "" if known else f" {HIDDEN}"


def hidden_word(rule: dict[str, Any]) -> str:
    """In a rule's first line: '; [HIDDEN: show only its signs]', or '' for a known one."""
    return "" if rule.get("known", True) else f"; {HIDDEN}"
