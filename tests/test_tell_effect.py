"""The tell effect: a consequence that, when it fires, makes holders learn a fact.

This is how the knowledge ladder climbs by itself ("the witness gets away:
the Palimpsest learn f42"). The holders are added through gm-note.sh's own
path, so on_learn consequences fire too, and chains end because someone who
knows already learns nothing.
"""

import json
import subprocess
import sys
from pathlib import Path

from consequence_manager import ConsequenceManager
from note_manager import NoteManager
from tests.campaign_helpers import refused
from threat_clocks import ThreatClockManager

CAMPAIGN = "tithonus"


def _fact(world, fid):
    facts = json.loads((Path(world) / "campaigns" / CAMPAIGN / "facts.json").read_text(encoding="utf-8"))
    return next(f for f in facts
                if isinstance(f, dict) and f.get("id") == fid)


def _secret(world, text="Noor killed the priest"):
    return NoteManager(world).add_fact(text, secret=True)


def test_bad_tell_effects_are_refused(tithonus):
    cm = ConsequenceManager(tithonus)
    fid = _secret(tithonus)
    for bad in ({"type": "tell", "fact": "f9999", "holders": ["street"]},
                {"type": "tell", "fact": fid, "holders": []},
                {"type": "tell", "fact": fid, "holders": ["npc:Nobody"]},
                {"type": "tell", "fact": fid, "holders": ["location:The Orrery"]}):
        refused(cm.add_consequence, "x", "y", effects=[bad])


def test_holders_are_made_canonical(tithonus):
    fid = _secret(tithonus)
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("x", "y", effects=[{"type": "tell", "fact": fid, "holders": ["pell mardi"]}])
    stored = next(c for c in cm.check_pending() if c["id"] == cid)
    assert stored["effects"] == [{"type": "tell", "fact": fid, "holders": ["npc:Pell Mardi"]}]


def test_firing_tells(tithonus):
    fid = _secret(tithonus)
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("The witness talks", "y",
                             effects=[{"type": "tell", "fact": fid, "holders": ["Pell Mardi", "street"]}])
    hit = cm.fire(cid)
    assert _fact(tithonus, fid)["holders"] == ["npc:Pell Mardi", "street"]
    assert hit["effects_done"] == [f"npc:Pell Mardi, street now know(s) {fid}"]
    refused(cm.fire, cid)                                  # it fires once
    cm.rearm(cid)
    again = cm.fire(cid)
    assert again["effects_done"] == [f"npc:Pell Mardi, street knew {fid} already"]


def test_the_ladder_climbs_by_itself(tithonus):
    """A clock runs out -> the witness tells -> on_learn -> a hunt clock starts."""
    fid = _secret(tithonus)
    tcm = ThreatClockManager(tithonus)
    tcm.add_clock("Witness", 1, advance_on="event")
    cm = ConsequenceManager(tithonus)
    cm.add_consequence("The witness reaches Pell", "y",
                       trigger_type="on_clock", match="Witness",
                       effects=[{"type": "tell", "fact": fid, "holders": ["Pell Mardi"]}])
    hunt = cm.add_consequence("Pell hunts Noor", "y",
                              trigger_type="on_learn", match="Pell learns about player",
                              effects=[{"type": "start_clock", "name": "The hunt", "segments": 3,
                                        "on": "event"}])
    fired = tcm.advance("Witness")["fired"]
    lines = fired[0]["effects_done"]
    assert lines[0] == f"npc:Pell Mardi now know(s) {fid}"
    assert lines[1] == f"that fired {hunt}: Pell hunts Noor"
    assert lines[2].strip() == "started clock The hunt (0/3, on event)"
    assert "The hunt" in tcm.get_clocks()


def test_a_consequence_that_tells_does_not_set_itself_off_again(tithonus):
    """`anyone learns f` with an effect that tells f on: it has fired when its own
    telling is learned, so the chain ends there."""
    fid = _secret(tithonus)
    cm = ConsequenceManager(tithonus)
    gossip = cm.add_consequence("Gossip spreads", "y", trigger_type="on_learn",
                                match=f"anyone learns {fid}",
                                effects=[{"type": "tell", "fact": fid, "holders": ["street"]}])
    notes = NoteManager(tithonus)
    notes.tell(fid, ["Pell Mardi"])            # fires gossip -> street learns -> nothing more
    assert _fact(tithonus, fid)["holders"] == ["npc:Pell Mardi", "street"]
    first = notes.last_fired[0]
    assert first["id"] == gossip
    assert first["effects_done"] == [f"street now know(s) {fid}"]


def test_cli_tells_flags(tithonus):
    fid = _secret(tithonus)
    root = Path(__file__).resolve().parent.parent
    run = lambda *a: subprocess.run(  # noqa: E731
        [sys.executable, str(root / "lib" / "tool.py"), "consequence_manager", *a],
        capture_output=True, text=True, cwd=str(Path(tithonus).parent))
    r = run("add", "x", "y", "--tell", fid)
    assert r.returncode != 0 and "go together" in (r.stdout + r.stderr)
    r = run("add", "The witness talks", "y", "--tell", fid, "--to", "Pell Mardi", "--to", "public")
    assert r.returncode == 0, r.stderr
    from consequence_manager import describe_effects
    stored = json.loads((Path(tithonus) / "campaigns" / "tithonus"
                         / "consequences.json").read_text())["active"][-1]
    assert f"tells {fid} to npc:Pell Mardi, public" in describe_effects(stored["effects"])


def test_several_tells_each_go_to_every_holder(tithonus):
    """--tell given twice: each fact goes to all the --to holders, none is dropped."""
    first, second = _secret(tithonus), _secret(tithonus, "Noor hid the priest's ledger")
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "lib" / "tool.py"), "consequence_manager", "add",
                        "The witness talks", "y", "--tell", first, "--to", "Pell Mardi",
                        "--tell", second, "--to", "street"],
                       capture_output=True, text=True, cwd=str(Path(tithonus).parent))
    assert r.returncode == 0, r.stderr
    stored = json.loads((Path(tithonus) / "campaigns" / CAMPAIGN
                         / "consequences.json").read_text())["active"][-1]
    assert stored["effects"] == [
        {"type": "tell", "fact": first, "holders": ["npc:Pell Mardi", "street"]},
        {"type": "tell", "fact": second, "holders": ["npc:Pell Mardi", "street"]}]
    hit = ConsequenceManager(tithonus).fire(stored["id"])
    assert len(hit["effects_done"]) == 2
    for fid in (first, second):
        assert {"npc:Pell Mardi", "street"} <= set(_fact(tithonus, fid)["holders"])
