"""The brief (SessionManager.get_full_context, gm-session.sh context): which consequences it
lists, and what it cuts."""

import json

from lib.session_manager import SessionManager


def _context(world):
    return SessionManager(world).get_full_context()


def test_context_includes_active_character(dcc_world):
    assert "Tandy" in _context(dcc_world)


def test_a_consequence_in_no_plot_is_listed_there(dcc_world):
    from lib.consequence_manager import ConsequenceManager
    cid = ConsequenceManager(dcc_world).add_consequence("The bouncer remembers", "Carl comes back")
    ctx = _context(dcc_world)
    assert "--- IN NO PLOT ---" in ctx
    assert f"  {cid[:4]} waits for: Carl comes back.\n    Then: The bouncer remembers." in ctx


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


def test_the_brief_cuts_only_the_hidden_facts_of_a_plot(tmp_path):
    """What the character doesn't know of a plot is cut at five, with the command for the
    rest, and of the voice's sample passages three are shown. Plots, terms and consequences
    are all listed."""
    ws = tmp_path / "world-state"
    camp = ws / "campaigns" / "c"
    camp.mkdir(parents=True)
    (ws / "active-campaign.txt").write_text("c")
    for name, payload in {
            "campaign-overview.json": {"campaign_name": "C",
                                       "player_position": {"current_location": "Town Square"}},
            "locations.json": {"Town Square": {}},
            "plots.json": {f"Thread {i}": {"description": f"thread {i}", "kind": "main", "status": "open"}
                           for i in range(8)},
            "facts.json": [{"id": f"f{i}", "fact": f"secret fact {i}", "holders": [], "plots": ["Thread 0"]}
                           for i in range(1, 8)],
            "world-bible.json": {
                "voice": {"style": "terse", "sample_passages": [
                    "The sea remembered.", "The dead walked.", "Night kept the ledger.", "Dawn closed it."]},
                "glossary": {f"term-{i}": {"description": "a word"} for i in range(15)}},
            "consequences.json": {"active": [
                {"id": f"c{i:02d}", "consequence": f"event {i}",
                 "triggers": [{"type": "on_fact", "match": "later"}]} for i in range(12)]}}.items():
        (camp / name).write_text(json.dumps(payload))
    ctx = _context(str(ws))
    assert all(f"Thread {i} (" in ctx for i in range(8))
    assert '+ 2 more: gm-note.sh find --plot "Thread 0" --hidden' in ctx
    assert "secret fact 7" in ctx                            # the five under the plot ...
    assert all(ctx.count(f"secret fact {i}") == 1 for i in range(1, 8))   # ... each printed once
    assert "term-14" in ctx
    assert all(f"c{i:02d} waits for: later.\n    Then: event {i}." in ctx for i in range(12))
    assert "Night kept the ledger." in ctx and "Dawn closed it." not in ctx
