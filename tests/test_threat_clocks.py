"""Threat clocks (lib/threat_clocks.py): named pressure in segments, filled by time or by hand."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from lib.session_manager import SessionManager
from lib.threat_clocks import ThreatClockManager
from lib.time_manager import TimeManager, parse_time
from tests.campaign_helpers import no_time, still


@pytest.fixture(autouse=True)
def no_clocks_yet(tithonus):
    still(Path(tithonus) / "campaigns" / "tithonus")


def _active(tithonus):
    p = Path(tithonus) / "campaigns" / "tithonus" / "consequences.json"
    return json.loads(p.read_text(encoding="utf-8")).get("active", [])


def _full(m) -> list[str]:
    return [name for name, c in m.get_clocks().items() if c["current"] >= c["max"]]


def test_add_advance_and_fill(tithonus):
    m = ThreatClockManager(tithonus)
    m.add_clock("Floor Collapse", segments=4, advance_on="event")
    assert "Floor Collapse" not in _full(m)
    m.advance("Floor Collapse", 3)
    assert "Floor Collapse" not in _full(m)
    m.advance("Floor Collapse", 5)  # clamps at max
    c = m.get_clocks()["Floor Collapse"]
    assert c["current"] == 4
    assert "Floor Collapse" in _full(m)


def test_advance_unknown_clock_returns_none(tithonus):
    assert ThreatClockManager(tithonus).advance("nope") is None


def test_remove_clock(tithonus):
    m = ThreatClockManager(tithonus)
    m.add_clock("Doom", 6)
    assert m.remove_clock("Doom") == []           # nothing waited on it
    assert "Doom" not in m.get_clocks()


def test_clocks_surface_in_session_context(tithonus):
    ThreatClockManager(tithonus).add_clock("Floor Collapse", segments=4, advance_on="event")
    ThreatClockManager(tithonus).advance("Floor Collapse", 2)
    ctx = SessionManager(tithonus).get_full_context()
    assert "clock Floor Collapse at 2/4" in ctx           # in no plot
    ThreatClockManager(tithonus).advance("Floor Collapse", 2)
    assert "clock Floor Collapse at 4/4: full" in SessionManager(tithonus).get_full_context()


def _start_time(tithonus, text="2189-10-26 10:00"):
    TimeManager(tithonus).set_time(parse_time(text))
    return parse_time(text)


def test_time_clock_fills_evenly_until_due(tithonus):
    now = _start_time(tithonus)
    m = ThreatClockManager(tithonus)
    m.add_clock("Siege", segments=4, due_in_minutes=4 * 24 * 60)
    assert m.update_time_clocks(now + timedelta(hours=23)) == {}
    assert "Siege" in m.update_time_clocks(now + timedelta(days=1))
    assert m.get_clocks()["Siege"]["current"] == 1
    m.update_time_clocks(now + timedelta(days=2, hours=12))
    assert m.get_clocks()["Siege"]["current"] == 2
    m.update_time_clocks(now + timedelta(days=4))
    assert "Siege" in _full(m)


def test_update_leaves_event_clocks_alone(tithonus):
    now = _start_time(tithonus)
    m = ThreatClockManager(tithonus)
    m.add_clock("Ritual", segments=3, advance_on="event")
    assert m.update_time_clocks(now + timedelta(weeks=5)) == {}
    assert m.get_clocks()["Ritual"]["current"] == 0
    assert "due_at" not in m.get_clocks()["Ritual"]


def test_default_due_time_is_one_day_per_segment(tithonus):
    _start_time(tithonus)
    m = ThreatClockManager(tithonus)
    m.add_clock("Siege", segments=3)
    assert m.get_clocks()["Siege"]["starts_at"] == "2189-10-26T10:00"
    assert m.get_clocks()["Siege"]["due_at"] == "2189-10-29T10:00"


def test_due_at_a_fixed_time(tithonus):
    _start_time(tithonus)
    m = ThreatClockManager(tithonus)
    m.add_clock("Auction", segments=2, due_at=parse_time("2189-10-26 20:00"))
    assert m.get_clocks()["Auction"]["due_at"] == "2189-10-26T20:00"


def test_due_in_needs_a_game_time(tithonus):
    no_time(Path(tithonus) / "campaigns" / "tithonus")
    with pytest.raises(ValueError, match="no game time"):
        ThreatClockManager(tithonus).add_clock("Siege", segments=4, due_in_minutes=60)


def test_a_clock_made_before_the_campaign_has_a_time_starts_with_it(tithonus):
    """Its due time comes when the time is first set: one day per segment, as always."""
    no_time(Path(tithonus) / "campaigns" / "tithonus")
    m = ThreatClockManager(tithonus)
    m.add_clock("Siege", segments=4)
    assert "due_at" not in m.get_clocks()["Siege"]
    now = _start_time(tithonus)
    clock = m.get_clocks()["Siege"]
    assert (clock["current"], clock["starts_at"], clock["due_at"]) == (
        0, "2189-10-26T10:00", "2189-10-30T10:00")
    assert m.update_time_clocks(now + timedelta(days=1))["Siege"]["current"] == 1


def test_clocks_never_empty_when_time_goes_back(tithonus):
    now = _start_time(tithonus)
    m = ThreatClockManager(tithonus)
    m.add_clock("Siege", segments=4)
    m.update_time_clocks(now + timedelta(days=2))
    m.update_time_clocks(now)
    assert m.get_clocks()["Siege"]["current"] == 2


def test_a_full_clock_stays_out_of_updates(tithonus):
    now = _start_time(tithonus)
    m = ThreatClockManager(tithonus)
    m.add_clock("Doom", segments=1)
    assert "Doom" in m.update_time_clocks(now + timedelta(days=1))
    # A full clock is a pending beat, not a re-ticking counter.
    assert "Doom" not in m.update_time_clocks(now + timedelta(days=9))


def test_context_shows_when_a_time_clock_is_due(tithonus):
    _start_time(tithonus)
    ThreatClockManager(tithonus).add_clock("Siege", segments=4)
    ctx = SessionManager(tithonus).get_full_context()
    assert "clock Siege at 0/4, due 10:00, Friday, 30 October 2189" in ctx


def test_a_clock_needs_a_segment_and_a_known_mode(tithonus):
    m = ThreatClockManager(tithonus)
    for bad in ({"segments": 0}, {"segments": -2}, {"segments": 3, "advance_on": "events"}):
        with pytest.raises(ValueError):
            m.add_clock("Bad", **bad)
    assert "Bad" not in m.get_clocks()


def test_a_time_clock_is_not_advanced_by_hand(tithonus):
    m = ThreatClockManager(tithonus)
    m.add_clock("Eviction", 4)
    with pytest.raises(ValueError, match="time clock"):
        m.advance("Eviction")
    assert m.get_clocks()["Eviction"]["current"] == 0
    m.add_clock("Hunt", 4, advance_on="event")
    with pytest.raises(ValueError):
        m.advance("Hunt", 0)


def test_clocks_are_listed_most_urgent_first():
    """Full first, then time clocks by due time, then event clocks, fullest first,
    in the brief and gm-clock.sh alike (not in the order they were made)."""
    from lib.threat_clocks import ThreatClockManager
    clocks = {
        "Foreclosure": {"current": 3, "max": 4, "advance_on": "time", "due_at": "2189-10-27T04:30"},
        "Vendetta": {"current": 1, "max": 4, "advance_on": "event"},
        "Slow scrub": {"current": 0, "max": 4, "advance_on": "time", "due_at": "2189-10-26T07:15"},
        "Tracker": {"current": 2, "max": 3, "advance_on": "event"},
        "Raid": {"current": 2, "max": 2, "advance_on": "time", "due_at": "2189-10-26T05:00"},
    }
    order = [name for name, _ in ThreatClockManager.by_urgency(clocks)]
    assert order == ["Raid", "Slow scrub", "Foreclosure", "Tracker", "Vendetta"]
    assert ThreatClockManager.render(clocks).splitlines()[0].startswith("Raid:")


def test_a_clock_that_has_played_out_is_only_counted(tithonus):
    """In gm-clock.sh list and in its plot; `list --all` shows it. One that is full, with its
    outcome still to be played, stays listed."""
    import os
    import subprocess

    from lib.consequence_manager import ConsequenceManager
    from lib.plot_manager import PlotManager

    def run(tool, *words):
        return subprocess.run(["bash", str(Path(__file__).resolve().parent.parent / "tools" / tool), *words],
                              capture_output=True, text=True, check=True,
                              env={**os.environ, "GM_WORLD_STATE_BASE": str(tithonus)}).stdout

    PlotManager(tithonus).add("Guard Post", "take the guard post", another=True)
    m = ThreatClockManager(tithonus)
    for name in ("Raid", "Siege", "Retreat"):
        m.add_clock(name, 1, advance_on="event", consequence=f"{name} begins.", plots=["Guard Post"])
    m.advance("Raid")
    m.advance("Siege")
    raid = next(c["id"] for c in _active(tithonus) if c["consequence"] == "Raid begins.")
    ConsequenceManager(tithonus).resolve(raid)
    listed = run("gm-clock.sh", "list")
    assert "Raid:" not in listed and "Siege: [●] 1/1 (on event)  full" in listed and "Retreat:" in listed
    assert "+1 played out (gm-clock.sh list --all)" in listed and "Raid:" in run("gm-clock.sh", "list", "--all")
    plot = run("gm-plot.sh", "show", "Guard Post")
    assert "clock Raid" not in plot and "clock Siege at 1/1: full" in plot and "+1 clock played out" in plot


def test_adding_a_clock_twice_is_refused_and_keeps_its_progress(tithonus):
    """The name is compared without regard to case."""
    m = ThreatClockManager(tithonus)
    m.add_clock("Hunt", 4, advance_on="event")
    m.advance("Hunt", 3)
    with pytest.raises(ValueError, match="exists already"):
        m.add_clock("hunt", 6, advance_on="event")
    assert m.get_clocks() == {"Hunt": {"current": 3, "max": 4, "advance_on": "event"}}


def test_a_clock_has_a_short_name_and_a_text(tithonus):
    """The name is the key triggers and commands use; what the clock is about is
    its text. A description as the name is refused, and says where it goes."""
    m = ThreatClockManager(tithonus)
    with pytest.raises(ValueError, match="name is short"):
        m.add_clock("Slow scrub (stops if the flush needle is removed)", 4)
    with pytest.raises(ValueError, match="name is short"):
        m.add_clock("Hunt:2", 4)
    m.add_clock("Slow  scrub", 4, advance_on="event",
                text="Stops if the flush needle is removed with fine tools")
    clock = m.get_clocks()["Slow scrub"]
    assert clock["text"] == "Stops if the flush needle is removed with fine tools"
    assert "Slow scrub: [○○○○] 0/4 (on event) — Stops if the flush" in m.render(m.get_clocks())


def test_a_clock_is_found_by_its_name_in_any_case_or_by_its_text(tithonus):
    m = ThreatClockManager(tithonus)
    m.add_clock("Tracker", 3, advance_on="event", text="The tracker closes in")
    assert m.advance("tracker")["current"] == 1
    assert m.advance("clock:Tracker")["current"] == 2
    assert m.advance("The tracker closes in")["current"] == 3
    assert "Tracker" in _full(m)
    assert m.advance("Trakcer") is None


def test_rewording_a_clock_keeps_its_name_and_its_progress(tithonus):
    m = ThreatClockManager(tithonus)
    m.add_clock("Tracker", 3, advance_on="event", text="The tracker closes in")
    m.advance("Tracker")
    m.set_text("tracker", "The tracker has the scent")
    assert m.get_clocks() == {"Tracker": {"text": "The tracker has the scent", "current": 1,
                                          "max": 3, "advance_on": "event"}}
    m.set_text("Tracker", "")
    assert "text" not in m.get_clocks()["Tracker"]
    with pytest.raises(ValueError):
        m.set_text("Nobody", "x")


def test_an_event_clock_refuses_a_due_time(tithonus):
    """Taken and dropped, the GM would believe in a deadline that never comes."""
    tcm = ThreatClockManager(tithonus)
    with pytest.raises(ValueError, match="Only a time clock has a due time"):
        tcm.add_clock("Rumour", 3, advance_on="event", due_in_minutes=3 * 24 * 60)
    assert "Rumour" not in tcm.get_clocks()
