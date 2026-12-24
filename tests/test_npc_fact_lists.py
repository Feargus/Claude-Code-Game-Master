"""What a present NPC knows, and what is known about them, in the brief.

Under each present NPC: "they know" lists facts with them among the holders;
"about them, they don't know" lists facts about them they don't hold, `about`
being what the name check found when the fact was recorded. Being named in a
fact is never knowing it.

These tests mutate only the hermetic `tithonus` copy: they add a present NPC
(in the current scene) plus facts, then read get_full_context().
"""

import json
from pathlib import Path

from lib.session_manager import SessionManager
from tests.campaign_helpers import no_facts, put_in_scene
from tests.sheets import npc


def _load(world, name):
    return json.loads((Path(world) / "campaigns" / "tithonus" / name).read_text())


def _save(world, name, data):
    (Path(world) / "campaigns" / "tithonus" / name).write_text(
        json.dumps(data, indent=2))


def _current_location(world):
    overview = _load(world, "campaign-overview.json")
    return overview.get("player_position", {}).get("current_location")


def _add_npc(world, name, location):
    """Someone new, in a campaign without facts of its own yet."""
    no_facts(Path(world) / "campaigns" / "tithonus")
    npcs = _load(world, "npcs.json")
    npcs[name] = npc(name, places=[location])
    _save(world, "npcs.json", npcs)
    if location == _current_location(world):
        put_in_scene(Path(world) / "campaigns" / "tithonus", name)


def _add_facts(world, texts, **fields):
    """Facts as stored, with the fields given (holders, about)."""
    facts = _load(world, "facts.json")
    for t in texts:
        facts.append({"fact": t, "timestamp": "2026-08-15T00:00:00Z", **fields})
    _save(world, "facts.json", facts)


def _record(world, texts):
    """Facts recorded as gm-note.sh does, known to the player only: the names in
    the text are what they are about. Returns their ids."""
    from lib.note_manager import NoteManager
    ids = [NoteManager(world).add_fact(t, holders=["player"], nowhere=True) for t in texts]
    assert all(ids)
    return ids


ABOUT = "about them, they don't know: "


def _about_them(block, fid):
    """The fact listed under them as about them, in full or named as shown above."""
    return f"{ABOUT}{fid} " in block or f"{ABOUT}also {fid} (above)" in block


def _npc_block(ctx, npc_name):
    """Lines belonging to one present-NPC entry (header -> next header/blank)."""
    lines = ctx.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith(f"{npc_name}:") or ln.startswith(f"{npc_name} ("):
            start = i
            break
    assert start is not None, f"{npc_name} not rendered as a present NPC"
    block = []
    for ln in lines[start + 1:]:
        if ln and not ln.startswith("  "):  # next NPC header or new section
            break
        block.append(ln)
    return "\n".join(block)


def test_fact_naming_present_npc_surfaces_under_that_npc(tithonus):
    loc = _current_location(tithonus)
    fact = "Griselda's eyes flicked to the back door — she knows more than she lets on."
    _add_npc(tithonus, "Griselda", loc)
    fid, = _record(tithonus, [fact])

    ctx = SessionManager(tithonus).get_full_context()
    block = _npc_block(ctx, "Griselda")
    assert _about_them(block, fid), "a fact naming the NPC is about them, not known by them"


# ---------- facts with holders ----------

def test_they_know_what_they_hold(tithonus):
    _add_npc(tithonus, "Griselda", _current_location(tithonus))
    _add_facts(tithonus, ["The vault code is 0451."],
               holders=["player", "npc:Griselda"])
    _add_facts(tithonus, ["Griselda hid the key under the altar."],
               holders=["npc:Griselda"])
    block = _npc_block(SessionManager(tithonus).get_full_context(), "Griselda")
    # what she knows and the player doesn't is listed; what they share is counted
    assert "knows, and Noor Halvorsen doesn't: Griselda hid the key under the altar." in block
    assert "0451" not in block and "+ 1 fact they share with Noor Halvorsen" in block


def test_about_them_but_not_known_to_them(tithonus):
    _add_npc(tithonus, "Griselda", _current_location(tithonus))
    _add_facts(tithonus, ["Griselda's brother sold her out."],
               about=["npc:Griselda"], holders=["player"])
    block = _npc_block(SessionManager(tithonus).get_full_context(), "Griselda")
    assert "about them, they don't know: Griselda's brother sold her out." in block
    assert "knows, and Noor Halvorsen doesn't: Griselda's brother" not in block


def test_a_public_fact_about_them_is_one_they_know(tithonus):
    """Public is known to everyone, them too: shared, not "they don't know"."""
    _add_npc(tithonus, "Griselda", _current_location(tithonus))
    _add_facts(tithonus, ["Griselda was fined by the Syndicate."],
               about=["npc:Griselda"], holders=["public"])
    block = _npc_block(SessionManager(tithonus).get_full_context(), "Griselda")
    assert "they don't know: Griselda was fined" not in block
    assert "fact they share with Noor Halvorsen" in block or "facts they share with Noor Halvorsen" in block


def test_a_long_list_is_capped_and_disclosed(tithonus):
    _add_npc(tithonus, "Griselda", _current_location(tithonus))
    _add_facts(tithonus, [f"Secret number {i}." for i in range(5)],
               holders=["npc:Griselda"])
    sm = SessionManager(tithonus)
    block = _npc_block(sm.get_full_context(), "Griselda")
    assert block.count("knows, and Noor Halvorsen doesn't:") == 3 and "+2 more (gm-note.sh find" in block
