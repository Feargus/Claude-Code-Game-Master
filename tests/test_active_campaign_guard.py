"""Campaigns on disk, none active: a command that needs one says so (cli_output.
require_campaign), and names the two commands that fix it.

These run the real wrappers, but never against the live world-state: the fixture
builds the "campaigns on disk, none active" state under tmp_path and points
GM_WORLD_STATE_BASE at it. The player's active-campaign.txt is never touched.
"""

import subprocess
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).parent.parent

# One state-reading verb per guarded wrapper.
STATE_VERBS = [
    ("tools/gm-session.sh", "context"),
    ("tools/gm-enhance.sh", "find", "Anyone"),
]


@pytest.fixture
def no_active_campaign(isolated_world_state):
    """A world-state with a campaign on disk but nothing selected — the exact
    state the guard exists for, built fresh under tmp_path."""
    (isolated_world_state / "campaigns" / "some-campaign").mkdir()
    assert not (isolated_world_state / "active-campaign.txt").exists()
    return isolated_world_state


def _run(*args):
    return subprocess.run(
        ["bash", *args],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )


@pytest.mark.parametrize("argv", STATE_VERBS, ids=lambda a: a[0])
def test_state_verb_refuses_without_active_campaign(no_active_campaign, argv):
    result = _run(*argv)
    output = result.stdout + result.stderr
    assert result.returncode != 0, f"{argv} succeeded without a campaign: {output}"
    assert "No active campaign. This command needs one." in output
    assert "gm-campaign.sh list" in output
    assert "gm-campaign.sh switch" in output


@pytest.mark.parametrize("argv", STATE_VERBS, ids=lambda a: a[0])
def test_state_verb_prints_no_traceback(no_active_campaign, argv):
    result = _run(*argv)
    output = result.stdout + result.stderr
    assert "Traceback" not in output, f"{argv} leaked a traceback: {output}"


def test_a_typo_reports_the_typo_not_the_campaign(no_active_campaign):
    """The words are read first (help: tests/test_help.py)."""
    result = _run("tools/gm-session.sh", "contxt")
    assert result.returncode == 1
    assert "no command 'contxt'. It has: context, move, " in result.stderr
    assert "No active campaign" not in result.stderr


def test_the_guarded_run_stays_inside_tmp_path(no_active_campaign):
    """Isolation itself: the live pointer keeps its bytes and its mtime, and the
    wrappers wrote nothing new into the live tree."""
    live_active = PROJECT_ROOT / "world-state" / "active-campaign.txt"
    before = live_active.read_bytes() if live_active.exists() else None
    before_mtime = live_active.stat().st_mtime_ns if live_active.exists() else None

    for argv in STATE_VERBS:
        _run(*argv)

    after = live_active.read_bytes() if live_active.exists() else None
    assert after == before
    if before_mtime is not None:
        assert live_active.stat().st_mtime_ns == before_mtime
