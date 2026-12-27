"""Names may use any alphabet's letters and full stops, never a colon (it
separates the kind from the name in an id)."""

from validators import name_error


def test_accents_and_titles_are_names():
    for name in ("Mirela Kostić", "Inês Ferreira-Lund", "Dr. Imelda Strand", "O'Brien", "Søren"):
        assert name_error(name) == "", name


def test_colon_and_odd_signs_are_refused():
    assert ":" in name_error("npc:Mirela")
    assert name_error("Mirela (boss)") and name_error("  ")
