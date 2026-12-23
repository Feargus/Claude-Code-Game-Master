"""A first run, with no campaign yet: no command fails without saying why, and none reaches
the live world-state. And a campaign's name never leads out of campaigns/, since deleting one
deletes its whole folder.

These run the real wrappers, but never against the live world-state: every test sets
GM_WORLD_STATE_BASE to an empty tree under tmp_path, which is the state without a campaign.
"""

import subprocess
from pathlib import Path

import pytest

from lib.campaign_manager import CampaignManager

PROJECT_ROOT = Path(__file__).parent.parent
NOT_A_CAMPAIGN = ["../rag", "..", ".", "/tmp", "campaigns/keeper", ""]


def _run(*args):
    return subprocess.run(["bash", str(PROJECT_ROOT / "tools" / args[0]), *args[1:]],
                          capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)


@pytest.mark.parametrize("words", [("gm-session.sh", "context"), ("gm-extract.sh", "wait"),
                                   ("gm-campaign.sh", "path"), ("gm-campaign.sh", "active")])
def test_a_command_that_needs_a_campaign_says_so(isolated_world_state, words):
    result = _run(*words)
    assert result.returncode == 1 and result.stdout == ""
    assert result.stderr.startswith("[ERROR] No ") and "gm-campaign.sh switch" in result.stderr


def test_without_the_language_model_no_campaign_is_played(dcc_world, monkeypatch, tmp_path):
    """One check where a command starts says what is missing and how to get it, so nothing
    after it has to think of that. What needs no campaign runs."""
    monkeypatch.setenv("GM_EMBEDDER", "")
    monkeypatch.setenv("GM_MODELS_DIR", str(tmp_path / "models"))
    for words in (("gm-note.sh", "The ferry sank."), ("gm-player.sh", "show"),
                  ("gm-extract.sh", "prepare", "book.txt")):
        result = _run(*words)
        assert (result.returncode, result.stdout) == (1, ""), words
        assert result.stderr == ("[ERROR] Semantic recall isn't installed, and every campaign needs it: "
                                 "bash tools/gm-recall.sh setup (the model files, 217 MB).\n")
    assert "not installed: no campaign can be played until it is" in _run("gm-recall.sh", "status").stdout
    assert _run("gm-campaign.sh", "list").returncode == 0


def test_a_typo_reports_the_typo_not_the_campaign(isolated_world_state):
    """The words are read first (help: tests/test_help.py)."""
    result = _run("gm-session.sh", "contxt")
    assert result.returncode == 1
    assert "no command 'contxt'. It has: context, move, " in result.stderr
    assert "No active campaign" not in result.stderr


def test_wrappers_never_touch_the_live_world_state(isolated_world_state):
    """The live pointer is not read, moved or written; what the wrappers do lands under tmp_path."""
    live_active = PROJECT_ROOT / "world-state" / "active-campaign.txt"
    before = live_active.read_bytes() if live_active.exists() else None
    before_mtime = live_active.stat().st_mtime_ns if live_active.exists() else None

    _run("gm-session.sh", "context")
    assert "No campaigns found" in _run("gm-campaign.sh", "list").stdout

    after = live_active.read_bytes() if live_active.exists() else None
    assert after == before
    if before_mtime is not None:
        assert live_active.stat().st_mtime_ns == before_mtime
    assert not (isolated_world_state / "active-campaign.txt").exists()


@pytest.fixture
def keeper(isolated_world_state):
    """A campaign, and a folder beside campaigns/ that no name may reach."""
    (isolated_world_state / "campaigns" / "keeper").mkdir()
    (isolated_world_state / "rag").mkdir()
    return isolated_world_state


def test_deleting_never_leaves_the_campaigns_folder(keeper):
    """campaigns/../rag is a folder too, but no campaign."""
    for name in NOT_A_CAMPAIGN:
        result = _run("gm-campaign.sh", "delete", name, "--yes")
        assert result.returncode == 1 and "Nothing" not in result.stdout, name
        assert result.stderr.startswith(f"[ERROR] No campaign '{name}'"), result.stderr
        assert (keeper / "rag").is_dir() and (keeper / "campaigns" / "keeper").is_dir(), name


def test_deleting_asks_first(keeper):
    """There is no terminal to ask on here: without --yes nothing is deleted. A flag alone is
    no campaign's name."""
    folder = keeper / "campaigns" / "keeper"
    for words, said in ((["--yes"], "missing: <name>"), (["keeper"], "add --yes. Nothing was deleted")):
        result = _run("gm-campaign.sh", "delete", *words)
        assert result.returncode == 1 and said in result.stderr, result.stderr
        assert folder.is_dir()
    result = _run("gm-campaign.sh", "delete", "Keeper", "--yes")
    assert result.returncode == 0 and not folder.exists(), result.stderr


def test_a_name_resolves_only_to_a_folder_in_campaigns(keeper):
    """The same one layer down, where every caller (switch, delete, path) reaches it."""
    (keeper / "campaigns" / "curse-of-strahd").mkdir()
    manager = CampaignManager(str(keeper))
    for name in (*NOT_A_CAMPAIGN, str(keeper / "rag")):
        assert manager.get_campaign_path(name) is None, name
    for name, folder in (("keeper", "keeper"), ("Curse of Strahd", "curse-of-strahd"),
                         ("curse-of-strahd", "curse-of-strahd")):
        assert manager.get_campaign_path(name) == keeper / "campaigns" / folder
