#!/usr/bin/env python3
"""Shared entity-name normalization + alias-aware resolution.

Runtime entity lookups (npcs/locations/plots) are exact-match by key, so any
title / case / parenthetical drift in a cross-reference becomes a broken link
(e.g. a plot referencing "Captain Vane" when the NPC key is "Vane").

`normalize_entity_name()` canonicalizes a name (lowercase, fold diacritics, drop
parentheticals, drop punctuation, strip leading honorifics). `resolve_entity_name()`
matches a query against a set of entity keys in increasing looseness: exact ->
case-fold -> explicit aliases -> normalized equality -> a location's own name
within its site, when unique. Used by entity_manager and world_ids.

`list_order()` and `surname_order()` are the order names stand in when they are listed:
places and factions, and NPCs.
"""

import re
import unicodedata

# Leading honorifics/titles stripped during normalization.
_TITLES = {
    "princess", "prince", "king", "queen", "mistress", "master",
    "lord", "lady", "sir", "dame", "mr", "mrs", "ms", "dr", "doctor",
    "captain", "lieutenant", "sergeant", "general", "admiral",
    "the", "saint", "st",
}
# Titles that are words of their own too ("Judge Street", "the Warden"): they go only where a
# first and a last name are left ("Deputy Commander Lucan Feyre" is Lucan Feyre).
_RANKS = {
    "agent", "aunt", "auntie", "bishop", "brother", "cardinal", "chairman", "chief", "colonel", "commandant",
    "commander", "commissioner", "constable", "corporal", "councillor", "councilor", "counsellor", "deacon",
    "deputy", "detective", "director", "father", "governor", "inspector", "judge", "madam", "madame", "magistrate",
    "major", "marshal", "mayor", "minister", "miss", "mister", "mother", "officer", "pastor", "president", "professor",
    "prof", "reverend", "secretary", "senator", "sheriff", "sister", "superintendent", "uncle", "warden",
}

_PAREN_RE = re.compile(r"\([^)]*\)")
_NONWORD_RE = re.compile(r"[^\w\s]")


def _fold(name: str) -> str:
    """Lowercase, without accents."""
    return "".join(c for c in unicodedata.normalize("NFKD", name.lower())
                   if not unicodedata.combining(c))


def list_order(name: str) -> str:
    """The sort key of a place's or a faction's name in a list: a leading "The" doesn't
    count."""
    return _fold(name).removeprefix("the ")


def surname_order(name: str) -> tuple[str, str]:
    """The sort key of an NPC's name in a list: the last word first, so that a title
    doesn't decide ("Sergeant Ada Zell" under Z) and a family stands together."""
    words = _PAREN_RE.sub(" ", _fold(name)).split()
    return (words[-1] if words else ""), _fold(name)


def normalize_entity_name(name: str) -> str:
    """Canonicalize an entity name for loose matching.

    Lowercases, folds diacritics, removes parentheticals and punctuation, strips
    leading titles. Returns "" for empty/None or a name that is nothing but titles.
    """
    tokens = _words(name)
    while tokens and tokens[0] in _TITLES:
        tokens.pop(0)
    bare = _without_titles(tokens)
    return " ".join(bare if len(bare) > 1 else tokens)


def _words(name: str) -> list[str]:
    return _NONWORD_RE.sub(" ", _PAREN_RE.sub(" ", _fold(name or ""))).split()


def _without_titles(words: list[str]) -> list[str]:
    start = next((n for n, word in enumerate(words) if word not in _TITLES and word not in _RANKS), len(words))
    return words[start:]


def aliases_of(data, aliases_key="aliases"):
    """An entity's aliases: a place's `aliases`, or an NPC sheet's identity.aliases."""
    if not isinstance(data, dict):
        return []
    found = data.get(aliases_key)
    if found is None and isinstance(data.get("identity"), dict):
        found = data["identity"].get(aliases_key)
    return [a for a in found or [] if a]


def resolve_entity_name(query, entities, aliases_key="aliases"):
    """Resolve a query string to an actual key in `entities`.

    Args:
        query: the name to resolve (may carry titles/parens/wrong case).
        entities: dict of {key: data} (data may carry an `aliases` list).
        aliases_key: entity field holding alternate names.

    Resolution order: exact -> case-insensitive -> explicit aliases ->
    normalized equality. Returns the actual key, or None if unresolved.
    A query that normalizes to "" (pure titles) never matches via normalization.
    """
    if query is None:
        return None

    keys = list(entities)

    # 1. exact
    if query in keys:
        return query

    # 2. case-insensitive exact
    q_lower = query.lower()
    for k in keys:
        if k.lower() == q_lower:
            return k

    q_norm = normalize_entity_name(query)

    # 3. explicit aliases on the entity
    for k in keys:
        data = entities[k]
        if isinstance(data, dict):
            for a in aliases_of(data, aliases_key):
                if a.lower() == q_lower or (q_norm and normalize_entity_name(a) == q_norm):
                    return k

    # 4. normalized equality (skip when query is pure titles -> "")
    if q_norm:
        for k in keys:
            if normalize_entity_name(k) == q_norm:
                return k

    return _in_a_site(keys, q_lower, q_norm) or _by_title(query, entities, aliases_key)


def _by_title(query: str, entities, aliases_key: str):
    """Someone by a title and an alias ("Commander Feyre" for Deputy Commander Lucan Feyre, called
    Feyre), when only one has both; else None."""
    words = _words(query)
    title, bare = [w for w in words if w in _TITLES or w in _RANKS], " ".join(_without_titles(words))
    found = [k for k, data in entities.items() if title and bare and set(title) <= set(_words(k))
             and bare in [normalize_entity_name(a) for a in (aliases_of(data, aliases_key) if isinstance(data, dict) else [])]]
    return found[0] if len(found) == 1 else None


def _in_a_site(keys, q_lower: str, q_norm: str):
    """A location in a site by its own name ("Ilaria's Room" for "The Saffron
    House#Ilaria's Room", sites.py), when only one location has it; else None."""
    inside = [k for k in keys if "#" in k
              and ((own := k.split("#", 1)[1].strip()).lower() == q_lower
                   or (q_norm and normalize_entity_name(own) == q_norm))]
    return inside[0] if len(inside) == 1 else None


