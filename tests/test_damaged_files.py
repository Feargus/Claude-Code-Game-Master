"""A damaged campaign file stops the command; it is never read as empty, since the next save would
then write over what is left of it."""

import os
import re
import subprocess
from pathlib import Path

import pytest

from json_ops import JsonFileError, JsonOperations

ROOT = Path(__file__).resolve().parent.parent


def _campaign(world) -> Path:
    return Path(world) / "campaigns" / "tithonus"


def _cut_short(path: Path) -> bytes:
    """Cut a file in half, as a crash or a bad hand edit might. Returns what is left."""
    data = path.read_bytes()[: path.stat().st_size // 2]
    path.write_bytes(data)
    return data


def test_a_missing_file_is_still_the_default(tmp_path):
    ops = JsonOperations(str(tmp_path))
    assert ops.load_json("nothing.json") == {}
    assert ops.load_json("nothing.json", []) == []


def test_a_file_that_is_not_json_raises_and_names_the_spot(tmp_path):
    (tmp_path / "facts.json").write_text('{"lore": [', encoding="utf-8")
    with pytest.raises(JsonFileError, match=r"facts\.json is not valid JSON .* line 1"):
        JsonOperations(str(tmp_path)).load_json("facts.json")


def test_recording_a_fact_leaves_a_damaged_facts_file_alone(tithonus):
    facts = _campaign(tithonus) / "facts.json"
    left = _cut_short(facts)
    result = subprocess.run(
        ["bash", str(ROOT / "tools" / "gm-note.sh"), "A fact after the damage.",
         "--nowhere"],
        capture_output=True, text=True, env=dict(os.environ, GM_WORLD_STATE_BASE=tithonus))
    assert result.returncode == 1
    assert "facts.json is not valid JSON" in result.stderr
    assert "Traceback" not in result.stderr             # one plain message
    assert "SUCCESS" not in result.stdout
    assert facts.read_bytes() == left                   # not a byte written


def test_a_damaged_character_stops_the_roll_and_the_credits(tithonus):
    character = _campaign(tithonus) / "character.json"
    left = _cut_short(character)
    env = dict(os.environ, GM_WORLD_STATE_BASE=tithonus)
    for command in (["gm-skill-contest.sh", "--active", "Noor Halvorsen", "Awareness", "ITU", "ITU",
                     "NRV", "--reactive-dc", "12", "a test"],
                    ["gm-player.sh", "credits", "+5"]):
        result = subprocess.run(["bash", str(ROOT / "tools" / command[0]), *command[1:]],
                                capture_output=True, text=True, env=env)
        assert result.returncode == 1, command
        assert "character.json is not valid JSON" in result.stderr, command
    assert character.read_bytes() == left


def test_an_effect_does_not_carry_on_with_a_damaged_file(tithonus):
    """What can't be done of a consequence's effects is said, and the rest goes on; not so with a
    damaged file, which stops the command."""
    env = dict(os.environ, GM_WORLD_STATE_BASE=tithonus)

    def run(*words):
        return subprocess.run(["bash", str(ROOT / "tools" / "gm-consequence.sh"), *words],
                              capture_output=True, text=True, env=env)

    faction = next(iter(JsonOperations(str(_campaign(tithonus))).load_json("factions.json")))
    made = run("add", "They heard of it.", "someone talks", "--rule-effect",
               f'{{"change": "Standing", "of": "faction:{faction}", "by": -1}}')
    state = _campaign(tithonus) / "rule-state.json"
    left = _cut_short(state)
    result = run("fire", re.search(r"\bc\d+\b", made.stdout).group())
    assert result.returncode == 1
    assert "rule-state.json is not valid JSON" in result.stderr
    assert state.read_bytes() == left


def test_a_damaged_character_stops_the_brief(isolated_world_state):
    """The brief read character.json by itself and showed "No character found"
    for a damaged one, which sends the GM off to create a new character. It
    only stopped when another part of the brief happened to read the file too
    (a wrong belief, an NPC's fact list), so this campaign has none of those."""
    campaign = isolated_world_state / "campaigns" / "test"
    campaign.mkdir()
    (isolated_world_state / "active-campaign.txt").write_text("test")
    (campaign / "campaign-overview.json").write_text('{"campaign_name": "Test"}')
    (campaign / "character.json").write_text('{"identity": {"name": "Dog')
    result = subprocess.run(["bash", str(ROOT / "tools" / "gm-session.sh"), "context"],
                            capture_output=True, text=True)
    assert result.returncode == 1
    assert "character.json is not valid JSON" in result.stderr
    assert "No character found" not in result.stdout and "Traceback" not in result.stderr
    assert (campaign / "character.json").read_text() == '{"identity": {"name": "Dog'


def test_a_write_that_fails_raises_and_leaves_the_file_as_it_was(tmp_path):
    """save_json printed "[ERROR] Failed to save" and returned False, which most
    callers never looked at, so a command could go on and print [SUCCESS]."""
    ops = JsonOperations(str(tmp_path))
    ops.save_json("facts.json", {"lore": ["kept"]})
    before = (tmp_path / "facts.json").read_bytes()
    with pytest.raises(JsonFileError, match=r"Can't write .*facts\.json"):
        ops.save_json("facts.json", {"lore": [{"not json": {1, 2}}]})
    assert (tmp_path / "facts.json").read_bytes() == before
    assert not (tmp_path / "facts.tmp").exists()


def test_a_command_stops_when_it_cannot_write(tithonus):
    if os.geteuid() == 0:
        pytest.skip("root can write anywhere")
    campaign = _campaign(tithonus)
    before = (campaign / "facts.json").read_bytes()
    campaign.chmod(0o555)                                # nothing can be created in it
    try:
        result = subprocess.run(
            ["bash", str(ROOT / "tools" / "gm-note.sh"), "A fact that can't be written.",
             "--nowhere"],
            capture_output=True, text=True, env=dict(os.environ, GM_WORLD_STATE_BASE=tithonus))
    finally:
        campaign.chmod(0o755)
    assert result.returncode == 1
    assert "Can't write" in result.stderr and "Traceback" not in result.stderr
    assert "SUCCESS" not in result.stdout
    assert (campaign / "facts.json").read_bytes() == before
