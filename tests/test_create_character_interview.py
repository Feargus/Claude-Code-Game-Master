"""Tests for the character-creation interview text (`/create-character`) and the
routes that lead to it."""

import json
import re
from pathlib import Path

from lib.schemas import validate_character

ROOT = Path(__file__).resolve().parent.parent
COMMAND = ROOT / ".claude" / "commands" / "create-character.md"


def _cmd():
    return COMMAND.read_text(encoding="utf-8")


HYBORIAN_RULESET = {"name": "The Hyborian Age"}


def _make_world(tmp_path, slug, ruleset):
    world = tmp_path / "world-state"
    campaign = world / "campaigns" / slug
    campaign.mkdir(parents=True)
    (world / "active-campaign.txt").write_text(slug, encoding="utf-8")
    (campaign / "ruleset.json").write_text(json.dumps(ruleset), encoding="utf-8")
    return world


def _save(world, payload):
    """Run `create` against `world`."""
    import os
    import subprocess
    return subprocess.run(
        ["bash", str(ROOT / "tools" / "gm-player.sh"), "create", json.dumps(payload), "--replace"],
        capture_output=True, text=True, env={**os.environ, "GM_WORLD_STATE_BASE": str(world)},
    )


def _sheet(world):
    slug = (world / "active-campaign.txt").read_text(encoding="utf-8").strip()
    return json.loads((world / "campaigns" / slug / "character.json").read_text(encoding="utf-8"))


def test_the_save_example_is_a_valid_new_sheet():
    blobs = [json.loads(m.group(1)) for m in re.finditer(r"create <<'EOF'\n(\{.*?\})\nEOF", _cmd())]
    assert blobs, "expected a create example"
    for blob in blobs:
        assert "hp" not in blob and "ac" not in blob
        assert set(blob["stats"]["attributes"]) == {"STR", "AGI", "DFT", "VIG", "LOG", "ITU", "NRV", "PRS", "EMP"}
        assert set(blob["look"]) == {"physique", "style", "presence"}
        assert set(blob) - {"untrained"} <= {"identity", "look", "personality", "stats", "body",
                                             "items", "possessions"}


def test_a_sheet_without_race_or_class_saves_and_validates(tmp_path):
    world = _make_world(tmp_path, "conan-live", HYBORIAN_RULESET)
    r = _save(world, {"identity": {"name": "Nameless"},
                      "stats": {"attributes": {"STR": 14, "AGI": 11, "VIG": 13}}})
    assert r.returncode == 0, r.stdout + r.stderr
    ok, errs = validate_character(_sheet(world))
    assert ok, errs
