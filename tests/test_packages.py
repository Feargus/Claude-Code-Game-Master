"""What a world plays with (lib/packages.py): its packages, which its bible lists. The scripts read the
skills and the example enemies from them, and the brief has the GM load them."""

from pathlib import Path

import pytest

import packages
from brief import Brief
from json_ops import JsonOperations
from session_manager import SessionManager
from skill_contest import build_parser, find_sheet, run_contest
from skills import canon, find
from stat_block import repo_mobs
from tests.campaign_helpers import refused
from tests.test_skill_contest import DODGE, SHOOT, campaign  # noqa: F401  (the fixture)
from world_bible import WorldBible

ROOT = Path(__file__).resolve().parent.parent


def _plays_with(folder, *names):
    JsonOperations(str(folder)).save_json("world-bible.json", {"name": "A world", "packages": list(names)})


def test_a_world_without_packages_has_what_every_world_has(campaign):  # noqa: F811
    _plays_with(campaign)
    assert len(canon(campaign)) == 22 and "handguns" not in canon(campaign) and "larceny" in canon(campaign)
    assert "rat" in repo_mobs(campaign) and "corp guard" not in repo_mobs(campaign)
    assert "Unknown name 'corp guard'" in refused(find_sheet, campaign, "corp guard")
    said = refused(run_contest, build_parser().parse_args([*SHOOT, *DODGE, "--weapon", "Hunting rifle"]))
    assert "This world has no Long guns: it comes with system-firearms" in said


def test_each_package_brings_its_own(campaign):  # noqa: F811
    _plays_with(campaign, "system-firearms")
    assert find(campaign, "long guns")["package"] == "system-firearms"
    assert "it comes with system-netrunning" in refused(find, campaign, "Netrunning")
    _plays_with(campaign, "world-dystopia", "system-machines")
    assert "corp guard" in repo_mobs(campaign) and find(campaign, "Tech")["anchor"] == "LOG"


def test_a_medieval_world_with_magic(campaign):  # noqa: F811
    _plays_with(campaign, "world-medieval", "magic-elements")
    assert len(canon(campaign)) == 22 + 5 + 7 and [find(campaign, e)["anchor"] for e in ("fire", "spirit", "death")] == ["PRS", "LOG", "NRV"]
    assert {"man-at-arms", "hill troll", "rat"} <= set(repo_mobs(campaign)) and "ganger" not in repo_mobs(campaign)
    bolt = run_contest(build_parser().parse_args(["--active", "bandit", "Fire", "DFT", "NRV", "PRS", *DODGE, "--weapon", "bolt of fire", "0", "5"]))
    assert not bolt["lines"] or bolt["lines"][0].startswith("[DO] It hits: ")
    assert "it comes with world-dystopia" in refused(find, campaign, "Corpspeak")


def test_a_world_that_doesnt_say_plays_as_a_cyberpunk_one_does(campaign):  # noqa: F811
    assert packages.of(campaign) == list(packages.CYBERPUNK)       # no bible, or one that says nothing of it
    assert len(canon(campaign)) == 31 and len(repo_mobs(campaign)) == 10


@pytest.mark.parametrize("listed, why", [
    ("world-dystopia", "packages is a list of names"), (["system-magic"], "there is no package 'system-magic' (there are: world-dystopia, "),
    (["world-dystopia", "world-other"], "one world at most, not world-dystopia and world-other"),
    (["magic-elements", "system-firearms", "magic-other"], "one magic at most, not magic-elements and magic-other")])
def test_what_a_bible_cant_list(tithonus, monkeypatch, listed, why):
    monkeypatch.setattr(packages, "there_are", lambda: ["world-dystopia", "world-other", "magic-elements", "magic-other", "system-firearms"])
    assert why in refused(WorldBible(tithonus).write, {"packages": listed})


def test_the_brief_has_the_gm_load_them(tithonus):
    assert "[DO] Load what this world plays with, if you haven't in this session, and keep to it: the skills world-dystopia, " \
        "system-machines, system-firearms, " in Brief(SessionManager(tithonus)).text()
    WorldBible(tithonus).write({"packages": []})
    assert "Load what this world plays with" not in Brief(SessionManager(tithonus)).text()


def test_a_new_world_chooses_from_all_there_are():
    """What the table in /new-game doesn't name, no new world would get."""
    text = (ROOT / ".claude" / "commands" / "new-game.md").read_text(encoding="utf-8")
    assert [name for name in packages.there_are() if f"| `{name}` |" not in text] == []
    assert set(packages.CYBERPUNK) <= set(packages.there_are())
