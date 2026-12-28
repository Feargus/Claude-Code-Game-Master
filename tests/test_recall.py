"""Recall by meaning: gm-note.sh find --like. The fake
embedder stands in for the model: texts that share words count as close."""

import subprocess
from pathlib import Path

import pytest

from embedding_store import EmbeddingStore, job
from note_manager import NoteManager
from recall import find_like
from tests.campaign_helpers import no_facts, no_plots, refused

TOOLS = Path(__file__).resolve().parent.parent / "tools"


def _embed(world):
    """The background job has run: new people, places, plots and facts have their vectors."""
    job(Path(world) / "campaigns" / "tithonus")


@pytest.fixture
def notes(tithonus):
    n = NoteManager(tithonus)
    ids = {
        "clown": n.add_fact("The sad clown juggled knives at the circus gate.",
                            holders=["player"]),
        "door": n.add_fact("The stairwell door is braced open with a crate.",
                           holders=["player"]),
        "secret": n.add_fact("The circus clown works for Pell.",
                             holders=["npc:Pell Mardi"]),
    }
    return n, ids


def test_the_closest_fact_comes_first(notes):
    n, ids = notes
    result = find_like(n, "a clown at the circus", limit=3)
    assert result["facts"][0]["id"] in (ids["clown"], ids["secret"])
    assert ids["door"] not in [f["id"] for f in result["facts"][:2]]


def test_who_knows_it_filters_and_near_misses_are_named(notes):
    n, ids = notes
    result = find_like(n, "the circus clown", limit=1, held_by=["player"])
    assert [f["id"] for f in result["facts"]] == [ids["clown"]]
    assert (ids["secret"], "not held by player") in result["near_misses"]


def test_about_raises_the_rank_but_excludes_nothing(notes):
    n, ids = notes
    result = find_like(n, "a door", limit=0, about=["npc:Pell Mardi"])
    found = [f["id"] for f in result["facts"]]
    assert ids["door"] in found and ids["clown"] in found          # not about Pell, still there
    plain = {f["id"]: f["score"] for f in find_like(n, "a door", limit=0)["facts"]}
    boosted = {f["id"]: f["score"] for f in result["facts"]}
    assert boosted[ids["secret"]] == pytest.approx(plain[ids["secret"]] + 0.10)


def test_a_fact_not_embedded_yet_is_embedded_by_the_query(notes):
    """Recorded after the background job ran: the query embeds it itself."""
    n, ids = notes
    late = n.add_fact("A juggler in greasepaint waits by the tent.",
                      holders=["player"])
    store = EmbeddingStore(n.campaign_dir)
    model, vectors = store.load()
    del vectors[f"fact:{late}"]
    store.save(model, vectors)
    result = find_like(n, "juggler greasepaint tent", limit=1)
    assert result["not_embedded"] == 0 and result["facts"][0]["id"] == late


def test_the_command(isolated_world_state):

    def run(*args):
        return subprocess.run(["bash", str(TOOLS / args[0]), *args[1:]], capture_output=True, text=True)
    run("gm-campaign.sh", "create", "t")
    run("gm-campaign.sh", "switch", "t")
    run("gm-note.sh", "add", "The ferry is called Charon.", "--holders", "player")
    out = run("gm-note.sh", "find", "--like", "the ferry")
    assert out.returncode == 0, out.stderr
    assert out.stdout.startswith("Facts ranked by meaning") and "Charon" in out.stdout


# ---------- the cards and the brief rank by the scene ----------

def _here(tithonus):
    import json
    overview = json.loads((Path(tithonus) / "campaigns" / "tithonus"
                           / "campaign-overview.json").read_text())
    return overview["player_position"]["current_location"]


def test_the_place_card_shows_what_fits_the_scene_not_only_the_place(tithonus):
    """A fact that matches the scene wins over newer ones that don't, though it
    wasn't recorded at the place; what the character doesn't know has its own list."""
    from cards import Cards
    from location_manager import LocationManager
    campaign = Path(tithonus) / "campaigns" / "tithonus"
    no_facts(campaign)
    no_plots(campaign)
    place = _here(tithonus)
    LocationManager(tithonus).set_description(place, "Rusted cranes and stacked crates line the street.")
    n = NoteManager(tithonus)
    old = n.add_fact("Behind the rusted cranes and stacked crates runs a smuggler's tunnel.",
                     holders=["player"], nowhere=True)
    for food in ("a sandwich", "an apple", "some soup"):
        n.add_fact(f"Oduya ate {food}.", holders=["player"], nowhere=True)
    hidden = n.add_fact("The crates on the street hide stolen cranes parts.",
                        holders=["npc:Pell Mardi"], nowhere=True)
    _embed(tithonus)
    card = Cards(n.json_ops).location_card(place)
    known = [line for line in card if line.startswith("  fits here:")]
    assert known and known[0].startswith(f"  fits here: {old} ")
    unknown = [line for line in card if "doesn't know:" in line]
    assert unknown and unknown[0].split(": ", 1)[1].startswith(hidden)


def test_before_anything_is_embedded_the_place_and_its_people_come_first(tithonus):
    """The bonuses and recency decide until the first background job is done."""
    from embedding_store import STORE
    from recall import SceneRanker
    n = NoteManager(tithonus)
    place = _here(tithonus)
    mine = n.add_fact("The street floods every spring.", holders=["player"],
                      about=[f"location:{place}"], nowhere=True)
    newer = n.add_fact("Something happened far away.", holders=["player"], nowhere=True)
    (Path(n.campaign_dir) / STORE).unlink()
    ranker = SceneRanker(n.json_ops, place)
    assert ranker.query is None                                  # no vectors: no meaning
    order = [f["id"] for f in ranker.rank([n._entry(n.json_ops.load_json("facts.json"), x)
                                           for x in (newer, mine)])]
    assert order == [mine, newer]


# ---------- a new plot is offered the facts that look part of it ----------

def test_a_new_plot_is_offered_the_facts_closest_to_it(notes, tithonus):
    from plot_manager import PlotManager
    from recall import suggest_for_plot
    n, ids = notes
    key = PlotManager(tithonus).add("Circus Debts", "The circus clown and the knives he owes for.")
    found = [f["id"] for f in suggest_for_plot(n, key)]
    assert found[:2] and set(found[:2]) <= {ids["clown"], ids["secret"]}
    assert ids["door"] not in found[:2]


# ---------- someone like this exists already ----------

def _open(tithonus, opened=True):
    import json
    path = Path(tithonus) / "campaigns" / "tithonus" / "campaign-overview.json"
    data = json.loads(path.read_text())
    data["opened"] = "2189-10-26T05:00" if opened else None
    path.write_text(json.dumps(data))


def test_a_person_like_an_existing_one_is_refused_in_play(tithonus, capsys):
    from npc_manager import NPCManager
    npcs = NPCManager(tithonus)
    assert npcs.create_npc("Vex Marrow", "a one-eyed fence who buys stolen hull parts", nowhere=True)
    _open(tithonus)
    assert "reads like Vex Marrow" in refused(npcs.create_npc, "The Fence", "a one-eyed fence who buys stolen hull parts",
                               nowhere=True)
    assert npcs.create_npc("The Fence", "a one-eyed fence who buys stolen hull parts",
                           nowhere=True, another=True)
    assert npcs.create_npc("Odo", "a baker of glowing bread", nowhere=True)     # nothing like it


OFFICE = "A bare white room on the command deck with a steel desk and two bolted chairs."
HEARING = "A bare white room on the command deck with a long table, a dais and benches."
CELL = "Narrow, with one steel bunk behind a scratched polymer door."


def test_a_room_reads_like_another_of_its_site_only_when_much_closer(tithonus,
                                                                       capsys):
    """The rooms of one site share where they are and what they are like (a hearing
    room and an inquiry office of one building: 0.72): a room needs SAME_SITE_MEANING
    to read like another room of its site; places outside a site SAME_MEANING."""
    from location_manager import LocationManager
    from recall import SAME_MEANING, SAME_SITE_MEANING
    assert SAME_MEANING < 0.71 < 0.73 < SAME_SITE_MEANING
    places = LocationManager(tithonus)
    way = [("The Orrery", "a cold stair")]
    assert places.add_location("Bone Hall", "under the stairs", "A hall of bone.", exits=way)
    assert places.add_location("Bone Hall#Inquiry Office", "on the command deck", OFFICE)
    assert places.add_location("Inquiry Office", "on the command deck", OFFICE, exits=way)
    _open(tithonus)
    happened = NoteManager(tithonus).add_fact
    happened("The inspector asked her questions.", holders=["player"], at="Bone Hall#Inquiry Office")
    capsys.readouterr()
    assert places.add_location("Bone Hall#Hearing Room", "on the command deck", HEARING)  # 0.73
    assert "reads like Bone Hall#Inquiry Office" in refused(places.add_location, "Bone Hall#Study", "on the command deck", OFFICE)
    assert "reads like Inquiry Office" in refused(places.add_location, "Hearing Room", "on the command deck", HEARING)
    for cell in ("Cell 1", "Cell 2"):              # one description, told apart by the number
        assert places.add_location(f"Bone Hall#{cell}", "in the cell block", CELL), cell
    happened("Someone knocked on the wall.", holders=["player"], at="Bone Hall#Cell 1")
    assert "reads like Bone Hall#Cell 1" in refused(places.add_location, "Bone Hall#Lockup", "in the cell block", CELL)


def test_a_site_being_laid_out_may_have_rooms_that_read_alike(tithonus, capsys):
    """Nothing is known of them yet that a second name would split. Once something
    happened in one, or a fact is about it, the same room under another name is refused."""
    from location_manager import LocationManager
    places, site = LocationManager(tithonus), "The Mirror Arrays"
    for room in ("Inquiry Office", "Study", "Bureau"):
        assert places.add_location(f"{site}#{room}", "on the command deck", OFFICE), room
    for told in ({"at": f"{site}#Study"}, {"about": [f"location:{site}#Bureau"], "nowhere": True}):
        NoteManager(tithonus).add_fact("Someone waits behind the desk.", holders=["player"], **told)
        capsys.readouterr()
        assert "reads like The Mirror Arrays#" in refused(places.add_location, f"{site}#Back Room", "on the command deck", OFFICE)


def test_before_the_story_begins_nothing_is_checked(tithonus):
    """Building a world makes many records at once."""
    from npc_manager import NPCManager
    _open(tithonus, opened=False)
    npcs = NPCManager(tithonus)
    assert npcs.create_npc("Vex Marrow", "a one-eyed fence who buys stolen hull parts", nowhere=True)
    assert npcs.create_npc("The Fence", "a one-eyed fence who buys stolen hull parts", nowhere=True)


# ---------- the check as a fact is recorded (recall_notes.py) ----------

def test_a_new_fact_names_the_plot_and_the_person_it_looks_like(tithonus, monkeypatch, capsys):
    import recall_notes
    from npc_manager import NPCManager
    from plot_manager import PlotManager
    monkeypatch.setattr(recall_notes, "PLOT_LINK", 0.99)    # suggested, not linked
    monkeypatch.setattr(recall_notes, "ABOUT_LINK", 0.99)
    NPCManager(tithonus).create_npc("Vex Marrow", "one-eyed fence buying stolen hull parts",
                                     nowhere=True)
    PlotManager(tithonus).add("Stolen Loot", "Who buys the stolen hull parts, and for whom.")
    _embed(tithonus)
    capsys.readouterr()
    fid = NoteManager(tithonus).add_fact("The one-eyed fence was buying stolen hull parts again.",
                                          holders=["player"], nowhere=True)
    printed = capsys.readouterr().out
    assert f"{fid} looks part of Stolen Loot" in printed
    assert f"{fid} reads like it is about npc:Vex Marrow" in printed


def test_a_new_fact_names_the_consequence_it_may_trigger_and_the_log_keeps_it(
        tithonus, capsys):
    """Only the trigger is embedded (trigger:<id>), not what the consequence does;
    the GM fires it, never the check; firing by the fact is logged as the answer."""
    from consequence_manager import ConsequenceManager
    from embedding_store import EmbeddingStore
    camp = Path(tithonus) / "campaigns" / "tithonus"
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("The auditors open the books", "the factor bids",
                             trigger_type="on_fact",
                             match="the factor bids for the contract at the hall")
    capsys.readouterr()
    fid = NoteManager(tithonus).add_fact("The factor bids for the contract at the hall today.",
                                          holders=["player"], nowhere=True)
    printed = capsys.readouterr().out
    assert f"{fid} may trigger {cid} " in printed
    assert f"gm-consequence.sh fire {cid} --because {fid}" in printed
    stored = cm.json_ops.load_json("consequences.json")["active"]
    assert not any(c["id"] == cid and c.get("fired") for c in stored)               # not fired
    from embedder import FakeEmbedder
    assert f"trigger:{cid}" in EmbeddingStore(camp).vectors(FakeEmbedder.name)
    log = (camp / "recall-check.log").read_text(encoding="utf-8")
    assert f"{fid} trigger {cid}" in log
    cm.fire(cid, by_fact=fid)
    assert f"fired {cid} by {fid}" in (camp / "recall-check.log").read_text(encoding="utf-8")


def test_a_fact_far_from_every_trigger_names_none(tithonus, capsys):
    from consequence_manager import ConsequenceManager
    ConsequenceManager(tithonus).add_consequence(
        "x", "y", trigger_type="on_fact", match="the factor bids for the contract at the hall")
    capsys.readouterr()
    NoteManager(tithonus).add_fact("Rain fell on the quiet market.", holders=["player"],
                                    nowhere=True)
    assert "may trigger" not in capsys.readouterr().out


def test_a_confident_plot_and_person_are_linked_at_once_with_the_undo(tithonus, monkeypatch, capsys):
    """From PLOT_LINK a plot, from ABOUT_LINK a person is linked, not suggested; each has
    its own threshold."""
    import recall_notes  # as note_manager imports it
    from npc_manager import NPCManager
    from plot_manager import PlotManager
    monkeypatch.setattr(recall_notes, "PLOT_LINK", 0.30)    # the fake embedder's scores are low
    monkeypatch.setattr(recall_notes, "ABOUT_LINK", 0.30)
    NPCManager(tithonus).create_npc("Vex Marrow", "one-eyed fence buying stolen hull parts",
                                     nowhere=True)
    PlotManager(tithonus).add("Stolen Loot", "Who buys the stolen hull parts, and for whom.")
    _embed(tithonus)
    capsys.readouterr()
    n = NoteManager(tithonus)
    fid = n.add_fact("The one-eyed fence was buying stolen hull parts again.",
                     holders=["player"], nowhere=True)
    printed = capsys.readouterr().out
    assert f"{fid} put in Stolen Loot by recall" in printed
    assert f"gm-note.sh plot {fid} --remove \"Stolen Loot\"" in printed
    assert f"{fid} is about npc:Vex Marrow too, by recall" in printed
    fact = next(f for f in n._all() if f["id"] == fid)
    assert fact["plots"] == ["Stolen Loot"] and "npc:Vex Marrow" in fact["about"]

    monkeypatch.setattr(recall_notes, "ABOUT_LINK", 0.99)
    fid = n.add_fact("Stolen hull parts went to the one-eyed fence again last night.",
                     holders=["player"], nowhere=True)
    printed = capsys.readouterr().out
    assert f"{fid} put in Stolen Loot by recall" in printed
    assert f"{fid} reads like it is about npc:Vex Marrow" in printed


def test_a_plot_far_ahead_of_the_next_is_linked_sooner(tithonus, monkeypatch, capsys):
    """From PLOT_AHEAD_LINK already, if it leads the next plot by PLOT_AHEAD; else it is suggested."""
    import recall_notes
    from plot_manager import PlotManager
    monkeypatch.setattr(recall_notes, "PLOT_LINK", 0.99)
    monkeypatch.setattr(recall_notes, "PLOT_AHEAD_LINK", 0.30)    # the fake embedder's scores are low
    PlotManager(tithonus).add("Stolen Loot", "Who buys the stolen hull parts, and for whom.")
    _embed(tithonus)
    for ahead, said in ((0.10, "put in Stolen Loot by recall"), (0.95, "looks part of Stolen Loot")):
        monkeypatch.setattr(recall_notes, "PLOT_AHEAD", ahead)
        capsys.readouterr()
        NoteManager(tithonus).add_fact("The one-eyed fence was buying stolen hull parts again.", holders=["player"], nowhere=True)
        assert said in capsys.readouterr().out


def test_a_new_fact_that_repeats_an_earlier_one_is_named_with_the_fix(tithonus, capsys):
    """"X told Y …" after the news is on record: tell the earlier fact, keep only
    what is new. When someone holds the new one and not the earlier, they may have
    worked out only part of it: the note says how to record it so. Versions of one
    truth are meant to resemble it: never named."""
    nm = NoteManager(tithonus)
    news = nm.add_fact("Seren is to marry Strake at the next feast of the Steward.",
                       holders=["npc:Pell Mardi"], nowhere=True)
    capsys.readouterr()
    told = nm.add_fact("Seren is to marry Strake at the next feast of the Steward, she said.",
                       holders=["player", "npc:Pell Mardi"], nowhere=True)
    printed = capsys.readouterr().out
    assert f"[CHECK] {told} may repeat {news}" in printed
    assert f"gm-note.sh tell {news} player --from" in printed
    assert f"gm-note.sh edit {told}" in printed
    assert (f"  If they know only part of it: bash tools/gm-note.sh truth {told} partial "
            f"--version-of {news}\n") in printed
    again = nm.add_fact("Seren is to marry Strake at the next feast of the Steward, again.",
                        holders=["npc:Pell Mardi"], nowhere=True)
    printed = capsys.readouterr().out
    assert f"They know {news} already. If it does: bash tools/gm-note.sh remove {again}" in printed
    assert "only part of it" not in printed
    nm.add_fact("Seren is to marry Strake at the last feast of the Steward.", holders=["player"],
                truth="wrong", version_of=news, nowhere=True)
    assert f"may repeat {news}" not in capsys.readouterr().out


BAY = "Pell watches Noor sign out a hull suit at the bay lockers, alone, with no work order."
LATER = "Solt watches Noor at the bay lockers, half into a hull suit, alone, with no work order."


@pytest.mark.parametrize("text, place, minutes, named", [
    (LATER, "The Orrery", 4, False),                                  # 0.83, the same scene
    (BAY.replace("sign out", "pull on"), "The Orrery", 4, True),     # 0.89: recorded twice
    (LATER, "The Spindle", 4, True),                                  # elsewhere
    (LATER, "The Orrery", 90, True),                                  # later
])
def test_a_moment_of_the_same_scene_is_named_only_when_much_closer(
        tithonus, capsys, text, place, minutes, named):
    """A scene's moments share people, place and things, so they read alike: an earlier fact at the same site within the hour is named
    from SCENE_TWIN_NOTE, one from elsewhere or longer ago from TWIN_NOTE."""
    from datetime import datetime, timedelta

    from recall_notes import SCENE_TWIN_NOTE, TWIN_NOTE
    from time_manager import TimeManager
    assert TWIN_NOTE < 0.83 < SCENE_TWIN_NOTE < 0.89
    clock, start = TimeManager(tithonus), datetime(2091, 11, 14, 7, 35)
    clock.set_time(start)
    nm = NoteManager(tithonus)
    first = nm.add_fact(BAY, holders=["player"], at="The Orrery")
    clock.set_time(start + timedelta(minutes=minutes))
    capsys.readouterr()
    nm.add_fact(text, holders=["player"], at=place)
    assert (f"may repeat {first}" in capsys.readouterr().out) is named


def test_an_edit_is_not_checked_for_repeats_again(tithonus, capsys):
    """An edit is mostly the answer to the repeat note; naming the same pair again
    after it is noise. The rest of recall still runs on the new text."""
    import os
    nm = NoteManager(tithonus)
    news = nm.add_fact("Seren is to marry Strake at the next feast of the Steward.",
                       holders=["npc:Pell Mardi"], nowhere=True)
    told = nm.add_fact("Seren is to marry Strake at the next feast of the Steward, she said.",
                       holders=["npc:Pell Mardi"], nowhere=True)
    assert f"may repeat {news}" in capsys.readouterr().out
    edited = subprocess.run(
        ["bash", str(TOOLS / "gm-note.sh"), "edit", told,
         "Seren is to marry Strake at the next feast of the Steward, and she is glad."],
        capture_output=True, text=True,
        env=dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus)))
    assert edited.returncode == 0, edited.stderr
    assert edited.stdout.startswith(f"[SUCCESS] Edited fact {told}")
    assert "may repeat" not in edited.stdout


def test_a_fact_that_reads_like_a_waiting_consequence_names_it(tithonus, capsys):
    """What a consequence is to bring can happen in play before its trigger, and it shouldn't happen
    a second time. A resolved one isn't named."""
    from consequence_manager import ConsequenceManager
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("A grey courier asks the porter about the vault keys",
                             triggers=[{"type": "on_time", "match": "evening"}])
    nm = NoteManager(tithonus)
    capsys.readouterr()
    fid = nm.add_fact("A grey courier asks the porter about the vault keys, Pell says.",
                      holders=["player"], nowhere=True)
    printed = capsys.readouterr().out
    assert (f"[CHECK] {fid} may be what {cid} waits to bring") in printed
    assert "(waits for it is evening (17:00–18:59))" in printed
    assert f"If it has happened, it won't again: bash tools/gm-consequence.sh resolve {cid}" in printed
    cm.resolve(cid)
    capsys.readouterr()
    nm.add_fact("A grey courier asks the porter about the vault keys again.",
                holders=["player"], nowhere=True)
    assert "waits to bring" not in capsys.readouterr().out


def test_what_a_full_clock_brings_needs_a_closer_fact(tithonus, capsys):
    """A faction's plan reads like what its clock brings when full: the
    facts leading up to an outcome are named from OUTCOME_NOTE, a sign on the same
    clock from EVENT_NOTE."""
    from consequence_manager import ConsequenceManager
    from recall_notes import EVENT_NOTE, OUTCOME_NOTE
    from threat_clocks import ThreatClockManager
    raid = "The raiders empty the vault under the bridge"
    outcome = ThreatClockManager(tithonus).add_clock("Vault Raid", 3, advance_on="event",
                                                      consequence=raid)["outcome"]
    nm = NoteManager(tithonus)
    capsys.readouterr()
    plan = "Noor hears that raiders mean to empty the vault under the old bridge on Friday."
    nm.add_fact(plan, holders=["player"], nowhere=True)              # 0.70
    assert "waits to bring" not in capsys.readouterr().out
    assert EVENT_NOTE < 0.70 < OUTCOME_NOTE
    sign = ConsequenceManager(tithonus).add_consequence(raid, trigger_type="on_clock",
                                                         match="Vault Raid:2")
    capsys.readouterr()
    fid = nm.add_fact(plan.replace("Noor Halvorsen", "Pell Mardi"), holders=["player"], nowhere=True)
    printed = capsys.readouterr().out
    assert f"[CHECK] {fid} may be what {sign} waits to bring" in printed
    assert f"may be what {outcome} waits" not in printed
    fid = nm.add_fact("The raiders empty the vault under the bridge.", holders=["player"],
                      nowhere=True)
    assert f"[CHECK] {fid} may be what {outcome} waits to bring" in capsys.readouterr().out


def test_a_new_consequence_or_clock_that_reads_like_one_waiting_is_named(tithonus):
    """The same event would happen twice. A sign on its own clock is meant to resemble the clock's
    outcome and is not named."""
    import os
    env = dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus))

    def run(tool, *words):
        r = subprocess.run(["bash", str(TOOLS / tool), *words], capture_output=True,
                           text=True, env=env)
        assert r.returncode == 0, r.stderr
        return r.stdout

    run("gm-clock.sh", "add", "Vault Raid", "3", "--on", "event",
        "--consequence", "The raiders empty the vault under the bridge")
    sign = run("gm-consequence.sh", "add", "The raiders scout the vault under the bridge",
               "--trigger-type", "on_clock", "--match", "Vault Raid:2")
    assert "reads like" not in sign
    same = run("gm-consequence.sh", "add", "The raiders empty the vault under the bridge tonight",
               "--trigger-type", "on_time", "--match", "night")
    assert "reads like what clock Vault Raid brings when full" in same
    assert 'bash tools/gm-clock.sh due "Vault Raid" --earlier <time>' in same
    clock = run("gm-clock.sh", "add", "Second Raid", "2", "--on", "event",
                "--consequence", "The raiders empty the vault under the bridge again")
    assert "[CHECK] clock Second Raid's outcome (c" in clock and ") reads like" in clock


def test_the_facts_of_a_beat_that_look_part_of_one_plot_get_one_command(
        tithonus, monkeypatch, capsys):
    """After a beat, the facts that look part of the same plot are named together,
    with one gm-note.sh plot command for all of them, which takes several ids."""
    import facts as fact_file
    import recall_notes
    from plot_manager import PlotManager
    monkeypatch.setattr(recall_notes, "PLOT_LINK", 0.99)    # suggested, not linked
    monkeypatch.setattr(recall_notes, "ABOUT_LINK", 0.99)
    PlotManager(tithonus).add("Stolen Loot", "Who buys the stolen hull parts, and for whom.")
    _embed(tithonus)
    nm = NoteManager(tithonus)
    capsys.readouterr()
    ids = nm.beat([{"fact": "The fence was buying stolen hull parts again.", "holders": ["player"]},
                   {"fact": "Stolen hull parts was sold to the fence at dawn.", "holders": ["player"]}])
    printed = capsys.readouterr().out
    line = next(ln for ln in printed.splitlines() if "part of Stolen Loot" in ln)
    assert line.startswith(f"  {ids[0]}, {ids[1]} look part of Stolen Loot (")
    assert line.endswith(f'bash tools/gm-note.sh plot {ids[0]} {ids[1]} --add "Stolen Loot"')
    for fid in ids:
        nm.set_plots(fid, ["Stolen Loot"])
    assert all("Stolen Loot" in (f.get("plots") or [])
               for f in fact_file.load(nm.json_ops) if f["id"] in ids)


# ---------- find --like: the question, the people, the scores ----------

def test_the_question_is_asked_without_the_characters_name(notes):
    """Nearly every fact names the character: the name only drowns the rest."""
    from recall import without_character
    n, _ = notes
    assert without_character(n.json_ops, "has Noor met a clown before?") == \
        ("has met a clown before?", "Noor Halvorsen")
    assert without_character(n.json_ops, "Noor Halvorsen's pack") == ("pack", "Noor Halvorsen")
    assert without_character(n.json_ops, "a clown") == ("a clown", "")
    assert without_character(n.json_ops, "Noor Halvorsen") == ("Noor Halvorsen", "")     # nothing else left
    result = find_like(n, "has Noor met a clown?", limit=3)
    assert result["without"] == "Noor Halvorsen"


def test_a_question_that_reads_like_one_person_ranks_their_facts_higher():
    """By their sheet's vector: one who leads clearly, above the floor; else nobody."""
    import numpy as np

    from recall import PERSON_FLOOR, PERSON_LEAD, reads_like_person
    q = np.array([1.0, 0.0, 0.0])

    def stored(a, b):
        return {"npc:Aurelio": np.array([a, (1 - a * a) ** 0.5, 0.0]),
                "npc:Lev": np.array([b, 0.0, (1 - b * b) ** 0.5]),
                "fact:f1": np.array([1.0, 0.0, 0.0])}         # a fact is no person
    assert reads_like_person((None, stored(0.40, 0.25), q)) == "npc:Aurelio"
    close = PERSON_FLOOR + 0.10
    assert reads_like_person((None, stored(close, close - PERSON_LEAD / 2), q)) == ""
    assert reads_like_person((None, stored(PERSON_FLOOR - 0.05, 0.0), q)) == ""


def test_attitudes_are_left_out(notes):
    n, _ = notes
    feeling = n.set_attitude("Pell Mardi", "sad, juggling clown", "player")
    ids = [f["id"] for f in find_like(n, "a sad juggling clown", limit=0)["facts"]]
    assert feeling not in ids and ids


def test_each_score_is_shown_and_a_clear_drop_is_marked(capsys):
    from recall import print_found
    facts = [{"id": "f61", "score": 0.76}, {"id": "f138", "score": 0.65},
             {"id": "f78", "score": 0.64}]
    result = {"facts": facts, "near_misses": [], "not_embedded": 0,
              "total": 3, "without": "Rook Calloway", "read_as": "npc:Mother Sable"}
    print_found(result, lambda f: f["id"])
    assert capsys.readouterr().out.splitlines() == [
        "Facts ranked by meaning, best first (a score compares only within this question):",
        "  (asked without Rook Calloway's name, which nearly every fact has)",
        '  (read as about npc:Mother Sable: their facts rank higher; --about "<who>" to say whom)',
        "0.76 f61", "— a clear drop: the rest score lower —", "0.65 f138", "0.64 f78"]
