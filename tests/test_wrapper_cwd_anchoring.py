"""Every tool works from any folder: tools/common.sh goes to the project's folder first, since the
managers look for world-state/ in the working directory. A path given with a command
(gm-extract.sh prepare <book>) still counts from where it was typed: CALLER_PWD."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LIVE_ACTIVE_FILE = ROOT / "world-state" / "active-campaign.txt"
FIXTURE = Path(__file__).parent / "fixtures" / "world-state" / "campaigns" / "tithonus"


def _live_campaign():
    """The name of the campaign active on this machine, or None."""
    name = LIVE_ACTIVE_FILE.read_text().strip() if LIVE_ACTIVE_FILE.exists() else ""
    return name if name and (ROOT / "world-state" / "campaigns" / name).is_dir() else None


@pytest.fixture
def elsewhere(tmp_path):
    """A folder that is neither the project's nor a world-state."""
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    return folder


def _run_from(folder, tool, *words):
    return subprocess.run(["bash", str(ROOT / "tools" / tool), *words], cwd=str(folder),
                          capture_output=True, text=True, timeout=300)


def test_a_tool_reads_and_writes_the_campaign_from_another_folder(isolated_world_state, elsewhere):
    campaign = isolated_world_state / "campaigns" / "c"
    shutil.copytree(FIXTURE, campaign)
    (isolated_world_state / "active-campaign.txt").write_text("c")
    assert _run_from(elsewhere, "gm-note.sh", "recent", "1").returncode == 0
    result = _run_from(elsewhere, "gm-time.sh", "set", "2189-10-26 19:30")
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads((campaign / "campaign-overview.json").read_text())["game_time"] == "2189-10-26T19:30"
    assert not (elsewhere / "world-state").exists()


@pytest.mark.skipif(_live_campaign() is None, reason="no campaign is active on this machine")
def test_a_world_state_where_the_command_is_typed_is_not_the_one_read(elsewhere, monkeypatch):
    """Without GM_WORLD_STATE_BASE, whose absolute path would hide a missing `cd`. This only
    reads the live world-state."""
    decoy = elsewhere / "world-state" / "campaigns" / "a-decoy"
    decoy.mkdir(parents=True)
    (decoy / "campaign-overview.json").write_text('{"name": "Decoy"}')
    (elsewhere / "world-state" / "active-campaign.txt").write_text(decoy.name)
    monkeypatch.delenv("GM_WORLD_STATE_BASE", raising=False)
    result = _run_from(elsewhere, "gm-campaign.sh", "list")
    assert result.returncode == 0, result.stderr
    assert _live_campaign() in result.stdout and decoy.name not in result.stdout


# ---------- a path is the one the user typed ----------

def test_a_book_is_found_where_the_command_is_typed_and_its_text_is_kept(isolated_world_state, elsewhere):
    """The chapter lookup, the bible and the narration read the kept text."""
    book = "Chapter 1\n\nThe tavern is on fire.\n"
    (elsewhere / "module.txt").write_text(book)
    result = _run_from(elsewhere, "gm-extract.sh", "prepare", "module.txt", "The Tavern")
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.startswith(f"[SUCCESS] module is in campaign the-tavern, the active one now: {len(book)} characters, in 1 pieces\n")
    assert _run_from(elsewhere, "gm-campaign.sh", "active").stdout == "the-tavern\n"
    kept = isolated_world_state / "campaigns" / "the-tavern" / "source" / "current-document.txt"
    assert kept.read_text().strip() == book.strip()


def test_a_book_that_is_not_there_is_named_with_its_whole_path(isolated_world_state, elsewhere):
    result = _run_from(elsewhere, "gm-extract.sh", "prepare", "no-such-module.txt")
    assert result.returncode == 1
    assert result.stderr == f"[ERROR] File not found: {elsewhere / 'no-such-module.txt'}\n"
