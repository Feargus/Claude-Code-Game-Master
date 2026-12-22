"""One slug rule, one campaign directory.

A campaign name reaches the filesystem through two paths, campaign creation
(CampaignManager) and a book's import (AgentExtractor). They must agree, or an import
writes its book into a directory the campaign tools never look at. The slug must also
never be empty: joined onto campaigns/ it would name every campaign.
"""

import pytest

from lib.agent_extractor import AgentExtractor
from lib.campaign_manager import CampaignManager

TRICKY_NAMES = [
    ("Baldur's Gate: Book 1", "baldur-s-gate-book-1"),
    ("Hack  &  Slash", "hack-slash"),
    ("Curse of Strahd v2.0", "curse-of-strahd-v2-0"),
]


@pytest.mark.parametrize("name,expected", TRICKY_NAMES)
def test_both_slug_paths_land_in_one_directory(name, expected, tmp_path):
    world_state = tmp_path / "world-state"

    manager = CampaignManager(str(world_state))
    campaign_path = manager.create(name, campaign_name=name)
    assert campaign_path is not None
    assert campaign_path.name == expected

    # Extraction must reuse the directory campaign creation already made.
    extractor = AgentExtractor(str(world_state), campaign_name=name)
    assert extractor.extraction_dir.name == expected

    campaigns = sorted(p.name for p in (world_state / "campaigns").iterdir())
    assert campaigns == [expected], "the name must land in exactly one directory"

    # The Step 2 switch resolves the DISPLAY name to that same directory.
    assert manager.set_active(name) is True
    assert manager.get_active() == expected


@pytest.mark.parametrize("name", ["龍の伝説", "!!!", "...", " "])
def test_names_without_ascii_alphanumerics_still_get_a_usable_slug(name, tmp_path):
    slug = CampaignManager._slugify(name)
    assert slug, "an empty slug would resolve to the campaigns root"
    assert slug == CampaignManager._slugify(name), "must be deterministic"

    # Usable as a real directory, and distinct per name.
    manager = CampaignManager(str(tmp_path / "world-state"))
    campaign_path = manager.create(name, campaign_name=name)
    assert campaign_path is not None and campaign_path.name == slug


def test_distinct_non_ascii_names_do_not_collide():
    assert CampaignManager._slugify("龍の伝説") != CampaignManager._slugify("鬼の伝説")


@pytest.mark.parametrize("lookup", ["Keeper", "KEEPER", "keeper/"])
def test_resolution_returns_the_canonical_on_disk_spelling(lookup, tmp_path):
    """macOS matches case variants on the filesystem, so a plain is_dir() check
    echoed "Keeper" back for the on-disk "keeper" — the wrong spelling then
    reaches env vars and case-sensitive comparisons. A trailing slash echoed the
    same way."""
    world_state = tmp_path / "world-state"
    manager = CampaignManager(str(world_state))
    manager.create("Keeper", campaign_name="Keeper")

    assert manager._resolve_name(lookup) == "keeper"


def test_sanitize_name_does_not_stem_the_campaign_name(tmp_path):
    """A dotted campaign name keeps its suffix — stemming split it into two dirs."""
    extractor = AgentExtractor(str(tmp_path / "world-state"), "Curse of Strahd v2.0")
    assert extractor.extraction_dir.name == "curse-of-strahd-v2-0"
