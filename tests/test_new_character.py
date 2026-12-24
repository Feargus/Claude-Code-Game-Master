"""Tests for `gm-player.sh create`: the sheet (sheet.py's sections) with its
defaults, and the wiring (overwrite guard, --replace archiving, the overview,
canon NPCs)."""

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from lib.campaign_manager import CampaignManager
from lib.new_character import CharacterCreator
from lib.sheet import ATTRIBUTES

ROOT = Path(__file__).resolve().parent.parent
COMMON = ("Brawling", "Throwing", "Evasion", "Guard", "Endurance", "Composure", "Athletics",
          "Acrobatics", "Stealth", "Awareness", "Investigation", "Insight", "Persuasion",
          "Deception")
RULESET = {"rules": [{"name": "Drift", "block": "counter", "held_by": "player",
                      "range": [0, 10], "start": 0, "known": True,
                      "summary": "How far the self has drifted.", "when": "After a resleeve.",
                      "results": [{"from": 5, "text": "Strangers' memories."}]}]}


@pytest.fixture
def campaign(isolated_world_state):
    directory = isolated_world_state / "campaigns" / "test"
    directory.mkdir()
    (isolated_world_state / "active-campaign.txt").write_text("test")
    (directory / "ruleset.json").write_text(json.dumps(RULESET))
    return directory


def _named(name, **sections):
    return dict(sections, identity=dict(sections.get("identity") or {}, name=name))


def _create(*args, data=None):
    words = [json.dumps(data)] if data is not None else []
    return subprocess.run(["bash", str(ROOT / "tools" / "gm-player.sh"), "create", *words, *args],
                          capture_output=True, text=True, env=os.environ)


def _ok(result, campaign=None):
    """The sheet the command saved (the active campaign's, unless given)."""
    assert result.returncode == 0, result.stdout + result.stderr
    campaign = campaign or CampaignManager().get_active_campaign_dir()
    return json.loads((Path(campaign) / "character.json").read_text())


def _error(result):
    assert result.returncode == 1
    return result.stderr


def _sheet(campaign):
    return json.loads((campaign / "character.json").read_text())


# --- The sheet ---

def test_a_name_alone_gets_every_default(campaign):
    sheet = _ok(_create(data=_named("Mara")))
    assert sheet == _sheet(campaign)
    assert set(sheet) == {"identity", "stats", "body", "items", "possessions", "progress", "status"}
    assert sheet["progress"] == {"level": 0, "xp": 0, "practice": {}}
    assert sheet["stats"]["attributes"] == dict.fromkeys(ATTRIBUTES, 12)
    assert sheet["stats"]["luck"] == {"current": 7, "max": 7}
    assert sheet["possessions"] == {"credits": 20}
    assert sheet["stats"]["skills"] == dict.fromkeys(COMMON, 0)
    assert sheet["stats"]["traits"] == {} and sheet["stats"]["perks"] == {}
    assert set(sheet["body"]["zones"]) == {"head", "chest", "groin", "left_arm", "right_arm",
                                           "left_leg", "right_leg"}
    assert sheet["status"] == {"state": "alive", "conditions": []}
    assert sheet["items"] == {"gear": [], "inventory": []}


def test_the_worlds_rules_start_at_their_start_or_the_interviews_value(campaign):
    """The world's own rules are not on the sheet (world_rules.py): a rule the player
    holds starts at its start, or at the value the interview gives under "rules"."""
    sheet = _ok(_create(data=dict(_named("Mara"), rules={"drift": 6})))
    assert "counters" not in sheet["stats"] and "rules" not in sheet
    state = json.loads((campaign / "rule-state.json").read_text())
    assert state["player"]["Drift"]["value"] == 6 and state["player"]["Drift"]["on"] == ["from 5"]
    for wrong, why in (({"Drift": 11}, "goes from 0 to 10"), ({"Heat": 1}, "No rule 'Heat'")):
        assert why in _error(_create("--replace", data=dict(_named("Ines"), rules=wrong)))
    assert _sheet(campaign)["identity"]["name"] == "Mara"          # nothing was saved


def test_a_hand_over_moves_the_values_with_the_people(campaign):
    _ok(_create(data=dict(_named("Mara"), rules={"Drift": 3})))
    ruleset = json.loads((campaign / "ruleset.json").read_text())
    ruleset["rules"][0]["held_by"] = ["player", "npc"]
    (campaign / "ruleset.json").write_text(json.dumps(ruleset))
    _ok(_create("--replace", data=_named("Ines")))
    state = json.loads((campaign / "rule-state.json").read_text())
    assert state["npc:Mara"]["Drift"]["value"] == 3 and "player" not in state


def test_the_interviews_example_saves(campaign):
    """The GM writes the sheet after the example in /create-character."""
    text = (ROOT / ".claude" / "commands" / "create-character.md").read_text(encoding="utf-8")
    data = json.loads(re.search(r"gm-player.sh create <<'EOF'\n(\{.*\})\nEOF", text).group(1))
    skills = _ok(_create(data=data))["stats"]["skills"]
    assert "Brawling" not in skills and skills["Guard"] == 0 and skills["Piloting"] == 4


def test_given_values_are_kept_whatever_they_are(campaign):
    sheet = _ok(_create(data=_named(
        "Mara", identity={"race": "AI", "role": "anything at all"},
        look={"physique": "tall", "style": "chrome and denim", "presence": "fills a room"},
        personality={"big_five": "o1 c-2 e3 a-1 n2", "voice": "clipped"},
        stats={"attributes": {"agi": 18, "LOG": 6}, "skills": {"Piloting": 5}, "luck": 1,
               "traits": {"Vat-grown": "+2 Endurance, -2 Composure"}},
        progress={"level": 2})))
    assert sheet["identity"] == {"name": "Mara", "race": "AI", "role": "anything at all"}
    assert sheet["look"]["style"] == "chrome and denim"
    assert sheet["personality"]["big_five"] == "O1 C-2 E3 A-1 N2"
    assert sheet["stats"]["attributes"]["AGI"] == 18 and sheet["stats"]["attributes"]["LOG"] == 6
    assert sheet["stats"]["skills"] == dict(dict.fromkeys(COMMON, 0), Piloting=5)
    assert sheet["stats"]["luck"] == {"current": 1, "max": 1}
    assert sheet["progress"]["level"] == 2


def test_common_skills_start_at_zero_unless_raised_or_left_out(campaign):
    """Everyday skills are on every sheet, at 0 or more; the rest stays off it (untrained,
    −3). No negative value ever lands on the sheet."""
    sheet = _ok(_create(data=dict(_named("Mara", stats={"skills": {"brawling": 4, "long guns": 2}}),
                                  untrained=["deception"])))
    skills = sheet["stats"]["skills"]
    assert skills["Brawling"] == 4 and skills["Long guns"] == 2   # canon spelling
    assert skills["Guard"] == 0 and "Deception" not in skills and "Handguns" not in skills
    assert min(skills.values()) >= 0
    assert "untrained" not in sheet


def test_armor_cyberware_and_items(campaign):
    sheet = _ok(_create(data=_named(
        "Mara",
        body={"armor": [{"name": "Long coat", "zones": {"chest": 1, "left_arm": 1}},
                        {"name": "Vest", "zones": {"chest": 2}}],
              "cyberware": [{"name": "Cybereye", "zone": "head", "effect": "zoom"}]},
        items={"gear": ["pistol: her uncle's, pulls left", {"name": "holdout", "concealed": True}],
               "inventory": ["lockpicks"]})))
    armor = sheet["body"]["armor"]
    assert [a["name"] for a in armor] == ["Long coat", "Vest"]   # outermost first
    assert armor[1]["zones"]["chest"] == {"boxes": 2, "damage": 0}
    assert sheet["body"]["cyberware"][0]["boxes"] == 1
    assert sheet["items"]["gear"] == [{"name": "pistol", "note": "her uncle's, pulls left"},
                                      {"name": "holdout", "concealed": True}]
    assert sheet["items"]["inventory"] == [{"name": "lockpicks"}]


def test_left_out_attributes_are_named_in_the_human_output(campaign):
    result = subprocess.run(["bash", str(ROOT / "tools" / "gm-player.sh"), "create",
                             json.dumps(_named("Mara", stats={"attributes": {"AGI": 14}}))],
                            capture_output=True, text=True, env=os.environ)
    assert "Mara enters the world" in result.stdout
    assert "default d12: STR, DFT" in result.stdout


@pytest.mark.parametrize("data, message", [
    ({}, "identity.name"),
    (_named("Mara", stats={"attributes": {"DEX": 12}}), "Unknown attribute"),
    (_named("Mara", stats={"attributes": {"AGI": 1}}), "die size"),
    (_named("Mara", body={"cyberware": [{"name": "Tail", "zone": "tail"}]}), "Unknown zone"),
    (_named("Mara", stats={"skills": {"default": 2}}), "not a skill"),
    (_named("Mara", stats={"skills": {"Lockpicking": 2}}), "No skill 'Lockpicking'. Did you mean: Larceny"),
    (_named("Mara", stats={"skills": {"Handguns": -1}}), "Leave an untrained skill off the sheet"),
    (dict(_named("Mara"), untrained=["Handguns"]), "not a common skill"),
    (dict(_named("Mara", stats={"skills": {"Brawling": 1}}), untrained=["brawling"]), "both"),
    (_named("Mara", personality={"big_five": "ENTJ"}), "Big Five"),
    (_named("Mara", look={"hair": "red"}), "no field 'hair'"),
    (_named("Mara", secret={"x": 1}), "Unknown section"),
])
def test_refusals_leave_no_sheet(campaign, data, message):
    assert message in _error(_create(data=data))
    assert not (campaign / "character.json").exists()


# --- The wiring ---

def test_an_existing_character_is_not_overwritten(campaign):
    _ok(_create(data=_named("Mara")))
    assert "already plays" in _error(_create(data=_named("Vex")))
    assert _sheet(campaign)["identity"]["name"] == "Mara"


def test_replace_archives_the_old_character(campaign):
    _ok(_create(data=_named("Mara")))
    _ok(_create("--replace", data=_named("Vex")))
    assert _sheet(campaign)["identity"]["name"] == "Vex"
    assert json.loads((campaign / "fallen" / "mara.json").read_text())["identity"]["name"] == "Mara"
    npcs = json.loads((campaign / "npcs.json").read_text())
    assert npcs["Mara"]["status"]["former_player_character"] is True   # an NPC now


def test_the_overview_records_the_character(campaign):
    _ok(_create(data=_named("Mara")))
    overview = json.loads((campaign / "campaign-overview.json").read_text())
    assert overview["current_character"] == "Mara"


def test_canon_takes_the_npcs_sheet_and_leaves_npcs_json(tithonus):
    env = {**os.environ, "GM_WORLD_STATE_BASE": str(tithonus)}
    camp = Path(tithonus) / "campaigns" / "tithonus"
    before = json.loads((camp / "npcs.json").read_text())["Pell Mardi"]
    result = subprocess.run(["bash", str(ROOT / "tools" / "gm-player.sh"), "create",
                             json.dumps({"identity": {"role": "game guide"}}),
                             "--canon", "pell mardi", "--replace"],
                            capture_output=True, text=True, env=env)
    sheet = _ok(result, camp)
    assert sheet["identity"]["name"] == "Pell Mardi" and sheet["identity"]["role"] == "game guide"
    assert sheet.get("look") == before.get("look")                    # carried over
    had = before["stats"]                                             # the rest by "default"
    assert sheet["stats"]["attributes"] == {
        a: had["attributes"].get(a, had["attributes"]["default"]) for a in ATTRIBUTES}
    assert sheet["stats"]["skills"] == {**dict.fromkeys(COMMON, 0), **had["skills"]}
    assert "Pell Mardi" not in json.loads((camp / "npcs.json").read_text())


def test_a_canon_character_lacks_the_skills_the_npc_was_bad_at(campaign):
    """An NPC's skill can be negative, and `default` counts for those not listed; a
    character lacks such a skill, unless the interview gives it."""
    (campaign / "npcs.json").write_text(json.dumps({"Mags": {"identity": {"name": "Mags"}, "stats": {
        "attributes": {"STR": 9, "default": 10}, "skills": {"Composure": -2, "Tech": 3, "Insight": -1}}},
        "Vex": {"identity": {"name": "Vex"}, "stats": {"skills": {"default": -1, "Guard": 2}}}}))
    made = CharacterCreator().create({"stats": {"skills": {"Insight": 1}}}, canon="Mags")
    assert made["success"], made
    stats = made["character"]["stats"]
    assert "Composure" not in stats["skills"] and stats["skills"]["Insight"] == 1
    assert (stats["attributes"]["STR"], stats["attributes"]["EMP"]) == (9, 10)
    made = CharacterCreator().create({}, canon="Vex", replace=True)
    assert made["success"] and made["character"]["stats"]["skills"] == {"Guard": 2}


def test_canon_unknown_npc_is_refused(campaign):
    assert "Nobody" in _error(_create("--canon", "Nobody", data=_named("Nobody")))


def test_creating_a_character_moves_nothing(isolated_world_state):
    """The opening (gm-session.sh opening) comes after the character, so creating
    one leaves the position as it is."""
    cm = CampaignManager()
    cdir = cm.create("Hyboria", "Hyboria")
    assert cm.set_active("Hyboria")
    ov = json.loads((cdir / "campaign-overview.json").read_text())
    ov["player_position"] = {"current_location": "The Tigress"}
    (cdir / "campaign-overview.json").write_text(json.dumps(ov), encoding="utf-8")
    assert CharacterCreator().create(_named("Conan", identity={"background": "a pirate"}))["success"]
    ov = json.loads((cdir / "campaign-overview.json").read_text())
    assert ov["player_position"] == {"current_location": "The Tigress"}


# ---------- aliases: the shorter names the story uses ----------

def _npcs(campaign, **npcs):
    (campaign / "npcs.json").write_text(json.dumps(
        {name: {"identity": dict({"name": name}, **identity)} for name, identity in npcs.items()}))


def test_a_name_of_several_words_needs_its_aliases(campaign):
    """Facts, triggers and rolls find someone only by a name they know."""
    refused = CharacterCreator().create(_named("Dogen Mabuchi"))
    assert not refused["success"] and '"aliases"' in refused["error"] and '["Dogen"]' in refused["error"]
    assert not (campaign / "character.json").exists()

    made = CharacterCreator().create(_named("Dogen Mabuchi", identity={"aliases": ["Dogen", " Dogen "]}))
    assert made["success"] and made["character"]["identity"]["aliases"] == ["Dogen"]


def test_no_shorter_name_is_an_answer_and_one_word_needs_none(campaign):
    made = CharacterCreator().create(_named("Old Iron", identity={"aliases": []}))
    assert made["success"] and "aliases" not in made["character"]["identity"]
    assert CharacterCreator().create(_named("Mara"), replace=True)["success"]


def test_an_alias_that_names_someone_else_is_refused(campaign):
    _npcs(campaign, **{"Mama Seo": {"aliases": ["Seo"]}})
    for alias, why in [("Seo", "already names npc:Mama Seo"), ("player", "a word ids use"),
                       ("Dogen Mabuchi", "own name")]:
        refused = CharacterCreator().create(_named("Dogen Mabuchi", identity={"aliases": [alias]}))
        assert not refused["success"] and why in refused["error"], (alias, refused["error"])


def test_a_canon_character_keeps_the_npcs_aliases(campaign):
    _npcs(campaign, **{"Mama Seo": {"aliases": ["Seo"]}, "Tomas Reyes": {}})
    made = CharacterCreator().create({}, canon="Mama Seo")
    assert made["success"] and made["character"]["identity"]["aliases"] == ["Seo"]
    refused = CharacterCreator().create({}, canon="Tomas Reyes", replace=True)
    assert not refused["success"] and '["Tomas"]' in refused["error"]


def test_aliases_are_corrected_with_the_alias_command(campaign):
    from lib.player_manager import PlayerManager
    from lib.world_ids import WorldIds
    _npcs(campaign, **{"Mama Seo": {"aliases": ["Seo"]}})
    CharacterCreator().create(_named("Dogen Mabuchi", identity={"aliases": []}))
    manager = PlayerManager()
    assert manager.change_aliases(["Dogen", "the Dog"], [])["aliases"] == ["Dogen", "the Dog"]
    assert not manager.change_aliases(["Seo"], [])["success"]
    assert manager.change_aliases([], ["the dog"])["aliases"] == ["Dogen"]
    ids = WorldIds(manager.json_ops)
    assert ids.resolve("dogen") == ("player", "")
    assert ids.mentioned("Juniper told Dogen about the key.") == ["player"]
