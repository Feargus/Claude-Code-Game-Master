"""The brief (SessionManager.get_full_context, gm-session.sh context): which consequences it
lists, and what it cuts."""

import json

from lib import facts as fact_file
from lib.mind import mind
from lib.session_manager import SessionManager
from lib.time_manager import TimeManager


def _context(world):
    return SessionManager(world).get_full_context()


def test_context_includes_active_character(tithonus):
    assert "Noor Halvorsen" in _context(tithonus)


def test_where_play_stopped_is_the_gms_note_and_no_fact(tithonus):
    """It is there until the story has moved on; those in the scene know nothing of it."""
    session, facts = SessionManager(tithonus), fact_file.load(SessionManager(tithonus).json_ops)
    session.pause("Yusra Lind has asked, and Noor hasn't answered.")
    assert "Where play stopped last time: Yusra Lind has asked, and Noor hasn't answered." in session.get_full_context()
    assert fact_file.load(session.json_ops) == facts and "hasn't answered" not in mind(session.json_ops, "Yusra Lind")
    TimeManager(tithonus).advance(10)
    assert "Where play stopped" not in session.get_full_context()


def test_a_consequence_in_no_plot_is_listed_there(tithonus):
    from lib.consequence_manager import ConsequenceManager
    cid = ConsequenceManager(tithonus).add_consequence("The bouncer remembers", "Solt comes back")
    ctx = _context(tithonus)
    assert "--- IN NO PLOT ---" in ctx
    assert f"  {cid[:4]} waits for: Solt comes back.\n    Then: The bouncer remembers." in ctx


def test_the_brief_lists_only_consequences_a_fact_triggers(tithonus):
    """The scripts fire the rest themselves and print them then; one that fired and
    isn't resolved comes back when time passes (test_time.py), not in the brief."""
    from lib.consequence_manager import ConsequenceManager
    cm = ConsequenceManager(tithonus)
    cm.add_consequence(
        "The bouncer remembers", "when Solt is back at the club",
        triggers=[{"type": "on_location", "match": "The Mirror Arrays"},
                  {"type": "on_npc", "match": "Pell Mardi"}])
    fired = cm.add_consequence("The alarm wakes the floor", "someone trips the wire",
                               trigger_type="on_fact", match="someone trips the wire")
    cm.fire(fired, reason="Solt did")
    ctx = _context(tithonus)
    assert "The bouncer remembers" not in ctx and "The alarm wakes the floor" not in ctx


def test_the_location_card_lists_no_consequences(tithonus):
    """One waiting here fires by itself on a move; one that fired comes back when
    time passes."""
    from pathlib import Path

    from lib.cards import Cards
    from lib.consequence_manager import ConsequenceManager
    from lib.json_ops import JsonOperations
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("A ward patrol arrives", "Solt comes back here",
                             triggers=[{"type": "on_location", "match": "The Helix Wards#Tank Hall"}])
    assert "A ward patrol arrives" not in "\n".join(Cards(ops).location_card("The Helix Wards#Tank Hall"))
    cm.fire(cid, reason="Solt came back")
    assert "A ward patrol arrives" not in "\n".join(Cards(ops).location_card("The Helix Wards#Tank Hall"))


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


def test_what_only_the_dead_knew_comes_last(tithonus):
    """It can still come out (a letter, a search of their room), so it stays on the list, but
    not in the place of what somebody alive knows. In the fixture Sergeant Kaine is dead."""
    from lib.note_manager import NoteManager
    notes = NoteManager(tithonus)

    def of_the_plot() -> str:
        return _context(tithonus).partition("Bank Eleven (")[2].partition("--- IN NO PLOT")[0]
    known = {"holders": ["npc:Sergeant Idris Kaine"], "plots": ["Bank Eleven"], "check": False}
    key = notes.add_fact("Kaine left a key in the Tank Hall of the Helix Wards.", **known)
    assert f"{key} Kaine left a key in the Tank Hall of the Helix Wards. (Sergeant Idris Kaine knew, dead)" in of_the_plot()
    shared = notes.add_fact("The key fits bank eleven.", **{**known, "holders": ["npc:Sergeant Idris Kaine", "npc:Marta Quill"]})
    assert f"{shared} The key fits bank eleven. (Marta Quill knows)" in of_the_plot()
    for n in range(5):
        notes.add_fact(f"Marta Quill signed for bearing number {n}.", **{**known, "holders": ["npc:Marta Quill"]})
    assert key not in of_the_plot()
