"""The world as one NPC knows it (gm-npc.sh mind, lib/mind.py): what the actor who plays them
reads. It holds all they know and nothing else, nor any sign that there is more; and the
actor can run no other command (.claude/hooks/one-view-only.py). A faction's view:
test_faction_decisions.py.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from lib import facts as fact_file
from lib.entity_manager import is_dead
from lib.factions import knows
from lib.json_ops import JsonOperations
from lib.mind import mind
from lib.note_manager import NoteManager
from tests.campaign_helpers import put_in_scene

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / ".claude" / "hooks" / "one-view-only.py"
VARO = "Dr. Céleste Varo"


def campaign(world) -> JsonOperations:
    return JsonOperations(str(Path(world) / "campaigns" / "tithonus"))


def the_living(ops) -> dict:
    return {name: sheet for name, sheet in ops.load_json("npcs.json").items() if not is_dead(sheet)}


def stand_at(ops, place: str, *names) -> None:
    """The character is at `place`, and these people with them."""
    overview = ops.load_json("campaign-overview.json")
    overview["player_position"]["current_location"] = place
    ops.save_json("campaign-overview.json", overview)
    put_in_scene(ops.world_state_dir, *names)


def test_everyone_gets_all_they_know_and_nothing_else(tithonus):
    ops = campaign(tithonus)
    npcs, facts = ops.load_json("npcs.json"), fact_file.load(ops)
    for name in the_living(ops):
        text = mind(ops, name)
        for fact in facts:
            known = knows(f"npc:{name}", fact["holders"], npcs)
            if fact.get("attitude"):
                continue
            if known:
                assert f"{fact['fact']}" in text, (name, fact["id"])
            elif "street" not in fact["holders"]:
                assert fact["fact"] not in text, (name, fact["id"])


def test_nothing_in_it_is_the_gms(tithonus):
    """No mark, no id, no command, and none of the plans: plots, clocks, consequences."""
    ops = campaign(tithonus)
    plans = [p[field] for p in ops.load_json("plots.json").values() for field in ("goal", "stands") if p.get(field)]
    plans += [c["text"] for c in ops.load_json("threat-clocks.json").values() if c.get("text")]
    plans += [c["consequence"] for c in ops.load_json("consequences.json")["active"]]
    assert plans
    for name in the_living(ops):
        text = mind(ops, name)
        assert not re.search(r"\[[A-Z]|\bf\d+\b|\bc\d+\b|gm-\w+\.sh", text), name
        assert not [plan for plan in plans if plan in text], name


def test_a_wrong_belief_reads_like_the_truth_and_a_lie_of_their_own_like_a_lie(tithonus):
    ops, notes = campaign(tithonus), NoteManager(tithonus)
    truth = notes.add_fact("The lift to the vats still runs.", holders=[f"npc:{VARO}"], nowhere=True)
    notes.add_fact("The lift to the vats has been dead for years.", holders=["npc:Mother Oduya"],
                   truth="wrong", version_of=truth, by=f"npc:{VARO}", nowhere=True)
    [believed] = [x for x in mind(ops, "Mother Oduya").splitlines() if "dead for years" in x]
    assert believed.endswith("has been dead for years. (Dr. Céleste Varo told you)")
    [told] = [x for x in mind(ops, VARO).splitlines() if "dead for years" in x]
    assert told.endswith("(not so, as you know; you told Mother Oduya)")


def test_who_else_is_there_is_left_to_the_gm(tithonus):
    """The character may be hiding, someone else listening: the view says nothing of it."""
    ops = campaign(tithonus)
    put_in_scene(ops.world_state_dir, VARO)
    alone = mind(ops, VARO)
    put_in_scene(ops.world_state_dir, "Pell Mardi")
    assert mind(ops, VARO) == alone


def test_what_others_know_of_them_leaves_no_sign(tithonus):
    ops = campaign(tithonus)
    before = mind(ops, VARO)
    NoteManager(tithonus).add_fact(f"{VARO} keeps a second ledger, and Noor has read it.", holders=["player"])
    assert mind(ops, VARO) == before


def test_a_place_is_what_can_be_seen_of_it(tithonus):
    """The fixture's Vat Level has security, valuables, a hidden stair, a welded lift and a
    register hidden in a drawer."""
    ops = campaign(tithonus)
    stand_at(ops, "The Helix Wards#Vat Level", VARO)
    here = mind(ops, VARO).partition("You are at ")[2]
    assert here.startswith("Vat Level (The Helix Wards): Rows of closed white vats")
    assert "Goods Lock (no way through now)" in here
    for gone in ("Security", "Valuables", "Netrunning", "Ward Desk", "donor register", "Athletics"):
        assert gone not in here, gone


def test_someone_elsewhere_isnt_told_where_the_character_is(tithonus):
    ops = campaign(tithonus)
    assert "You are at" not in mind(ops, "Mother Oduya")


@pytest.mark.parametrize("name, code, says", [
    ("Varo", 0, "You are Dr. Céleste Varo."),
    ("Nobody Here", 1, "[ERROR]"),
])
def test_the_command(tithonus, name, code, says):
    done = subprocess.run(["bash", str(ROOT / "tools" / "gm-npc.sh"), "mind", name],
                          capture_output=True, text=True)
    assert done.returncode == code
    assert (done.stdout or done.stderr).startswith(says)


def test_nobody_plays_the_dead(tithonus):
    ops = campaign(tithonus)
    [dead, *_] = [name for name, sheet in ops.load_json("npcs.json").items() if is_dead(sheet)]
    done = subprocess.run(["bash", str(ROOT / "tools" / "gm-npc.sh"), "mind", dead],
                          capture_output=True, text=True)
    assert done.returncode == 1 and "is dead" in done.stderr


# ---------- the actor's one command ----------

def test_the_actor_has_the_hook_and_not_the_gms_instructions():
    head = (ROOT / ".claude" / "agents" / "actor.md").read_text(encoding="utf-8").split("---")[1]
    assert "\ntools: Bash\n" in head and "\nomitClaudeMd: true\n" in head
    assert f'$CLAUDE_PROJECT_DIR/.claude/hooks/{HOOK.name}\\" actor"' in head


def refused(command: str) -> bool:
    event = {"tool_name": "Bash", "tool_input": {"command": command}}
    done = subprocess.run([sys.executable, str(HOOK), "actor"], input=json.dumps(event),
                          capture_output=True, text=True)
    assert done.returncode in (0, 2)
    return done.returncode == 2


@pytest.mark.parametrize("command", [
    'bash tools/gm-npc.sh mind "Dr. Céleste Varo"',
    "bash tools/gm-npc.sh mind 'Mother Oduya'",
    "bash tools/gm-npc.sh mind Strand",
])
def test_an_actor_reads_a_mind(command):
    assert not refused(command)


@pytest.mark.parametrize("command", [
    'bash tools/gm-npc.sh show "Aurelio Strand"',
    'bash tools/gm-npc.sh mind "Strand"; bash tools/gm-session.sh context',
    'bash tools/gm-npc.sh mind "Strand" && cat world-state/active-campaign.txt',
    'bash tools/gm-npc.sh mind "$(cat CLAUDE.md)"',
    'bash tools/gm-npc.sh mind "Strand"\ncat CLAUDE.md',
    'bash tools/gm-faction.sh mind "The Concord"',
    "ls",
    "",
])
def test_and_nothing_else(command):
    assert refused(command)
