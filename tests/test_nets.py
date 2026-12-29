"""Computer systems and runs through them (lib/nets.py, net_run.py, net_ice.py): how one is laid out, what the
map shows, what the icon's rolls bring, and what the ICE does."""

import json
from pathlib import Path

import pytest

import conditions
import net_ice
import net_run
import nets
from brief import Brief
from cards import Cards
from json_ops import JsonOperations
from session_manager import SessionManager
from skill_contest import build_parser, run_contest
from tests.campaign_helpers import put_in_scene, refused
from tests.test_skill_contest import ScriptedDice
from time_manager import TimeManager
from travel import Trip

HERE, KEEL = "The Helix Wards#Tank Hall", "The Keel#Deck Five Shift Hall"
WARDS = {
    "text": "The wards' own system.",
    "nodes": [{"name": "Desk", "dc": 15, "text": "Who is on duty."},
              {"name": "Cameras", "dc": 15, "text": "Six eyes."},
              {"name": "Mail", "dc": 20, "text": "Rotas and a quarrel. HIDDEN: a buyer signs with a heron."},
              {"name": "Doors", "dc": 20, "text": "Every lock but one."},
              {"name": "Records", "dc": 25, "text": "Eleven names."},
              {"name": "Attic", "dc": 15, "text": "Dust."}],
    "links": [["Desk", "Cameras"], ["Desk", "Mail"], ["Cameras", "Doors"], ["Mail", "Doors"], ["Mail", "Records", "locked: 20"],
              ["Doors", "Attic", "hidden: a dead line"]],
    "ports": [{"at": HERE, "node": "Desk", "what": "the console by the tanks"},
              {"at": KEEL, "node": "Attic", "what": "hidden: a socket behind the lockers"}],
    "ice": [{"as": "Watchdog", "round": ["Cameras", "Doors", "Mail", "Desk"]}, {"as": "black ICE", "round": ["Records"]}],
    "alarms": [{"at": 51, "text": "The night nurse looks up."}]}


class Steady(ScriptedDice):
    """Dice as given; ICE that begins at the first node of its round and never tarries."""

    def randrange(self, _):
        return 0

    def random(self):
        return 0.9

    def choice(self, options):
        return options[0]


@pytest.fixture
def ops(tithonus):
    found = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    nets.build(found, "Ward Net", WARDS)
    return found


def _run(ops):
    return nets.load(ops)["Ward Net"]


def _in(ops, *words, **more):
    return net_run.enter(ops, *words, rng=Steady(), **more)


def _does(ops, quality, *net, who="player"):
    """What the icon does, with this quality."""
    args = build_parser().parse_args(["--active", who, "Netrunning", "LOG", "LOG", "ITU", "--net", *net])
    return net_run.after(ops, net_run.prepare(ops, args), quality, Steady())


def _ice(ops, name="watchdog"):
    return next(i for i in _run(ops)["run"]["ice"] if i["name"] == name)


def _put(ops, trace=None, node=None, seen=(), **watchdog):
    """Into the middle of a run."""
    systems = nets.load(ops)
    net = systems["Ward Net"]
    net["trace"] = net["trace"] if trace is None else trace
    net["run"]["node"] = net["run"]["noise"] = node or net["run"]["node"]
    net["seen"] = [*net["seen"], *(n for n in seen if n not in net["seen"])]
    net["run"]["ice"][0].update(watchdog)
    ops.save_json(nets.FILE, systems)


def _map(ops):
    return net_run.for_the_reply(ops)[1:-1]


# ---------- laying one out ----------

def test_a_system_is_on_record_and_the_places_of_its_ports_name_it(ops):
    net = _run(ops)
    assert net["ice"][0] == {"name": "watchdog", "as": "watchdog", "round": ["Cameras", "Doors", "Mail", "Desk"]}
    assert net["links"][4] == ["Mail", "Records", "locked: 20"] and net["ports"][1]["at"] == KEEL
    assert "  Port: the console by the tanks (into Ward Net, at Desk)" in Cards(ops).location_lines(HERE)
    assert "  Port: hidden: a socket behind the lockers (into Ward Net, at Attic)" in Cards(ops).location_lines(KEEL)
    assert "Mail, 20, linked to Desk, Doors, Records (locked: 20): Rotas" in "\n".join(nets.described(ops, "Ward Net", net))


def test_a_round_that_is_no_ring_goes_back_the_way_it_came_and_two_of_a_kind_get_numbers(ops):
    _, net = nets.build(ops, "Ward Net", {**WARDS, "ice": [{"as": "watchdog", "round": ["Desk", "Cameras", "Doors"]},
                                                           {"as": "watchdog", "round": ["Records"]}]})
    assert net["ice"][0]["round"] == ["Desk", "Cameras", "Doors", "Cameras"]
    assert [i["name"] for i in net["ice"]] == ["watchdog 1", "watchdog 2"]


@pytest.mark.parametrize("change, why", [
    ({"nodes": []}, "A system is one JSON object"),
    ({"walls": 3}, "'walls' is no part of a system"),
    ({"nodes": [*WARDS["nodes"], {"name": "Mail", "dc": 15, "text": "x"}, {"name": "Lift", "text": "x"}]},
     "two nodes are called Mail. Lift needs 'dc'"),
    ({"links": [["Desk", "Cellar"], ["Desk", "Desk"], ["Desk", "Mail", "locked"]]},
     'a link: No node "Cellar" here. Its nodes: Desk, Cameras, Mail, Doors, Records, Attic. Desk can\'t be linked to itself. a lock has'),
    ({"ports": [{"at": "The Moon", "node": "Desk", "what": "a socket"}]}, "The places come first (gm-location.sh add)"),
    ({"ports": []}, "a system has at least one port"),
    ({"ice": [{"as": "wolfhound", "round": ["Desk"]}]}, "Unknown name 'wolfhound'"),
    ({"ice": [{"as": "watchdog", "round": ["Desk", "Doors"]}]}, "goes along the links, and Desk has none to Doors"),
    ({"alarms": [{"at": 0, "text": "x"}]}, "an alarm says 'at' which trace"),
    ({"links": WARDS["links"][:4], "ports": WARDS["ports"][:1], "ice": []}, "no port leads to Records, over however many links. no port leads to Attic")])
def test_what_is_wrong_is_said_and_nothing_is_saved(ops, change, why):
    before = _run(ops)
    said = refused(nets.build, ops, "Ward Net", {**WARDS, **change})
    assert why in said and said.endswith("Nothing was saved.") and _run(ops) == before


def test_laid_out_anew_it_keeps_what_runs_have_left_but_not_while_somebody_is_in_it(ops):
    _in(ops)
    assert "Somebody is in Ward Net" in refused(nets.build, ops, "ward net", WARDS)
    _does(ops, 0, "read")
    net_run.leave(ops)
    _, net = nets.build(ops, "ward net", {**WARDS, "text": "Another."})
    assert (net["trace"], net["read"], net["seen"]) == (10, ["Desk"], ["Desk", "Cameras", "Mail"])


# ---------- in and out ----------

def test_one_goes_in_by_a_port_within_reach(ops):
    said = "\n".join(_in(ops))
    assert "[SUCCESS] Noor Halvorsen is in Ward Net, at Desk, by way of the console by the tanks" in said
    assert "Noor Halvorsen is in Ward Net already" in refused(_in, ops)
    assert conditions.held_by(ops)[-1]["name"] == "Jacked in"
    net_run.leave(ops)
    assert "Jacked in" not in [c["name"] for c in conditions.held_by(ops)]
    SessionManager(str(Path(ops.world_state_dir).parent.parent)).place_party(KEEL)
    assert "The port here is hidden still (a socket behind the lockers)" in refused(_in, ops)
    nets.connect(ops, KEEL, "Attic", "the socket behind the lockers")
    assert "at Attic" in _in(ops)[0]


def test_without_a_port_there_is_no_way_in(ops):
    SessionManager(str(Path(ops.world_state_dir).parent.parent)).place_party("The Keel")
    assert f"no port within reach at The Keel. There are some at {HERE} (into Ward Net); {KEEL}" in refused(_in, ops)


def test_a_runner_who_is_elsewhere_comes_in_by_any_port_and_who_is_here_by_this_one(ops):
    SessionManager(str(Path(ops.world_state_dir).parent.parent)).place_party("The Keel")
    solt = "Inspector Solt"                                     # with the character, wherever they go
    assert "no port within reach" in refused(_in, ops, whose=solt)
    away = next(n for n, s in (ops.load_json("npcs.json")).items() if n != solt and (s.get("stats") or {}).get("attributes"))
    assert f"{away} is in Ward Net, at Desk" in _in(ops, "Desk", away)[0]
    assert conditions.held_by(ops, away)[-1]["name"] == "Jacked in" and not net_run.jacked_in(ops)


def test_out_says_what_it_took_and_who_may_know_and_the_trace_fades(ops, tithonus):
    _in(ops)
    assert net_run.leave(ops) == ["[SUCCESS] Noor Halvorsen is out of Ward Net"]
    _in(ops)
    _does(ops, -20, "read")
    said = net_run.leave(ops)
    assert said[1] == "[DO] The time it took: bash tools/gm-time.sh advance 1m" and "finds that a stranger was in" in said[2]
    TimeManager(tithonus).advance(6 * 60, through_all=True)
    assert nets.trace_now(ops, _run(ops)) == 24
    _in(ops)
    assert _run(ops)["trace"] == 24


def test_nobody_walks_off_while_they_are_plugged_in(ops, tithonus):
    _in(ops)
    assert "plugged in here, and in Ward Net" in refused(Trip, tithonus, "The Keel")
    net_run.leave(ops)
    Trip(tithonus, "The Keel")


# ---------- the map ----------

def test_the_map_grows_with_what_the_icon_sees(ops):
    _in(ops)
    assert _map(ops) == ["Ward Net, trace 0 %: dim", "◉ Desk", "├─ Cameras  ◆ watchdog", "└─ Mail"]
    _does(ops, 0, "scan")
    assert _map(ops) == ["Ward Net, trace 5 %: dim", "◉ Desk", "├─ Cameras", "│  └─ Doors ↔ Mail  ◆ watchdog → Mail",
                         "└─ Mail ↔ Doors", "   └─ Records ⊘  ◆ black ICE"]          # no way past a lock, and nothing hidden
    _does(ops, 9, "read")
    assert "◉ Desk ✓" in _map(ops)


def test_a_good_scan_shows_a_hidden_link_next_to_it_and_a_relay_joins_what_was_apart(ops):
    _in(ops)
    _put(ops, node="Doors", seen=["Doors"], at="Desk", turn=3)
    assert not [line for line in _does(ops, 9, "scan") if "hidden" in line]
    _put(ops, at="Desk", turn=3)
    assert "[NOTE] A hidden link shows: from Doors to Attic" in _does(ops, 10, "scan") and "Attic" in "\n".join(_map(ops))
    assert nets.connect(ops, "Doors", "Records", "a relay") == ["[SUCCESS] Ward Net: Doors and Records are linked: a relay"]
    assert _run(ops)["links"][-1] == ["Doors", "Records", "a relay"] and "Records" in _run(ops)["seen"]


def test_the_header_and_the_brief_have_it_as_long_as_the_run_lasts(ops, tithonus):
    assert net_run.for_the_reply(ops) == []
    _in(ops)
    assert net_run.for_the_reply(ops)[0] == net_run.for_the_reply(ops)[-1] == "```"
    brief = Brief(SessionManager(tithonus)).text()
    assert "--- A RUN IS ON" in brief and "  ◉ Desk" in brief and "a buyer signs with a heron" in brief
    net_run.leave(ops)
    assert "A RUN IS ON" not in Brief(SessionManager(tithonus)).text()


# ---------- what the icon does ----------

def test_what_an_icon_can_do_is_read_from_the_table():
    assert net_run.noises() == {"scan": 5, "read": 10, "break": 15, "edit": 20, "control": 20, "reprogram": 30, "hide": 0, "fight": 0}


def test_the_node_resists_and_the_trace_grows_by_the_noise_less_the_quality(ops):
    _in(ops)
    roll = ("--active", "Noor", "Netrunning", "LOG", "LOG", "ITU", "--net", "read")
    sheet = ops.load_json("character.json")
    skill = sheet["stats"]["skills"]["Netrunning"]
    result = run_contest(build_parser().parse_args(list(roll)), Steady(5, 5, 5))
    assert result["quality"] == 15 + skill - 15 and "Jacked in" not in str(result["lines"])     # Jacked in doesn't count in it
    assert result["lines"][0] == "[DO] What Desk holds: Who is on duty." and _run(ops)["trace"] == 10 - skill
    look = run_contest(build_parser().parse_args(["--active", "Noor", "Awareness", "DFT", "AGI", "ITU", "--reactive-dc", "15", "steps"]),
                       Steady(*[5] * 4))
    assert "Jacked in (disadvantage on ITU" in look["lines"][0]
    assert "net: \"read\"" in (Path(ops.world_state_dir) / "skill-contest.log").read_text(encoding="utf-8")


def test_a_look_shows_what_is_hidden_only_when_it_is_a_good_one(ops):
    _in(ops)
    _put(ops, at="Doors", turn=1)
    plain = _does(ops, 9, "read", "mail")[0]
    assert plain == "[DO] What Mail holds: Rotas and a quarrel. (What is hidden in it didn't show: that takes a better look)"
    _put(ops, at="Cameras", turn=0)
    assert _does(ops, 10, "read")[0].endswith("Rotas and a quarrel. Well hidden: a buyer signs with a heron.")


def test_a_lock_is_broken_from_next_door(ops):
    _in(ops)
    assert "Which lock?" in refused(_does, ops, 5, "break")
    _put(ops, node="Mail", seen=["Records"], at="Desk", turn=3)
    assert "The link to Records is locked" in refused(_does, ops, 5, "read", "Records")
    assert "No open way leads to Records; locked: Records (from Mail)" in refused(net_run.go, ops, "Records", Steady())
    args = build_parser().parse_args(["--active", "player", "Netrunning", "LOG", "LOG", "ITU", "--net", "break"])
    net_run.prepare(ops, args)
    assert args.reactive_dc == ["20", "the lock before Records"]
    _does(ops, -1, "break")
    assert nets.lock(nets.links(_run(ops))["Mail"]["Records"]) == 20
    _put(ops, at="Desk", turn=3)
    assert _does(ops, 0, "break")[0] == "[NOTE] The way to Records is open" and _run(ops)["run"]["node"] == "Mail"


@pytest.mark.parametrize("words, why", [
    (["--net", "dance"], "--net takes what the icon does (scan, read, break,"),
    (["--net", "read", "Doors"], "Doors isn't next door to Desk. First: bash tools/gm-net.sh go"),
    (["--net", "read", "Cameras"], "The watchdog is at Cameras. Whoever goes there meets it first"),
    (["--net", "hide"], "No ICE is in the icon's node, Desk: there is nothing to hide from"),
    (["--net", "scan", "--reactive-dc", "15", "x"], "With --net the script knows who resists"),
    (["--reactive-dc", "15", "a safe"], "Noor Halvorsen is in Ward Net: what does the icon do?"),
    ([], "what does the icon do?")])
def test_what_cant_be_rolled_there(ops, words, why):
    _in(ops)
    said = refused(run_contest, build_parser().parse_args(["--active", "player", "Netrunning", "LOG", "LOG", "ITU", *words]))
    assert why in said and said.endswith("Nothing was rolled.")


def test_a_roll_elsewhere_has_no_net_and_needs_somebody_who_resists(ops):
    roll = ["--active", "player", "Netrunning", "LOG", "LOG", "ITU"]
    assert "Nobody is in a system" in refused(run_contest, build_parser().parse_args([*roll, "--net", "read"]))
    assert "Who or what resists?" in refused(run_contest, build_parser().parse_args(roll))
    _in(ops)
    solt = ["--active", "Solt", "Netrunning", "LOG", "LOG", "ITU", "--net", "read"]
    assert "The run is Noor Halvorsen's" in refused(run_contest, build_parser().parse_args(solt))


# ---------- the ICE ----------

def test_it_goes_its_round_and_now_and_then_stays(ops):
    _in(ops)
    net = _run(ops)
    net["run"]["node"] = "Records"                              # out of its way
    dog = net["run"]["ice"][0]
    seen = [net_ice.beat(net, Steady()) and dog["at"] for _ in range(5)]
    assert seen == ["Doors", "Mail", "Desk", "Cameras", "Doors"]

    class Slow(Steady):
        def random(self):
            return 0.1
    net_ice.beat(net, Slow())
    assert dog["at"] == "Doors"


@pytest.mark.parametrize("trace, goes, guard", [
    (25, "Desk", "Records"),                                   # on its round
    (26, "Doors", "Records"),                                  # to where the icon last made a noise
    (51, "Attic", "Records"),                                  # after the icon
    (76, "Attic", "Doors")])                                   # two nodes a beat, and what stood guard comes too
def test_the_trace_says_where_it_goes(ops, trace, goes, guard):
    _in(ops)
    net = _run(ops)
    net["links"].append(["Mail", "Attic", ""])
    net["trace"] = trace
    net["run"].update(node="Attic", noise="Doors")
    dog, black = net["run"]["ice"]
    dog.update(at="Mail", turn=2)
    if trace == 76:
        net["links"].pop()                                      # now it is two links from Mail, and three from Records
    net_ice.beat(net, Steady())
    assert (dog["at"], black["at"]) == (goes, guard)


def test_going_stops_where_something_comes_near(ops):
    _in(ops)
    _put(ops, seen=["Doors"], at="Mail", turn=2)
    said = net_run.go(ops, "Doors", Steady())
    assert said[0] == "[STOPPED] The icon is at Cameras, on the way to Doors" and "next door now, at Desk" in said[1]
    assert net_run.go(ops, "Doors", Steady())[0] == net_run.go(ops, "Doors", Steady())[0] == "[SUCCESS] The icon is at Doors"
    assert "Records isn't on the map yet" in refused(net_run.go, ops, "Records", Steady())
    _put(ops, at="Desk", turn=3)
    assert net_run.wait(ops, Steady())[0] == "[SUCCESS] A beat goes by, the icon stays at Doors"


def test_ice_in_its_node_is_a_moment_to_choose_and_bites_whoever_cares_for_anything_else(ops):
    _in(ops)
    _put(ops, at="Desk")
    said = _does(ops, 12, "read")
    assert said[0].startswith("[DO] What Desk holds") and said[1] == "[DO] The watchdog bites, and holds the icon"
    assert _run(ops)["trace"] == 20 and conditions.held_by(ops)[-1]["dis"] == ["AGI"]
    assert "holds the icon at Desk" in said[-1]
    assert "The watchdog is in the icon's node" in refused(net_run.go, ops, "Mail", Steady())
    assert "holds the icon: shake it off" in refused(net_run.leave, ops)
    torn = net_run.leave(ops, torn=True)
    assert torn[1] == "[DO] The plug is torn out: bash tools/gm-body.sh hit head 1"


def test_who_hides_is_looked_past_and_can_slip_off(ops):
    _in(ops)
    _put(ops, at="Desk", turn=3, holds=True)
    args = build_parser().parse_args(["--active", "player", "Netrunning", "LOG", "ITU", "NRV", "--net", "hide", "Mail"])
    act = net_run.prepare(ops, args)
    assert args.reactive == ["watchdog", "Awareness", "LOG", "ITU", "NRV"]
    said = net_run.after(ops, act, 0, Steady())
    assert said == ["[NOTE] The watchdog looks past the icon for a few beats"] and _run(ops)["run"]["node"] == "Mail"
    assert (_ice(ops)["holds"], _ice(ops)["lost"], _ice(ops)["at"]) == (False, 2, "Cameras")


def test_what_is_fought_off_lies_still_or_is_gone(ops):
    _in(ops)
    _put(ops, at="Desk")
    assert _does(ops, 9, "fight")[0] == "[NOTE] The watchdog is fought off, and stunned: one beat to use"
    assert not [line for line in _does(ops, 10, "read") if "bites" in line]                       # that beat
    assert _does(ops, 10, "fight")[0] == "[NOTE] The watchdog is gone, for this run"
    assert "nothing to fight" in refused(_does, ops, 5, "fight")


def test_a_failure_against_black_ice_wounds_the_head(ops):
    _in(ops)
    _put(ops, node="Records", trace=30)
    lines = _does(ops, -12, "fight")
    assert lines[0] == "[DO] The black ICE bites, and holds the icon. It goes for the brain: bash tools/gm-body.sh hit head 2"
    assert "[NOTE] Trace 30 → 62 %: the icon is in plain sight, and the ICE hunts it" in lines
    assert "[DO] The house, at a trace of 51: The night nurse looks up." in lines


def test_at_a_full_trace_the_system_throws_them_out(ops):
    _in(ops)
    _put(ops, trace=85)
    said = _does(ops, -10, "read")
    assert "[NOTE] Trace 85 → 100 %: the end" in said
    assert "[DO] The system throws Noor Halvorsen out: bash tools/gm-body.sh hit head 2" in said
    assert "They have the name of the deck." in said[-1] and not _run(ops).get("run")


def test_a_daemon_does_one_thing_and_doesnt_survive_a_bite(ops):
    assert _in(ops, whose="daemon")[0].startswith("[SUCCESS] daemon is in Ward Net")
    assert not net_run.jacked_in(ops) and "Jacked in" not in [c["name"] for c in conditions.held_by(ops)]
    _put(ops, at="Desk")
    said = _does(ops, -3, "hide", who="daemon")
    assert any("eats the daemon" in line for line in said) and not _run(ops).get("run")


def test_somebody_elses_run_says_whose_head_it_is(ops):
    put_in_scene(ops.world_state_dir, "Inspector Solt")
    _in(ops, whose="Inspector Solt")
    _put(ops, trace=99)
    assert "[DO] The system throws Inspector Maren Solt out: bash tools/gm-body.sh hit head 2 --of \"Inspector Maren Solt\"" in \
        _does(ops, 0, "read", who="Solt")
    assert json.loads((Path(ops.world_state_dir) / "nets.json").read_text(encoding="utf-8"))["Ward Net"]["trace"] == 100
