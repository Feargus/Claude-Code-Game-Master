"""How a faction regards the character, judged by the faction itself (lib/regard.py): when it judges and by
what, what its people are told, what it does about them from −3 or +3 on, and how it learns of them."""

import json
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

import aims
import faction_decisions as fd
import faction_rules as fr
import regard
import rule_bag
import world_rules as wr
from cards import Cards
from consequence_manager import ConsequenceManager
from json_ops import JsonOperations
from mind import mind
from note_manager import NoteManager
from session_manager import SessionManager
from tests.campaign_helpers import move_to, put_in_scene, refused, still, with_plans, with_standing

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / ".claude" / "agents" / "faction.md"
STANDING = {"name": "Standing", "block": "counter", "held_by": "faction", "known": False, "range": [-5, 5], "start": 0,
            "summary": "How a faction regards the character.", "when": "It hears what they have done.",
            "rate": {"by": 1, "every": "14d", "toward": 0},
            "cases": [{"case": "The character opens a sealed hatch", "then": "-1 with the Ringwardens"}],
            "results": [{"from": -5, "to": -3, "text": "Every hatch is shut to them."},
                        {"from": 3, "to": 5, "text": "Any hatch opens."}]}
FEYRE, HESSA = "Deputy Commander Lucan Feyre", "Hessa Tolland"
DID = "Noor Halvorsen cut the seal of the evidence locker in the Wardhouse."
LINE = "Halvorsen cut the seal of our evidence locker. She gets into nothing of ours, and you call it in when you see her."
DEED = {"triggers": [{"type": "on_location", "match": "The Well"}],
        "shows": "Two wardens stand at the foot of the ladder and look at every face.",
        "happens": "The Ringwardens posted two wardens at the Well to bring in Noor Halvorsen for the evidence locker."}


@pytest.fixture
def ops(tithonus):
    """The campaign with nothing else that moves, and every faction has judged Noor by what it knew before."""
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    still(ops.world_state_dir)
    with_plans(ops.world_state_dir)
    with_standing(ops, STANDING)
    return ops


def learns(tithonus, *holders, fact=DID, **more) -> str:
    return NoteManager(tithonus).add_fact(fact, holders=list(holders), check=False, **more)


def judge(ops, faction="wardens", **spec) -> str:
    """It hands in how it regards Noor, and that takes effect. Returns what the GM reads."""
    regard.write(ops, faction, spec)
    return "\n".join(fd.play(ops))


def value(ops, faction="wardens") -> int:
    return regard.standing(ops, faction)


# ---------- when it judges ----------

def test_it_judges_what_it_has_learned_once(ops, tithonus):
    assert not fr.owed_lines(ops)
    fid = learns(tithonus, "player", "faction:wardens")
    assert regard.unjudged(ops) == ["wardens"]
    [line] = fr.owed_lines(ops)
    assert line.startswith("[DO] The Ringwardens judges Noor Halvorsen by what it knows now: ask the agent `faction`, "
                           "\"You decide for The Ringwardens.\", then bash tools/gm-faction.sh turn")
    said = judge(ops, by=-2, line=LINE)
    assert said.startswith("[SUCCESS] How The Ringwardens regards Noor Halvorsen now:")
    assert "Standing (The Ringwardens): 0 → -2" in said and f"Its people are told: {LINE}" in said
    assert value(ops) == -2 and fid in regard.last(ops, "wardens")["weighed"]
    assert not fr.owed_lines(ops) and "What it knows of them" not in mind(ops, "faction:wardens")


def test_what_nobody_of_theirs_knows_costs_nothing(ops, tithonus):
    learns(tithonus, "player", f"npc:{FEYRE}")                # he hasn't reported it
    learns(tithonus, "player", "street", fact="Noor Halvorsen cut a seal somewhere.")
    assert not regard.unjudged(ops)


def test_nobody_is_held_to_account_whom_they_cant_name(ops, tithonus):
    learns(tithonus, "faction:wardens", fact="A woman in a hood cut the seal of the evidence locker.", about=["player"])
    assert not regard.unjudged(ops)
    assert "A woman in a hood" in mind(ops, "faction:wardens")                 # it may still find out who she is


def test_a_scene_is_weighed_when_it_is_over(ops, tithonus):
    move_to(tithonus, "The Wardhouse")
    fid = learns(tithonus, "player", "faction:wardens")
    assert not regard.unjudged(ops)
    move_to(tithonus, "The Spindle")
    assert regard.unjudged(ops) == ["wardens"] and [f["id"] for f in regard.to_weigh(ops, "wardens")] == [fid]


def test_common_talk_counts_at_once_only_for_whom_it_concerns(ops, tithonus):
    learns(tithonus, "public", fact="Noor Halvorsen cut a seal of the Concord's.")
    assert regard.unjudged(ops) == ["concord"]
    assert len(regard.to_weigh(ops, "heirs")) == 1             # weighed when it is asked for something else
    rule_bag.set_owed(ops, fr.BAG, "world", [{"kind": "heirs", "at": ""}], "a test")
    assert "If what is new about Noor Halvorsen changes how it regards them, it judges them too." in mind(ops, "faction:heirs")


def test_it_judges_anew_when_the_number_has_moved_by_itself(ops, tithonus):
    learns(tithonus, "faction:wardens")
    judge(ops, by=-3, line=LINE)
    start, rule = datetime(2189, 6, 23), regard.rule(ops)
    wr.block(rule).apply_time(ops, rule, start, start.replace(month=7, day=8))       # two weeks of lying low
    assert value(ops) == -2 and regard.unjudged(ops) == ["wardens"]
    assert "They stand at -2 with it now" in refused(regard.write, ops, "wardens", {"by": 0})
    said = judge(ops, line="Halvorsen cut a seal once. Nobody has to help her, that's all.")
    assert "The Ringwardens: -2, as before" in said and not regard.unjudged(ops)


def test_before_the_story_begins_it_takes_effect_at_once_and_rests_there(ops, tithonus):
    overview = ops.load_json("campaign-overview.json")
    del overview["opened"]
    ops.save_json("campaign-overview.json", overview)
    learns(tithonus, "faction:wardens")
    assert "The story hasn't begun yet" in refused(regard.write, ops, "wardens", {"by": -3, "line": LINE, "deed": DEED})
    regard.write(ops, "wardens", {"by": -3, "line": LINE})
    assert value(ops) == -3 and not regard.handed_in(ops) and not regard.unjudged(ops)
    assert wr.entry(ops, regard.rule(ops), "faction:wardens")["rate"]["toward"] == -3


# ---------- what it hands in ----------

@pytest.mark.parametrize("spec, says", [
    ([], "Hand in one JSON object"),
    ({"by": -1, "line": LINE, "why": "x"}, "Hand in one JSON object"),
    ({"by": "-1", "line": LINE}, "\"by\" is a whole number"),
    ({"by": -1}, "say in \"line\" what its people are told of them"),
    ({"by": -1, "line": LINE, "toward": 7}, "\"toward\" is where the number comes back to"),
    ({"by": -2, "line": LINE, "deed": DEED}, "This leaves them at -2"),
    ({"by": -3, "line": LINE, "deed": {**DEED, "triggers": [{"type": "on_location", "match": "The Moon"}]}}, "\"deed\": "),
    ({"by": -3, "line": LINE, "deed": {**DEED, "happens": ""}}, "\"happens\" what is behind it"),
])
def test_what_a_judgement_must_be(ops, tithonus, spec, says):
    learns(tithonus, "faction:wardens")
    assert says in refused(regard.write, ops, "wardens", spec)
    assert value(ops) == 0 and not regard.handed_in(ops)


def test_a_world_without_the_rule_has_nothing_to_judge(ops, tithonus):
    learns(tithonus, "faction:wardens")
    wr.remove(ops, "Standing")
    assert not regard.unjudged(ops) and "no Standing" in refused(regard.write, ops, "wardens", {"by": -1, "line": LINE})
    assert "Noor Halvorsen is the player's character." in mind(ops, "faction:wardens")


def test_the_agents_example_is_a_judgement(ops, tithonus):
    from factions import FactionManager
    from location_manager import LocationManager
    text = AGENT.read_text(encoding="utf-8")
    text = text[text.index("gm-faction.sh regard"):]
    example = json.loads(text[text.index("<<'EOF'\n") + 8:text.index("\nEOF")])
    LocationManager(tithonus).add_location("The Tin Loft", "above the Keel", "A loft.", exits=[("The Keel", "a ladder")])
    FactionManager(ops).create("The Tallow Court", "Money lenders.")
    assert regard.write(ops, "The Tallow Court", example) == "The Tallow Court"


# ---------- its line, and whom it reaches ----------

def test_its_people_go_by_the_line(ops, tithonus):
    learns(tithonus, "faction:wardens")
    judge(ops, by=-3, line=LINE)
    for name, told in ((FEYRE, True), (HESSA, True), ("Yusra Lind", False)):
        assert (f"How it stands with Noor Halvorsen: -3, from -5 (an enemy) over 0 (a stranger) to +5 (one of its own). "
                f"What you have been told: {LINE}" in mind(ops, name)) == told
    card = "\n".join(Cards(ops).faction_card("wardens", "why"))
    assert "Every hatch is shut to them." in card and f"what its people are told of Noor Halvorsen: {LINE}" in card


def test_a_line_that_still_holds_stays_and_a_stranger_has_none(ops, tithonus):
    learns(tithonus, "faction:wardens")
    judge(ops, by=-1, line=LINE)
    learns(tithonus, "faction:wardens", fact="Noor Halvorsen paid for the locker.")
    judge(ops, by=0)
    assert regard.last(ops, "wardens")["line"] == LINE
    judge(ops, by=1)
    assert value(ops) == 0 and regard.last(ops, "wardens")["line"] == ""


def test_what_will_still_count_in_a_year_moves_the_resting_point(ops, tithonus):
    learns(tithonus, "faction:wardens")
    judge(ops, by=-4, line=LINE, toward=-2)
    assert "Left alone, that moves by itself: 1 every 14d toward -2." in mind(ops, "faction:wardens")


# ---------- what it does about them ----------

def test_a_deed_is_sealed_until_it_goes_off(ops, tithonus):
    learns(tithonus, "faction:wardens")
    said = judge(ops, by=-3, line=LINE, deed=DEED)
    [waits] = ops.load_json("consequences.json")["active"]
    assert waits["owner"] == "faction:wardens" and DEED["shows"] not in said
    assert "What it has on the way for them, once " in mind(ops, "faction:wardens")
    assert f"[NOTE] {DEED['shows']}" not in SessionManager(tithonus).get_full_context()
    move_to(tithonus, "The Well")
    [fired] = ConsequenceManager(tithonus).tick_from_session()["fired"]
    done = "\n".join(fired["effects_done"])
    assert f"known to: faction:wardens: {DEED['happens']}" in done             # the GM reads whom it plays, and why
    assert "this is what The Ringwardens sets out to do, not how it ends" in done
    move_to(tithonus, "The Spindle")
    assert not regard.unjudged(ops)                                            # its own doing tells it nothing new


def test_it_has_one_on_the_way_at_a_time(ops, tithonus):
    learns(tithonus, "faction:wardens")
    judge(ops, by=-3, line=LINE, deed=DEED)
    other = {**DEED, "triggers": [{"type": "on_npc", "match": FEYRE}], "shows": "Feyre has a paper in his hand."}
    judge(ops, by=0, deed=other)
    assert [c["consequence"] for c in ops.load_json("consequences.json")["active"]] == [other["shows"]]


def test_it_is_called_off_when_they_are_no_enemy_any_more(ops, tithonus):
    learns(tithonus, "faction:wardens")
    judge(ops, by=-3, line=LINE, deed=DEED)
    learns(tithonus, "faction:wardens", fact="Noor Halvorsen brought the seal back.")
    judge(ops, by=1, line="Halvorsen made good what she did. Keep an eye on her.")
    assert not ops.load_json("consequences.json")["active"]


def test_the_plot_weaver_keeps_its_hands_off_it(ops, tithonus):
    import weave
    learns(tithonus, "faction:wardens")
    judge(ops, by=-3, line=LINE, deed=DEED)
    assert DEED["shows"] not in weave.view(ops)


# ---------- how it learns of them ----------

def test_whoever_stays_behind_is_asked_what_they_tell_their_side(ops, tithonus):
    fid = learns(tithonus, "player", f"npc:{HESSA}")
    lines = aims.parting(ops, [HESSA])
    assert f"  {HESSA} belongs to The Ringwardens, which doesn't know {fid}. Ask them in any case: " in "\n".join(lines)
    assert f"  {HESSA} belongs to The Tenured in secret, which doesn't know {fid}." in "\n".join(lines)
    assert lines[-1].startswith("  If they tell less, or something else, or don't know Noor Halvorsen's name, that is a version")
    NoteManager(tithonus).tell(fid, ["faction:wardens", "faction:tenured"], by=f"npc:{HESSA}")
    aims.set_aim(ops, HESSA, "Hessa wants a week without alarms.")
    learns(tithonus, "player", f"npc:{HESSA}", fact="Hessa Tolland had tea.")          # nothing of the character
    assert "which doesn't know" not in "\n".join(aims.parting(ops, [HESSA]))


def test_what_they_tell_later_is_a_step_off_screen(ops, tithonus):
    from time_manager import TimeManager
    fid = learns(tithonus, "player", f"npc:{HESSA}")
    done = subprocess.run(
        ["bash", str(ROOT / "tools" / "gm-npc.sh"), "aim", HESSA, "Hessa wants to be left alone.", "--step", "Hessa sleeps on it.",
         "--due-in", "8h", "--step", "Hessa reports Noor to the duty desk.", "--due-in", "10h", "--tell", fid, "--to", "faction:wardens"],
        capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "time stops for it" not in done.stdout
    TimeManager(tithonus).advance(9 * 60, through_all=True)
    assert not regard.unjudged(ops)
    TimeManager(tithonus).advance(2 * 60, through_all=True)
    assert regard.unjudged(ops) == ["wardens"] and f"{DID} (Hessa Tolland told you)" in mind(ops, "faction:wardens")


def test_nobody_tells_what_they_dont_know(ops, tithonus):
    fid = learns(tithonus, "player")
    planned = [("Hessa reports it.", 600)]
    assert "Hessa Tolland doesn't know " + fid in refused(
        aims.set_aim, ops, HESSA, "Hessa wants to be left alone.", planned, reports={0: ([fid], ["faction:wardens"])})
    assert "go together" in refused(aims.set_aim, ops, HESSA, "Hessa wants to be left alone.", planned, reports={0: ([fid], [])})


def test_where_it_has_eyes_the_gm_is_asked_what_they_saw(ops, tithonus, capsys):
    from travel import Trip
    move_to(tithonus, "The Wardhouse")
    put_in_scene(ops.world_state_dir, FEYRE)
    seen, reported = learns(tithonus, "player"), learns(tithonus, "player", f"npc:{FEYRE}", fact="Noor Halvorsen greeted Feyre.")
    Trip(tithonus, "The Spindle").go()
    out = capsys.readouterr().out
    assert (f"[CHECK] The Ringwardens has eyes at The Wardhouse. What could be seen there of {seen}, it knows: bash "
            f"tools/gm-note.sh tell <id>... faction:wardens") in out
    asked = next(line for line in out.splitlines() if f"{FEYRE} belongs to The Ringwardens, which doesn't know " in line)
    assert f" {reported}. Ask them in any case: " in asked and seen not in asked
    Trip(tithonus, "The Wardhouse").go()
    assert "has eyes at" not in capsys.readouterr().out                         # nothing new since


# ---------- another character ----------

def test_a_new_character_is_a_stranger_to_all(ops, tithonus):
    from handover import hand_over
    learns(tithonus, "faction:wardens")
    judge(ops, by=-3, line=LINE, deed=DEED)
    hand_over(ops, ops.load_json("character.json"), None)
    assert value(ops) == 0 and not regard.last(ops, "wardens") and not ops.load_json("consequences.json")["active"]
    assert not regard.to_weigh(ops, "wardens")
