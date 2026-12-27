"""What a faction does is decided by an agent that knows only what the faction knows
(.claude/agents/faction.md): the view it reads (lib/mind.py), its decision and what comes of
it (lib/faction_decisions.py), and the seal on what really happened, which the GM isn't to read
(lib/facts.py)."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

import faction_decisions as fd
import faction_rules as fr
import facts as fact_file
import rule_bag
import world_rules as wr
from consequence_manager import ConsequenceManager
from factions import knows
from json_ops import JsonOperations
from mind import mind
from note_manager import NoteManager
from tests.campaign_helpers import put_in_scene, with_standing

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / ".claude" / "agents" / "faction.md"
HOOK = ROOT / ".claude" / "hooks" / "one-view-only.py"

BRIBED = "A clerk of the hull committee took scrip from the Heirs for a copy of the minutes."
SEEN = "The lamps in the committee's records office burned until morning."
CAUGHT = "The hull committee caught its clerk with a copy of the minutes for the Heirs."
SPY = {"action": "spy", "power": "Covert", "rival": "The Concord", "at": "The Crown",
       "success": {"happens": BRIBED, "noticed": [{"fact": SEEN, "truth": "partial"}]},
       "failure": {"happens": CAUGHT, "noticed": [
           {"fact": "A clerk of the Concord's had copied the minutes.", "holders": "faction:The Concord"}]}}
TAKE = {"action": "take", "power": "Covert", "who": "Yusra Lind", "at": "The Well",
        "success": {"happens": "Two men of the Heirs keep Yusra Lind in the customs shed at the Well.",
                    "noticed": [{"fact": "The Landing Canteen stayed shut, and nobody knows why.", "truth": "partial"}]},
        "failure": {"happens": "Two men of the Heirs waited for Yusra Lind at the Well in vain."}}


BUILD = {"action": "build", "power": "Economic"}


class Dice:
    """Dice that roll what they are told, in order; of a list the first."""
    def __init__(self, *rolls):
        self.rolls = list(rolls)

    def randint(self, low, high):
        return self.rolls.pop(0)

    def choice(self, given):
        return given[0]


@pytest.fixture
def ops(tithonus):
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    with_standing(ops, wr.find_rule(ops, "Standing"))
    for power in ("Covert", "Political"):
        wr.change(ops, power, "faction:heirs", to=4)
        wr.change(ops, power, "faction:concord", to=4)
    return ops


def newest(ops, n: int) -> list[dict]:
    return fact_file.load(ops)[-n:]


def owe(ops, *kinds) -> None:
    """These are the turns owed now, in this order."""
    rule_bag.set_owed(ops, fr.BAG, "world", [{"kind": k, "at": ""} for k in kinds], "a test")


def decide(ops, spec, faction="heirs") -> str:
    """The faction owes one turn, and this is what it does."""
    owe(ops, faction)
    return fd.decide(ops, faction, spec)


def succeed(ops, spec, faction="heirs"):
    decide(ops, spec, faction)
    return "\n".join(fd.play(ops, Dice(6, 1)))


# ---------- what it knows ----------

def test_a_faction_knows_what_it_holds_and_nothing_else(ops):
    npcs = ops.load_json("npcs.json")
    for fid in ops.load_json("factions.json"):
        view = mind(ops, f"faction:{fid}")
        for fact in fact_file.load(ops):
            if fact_file.is_state(fact):
                continue
            if knows(f"faction:{fid}", fact["holders"], npcs):
                assert fact["fact"] in view, (fid, fact["id"])
            elif "street" not in fact["holders"]:
                assert fact["fact"] not in view, (fid, fact["id"])


def test_of_the_plans_it_knows_only_its_own(ops):
    plots = ops.load_json("plots.json")
    waiting = [c["consequence"] for c in ops.load_json("consequences.json")["active"] if not c.get("fired")]
    for fid in ops.load_json("factions.json"):
        view = mind(ops, f"faction:{fid}")
        for name, plot in plots.items():
            assert (plot["goal"] in view) == (plot["owner"] == f"faction:{fid}"), (fid, name)
        assert not [c for c in waiting if c in view], fid
        assert not re.search(r"\[[A-Z]|\bf\d+\b|\bc\d+\b|gm-\w+\.sh", view), fid


def test_how_strong_the_others_are_it_sees_roughly_and_in_secret_not_at_all(ops):
    before = mind(ops, "faction:heirs")
    assert re.search(r"^Its strength \(0 to 10\): .*Political 4, Covert 4$", before, re.MULTILINE)
    [concord] = [x for x in before.splitlines() if x.startswith("- The Concord:")]
    assert not re.search(r"(Military|Economic|Political|Covert) \d", concord) and "Covert" not in concord
    wr.change(ops, "Covert", "faction:concord", to=9)
    assert mind(ops, "faction:heirs") == before
    wr.change(ops, "Political", "faction:concord", to=9)
    assert mind(ops, "faction:heirs") != before


# ---------- the decision ----------

@pytest.mark.parametrize("change, says", [
    ({"failure": None}, "what really happens in both cases"),
    ({"success": {"happens": BRIBED, "noticed": [{"fact": SEEN, "holders": "player"}]}}, "the GM's to say"),
    ({"success": {"happens": BRIBED, "noticed": [{"fact": SEEN, "holders": "faction:The Moon"}]}}, "The Moon"),
    ({"success": {"happens": BRIBED, "noticed": [{"fact": SEEN, "truth": "maybe"}]}}, "partial or wrong"),
    ({"reason": "They pay well."}, "No field reason"),
    ({"rival": "The Heirs"}, "not its own rival"),
])
def test_what_a_decision_must_say(ops, change, says):
    with pytest.raises(ValueError, match=says):
        decide(ops, {**SPY, **change})


def test_when_someone_is_taken_somebody_notices(ops):
    with pytest.raises(ValueError, match="Somebody notices"):
        decide(ops, {**TAKE, "success": {"happens": "They have Yusra Lind."}})


def test_nobody_is_taken_from_the_characters_side(ops):
    put_in_scene(ops.world_state_dir, "Yusra Lind")
    with pytest.raises(ValueError, match="out of reach"):
        decide(ops, TAKE)


# ---------- the turn ----------

def test_what_really_happened_is_the_factions_and_sealed(ops):
    lines = succeed(ops, SPY)
    truth, seen = newest(ops, 2)
    assert truth["fact"] == BRIBED and truth["sealed"] and truth["holders"] == ["faction:heirs"]
    assert truth["at"] == "location:The Crown" and truth["plots"] == ["A Seat Aboard"]
    assert seen["fact"] == SEEN and seen["holders"] == ["street"]
    assert (seen["truth"], seen["version_of"]) == ("partial", truth["id"])
    assert "sealed" not in seen
    assert f"Noticed by the street ({seen['id']}): [PARTIAL; fuller: {truth['id']}] {SEEN}" in lines
    assert BRIBED not in lines and f"{truth['id']} [SEALED]" in lines


def test_a_failure_is_recorded_as_one(ops):
    decide(ops, SPY)
    lines = "\n".join(fd.play(ops, Dice(1, 6)))
    truth, seen = newest(ops, 2)
    assert truth["fact"] == CAUGHT and seen["holders"] == ["faction:concord"]
    assert "Noticed by The Concord" in lines and CAUGHT not in lines


def test_a_spy_learns_what_only_the_rival_knew(ops):
    alone = [f for f in fact_file.load(ops) if f["holders"] == ["faction:concord"]]
    lines = succeed(ops, SPY)
    [found] = [f for f in fact_file.load(ops) if f["id"] in {a["id"] for a in alone}
               and "faction:heirs" in f["holders"]]
    assert f"{found['fact']} (you found this out)" in mind(ops, "faction:heirs")
    assert found["id"] not in lines and found["fact"] not in lines


@pytest.mark.parametrize("spec, other", [
    ({"action": "deal", "power": "Political", "rival": "helix",
      "success": {"happens": "The Heirs and Helix Perpetua share a clerk."},
      "failure": {"happens": "Helix Perpetua sent the envoy of the Heirs away."}}, "faction:helix"),
    (TAKE, "npc:Yusra Lind"),
])
def test_who_else_was_in_on_it_knows_it_too(ops, spec, other):
    succeed(ops, spec)
    [truth] = [f for f in fact_file.load(ops) if f["fact"] == spec["success"]["happens"]]
    assert truth["holders"] == ["faction:heirs", other]


def test_a_quiet_turn_says_so(ops):
    lines = succeed(ops, {"action": "build", "power": "Economic"})
    assert lines.splitlines() == ["[SUCCESS] Played the turn of The Heirs", "  Nothing of it shows."]


def test_what_everyone_can_see_is_said(ops):
    lines = succeed(ops, {"action": "push", "power": "Political", "rival": "concord", "at": "The Spindle"})
    assert "Presence at The Spindle: The Concord 1 → 0" in lines
    here = succeed(ops, {"action": "reinforce", "power": "Political", "at": "The Helix Wards"})
    assert "HERE: Noor Halvorsen is at The Helix Wards" in here


def test_a_plan_that_succeeds_brings_what_it_was_for(ops):
    clocks = ops.load_json("threat-clocks.json")
    clocks["A Seat Aboard"]["current"] = 2                           # of 3
    ops.save_json("threat-clocks.json", clocks)
    lines = succeed(ops, SPY)
    assert "Its plan has succeeded" in lines and "[FIRED]" in lines


def test_what_waits_on_someone_noticing_fires(ops, tithonus):
    waits = ConsequenceManager(tithonus).add_consequence(
        "The Concord changes the locks.", "", trigger_type="on_learn", match="faction:concord learns about faction:concord")
    decide(ops, SPY)
    assert f"[FIRED] {waits} The Concord changes the locks" in "\n".join(fd.play(ops, Dice(1, 6)))


def test_a_joker_waits_until_all_have_decided(ops):
    owe(ops, "joker")
    fd.decide(ops, "heirs", BUILD)
    with pytest.raises(ValueError, match="No decision yet from The Concord, Helix") as error:
        fd.play(ops)
    assert "The Heirs" not in str(error.value) and "You decide for The Concord." in str(error.value)
    for fid in ("concord", "helix", "wardens", "tenured"):
        fd.decide(ops, fid, BUILD)
    assert fd.play(ops) == ["[SUCCESS] Played a turn of every faction", "Of 5 more nothing shows."]
    assert fr.turns_owed(ops) == []


def test_a_decision_is_played_once(ops):
    succeed(ops, SPY)
    with pytest.raises(ValueError, match="No faction owes a turn"):
        fd.play(ops)
    owe(ops, "heirs")
    with pytest.raises(ValueError, match="No decision yet from The Heirs"):
        fd.play(ops)


def test_a_decision_the_world_has_overtaken_is_spent_on_strength(ops):
    """The GM isn't told what it was."""
    decide(ops, TAKE)
    put_in_scene(ops.world_state_dir, "Yusra Lind")
    assert fd.play(ops, Dice(1)) == ["[SUCCESS] Played the turn of The Heirs", "  Nothing of it shows."]
    assert fr.power(ops, "heirs")["Covert"] == 5


# ---------- several turns ----------

def test_a_turn_that_fails_halfway_leaves_nothing_behind(ops, monkeypatch):
    def fail(*args):
        raise OSError("no space left")
    decide(ops, SPY)
    files = {p.name: p.read_bytes() for p in ops.world_state_dir.iterdir() if p.is_file()}
    monkeypatch.setattr(fd._Turn, "come_of", fail)               # the powers have changed by then
    with pytest.raises(OSError):
        fd.play(ops, Dice(6, 1))
    assert {p.name: p.read_bytes() for p in ops.world_state_dir.iterdir() if p.is_file()} == files


def test_a_faction_with_several_turns_decides_them_all_at_once(ops):
    owe(ops, "heirs", "concord", "joker")
    assert "It has 2 turns to decide, one action each, in this order: ?, ?." in mind(ops, "faction:heirs")
    assert "turns to decide" not in mind(ops, "faction:helix")                    # one is nothing special
    for wrong in (BUILD, [BUILD], [BUILD] * 3):
        with pytest.raises(ValueError, match="The Heirs has 2 turns to decide, and you gave"):
            fd.decide(ops, "heirs", wrong)
    with pytest.raises(ValueError, match=r"Turn 2: No field reason"):
        fd.decide(ops, "heirs", [SPY, {**SPY, "reason": "They pay well."}])
    assert fd.decide(ops, "heirs", [SPY, BUILD]) == "The Heirs"
    owe(ops)
    with pytest.raises(ValueError, match="has no turn to decide"):
        fd.decide(ops, "heirs", BUILD)


def test_the_turns_are_rolled_in_the_order_they_were_drawn(ops):
    """The second spy is paid from what the build in between has brought; the third can't be
    paid any more, so its turn goes into strength."""
    wr.change(ops, "Covert", "faction:heirs", to=2)
    wr.change(ops, "Covert", "faction:concord", to=0)
    owe(ops, "heirs", "heirs", "heirs", "heirs")
    fd.decide(ops, "heirs", [SPY, {"action": "build", "power": "Covert"}, SPY, SPY])
    lines = "\n".join(fd.play(ops, Dice(6, 1, 5, 6, 1, 1)))        # a spy, +2, a spy, +1
    assert lines.startswith("[SUCCESS] Played 4 turns, in the order they were drawn\nThe Heirs:\n  Noticed by the street")
    assert lines.count("Noticed by the street") == 2 and "Of 2 more nothing shows." in lines
    assert fr.power(ops, "heirs")["Covert"] == 1 and fr.turns_owed(ops) == []


def test_the_commands(ops):
    def run(*words, given=None):
        done = subprocess.run(["bash", str(ROOT / "tools" / "gm-faction.sh"), *words], input=given,
                              capture_output=True, text=True)
        return done.returncode, done.stdout or done.stderr
    assert run("mind", "The Heirs")[1].startswith("You decide for The Heirs, family offices.")
    owe(ops, "heirs", "heirs")
    assert run("decide", "The Heirs", given=json.dumps([SPY, BUILD])) == (0, "[SUCCESS] Decided for The Heirs\n")
    code, said = run("turn")
    assert code == 0 and said.startswith("[SUCCESS] Played 2 turns")
    code, said = run("turn")
    assert code == 1 and said.startswith("[ERROR] No faction owes a turn.")


# ---------- the seal ----------

@pytest.fixture
def sealed(ops, tithonus) -> str:
    """A fact the Heirs keep to themselves, about the place where the character is."""
    return NoteManager(tithonus).add_fact(
        "The Heirs hid a listening bead under the ward desk of the Helix Wards.", holders=["faction:heirs"],
        at="The Helix Wards", plots=["A Seat Aboard"], sealed=True)


def test_no_command_of_the_gms_shows_it(ops, sealed):
    put_in_scene(ops.world_state_dir, "Ottilie Marchbank")
    shown = {}
    for words in (["gm-session.sh", "context"], ["gm-scene.sh"], ["gm-note.sh", "recent", "20"],
                  ["gm-note.sh", "show", sealed], ["gm-note.sh", "find", "--held-by", "faction:heirs"],
                  ["gm-note.sh", "find", "--like", "a listening bead under the ward desk"],
                  ["gm-plot.sh", "show", "A Seat Aboard"], ["gm-faction.sh", "show", "heirs"],
                  ["gm-npc.sh", "show", "Ottilie Marchbank"], ["gm-location.sh", "show", "The Helix Wards"]):
        done = subprocess.run(["bash", str(ROOT / "tools" / words[0]), *words[1:]], capture_output=True, text=True)
        assert done.returncode == 0, (words, done.stderr)
        assert "listening bead" not in done.stdout.replace("a listening bead under the ward desk", ""), words
        shown[words[0]] = done.stdout
    cards = shown["gm-scene.sh"]                       # where it happened, and with who knows it
    assert f"[SEALED] here: {sealed} " in cards and f"[SEALED] known to them, and to their actor: {sealed} " in cards


def test_those_who_know_it_do(ops, sealed):
    assert "a listening bead" in mind(ops, "Ottilie Marchbank") and "a listening bead" in mind(ops, "faction:heirs")


def test_it_is_opened_once_the_character_looks_into_it(ops, tithonus, sealed):
    notes = NoteManager(tithonus)
    assert "a listening bead" in notes.open_fact(sealed)["fact"]
    assert "sealed" not in newest(ops, 1)[0]
    with pytest.raises(ValueError, match="isn't sealed"):
        notes.open_fact(sealed)


@pytest.mark.parametrize("who, opens", [("player", True), ("street", True), ("faction:concord", False)])
def test_it_opens_when_the_character_or_the_street_learns_it(ops, tithonus, sealed, who, opens):
    notes = NoteManager(tithonus)
    notes.tell(sealed, [who])
    assert bool(notes.opened) == opens and ("sealed" not in newest(ops, 1)[0]) == opens


# ---------- the agent's two commands ----------

def test_the_agent_has_the_hook_and_not_the_gms_instructions():
    head = AGENT.read_text(encoding="utf-8").split("---")[1]
    assert "\ntools: Bash\n" in head and "\nomitClaudeMd: true\n" in head
    assert f'$CLAUDE_PROJECT_DIR/.claude/hooks/{HOOK.name}\\" faction"' in head


def test_the_agents_example_is_a_decision(ops, tithonus):
    """What it is shown is what the script takes."""
    from location_manager import LocationManager
    from npc_manager import NPCManager
    text = AGENT.read_text(encoding="utf-8")
    example = json.loads(text[text.index("<<'EOF'\n") + 8:text.index("\nEOF")])
    LocationManager(tithonus).add_location("The Old Pump House", "below the Keel", "A shut pump house.",
                                           exits=[("The Keel", "a ladder")])
    NPCManager(tithonus).create_npc("Tomas Reik", "tram conductor", nowhere=True, aliases=["Tomas"])
    assert decide(ops, example) == "The Heirs"


def refused(command: str) -> bool:
    event = {"tool_name": "Bash", "tool_input": {"command": command}}
    done = subprocess.run([sys.executable, str(HOOK), "faction"], input=json.dumps(event),
                          capture_output=True, text=True)
    assert done.returncode in (0, 2)
    return done.returncode == 2


@pytest.mark.parametrize("command", [
    'bash tools/gm-faction.sh mind "The Heirs"',
    "bash tools/gm-faction.sh decide \"The Heirs\" <<'EOF'\n{\n  \"action\": \"build\"\n}\nEOF",
    "bash tools/gm-faction.sh decide \"The Heirs\" <<'EOF'\n{\"action\": \"build\"}\nEOF\n",
    "bash tools/gm-faction.sh job \"The Heirs\" write <<'EOF'\n{\"action\": \"take\"}\nEOF",
    "bash tools/gm-faction.sh plan \"The Heirs\" <<'EOF'\n{\"goal\": \"the air\"}\nEOF",
    "bash tools/gm-faction.sh regard \"The Heirs\" <<'EOF'\n{\"by\": 0}\nEOF",
    "bash tools/gm-faction.sh regard \"The Heirs\" <<'EOF'\n{\"by\": 0}\nEOF\n\nbash tools/gm-faction.sh decide \"The Heirs\" <<'EOF'\n[]\nEOF",
])
def test_it_reads_its_view_and_hands_over_its_decision(command):
    assert not refused(command)


@pytest.mark.parametrize("command", [
    'bash tools/gm-npc.sh mind "Ottilie Marchbank"',
    "bash tools/gm-faction.sh show heirs",
    "bash tools/gm-faction.sh turn",
    "bash tools/gm-faction.sh job heirs offer",
    "bash tools/gm-faction.sh job heirs done",
    "bash tools/gm-faction.sh decide \"The Heirs\" <<'EOF'\n{}\nEOF\nbash tools/gm-session.sh context",
    "bash tools/gm-faction.sh regard \"The Heirs\" <<'EOF'\n{}\nEOF\nbash tools/gm-faction.sh decide \"The Heirs\" <<'EOF'\n{}\nEOF\nls",
    "bash tools/gm-faction.sh decide \"The Heirs\" <<'EOF'\n{}\nEOF\nls\ncat <<'EOF'\nEOF",
    "bash tools/gm-faction.sh decide \"The Heirs\" <<EOF\n$(cat CLAUDE.md)\nEOF",
    "bash tools/gm-faction.sh decide \"The Heirs\" <<'EOF'\n{}",
    "bash tools/gm-faction.sh decide \"The Heirs\"; ls <<'EOF'\n{}\nEOF",
])
def test_and_does_nothing_else(command):
    assert refused(command)
