"""Facts recorded precisely: where they happened (`at`), several facts of one beat at once (`beat`,
with "#2" pointing at an earlier one), and catching up a witness who got a name later
(`witness`)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from note_manager import NoteManager
from npc_manager import NPCManager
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


def test_witness_learns_what_happened_in_the_open(world):
    ws, camp = world
    notes = NoteManager(ws)
    _set_time(camp, "2189-11-09T23:44", "The Sanguine Ring")
    fight = notes.add_fact("Lullaby killed the Mastiff.")
    before = notes.add_fact("Ysolde dropped her glass.")
    secret = notes.add_fact("Ysolde paid for the bout.", secret=True)
    belief = notes.add_fact("Ysolde is only curious.", truth="wrong",
                            version_of=secret)
    elsewhere = notes.add_fact("Pike taped his knuckles.", at="The Holding Pens")
    _set_time(camp, "2189-11-09T23:58")
    late = notes.add_fact("The gallery emptied.")
    NPCManager(ws).create_npc("Casimir Thane", "an old lord", "neutral", nowhere=True)

    preview = notes.witness("Casimir Thane", since="2189-11-09 23:40", until="2189-11-09 23:50",
                            dry_run=True)
    assert [f["id"] for f in preview["taught"]] == [before, fight]
    assert sorted(f["id"] for f in preview["suggested"]) == sorted([secret, belief])
    assert "npc:Casimir Thane" not in _facts(camp)[fight]["holders"]

    result = notes.witness("Casimir Thane", since="2189-11-09 23:40",
                           until="2189-11-09 23:50", include=[secret])
    facts = _facts(camp)
    for fid in (fight, before, secret):
        assert "npc:Casimir Thane" in facts[fid]["holders"]
    for fid in (belief, elsewhere, late):
        assert "npc:Casimir Thane" not in facts[fid]["holders"]
    assert result["suggested"] and [f["id"] for f in result["suggested"]] == [belief]
    assert notes.witness("Casimir Thane")["taught"][0]["id"] == late  # the rest of the evening
    with pytest.raises(ValueError, match="Not among the facts"):
        notes.witness("Casimir Thane", include=[elsewhere])


def test_creating_an_npc_points_at_witness(world, capsys):
    ws, _ = world
    NoteManager(ws).add_fact("Lullaby hummed in the pens.")
    capsys.readouterr()
    NPCManager(ws).create_npc("Grey Coat", "a house guard", "hostile",
                              locations=["The Holding Pens"])
    out = capsys.readouterr().out
    assert 'Was Grey Coat here for what happened before (1 fact(s) at The Holding Pens)?' in out
    assert 'gm-note.sh witness "Grey Coat"' in out
    NPCManager(ws).create_npc("Far Hand", "a ferryman", locations=["The Sanguine Ring"])   # found elsewhere
    assert "here for what happened before" not in capsys.readouterr().out
    NPCManager(ws).create_npc("Drifter", "nobody's man", nowhere=True)
    assert "Was Drifter here for what happened before" in capsys.readouterr().out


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
    r = run("witness", "Tod", "--dry-run")
    assert "npc:Tod would learn 0 fact(s)" in r.stdout and "f2" in r.stdout  # Tod knew f1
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
