"""The faction bag (lib/faction_rules.py, "Faction turns"; the bag's top_up and owed,
lib/rule_bag.py): drawn as game time passes; what it draws is owed. The GM gets one message for
all the turns, and gm-faction.sh turn plays them in the order they were drawn."""

import random
from pathlib import Path

import pytest

from lib import faction_decisions, rule_bag
from lib import faction_rules as fr
from lib import world_rules as wr
from lib.factions import FactionError, FactionManager, known
from lib.json_ops import JsonOperations
from tests.campaign_helpers import bare_factions, with_plans

CAMPAIGN = "tithonus"


@pytest.fixture
def ops(tithonus):
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN))
    bare_factions(ops.world_state_dir)
    FactionManager(ops).create("Meridian Group", "A security firm.", aliases=["Meridian"])
    with_plans(ops.world_state_dir)
    overview = ops.load_json("campaign-overview.json")
    overview["game_time"] = "2189-10-26T04:30"
    ops.save_json("campaign-overview.json", overview)
    return ops                                            # 6 factions: the campaign's 5 + Meridian


def _stored(ops):
    return wr.entry(ops, wr.find_rule(ops, fr.BAG), "world")


def test_the_bag_follows_the_factions(ops):
    rule = wr.find_rule(ops, fr.BAG)
    ids = ["concord", "helix", "wardens", "tenured", "heirs", "meridian-group"]
    # 3 of each faction's own and 1 job token; the people a faction's share; 2 blanks each
    assert rule["tokens"] == {**dict.fromkeys(ids, 3), **{f"job:{f}": 1 for f in ids},
                              "people": 4, "blank": 14, "joker": 1}
    assert rule["draw_every"] == "180m"                   # 2 h + 6 h / 6
    assert rule["top_up"] == {"below": 28, "add": {**dict.fromkeys(ids, 1), "people": 1, "blank": 3},
                              "if_none": ["joker", *(f"job:{f}" for f in ids)]}
    wr.check_rule({k: v for k, v in rule.items() if k != "repo"})        # a valid bag
    FactionManager(ops).create("Grey Hands", "Pickpockets.", fid="grey")
    rule = wr.find_rule(ops, fr.BAG)
    assert rule["tokens"]["grey"] == 3 and rule["tokens"]["job:grey"] == 1
    assert rule["draw_every"] == "171m"                   # 2 h + 6 h / 7


def test_no_faction_may_take_a_token_kinds_id(ops):
    for fid in ("joker", "people"):
        with pytest.raises(FactionError, match="kind of token in the faction bag"):
            FactionManager(ops).create("The Joker", "A clown gang.", fid=fid)


def test_top_up_counts_what_is_in_the_bag():
    rule = {"top_up": {"below": 5, "add": {"a": 1, "blank": 1}, "if_none": ["joker"]}}
    tokens = {"a": 2, "blank": 2, "joker": 0}
    assert rule_bag.top_up(rule, tokens) == {"a": 1, "blank": 1, "joker": 1}
    assert tokens == {"a": 3, "blank": 3, "joker": 1}
    assert rule_bag.top_up(rule, tokens) == {}             # 7 is not fewer than 5


def test_a_kind_that_is_gone_isn_t_drawn_any_more(ops):
    """A faction that is no more leaves its tokens in the stored bag: the next draw drops them."""
    state = ops.load_json("rule-state.json") or {}
    state.setdefault("world", {})[fr.BAG] = {"tokens": {"gone": 50, "heirs": 1, "joker": 0}, "drawn": []}
    ops.save_json("rule-state.json", state)
    report = rule_bag.draw(ops, fr.BAG, "world", rng=random.Random(4))
    assert [d["kind"] for d in report["draws"]] == ["heirs"] and "gone" not in _stored(ops)["tokens"]


def test_a_drawn_faction_owes_a_turn_and_playing_it_settles_it(ops):
    wr.find_rule(ops, fr.BAG)
    rng = random.Random(4)
    report = rule_bag.draw(ops, fr.BAG, "world", count=12, rng=rng)
    owed = fr.owed(ops)
    kinds = [d["kind"] for d in report["draws"]]
    assert [o["kind"] for o in owed] == [k for k in kinds if k != "blank"]
    assert all(o["at"] == "2189-10-26T04:30" for o in owed)
    for fid in known(ops):
        if turns := len(fr.turns_of(ops, fid)):
            faction_decisions.decide(ops, fid, [{"action": "build", "power": "Covert"}] * turns)
    faction_decisions.play(ops)
    assert [o["kind"] for o in fr.owed(ops)] == [k for k in kinds if fr.aimed(k)]    # those are for the character


def test_the_bag_refills_before_it_runs_low(ops):
    rule_bag.draw(ops, fr.BAG, "world", count=40, rng=random.Random(2))
    tokens = _stored(ops)["tokens"]
    assert sum(tokens.values()) >= 27                      # topped up below 28, never empty
    assert tokens["joker"] <= 1


def test_time_draws_the_bag_without_stopping(ops, tithonus):
    from lib.time_manager import TimeManager
    manager = TimeManager(tithonus)
    manager.advance(8 * 60, through_all=True)              # a night: a draw every 3 h
    assert len(_stored(ops)["drawn"]) == 2
    assert not any(s for m in manager.moments for s in m["stops"]
                   if s[0] == "rule" and s[1][0] == fr.BAG)


def test_the_owed_turns_are_in_the_brief(ops, tithonus):
    from lib.session_manager import SessionManager
    _owe(ops, "heirs", "job:meridian-group", "wardens")
    brief = SessionManager(tithonus).get_full_context()
    assert "[DO] 2 faction turns and 1 job for the character are owed" in brief


def test_a_new_faction_gets_its_full_share_at_once(ops):
    rule_bag.draw(ops, fr.BAG, "world", count=3, rng=random.Random(2))
    before = dict(_stored(ops)["tokens"])
    m = FactionManager(ops)
    m.create("Grey Hands", "Pickpockets.", fid="grey")
    after = _stored(ops)["tokens"]
    assert after["grey"] == 3 and after["job:grey"] == 1 and after["blank"] == before["blank"] + 2
    assert "grey gets its share of the bag" in m.notes[-1]


def _owe(ops, *kinds, at="2189-10-26T05:40"):
    """Owed as well now, as if the bag had drawn them at 05:40."""
    rule_bag.set_owed(ops, fr.BAG, "world", [*fr.owed(ops), *({"kind": k, "at": at} for k in kinds)], "a test")


# ---------- one message, however much is owed ----------

def test_one_turn_is_one_line(ops):
    _owe(ops, "meridian-group")
    assert fr.owed_lines(ops) == [
        "[DO] Meridian Group owes a turn (drawn Mon 26 Oct 05:40): ask the agent `faction`, \"You decide "
        "for Meridian Group.\", then bash tools/gm-faction.sh turn; narrate only what the character would "
        "notice of it (how: gm-factions)"]


def test_many_turns_are_one_message_with_the_draws_in_order(ops):
    """Each faction is named once in the question, however often it was drawn."""
    _owe(ops, "meridian-group", "heirs", "people", "meridian-group")
    assert fr.owed_lines(ops) == [
        "[DO] 3 faction turns are owed: ask the agent `faction` once for each, all in one message (\"You decide "
        "for The Heirs.\", \"You decide for Meridian Group.\"), then bash tools/gm-faction.sh turn; narrate only "
        "what the character would notice of it (how: gm-factions)",
        "  Drawn, in order: Meridian Group, The Heirs, Meridian Group"]
    _owe(ops, "joker")
    message, order = fr.owed_lines(ops)
    assert message.count("You decide for") == 6 and order.endswith("Meridian Group, every faction")


def test_what_is_for_the_character_is_one_message_too(ops):
    _owe(ops, "people")
    assert fr.offer_lines(ops) == [
        "[DO] When a moment fits, someone the character knows wants something: "
        "bash tools/gm-faction.sh ask (how: gm-factions)"]
    _owe(ops, "job:heirs", "people", "heirs")
    ops.save_json(faction_decisions.FILE, {"job:heirs": {"by": "a letter"}})             # the offer is written
    assert fr.offer_lines(ops) == [
        "[DO] Each of these when a moment fits (how: gm-factions):",
        "  The Heirs has a job for the character (it comes: a letter): bash tools/gm-faction.sh job offer heirs",
        "  someone the character knows wants something, 2 times: bash tools/gm-faction.sh ask"]


def test_a_week_skipped_is_still_one_message(ops, tithonus):
    out = _run(tithonus, "gm-time.sh", "advance", "1w", "--through")
    assert len([line for line in out.splitlines() if line.startswith("[DO]") and "faction" in line]) <= 2
    assert len(fr.turns_owed(ops)) > 12 and out.count("  Drawn, in order: ") == 1
    assert all(o["at"] > "2189-11-01T04:30" for o in fr.owed(ops) if fr.aimed(o["kind"]))    # of the last day


def test_a_turn_comes_back_until_it_is_played_and_an_offer_at_a_move(ops, tithonus):
    """A small step with nothing new still names the turns; an offer that is written waits for the next move."""
    _owe(ops, "heirs", "job:meridian-group", "people")
    ops.save_json(faction_decisions.FILE, {"job:meridian-group": {"by": "a letter"}})
    out = _run(tithonus, "gm-time.sh", "advance", "10m")
    assert "[DO] The Heirs owes a turn" in out and "has a job" not in out and "wants something" not in out
    out = _run(tithonus, "gm-session.sh", "move", "The Crown")
    assert "Meridian Group has a job for the character (it comes: a letter)" in out and "wants something" in out


# ---------- what doesn't wait for ever ----------

def test_after_a_day_the_faction_does_the_job_itself_and_an_ask_has_passed(ops):
    from datetime import datetime
    _owe(ops, "job:heirs", "people", "wardens")
    fr.let_pass(ops, datetime(2189, 10, 27, 5, 39))
    assert [o["kind"] for o in fr.owed(ops)] == ["job:heirs", "people", "wardens"]
    fr.let_pass(ops, datetime(2189, 10, 27, 5, 40))
    assert [o["kind"] for o in fr.owed(ops)] == ["heirs", "wardens"]            # in its old place


def test_every_faction_takes_a_turn_at_the_gms_word(ops, tithonus):
    """/gm world: a joker that the bag didn't draw."""
    _owe(ops, "heirs")
    out = _run(tithonus, "gm-faction.sh", "joker")
    assert out.startswith("[DO] 2 faction turns are owed") and out.rstrip().endswith("The Heirs, every faction")


def _run(tithonus, tool, *words):
    import os
    import subprocess
    done = subprocess.run(["bash", str(Path(__file__).resolve().parent.parent / "tools" / tool), *words],
                          capture_output=True, text=True, env=dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus)))
    return done.stdout + done.stderr


def test_the_owed_command(ops, tithonus):
    assert _run(tithonus, "gm-faction.sh", "owed") == "Nothing is owed.\n"
    _owe(ops, "meridian-group", "job:meridian-group")
    assert [line[:40] for line in _run(tithonus, "gm-faction.sh", "owed").splitlines()] == [
        "[DO] 1 faction turn and 1 job for the ch", "  Drawn, in order: Meridian Group, a job",
        "  The job of Meridian Group, when a mome"]
