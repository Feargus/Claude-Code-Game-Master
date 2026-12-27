"""What the people keep to themselves, and what ties them to each other (lib/cast.py): the agent
`secret-keeper` gives it to the whole cast (.claude/agents/secret-keeper.md), and the GM
doesn't get to read it."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

import cast
import facts as fact_file
from consequence_manager import ConsequenceManager
from entity_manager import is_dead
from json_ops import JsonOperations
from mind import mind
from npc_manager import NPCManager

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / ".claude" / "agents" / "secret-keeper.md"
HOOK = ROOT / ".claude" / "hooks" / "one-view-only.py"
DOV, YUSRA, MARTA = "Dov Achterberg", "Yusra Lind", "Marta Quill"

RAT = "Dov Achterberg keeps a tame rat in the end locker of the Deck Five shift hall."
CRUMBS = "Somebody leaves crumbs in the end locker of the Deck Five shift hall."
LOAN = "Yusra Lind pays off a loan that Marta Quill took out in her name."
CARDS = "Dov Achterberg and Yusra Lind play cards for dumplings every rest day."
KISS = "Dov Achterberg and Yusra Lind were in love for one winter."


def given(**ties) -> dict:
    return {"private": [
        {"who": "Dov", "fact": RAT, "at": "Deck Five Shift Hall",
         "noticed": [{"fact": CRUMBS, "holders": "street", "truth": "partial"}]},
        {"who": YUSRA, "fact": LOAN, "also": [MARTA],
         "noticed": [{"fact": "Yusra Lind counts her takings twice.", "holders": f"npc:{MARTA}"}]}],
        "ties": [{"between": [DOV, YUSRA], "fact": CARDS, "also": ["street"],
                  "regards": {DOV: "fond, competitive", YUSRA: "amused"}, **ties}]}


def provided(ops, *lacking) -> None:
    """Everyone but these has something of their own already."""
    facts = fact_file.load(ops)
    for n, name in enumerate(ops.load_json("npcs.json"), 9000):
        if name not in lacking:
            facts.append({"id": f"f{n}", "fact": f"{name} hums at night.", "holders": [f"npc:{name}"], "private": [],
                          "sealed": True, "game_time": "2189-06-14T18:40"})
    fact_file.save(ops, facts)


@pytest.fixture
def ops(tithonus):
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    provided(ops, DOV, YUSRA)
    return ops


def not_begun(ops) -> None:
    """The world is there, and its story hasn't begun."""
    overview = ops.load_json("campaign-overview.json")
    ops.save_json("campaign-overview.json", {k: v for k, v in overview.items() if k != "opened"})


def recorded(ops, text: str) -> dict:
    [fact] = [f for f in fact_file.load(ops) if f["fact"] == text]
    return fact


# ---------- who has nothing yet ----------

def test_the_dead_need_nothing(tithonus):
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    npcs = ops.load_json("npcs.json")
    assert set(cast.lacking(ops)) == {name for name, sheet in npcs.items() if not is_dead(sheet)}


def test_a_sketch_is_asked_for_once_it_comes_into_the_story(ops, tithonus):
    NPCManager(tithonus).create_npc("Ada Reik", "tram conductor", nowhere=True, aliases=["Ada"])
    assert set(cast.lacking(ops)) == {DOV, YUSRA}
    from note_manager import NoteManager
    NoteManager(tithonus).add_fact("Ada Reik sold Noor a ticket.", holders=["player"])
    assert "Ada Reik" in cast.lacking(ops)


def test_before_the_story_begins_everyone_on_record_is(ops, tithonus):
    NPCManager(tithonus).create_npc("Ada Reik", "tram conductor", nowhere=True, aliases=["Ada"])
    not_begun(ops)
    assert "Ada Reik" in cast.lacking(ops)
    assert cast.do_line(ops, "Before the first scene") == []                    # `begin` asks for the agent


def test_a_script_asks_until_it_is_done(ops, tithonus):
    from session_manager import SessionManager
    aim = ["bash", str(ROOT / "tools" / "gm-npc.sh"), "aim"]
    line = re.compile(r"\[DO\] .*ask the agent `secret-keeper`, \"Give the cast what is theirs\.\".*Dov Achterberg")
    assert line.search(SessionManager(tithonus).get_full_context())
    assert line.search(subprocess.run(aim, capture_output=True, text=True).stdout)
    cast.give(ops, given())
    assert "secret-keeper" not in SessionManager(tithonus).get_full_context()
    assert "secret-keeper" not in subprocess.run(aim, capture_output=True, text=True).stdout


# ---------- what the agent reads ----------

def test_the_agent_reads_what_is_sealed_too(ops, tithonus):
    from note_manager import NoteManager
    NoteManager(tithonus).add_fact("Dov Achterberg carries letters for the strike.", holders=["faction:tenured"], sealed=True)
    view = cast.view(ops)
    assert "Dov Achterberg carries letters" in view
    assert re.search(r"^Dov Achterberg \(lot: (harmless|weighs)\)$", view, re.MULTILINE)
    assert f"{MARTA} (lot" not in view


def test_what_concerns_only_the_others_it_reads_by_name(ops, tithonus):
    from note_manager import NoteManager
    NoteManager(tithonus).add_fact("Lucan Feyre dyes his temples.", holders=["npc:Deputy Commander Lucan Feyre"])
    assert "dyes his temples" not in cast.view(ops)
    assert "dyes his temples" in cast.view(ops, "Deputy Commander Lucan Feyre")


# ---------- what it hands in ----------

def test_what_they_keep_to_themselves_is_sealed_and_from_before_the_story(ops):
    assert cast.give(ops, given()) == ([DOV, YUSRA], 1)
    rat, crumbs = recorded(ops, RAT), recorded(ops, CRUMBS)
    opened = ops.load_json("campaign-overview.json")["opened"]
    assert rat["sealed"] and rat["holders"] == [f"npc:{DOV}"] and rat["private"] == []
    assert rat["at"] == "location:The Keel#Deck Five Shift Hall" and rat["game_time"] == opened
    assert crumbs["holders"] == ["street"] and "sealed" not in crumbs
    assert (crumbs["truth"], crumbs["version_of"]) == ("partial", rat["id"])
    assert recorded(ops, LOAN)["holders"] == [f"npc:{YUSRA}", f"npc:{MARTA}"]


@pytest.mark.parametrize("also, sealed", [(["street"], False), ([], True)])
def test_a_tie_is_sealed_if_only_the_two_know_of_it(ops, also, sealed):
    cast.give(ops, given(fact=KISS, also=also))
    tie = recorded(ops, KISS)
    assert tie["holders"] == [f"npc:{DOV}", f"npc:{YUSRA}", *also] and tie.get("sealed", False) == sealed


def test_how_they_regard_each_other_is_an_attitude(ops):
    from note_manager import current_attitudes
    cast.give(ops, given())
    held = current_attitudes(fact_file.load(ops))
    assert held[(f"npc:{DOV}", f"npc:{YUSRA}")]["fact"] == "fond, competitive"
    assert held[(f"npc:{YUSRA}", f"npc:{DOV}")]["fact"] == "amused"


def test_it_is_no_news(ops, tithonus):
    waits = ConsequenceManager(tithonus).add_consequence(
        "Somebody looks into the end locker.", "", trigger_type="on_learn", match=f"street learns about npc:{DOV}")
    cast.give(ops, given())
    [still] = [c for c in ops.load_json("consequences.json")["active"] if c["id"] == waits]
    assert "fired" not in still


def change(**fields) -> dict:
    spec = given()
    spec["private"][0].update(fields)
    return spec


@pytest.mark.parametrize("spec, says", [
    ({"private": given()["private"][:1], "ties": []}, f"Nothing yet for {YUSRA}"),
    (change(who="Nobody Here"), "private 1: No npc 'Nobody Here'"),
    (change(who=MARTA), "Marta Quill has something of their own already"),
    (change(at="The Moon"), "private 1, \"at\": No location 'The Moon'"),
    (change(noticed=[]), "say what somebody has noticed"),
    (change(noticed=[{"fact": CRUMBS, "holders": "player"}]), "the GM's to say"),
    (change(noticed=[{"fact": CRUMBS, "holders": "public"}]), "by somebody else, and not by everyone"),
    (change(noticed=[{"fact": CRUMBS, "holders": f"npc:{DOV}"}]), "by somebody else"),
    (change(also=["player"]), "the character finds out for themselves"),
    (given(between=[DOV, "Dov"]), "between two different people"),
    (given(regards={MARTA: "fond"}), "Marta Quill is not one of the two"),
    (given(regards={DOV: "He owes her a great deal."}), "one or more adjectives"),
    (given(regards=["fond"]), "\"regards\" is an object"),
    ({"secrets": []}, "two lists"),
])
def test_what_is_refused(ops, spec, says):
    before = len(fact_file.load(ops))
    with pytest.raises(ValueError, match=re.escape(says)):
        cast.give(ops, spec)
    assert len(fact_file.load(ops)) == before


# ---------- who reads it ----------

def test_their_actors_know_it(ops):
    cast.give(ops, given())
    dov, yusra, marta = (mind(ops, name) for name in (DOV, YUSRA, MARTA))
    assert f"What you keep to yourself:\n- {RAT}\n" in dov
    assert f"What you keep to yourself:\n- {LOAN} (Marta Quill knows it too)\n" in yusra
    assert f"{LOAN} (Yusra Lind keeps this quiet)" in marta
    assert RAT not in yusra + marta and CRUMBS in yusra            # talk in the streets


def test_two_who_share_a_secret_know_that_it_is_one(ops):
    cast.give(ops, given(fact=KISS, also=[]))
    assert f"- {KISS} (hardly anyone knows this)" in mind(ops, DOV)
    assert KISS not in mind(ops, MARTA)


def test_the_gm_doesnt(ops, tithonus):
    from tests.campaign_helpers import put_in_scene
    cast.give(ops, given(fact=KISS, also=[]))
    put_in_scene(ops.world_state_dir, DOV)
    rat = recorded(ops, RAT)["id"]
    out = {words: subprocess.run(["bash", str(ROOT / "tools" / words[0]), *words[1:]], capture_output=True, text=True).stdout
           for words in (("gm-scene.sh",), ("gm-session.sh", "context"), ("gm-npc.sh", "show", DOV),
                         ("gm-note.sh", "find", "--held-by", f"npc:{DOV}"))}
    for words, text in out.items():
        assert text and RAT not in text and KISS not in text, words
    assert re.search(rf"\[SEALED\] known to them, and to their actor: .*\b{rat}\b", out[("gm-scene.sh",)])


def test_whats_new_in_the_brief_is_what_happened_last(ops, tithonus):
    """What the agent writes after a session is no more recent than the story's beginning."""
    from session_manager import SessionManager
    cast.give(ops, given())
    latest = SessionManager(tithonus).get_full_context().partition("--- LATEST")[2]
    assert latest and CARDS not in latest and CRUMBS not in latest


# ---------- the agent's commands ----------

def test_the_commands(ops):
    def run(*words, given=None):
        done = subprocess.run(["bash", str(ROOT / "tools" / "gm-npc.sh"), *words], input=given,
                              capture_output=True, text=True)
        return done.returncode, done.stdout or done.stderr
    assert f"{DOV} (lot: " in run("cast")[1]
    assert run("cast", MARTA)[1].startswith(f"{MARTA}\n")
    assert run("secrets", given='{"private": [], "ties": []}')[0] == 1
    assert run("secrets", given=json.dumps(given()))[1] == "[SUCCESS] Recorded something of their own for 2, and 1 ties\n"
    assert "Nobody lacks anything" in run("cast")[1]


def test_the_agent_has_the_hook_and_not_the_gms_instructions():
    head = AGENT.read_text(encoding="utf-8").split("---")[1]
    assert "\ntools: Bash\n" in head and "\nomitClaudeMd: true\n" in head
    assert f'$CLAUDE_PROJECT_DIR/.claude/hooks/{HOOK.name}\\" secret-keeper"' in head


def test_the_agents_example_is_what_the_script_takes(tithonus):
    from location_manager import LocationManager
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    people = NPCManager(tithonus)
    LocationManager(tithonus).add_location("The Tram Depot", "below the Keel", "A shut depot.", exits=[("The Keel", "a ramp")])
    for name, role in (("Tomas Reik", "tram conductor"), ("Ada Reik", "Tomas Reik's niece"), ("Sister Agata", "nurse")):
        people.create_npc(name, role, nowhere=True, aliases=[name.split()[0]] if name != "Sister Agata" else ["Agata"])
    provided(ops, "Tomas Reik")
    text = AGENT.read_text(encoding="utf-8")
    example = json.loads(text[text.index("<<'EOF'\n") + 8:text.index("\nEOF")])
    not_begun(ops)
    assert cast.give(ops, example) == (["Tomas Reik"], 1)


def refused(command: str) -> bool:
    event = {"tool_name": "Bash", "tool_input": {"command": command}}
    done = subprocess.run([sys.executable, str(HOOK), "secret-keeper"], input=json.dumps(event),
                          capture_output=True, text=True)
    assert done.returncode in (0, 2)
    return done.returncode == 2


@pytest.mark.parametrize("command, no", [
    ("bash tools/gm-npc.sh cast", False),
    ('bash tools/gm-npc.sh cast "Mother Oduya"', False),
    ("bash tools/gm-npc.sh secrets <<'EOF'\n{\n}\nEOF", False),
    ("bash tools/gm-npc.sh secrets <<'EOF'\n{}\nEOF\nbash tools/gm-npc.sh list", True),
    ("bash tools/gm-npc.sh kill \"Mother Oduya\" --cause age", True),
    ('bash tools/gm-npc.sh cast "$(ls)"', True),
    ("bash tools/gm-session.sh context", True),
])
def test_it_runs_its_two_commands_and_nothing_else(command, no):
    assert refused(command) == no
