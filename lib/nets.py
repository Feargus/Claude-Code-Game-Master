"""Computer systems, for a world that plays with system-netrunning: maps of nodes with links between
them, ports where one plugs in, and ICE that guards them. One is laid out in a single call (gm-net.sh
build; the format, and what makes a good one: systems.md of the package). A run through it: net_run.py.

nets.json, by name:

    {"St Brannock Net": {
        "text": "The clinic's own system ...",
        "nodes": {"Reception": {"dc": 15, "text": "Who waits ... HIDDEN: ..."}, ...},
        "links": [["Reception", "Cameras", ""], ["Dr Hale", "Records", "locked: 20"], ["Records", "Attic", "hidden: ..."]],
        "ports": [{"at": "St Brannock's Clinic", "node": "Reception", "what": "the terminal at the front desk"}],
        "ice": [{"name": "watchdog", "as": "watchdog", "round": ["Cameras", "Doors", "Dr Hale", "Reception"]}],
        "alarms": [{"at": 51, "text": "The front desk asks ..."}],
        "trace": 31, "trace_at": "2189-06-23T00:41",           what the last run left
        "seen": ["Reception", ...], "read": ["Reception"],     what is on the runner's map
        "run": {...}}}                                          while somebody is in it

A system is no place that one goes to, so it isn't among the places (locations.json): the card of a place
names the ports there. ICE goes everywhere. An icon goes along links that are open: not past a lock before
it is broken, nor along a hidden link before it is found.
"""

import re
from collections import deque
from datetime import datetime
from typing import Any

import sites
from game_time import STORED_FORMAT, current_time
from validators import SHORT, refused, short_name

FILE = "nets.json"
FIELDS = ("text", "nodes", "links", "ports", "ice", "alarms")
DIFFICULTY = (5, 45)
FADES = 1                       # how much of a trace is gone after each hour outside
SAY = "HIDDEN:"                 # in a node's text, before what only a good look shows

# How plainly the system sees an icon, from which trace on.
DIM, FLICKERS, PLAIN, BLAZES, FULL = 0, 26, 51, 76, 100
WORDS = {BLAZES: "blazing", PLAIN: "in plain sight", FLICKERS: "flickering", DIM: "dim"}


class NetError(ValueError):
    """What can't be done with a system. The message says how to put it right."""


def load(json_ops) -> dict[str, dict[str, Any]]:
    return json_ops.load_json(FILE) or {}


def find(nets: dict[str, dict[str, Any]], raw: str) -> str:
    """The name of the system `raw` means."""
    wanted = " ".join(str(raw or "").split()).lower()
    if name := next((n for n in nets if n.lower() == wanted), ""):
        return name
    raise NetError(f"No system \"{raw}\"" + (f". On record: {', '.join(nets)}." if nets else
                                             ": none is laid out yet (gm-net.sh build)."))


def node(net: dict[str, Any], raw: str) -> str:
    """The name of the node `raw` means."""
    wanted = " ".join(str(raw or "").split()).lower()
    if name := next((n for n in net["nodes"] if n.lower() == wanted), ""):
        return name
    raise NetError(f"No node \"{raw}\" here. Its nodes: {', '.join(net['nodes'])}.")


def level(trace: int) -> int:
    """From which trace on the icon is as bright as it is now: DIM, FLICKERS, PLAIN or BLAZES."""
    return next(start for start in WORDS if trace >= start)


def trace_now(json_ops, net: dict[str, Any]) -> int:
    """What is left of the trace of the last run: it fades with the hours."""
    left, now = int(net.get("trace", 0)), current_time(json_ops)
    if not left or not now or not net.get("trace_at"):
        return left
    hours = (now - datetime.strptime(net["trace_at"], STORED_FORMAT)).total_seconds() // 3600
    return max(0, left - int(max(0, hours)) * FADES)


# ---------- the links ----------

def hidden(how: str) -> bool:
    return how.lower().startswith("hidden")


def lock(how: str) -> int:
    """The difficulty of a link's lock, 0 if it has none."""
    found = re.match(r"locked\D*(\d+)", how, flags=re.IGNORECASE)
    return int(found[1]) if found else 0


def links(net: dict[str, Any], every: bool = False) -> dict[str, dict[str, str]]:
    """{node: {node next to it: how}}: the links that are known, locked ones too; with `every`, the hidden too."""
    found: dict[str, dict[str, str]] = {name: {} for name in net["nodes"]}
    for a, b, how in net["links"]:
        if every or not hidden(how):
            found[a][b] = found[b][a] = how
    return found


def way(among: dict[str, dict[str, str]], start: str, goal: str, only=None) -> list[str]:
    """The nodes of the shortest way from one node to another, without the first; [] if there is none.
    `only`: a way takes no other nodes than these, and passes no lock."""
    came: dict[str, str] = {start: ""}
    todo = deque([start])
    while todo and goal not in came:
        here = todo.popleft()
        for there, how in among[here].items():
            if there not in came and (only is None or there in only and not lock(how)):
                came[there] = here
                todo.append(there)
    path, at = [], goal if goal in came else start
    while at != start:
        path.append(at)
        at = came[at]
    return path[::-1]


def around(net: dict[str, Any], start: str, far: int) -> list[str]:
    """What one sees from a node, up to `far` links away: no lock and nothing hidden is seen through, but
    the node behind a lock is."""
    among, seen, edge = links(net), [start], [start]
    for _ in range(far):
        edge = [there for here in edge for there in among[here] if there not in seen]
        seen += dict.fromkeys(edge)
        edge = [there for there in edge if any(there in among[here] and not lock(among[here][there]) for here in seen)]
    return seen


def set_link(net: dict[str, Any], a: str, b: str, how: str) -> str | None:
    """The link between two nodes is `how` from now on. Returns what it was, None if there was none."""
    for link in net["links"]:
        if {link[0], link[1]} == {a, b}:
            was, link[2] = link[2], how
            return was
    net["links"].append([a, b, how])
    return None


# ---------- laying one out ----------

def build(json_ops, raw_name: str, spec: Any) -> tuple[str, dict[str, Any]]:
    """Lay a system out, or lay it out anew: its trace and what was seen of it stay. Returns (its name, the system).
    Raises an error with everything that is wrong, and then nothing is saved."""
    if not (name := short_name(raw_name)):
        raise NetError(f"A system's name is {SHORT} (\"St Brannock Net\"). Got '{raw_name}'.")
    nets = load(json_ops)
    name = next((n for n in nets if n.lower() == name.lower()), name)
    before = nets.get(name) or {}
    if before.get("run"):
        raise NetError(f"Somebody is in {name}: it can't be laid out anew before they are out (gm-net.sh out). A link or "
                       f"a port that they find: gm-net.sh connect.")
    net = _checked(json_ops, spec)
    net |= {k: before[k] for k in ("trace", "trace_at") if k in before}
    net |= {k: kept for k in ("seen", "read") if (kept := [n for n in before.get(k) or [] if n in net["nodes"]])}
    nets[name] = net
    json_ops.save_json(FILE, nets)
    return name, net


def _checked(json_ops, spec: Any) -> dict[str, Any]:
    if not isinstance(spec, dict) or not isinstance(spec.get("nodes"), list) or not spec["nodes"]:
        raise NetError('A system is one JSON object: {"text": "...", "nodes": [{"name": ..., "dc": 15, "text": ...}], "links": '
                       '[["<node>", "<node>", "locked: 20"]], "ports": [{"at": "<place>", "node": ..., "what": ...}], "ice": '
                       '[{"as": "watchdog", "round": ["<node>", ...]}], "alarms": [{"at": 51, "text": ...}]}. Nothing was saved.')
    problems = [f"'{field}' is no part of a system: it has {', '.join(FIELDS)}" for field in spec if field not in FIELDS]
    if not _said(spec.get("text")):
        problems.append("'text' says in a sentence what system it is")
    net = {"text": _said(spec.get("text")), "nodes": _nodes(spec["nodes"], problems)}
    net["links"] = [link for raw in _list(spec, "links", problems) if (link := _link(net, raw, problems))]
    net["ports"] = [port for raw in _list(spec, "ports", problems) if (port := _port(json_ops, net, raw, problems))]
    net["ice"] = _numbered([ice for raw in _list(spec, "ice", problems) if (ice := _ice(json_ops, net, raw, problems))])
    net["alarms"] = [alarm for raw in _list(spec, "alarms", problems) if (alarm := _alarm(raw, problems))]
    if not problems:
        problems = _cut_off(net)
    if problems:
        raise refused(problems, "Nothing was saved.")
    return net


def connect(json_ops, one: str, other: str, how: str = "", system: str = "") -> list[str]:
    """Two nodes are linked, or a place has a port to a node, from now on: one that was found, or made by a relay
    or a back door. One that is there gets the new words. `system`: '' for the only one with such a node."""
    systems, how = load(json_ops), " ".join(how.split())
    having = [n for n, net in systems.items() if any(there.lower() == other.strip().lower() for there in net["nodes"])]
    if not system and len(having) > 1:
        raise NetError(f"Several systems have a node {other}: --of \"<{'|'.join(having)}>\".")
    name = find(systems, system or (having or [other])[0])
    net = systems[name]
    b = node(net, other)
    if a := next((n for n in net["nodes"] if n.lower() == one.strip().lower()), ""):
        if a == b or unclear(how):
            raise NetError(unclear(how) or f"{a} can't be linked to itself.")
        was = set_link(net, a, b, how)
        said = f"{a} and {b} are linked" + (f": {how}" if how else "") + (f" (was: {was})" if was else "")
    else:
        at = place(json_ops, one)
        if not how:
            raise NetError(f"What is the port at {at}? Say it in a few words: gm-net.sh connect \"{one}\" \"{b}\" \"the socket behind the bar\".")
        old = next((port for port in net["ports"] if port["at"] == at and port["node"] == b), None)
        if old:
            old["what"] = how
        else:
            net["ports"].append({"at": at, "node": b, "what": how})
        said = f"{at} has a port to {b}: {how}"
    if net.get("run"):
        net["seen"] = list(dict.fromkeys([*net["seen"], *around(net, net["run"]["node"], 1)]))
    json_ops.save_json(FILE, systems)
    return [f"[SUCCESS] {name}: {said}"]


def _said(raw: Any) -> str:
    return " ".join(raw.split()) if isinstance(raw, str) else ""


def _list(spec: dict[str, Any], field: str, problems: list[str]) -> list[Any]:
    value = spec.get(field) or []
    if isinstance(value, list):
        return value
    problems.append(f"'{field}' is a list")
    return []


def _nodes(raws: list[Any], problems: list[str]) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for number, raw in enumerate(raws, 1):
        raw = raw if isinstance(raw, dict) else {}
        name, dc, text = short_name(raw.get("name")), raw.get("dc"), _said(raw.get("text"))
        if not name:
            problems.append(f"node {number} needs a 'name', {SHORT}")
        elif name.lower() in {n.lower() for n in found}:
            problems.append(f"two nodes are called {name}")
        elif not isinstance(dc, int) or not DIFFICULTY[0] <= dc <= DIFFICULTY[1] or not text:
            problems.append(f"{name} needs 'dc', its difficulty (15, 20, 25), and 'text', what stands there")
        else:
            found[name] = {"dc": dc, "text": text}
    return found


def _known(net: dict[str, Any], raw: Any, what: str, problems: list[str]) -> str:
    """The node a link, a port or a round names, or '' and a problem."""
    try:
        return node(net, raw)
    except NetError as error:
        problems.append(f"{what}: {error}")
        return ""


def _link(net: dict[str, Any], raw: Any, problems: list[str]) -> list[str]:
    if not isinstance(raw, list) or len(raw) not in (2, 3):
        problems.append(f"a link is two nodes, and how it is if it isn't open: [\"<node>\", \"<node>\", \"locked: 20\"], not {raw!r}")
        return []
    ends = [_known(net, end, "a link", problems) for end in raw[:2]]
    how = _said(raw[2]) if len(raw) == 3 else ""
    if problem := unclear(how):
        problems.append(problem)
    if all(ends) and ends[0] == ends[1]:
        problems.append(f"{ends[0]} can't be linked to itself")
    return [*ends, how] if all(ends) else []


def unclear(how: str) -> str:
    """Why a link can't be so, or ''."""
    return f"a lock has a difficulty: \"locked: 20\", not \"{how}\"" if how.lower().startswith("locked") and not lock(how) else ""


def _port(json_ops, net: dict[str, Any], raw: Any, problems: list[str]) -> dict[str, str]:
    raw = raw if isinstance(raw, dict) else {}
    what = _said(raw.get("what"))
    if not what:
        problems.append("a port says 'what' it is (\"the terminal at the front desk\"), 'at' which place, and at which 'node' one comes out")
        return {}
    into = _known(net, raw.get("node"), f"the port \"{what}\"", problems)
    try:
        at = place(json_ops, raw.get("at"))
    except ValueError as error:
        problems.append(f"the port \"{what}\": {error} The places come first (gm-location.sh add).")
        return {}
    return {"at": at, "node": into, "what": what}


def place(json_ops, raw: Any) -> str:
    from world_ids import WorldIds
    return WorldIds(json_ops).key(str(raw or ""), "location")


def _ice(json_ops, net: dict[str, Any], raw: Any, problems: list[str]) -> dict[str, Any]:
    """ICE with the round it goes: from node to node along the links and back to the first, or, where no link
    leads there, back the way it came."""
    from skill_contest import find_sheet
    raw = raw if isinstance(raw, dict) else {}
    kind, nodes = _said(raw.get("as")), raw.get("round")
    if not kind or not isinstance(nodes, list) or not nodes:
        problems.append("ICE has a kind ('as', from gm-mob.sh list) and a 'round', the nodes it goes to; one alone: it stands guard there")
        return {}
    before = len(problems)
    try:
        kind = (find_sheet(json_ops.world_state_dir, kind).get("identity") or {}).get("name") or kind
    except ValueError as error:
        problems.append(str(error))
    round_, among = [_known(net, n, f"the round of the {kind}", problems) for n in nodes], links(net, every=True)
    if len(problems) == before:
        problems += [f"the round of the {kind} goes along the links, and {a} has none to {b}"
                     for a, b in zip(round_, round_[1:], strict=False) if b not in among[a]]
    if len(problems) > before:
        return {}
    if len(round_) > 2 and round_[0] not in among[round_[-1]]:
        round_ += round_[-2:0:-1]
    return {"name": _said(raw.get("name")) or kind, "as": kind, "round": round_}


def _numbered(ice: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Several of one name get numbers: watchdog 1, watchdog 2."""
    names = [i["name"] for i in ice]
    return [{**i, "name": f"{i['name']} {names[:n].count(i['name']) + 1}"} if names.count(i["name"]) > 1 else i
            for n, i in enumerate(ice)]


def _alarm(raw: Any, problems: list[str]) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    at, text = raw.get("at"), _said(raw.get("text"))
    if not isinstance(at, int) or not DIM < at <= FULL or not text:
        problems.append(f"an alarm says 'at' which trace (1 to {FULL}) and in 'text' what the house does then")
        return {}
    return {"at": at, "text": text}


def _cut_off(net: dict[str, Any]) -> list[str]:
    """What nobody could ever get to."""
    if not net["ports"]:
        return ["a system has at least one port: where in the house does one plug in?"]
    among = links(net, every=True)
    ins = [port["node"] for port in net["ports"]]
    return [f"no port leads to {name}, over however many links" for name in net["nodes"]
            if name not in ins and not any(way(among, start, name) for start in ins)]


# ---------- showing ----------

def described(json_ops, name: str, net: dict[str, Any]) -> list[str]:
    """All of a system, for the GM alone."""
    among = links(net, every=True)
    lines = [f"=== {name} ===", net["text"]]
    lines += [f"  Port: {port['what']}, at {port['at']}: comes out at {port['node']}" for port in net["ports"]]
    for one, part in net["nodes"].items():
        to = ", ".join(there + (f" ({how})" if how else "") for there, how in among[one].items())
        lines.append(f"  {one}, {part['dc']}, linked to {to or 'nothing'}: {part['text']}")
    lines += [f"  ICE: {_guards(json_ops, ice)}" for ice in net["ice"]]
    lines += [f"  At a trace of {alarm['at']}: {alarm['text']}" for alarm in sorted(net["alarms"], key=lambda a: a["at"])]
    if not net.get("run") and (left := trace_now(json_ops, net)):
        lines.append(f"  Its trace stands at {left} % from the last run, and fades by {FADES} an hour")
    return lines


def _guards(json_ops, ice: dict[str, Any]) -> str:
    from skill_contest import find_sheet
    look = (find_sheet(json_ops.world_state_dir, ice["as"]).get("identity") or {}).get("background") or ""
    does = f"goes round by {', '.join(ice['round'])}" if len(ice["round"]) > 1 else f"stands guard at {ice['round'][0]}"
    return f"{ice['name']}, {does}. {look}".rstrip()


def line(json_ops, name: str, net: dict[str, Any]) -> str:
    where = ", ".join(dict.fromkeys(port["at"] for port in net["ports"]))
    left = "somebody is in it" if net.get("run") else f"trace {trace_now(json_ops, net)} %"
    return f"{name}: {len(net['nodes'])} nodes, {len(net['ice'])} ICE, ports at {where}; {left}"


def ports_at(json_ops, where: str) -> list[tuple[str, dict[str, Any]]]:
    """(system, port) for each port within reach at a place: a site's in all of its rooms."""
    return [(name, port) for name, net in load(json_ops).items() for port in net["ports"] if sites.at(where, port["at"])]


def card_lines(json_ops, where: str) -> list[str]:
    """The ports of a place itself, for its card: the site's own, or a room's."""
    return [f"Port: {port['what']} (into {name}, at {port['node']})" for name, port in ports_at(json_ops, where) if port["at"] == where]
