"""The opening (gm-session.sh opening): a new campaign's first scene in one go,
all or nothing, made only through the functions play uses."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from opening import Opening, OpeningError, summary
from session_manager import SessionManager
from tests.sheets import npc, player

ROOT = Path(__file__).resolve().parent.parent

SPEC = {
    "time": "2187-10-25 19:00",
    "place": {"name": "Lanternside", "position": "Level 40 of the Spine",
              "description": "A night market under failing holo-ads."},
    "exits": [{"name": "The Lantern noodle stall", "aliases": ["the Lantern"],
               "description": "Six stools and a steaming pot under a tarp."},
              {"name": "The Mercy Line stairwells", "position": "down into the Rust",
               "description": "Wet concrete stairs that smell of rust.",
               "path": "a rusted door"}],
    "npcs": [{"name": "Auntie Ro", "role": "runs the noodle stall", "attitude": "friendly",
              "aliases": ["Ro"], "location": "The Lantern noodle stall"},
             {"name": "Dekker", "role": "a Reclaimer crew boss", "attitude": "hostile"},
             {"name": "Mags Teller", "role": "a fixer", "aliases": ["Mags"], "nowhere": True,
              "present": False},
             {"name": "Seraphine Halcyon-Vey", "role": "the sleeve's first owner",
              "aliases": [], "nowhere": True, "present": False}],
    "plot": {"name": "The Writ", "kind": "main",
             "hook": "Dekker's crew walks into the market with a writ for a sleeve.",
             "owner": "Dekker", "goal": "bring the sleeve back to Meridian",
             "involves": ["Dekker", "Seraphine Halcyon-Vey", "Lanternside"]},
    "developments": [
        {"fact": "Meridian has bought Level 40's debt and is foreclosing Lanternside.",
         "holders": ["street", "Auntie Ro"],
         "clock": {"name": "The Foreclosure", "segments": 4, "due_in": "3d",
                   "consequence": "Lanternside is cleared"}},
        {"fact": "Auntie Ro hid the sleeve in her back room.", "holders": ["Auntie Ro"],
         "consequence": {"text": "Dekker leans on Ro",
                         "triggers": [{"type": "on_location", "match": "the Lantern"}]}},
    ],
}


@pytest.fixture
def world(tmp_path):
    ws = tmp_path / "world-state"
    camp = ws / "campaigns" / "c"
    camp.mkdir(parents=True)
    (ws / "active-campaign.txt").write_text("c")
    for name, payload in {"campaign-overview.json": {"campaign_name": "C"},
                          "character.json": player("Fearghas"),
                          "npcs.json": {}, "locations.json": {}, "plots.json": {}}.items():
        (camp / name).write_text(json.dumps(payload))
    return str(ws), camp


def _load(camp, name):
    return json.loads((camp / name).read_text(encoding="utf-8"))


def test_the_opening_makes_ordinary_records(world):
    ws, camp = world
    result = Opening(ws).apply(json.loads(json.dumps(SPEC)))

    locations = _load(camp, "locations.json")
    assert locations["The Lantern noodle stall"]["aliases"] == ["the Lantern"]
    assert locations["The Lantern noodle stall"]["position"] == "next to Lanternside"
    assert {"to": "The Mercy Line stairwells", "path": "a rusted door"} in \
        locations["Lanternside"]["connections"]
    assert locations["Lanternside"]["description"].startswith("A night market")

    npcs = _load(camp, "npcs.json")
    assert npcs["Auntie Ro"]["places"]["usual"] == ["The Lantern noodle stall"]
    assert npcs["Dekker"]["places"]["usual"] == ["Lanternside"]  # the place, by default
    assert npcs["Mags Teller"]["places"]["usual"] == []

    overview = _load(camp, "campaign-overview.json")
    assert overview["player_position"]["current_location"] == "Lanternside"
    assert overview["scene"] == {"location": "Lanternside", "present": ["Auntie Ro", "Dekker"]}
    assert overview["game_time"] == "2187-10-25T19:00"
    assert overview["opened"] == "2187-10-25T19:00"

    plot = _load(camp, "plots.json")["The Writ"]
    assert plot["status"] == "open" and plot["stands"] == SPEC["plot"]["hook"]
    assert plot["owner"] == "npc:Dekker" and plot["goal"] == "bring the sleeve back to Meridian"
    assert plot["involves"] == ["npc:Dekker", "npc:Seraphine Halcyon-Vey", "location:Lanternside"]
    clocks = _load(camp, "threat-clocks.json")
    assert clocks["The Foreclosure"]["plots"] == ["The Writ"]        # the opening's plot
    assert all(f.get("plots") == ["The Writ"] for f in _load(camp, "facts.json") if not f.get("attitude"))

    facts = _load(camp, "facts.json")
    assert {f["fact"]: f["holders"] for f in facts} == {
        SPEC["developments"][0]["fact"]: ["street", "npc:Auntie Ro"],
        SPEC["developments"][1]["fact"]: ["npc:Auntie Ro"],
        # an attitude becomes a fact the NPC holds about the player
        "friendly": ["npc:Auntie Ro"],
        "hostile": ["npc:Dekker"]}
    active = _load(camp, "consequences.json")["active"]
    [con] = [c for c in active if c["id"] in result["consequences"]]     # the development's
    assert con["triggers"] == [{"type": "on_location", "match": "location:The Lantern noodle stall"}]
    [outcome] = [c for c in active if c["id"] not in result["consequences"]]   # the clock's
    assert outcome["triggers"] == [{"type": "on_clock", "match": "clock:The Foreclosure:4"}]

    assert result["horizon"] == ["Dekker", "Seraphine Halcyon-Vey"]   # no look or personality yet
    text = summary(result)
    assert "Hook: Dekker's crew walks into the market" in text
    assert "On the horizon (named, not built until play walks there): " \
           "Dekker, Seraphine Halcyon-Vey" in text


def test_the_brief_carries_the_hook_and_horizon_on(world):
    ws, _ = world
    Opening(ws).apply(json.loads(json.dumps(SPEC)))
    ctx = SessionManager(ws).get_full_context()
    assert "The Writ (main, Dekker): Dekker's crew walks into the market with a writ for a sleeve." in ctx
    assert "  goal: bring the sleeve back to Meridian" in ctx
    assert "  still sketches (named, not built): Dekker, Seraphine Halcyon-Vey" in ctx


def test_a_refused_part_keeps_nothing(world):
    ws, camp = world
    before = {p.name: p.read_bytes() for p in camp.iterdir() if p.is_file()}
    spec = json.loads(json.dumps(SPEC))
    spec["developments"][1]["consequence"]["triggers"][0]["match"] = "Nowhere At All"
    with pytest.raises(OpeningError, match="Nothing of the opening was kept"):
        Opening(ws).apply(spec)
    assert {p.name: p.read_bytes() for p in camp.iterdir() if p.is_file()} == before


def test_refusals(world):
    ws, camp = world
    for broken, why in [({}, "needs a \"place\""),
                        ({"place": "X"}, "needs a \"plot\""),
                        ({"place": "X", "plot": {"name": "P"}}, "needs a \"hook\""),
                        ({"place": "X", "plot": {"name": "P", "hook": "h"}}, "needs a \"goal\""),
                        ({"place": "X", "plot": "P", "hook": "h", "room": "Y"}, "Unknown field")]:
        with pytest.raises(OpeningError, match=why):
            Opening(ws).apply(broken)
    bare_exit = json.loads(json.dumps(SPEC))
    del bare_exit["exits"][0]["description"]
    with pytest.raises(OpeningError, match="'The Lantern noodle stall' needs a \"description\""):
        Opening(ws).apply(bare_exit)
    Opening(ws).apply(json.loads(json.dumps(SPEC)))
    with pytest.raises(OpeningError, match="set up already"):
        Opening(ws).apply(json.loads(json.dumps(SPEC)))


def test_needs_a_character_and_a_new_campaign(world):
    ws, camp = world
    (camp / "character.json").unlink()
    with pytest.raises(OpeningError, match="Create the character first"):
        Opening(ws).apply(json.loads(json.dumps(SPEC)))
    (camp / "character.json").write_text(json.dumps(player("Fearghas")))
    Opening(ws).apply(json.loads(json.dumps(SPEC)))
    with pytest.raises(OpeningError, match="set up already"):
        Opening(ws).apply(json.loads(json.dumps(SPEC)))


def test_existing_places_npcs_and_plot_are_used_as_they_are(world):
    ws, camp = world
    (camp / "locations.json").write_text(json.dumps({"Lanternside": {"position": "imported"}}))
    (camp / "npcs.json").write_text(json.dumps(
        {"Dekker": npc("Dekker", places=[], identity={"name": "Dekker", "role": "imported"})}))
    (camp / "plots.json").write_text(json.dumps(
        {"The Writ": {"kind": "main", "status": "open", "description": "Meridian wants it."}}))
    with pytest.raises(OpeningError, match="'Lanternside' has no description yet"):
        Opening(ws).apply({"place": "Lanternside", "npcs": ["Dekker"],
                           "plot": "The Writ", "hook": "The crew walks in."})
    Opening(ws).apply({"place": {"name": "Lanternside", "description": "A night market."},
                       "npcs": ["Dekker"], "plot": "The Writ", "hook": "The crew walks in."})
    assert _load(camp, "locations.json")["Lanternside"] == {"position": "imported",
                                                             "description": "A night market."}
    assert _load(camp, "npcs.json")["Dekker"]["identity"]["role"] == "imported"
    assert _load(camp, "campaign-overview.json")["scene"]["present"] == ["Dekker"]
    plot = _load(camp, "plots.json")["The Writ"]
    assert plot["status"] == "open" and plot["stands"] == "The crew walks in."


def test_cli(world):
    ws, camp = world
    (camp / "factions.json").write_text(json.dumps({"meridian": {"name": "Meridian", "description": "A bank."}}))
    def run():
        return subprocess.run(["bash", str(ROOT / "tools" / "gm-session.sh"), "opening", json.dumps(SPEC)],
                              capture_output=True, text=True, env=dict(os.environ, GM_WORLD_STATE_BASE=str(ws)))
    r = run()
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[SUCCESS] The opening is set up" in r.stdout
    assert "[DO] Before you narrate the first scene: ask the agent `secret-keeper`" in r.stdout
    assert "[DO] Meridian needs a plan: ask the agent `faction`, \"You decide for Meridian.\"" in r.stdout
    r = run()
    assert r.returncode == 1 and "set up already" in r.stderr


def test_the_plot_starts_with_its_hook_and_consequences_say_when(world):
    ws, camp = world
    result = Opening(ws).apply(json.loads(json.dumps(SPEC)))
    assert _load(camp, "plots.json")["The Writ"]["stands"] == SPEC["plot"]["hook"]
    [con] = [c for c in _load(camp, "consequences.json")["active"]
             if c["id"] in result["consequences"]]
    from consequence_manager import when_words
    assert "trigger" not in con
    assert when_words(con) == "at The Lantern noodle stall"   # what it waits for, in words


def _with(developments, **more):
    return dict(json.loads(json.dumps(SPEC)), developments=developments, **more)


def test_a_consequence_may_wait_on_a_clock_given_later(world):
    """A consequence on "<clock>:1" may come before the development that makes the
    clock: the clocks are made first, whatever the order."""
    ws, _ = world
    result = Opening(ws).apply(_with([
        {"fact": "A thug is told to find the driver.",
         "consequence": {"text": "The thug asks at the garage",
                         "triggers": [{"type": "on_clock", "match": "Repossession:1"}]}},
        {"fact": "The convoy is hired.",
         "clock": {"name": "Repossession", "text": "The convoy comes", "segments": 4, "on": "event"}}]))
    assert result["clocks"] == ["Repossession"] and len(result["consequences"]) == 1


def test_a_development_is_known_to_nobody_and_nowhere_unless_it_says_so(world):
    """The fields are a beat's: "#1" is the first of them, for the lie about it."""
    ws, camp = world
    result = Opening(ws).apply(_with([
        {"fact": "The guild blew up the depot."},
        {"fact": "A gas leak destroyed the depot.", "holders": ["public"], "truth": "wrong", "version_of": "#1"},
        {"fact": "Ro saw a van.", "holders": ["Auntie Ro"], "at": "the Lantern", "about": ["Dekker"]}]))
    facts = {f["id"]: f for f in _load(camp, "facts.json")}
    truth, lie, van = (facts[i] for i in result["facts"])
    assert truth["holders"] == [] and "at" not in truth and truth["plots"] == ["The Writ"]
    assert (lie["holders"], lie["truth"], lie["version_of"]) == (["public"], "wrong", truth["id"])
    assert (van["holders"], van["at"], van["about"]) == (
        ["npc:Auntie Ro"], "location:The Lantern noodle stall", ["npc:Dekker", "npc:Auntie Ro"])


def test_a_refused_development_keeps_nothing(world):
    ws, camp = world
    before = {p.name: p.read_bytes() for p in camp.iterdir() if p.is_file()}
    fine = {"fact": "It rained."}
    for bad, why in [
            ("It rained.", "a list of objects"),
            ({"holders": ["street"]}, "fact #2: it needs a \"fact\""),
            ({"fact": "x", "who": ["street"]}, "unknown field.s. who"),
            ({"fact": "x", "holders": ["Nobody"]}, "fact #2: holders: Nothing called 'Nobody'"),
            ({"fact": "x", "consequence": {"text": "something, sometime"}}, "needs a \"text\" and \"triggers\""),
            ({"fact": "x", "consequence": {"text": "z", "triggers": [{"type": "on_time", "match": "2189-10-27"}]}},
             "The consequence 'z' was refused: on_time"),
            ({"fact": "x", "clock": "Tracker"}, "\"clock\" is an object"),
            ({"fact": "x", "clock": {"name": "Tracker", "segments": 0}}, "The clock 'Tracker' was refused: segments"),
            ({"fact": "x", "clock": {"segments": 2}}, "A clock's name is short")]:
        with pytest.raises(OpeningError, match=why):
            Opening(ws).apply(_with([fine, bad]))
        assert {p.name: p.read_bytes() for p in camp.iterdir() if p.is_file()} == before


def test_a_place_named_after_another_and_a_needless_alias(world):
    """An alias the name already covers ("the Underpass" for The Underpass) or a
    common word ("the market") is left out with a note, and a refused close name ("Orchid Room service alley" beside The
    Orchid Room) names the entry's key, "another": true, not the command line's
    --another."""
    ws, camp = world
    spec = json.loads(json.dumps(SPEC))
    spec["place"]["aliases"] = ["lanternside", "the market"]
    spec["exits"][1]["name"] = "Lanternside stairwells"
    with pytest.raises(OpeningError, match='add "another": true to its entry'):
        Opening(ws).apply(json.loads(json.dumps(spec)))
    spec["exits"][1]["another"] = True
    result = Opening(ws).apply(spec)
    assert any("'lanternside' is not kept as an alias" in n for n in result["notes"])
    assert any("'the market' is not kept as an alias: it is a common word" in n
               for n in result["notes"])
    assert "aliases" not in _load(camp, "locations.json")["Lanternside"]


def test_the_opening_names_tied_factions_with_no_relation(world):
    """Once, as play begins: a tie with no Relation written (unset is not 0)."""
    import world_rules
    from factions import FactionManager
    from json_ops import JsonOperations
    ws, camp = world
    ops = JsonOperations(str(camp))
    m = FactionManager(ops)
    m.create("The Tenders", "Priests of the machine.", fid="tenders")
    m.create("The Houses", "The pleasure-houses.", fid="houses")
    m.create("The Wardens", "The deck militia.", fid="wardens")
    m.tie("tenders", "houses", "useful sinners")
    m.tie("wardens", "tenders", "masters who pay in sermons")
    world_rules.change(ops, "Relation", "tenders+wardens", to=3)
    text = summary(Opening(ws).apply(json.loads(json.dumps(SPEC))))
    assert "Tied but no Relation set: The Houses and The Tenders" in text
    assert "Relation\" \"houses+tenders\" N" in text
    assert "The Tenders and The Wardens" not in text


def test_a_new_npc_with_a_long_name_needs_aliases(world):
    """As for the player: a new NPC whose name has several words gives "aliases"
    ([] if there is no shorter name), all of them named at once, before anything is
    written. A name of one word, titles aside, needs none."""
    ws, camp = world
    spec = json.loads(json.dumps(SPEC))
    del spec["npcs"][2]["aliases"]                       # Mags Teller
    del spec["npcs"][3]["aliases"]                       # Seraphine Halcyon-Vey
    spec["npcs"].append({"name": "Brother Aurelio", "role": "a preacher", "present": False,
                         "aliases": ["Aurelio"]})
    spec["npcs"].append({"name": "Sir Wren", "role": "a knight", "present": False})
    with pytest.raises(OpeningError, match='none given for Mags Teller, Seraphine Halcyon-Vey\\.'):
        Opening(ws).apply(json.loads(json.dumps(spec)))
    assert _load(camp, "npcs.json") == {}
    spec["npcs"][2]["aliases"] = ["Mags"]
    spec["npcs"][3]["aliases"] = []
    Opening(ws).apply(spec)
    assert _load(camp, "npcs.json")["Mags Teller"]["identity"]["aliases"] == ["Mags"]


def test_a_development_nobody_knows_names_who_it_is_about(world):
    """Whoever did it knows it: a development held by nobody that is about people
    names them in the opening's notes, with the tell."""
    ws, camp = world
    spec = json.loads(json.dumps(SPEC))
    spec["developments"][1].pop("holders")           # "Auntie Ro hid the sleeve ..."
    result = Opening(ws).apply(spec)
    fid = result["facts"][1]
    note = next(n for n in result["notes"] if "known to nobody" in n)
    assert note.startswith(f"[CHECK] {fid} is known to nobody, though it is about npc:Auntie Ro")
    assert f'bash tools/gm-note.sh tell {fid} "npc:Auntie Ro"' in note
    assert note in summary(result)


def test_what_the_character_knows_of_someone_is_a_fact_on_their_card(world):
    """`character_knows`: a fact only the character holds, about that person, from
    nowhere in particular, recorded once everyone exists; their card shows it."""
    ws, camp = world
    spec = json.loads(json.dumps(SPEC))
    spec["npcs"][0]["character_knows"] = "Ro has fed Fearghas on credit since he was a boy; Dekker scares her."
    result = Opening(ws).apply(spec)
    facts = {f["id"]: f for f in _load(camp, "facts.json")}
    known = facts[result["facts"][0]]
    assert known["fact"].startswith("Ro has fed Fearghas on credit")
    assert known["holders"] == ["player"] and "at" not in known
    assert {"npc:Auntie Ro", "npc:Dekker"} <= set(known["about"])
    from cards import Cards
    from json_ops import JsonOperations
    card = "\n".join(Cards(JsonOperations(str(camp))).npc_card("Auntie Ro"))
    assert result["facts"][0] in card


def test_a_room_of_the_place_is_a_location_in_its_site(world):
    """An exit inside the opening's place (a room upstairs) is a location in its
    site, "<place>#<room>": the place is made first, so the site exists."""
    ws, camp = world
    spec = json.loads(json.dumps(SPEC))
    spec["exits"].append({"name": "Lanternside#Ro's Back Room",
                          "description": "A curtained storeroom behind the stall."})
    result = Opening(ws).apply(spec)
    assert "Lanternside#Ro's Back Room" in result["exits"]
    room = _load(camp, "locations.json")["Lanternside#Ro's Back Room"]
    assert room["description"].startswith("A curtained storeroom") and not room.get("connections")
    from cards import Cards
    from json_ops import JsonOperations
    card = Cards(JsonOperations(str(camp))).site_card("Lanternside", plots=False)
    assert "Inside: Ro's Back Room" in card


def test_a_new_opening_place_has_a_way_to_the_places_on_record(world):
    """The frame's places exist before the opening: the first scene's place is joined to
    one of them, by one of its exits, or refused with nothing made."""
    from location_manager import LocationManager
    ws, camp = world
    assert LocationManager(ws).add_location("The Spine", "the arcology's core", "Lifts and wind.")
    spec = json.loads(json.dumps(SPEC))
    with pytest.raises(OpeningError, match="'Lanternside' has no way to a place on record"):
        Opening(ws).apply(spec)
    assert list(_load(camp, "locations.json")) == ["The Spine"]
    spec["exits"].append({"name": "The Spine", "path": "the freight lift"})
    Opening(ws).apply(spec)
    assert _load(camp, "locations.json")["The Spine"]["connections"] == [
        {"to": "Lanternside", "path": "the freight lift"}]


def test_an_opening_in_a_location_of_a_site_has_exits_out_of_it(world):
    """The opening's place may be a location in a site: its exits outside the site are
    connected to it, as to any place."""
    ws, camp = world
    from location_manager import LocationManager
    assert LocationManager(ws).add_location("Lanternside", "Level 40 of the Spine",
                                            "A night market under failing holo-ads.")
    spec = json.loads(json.dumps(SPEC))
    spec["place"] = {"name": "Lanternside#The Stall Row", "position": "the middle of the market",
                     "description": "Stalls shoulder to shoulder under dripping tarps."}
    Opening(ws).apply(spec)
    row = _load(camp, "locations.json")["Lanternside#The Stall Row"]
    assert {"to": "The Mercy Line stairwells", "path": "a rusted door"} in row["connections"]
    assert any(c["to"] == "The Lantern noodle stall" for c in row["connections"])
