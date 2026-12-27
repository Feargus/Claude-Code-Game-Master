"""Relations that move by themselves, faction jobs and asks:
lib/faction_rules.py (the bag, the decimal Relation and its drift), lib/faction_turns.py
(what a turn does to Relations) and lib/faction_jobs.py (jobs and asks)."""

import math
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import faction_decisions as fd
import faction_jobs as fj
import faction_rules as fr
import faction_turns as ft
import facts as fact_file
import regard
import world_rules as wr
from factions import FactionManager
from json_ops import JsonOperations
from mind import mind
from tests.campaign_helpers import bare_factions, no_facts, site_here, with_plans, with_standing

CAMPAIGN = "tithonus"
STANDING = {"name": "Standing", "block": "counter", "held_by": "faction", "known": False,
            "range": [-5, 5], "start": 0, "summary": "How a faction regards the character.",
            "when": "The character helps or crosses a faction.", "results": []}


class Dice:
    def __init__(self, *rolls):
        self.rolls = list(rolls)

    def randint(self, low, high):
        return self.rolls.pop(0)

    def choice(self, seq):
        return seq[0]


@pytest.fixture
def ops(tithonus):
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN))
    bare_factions(ops.world_state_dir)
    with_plans(ops.world_state_dir)
    overview = ops.load_json("campaign-overview.json")
    overview["game_time"] = "2189-10-26T04:30"
    ops.save_json("campaign-overview.json", overview)
    m = FactionManager(ops)
    m.create("Meridian Group", "A security firm.", aliases=["Meridian"])
    m.set_presence(_here(ops), ["Meridian=2", "concord=3", "tenured=4", "heirs=5"])
    return ops


def _here(ops):
    return site_here(ops.world_state_dir)


def _act(ops, action, dice):
    """One faction's action: checked, rolled and carried out."""
    ft.carry_out(ops, ft.resolve(ops, ft.check(ops, [action]), dice))


def _exact(ops, a, b):
    return fr.relation_exact(ops, fr.pair_id(a, b))


# ---------- relations ----------

def test_a_strike_moves_the_relations_of_everyone_there(ops):
    fr.add_relation(ops, "tenured", "concord", -5, "a test")       # the Tenured hate the Concord
    fr.add_relation(ops, "heirs", "concord", 5, "a test")     # the Heirs love it
    # Meridian strikes the Concord: 6+3 against 1+3, margin +5: presence 3 → 0, a loss of 3
    _act(ops, {"faction": "Meridian", "action": "strike", "power": "Military", "rival": "concord",
               "at": _here(ops)}, Dice(6, 1))
    assert _exact(ops, "meridian-group", "concord") == -1             # the victim
    # ΔR = L · P/5 · (1/2 − R(C, B)/5): the Tenured (4, hating it) 3·0.8·1.5 = 3.6,
    # the Heirs (5, its friends) 3·1·(−0.5) = −1.5
    assert _exact(ops, "meridian-group", "tenured") == pytest.approx(3.6)
    assert _exact(ops, "meridian-group", "heirs") == pytest.approx(-1.5)
    assert wr.entry(ops, wr.find_rule(ops, fr.RELATION),
                    fr.pair_id("meridian-group", "tenured"))["value"] == 4   # rounded


def test_a_neutral_neighbour_is_a_little_pleased_and_a_deal_gains(ops):
    _act(ops, {"faction": "Meridian", "action": "push", "power": "Economic", "rival": "concord",
               "at": _here(ops)}, Dice(6, 1))                           # margin +5: −2 presence
    assert _exact(ops, "meridian-group", "tenured") == pytest.approx(2 * 0.8 * 0.5)
    _act(ops, {"faction": "Meridian", "action": "deal", "power": "Political", "rival": "tenured"}, Dice(6, 1))
    assert _exact(ops, "meridian-group", "tenured") == pytest.approx(1.8)


def test_a_change_by_hand_wins_over_the_decimal_value(ops):
    fr.add_relation(ops, "tenured", "concord", 1.4, "a test")
    wr.change(ops, fr.RELATION, fr.pair_id("tenured", "concord"), by=2)
    assert _exact(ops, "tenured", "concord") == 3.0


def test_relations_relax_toward_their_resting_point(ops):
    fr.add_relation(ops, "tenured", "concord", 4, "a test")
    t0 = datetime(2189, 10, 26, 4, 30)
    fr.drift(ops, t0, t0 + timedelta(days=30))
    assert _exact(ops, "tenured", "concord") == pytest.approx(4 * math.exp(-1))
    for _ in range(30):                                             # a day at a time: the same
        fr.drift(ops, t0, t0 + timedelta(days=1))
    assert _exact(ops, "tenured", "concord") == pytest.approx(4 * math.exp(-2))
    import rule_time
    rule_time.set_rate(ops, fr.RELATION, fr.pair_id("tenured", "concord"), toward=-2)
    fr.drift(ops, t0, t0 + timedelta(days=3000))
    assert _exact(ops, "tenured", "concord") == pytest.approx(-2)


def test_time_passing_moves_them(ops, tithonus):
    from time_manager import TimeManager
    fr.add_relation(ops, "tenured", "concord", 4, "a test")
    TimeManager(tithonus).advance(30 * 24 * 60, through_all=True)
    assert _exact(ops, "tenured", "concord") == pytest.approx(4 * math.exp(-1), abs=1e-6)


# ---------- jobs ----------

T0 = datetime(2189, 10, 26, 4, 31)

M = "meridian-group"
TAKEN = "Two of Meridian's people keep Pell Mardi in the pump house."
OFFER = {"action": "take", "power": "Covert", "who": "Pell Mardi",
         "asks": "Bring Pell Mardi to the pump house. He owes us a week's wages.", "pays": "Three hundred.",
         "by": "a call without a name", "due_in": "2d", "hides": "Pell Mardi has seen their books.",
         "success": {"happens": TAKEN, "noticed": [{"fact": "Pell Mardi hasn't come to work.", "truth": "partial"}]},
         "failure": {"happens": "Pell Mardi got away from two of Meridian's people."}}


def _owe(ops, *kinds, at="2189-10-26T04:30"):
    """This is owed now, in this order."""
    import rule_bag
    rule_bag.set_owed(ops, fr.BAG, "world", [{"kind": k, "at": at} for k in kinds], "a test")


@pytest.fixture
def job(ops, tithonus):
    """Meridian, which is after the guard posts, owes the character a job."""
    from plot_manager import PlotManager
    from threat_clocks import ThreatClockManager
    with_standing(ops, STANDING)
    PlotManager(tithonus).add("Hostile Takeover", "own every guard post", owner="Meridian")
    ThreatClockManager(tithonus).add_clock("Takeover", 3, advance_on="event",
                                            plots=["Hostile Takeover"], text="the buy-out")
    _owe(ops, f"job:{M}")
    return ops


@pytest.fixture
def out(job):
    """The job is offered."""
    fj.write(job, "Meridian", OFFER)
    fj.offer(job, "Meridian")
    return job


def _judges_by(ops) -> list[str]:
    """What Meridian has learned of the character, to judge them by."""
    return [f["fact"] for f in regard.to_weigh(ops, M)]


def _takeover(ops) -> int:
    return ops.load_json("threat-clocks.json")["Takeover"]["current"]


def test_the_factions_agent_writes_the_offer(job):
    """Asked with everything else the faction owes; then it waits for a moment that fits."""
    [ask, offer] = fr.owed_lines(job)
    assert ask.startswith("[DO] Meridian Group has a job for the character (drawn Mon 26 Oct 04:30): ask the agent "
                          "`faction`, \"You decide for Meridian Group.\"")
    assert offer == f"  The job of Meridian Group, when a moment fits: bash tools/gm-faction.sh job {M} offer"
    view = mind(job, f"faction:{M}")
    assert "How it regards them: 0, from -5" in view and "It has a job to give to Noor Halvorsen, the player's character." in view
    assert fj.write(job, "Meridian", OFFER) == "Meridian Group"
    assert fr.owed_lines(job) == []
    assert fr.offer_lines(job) == ["[DO] When a moment fits, Meridian Group has a job for the character (it comes: a "
                                   f"call without a name): bash tools/gm-faction.sh job {M} offer (how: gm-factions)"]


def test_a_job_is_asked_for_together_with_the_turns(job):
    _owe(job, M, f"job:{M}", "heirs")
    lines = fr.owed_lines(job)
    assert lines[0].startswith("[DO] 2 faction turns and 1 job for the character are owed: ask the agent")
    assert lines[0].count("You decide for Meridian Group.") == 1 and "gm-faction.sh turn" in lines[0]
    assert lines[1] == "  Drawn, in order: Meridian Group, a job of Meridian Group, The Heirs"
    assert "It has one turn to decide." in mind(job, f"faction:{M}")
    fd.decide(job, "Meridian", {"action": "build", "power": "Covert"})
    fj.write(job, "Meridian", OFFER)
    fd.decide(job, "heirs", {"action": "build", "power": "Covert"})
    assert fr.owed_lines(job)[0].startswith("[DO] 2 faction turns are owed: decided already, so bash")
    fd.play(job)
    assert fr.jobs_owed(job) == [M] and f"job:{M}" in job.load_json(fd.FILE)      # the offer still waits


@pytest.mark.parametrize("change, says", [
    ({"due_in": ""}, '"due_in"'), ({"due_in": "soon"}, '"due_in"'), ({"by": ""}, '"by"'), ({"asks": None}, '"asks"'),
    ({"action": "build"}, "complex action"), ({"failure": None}, "in both cases"), ({"who": "Nobody"}, "Nobody"),
])
def test_what_an_offer_must_say(job, change, says):
    with pytest.raises(fj.JobError, match=says):
        fj.write(job, "Meridian", {**OFFER, **change})
    with pytest.raises(fj.JobError, match="hasn't written its offer yet"):
        fj.offer(job, "Meridian")


def test_the_gm_reads_what_the_character_is_told_and_the_rest_is_sealed(job):
    fj.write(job, "Meridian", OFFER)
    lines = "\n".join(fj.offer(job, "Meridian"))
    offer, hidden = fact_file.load(job)[-2:]
    assert offer["holders"] == hidden["holders"] == [f"faction:{M}"] and OFFER["asks"] in offer["fact"]
    assert hidden["fact"] == OFFER["hides"] and hidden["sealed"] and "sealed" not in offer
    assert f"bash tools/gm-note.sh tell {offer['id']} player" in lines
    for told in ("asks", "pays", "by"):
        assert OFFER[told] in lines
    assert "2189-10-28 04:30" in lines and f"What they aren't told: {hidden['id']} [SEALED]" in lines
    assert OFFER["hides"] not in lines and TAKEN not in lines
    assert job.load_json("threat-clocks.json")[f"{M} job"]["due_at"] == "2189-10-28T04:30"
    card = FactionManager(job).show("Meridian")
    assert f"Job out for the character: {OFFER['asks']}" in card and OFFER["hides"] not in card
    assert fr.owed(job) == [] and _judges_by(job) == []                       # its own words say nothing of the character
    with pytest.raises(fj.JobError, match="has a job out already"):
        fj.offer(job, "Meridian")


def test_a_job_done_moves_the_plan_and_the_faction_knows_it(out):
    lines = "\n".join(fj.outcome(out, "Meridian", "done"))
    assert "Its plan Hostile Takeover is one step closer: clock Takeover at 1/3" in lines
    assert _takeover(out) == 1 and _judges_by(out) == [f"Noor Halvorsen did what Meridian Group had asked: {OFFER['asks']}"]
    assert "Meridian Group knows it (" in lines and "judges Noor Halvorsen by it" in lines
    assert f"{M} job" not in out.load_json("threat-clocks.json")
    with pytest.raises(fj.JobError, match="has no job out"):
        fj.outcome(out, "Meridian", "done")


def test_a_failed_job_the_faction_does_itself(out):
    """As it had decided for that case: sealed, but for what others notice."""
    lines = "\n".join(fj.outcome(out, "Meridian", "failed", rng=Dice(6, 1)))
    assert _judges_by(out)[0].startswith("Noor Halvorsen didn't do what Meridian Group had asked") and _takeover(out) == 1
    truth, noticed = fact_file.load(out)[-2:]
    assert truth["fact"] == TAKEN and truth["sealed"] and f"What really happened: {truth['id']} [SEALED]" in lines
    assert f"Noticed by the street ({noticed['id']})" in lines and TAKEN not in lines


def test_so_it_does_with_a_refused_one(out):
    fj.outcome(out, "Meridian", "refused", rng=Dice(1, 6))
    assert _judges_by(out)[0].startswith("Noor Halvorsen said no to what Meridian Group asked") and _takeover(out) == 0
    assert fact_file.load(out)[-1]["fact"] == OFFER["failure"]["happens"]


def test_the_deadline_passing_says_the_job_failed(out, tithonus):
    from time_manager import TimeManager
    manager = TimeManager(tithonus)
    manager.advance(3 * 24 * 60, through_all=True)
    fired = [c["consequence"] for m in manager.moments
             for c in m["fired"] + [f for clock in m["clocks"].values() for f in clock.get("fired", [])]]
    assert any(f"gm-faction.sh job {M} failed" in c for c in fired)


def test_an_offer_nobody_could_make_goes_after_a_day(job):
    """The faction takes a turn of its own instead, and is asked for it anew."""
    fj.write(job, "Meridian", OFFER)
    fr.let_pass(job, datetime(2189, 10, 27, 4, 30))
    assert [o["kind"] for o in fr.owed(job)] == [M] and job.load_json(fd.FILE) == {}
    assert fr.owed_lines(job)[0].startswith("[DO] Meridian Group owes a turn")


def test_the_character_can_ask_for_work(ops):
    with_plans(ops.world_state_dir)
    _owe(ops)
    with pytest.raises(fj.JobError, match="job meridian-group wanted"):
        fj.offer(ops, "Meridian")
    assert fj.wanted(ops, "Meridian")[0].startswith("[DO] Meridian Group has a job for the character")
    fj.wanted(ops, "Meridian")
    assert [o["kind"] for o in fr.owed(ops)] == [f"job:{M}"]                      # once is enough


def test_the_agents_example_is_an_offer(job, tithonus):
    """What it is shown is what the script takes."""
    import json

    from location_manager import LocationManager
    agent = Path(__file__).resolve().parent.parent / ".claude" / "agents" / "faction.md"
    text = agent.read_text(encoding="utf-8")
    text = text[text.index("gm-faction.sh job \"<name>\" write"):]
    example = json.loads(text[text.index("<<'EOF'\n") + 8:text.index("\nEOF")])
    FactionManager(job).create("The Tallow Court", "A court of moneylenders.", fid="tallow")
    LocationManager(tithonus).add_location("The Old Pump House", "below the Keel", "A shut pump house.",
                                           exits=[("The Keel", "a ladder")])
    assert fj.write(job, "Meridian", example) == "Meridian Group"


# ---------- asks ----------

PELL, YUSRA = "Pell Mardi", "Yusra Lind"


@pytest.fixture
def asked(ops, tithonus):
    """Pell and Yusra have an attitude toward the character, and one of them wants something."""
    from note_manager import NoteManager
    no_facts(ops.world_state_dir)                                 # an attitude is a fact
    _owe(ops, "people")
    with pytest.raises(fj.JobError, match="Nobody has an attitude"):
        fj.ask(ops)
    for who in (PELL, YUSRA):
        NoteManager(tithonus).set_attitude(who, "fond, exasperated")
    return ops


def test_an_ask_draws_someone_and_leaves_the_rest_to_their_actor(asked):
    assert fj.askers(asked) == [PELL, YUSRA]
    lines = fj.ask(asked, rng=Dice())
    assert lines[0].startswith(f"[DO] {PELL} wants something of Noor Halvorsen. Ask their actor: \"You are {PELL}.")
    assert "gm-plot.sh plan" in lines[1] and "ask --again" in lines[2]
    assert fj.ask(asked) == lines                                 # the same one, as long as it is owed
    assert fr.offer_lines(asked)[0].startswith(f"[DO] When a moment fits, {PELL} wants something")
    lines = fj.ask(asked, rng=Dice(), again=True)
    assert YUSRA in lines[0] and "ask --again" not in "\n".join(lines)
    with pytest.raises(fj.JobError, match="drawn already"):
        fj.ask(asked, again=True)


def test_an_ask_is_over_when_they_have_come_with_it(asked, tithonus):
    """In person, by a message or by a call: both know something new since."""
    from note_manager import NoteManager
    fj.ask(asked, rng=Dice())
    notes = NoteManager(tithonus)
    notes.add_fact("Pell Mardi pawned his coat.", holders=[f"npc:{PELL}"])
    assert fr.offer_lines(asked)
    notes.add_fact("Pell Mardi sent Noor a note: he needs a dry place for a crate.", holders=[f"npc:{PELL}", "player"])
    assert fr.offer_lines(asked) == []
    with pytest.raises(fj.JobError, match="Nobody wants anything"):
        fj.ask(asked)
    fr.let_pass(asked, T0)
    assert fr.owed(asked) == []
