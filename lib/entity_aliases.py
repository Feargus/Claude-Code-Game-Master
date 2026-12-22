#!/usr/bin/env python3
"""Shared entity-name normalization + alias-aware resolution.

Runtime entity lookups (npcs/locations/plots) are exact-match by key, so any
title / case / parenthetical drift in a cross-reference becomes a broken link
(e.g. a plot referencing "Princess Donut" when the NPC key is "Donut").

`normalize_entity_name()` canonicalizes a name (lowercase, fold diacritics, drop
parentheticals, drop punctuation, strip leading honorifics). `resolve_entity_name()`
matches a query against a set of entity keys in increasing looseness: exact ->
case-fold -> explicit aliases -> normalized equality -> a location's own name
within its site, when unique. `reuse_existing_key()` is the
import-time variant: resolve, then the longest existing key whose normalized name
is a token-prefix of the query (long descriptive query -> short existing key).
Used by
entity_manager at runtime and by the import integrity gate / connection normalizer
at extract time.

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
    leading title tokens. Returns "" for empty/None or a name that is nothing but titles.
    """
    if not name:
        return ""
    s = _PAREN_RE.sub(" ", _fold(name))
    s = _NONWORD_RE.sub(" ", s)
    tokens = s.split()
    while tokens and tokens[0] in _TITLES:
        tokens.pop(0)
    return " ".join(tokens)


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
        entities: dict of {key: data} (data may carry an `aliases` list) OR an
            iterable of key strings.
        aliases_key: entity field holding alternate names.

    Resolution order: exact -> case-insensitive -> explicit aliases ->
    normalized equality. Returns the actual key, or None if unresolved.
    A query that normalizes to "" (pure titles) never matches via normalization.
    """
    if query is None:
        return None

    if isinstance(entities, dict):
        keys = list(entities.keys())
        data_map = entities
    else:
        keys = list(entities)
        data_map = {}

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
        data = data_map.get(k)
        if isinstance(data, dict):
            for a in aliases_of(data, aliases_key):
                if a.lower() == q_lower or (q_norm and normalize_entity_name(a) == q_norm):
                    return k

    # 4. normalized equality (skip when query is pure titles -> "")
    if q_norm:
        for k in keys:
            if normalize_entity_name(k) == q_norm:
                return k

    return _in_a_site(keys, q_lower, q_norm)


def _in_a_site(keys, q_lower: str, q_norm: str):
    """A location in a site by its own name ("Ilaria's Room" for "The Saffron
    House#Ilaria's Room", sites.py), when only one location has it; else None."""
    inside = [k for k in keys if "#" in k
              and ((own := k.split("#", 1)[1].strip()).lower() == q_lower
                   or (q_norm and normalize_entity_name(own) == q_norm))]
    return inside[0] if len(inside) == 1 else None


def reuse_existing_key(query, entities, aliases_key="aliases"):
    """Canonical key for an import-time reference, or None.

    resolve_entity_name first; if that fails, the longest existing key whose
    normalized name equals the query or is a token-prefix of it — so a
    descriptive phrasing attaches to the node it names rather than becoming a stub.
    """
    key = resolve_entity_name(query, entities, aliases_key)
    if key:
        return key
    q_norm = normalize_entity_name(query)
    if not q_norm:
        return None
    keys = list(entities.keys()) if isinstance(entities, dict) else list(entities)
    best, best_len = None, 0
    for k in keys:
        k_norm = normalize_entity_name(k)
        if (k_norm and (q_norm == k_norm or q_norm.startswith(k_norm + " "))
                and len(k_norm) > best_len):
            best, best_len = k, len(k_norm)
    return best


