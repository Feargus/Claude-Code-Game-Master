"""A person or place found by the name the GM gave (lib/entity_aliases.py): an alias, another case,
without a title or what stands in brackets."""

from lib.entity_aliases import normalize_entity_name, resolve_entity_name


def test_normalize_strips_title_paren_case():
    assert normalize_entity_name("Captain Vane") == "vane"
    assert normalize_entity_name("Station 435 (End of the Line)") == "station 435"
    assert normalize_entity_name("KING Rust") == "rust"


def test_normalize_folds_diacritics():
    assert normalize_entity_name("Bêlit") == normalize_entity_name("Belit") == "belit"


def test_diacritic_parenthetical_resolves():
    entities = {"Belit": {}}
    assert resolve_entity_name("Bêlit (long qualifier)", entities) == "Belit"


def test_pure_title_normalizes_empty():
    # "King" alone must not collapse onto every titled entity.
    assert normalize_entity_name("King") == ""
    assert normalize_entity_name("The") == ""


def test_captain_vane_resolves_to_vane():
    entities = {"Vane": {}, "Rook": {}, "Wren": {}}
    assert resolve_entity_name("Captain Vane", entities) == "Vane"


def test_someone_is_found_without_their_title_or_by_it_and_an_alias():
    """The story says "Lucan Feyre" and "Commander Feyre". A title that is a word of its own too
    goes only where two names are left: Judge Street is no "Street"."""
    entities = {"Deputy Commander Lucan Feyre": {"identity": {"aliases": ["Feyre"]}}, "Sister Agata Morrow": {}, "Judge Street": {}}
    for name in ("Lucan Feyre", "Commander Lucan Feyre", "Commander Feyre"):
        assert resolve_entity_name(name, entities) == "Deputy Commander Lucan Feyre"
    assert resolve_entity_name("Agata Morrow", entities) == "Sister Agata Morrow"
    assert [resolve_entity_name(name, entities) for name in ("Inspector Feyre", "Street", "Commander")] == [None] * 3


def test_parenthetical_drift_resolves():
    entities = {"Station 435 (End of the Line)": {}, "Desperado Club": {}}
    assert resolve_entity_name("Station 435 (end of line)", entities) == "Station 435 (End of the Line)"
    assert resolve_entity_name("Desperado Club (Station 131)", entities) == "Desperado Club"


def test_explicit_aliases_field():
    entities = {"Captain Vane": {"aliases": ["Vane", "the Old Man"]}, "Rook": {}}
    assert resolve_entity_name("Vane", entities) == "Captain Vane"
    assert resolve_entity_name("the old man", entities) == "Captain Vane"


def test_exact_and_case_paths_still_work():
    entities = {"Rook": {}, "Vane": {}}
    assert resolve_entity_name("Rook", entities) == "Rook"        # exact
    assert resolve_entity_name("rook", entities) == "Rook"        # case-insensitive


def test_pure_title_query_does_not_false_match():
    # "King" must NOT resolve to "King Rust" (would be a wrong link at the table).
    entities = {"King Rust": {}, "Vane": {}}
    assert resolve_entity_name("King", entities) is None


def test_unrelated_query_returns_none():
    entities = {"Vane": {}, "Rook": {}}
    assert resolve_entity_name("Dekker", entities) is None
