"""Tests for world-bible-schema: structured fidelity spine (voice/factions/geography/...)."""

from lib.world_bible import WorldBible, validate_bible


def test_dcc_bible_loads_and_validates(dcc_world):
    wb = WorldBible(dcc_world)
    assert wb.exists()
    ok, errs = wb.validate()
    assert ok, errs
    assert wb.bible["name"] == "Dungeon Crawler Carl"


def test_geography_parses_as_a_graph(dcc_world):
    geo = WorldBible(dcc_world).geography()
    assert {n["id"] for n in geo["nodes"]} >= {"floor1", "floor4"}
    assert any("stairwell" in e["adjacency"] for e in geo["edges"])


def test_voice_present_and_the_rules_not_required(dcc_world):
    """The world's own rules are the ruleset's (world_rules.py), not the bible's."""
    wb = WorldBible(dcc_world)
    assert wb.voice().get("style")
    bible = dict(wb.bible)
    bible.pop("signature_systems", None)
    assert validate_bible(bible) == (True, [])


def test_validator_rejects_missing_graph():
    bad = {"name": "X", "voice": {}, "tone": "t", "themes": [], "geography": {"nodes": []}}
    ok, errs = validate_bible(bad)
    assert not ok and any("geography must be a graph" in e for e in errs)


def test_the_bible_has_no_factions():
    """The factions and their ties are in factions.json (design-notes.md, "Factions")."""
    new = {"name": "X", "voice": {}, "tone": "t", "themes": [],
           "geography": {"nodes": [], "edges": []}}
    assert validate_bible(new) == (True, [])


def test_the_narration_is_a_person_and_tense():
    """voice.narration, when there is one: the person and tense the story is told in."""
    bible = {"name": "X", "tone": "t", "themes": [], "geography": {"nodes": [], "edges": []},
             "voice": {"narration": "second person, present tense", "style": "terse"}}
    assert validate_bible(bible) == (True, [])
    for wrong in ("", "  ", ["second person"]):
        ok, errs = validate_bible({**bible, "voice": {"narration": wrong}})
        assert not ok and any("voice.narration is the person and tense" in e for e in errs)


def test_the_command_checks_shows_and_confirms_the_bible_as_text(dcc_world):
    """gm-bible.sh, the GM's way to the bible (never lib/world_bible.py): what is
    missing as [ERROR] lines, the bible and the draft for approval as text."""
    import json
    import os
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    path = Path(dcc_world) / "campaigns" / "dungeon-crawler-carl" / "world-bible.json"

    def run(*words):
        return subprocess.run(["bash", str(root / "tools" / "gm-bible.sh"), *words],
                              capture_output=True, text=True,
                              env=dict(os.environ, GM_WORLD_STATE_BASE=str(dcc_world)))
    r = run("validate")
    assert r.returncode == 0 and r.stdout == "[SUCCESS] The world bible of Dungeon Crawler Carl is complete\n"
    shown = run("show").stdout
    assert shown.startswith("Dungeon Crawler Carl\n") and "\nMoney: " in shown and "{" not in shown
    review = run("review").stdout.splitlines()
    assert review[0] == "Dungeon Crawler Carl: confirmed" and any(line.startswith("Factions: ") for line in review)
    bible = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**{k: v for k, v in bible.items() if k != "geography"},
                                "confirmed": False}), encoding="utf-8")
    r = run("validate")
    assert r.returncode == 1 and r.stderr == "[ERROR] world-bible.json: missing required key: geography\n"
    assert run("review").stdout.startswith("Dungeon Crawler Carl: a draft, not confirmed yet\n")
    assert run("confirm").stdout == "[SUCCESS] World bible confirmed: Dungeon Crawler Carl\n"
    assert json.loads(path.read_text(encoding="utf-8"))["confirmed"] is True
    path.unlink()
    r = run("show")
    assert r.returncode == 1 and r.stderr.startswith("[ERROR] No world-bible.json in this campaign yet")
