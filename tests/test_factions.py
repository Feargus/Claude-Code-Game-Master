"""Factions (lib/factions.py). factions.json, keyed by a short id: `faction:<id>` is a real id from
then on, for what a fact is about, who holds it, who learns it, and world rules held by factions.
The record only describes the faction."""

import json
import os
import subprocess
from pathlib import Path

import pytest

import world_rules as wr
from consequence_manager import ConsequenceManager
from factions import FactionError, FactionManager, known, load, make_id
from json_ops import JsonOperations
from note_manager import NoteManager
from tests.campaign_helpers import bare_factions, put_in_scene, site_here
from world_ids import WorldIds

CAMPAIGN = "tithonus"
ROOT = Path(__file__).resolve().parent.parent
PATIENCE = {"name": "Patience", "block": "counter", "held_by": "faction", "known": False,
            "range": [0, 5], "start": 5, "summary": "What a faction will still put up with.",
            "when": "The character crosses a faction."}


@pytest.fixture
def ops(tithonus):
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN))
    bare_factions(ops.world_state_dir)
    return ops


@pytest.fixture
def manager(ops):
    """The campaign's factions, plus Meridian, created as a new one."""
    m = FactionManager(ops)
    m.create("Meridian Group", "A security firm that rents out its guards by the hour.",
             kind="security company", impulses=["Sell fear, then sell the cure."],
             values=["Never leaves a contract unpaid."], aliases=["Meridian"], tags=["Corp"])
    return m


def test_how_strong_it_is_comes_with_it(ops):
    import faction_rules
    m = FactionManager(ops)
    m.create("Meridian Group", "A security firm.", fid="meridian", power=["military=6", "Covert=1"])
    assert faction_rules.power(ops, "meridian") == {"Military": 6, "Economic": 3, "Political": 3, "Covert": 1}
    for wrong in ("Muscle=4", "Military=11", "Military"):
        with pytest.raises(FactionError, match="--power is one or more of Military"):
            m.create("Grey Hands", "Pickpockets.", fid="grey", power=[wrong])
    assert "grey" not in known(ops)


def test_an_id_comes_from_the_name():
    assert make_id("Lull Corporation") == "lull-corporation"
    assert make_id("The Caprock Combine") == "caprock-combine"
    assert make_id("The") == "the"


def test_a_new_faction_joins_the_campaigns(ops, tithonus):
    theirs = {"concord", "helix", "wardens", "tenured", "heirs"}
    assert set(known(ops)) == theirs
    m = FactionManager(ops)
    fid = m.create("Meridian Group", "A security firm.", aliases=["Meridian"])
    assert fid == "meridian-group"
    table = load(ops)
    assert set(table) == theirs | {"meridian-group"}
    assert table["concord"]["name"] == "The Concord"
    assert table[fid] == {"name": "Meridian Group", "aliases": ["Meridian"],
                          "description": "A security firm."}


def test_the_record_only_describes_the_faction(manager, ops):
    row = load(ops)["meridian-group"]
    assert row == {"name": "Meridian Group", "aliases": ["Meridian"], "kind": "security company",
                   "description": "A security firm that rents out its guards by the hour.",
                   "impulses": ["Sell fear, then sell the cure."],
                   "values": ["Never leaves a contract unpaid."], "tags": ["corp"]}


@pytest.mark.parametrize("raw", ["faction:meridian-group", "Meridian Group", "meridian",
                                 "faction:Meridian", "the Meridian Group"])
def test_a_faction_is_found_by_id_name_or_alias(manager, ops, raw):
    assert WorldIds(ops).resolve(raw) == ("faction:meridian-group", "")


def test_an_unknown_faction_is_refused_with_close_matches(manager, ops):
    cid, error = WorldIds(ops).resolve("faction:Meridan Group")
    assert cid == "" and "did you mean: faction:meridian-group" in error


@pytest.mark.parametrize("name, description, fid, words", [
    ("Meridian Groups", "x", "", "close to faction:meridian-group"),
    ("Pell Mardi", "x", "", "already names npc:Pell Mardi"),
    ("Grey Hands", "", "", "needs a description"),
    ("Grey Hands", "x", "Grey Hands", "lowercase letters"),
    ("Grey Hands", "x", "concord", "There is a faction 'concord' already"),
])
def test_what_create_refuses(manager, name, description, fid, words):
    with pytest.raises(FactionError, match=words):
        manager.create(name, description, fid)


def test_a_close_name_is_another_faction_with_another(manager, ops):
    assert manager.create("Meridian Groups", "A splinter.", another=True) == "meridian-groups"


def test_an_alias_is_checked(manager):
    manager.create("Grey Hands", "x", aliases=["the grey hands"])       # left out, with a note
    assert any("'the grey hands' is not kept" in n for n in manager.notes)
    with pytest.raises(FactionError, match="already names faction:meridian-group"):
        manager.create("Grey Fists", "x", aliases=["Meridian"])


def test_leader_and_successor_are_npcs(manager, ops):
    fid, before = manager.set_field("Meridian", "leader", ["pell mardi"])
    assert before is None and load(ops)[fid]["leader"] == "npc:Pell Mardi"
    with pytest.raises(FactionError, match="known NPC"):
        manager.set_field("Meridian", "successor", ["Nobody Here"])


def test_set_replaces_a_field_and_returns_the_old_value(manager, ops):
    fid, before = manager.set_field("Meridian", "impulses", ["Buy the rival.", "Hire the best."])
    assert before == ["Sell fear, then sell the cure."]
    assert load(ops)[fid]["impulses"] == ["Buy the rival.", "Hire the best."]
    manager.set_field("Meridian", "tags", [])                     # nothing given: cleared
    assert "tags" not in load(ops)[fid]
    manager.set_field("Meridian", "name", ["Meridian Security"])  # the id stays
    assert WorldIds(ops).resolve("Meridian Security") == ("faction:meridian-group", "")
    with pytest.raises(FactionError, match="fields are"):
        manager.set_field("Meridian", "goal", ["x"])
    with pytest.raises(FactionError, match="can't be empty"):
        manager.set_field("Meridian", "description", [])


def test_assets_are_named_with_a_note(manager, ops):
    manager.asset("Meridian", "The Armoury", "Two floors of rented guns.")
    manager.asset("Meridian", "the armoury", "Three floors now.")      # the same one
    assert load(ops)["meridian-group"]["assets"] == [{"name": "The Armoury",
                                                      "note": "Three floors now."}]
    manager.asset("Meridian", "The Armoury", remove=True)
    assert "assets" not in load(ops)["meridian-group"]
    with pytest.raises(FactionError, match="no asset"):
        manager.asset("Meridian", "The Vault", remove=True)


def test_facts_name_hold_and_teach_a_faction(manager, ops, tithonus):
    notes = NoteManager(tithonus)
    fid = notes.add_fact("Meridian guards were seen at the stairs.", holders=["faction:meridian"])
    fact = next(f for f in json.loads((Path(ops.world_state_dir) / "facts.json").read_text())
                if f["id"] == fid)
    assert fact["about"] == ["faction:meridian-group"]           # found in the text
    assert fact["holders"] == ["faction:meridian-group"]
    secret = notes.add_fact("Solt hid the key.", secret=True)
    waiting = ConsequenceManager(tithonus).add_consequence(
        "The Concord knows.", "y", trigger_type="on_learn", match=f"faction:concord learns {secret}")
    notes.tell(secret, ["faction:concord"])
    assert [c["id"] for c in notes.last_fired] == [waiting]


def test_a_public_fact_is_learned_by_the_factions_too(manager, tithonus):
    notes = NoteManager(tithonus)
    fid = notes.add_fact("The stairwell collapsed.", secret=True)
    waiting = ConsequenceManager(tithonus).add_consequence(
        "Meridian hears of it.", "y", trigger_type="on_learn",
        match=f"faction:meridian-group learns {fid}")
    notes.tell(fid, ["public"])
    assert waiting in [c["id"] for c in notes.last_fired]


def test_world_rules_find_the_factions_in_the_file(manager, ops):
    wr.define(ops, [PATIENCE])
    patience = wr.find_rule(ops, "Patience")
    assert wr.resolve_holder(ops, patience, "Meridian") == "faction:meridian-group"
    assert wr.resolve_holder(ops, patience, "faction:tenured") == "faction:tenured"
    assert wr.holder_name(ops, "faction:meridian-group") == "Meridian Group"
    wr.change(ops, "Patience", "Meridian", by=-2)
    shown = manager.show("Meridian")
    assert "Patience" in shown and "3" in shown


def test_show_lists_what_it_knows_by_id(manager, tithonus):
    fid = NoteManager(tithonus).add_fact("The contract is forged.",
                                          holders=["faction:meridian-group"])
    shown = manager.show("meridian")
    assert shown.startswith("Meridian Group (faction:meridian-group)")
    assert f"Knows: {fid}" in shown and "Never leaves a contract unpaid." in shown


def test_the_command_line(tithonus):
    env = dict(os.environ, GM_WORLD_STATE_BASE=tithonus)

    def run(*words):
        return subprocess.run(["bash", str(ROOT / "tools" / "gm-faction.sh"), *words],
                              capture_output=True, text=True, env=env)

    made = run("create", "Grey Hands", "--description", "Pickpockets of the third floor.",
               "--impulses", "Take what isn't nailed down.", "--tags", "gang", "--id", "grey")
    assert made.returncode == 0 and "[SUCCESS] Faction faction:grey" in made.stdout, made.stderr
    assert run("alias", "grey", "the Hands").returncode == 0
    listed = run("list").stdout
    assert "faction:grey — Grey Hands: Pickpockets" in listed and "faction:concord" in listed
    changed = run("set", "the Hands", "--kind", "gang", "--impulses", "Never the same pocket twice.", "Share.")
    assert changed.returncode == 0 and "faction:grey kind set" in changed.stdout
    assert "faction:grey impulses set (was: Take what isn't nailed down.)" in changed.stdout
    assert "Never the same pocket twice.\n    - Share.\n" in run("show", "grey").stdout
    assert run("set", "the Hands").stderr.startswith("[ERROR] Say what changes: --name, --description")
    bad = run("show", "Nobody")
    assert bad.returncode == 1 and bad.stderr.startswith("[ERROR]") and not bad.stdout


def test_the_factions_are_listed_shown_and_set(ops):
    m = FactionManager(ops)
    assert "faction:concord — The Concord" in "\n".join(m.list_lines())
    assert m.show("The Tenured").startswith("The Tenured (faction:tenured)")
    m.set_field("tenured", "kind", ["the crews"])
    assert load(ops)["tenured"]["kind"] == "the crews" and "concord" in load(ops)


# ---------- members ----------

def _cards(ops):
    from cards import Cards
    return Cards(ops)


def _npcs(ops):
    return json.loads((Path(ops.world_state_dir) / "npcs.json").read_text())


def test_joining_puts_the_membership_on_the_sheet(manager, ops):
    done = manager.join("Meridian", "Pell Mardi")
    assert done["npc"] == "Pell Mardi" and not done["changed"]
    assert _npcs(ops)["Pell Mardi"]["identity"]["factions"] == [{"id": "meridian-group"}]
    manager.join("concord", "Pell Mardi", secret=True)
    assert _npcs(ops)["Pell Mardi"]["identity"]["factions"][1] == {"id": "concord", "secret": True}
    card = "\n".join(_cards(ops).npc_card("Pell Mardi"))
    assert "member of: Meridian Group; The Concord (SECRET: only its members know" in card
    assert "Members: Pell Mardi" in manager.show("Meridian")
    assert "Pell Mardi (secret: only its members know)" in manager.show("concord")


def test_the_members_of_a_faction_stand_by_surname(manager):
    for name in ("Hessa Tolland", "Pell Mardi", "Dov Achterberg"):
        manager.join("Meridian", name)
    assert "  Members: Dov Achterberg; Pell Mardi; Hessa Tolland\n" in manager.show("Meridian")


def test_a_membership_is_joined_once_and_its_secret_can_change(manager, ops):
    manager.join("Meridian", "Pell Mardi")
    with pytest.raises(FactionError, match="a member of Meridian Group already"):
        manager.join("Meridian", "Pell Mardi")
    assert manager.join("Meridian", "Pell Mardi", secret=True)["changed"]
    assert _npcs(ops)["Pell Mardi"]["identity"]["factions"] == [{"id": "meridian-group", "secret": True}]
    manager.join("Meridian", "Pell Mardi", secret=False)
    assert _npcs(ops)["Pell Mardi"]["identity"]["factions"] == [{"id": "meridian-group"}]


def test_only_npcs_join(manager):
    with pytest.raises(FactionError, match="Only NPCs belong to factions"):
        manager.join("Meridian", "player")


def test_a_member_knows_what_the_faction_knows(manager, ops, tithonus):
    notes = NoteManager(tithonus)
    fid = notes.add_fact("Meridian pays the Heirs.", holders=["faction:meridian-group"])
    manager.join("Meridian", "Pell Mardi")
    card = "\n".join(_cards(ops).npc_card("Pell Mardi"))
    assert fid in card                                            # one "they know" list
    assert fid in [f["id"] for f in notes.find(held_by=["Pell Mardi"])]
    assert notes.tell(fid, ["Pell Mardi"]) == []                    # knew it already
    assert _cards(ops).npc_card("Inspector Maren Solt") and fid not in "\n".join(_cards(ops).npc_card("Inspector Maren Solt"))


def test_joining_is_learning(manager, tithonus):
    notes = NoteManager(tithonus)
    first = notes.add_fact("The guards are bribable.", holders=["faction:meridian-group"])
    second = notes.add_fact("The vault code is 0451.", holders=["faction:meridian-group"])
    cm = ConsequenceManager(tithonus)
    one = cm.add_consequence("Pell sells it.", "y", trigger_type="on_learn",
                             match=f"npc:Pell Mardi learns {first}")
    two = cm.add_consequence("Pell opens the vault.", "y", trigger_type="on_learn",
                             match=f"npc:Pell Mardi learns {second}")
    done = manager.join("Meridian", "Pell Mardi")
    assert done["learned"] == [first, second]
    assert {c["id"] for c in done["fired"]} == {one, two}


def test_what_a_faction_learns_its_living_members_learn(manager, ops, tithonus):
    manager.join("Meridian", "Pell Mardi")
    manager.join("Meridian", "Inspector Maren Solt")
    npcs = _npcs(ops)
    npcs["Inspector Maren Solt"].setdefault("status", {})["state"] = "dead"
    (Path(ops.world_state_dir) / "npcs.json").write_text(json.dumps(npcs))
    notes = NoteManager(tithonus)
    fid = notes.add_fact("The stairs are mined.", secret=True)
    cm = ConsequenceManager(tithonus)
    alive = cm.add_consequence("Pell warns Solt.", "y", trigger_type="on_learn",
                               match=f"npc:Pell Mardi learns {fid}")
    dead = cm.add_consequence("Solt hears.", "y", trigger_type="on_learn",
                              match=f"npc:Inspector Maren Solt learns {fid}")
    notes.tell(fid, ["faction:meridian-group"])
    fired = {c["id"] for c in notes.last_fired}
    assert alive in fired and dead not in fired


def test_leaving_loses_what_only_the_faction_knew(manager, tithonus):
    notes = NoteManager(tithonus)
    theirs = notes.add_fact("The client is the Concord.", holders=["faction:meridian-group"])
    own = notes.add_fact("Pell owes Solt.", holders=["npc:Pell Mardi", "faction:meridian-group"])
    manager.join("Meridian", "Pell Mardi")
    assert manager.leave("Meridian", "Pell Mardi")["lost"] == [theirs]
    found = [f["id"] for f in notes.find(held_by=["Pell Mardi"])]
    assert own in found and theirs not in found
    with pytest.raises(FactionError, match="no member"):
        manager.leave("Meridian", "Pell Mardi")


def test_a_leader_is_a_member(manager, ops):
    manager.set_field("Meridian", "leader", ["Pell Mardi"])
    assert _npcs(ops)["Pell Mardi"]["identity"]["factions"] == [{"id": "meridian-group"}]
    assert "Pell Mardi is its leader, so a member now." in manager.notes


def test_a_leader_who_becomes_the_character_leads_no_more(manager, ops):
    from handover import move_id
    manager.set_field("Meridian", "leader", ["Pell Mardi"])
    notes = move_id(ops, "npc:Pell Mardi", "player")
    assert "leader" not in load(ops)["meridian-group"]
    assert any("was the leader of faction:meridian-group" in n for n in notes)


def test_npc_create_joins_factions(manager, tithonus):
    env = dict(os.environ, GM_WORLD_STATE_BASE=tithonus)

    def run(*words):
        return subprocess.run(["bash", str(ROOT / "tools" / "gm-npc.sh"), *words],
                              capture_output=True, text=True, env=env)

    bad = run("create", "Ilse Varga", "a guard", "--nowhere", "--alias", "Ilse",
              "--faction", "Nobody")
    assert bad.returncode == 1 and "No faction" in bad.stderr
    assert "Ilse Varga" not in _npcs(JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN)))
    made = run("create", "Ilse Varga", "a guard", "--nowhere", "--alias", "Ilse", "--faction", "Meridian",
               "--secret-faction", "concord")
    assert made.returncode == 0, made.stderr
    assert "npc:Ilse Varga joined faction:meridian-group" in made.stdout
    assert "joined faction:concord (secret" in made.stdout


# ---------- plots and the brief ----------

def _plots(tithonus):
    from plot_manager import PlotManager
    return PlotManager(tithonus)


def _here(ops):
    return site_here(ops.world_state_dir)


def test_a_faction_owns_and_is_in_plots(manager, tithonus):
    plots = _plots(tithonus)
    key = plots.add("Hostile Takeover", "own every guard post on the ring", owner="Meridian", kind="background", involves=["faction:concord"])
    stored = plots.plots()[key]
    assert stored["owner"] == "faction:meridian-group" and stored["involves"] == ["faction:concord"]
    assert "=== Hostile Takeover (background, Meridian Group, open) ===" in plots.show(key)
    assert "goal: own every guard post on the ring" in plots.show(key)
    assert "Plot Hostile Takeover (open), goal: own every guard post on the ring" in manager.show("Meridian")
    assert "Hostile Takeover" in manager.show("concord").split("In plots: ")[1].splitlines()[0]
    plots.involve(key, ["The Tenured"], [])
    assert plots.plots()[key]["involves"] == ["faction:concord", "faction:tenured"]


def test_the_brief_names_a_faction_owner(manager, tithonus):
    from session_manager import SessionManager
    _plots(tithonus).add("Hostile Takeover", "own every guard post", owner="Meridian", kind="background")
    assert "Hostile Takeover (background, Meridian Group): own every guard post" in SessionManager(tithonus).get_full_context()


def test_a_faction_with_a_member_here_gets_a_card(manager, ops, tithonus):
    _plots(tithonus).add("Hostile Takeover", "own every guard post", owner="Meridian")
    manager.join("Meridian", "Pell Mardi", secret=True)
    put_in_scene(ops.world_state_dir, "Pell Mardi")
    scene = "\n".join(_cards(ops).scene())
    assert "FACTION Meridian Group (faction:meridian-group; security company)" in scene
    assert "members here: Pell Mardi (SECRET member: only its members know)" in scene
    assert "impulses: Sell fear, then sell the cure." in scene
    assert "values: Never leaves a contract unpaid." in scene
    assert "wants (its plots, above): Hostile Takeover" in scene
    assert "FACTION The Concord" not in scene                       # nobody of theirs here


def test_a_faction_tied_to_the_place_by_a_plot_gets_a_card(manager, ops, tithonus):
    _plots(tithonus).add("Hostile Takeover", "own every guard post", owner="Meridian", involves=[f"location:{_here(ops)}"])
    scene = "\n".join(_cards(ops).scene())
    assert "FACTION Meridian Group" in scene and "tied to this place by: Hostile Takeover" in scene


# ---------- presence ----------

def test_presence_is_written_on_the_place(manager, ops):
    place = _here(ops)
    key, here = manager.set_presence(place, ["Meridian=4", "concord=0"])
    assert key == place and here == {"meridian-group": 4, "concord": 0}
    stored = json.loads((Path(ops.world_state_dir) / "locations.json").read_text())[place]
    assert stored["presence"] == {"meridian-group": 4, "concord": 0}
    _, here = manager.set_presence(place, [], remove=["concord"])
    assert here == {"meridian-group": 4}
    assert "Presence: " + place + " 4" in manager.show("Meridian")


@pytest.mark.parametrize("given, words", [
    (["Meridian=6"], "from 0 \\(not there\\) to 5"),
    (["Meridian"], "<faction>=N"),
    (["Nobody=2"], "No faction"),
])
def test_presence_is_checked(manager, ops, given, words):
    with pytest.raises(FactionError, match=words):
        manager.set_presence(_here(ops), given)


def test_a_present_faction_gets_a_card_and_zero_means_not_here(manager, ops):
    manager.set_presence(_here(ops), ["Meridian=3", "concord=0"])
    scene = "\n".join(_cards(ops).scene())
    assert "Presence (0–5): Meridian Group 3; not here: The Concord" in scene
    assert "FACTION Meridian Group" in scene and "presence here: 3" in scene
    assert "FACTION The Concord" not in scene


def test_the_place_card_names_the_factions_with_eyes_there(manager, ops):
    """From a presence of 4 a faction may see what happens here, but it learns it only
    when it is told: the card names it, with the command."""
    manager.set_presence(_here(ops), ["Meridian=4", "concord=3"])
    lines = [ln.strip() for ln in "\n".join(_cards(ops).scene()).splitlines()]
    at = lines.index("Presence (0–5): Meridian Group 4, The Concord 3")
    assert lines[at + 1] == ("Eyes here: Meridian Group. What happens here, if they'd see it: "
                             "bash tools/gm-note.sh tell <fact id> faction:meridian-group")
    manager.set_presence(_here(ops), ["Meridian=3"])
    assert "Eyes here" not in "\n".join(_cards(ops).scene())


def test_the_presence_command(manager, ops, tithonus):
    env = dict(os.environ, GM_WORLD_STATE_BASE=tithonus)

    def run(*words):
        return subprocess.run(["bash", str(ROOT / "tools" / "gm-location.sh"), "presence", *words],
                              capture_output=True, text=True, env=env)

    done = run(_here(ops), "Meridian=2", "tenured=5")
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == f"{_here(ops)}: The Tenured 5, Meridian Group 2"
    assert run(_here(ops)).stdout.strip() == f"{_here(ops)}: The Tenured 5, Meridian Group 2"
    bad = run(_here(ops), "Meridian=9")
    assert bad.returncode == 1 and bad.stderr.startswith("[ERROR]")


def test_presence_is_the_sites_not_a_rooms(manager, ops, tithonus):
    """Presence is read from the site for every location in it, so it is written there: a
    change for a location is refused and names the site; without a change, the location
    shows its site's, and nothing is written."""
    from location_manager import LocationManager
    site = _here(ops)
    room = f"{site}#Loading Dock"
    LocationManager(tithonus).add_location(room, "at the back", "A dock with a rolling door.")
    manager.set_presence(site, ["Meridian=4"])
    before = (Path(ops.world_state_dir) / "locations.json").read_text(encoding="utf-8")
    for given, remove in ((["Meridian=2"], []), ([], ["Meridian"])):
        with pytest.raises(FactionError, match=f'presence "{site}" <faction>=N'):
            manager.set_presence(room, given, remove)
    assert manager.set_presence(room, []) == (room, {"meridian-group": 4})
    assert (Path(ops.world_state_dir) / "locations.json").read_text(encoding="utf-8") == before


# ---------- leaders, and no factions yet ----------

def test_a_dead_leader_is_marked_and_the_successor_named(manager, ops, tithonus):
    from factions import succession
    from npc_manager import NPCManager
    manager.set_field("Meridian", "leader", ["Pell Mardi"])
    manager.set_field("Meridian", "successor", ["Inspector Maren Solt"])
    NPCManager(tithonus).kill_npc("Pell Mardi", "test")
    assert "Leader: Pell Mardi (dead)" in manager.show("Meridian")
    notes = succession(ops, "npc:Pell Mardi")
    assert notes and "Inspector Maren Solt takes over" in notes[0] and "set meridian-group --leader" in notes[0]
    assert "name another successor" in succession(ops, "npc:Inspector Maren Solt")[0]


def test_a_campaign_without_factions_is_told_to_make_them(ops):
    import faction_turns as ft
    import world_rules as wr
    (Path(ops.world_state_dir) / "factions.json").unlink()
    with pytest.raises(ft.TurnError, match="no factions yet"):
        ft.check(ops, [{"faction": "tenured", "action": "build", "power": "Military"}])
    with pytest.raises(wr.RulesError, match="comes with the factions.*none yet"):
        wr.find_rule(ops, "Military")


def test_npc_show_names_the_factions(manager, tithonus):
    from npc_manager import NPCManager
    manager.join("Meridian", "Pell Mardi", secret=True)
    shown = NPCManager(tithonus).show("Pell Mardi")
    assert "factions: Meridian Group (secret: only its members know)" in shown
