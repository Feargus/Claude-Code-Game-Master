"""truth and version_of: wrong and partial versions of a fact.

A missing `truth` means true. `partial` is true but leaves things out; `wrong`
is plain wrong. `version_of` points at the fullest true version, never at a
version of it (so the truth is always one step away) and never at a wrong
fact. Wherever a fact's text reaches the GM it is marked, and the brief lists
what the player character gets wrong next to the truth.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from lib.note_manager import NoteManager, fact_text
from lib.session_manager import SessionManager
from lib.world_tick import WorldTick, WorldTickError
from tests.campaign_helpers import no_facts, no_plots, put_in_scene

CAMPAIGN = "tithonus"


def _fact(world, fid):
    facts = json.loads((Path(world) / "campaigns" / CAMPAIGN / "facts.json").read_text(encoding="utf-8"))
    return next(f for f in facts
                if isinstance(f, dict) and f.get("id") == fid)


@pytest.fixture
def message(tithonus):
    """The decryption example: the truth held by nobody, a misreading held by the player.
    No other facts and no plots, so that the brief shows these."""
    no_facts(Path(tithonus) / "campaigns" / CAMPAIGN)
    no_plots(Path(tithonus) / "campaigns" / CAMPAIGN)
    nm = NoteManager(tithonus)
    true = nm.add_fact("The message names the drop: the back room, dawn.", secret=True)
    wrong = nm.add_fact("The message names the drop: Pier 9 at midnight.",
                        holders=["player"], truth="wrong", version_of=true)
    return nm, true, wrong


def test_fact_text_marks_wrong_and_partial():
    assert fact_text({"fact": "x"}) == "x"
    assert fact_text({"fact": "x", "truth": "wrong", "version_of": "f4"}) == "[WRONG; the truth is f4] x"
    assert fact_text({"fact": "x", "truth": "wrong"}) == "[WRONG] x"
    assert fact_text({"fact": "x", "truth": "partial", "version_of": "f4"}) == "[PARTIAL; fuller: f4] x"


def test_recording_a_wrong_version(message, capsys):
    nm, true, wrong = message
    entry = _fact(nm.world_state_dir, wrong)
    assert entry["truth"] == "wrong" and entry["version_of"] == true
    assert "truth" not in _fact(nm.world_state_dir, true)
    another = nm.add_fact("Another misreading", truth="wrong", version_of=true)
    assert capsys.readouterr().out.splitlines()[0] == f"[SUCCESS] Recorded {another}"


def test_a_version_of_a_version_points_at_the_root(message, capsys):
    nm, true, wrong = message
    # f(wrong) isn't a valid target (it's wrong); a partial version of the truth is.
    part = nm.add_fact("The message names a drop.", holders=["street"],
                       truth="partial", version_of=true)
    third = nm.add_fact("Something about a drop.", holders=["public"],
                        truth="partial", version_of=part)
    assert _fact(nm.world_state_dir, third)["version_of"] == true
    assert f"{part} is itself a version of {true}; pointing at {true}" in capsys.readouterr().out


def test_pointing_at_a_wrong_version_points_at_its_truth(message, capsys):
    nm, true, wrong = message
    fid = nm.add_fact("The drop is at Pier 8", truth="wrong", version_of=wrong)
    assert _fact(nm.world_state_dir, fid)["version_of"] == true
    assert f"pointing at {true}" in capsys.readouterr().out


def test_refusals(message, capsys):
    nm, true, wrong = message
    rumour = nm.add_fact("Pell is a spy", truth="wrong")       # wrong, no truth behind
    assert nm.add_fact("x", truth="partial", version_of=rumour) == ""
    assert "marked wrong" in capsys.readouterr().err
    assert nm.add_fact("x", truth="wrong", version_of="f9999") == ""
    assert nm.add_fact("x", version_of=true) == ""                       # needs a truth
    assert "give --truth too" in capsys.readouterr().err
    assert nm.add_fact("x", truth="maybe") == ""


def test_set_truth_later(tithonus):
    nm = NoteManager(tithonus)
    rumour = nm.add_fact("Pell is a spy.", holders=["street"])
    entry = nm.set_truth(rumour, "wrong")                      # a wrong rumour needs no truth
    assert entry["truth"] == "wrong" and "version_of" not in entry
    assert "truth" not in nm.set_truth(rumour, "true")
    true = nm.add_fact("Pell works for the guild.", secret=True)
    entry = nm.set_truth(rumour, "wrong", version_of=true)
    assert entry["version_of"] == true
    with pytest.raises(ValueError, match="their truth"):
        nm.set_truth(true, "wrong")                            # others point at it
    with pytest.raises(ValueError, match="itself"):
        nm.set_truth(true, "partial", version_of=true)
    assert "version_of" not in nm.set_truth(rumour, "wrong", keep_version=False)


def test_the_brief_marks_and_lists_wrong_beliefs(message):
    nm, true, wrong = message
    nm.add_fact("The guild pays in scrip.", holders=["player"], truth="partial")
    for n in range(5):                  # secrets that fit the scene better: the truth isn't shown above
        nm.add_fact(f"Tank {n} is rigged.", secret=True, about=["location:The Helix Wards#Tank Hall"])
    ctx = SessionManager(nm.world_state_dir).get_full_context()
    assert ctx.count("The message names the drop: Pier 9 at midnight.") == 1       # printed once
    i = ctx.index("GETS WRONG")
    section = ctx[i:ctx.index("\n---", i)]
    assert f"{wrong} (believes): The message names the drop: Pier 9 at midnight." in section
    assert f"→ truth, {true}: The message names the drop: the back room, dawn." in section
    assert "(knows only part): The guild pays in scrip." in section


def test_what_the_character_has_seen_through_stands_apart(message):
    """Once they hold the truth too, the belief isn't narrated from any more; it stays listed,
    since a version can be wrong in something its truth doesn't mention."""
    nm, true, wrong = message
    still = nm.add_fact("The guild pays in scrip.", holders=["player"], truth="partial")
    nm.tell(true, ["player"])
    ctx = SessionManager(nm.world_state_dir).get_full_context()
    i, j = ctx.index("GETS WRONG"), ctx.index("HAS SEEN THROUGH")
    assert f"{still} (knows only part)" in ctx[i:j] and wrong not in ctx[i:j]
    seen = ctx[j:ctx.index("\n---", j)]
    assert "knows the truth by now" in seen
    assert f"- {wrong}: The message names the drop: Pier 9 at midnight.  → truth" in seen
    more = [nm.add_fact(f"The message names Pier {n}.", holders=["player"], truth="wrong", version_of=true)
            for n in range(4)]                                       # three that fit the scene, the rest by id
    ctx = SessionManager(nm.world_state_dir).get_full_context()
    j = ctx.index("HAS SEEN THROUGH")
    seen = ctx[j:ctx.index("\n---", j)]
    assert seen.count("→ truth") == 3 and "- +2 more: gm-note.sh show f" in seen
    assert all(fid in seen for fid in [wrong, *more])


def test_someone_who_told_the_lie_does_not_believe_it(message):
    nm, true, wrong = message
    put_in_scene(Path(nm.world_state_dir) / "campaigns" / CAMPAIGN, "Pell Mardi")
    nm.tell(wrong, ["Pell Mardi"])
    nm.tell(true, ["Pell Mardi"])
    ctx = SessionManager(nm.world_state_dir).get_full_context()
    scene = ctx[ctx.index("--- THE SCENE"):]
    pell = scene[scene.index("\nPell Mardi"):]
    assert "believes, wrongly or in part" not in pell
    assert f"knows better (told it, or has seen through it): also {wrong} (above)" in pell


def test_a_present_npc_who_believes_it_wrongly(message):
    nm, true, wrong = message
    put_in_scene(Path(nm.world_state_dir) / "campaigns" / CAMPAIGN, "Pell Mardi")
    nm.tell(wrong, ["Pell Mardi"])
    ctx = SessionManager(nm.world_state_dir).get_full_context()
    # printed above, under what the player gets wrong; the card names it by id
    scene = ctx[ctx.index("--- THE SCENE"):]
    pell = scene[scene.index("\nPell Mardi"):]
    assert f"believes, wrongly or in part: also {wrong} (above)" in pell


def test_world_tick_plants_a_lie(tithonus):
    nm = NoteManager(tithonus)
    true = nm.add_fact("The guild bombed the depot.", secret=True)
    applied = WorldTick(tithonus).apply([
        {"fact": "A gas leak destroyed the depot.", "holders": ["public"],
         "truth": "wrong", "version_of": true}])
    assert _fact(tithonus, applied[0]["fact"])["truth"] == "wrong"
    rumour = nm.add_fact("The depot was haunted.", truth="wrong")
    with pytest.raises(WorldTickError, match="marked wrong"):
        WorldTick(tithonus).apply([{"fact": "y", "truth": "wrong", "version_of": rumour}])


def test_cli(tithonus):
    root = Path(__file__).resolve().parent.parent
    run = lambda *a: subprocess.run(  # noqa: E731
        [sys.executable, str(root / "lib" / "note_manager.py"), *a],
        capture_output=True, text=True, cwd=str(Path(tithonus).parent))
    r = run("add", "The drop is at dawn", "--secret")
    true = r.stdout.split("[SUCCESS] Recorded ")[1].split()[0]
    r = run("add", "The drop is at midnight", "--holders", "player",
            "--truth", "wrong", "--version-of", true)
    assert r.returncode == 0, r.stderr
    wrong = r.stdout.split("[SUCCESS] Recorded ")[1].split()[0]
    r = run("truth", wrong, "partial")
    assert r.returncode == 0 and f"{wrong}: [PARTIAL; fuller: {true}]" in r.stdout
    r = run("truth", true, "wrong")
    assert r.returncode == 1 and "their truth" in r.stderr


def test_a_secret_is_marked_wherever_its_text_shows(tithonus):
    assert fact_text({"fact": "x", "holders": []}) == "[SECRET] x"
    assert fact_text({"fact": "x", "holders": ["player"]}) == "x"
    nm = NoteManager(tithonus)
    nm.add_fact("The vault code is 0451.", secret=True)
    ctx = SessionManager(tithonus).get_full_context()
    assert "[SECRET] The vault code is 0451." in ctx              # IN NO PLOT


def test_a_fact_the_player_does_not_hold_is_marked():
    assert fact_text({"fact": "x", "holders": ["npc:Pell Mardi", "street"]}) == "[HIDDEN FROM PLAYER] x"
    assert fact_text({"fact": "x", "holders": ["npc:Pell Mardi", "public"]}) == "x"
    assert fact_text({"fact": "x", "holders": ["player", "npc:Pell Mardi"]}) == "x"


def test_a_truth_printed_above_is_named_by_id(tithonus):
    from lib.plot_manager import PlotManager
    PlotManager(tithonus).add("The Drop", "find where the guild drops its scrip")
    nm = NoteManager(tithonus)
    true = nm.add_fact("The guild drops its scrip in the back room.", holders=["npc:Pell Mardi"],
                       plots=["The Drop"])
    wrong = nm.add_fact("The guild drops its scrip at Pier 9.", holders=["player"],
                        truth="wrong", version_of=true)
    ctx = SessionManager(tithonus).get_full_context()
    assert f"{wrong} (believes): The guild drops its scrip at Pier 9.  → truth: {true} (above)" in ctx
    assert ctx.count("The guild drops its scrip in the back room.") == 1


def test_nothing_to_report_is_no_line(tithonus):
    """No conditions: no line saying so (docs/conventions/output.md)."""
    assert "Conditions:" not in SessionManager(tithonus).get_full_context()
