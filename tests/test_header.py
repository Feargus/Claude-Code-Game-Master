"""The header (lib/header.py, gm-session.sh header): one line printed from the records,
the last line of every reply in play. Every time the place, the date and the time, the
values of the world's own rules that the player may see, and the credits; the worst wound
still healing; a level-up due."""

from pathlib import Path

from lib import header
from lib.json_ops import JsonOperations
from tests.campaign_helpers import still

CAMPAIGN = "tithonus"


def _ops(tithonus, xp=0):
    """Unhurt, on another day, in a world without rules of its own and with no word for
    its money."""
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN))
    still(ops.world_state_dir)
    overview = ops.load_json("campaign-overview.json")
    overview["game_time"] = "2189-10-26T04:30"
    overview["player_position"]["current_location"] = "Bleach Alley"
    ops.save_json("campaign-overview.json", overview)
    sheet = ops.load_json("character.json")
    sheet["progress"] = {"level": 0, "xp": xp}
    sheet["possessions"]["credits"] = 28
    sheet["body"]["zones"] = {}
    ops.save_json("character.json", sheet)
    bible = ops.load_json("world-bible.json")
    del bible["currency"]
    ops.save_json("world-bible.json", bible)
    return ops


def _set(ops, name, change):
    data = ops.load_json(name)
    change(data)
    ops.save_json(name, data)


def test_the_date_and_the_credits_every_time(tithonus):
    ops = _ops(tithonus)
    before = ops.load_json("campaign-overview.json")
    for _ in range(2):
        assert header.line(ops) == "Bleach Alley · Monday, 26 October 2189 · 04:30 · 28 credits"
    assert ops.load_json("campaign-overview.json") == before      # it only reads
    _set(ops, "character.json", lambda s: s["possessions"].update(credits=3))
    _set(ops, "campaign-overview.json", lambda o: o.update(game_time="2189-10-27T09:15"))
    assert header.line(ops) == "Bleach Alley · Tuesday, 27 October 2189 · 09:15 · 3 credits"


def test_the_values_the_player_may_see(tithonus):
    """The campaign's rules held by the world, then those held by the character, in each
    kind's own summary, unless hidden; nothing held by anyone else."""
    from lib import world_rules
    ops = _ops(tithonus)

    def rule(name, **more):
        return {"name": name, "summary": f"{name}.", "when": "When it happens.", **more}
    world_rules.define(ops, [
        rule("Bleed", block="counter", held_by="player", range=[0, 6]),
        rule("Cascade", block="counter", held_by=["player", "npc"], range=[0, 6], known=False),
        rule("Air", block="counter", held_by="world", range=[0, 5], start=4),
        rule("Rot", block="counter", held_by="world", range=[0, 5], known=False),
        rule("Curfew", block="states", held_by="world", start="off",
             states={"off": {"text": "Streets open.", "moves": {"on": "an order"}},
                     "on": {"text": "Streets shut.", "moves": {"off": "an order"}}}),
        rule("Grudge", block="counter", held_by="faction", range=[0, 5])])
    assert header.line(ops) == ("Bleach Alley · Monday, 26 October 2189 · 04:30 · Air 4/5 · "
                                "Curfew: off · Bleed 0/6 · 28 credits")
    world_rules.change(ops, "Bleed", by=2)
    world_rules.set_known(ops, "Cascade", "player", known=True)
    assert " · Curfew: off · Bleed 2/6 · Cascade 0/6 · 28 credits" in header.line(ops)


def test_the_worst_wound_and_a_level_up(tithonus):
    ops = _ops(tithonus, xp=150)

    def hurt(sheet):
        zones = sheet.setdefault("body", {}).setdefault("zones", {})
        zones["left_arm"] = {"wounds": 1}
        zones["chest"] = {"wounds": 2}
        zones["right_leg"] = {"wounds": 2}
        zones["left_leg"] = {"wounds": 4}              # destroyed: on the sheet, not here
    _set(ops, "character.json", hurt)
    assert header.line(ops) == ("Bleach Alley · Monday, 26 October 2189 · 04:30 · 28 credits · "
                                "chest, right leg injured · level-up due")


def test_amounts_are_in_the_worlds_money(tithonus, capsys):
    """The bible's `currency` (plural) names the money wherever an amount is shown;
    without it, credits. The data and the commands stay `credits`."""
    from lib.player_manager import PlayerManager
    from lib.world_bible import currency, problems
    ops = _ops(tithonus)
    assert currency(ops) == "credits"
    _set(ops, "world-bible.json", lambda b: b.update(currency="tallies"))
    assert currency(ops) == "tallies"
    assert header.line(ops).endswith(" · 28 tallies")
    PlayerManager(tithonus).modify_credits(9)
    out = capsys.readouterr().out
    assert out == "[SUCCESS] 37 tallies now\n"
    assert ops.load_json("character.json")["possessions"]["credits"] == 37
    bible = ops.load_json("world-bible.json")
    assert problems({**bible, "currency": " "})[-1].startswith("currency is the word")


def test_a_location_in_a_site_by_its_own_name(tithonus):
    """The player reads the header: a location in a site is named as itself, never
    by the "<site>#<location>" key."""
    ops = _ops(tithonus)
    _set(ops, "campaign-overview.json", lambda o: o["player_position"].update(
        current_location="The Vat District#Saito-Vance Tower Atrium"))
    assert header.line(ops).startswith("Saito-Vance Tower Atrium · ")


def test_the_campaign_menu_names_the_place_the_same_way(tithonus):
    import os
    import subprocess
    ops = _ops(tithonus)
    _set(ops, "campaign-overview.json", lambda o: o["player_position"].update(
        current_location="The Vat District#Saito-Vance Tower Atrium"))
    root = Path(__file__).resolve().parent.parent
    out = subprocess.run(["bash", str(root / "tools" / "gm-campaign.sh"), "list"],
                         capture_output=True, text=True,
                         env=dict(os.environ, GM_WORLD_STATE_BASE=tithonus)).stdout
    assert ", at Saito-Vance Tower Atrium" in out and "#" not in out
