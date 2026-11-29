"""Tests for presence-resolver-unification.

One who-is-here helper (party OR the scene list); one entity resolver.
Scene presence must not go through location tags, which only say where an NPC is
usually found.
"""

import ast
import json
import os
import subprocess
from pathlib import Path

import pytest

from lib.consequence_manager import ConsequenceManager
from lib.entity_manager import npcs_present, npcs_usually_at
from lib.session_manager import SessionManager

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "lib"
LOC = "The Inn"
INNER = "The Inner Sanctum"


@pytest.fixture
def presence_world(isolated_world_state):
    """Tiny campaign: NPC in the scene, untagged party member, substring trap,
    and an NPC tagged here but not in the scene."""
    camp = isolated_world_state / "campaigns" / "presence-camp"
    camp.mkdir(parents=True)
    (isolated_world_state / "active-campaign.txt").write_text("presence-camp\n")
    (camp / "npcs.json").write_text(json.dumps({
        "Mara": {
            "identity": {"name": "Mara", "role": "Keeps the tap.", "aliases": ["The Barkeep"]},
            "personality": {"voice": "What'll it be?"},
            "places": {"usual": [LOC]},
        },
        "Pip": {
            "identity": {"name": "Pip", "role": "An untagged companion."},
            "status": {"party_member": True},
            "places": {"usual": []},
        },
        "Voss": {
            "identity": {"name": "Voss", "role": "Lives where a prefix would lie."},
            "places": {"usual": [INNER]},
        },
        "Odo": {
            "identity": {"name": "Odo", "role": "Drinks here most nights, but not tonight."},
            "places": {"usual": [LOC]},
        },
    }))
    (camp / "locations.json").write_text(json.dumps({
        LOC: {"description": "A taproom.", "aliases": ["The Public House"]},
        INNER: {"description": "A sealed chapel."},
    }))
    (camp / "campaign-overview.json").write_text(json.dumps({
        "name": "Presence Camp",
        "player_position": {"current_location": LOC},
        "scene": {"location": LOC, "present": ["Mara"]},
        "time_of_day": "dusk",
    }))
    (camp / "consequences.json").write_text(json.dumps({"active": [], "resolved": []}))
    return str(isolated_world_state)


def _doors(world):
    """Names present according to the session and tick_from_session."""
    sm = SessionManager(world)
    npcs = sm.json_ops.load_json("npcs.json") or {}
    session = set(npcs_present(npcs, LOC, sm._scene()))
    captured = {}
    cm = ConsequenceManager(world)
    cm.tick = lambda world_state, limit=2: captured.update(present=world_state["present_npcs"]) or []
    cm.tick_from_session()
    return session, set(captured["present"])


def test_single_presence_and_resolution_implementations():
    callers = ("cards.py", "consequence_manager.py")
    for name in callers:
        text = (LIB / name).read_text(encoding="utf-8")
        assert "npcs_present(" in text, f"{name} must call npcs_present"
        assert "loc_l in locs" not in text, f"{name} still has a copied presence loop"

    tree = ast.parse((LIB / "entity_manager.py").read_text(encoding="utf-8"))
    defs = [n.name for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "npcs_present"]
    assert defs == ["npcs_present"]


def test_doors_agree_tagged_party_alias_and_substring_trap(presence_world):
    session, tick = _doors(presence_world)
    assert session == tick
    assert {"Mara", "Pip"} <= session          # tagged NPC + untagged party
    assert "Voss" not in session               # "The Inn" is not "The Inner Sanctum"
    assert "Odo" not in session                # tagged here, but not in the scene


def test_usually_here_is_exact(presence_world):
    npcs = json.loads(
        (Path(presence_world) / "campaigns" / "presence-camp" / "npcs.json").read_text()
    )
    assert "Voss" not in npcs_present(npcs, LOC)
    assert set(npcs_usually_at(npcs, LOC)) == {"Mara", "Odo"}   # exact, no party


def test_an_alias_reaches_the_npc_through_the_wrapper(presence_world):
    env = {**os.environ, "GM_WORLD_STATE_BASE": presence_world}
    status = subprocess.run(
        ["bash", str(ROOT / "tools" / "gm-npc.sh"), "status", "The Barkeep"],
        cwd=str(ROOT), capture_output=True, text=True, env=env, timeout=60,
    )
    assert status.returncode == 0, status.stdout + status.stderr
    assert "Keeps the tap" in status.stdout
