"""The world bible (world-bible.json, lib/world_bible.py): what a world is and how it is
told. The GM writes it through gm-bible.sh, a field or all of them, and the brief shows
it at the start of every session."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib.session_manager import SessionManager
from lib.world_bible import BibleError, WorldBible, lacking, problems

ROOT = Path(__file__).resolve().parent.parent

WORLD = {
    "name": "Saltmere",
    "premise": "A drowned city rents out its dry floors by the hour. No magic; cheap lungs.",
    "genre_bend": "Cyberpunk at low tide: the corps own the air, the sea takes a floor a year.",
    "tone": "tired and wry",
    "themes": ["debt as weather", "who gets the dry floors"],
    "voice": {"narration": "second person, present tense", "style": "Short, wet sentences.",
              "sample_passages": ["You count the stairs the water has taken."]},
    "glossary": {"a low": {"description": "an hour when the lower floors can be walked"}},
    "currency": "tallies",
}


@pytest.fixture
def campaign(tmp_path):
    """A campaign without a bible: (world-state, its folder)."""
    ws = tmp_path / "world-state"
    camp = ws / "campaigns" / "c"
    camp.mkdir(parents=True)
    (ws / "active-campaign.txt").write_text("c")
    (camp / "campaign-overview.json").write_text(json.dumps(
        {"campaign_name": "C", "player_position": {"current_location": "X"}}))
    return str(ws), camp


def _stored(camp):
    return json.loads((camp / "world-bible.json").read_text(encoding="utf-8"))


def test_the_test_campaigns_bible_is_complete(dcc_world):
    wb = WorldBible(dcc_world)
    assert wb.exists() and wb.bible["name"] == "Dungeon Crawler Carl"
    assert (lacking(wb.bible), problems(wb.bible)) == ([], [])


def test_it_is_written_as_a_draft_and_changed_field_by_field(campaign):
    """What is given replaces what was there; `voice` and `glossary` keep their other
    entries, and every other field stays."""
    ws, camp = campaign
    WorldBible(ws).write(WORLD)
    assert _stored(camp) == {**WORLD, "confirmed": False}
    word = {"a high": {"description": "when they can't"}}
    WorldBible(ws).write({"tone": "bleak", "voice": {"style": "Long ones."}, "glossary": word})
    assert _stored(camp) == {**WORLD, "tone": "bleak", "confirmed": False,
                             "voice": {**WORLD["voice"], "style": "Long ones."},
                             "glossary": {**WORLD["glossary"], **word}}


@pytest.mark.parametrize("fields, why", [
    ({"geography": {"nodes": []}}, "no field 'geography'.*gm-location.sh add"),
    ({"factions": ["The Porters"]}, "no field 'factions'.*gm-faction.sh create"),
    ({"confirmed": True}, "no field 'confirmed'.*approval is gm-bible.sh confirm"),
    ({"tone": ["bleak"]}, "tone is a text"),
    ({"themes": "debt"}, "themes is a list of texts"),
    ({"voice": "terse"}, "voice is an object"),
    ({"voice": {"samples": ["x"]}}, "voice has no 'samples'"),
    ({"voice": {"narration": " "}}, "voice.narration is the person and tense"),
    ({"voice": {"narration": ["second person"]}}, "voice.narration is the person and tense"),
    ({"voice": {"sample_passages": "x"}}, "voice.sample_passages is a list of texts"),
    ({"glossary": {"ghost": {}}}, "glossary 'ghost' needs a description"),
    ({"currency": ""}, "currency is the word for the money"),
    ({}, "an object with these fields: name, premise, genre_bend"),
    (["name"], "an object with these fields: name, premise, genre_bend"),
])
def test_a_field_there_is_not_or_a_wrong_one_is_refused(campaign, fields, why):
    ws, camp = campaign
    with pytest.raises(BibleError, match=why):
        WorldBible(ws).write(fields)
    assert not (camp / "world-bible.json").exists()


def test_an_imported_books_voice_is_in_the_books_own_words(campaign):
    """In a campaign with a book's text, only the passages that are in it word for word
    are kept; a world of one's own has no text to compare with."""
    ws, camp = campaign
    real = "The Iron Tangle ate the station whole, and the trains kept running."
    voice = {"narration": "second person, present tense", "style": "clipped",
             "sample_passages": [f"  {real} ", "A wise wizard cast fireball at the goblins."]}
    assert WorldBible(ws).write({"voice": voice}) == []
    assert _stored(camp)["voice"] == voice
    (camp / "source").mkdir()
    (camp / "source" / "current-document.txt").write_text(f"Chapter One\n{real}\n", encoding="utf-8")
    assert WorldBible(ws).write({"voice": voice}) == ["A wise wizard cast fireball at the goblins."]
    assert _stored(camp)["voice"] == {**voice, "sample_passages": [real]}
    assert WorldBible(ws).write({"tone": "bleak"}) == []        # the voice isn't touched


def test_only_a_complete_one_is_confirmed_and_a_change_keeps_the_approval(campaign):
    ws, camp = campaign
    WorldBible(ws).write({"name": "Saltmere", "tone": "", "voice": {"narration": "third person"}})
    short = ["premise", "genre_bend", "tone", "themes", "voice.style"]
    assert lacking(_stored(camp)) == short
    with pytest.raises(BibleError, match="still lacks premise, genre_bend, tone, themes, voice.style"):
        WorldBible(ws).confirm()
    assert _stored(camp)["confirmed"] is False
    WorldBible(ws).write(WORLD)
    WorldBible(ws).confirm()
    WorldBible(ws).write({"currency": "scrip"})
    assert _stored(camp)["confirmed"] is True and _stored(camp)["currency"] == "scrip"


def test_the_command(campaign):
    """gm-bible.sh: the GM's only way to the bible."""
    ws, camp = campaign

    def run(*words, given=""):
        return subprocess.run(["bash", str(ROOT / "tools" / "gm-bible.sh"), *words], input=given,
                              capture_output=True, text=True, env=dict(os.environ, GM_WORLD_STATE_BASE=ws))
    for action in ("show", "review", "confirm"):
        r = run(action)
        assert r.returncode == 1 and r.stderr.startswith("[ERROR] This campaign has no world bible yet")
    r = run("write", given=json.dumps({k: v for k, v in WORLD.items() if k != "themes"}))
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == [
        "[SUCCESS] Wrote the world bible of Saltmere, a draft until the player approves it "
        "(gm-bible.sh confirm)",
        "[NOTE] It still lacks: themes"]
    r = run("confirm")
    assert r.returncode == 1 and "[ERROR] The world bible still lacks themes" in r.stderr
    r = run("write", given='{"mood": "x"}')
    assert r.returncode == 1 and r.stderr.startswith("[ERROR] The bible has no field 'mood'")
    r = run("write")
    assert r.returncode == 1 and "<<'EOF'" in r.stderr
    assert run("write", json.dumps({"themes": WORLD["themes"]})).returncode == 0
    assert run("show").stdout.splitlines() == [
        "Saltmere (a draft, not confirmed yet)",
        f"Premise: {WORLD['premise']}", f"Genre bend: {WORLD['genre_bend']}", "Tone: tired and wry",
        "Themes:", "  - debt as weather", "  - who gets the dry floors",
        "Narration: second person, present tense", "Voice: Short, wet sentences.",
        "  | You count the stairs the water has taken.", "Money: tallies",
        "The world's own words:", "  a low: an hour when the lower floors can be walked"]
    review = run("review").stdout.splitlines()
    assert review[0] == "Saltmere: a draft, not confirmed yet"
    assert review[1] == f"Premise: {WORLD['premise']}"
    assert run("confirm").stdout == "[SUCCESS] World bible confirmed: Saltmere\n"
    assert run("write", '{"tone": "bleak"}').stdout == "[SUCCESS] Wrote the world bible of Saltmere\n"


def test_the_brief_says_what_the_world_is(campaign):
    """What the player approved reaches the GM in every session, not only in the first."""
    ws, _ = campaign
    assert "THE WORLD" not in SessionManager(world_state_dir=ws).get_full_context()
    WorldBible(ws).write(WORLD)
    brief = SessionManager(world_state_dir=ws).get_full_context().splitlines()
    start = next(i for i, line in enumerate(brief) if line.startswith("--- THE WORLD ("))
    assert brief[start + 1:start + 7] == [
        f"Premise: {WORLD['premise']}", f"Genre bend: {WORLD['genre_bend']}", "Tone: tired and wry",
        "Themes:", "  - debt as weather", "  - who gets the dry floors"]


def test_making_a_world_goes_through_the_command():
    """Neither way of making a world has the GM write a campaign file by hand."""
    for name in ("new-game", "import"):
        text = (ROOT / ".claude" / "commands" / f"{name}.md").read_text(encoding="utf-8")
        assert "bash tools/gm-bible.sh write <<'EOF'" in text
        for by_hand in ("world-seed", "world-bible.json"):
            assert by_hand not in text, (name, by_hand)
