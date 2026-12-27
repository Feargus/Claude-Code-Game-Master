"""on_learn: a consequence fires when someone learns a fact.

The match is "<who> learns <fact id>" or "<who> learns about <id>"; <who> is a
holder id or `anyone`. It fires inside every command that adds a holder:
recording a fact (its first holders learn it), gm-note.sh tell, and world-tick
developments with holders. A consequence fires once per learning, however many
of its descriptions fit.
"""

import json
import subprocess
import sys
from pathlib import Path

from consequence_manager import ConsequenceManager
from note_manager import NoteManager
from tests.campaign_helpers import refused
from world_tick import WorldTick

CAMPAIGN = "tithonus"


def _active(world):
    p = Path(world) / "campaigns" / CAMPAIGN / "consequences.json"
    return json.loads(p.read_text(encoding="utf-8"))["active"]


def _stored(world, cid):
    return next(c for c in _active(world) if c["id"] == cid)


def _on_learn(world, match, text="x"):
    return ConsequenceManager(world).add_consequence(text, "y", trigger_type="on_learn", match=match)


def test_match_is_checked_and_made_canonical(tithonus):
    fid = NoteManager(tithonus).add_fact("The code is 0451", secret=True)
    cid = _on_learn(tithonus, "pell mardi LEARNS " + fid)               # bare names resolve
    assert _stored(tithonus, cid)["triggers"][0]["match"] == f"npc:Pell Mardi learns {fid}"
    cid = _on_learn(tithonus, "street learns about Noor")
    assert _stored(tithonus, cid)["triggers"][0]["match"] == "street learns about:player"
    cid = _on_learn(tithonus, "anyone learns about location:the orrery")
    assert _stored(tithonus, cid)["triggers"][0]["match"] == "anyone learns about:location:The Orrery"
    refused(_on_learn, tithonus, "npc:Pell Mardi learns f9999")       # no such fact
    refused(_on_learn, tithonus, "npc:Pell Mardy learns " + fid)      # no such NPC
    refused(_on_learn, tithonus, "location:The Orrery learns " + fid)  # a place can't
    refused(_on_learn, tithonus, "Pell knows " + fid)           # no "learns"


def test_tell_fires_for_the_fact_and_for_anyone(tithonus):
    nm = NoteManager(tithonus)
    fid = nm.add_fact("The code is 0451", secret=True)
    direct = _on_learn(tithonus, f"npc:Pell Mardi learns {fid}", "Pell sells the code")
    leak = _on_learn(tithonus, f"anyone learns {fid}", "The secret is out")
    other = _on_learn(tithonus, f"street learns {fid}", "Rumours spread")
    nm.tell(fid, ["Pell Mardi"])
    assert {c["id"] for c in nm.last_fired} == {direct, leak}
    assert "Pell Mardi learned f" in nm.last_fired[0]["match_reason"]
    nm.tell(fid, ["Pell Mardi"])                       # knew it already: nothing fires
    assert nm.last_fired == []
    nm.tell(fid, ["street"])
    assert {c["id"] for c in nm.last_fired} == {other}      # the leak fired once: it is out


def test_about_fires_for_any_fact_about_them(tithonus):
    nm = NoteManager(tithonus)
    cid = _on_learn(tithonus, "npc:Pell Mardi learns about player", "Pell sells you out")
    fid = nm.add_fact("Noor hides a key under the mat", secret=True)
    nm.tell(fid, ["Pell Mardi"])
    assert [c["id"] for c in nm.last_fired] == [cid]


def test_recording_a_fact_fires_for_its_first_holders(tithonus, capsys):
    cid = _on_learn(tithonus, "npc:Inspector Maren Solt learns about npc:Pell Mardi", "Solt confronts Pell")
    nm = NoteManager(tithonus)
    nm.add_fact("Pell cheated at cards")    # Solt is in the party
    assert [c["id"] for c in nm.last_fired] == [cid]
    assert "Solt confronts Pell" in capsys.readouterr().out
    nm.add_fact("Pell cheated again", secret=True)
    assert nm.last_fired == []                                     # nobody learned anything


def test_one_learning_fires_a_consequence_once(tithonus):
    nm = NoteManager(tithonus)
    fid = nm.add_fact("Noor owes Pell", secret=True)
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("Debt collectors", "y", triggers=[
        {"type": "on_learn", "match": f"npc:Pell Mardi learns {fid}"},
        {"type": "on_learn", "match": "anyone learns about player"}])
    nm.tell(fid, ["Pell Mardi"])
    assert [c["id"] for c in nm.last_fired] == [cid]


def test_world_tick_developments_with_holders_fire(tithonus):
    cid = _on_learn(tithonus, "street learns about npc:Pell Mardi", "Everyone mocks Pell")
    applied = WorldTick(tithonus).apply([
        {"fact": "Pell lost his guild licence.", "holders": ["street"]},
        {"fact": "Pell wept in private."}])              # nobody: nothing fires
    prov = json.loads((Path(tithonus) / "campaigns" / CAMPAIGN / "consequences.json")
                      .read_text(encoding="utf-8"))["provenance"]
    assert prov[-1]["id"] == cid and prov[-2]["id"] != cid              # once
    assert applied[0]["fact"] in prov[-1]["reason"]


def test_on_learn_never_fires_on_the_scene_check(tithonus):
    c = {"id": "x", "consequence": "c", "trigger": "t",
         "triggers": [{"type": "on_learn", "match": "anyone learns f1"}]}
    assert ConsequenceManager(tithonus)._matches_now(c, {"location": "anyone learns f1"}) == ""


def test_cli_tell_prints_what_fired(tithonus):
    nm = NoteManager(tithonus)
    fid = nm.add_fact("The code is 0451", secret=True)
    _on_learn(tithonus, f"anyone learns {fid}", "The secret is out")
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "lib" / "tool.py"), "note_manager", "tell", fid, "street"],
                       capture_output=True, text=True, cwd=str(Path(tithonus).parent))
    assert r.returncode == 0, r.stderr
    assert f"Told {fid} to street" in r.stdout and "The secret is out" in r.stdout


def test_a_fact_that_becomes_public_is_learned_by_everyone(tithonus):
    """Public counts as known to everyone, so it fires what waits for anyone in
    particular to learn it; not for who knew it already."""
    nm = NoteManager(tithonus)
    fid = nm.add_fact("Noor cheated the Syndicate.", about=["player"], secret=True)
    pell = _on_learn(tithonus, "Pell learns about Noor")
    street = _on_learn(tithonus, f"street learns {fid}")
    nm.tell(fid, ["npc:Pell Mardi"])                        # he knows it first, privately
    assert _stored(tithonus, pell)["fired"]
    again = _on_learn(tithonus, f"Pell learns {fid}")
    yusra = _on_learn(tithonus, "Yusra learns about Noor")    # she never heard it privately
    nm.tell(fid, ["public"])
    fired = {c["id"] for c in nm.last_fired}
    assert {street, yusra} <= fired and again not in fired  # knowing already isn't learning
    assert "everyone learned f" in _stored(tithonus, street)["fired"]["reason"]
