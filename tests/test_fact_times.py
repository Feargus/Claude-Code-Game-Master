"""A fact that names a time: a deadline or a meeting set in play is a clock due
then, so the fact's output gives the clock command (in the fact's plot). One
recorded later than it happened (`when`) is past and gets none."""

from datetime import datetime

import pytest

from lib.note_manager import NoteManager, times_named
from lib.plot_manager import PlotManager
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


def test_a_fact_that_names_a_time_gives_the_clock_command(dcc_world, capsys):
    TimeManager(dcc_world).set_time(datetime(2091, 11, 14, 12, 0))
    PlotManager(dcc_world).add("Nausicaa", "find her", another=True)
    nm = NoteManager(dcc_world)
    fid = nm.add_fact("Sable wants the girl and the chip by Thursday noon.", plots=["Nausicaa"])
    out = capsys.readouterr().out
    assert (f'[CHECK] {fid} names a time (Thursday noon): if it is a deadline or a meeting '
            f'with no clock yet: bash tools/gm-clock.sh add "<name>" 1 --due '
            f'"YYYY-MM-DD HH:MM" --consequence "<what happens then>" --plot "Nausicaa"') in out
    nm.add_fact("The crate was empty.")
    nm.add_fact("Sable met the Director at noon.", when="2091-11-14 09:00")
    assert "names a time" not in capsys.readouterr().out
