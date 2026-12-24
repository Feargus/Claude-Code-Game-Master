"""A fact that names a time ahead: a deadline or a meeting set in play is a clock
due then, so the fact's output gives the clock command (in the fact's plot). One
recorded later than it happened (`when`) is past and gets none, and so does a clock
time that is past: on an earlier day, or the time of what the fact tells."""

from datetime import datetime

import pytest

from lib.note_manager import NoteManager, times_named
from lib.plot_manager import PlotManager
from lib.threat_clocks import ThreatClockManager
from lib.time_manager import TimeManager


@pytest.mark.parametrize("text, named", [
    ("Sable wants the girl and the chip by Thursday noon.", ["Thursday noon"]),
    ("The Hesper docks Friday at 23:40 at Berth 9.", ["Friday", "at 23:40"]),
    ("Marr will see him at four o'clock in the atrium.", ["four o'clock"]),
    ("Morrow will come after dark, or tomorrow.", ["after dark", "tomorrow"]),
    ("Tam meets him in the alley when her shift breaks at 03:00.", ["at 03:00"]),
    ("She vanished three nights ago, shadowed by two Saints.", []),
    ("A photo marked 'Rustgate, 71' and a number, 88-241703.", []),
])
def test_the_times_a_text_names(text, named):
    assert times_named(text) == named


TODAY = datetime(2189, 6, 15, 7, 5)


@pytest.mark.parametrize("text, now, named", [
    # the time of what the fact tells: past, or just ahead as the beat is recorded
    ("At 07:05 on 15 June Noor asked Solt to put the evidence on the record.", TODAY, []),
    ("At 09:20 Solt ruled at the hearing that the key was copied.",
     datetime(2189, 6, 15, 9, 0), []),
    # earlier that night, or on an earlier day
    ("Kaine filed his report by suit comm at 02:26 on 15 June.", TODAY, []),
    ("The access log shows her key at the panel at 14:02 on 2189-06-11.", TODAY, []),
    ("Her hearing is set for 09:00 tomorrow; the log puts her key there at 14:02 on "
     "2189-06-11.", datetime(2189, 6, 14, 18, 40), ["tomorrow"]),
    # ahead
    ("At 07:20 Kaine agreed to meet her in the mess in ten minutes.",
     datetime(2189, 6, 15, 7, 19), ["in ten minutes"]),
    ("At 14:35 Bram said he is off at 16:00 and will meet her at the lake at 16:15.",
     datetime(2189, 6, 15, 14, 35), ["at 16:00", "at 16:15"]),
    ("Marr will see him at four o'clock in the atrium.", datetime(2091, 11, 14, 12, 40),
     ["four o'clock"]),
    ("The convoy reaches Berth 9 on 17 June at 06:00.", TODAY, ["at 06:00"]),
])
def test_only_the_times_ahead_of_the_game_time_count(text, now, named):
    assert times_named(text, now) == named


def test_a_fact_that_names_a_time_gives_the_clock_command(dcc_world, capsys):
    TimeManager(dcc_world).set_time(datetime(2091, 11, 14, 12, 0))
    PlotManager(dcc_world).add("Nausicaa", "find her", another=True)
    nm = NoteManager(dcc_world)
    fid = nm.add_fact("Sable wants the girl and the chip by Thursday noon.", plots=["Nausicaa"])
    out = capsys.readouterr().out
    assert (f'[CHECK] {fid} names a time (Thursday noon): if it is a deadline or a meeting '
            f'with no clock yet: bash tools/gm-clock.sh add "<name>" 1 --due '
            f'"YYYY-MM-DD HH:MM" --consequence "<what happens then>" --plot "Nausicaa"') in out
    ThreatClockManager(dcc_world).add_clock("Hand-over", 1, due_at=datetime(2091, 11, 15, 12, 0))
    capsys.readouterr()
    nm.add_fact("Sable still wants the chip by Thursday noon.")       # a clock is due then
    fid = nm.add_fact("Sable wants the chip at 12:00 tomorrow and the girl at 18:30.")
    assert f"[CHECK] {fid} names a time (tomorrow, at 18:30):" in (out := capsys.readouterr().out)
    assert out.count("names a time") == 1
    nm.add_fact("The crate was empty.")
    nm.add_fact("At 12:00 Rook bought noodles at a Mile stall.")      # its own moment
    nm.add_fact("Sable met the Director at noon.", when="2091-11-14 09:00")
    assert "names a time" not in capsys.readouterr().out
