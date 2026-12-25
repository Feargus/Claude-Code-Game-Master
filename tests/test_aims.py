"""What people are after now, and the one or two steps they take next (gm-npc.sh aim, lib/aims.py):
kept like an attitude, asked when a scene ends."""

import json
import subprocess
from pathlib import Path

import pytest

from lib import aims
from lib import facts as fact_file
from lib.cards import Cards
from lib.json_ops import JsonOperations
from lib.mind import mind
from lib.note_manager import NoteManager
from lib.npc_manager import NPCManager
from lib.session_manager import SessionManager
from tests.campaign_helpers import put_in_scene, still

ROOT = Path(__file__).resolve().parent.parent
HESSA, YUSRA, SOLT = "Hessa Tolland", "Yusra Lind", "Inspector Maren Solt"      # Solt: in the party
WANTS = "Hessa Tolland wants the copper on record under her crews' names."
GOES = "Hessa goes round the other crew leads and tells them where to look."
LISTS = "Hessa puts the list on the shift lead's desk."


@pytest.fixture
def ops(tithonus):
    """The campaign on 23 June, 00:41, with nothing else that moves by itself."""
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    still(ops.world_state_dir)
    return ops


def run(tool: str, *words: str) -> str:
    done = subprocess.run(["bash", str(ROOT / "tools" / tool), *words], capture_output=True, text=True)
    return done.stdout + done.stderr


def met(tithonus, *names) -> None:
    """Something has happened with these people and the character."""
    for name in names:
        assert NoteManager(tithonus).add_fact(f"{name} shared a flask of tea with Noor.",
                                              holders=["player", f"npc:{name}"])


# ---------- on record ----------

def test_only_they_know_it_and_the_newest_counts(tithonus, ops):
    aims.set_aim(ops, HESSA, "Hessa wants a week without alarms.")
    fid = aims.set_aim(ops, "Tolland", WANTS)["fact"]
    aim = aims.current(fact_file.load(ops))[f"npc:{HESSA}"]
    assert (aim["id"], aim["fact"], aim["holders"]) == (fid, WANTS, [f"npc:{HESSA}"])
    own = mind(ops, HESSA)
    assert f"What you are after now: {WANTS}" in own and "a week without alarms" not in own
    assert WANTS not in mind(ops, YUSRA)
    card = Cards(ops).npc_card(HESSA)
    assert f"  aim (Noor Halvorsen doesn't know it): {WANTS} ({fid})" in card
    assert sum(WANTS in line for line in card) == 1                 # not among what they know


def test_an_aim_is_listed_with_its_person_and_nowhere_else(tithonus, ops):
    aims.set_aim(ops, HESSA, WANTS, [(GOES, 600)])
    brief = SessionManager(tithonus).get_full_context()
    assert WANTS not in brief and GOES not in brief
    assert "people's next steps (gm-npc.sh aim): Hessa Tolland by 10:41, Tuesday, 23 June 2189" in brief


def test_whoever_is_told_reads_it_among_what_they_know(tithonus, ops):
    fid = aims.set_aim(ops, HESSA, WANTS)["fact"]
    NoteManager(tithonus).tell(fid, [f"npc:{YUSRA}", "player"], by=f"npc:{HESSA}")
    known = mind(ops, YUSRA)
    assert f"{WANTS} (Hessa Tolland told you)" in known and "What you are after now" not in known
    assert f"  aim: {WANTS} ({fid})" in Cards(ops).npc_card(HESSA)


# ---------- the step ----------

def test_a_step_comes_off_screen_when_it_is_due(tithonus, ops):
    done = aims.set_aim(ops, HESSA, WANTS, [(GOES, 600)])
    [step] = done["steps"]
    assert step["what"] == GOES and step["by"] == "10:41, Tuesday, 23 June 2189"
    assert f"What you mean to do about it, by 10:41, Tuesday, 23 June 2189: {GOES}" in mind(ops, HESSA)
    out = run("gm-time.sh", "advance", "12h")
    assert out.startswith("[SUCCESS] 12:41") and GOES.rstrip(".") in out        # time didn't stop
    assert aims.steps(ops, aims.current(fact_file.load(ops))[f"npc:{HESSA}"]) == []


def test_an_actor_names_two_steps_and_both_come(tithonus, ops):
    """Each with its own time, the next one first, whatever order they were given in."""
    done = aims.set_aim(ops, HESSA, WANTS, [(LISTS, 1200), (GOES, 600)])
    assert [(s["what"], s["clock"]) for s in done["steps"]] == [(GOES, "Tolland's Aim 2"), (LISTS, "Tolland's Aim")]
    first, second = "10:41, Tuesday, 23 June 2189", "20:41, Tuesday, 23 June 2189"
    own = mind(ops, HESSA)
    assert f"What you mean to do about it, by {first}: {GOES}\nThen, by {second}: {LISTS}" in own
    card = "\n".join(Cards(ops).npc_card(HESSA))
    assert f"next, by {first}: {GOES}" in card and f"then, by {second}: {LISTS}" in card
    assert f"Hessa Tolland by {first}; Hessa Tolland by {second}" in SessionManager(tithonus).get_full_context()
    assert GOES.rstrip(".") in run("gm-time.sh", "advance", "12h")
    assert run("gm-npc.sh", "aim", "Tolland").splitlines()[1].startswith(f"  next, by {second}: {LISTS}")
    assert LISTS.rstrip(".") in run("gm-time.sh", "advance", "12h")


def test_time_stops_for_a_step_towards_the_character(tithonus, ops):
    done = aims.set_aim(ops, HESSA, WANTS, [(GOES, 60), ("Hessa waits for Noor at the spoke lift.", 600)])
    assert done["stops"] == [done["steps"][1]["id"]]                # the first one goes by
    assert run("gm-time.sh", "advance", "12h").startswith("[STOPPED] 10:41")


def test_a_new_aim_or_a_death_takes_the_steps_away(tithonus, ops):
    aims.set_aim(ops, HESSA, WANTS, [(GOES, 600), (LISTS, 1200)])
    done = aims.set_aim(ops, HESSA, "Hessa wants her crew left alone.", [("Hessa asks for leave", 1200)])
    assert done["dropped"] == f"{GOES} {LISTS}"
    assert [c["text"] for c in ops.load_json("threat-clocks.json").values()] == ["Hessa wants her crew left alone."]
    manager = NPCManager(tithonus)
    manager.kill_npc(HESSA, "a fall in the spoke")
    assert "[NOTE] What Hessa Tolland was about to do no longer comes: Hessa asks for leave." in manager.death_lines
    assert ops.load_json("threat-clocks.json") == {}
    assert ops.load_json("consequences.json")["active"] == []


@pytest.mark.parametrize("who, text, planned, why", [
    ("Nobody Here", WANTS, [], "No npc"),
    ("Sergeant Idris Kaine", "Kaine wants his post back.", [], "is dead"),
    (HESSA, "revenge", [], "An aim is a sentence"),
    (HESSA, WANTS, [(GOES, None)], "Each step needs its time"),
    (HESSA, WANTS, [(GOES, 60), (None, 90)], "each time its step"),
    (HESSA, WANTS, [(GOES, 60), (LISTS, 90), ("Hessa goes to bed.", 95)], "One or two steps, not 3"),
])
def test_what_won_t_do_changes_nothing(tithonus, ops, who, text, planned, why):
    before = fact_file.load(ops)
    with pytest.raises(ValueError, match=why):
        aims.set_aim(ops, who, text, planned)
    assert fact_file.load(ops) == before and ops.load_json("threat-clocks.json") == {}


# ---------- when to ask ----------

def test_leaving_people_behind_asks_what_they_want_now(tithonus, ops):
    """Not the companion, who comes along, nor someone with whom nothing has happened."""
    put_in_scene(ops.world_state_dir, HESSA, YUSRA, "Councillor Emerentia Lusk")
    met(tithonus, HESSA, YUSRA)
    out = run("gm-session.sh", "move", "The Crown")
    [line] = [x for x in out.splitlines() if x.startswith("[DO] ") and "stay behind" in x]
    assert line.startswith("[DO] Hessa Tolland and Yusra Lind stay behind. Ask the actor of each")
    assert aims.QUESTION in line and "gm-npc.sh aim" in line and SOLT not in line


def test_who_comes_along_or_has_answered_isn_t_asked(tithonus, ops):
    put_in_scene(ops.world_state_dir, HESSA)
    met(tithonus, HESSA)
    assert "behind" not in run("gm-session.sh", "move", "The Crown", "--together")
    aims.set_aim(ops, HESSA, WANTS)
    assert "[DO]" not in run("gm-scene.sh", "leave", HESSA)
    put_in_scene(ops.world_state_dir, HESSA)
    met(tithonus, HESSA)                                            # something new
    assert "[DO] Hessa Tolland has gone. Ask" in run("gm-scene.sh", "leave", HESSA)


def test_the_list_has_everyone_s_aim_and_whom_to_ask(tithonus, ops):
    met(tithonus, HESSA, SOLT)
    aims.set_aim(ops, HESSA, WANTS, [(GOES, 600)])
    out = run("gm-npc.sh", "aim").splitlines()
    assert out[0].startswith(f"{HESSA}: {WANTS} (f") and out[1].startswith("  next, by 10:41")
    [since] = [line for line in out if line.startswith("None yet, or something has happened since: ")]
    assert SOLT in since and HESSA not in since


def test_the_command(tithonus, ops):
    out = run("gm-npc.sh", "aim", "Tolland", WANTS, "--step", GOES, "--due", "2189-06-24 18:00",
              "--step", "Hessa asks Noor for the list.", "--due-in", "3d").splitlines()
    assert out[0].startswith("[SUCCESS] Recorded aim f")
    assert out[1].startswith("  by 18:00, Wednesday, 24 June 2189: c") and out[1].endswith("(clock Tolland's Aim)")
    assert out[2].startswith("  by 00:41, Friday, 26 June 2189: c")
    assert out[2].endswith("(clock Tolland's Aim 2); it names the character, so time stops for it")
    assert json.loads((Path(ops.world_state_dir) / "threat-clocks.json").read_text())["Tolland's Aim 2"]["max"] == 1
    assert run("gm-npc.sh", "aim", "Tolland").startswith(WANTS)
    assert "is past already" in run("gm-npc.sh", "aim", "Tolland", WANTS, "--step", GOES, "--due", "2189-06-01 18:00")
