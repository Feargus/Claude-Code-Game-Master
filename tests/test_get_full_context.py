"""Characterization tests for SessionManager.get_full_context — seam #1.

These snapshot the CURRENT (post-cleanup) behavior so later reimagining tickets
(story-spine-context, untruncate-campaign-rules, ...) can change it deliberately
and see exactly what moved. They also lock in the consequence-display fix.
"""

from lib.session_manager import SessionManager


def _context(dcc_world):
    ctx = SessionManager(dcc_world).get_full_context()
    assert isinstance(ctx, str) and ctx, "get_full_context must return a non-empty string"
    return ctx


def test_context_includes_active_character(dcc_world):
    assert "Tandy" in _context(dcc_world)


def test_a_consequence_in_no_plot_is_listed_there(dcc_world):
    from lib.consequence_manager import ConsequenceManager
    cid = ConsequenceManager(dcc_world).add_consequence("The bouncer remembers", "Carl comes back")
    ctx = _context(dcc_world)
    assert "--- IN NO PLOT ---" in ctx
    assert f"  {cid[:4]} waits for: Carl comes back.\n    Then: The bouncer remembers." in ctx


def test_pending_consequences_render_real_text_not_unknown(dcc_world):
    """Regression guard for the consequence-display bug.

    The pre-cleanup code iterated the wrong structure and read non-existent
    fields, so every consequence rendered as 'Unknown' (or the section showed
    '(none)'). Real consequence text must appear and the 'Unknown' sentinel
    must not.
    """
    ctx = _context(dcc_world)
    assert any(name in ctx for name in ("Squeeks", "Nightstalker", "Mongo", "Sheol")), (
        "expected at least one real DCC consequence to surface"
    )
    # The bug rendered each consequence as "[id] Unknown -> triggers: ...".
    assert "Unknown -> triggers" not in ctx


def test_the_brief_lists_only_consequences_a_fact_triggers(dcc_world):
    """The scripts fire the rest themselves and print them then; one that fired and
    isn't resolved comes back when time passes (test_time.py), not in the brief."""
    from lib.consequence_manager import ConsequenceManager
    cm = ConsequenceManager(dcc_world)
    cm.add_consequence(
        "The bouncer remembers", "when Carl is back at the club",
        triggers=[{"type": "on_location", "match": "Floor 2 Junction"},
                  {"type": "on_npc", "match": "Mordecai"}])
    fired = cm.add_consequence("The alarm wakes the floor", "someone trips the wire",
                               trigger_type="on_fact", match="someone trips the wire")
    cm.fire(fired, reason="Carl did")
    ctx = _context(dcc_world)
    assert "The bouncer remembers" not in ctx and "The alarm wakes the floor" not in ctx


def test_the_location_card_lists_no_consequences(dcc_world):
    """One waiting here fires by itself on a move; one that fired comes back when
    time passes."""
    from pathlib import Path

    from lib.cards import Cards
    from lib.consequence_manager import ConsequenceManager
    from lib.json_ops import JsonOperations
    ops = JsonOperations(str(Path(dcc_world) / "campaigns" / "dungeon-crawler-carl"))
    cm = ConsequenceManager(dcc_world)
    cid = cm.add_consequence("Hekla's patrol arrives", "Carl comes back here",
                             triggers=[{"type": "on_location", "match": "Warehouse Street Level"}])
    assert "Hekla's patrol arrives" not in "\n".join(Cards(ops).location_card("Warehouse Street Level"))
    cm.fire(cid, reason="Carl came back")
    assert "Hekla's patrol arrives" not in "\n".join(Cards(ops).location_card("Warehouse Street Level"))
