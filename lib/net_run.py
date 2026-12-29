"""A run: somebody is in a computer system (nets.py), as an icon that goes from node to node, looks into them and
works on them, while the ICE makes its rounds (net_ice.py). The commands are gm-net.sh, and --net in
gm-skill-contest.sh.

What the icon does is a roll like any other, and the script does the rest in the same step. It knows who resists:
the node, a lock, the ICE. The trace grows by the action's noise less the roll's quality, so that a good runner is
a quiet one, and at nets.FULL the runner is thrown out. Then a beat goes by, and the ICE moves. A beat is one
action, one link gone along, or one of waiting, and about a minute.

The run stands in the system's record as long as it lasts:

    "run": {"who": "player", "name": "Noor", "port": "Reception", "node": "Dr Hale", "noise": "Cameras", "beats": 6,
            "since": "2189-06-23T00:41", "ice": [...]}

`port`: the node they came in by; `noise`: where the icon last made one. Meanwhile the runner is Jacked in: a condition
that counts in all they do with their body, and not in what the icon does. What the runner sees is `picture`: the
player goes by it, and the header has it as long as the run lasts.
"""

import contextlib
import random
from collections import deque
from datetime import datetime
from typing import Any

import net_ice
import nets
from game_time import STORED_FORMAT, current_time, stored_time
from nets import NetError
from packages import text as package_text

PACKAGE, SKILL = "system-netrunning", "Netrunning"
AGAINST = {"hide": ["Awareness", "LOG", "ITU", "NRV"], "fight": [SKILL, "LOG", "NRV", "NRV"]}      # what the ICE rolls
PLUGGED = "Jacked in"
TORN, THROWN = 1, 2                       # wounds to the head: the plug torn out, thrown out by the system
MINUTES = 1                               # of a beat
NOTHING = "Nothing was rolled."


def noises() -> dict[str, int]:
    """What an icon can do, {action: its noise}: the table of a run in the package's skill, read from there."""
    found = {}
    for row in package_text(PACKAGE).splitlines():
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[0].startswith("`") and cells[3].isdigit():
            found[cells[0].strip("`")] = int(cells[3])
    return found


# ---------- who is in, and where ----------

def on(systems: dict[str, dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    """(name, the system somebody is in), or ("", {})."""
    return next(((name, net) for name, net in systems.items() if net.get("run")), ("", {}))


def _the_run(json_ops) -> tuple[dict[str, dict[str, Any]], str, dict[str, Any]]:
    systems = nets.load(json_ops)
    name, net = on(systems)
    if not net:
        raise NetError("Nobody is in a system. Through the port here: bash tools/gm-net.sh in")
    return systems, name, net


def jacked_in(json_ops) -> str:
    """The system the character is in themselves, or ''."""
    name, net = on(nets.load(json_ops))
    return name if net and net["run"]["who"] == "player" else ""


def _who(json_ops, raw: str) -> tuple[str, str]:
    """(id, name) of somebody with a sheet: "player", "npc:<name>", or "mob:<name>" for a daemon."""
    import sheet as sheet_mod
    from skill_contest import find_sheet
    from world_ids import WorldIds
    sheet = find_sheet(json_ops.world_state_dir, raw)
    cid = WorldIds(json_ops).resolve_as(raw, ("player", "npc"))[0]
    name = cid.partition(":")[2] or sheet_mod.name(sheet) or raw
    return cid or f"mob:{name}", name


def _see(net: dict[str, Any], names) -> None:
    net["seen"] = list(dict.fromkeys([*net.get("seen", []), *names]))


def _arrive(net: dict[str, Any], there: str) -> None:
    net["run"]["node"] = there
    _see(net, nets.around(net, there, 1))


# ---------- in, on and out ----------

def enter(json_ops, raw: str = "", whose: str = "", rng=random) -> list[str]:
    """Somebody plugs in: the character, or `whose`, at the port here or at that of the node `raw`."""
    systems = nets.load(json_ops)
    if on(systems)[0]:
        raise NetError(f"{on(systems)[1]['run']['name']} is in {on(systems)[0]} already: one run at a time (gm-net.sh out).")
    who, runner = _who(json_ops, whose or "player")
    name, port = _port(json_ops, systems, raw, away=who.startswith("npc:") and not _is_here(json_ops, runner))
    net = systems[name]
    net["trace"] = nets.trace_now(json_ops, net)
    net["run"] = {"who": who, "name": runner, "port": port["node"], "node": port["node"], "noise": port["node"], "beats": 0,
                  "since": stored_time(json_ops), "ice": net_ice.begins(net, port["node"], rng)}
    _arrive(net, port["node"])
    json_ops.save_json(nets.FILE, systems)
    if not who.startswith("mob:"):
        import conditions
        conditions.add(json_ops, conditions.made(PLUGGED, dis=["ANY"], until="they are out", note="half their mind is elsewhere, and a "
                                                 "cable ties them to the port"), None if who == "player" else runner)
    return [f"[SUCCESS] {runner} is in {name}, at {port['node']}, by way of {port['what']}", "",
            "The system, for you alone:", *nets.described(json_ops, name, net), "",
            "What the deck shows (gm-session.sh header puts it into the reply; ◉ the icon, ✓ read, ⊘ locked, ↔ linked to besides, "
            "◆ ICE and where it is going):", *picture(name, net), "", *net_ice.met(net),
            f"[DO] Each beat one thing: gm-skill-contest.sh --active \"{runner}\" {SKILL} <ATTR> <ATTR> <ATTR> --net "
            f"{'|'.join(noises())} [\"<node>\"], or gm-net.sh go \"<node>\", wait, out"]


def _is_here(json_ops, name: str) -> bool:
    from entity_manager import npcs_present
    overview = json_ops.load_json("campaign-overview.json") or {}
    where = (overview.get("player_position") or {}).get("current_location", "")
    return name in npcs_present(json_ops.load_json("npcs.json") or {}, where, overview.get("scene"))


def _port(json_ops, systems, raw: str, away: bool) -> tuple[str, dict[str, Any]]:
    """(system, port) that somebody plugs into: one within reach here, or any, for a runner who is elsewhere
    (`away`) and comes in by a relay; `raw`: the node it leads to, or the system, where there are several."""
    from world_ids import WorldIds
    here = WorldIds(json_ops).here()
    reach = [(name, port) for name, net in systems.items() for port in net["ports"]] if away else nets.ports_at(json_ops, here)
    wanted = " ".join(raw.split()).lower()
    fits = [(name, port) for name, port in reach if not wanted or wanted in (name.lower(), port["node"].lower())]
    known = [(name, port) for name, port in fits if not nets.hidden(port["what"])]
    known = [(name, port) for name, port in known if port["at"] == here] or known         # in this room, before one of the house
    if len(known) == 1:
        return known[0]
    if known:
        raise NetError("Which port? Name the node it leads to: " + "; ".join(f"{port['node']} ({port['what']}, {name})" for name, port in known) + ".")
    if fits:
        name, port = fits[0]
        raise NetError(f"The port here is hidden still ({port['what'].partition(':')[2].strip()}). Once it is found: bash tools/gm-net.sh "
                       f"connect \"{port['at']}\" \"{port['node']}\" \"<what it is>\"")
    there_are = "; ".join(dict.fromkeys(f"{port['at']} (into {name})" for name, net in systems.items() for port in net["ports"]))
    raise NetError(f"There is no port {f'to {raw} ' if raw else ''}within reach at {here or 'no place'}"
                   + (f". There are some at {there_are}." if there_are else
                      ": no system is laid out yet. First: the agent site-architect, or bash tools/gm-net.sh build."))


def go(json_ops, raw: str, rng=random) -> list[str]:
    """The icon goes to a node on its map, the shortest way over open links, a beat for each, and stops where
    something comes near."""
    systems, name, net = _the_run(json_ops)
    run, goal = net["run"], nets.node(net, raw)
    if here := net_ice.awake(net, run["node"]):
        raise NetError(f"The {here[0]['name']} is in the icon's node: it gets away from there only by hiding (--net hide \"<node>\") or "
                       f"fighting it.")
    if goal not in net["seen"]:
        raise NetError(f"{goal} isn't on the map yet: what leads there has to be found (a scan, something the icon reads).")
    among = nets.links(net)
    path = nets.way(among, run["node"], goal, only=net["seen"])
    if goal != run["node"] and not path:
        within = [at for at in net["seen"] if at == run["node"] or nets.way(among, run["node"], at, only=net["seen"])]
        locks = [f"{to} (from {at})" for at in within for to, how in among[at].items() if nets.lock(how)]
        raise NetError(f"No open way leads to {goal}" + (f"; locked: {', '.join(locks)}: --net break \"<node>\", from next to it" if locks else "") + ".")
    lines, passed = [], []
    while path and not lines:
        _arrive(net, path.pop(0))
        lines = net_ice.beat(net, rng)
        passed.append(run["node"])
    json_ops.save_json(nets.FILE, systems)
    by = f", by way of {', '.join(passed[:-1])}" if passed[:-1] else ""
    return [f"[STOPPED] The icon is at {run['node']}, on the way to {goal}{by}" if path else f"[SUCCESS] The icon is at {goal}{by}", *lines]


def wait(json_ops, rng=random) -> list[str]:
    systems, name, net = _the_run(json_ops)
    if here := net_ice.awake(net, net["run"]["node"]):
        raise NetError(f"The {here[0]['name']} is in the icon's node, and doesn't wait: --net hide, --net fight, or out.")
    lines = net_ice.beat(net, rng)
    json_ops.save_json(nets.FILE, systems)
    return [f"[SUCCESS] A beat goes by, the icon stays at {net['run']['node']}", *lines]


def leave(json_ops, torn: bool = False) -> list[str]:
    """The runner is out: they pull out, or the plug is torn out."""
    systems, name, net = _the_run(json_ops)
    held = [i for i in net_ice.awake(net, net["run"]["node"]) if i["holds"]]
    if held and not torn:
        raise NetError(f"The {held[0]['name']} holds the icon: shake it off (--net hide, --net fight), or tear the plug out, for a wound to "
                       f"the head: bash tools/gm-net.sh out --torn")
    runner = net["run"]["name"]
    lines = _end(json_ops, name, net, TORN if torn else 0)
    json_ops.save_json(nets.FILE, systems)
    return [f"[SUCCESS] {runner} is out of {name}", *lines]


def _end(json_ops, name: str, net: dict[str, Any], wounds: int) -> list[str]:
    """The run is over. Returns what is left to do about it."""
    import conditions
    run = net.pop("run")
    net["trace_at"] = stored_time(json_ops)
    if not run["who"].startswith("mob:"):
        with contextlib.suppress(conditions.ConditionError):                # the GM has taken it off already
            conditions.remove(json_ops, PLUGGED, None if run["who"] == "player" else run["name"])
    how = f"The system throws {run['name']} out" if wounds == THROWN else "The plug is torn out"
    hurt = wounds and not run["who"].startswith("mob:")
    return [*([f"[DO] {how}: bash tools/gm-body.sh hit head {wounds}{net_ice.of(run)}"] if hurt else []),
            *_time_gone(json_ops, run), *_left_behind(name, net["trace"])]


def _time_gone(json_ops, run: dict[str, Any]) -> list[str]:
    now = current_time(json_ops)
    if not now or not run["since"]:
        return []
    gone = int((now - datetime.strptime(run["since"], STORED_FORMAT)).total_seconds() // 60)
    left = run["beats"] * MINUTES - gone
    return [f"[DO] The time it took: bash tools/gm-time.sh advance {left}m"] if left > 0 else []


def _left_behind(name: str, trace: int) -> list[str]:
    """Who may come to know of it, by how far the trace got."""
    if trace < nets.FLICKERS:
        return []
    fades = f"The trace stands at {trace} %, and fades by {nets.FADES} an hour."
    fact = "a fact they hold: bash tools/gm-note.sh \"<what they know>\" --holders <who>"
    if trace < nets.PLAIN:
        return [f"[CHECK] {fades} Whoever goes through the logs of {name} finds that a stranger was in, and when. Does somebody? Then it is {fact}"]
    more = [" They know the port too, and are on their way to it."] * (trace >= nets.BLAZES) + [" They have the name of the deck."] * (trace >= nets.FULL)
    return [f"[DO] {fades} Whoever keeps {name} knows that somebody was in, and what they touched.{''.join(more)} That is {fact}. What they "
            f"do about it is theirs"]


# ---------- a roll in a system ----------

def prepare(json_ops, args) -> dict[str, Any] | None:
    """What a roll with --net means in the run that is on, checked and not yet done: {"action", "node": where the icon
    does it, "foe": the ICE it is against, or None}. Puts in who resists. None for any other roll."""
    name, net = on(nets.load(json_ops))
    if not net and not args.net:
        return None
    if not net:
        raise NetError(f"Nobody is in a system: bash tools/gm-net.sh in. A roll outside of one has no --net. {NOTHING}")
    runner = net["run"]["name"]
    ours = bool(args.active) and args.active[1].lower() == SKILL.lower() and _who(json_ops, args.active[0])[0] == net["run"]["who"]
    if not args.net:
        if ours:
            raise NetError(f"{runner} is in {name}: what does the icon do? --net {'|'.join(noises())}, with a node after it if it "
                           f"goes there first. {NOTHING}")
        return None
    if not ours:
        raise NetError(f"The run is {runner}'s, and what the icon does is {SKILL}: --active \"{runner}\" {SKILL} <ATTR> <ATTR> <ATTR>. {NOTHING}")
    if args.reactive or args.reactive_dc or args.part_of:
        raise NetError(f"With --net the script knows who resists: leave --reactive, --reactive-dc and --part-of out. {NOTHING}")
    act = _act(net, args.net)
    if act["foe"]:
        args.reactive = [net_ice.kind(net, act["foe"])["as"], *AGAINST[act["action"]]]
    else:
        args.reactive_dc = [str(act["dc"]), act["against"]]
    return act


def _act(net: dict[str, Any], words: list[str]) -> dict[str, Any]:
    """What the icon does, checked against where it is and what is there."""
    at, (action, *rest) = net["run"]["node"], words
    if action not in noises() or len(rest) > 1:
        raise NetError(f"--net takes what the icon does ({', '.join(noises())}), and a node if it goes there for it: --net read "
                       f"\"Cameras\". {NOTHING}")
    there, here = nets.node(net, rest[0]) if rest else at, net_ice.awake(net, at)
    if action == "break":
        return _to_break(net, there)
    if there != at:
        _next_door(net, there)
        if here and action != "hide":
            raise NetError(f"The {here[0]['name']} is in the icon's node: it gets to {there} only by --net hide \"{there}\". {NOTHING}")
        if action != "fight" and (waits := net_ice.awake(net, there)):
            raise NetError(f"The {waits[0]['name']} is at {there}. Whoever goes there meets it first: bash tools/gm-net.sh go \"{there}\", "
                           f"or --net fight \"{there}\". {NOTHING}")
    if action not in AGAINST:
        return {"action": action, "node": there, "foe": None, "dc": net["nodes"][there]["dc"], "against": there}
    if not (foes := net_ice.awake(net, there if action == "fight" else at)):
        raise NetError(f"No ICE is in the icon's node, {at}: there is nothing to {action}{' from' * (action == 'hide')}. {NOTHING}")
    return {"action": action, "node": there, "foe": foes[0]}


def _next_door(net: dict[str, Any], there: str) -> None:
    at = net["run"]["node"]
    how = nets.links(net)[at].get(there)
    if how is None:
        raise NetError(f"{there} isn't next door to {at}. First: bash tools/gm-net.sh go \"{there}\". {NOTHING}")
    if nets.lock(how):
        raise NetError(f"The link to {there} is locked. First: --net break \"{there}\". {NOTHING}")


def _to_break(net: dict[str, Any], there: str) -> dict[str, Any]:
    """The lock that is to be opened: on the link to the node named, or the only one here."""
    at = net["run"]["node"]
    locked = {to: nets.lock(how) for to, how in nets.links(net)[at].items() if nets.lock(how)}
    there = next(iter(locked)) if there == at and len(locked) == 1 else there
    if there not in locked:
        raise NetError(f"Which lock? --net break \"<node>\". Locked from {at}: {', '.join(locked) or 'nothing'}. {NOTHING}")
    return {"action": "break", "node": there, "foe": None, "dc": locked[there], "against": f"the lock before {there}"}


def after(json_ops, act: dict[str, Any], quality: int, rng=random) -> list[str]:
    """What the roll brings: for the icon and its map, the trace, the ICE. Returns the lines for the GM."""
    systems, name, net = _the_run(json_ops)
    run = net["run"]
    lines, bitten = _met_by_ice(net, act, quality) if act["foe"] else _done(net, act, quality)
    for ice, hard in bitten if not run["who"].startswith("mob:") else []:
        lines += net_ice.bites(json_ops, net, ice, hard, rng)
    lines += _louder(net, max(0, noises()[act["action"]] - quality) + net_ice.BITE * len(bitten))
    if bitten and run["who"].startswith("mob:"):
        lines += [f"[DO] The {bitten[0][0]['name']} eats the {run['name']}, and that is the end of it", *_end(json_ops, name, net, 0)]
    elif net["trace"] >= nets.FULL:
        lines += _end(json_ops, name, net, THROWN)
    else:
        lines += net_ice.beat(net, rng)
    json_ops.save_json(nets.FILE, systems)
    return lines


def _met_by_ice(net: dict[str, Any], act: dict[str, Any], quality: int) -> tuple[list[str], list[tuple[dict[str, Any], int]]]:
    """The icon hides from ICE, or fights it: (what comes of it, [(what bites, how hard)])."""
    foe = next(i for i in net["run"]["ice"] if i["name"] == act["foe"]["name"])
    if act["action"] == "fight":
        _arrive(net, act["node"])
    if quality < 0:
        return [], [(foe, -quality)]
    said = net_ice.shaken(net, foe, act["action"] == "hide", quality)
    _arrive(net, act["node"])
    return [said], []


def _done(net: dict[str, Any], act: dict[str, Any], quality: int) -> tuple[list[str], list[tuple[dict[str, Any], int]]]:
    """The icon does something in a node, or to a lock: (what comes of it, [(what bites, how hard)]). ICE that was
    there bites whoever cares for anything else."""
    run, bitten = net["run"], [(ice, 0) for ice in net_ice.awake(net, net["run"]["node"])]
    if act["action"] != "break":
        _arrive(net, act["node"])
    run["noise"] = run["node"]
    brings = {"scan": _scanned, "read": _looked, "break": _opened}.get(act["action"])
    return brings(net, act["node"], quality) if brings and quality >= 0 else [], bitten


def _opened(net: dict[str, Any], there: str, _quality: int) -> list[str]:
    nets.set_link(net, net["run"]["node"], there, "")
    _see(net, nets.around(net, net["run"]["node"], 1))
    return [f"[NOTE] The way to {there} is open"]


def _scanned(net: dict[str, Any], there: str, quality: int) -> list[str]:
    """The map grows by what lies two links away; a good scan shows a hidden link too."""
    found = [to for to, how in nets.links(net, every=True)[there].items() if nets.hidden(how)] if quality >= net_ice.GONE else []
    for to in found:
        nets.set_link(net, there, to, "")
    _see(net, nets.around(net, there, 2))
    return [f"[NOTE] A hidden link shows: from {there} to {to}" for to in found]


def _looked(net: dict[str, Any], there: str, quality: int) -> list[str]:
    net["read"] = list(dict.fromkeys([*net.get("read", []), there]))
    plain, _, secret = net["nodes"][there]["text"].partition(nets.SAY)
    if secret and quality >= net_ice.GONE:
        return [f"[DO] What {there} holds: {plain.strip()} Well hidden: {secret.strip()}"]
    return [f"[DO] What {there} holds: {plain.strip()}" + (" (What is hidden in it didn't show: that takes a better look)" if secret else "")]


def _louder(net: dict[str, Any], by: int) -> list[str]:
    """The trace grows. Returns how it stands, and what that brings."""
    before, after_ = net["trace"], min(nets.FULL, net["trace"] + by)
    net["trace"] = after_
    if after_ == before:
        return []
    brings = {nets.BLAZES: "the icon blazes: all the ICE is after it, twice as fast",
              nets.PLAIN: "the icon is in plain sight, and the ICE hunts it",
              nets.FLICKERS: "the icon flickers, and the ICE comes to look where it last made a noise"}
    new = next((f": {said}" for start, said in brings.items() if before < start <= after_ < nets.FULL), "")
    return [f"[NOTE] Trace {before} → {after_} %{new or ': the end' * (after_ >= nets.FULL)}",
            *(f"[DO] The house, at a trace of {alarm['at']}: {alarm['text']}" for alarm in net["alarms"] if before < alarm["at"] <= after_)]


# ---------- the map ----------

def picture(name: str, net: dict[str, Any]) -> list[str]:
    """What the runner's deck shows: the nodes they have seen, each under the one it was reached from.

        St Brannock Net, trace 31 %: flickering
        Reception ✓
        ├─ Cameras ↔ Doors
        └─ ◉ Dr Hale
           ├─ Doors ↔ Cameras  ◆ watchdog → Dr Hale
           └─ Records ⊘  ◆ gatekeeper
    """
    seen, root = net["seen"], net["run"]["port"]
    among = {a: {b: how for b, how in ends.items() if b in seen} for a, ends in nets.links(net).items()}
    above, order = {root: ""}, deque([root])
    while order:
        here = order.popleft()
        new = [there for there in among[here] if there not in above]
        above.update(dict.fromkeys(new, here))
        order.extend(there for there in new if not nets.lock(among[here][there]))
    lines = [f"{name}, trace {net['trace']} %: {nets.WORDS[nets.level(net['trace'])]}"]

    def draw(at: str, before: str, branch: str) -> None:
        besides = [there for there in among[at] if there in above and at != above[there] and there != above[at]]
        locked = bool(above[at]) and bool(nets.lock(among[at][above[at]]))
        lines.append(before + branch + _drawn(net, at, locked, besides))
        below = [there for there, on_ in above.items() if on_ == at]
        for there in below:
            draw(there, before + {"├─ ": "│  ", "└─ ": "   "}.get(branch, ""), "└─ " if there == below[-1] else "├─ ")

    draw(root, "", "")
    return lines


def _drawn(net: dict[str, Any], at: str, locked: bool, besides: list[str]) -> str:
    """A node on the map: whether the icon is there, what is known of it, its other links, and the ICE there."""
    marks = [at, *(["✓"] if at in net.get("read", []) else []), *(["⊘"] if locked else []), *([f"↔ {', '.join(besides)}"] if besides else [])]
    ice = [f"◆ {i['name']}{_does(net, i)}" for i in net["run"]["ice"] if i["at"] == at and not i["down"]]
    return "◉ " * (net["run"]["node"] == at) + "  ".join([" ".join(marks), *ice])


def _does(net: dict[str, Any], ice: dict[str, Any]) -> str:
    """What the map says of ICE: where it is going, or what keeps it."""
    if ice["holds"]:
        return ", holds the icon"
    if ice["still"]:
        return ", stunned"
    if ice in net_ice.awake(net, net["run"]["node"]):
        return ""
    there = net_ice.heading(net, ice)
    return f" → {there}" if there != ice["at"] and there in net["seen"] else ""


def for_the_reply(json_ops) -> list[str]:
    """The map, as the player gets it above the header while a run is on; [] else."""
    name, net = on(nets.load(json_ops))
    return ["```", *picture(name, net), "```"] if net else []


def for_the_brief(json_ops) -> list[str]:
    """The run that is on, for a session that begins in the middle of it."""
    name, net = on(nets.load(json_ops))
    if not net:
        return []
    return [f"--- A RUN IS ON (go on in the middle of it: {PACKAGE}) ---",
            f"{net['run']['name']} is in {name}. What the deck shows:", *(f"  {line}" for line in picture(name, net)), *net_ice.met(net),
            "The system, for you alone:", *nets.described(json_ops, name, net)]


# ---------- the command line ----------

def build_parser():
    from campaign_manager import active_files
    from cli_output import Parser
    parser = Parser(
        "gm-net.sh", "computer systems, and runs through them: the icon, the ICE, the trace.", manager=active_files,
        notes="What the icon does is a roll: gm-skill-contest.sh ... --net <what> [\"<node>\"]. How a run goes: the "
              f"{PACKAGE} skill.")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("build", run=_cmd_build, help="lay a system out: its nodes, links, ports, ICE and alarms, as JSON after the command", description=(
        "Lay a system out, all of it at once, or lay it out anew under the same name (its trace, and what was seen of it, "
        "stay). A JSON object, after the command. The places its ports are at come first."), notes=(
        "gm-net.sh build \"Till Net\" <<'EOF'\n"
        '{"text": "The bar\'s own system.",\n'
        ' "nodes": [{"name": "Till", "dc": 15, "text": "Tonight\'s takings."},\n'
        '           {"name": "Back Door", "dc": 20, "text": "The lock of the back door. HIDDEN: who has opened it at night."}],\n'
        ' "links": [["Till", "Back Door", "locked: 15"]],\n'
        ' "ports": [{"at": "The Lantern", "node": "Till", "what": "the till on the bar"}],\n'
        ' "ice": [{"as": "watchdog", "round": ["Back Door"]}],\n'
        ' "alarms": [{"at": 51, "text": "The till beeps, and the barkeep looks up."}]}\n'
        "EOF"))
    p.add_argument("system", help="what it is called, one to four words")
    p = sub.add_parser("connect", run=_cmd_connect, help="a link or a port that was found or made: a hidden one, a relay, a back door", description=(
        "Two nodes are linked, or a place has a port to a node: a hidden one that was found, a relay that joins two parts, a back "
        "door. One that is there already gets the new words."))
    p.add_argument("one", metavar="node or place", help="one end: a node, or for a port the place where one plugs in")
    p.add_argument("node", help="the other end")
    p.add_argument("how", nargs="?", default="", help="a port: what it is (\"the socket behind the freezers\"); a link: only if it isn't open "
                                                      "(\"locked: 20\")")
    p.add_argument("--of", dest="system", metavar="whose", help="the system, if that isn't clear")
    sub.add_parser("list", run=_cmd_list, help="every system there is")
    p = sub.add_parser("show", run=_cmd_show, help="a system in full, for you alone")
    p.add_argument("systems", nargs="+", metavar="system", help="which")
    p = sub.add_parser("in", run=_cmd_in, help="somebody plugs in: the run begins", description=(
        "Somebody plugs in, and is an icon at the node the port leads to: the character, or whoever --of names. It prints the "
        "system for you, and what the deck shows."))
    p.add_argument("node", nargs="?", default="", help="the node the port leads to, or the system, if there are several ports here")
    p.add_argument("--of", dest="whose", metavar="whose", default="", help="whose run it is, if not the character's: an NPC (one who "
                                                                         "isn't here comes in by a relay, at any port), or \"daemon\"")
    p = sub.add_parser("go", run=_cmd_go, help="the icon goes to a node, the shortest open way, and stops where something comes near")
    p.add_argument("node", help="where to, on the map")
    sub.add_parser("wait", run=_cmd_wait, help="a beat goes by, and the ICE moves on")
    p = sub.add_parser("out", run=_cmd_out, help="the run is over: what it took, and who may know of it")
    p.add_argument("--torn", action="store_true", help="the plug is torn out, by the runner or by somebody else, ICE or not: a wound to the head")
    return parser


def _cmd_build(ops, args) -> None:
    from cli_output import json_input
    name, net = nets.build(ops, args.system, json_input(None, "the system"))
    print(f"[SUCCESS] {nets.line(ops, name, net)}")


def _cmd_connect(ops, args) -> None:
    print("\n".join(nets.connect(ops, args.one, args.node, args.how, args.system or on(nets.load(ops))[0])))


def _cmd_list(ops, _args) -> None:
    print("\n".join(nets.line(ops, name, net) for name, net in nets.load(ops).items()) or "No system is laid out yet.")


def _cmd_show(ops, args) -> int:
    from cli_output import show_each
    systems = nets.load(ops)
    return show_each(args.systems, lambda raw: "\n".join(nets.described(ops, name := nets.find(systems, raw), systems[name])))


def _cmd_in(ops, args) -> None:
    print("\n".join(enter(ops, args.node, args.whose)))


def _cmd_go(ops, args) -> None:
    print("\n".join(go(ops, args.node)))


def _cmd_wait(ops, _args) -> None:
    print("\n".join(wait(ops)))


def _cmd_out(ops, args) -> None:
    print("\n".join(leave(ops, args.torn)))
