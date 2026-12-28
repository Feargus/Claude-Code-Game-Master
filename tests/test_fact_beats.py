"""Facts recorded precisely: where they happened (`at`), several facts of one beat at once (`beat`,
with "#2" pointing at an earlier one), and what somebody who gets a name in the middle of a scene may
have noticed of it (`NPCManager.all_along`)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from note_manager import NoteManager
from npc_manager import NPCManager
from session_manager import SessionManager
from tests.campaign_helpers import refused
from tests.sheets import npc, player

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def world(tmp_path):
    ws = tmp_path / "world-state"
    camp = ws / "campaigns" / "c"
    camp.mkdir(parents=True)
    (ws / "active-campaign.txt").write_text("c")
    files = {
        "campaign-overview.json": {"campaign_name": "C", "game_time": "2189-11-09T23:40",
                                   "player_position": {"current_location": "The Holding Pens"},
                                   "scene": {"location": "The Holding Pens",
                                             "present": ["Tod", "Benno Rusk"]}},
        "character.json": player("Lullaby"),
        "npcs.json": {"Tod": npc("Tod"), "Benno Rusk": npc("Benno Rusk", aliases=["Benno"])},
        "locations.json": {"The Holding Pens": {}, "The Sanguine Ring": {}},
    }
    for name, payload in files.items():
        (camp / name).write_text(json.dumps(payload))
    return str(ws), camp


def _facts(camp):
    return {f["id"]: f for f in json.loads((camp / "facts.json").read_text())}


def _set_time(camp, when, place=None):
    path = camp / "campaign-overview.json"
    overview = json.loads(path.read_text())
    overview["game_time"] = when
    if place:
        overview["player_position"] = {"current_location": place}
        overview["scene"] = {"location": place, "present": []}
    path.write_text(json.dumps(overview))


def test_facts_record_where_they_happened(world):
    ws, camp = world
    notes = NoteManager(ws)
    a = notes.add_fact("Lullaby hums.")
    b = notes.add_fact("The Mastiff hunts by sound.", secret=True, nowhere=True)
    c = notes.add_fact("The bell rang.", at="The Sanguine Ring")
    facts = _facts(camp)
    assert facts[a]["at"] == "location:The Holding Pens"
    assert "at" not in facts[b]
    assert facts[c]["at"] == "location:The Sanguine Ring"
    assert [f["id"] for f in notes.find(at="The Sanguine Ring")] == [c]
    refused(notes.add_fact, "y", at="Nowhere Known")


def test_a_beat_splits_a_deception_into_atomic_facts(world):
    ws, camp = world
    notes = NoteManager(ws)
    ids = notes.beat([
        {"fact": "Lullaby faked stuttering servos; Tod drew Benno's eye with his flask."},
        {"fact": "Lullaby worked water into its collar under the surface.",
         "holders": ["player", "Tod"]},
        {"fact": "Lullaby is still glitching from the freeze.",
         "holders": ["Benno"], "truth": "wrong", "version_of": "#2"}])
    facts = _facts(camp)
    first, hidden, belief = (facts[i] for i in ids)
    assert first["holders"] == ["player", "npc:Tod", "npc:Benno Rusk"]   # everyone present
    assert hidden["holders"] == ["player", "npc:Tod"]
    assert belief["holders"] == ["npc:Benno Rusk"]
    assert (belief["truth"], belief["version_of"]) == ("wrong", ids[1])
    stored = json.loads((camp / "facts.json").read_text())
    assert [f["id"] for f in stored] == ids                    # one list, in id order


def test_a_whole_beat_belongs_to_a_plot(world):
    """Given once for all of its facts, beside the plot that one of them names."""
    ws, camp = world
    (camp / "plots.json").write_text(json.dumps({name: {"status": "open", "involves": []} for name in ("The Ring", "The Token")}))
    ids = NoteManager(ws).beat([{"fact": "Tod palmed the token.", "plot": "The Token"}, {"fact": "Benno counted the chips."}], ["The Ring"])
    assert [_facts(camp)[i]["plots"] for i in ids] == [["The Token", "The Ring"], ["The Ring"]]


def test_a_refused_beat_writes_nothing(world):
    ws, camp = world
    notes = NoteManager(ws)
    for items, why in [
            ([{"fact": "a"}, {"fact": "b", "truth": "wrong", "version_of": "#2"}], "earlier fact"),
            ([{"fact": "a", "truth": "wrong"}, {"fact": "b", "truth": "wrong", "version_of": "#1"}],
             "marked wrong"),
            ([{"fact": "a"}, {"fact": "b", "version_of": "#1"}], "give \"truth\""),
            ([{"fact": "a"}, {"fact": "b", "holders": ["Nobody"]}], "Nothing called 'Nobody'"),
            ([{"fact": "a", "where": "x"}], "unknown field"),
            ([{"fact": "a"}, {"holders": ["player"]}], "fact #2: it needs a \"fact\""),
            (["a"], "fact #1: it needs a \"fact\""),
            ([], "JSON list")]:
        with pytest.raises(ValueError, match=why):
            notes.beat(items)
    assert not (camp / "facts.json").exists() or _facts(camp) == {}


def test_somebody_new_may_have_been_there_all_along(world):
    """Whoever gets a name in the middle of a scene: what has happened there since it began, and somebody
    noticed, is listed with the command that tells them. The GM leaves out what they couldn't notice."""
    ws, camp = world
    notes, npcs = NoteManager(ws), NPCManager(ws)
    earlier = notes.add_fact("Pike taped his knuckles in the pens.")
    notes.add_fact("The Ring burned last year.", at="The Sanguine Ring")
    SessionManager(ws).place_party("The Sanguine Ring")
    fight, hidden = notes.add_fact("Lullaby killed the Mastiff."), notes.add_fact("Lullaby palmed its tag.", holders=["player"])
    unseen, elsewhere = notes.add_fact("A coin lies in the sand.", secret=True), notes.add_fact("Pike left.", at="The Holding Pens")
    sealed = notes.add_fact("Benno sold the bout.", holders=["npc:Benno Rusk"], sealed=True)
    npcs.create_npc("Casimir Thane", "an old lord", "neutral", nowhere=True)
    said = npcs.all_along("Casimir Thane")
    assert said[0].startswith("[CHECK] Was Casimir Thane here all along?")
    assert [line.split()[0] for line in said[1:-1]] == [fight, hidden] and "known to: player)" in said[2]
    assert said[-1] == f'  bash tools/gm-note.sh tell {fight} {hidden} "Casimir Thane"'
    assert not {earlier, unseen, elsewhere, sealed} & set(" ".join(said).split())
    notes.tell_many([fight, hidden], ["Casimir Thane"])
    assert npcs.all_along("Casimir Thane") == []                                   # they know it now
    npcs.create_npc("Far Hand", "a ferryman", locations=["The Holding Pens"])      # found elsewhere
    assert npcs.all_along("Far Hand") == []
    SessionManager(ws).place_party("The Holding Pens")                             # a new scene
    npcs.create_npc("Drifter", "nobody's man", nowhere=True)
    assert npcs.all_along("Drifter") == []


def test_cli(world):
    ws, camp = world

    def run(*args):
        return subprocess.run([sys.executable, str(ROOT / "lib" / "tool.py"), "note_manager", *args],
                              capture_output=True, text=True, cwd=str(Path(ws).parent))

    beat = json.dumps([{"fact": "Lullaby lay still."},
                       {"fact": "Benno thinks it broken.", "holders": ["Benno"],
                        "truth": "wrong", "version_of": "#1"}])
    r = run("beat", beat)
    assert r.returncode == 0, r.stdout + r.stderr
    lines = r.stdout.splitlines()
    assert lines[0] == "[SUCCESS] Recorded f1, f2"               # the first line, for the beat
    assert lines[1].startswith("[CHECK] f1 holders: ")
    assert lines[2].startswith("[CHECK] f2 holders: npc:Benno")
    r = run("add", "It rained there", "--at", "The Sanguine Ring", "--nowhere")
    assert r.returncode == 1 and "--nowhere: not allowed with argument --at" in r.stderr


def test_a_version_belongs_to_its_truths_plot(world):
    """The fooled one's wrong version inherits the plot its truth has: in a beat, with
    --version-of and with `truth`."""
    ws, camp = world
    (camp / "plots.json").write_text(json.dumps({"The Ring": {"status": "open", "involves": []}}))
    notes = NoteManager(ws)
    truth_id, lie_id = notes.beat([
        {"fact": "Tod palmed the token.", "holders": ["player"], "plot": "The Ring"},
        {"fact": "Benno thinks the token fell.", "holders": ["npc:Benno Rusk"],
         "truth": "wrong", "version_of": "#1"}])
    facts = {f["id"]: f for f in json.loads((camp / "facts.json").read_text())}
    assert facts[lie_id]["plots"] == ["The Ring"]
    own = notes.add_fact("Benno half-saw it.", holders=["npc:Benno Rusk"], truth="partial",
                         version_of=truth_id, plots=[])
    assert json.loads((camp / "facts.json").read_text())[-1]["plots"] == ["The Ring"]
    later = notes.add_fact("Tod says it rolled under the cage.", holders=["npc:Benno Rusk"])
    notes.set_truth(later, "wrong", truth_id)
    facts = {f["id"]: f for f in json.loads((camp / "facts.json").read_text())}
    assert facts[later]["plots"] == ["The Ring"] and facts[own]["plots"] == ["The Ring"]
