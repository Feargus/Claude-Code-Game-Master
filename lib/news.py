"""The news: what is said on the papers, screens and wires of a world, and how it reaches the
character, a piece at a time and inside the scene.

Items go into a stock at one end and come out at the other, so that either end can grow
without the other:

- **In** (`write`): the agent `newsmonger` (.claude/agents/newsmonger.md) writes a stock for each
  day of the game. It knows only what is public or talked about in the street (`view`), so it
  can give nothing away. Some items are made of that and told with a slant (`from`: the
  facts); the others are noise, made up, on subjects drawn by lot (NOISE).
- **Channels**: what carries the news in this world, the most common first, each with how one
  comes across it: the slate on everybody's wrist, whose adverts slide over the time; the
  screens in the lifts; the radio in the canteen. The agent names them with its first stock,
  and each item is written for one of them.
- **Out** (`_take`): at random, and nothing twice. `along`: a piece comes along by itself every few
  hours of the game, with a journey or as time passes. `read`: the character looks at the
  news, or the GM opens a scene with some of it. `caught`: what a person has heard of it, in
  the view their actor reads (mind.py).

Once it is out, the character knows the facts an item was made of, as the street tells them.
Noise is forgotten, unless the player goes after it: then the GM makes it true, in a small way.

news.json:

    {"channels": [{"name": "The Slack Wireless", "how": "on in every tea boat, loud"}],
     "items": [{"on": "The Slack Wireless", "text": "...", "from": ["f70"], "seen": "1958-11-11T10:32"}],
     "before": ["The Slack Wireless: ..."],    the last stock, for the agent: nothing comes twice
     "written": "1958-11-11T10:32", "next": "1958-11-11T13:05",    when a piece comes along next
     "used": ["f70"]}                          the facts that have been in the news
"""

import random
import zlib
from datetime import datetime, timedelta
from typing import Any

import facts as fact_file
from game_time import STORED_FORMAT, current_time

FILE = "news.json"
STOCK, REAL = 10, 4             # how many items the agent writes, and how many of them at most of what is said
TALK = 15                       # how much of what is said it reads: the newest that wasn't in the news yet
LOW = 3                         # so few unseen are left: time for a new stock
REAL_SHARE = 0.4                # how often an item that comes out is one with a fact behind it
ALONG = (1, 1, 2)               # how many come along at once
EVERY = (90, 300)               # minutes of the game until the next
READ = (3, 6)                   # how many there are when the character looks at the news
CHANNELS, LONGEST = 8, 300      # channels at most; an item's length
CAUGHT = 3                      # a person has caught one in three, and three at most
MESSAGE = "Write the news."

NOISE = (
    "an advert for something nobody needs", "an advert that promises to cure something",
    "an advert for work that nobody wants", "an advert that goes too far",
    "a price that has gone up or down", "a game, a race or a fight, and how it ended",
    "the weather, or whatever people have there instead", "something lost or found",
    "a complaint to whoever runs the channel", "a quarrel between neighbours",
    "a small record that somebody has set", "advice that nobody asked for", "gossip about somebody famous",
    "works, closures or delays", "an accident with more noise than harm", "a lottery or a contest",
    "a petty crime", "a wedding, a birth or a farewell", "an animal where it doesn't belong",
    "what people queue for just now", "a song, a show or a serial that everybody follows",
    "a survey, with a figure", "a strange find", "a club, a school or a choir with something to announce",
    "a correction of something said before", "a warning against swindlers", "a horoscope or an omen",
    "a machine that does what it shouldn't", "a fashion that won't last", "an anniversary",
)


class NewsError(ValueError):
    """News that can't be taken or given. The message says what to do."""


def load(json_ops) -> dict[str, Any]:
    return {"channels": [], "items": [], "before": [], "written": "", "next": "", "used": [], **(json_ops.load_json(FILE) or {})}


def _unseen(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in data["items"] if not item.get("seen")]


# ---------- when a new stock is wanted ----------

def wanted(json_ops) -> bool:
    """Once the story has begun: a new day has begun, or hardly anything is left that nobody has seen."""
    from begin import begun
    now, data = current_time(json_ops), load(json_ops)
    if now is None or not begun(json_ops):
        return False
    return data["written"][:10] != f"{now:%Y-%m-%d}" or len(_unseen(data)) <= LOW


def do_line(json_ops, when: str = "Fresh news is due") -> list[str]:
    """The [DO] that asks for a new stock, if one is wanted: at once, side by side with whichever
    other agents are asked, so that it hardly takes any time."""
    return [f"[DO] {when}: ask the agent `newsmonger`, \"{MESSAGE}\", in one message with any other agent you ask now"] \
        if wanted(json_ops) else []


# ---------- what the agent reads ----------

def _talk(json_ops, data: dict[str, Any]) -> list[dict[str, Any]]:
    """What is public or said in the street, was in no news yet, and is news to the character;
    newest first."""
    said = [f for f in fact_file.load(json_ops) if f["id"] not in data["used"] and not f.get("sealed")
            and not fact_file.is_state(f) and {"street", "public"} & {*(f.get("holders") or [])}
            and ("public" in f["holders"] or "player" not in f["holders"])]
    return sorted(said, key=lambda f: (f.get("game_time") or "", fact_file.number(f)), reverse=True)


def view(json_ops, rng=None) -> str:
    """All that the newsmonger knows, and what is asked of it."""
    import world_bible
    from mind import Mind
    data, known, bible = load(json_ops), Mind(json_ops, "street"), json_ops.load_json(world_bible.FILE) or {}
    style = (bible.get("voice") or {}).get("style")
    said = _talk(json_ops, data)[:TALK]
    real = min(REAL, len(said))
    subjects = (rng or random).sample(NOISE, STOCK - real)
    kinds = (f": {real} of what is being said, the others made up. Every channel that carries one of the first carries "
             "one of the others too, or it gives them away.") if real else ", all of them made up."
    parts = [
        [*known._world(), *([f"Its tone: {bible['tone']}"] if bible.get("tone") else []),
         *([f"How stories sound there: {style}"] if style else [])],
        _powers(json_ops, known.factions), _places(json_ops),
        ["What carries the news, the most common first:", *(f"- {c['name']}: {c['how']}" for c in data["channels"])]
        if data["channels"] else ["Nothing is on record yet of what carries the news there: say so first (\"channels\")."],
        _said("Being said, and everybody knows it, newest first:", [f for f in said if "public" in f["holders"]]),
        _said("Being said by those who live there or saw it, newest first:", [f for f in said if "public" not in f["holders"]]),
        ["What was in the news last:", *(f"- {text}" for text in [*data["before"], *map(_plain, data["items"])][-2 * STOCK:])]
        if data["items"] else [],
        [*known._time(), f"Write {STOCK} items{kinds}", f"Drawn by lot for those: {'; '.join(subjects)}."]]
    return "\n\n".join("\n".join(part) for part in parts if part)


def _said(title: str, facts: list[dict[str, Any]]) -> list[str]:
    return [title, *(f"- {f['id']}{_day(f)}: {f['fact']}" for f in facts)] if facts else []


def _day(fact: dict[str, Any]) -> str:
    when = fact.get("game_time")
    return f" ({datetime.strptime(when, STORED_FORMAT):%a %d %b})" if when else ""


def _powers(json_ops, factions: dict[str, dict[str, Any]]) -> list[str]:
    """The factions that anyone can see somewhere."""
    seen = {fid for place in (json_ops.load_json("locations.json") or {}).values()
            for fid, n in ((place or {}).get("presence") or {}).items() if n}
    lines = [f"- {row.get('name', fid)}: {row.get('description', '')}" for fid, row in factions.items() if fid in seen]
    return ["Who has a hand in things there, as anyone can see:", *lines] if lines else []


def _places(json_ops) -> list[str]:
    """The places that one gets to without knowing a secret way, by name."""
    import sites
    names = [name for name, place in (json_ops.load_json("locations.json") or {}).items() if not sites.in_site(name)
             and not all(str(way.get("path") or "").lower().startswith("hidden") for way in (place or {}).get("connections") or [{}])]
    return [f"Its places: {', '.join(names)}."] if names else []


# ---------- a new stock ----------

def write(json_ops, spec: Any) -> int:
    """Check what the newsmonger wrote and put it in place of the last stock. Returns how many
    items there are; raises NewsError with everything that is wrong, and then nothing is taken."""
    if not isinstance(spec, dict) or not isinstance(spec.get("items"), list) or not spec["items"]:
        raise NewsError("The news is one JSON object: {\"channels\": [{\"name\": ..., \"how\": ...}], \"items\": "
                        "[{\"on\": \"<channel>\", \"text\": ..., \"from\": [\"<id>\"]}]}.")
    data, now = load(json_ops), current_time(json_ops)
    if now is None:
        raise NewsError("The campaign has no game time yet.")
    channels, problems = _channels(data["channels"], spec.get("channels") or [])
    said, items = {f["id"] for f in _talk(json_ops, data)}, []
    for i, raw in enumerate(spec["items"], 1):
        item, wrong = _item(json_ops, raw, channels, said)
        items.append(item)
        problems += [f"Item {i}: {w}" for w in wrong]
    if problems:
        raise NewsError(" ".join(problems) + " Nothing was taken.")
    kept = [item for item in _unseen(data) if item.get("first")]
    data.update(channels=channels, before=[_plain(item) for item in data["items"] if item not in kept], items=[*kept, *items],
                written=now.strftime(STORED_FORMAT), next=data["next"] or _later(now, random))
    json_ops.save_json(FILE, data)
    return len(items)


def _channels(known: list[dict[str, str]], given: Any) -> tuple[list[dict[str, str]], list[str]]:
    """The channels on record with the new ones behind them, and what is wrong with those."""
    out, problems = list(known), []
    for raw in given if isinstance(given, list) else [given]:
        channel = {k: _tidy(raw.get(k)) for k in ("name", "how")} if isinstance(raw, dict) else {}
        if not all(channel.values()) or not channel:
            problems.append("A channel is {\"name\": \"<what people call it>\", \"how\": \"<how one comes across it>\"}.")
        elif not _channel(out, channel["name"]):
            out.append(channel)
    if not out:
        problems.append("Say first what carries the news in this world: \"channels\", the most common first.")
    if len(out) > CHANNELS:
        problems.append(f"That makes {len(out)} channels: {CHANNELS} at most.")
    return out, problems


def _channel(channels: list[dict[str, str]], name: Any) -> str:
    return next((c["name"] for c in channels if c["name"].lower() == _tidy(name).lower()), "")


def _item(json_ops, raw: Any, channels, said: set[str]) -> tuple[dict[str, Any], list[str]]:
    """One item, tidied, and what is wrong with it."""
    from world_ids import WorldIds
    if not isinstance(raw, dict) or set(raw) - {"on", "text", "from"}:
        return {}, ["it has \"on\", \"text\" and, if it is made of what is being said, \"from\"."]
    text, given = _tidy(raw.get("text")), raw.get("from") or []
    item = {"on": _channel(channels, raw.get("on")), "text": text, "from": [given] if isinstance(given, str) else list(given)}
    wrong = [] if item["on"] else [f"no channel \"{raw.get('on')}\" ({', '.join(c['name'] for c in channels)})."]
    if not 0 < len(text) <= LONGEST:
        wrong.append(f"\"text\" is a line or two, at most {LONGEST} characters.")
    if unknown := [fid for fid in item["from"] if fid not in said]:
        wrong.append(f"{', '.join(map(str, unknown))} isn't among what is being said.")
    if not item["from"] and any(cid == "player" or cid.startswith("npc:") for cid in WorldIds(json_ops).mentioned(text)):
        wrong.append("it is made up, but somebody in it exists: give everybody in it another name.")
    return {k: v for k, v in item.items() if v}, wrong


def _tidy(text: Any) -> str:
    return " ".join(str(text or "").split())


def _plain(item: dict[str, Any]) -> str:
    return f"{item['on']}: {item['text']}"


def _later(now: datetime, rng) -> str:
    return (now + timedelta(minutes=rng.randint(*EVERY))).strftime(STORED_FORMAT)


# ---------- how it reaches the character ----------

def along(json_ops, rng=None) -> list[str]:
    """What comes along by itself as time goes by or on a journey, for the GM to bring into the
    scene; [] if nothing is due yet."""
    data, now, rng = load(json_ops), current_time(json_ops), rng or random.Random()
    if now is None or not _unseen(data) or now.strftime(STORED_FORMAT) < data["next"]:
        return []
    data["next"] = _later(now, rng)
    return ["[DO] The news comes along: bring it into the scene, on whatever carries it on the way or here, or at the "
            "next chance:", *_take(json_ops, data, rng.choice(ALONG), rng)]


def read(json_ops, n: int = 0, rng=None) -> list[str]:
    """What the character finds when they look at the news: `n` items, or as many as the dice say."""
    data, rng = load(json_ops), rng or random.Random()
    if not _unseen(data):
        return [f"[DO] Nothing is left that nobody has seen: ask the agent `newsmonger`, \"{MESSAGE}\", then run this again"]
    return ["[SUCCESS] In the news:", *_take(json_ops, data, n or rng.randint(*READ), rng)]


def next_up(json_ops, on: str, text: str, fid: str) -> None:
    """A piece made of the fact `fid`, which comes before all others and with the next stretch of time: a plot
    reaches the character by it (plot_plan.py)."""
    data, now = load(json_ops), current_time(json_ops)
    item, wrong = _item(json_ops, {"on": on, "text": text, "from": [fid]}, data["channels"], {fid})
    if wrong:
        raise NewsError(" ".join(wrong))
    data["items"].append({**item, "first": True})
    data.update(used=[*data["used"], fid], next=now.strftime(STORED_FORMAT) if now else data["next"])
    json_ops.save_json(FILE, data)


def _take(json_ops, data: dict[str, Any], n: int, rng) -> list[str]:
    """Take `n` unseen items out of the stock, at random, but first what has to come next; the character
    knows now what they were made of. Returns the lines for the GM."""
    from consequence_manager import fired_lines
    rest = _unseen(data)
    rng.shuffle(rest)
    out = [i for i in rest if i.get("first")][:n]
    rest = [i for i in rest if not i.get("first")]
    real, noise = [i for i in rest if i.get("from")], [i for i in rest if not i.get("from")]
    while len(out) < n and (real or noise):
        out.append((real if real and (not noise or rng.random() < REAL_SHARE) else noise).pop())
    now = current_time(json_ops)
    for item in out:
        item["seen"] = now.strftime(STORED_FORMAT) if now else "yes"
    facts = list(dict.fromkeys(fid for item in out for fid in item.get("from") or []))
    data["used"] = list(dict.fromkeys([*data["used"], *facts]))
    json_ops.save_json(FILE, data)
    fired = _tell(json_ops, facts)
    return [*_by_channel(data, out), *(line for c in fired for line in fired_lines(c))]


def _by_channel(data: dict[str, Any], items: list[dict[str, Any]]) -> list[str]:
    """Pieces under what carries them; in square brackets the facts behind one."""
    lines = []
    for channel in data["channels"]:
        if on := [item for item in items if item["on"] == channel["name"]]:
            lines += [f"  {channel['name']} ({channel['how']}):",
                      *(f"    {item['text']}" + (f" [on record: {', '.join(item['from'])}]" if item.get("from") else "") for item in on)]
    return lines


def _tell(json_ops, facts: list[str]) -> list[dict[str, Any]]:
    """The character learns what the street says, but for what they know better. Returns the
    consequences that fired."""
    from faction_turns import base_folder
    from note_manager import NoteManager
    notes, known, fired = NoteManager(base_folder(json_ops)), fact_file.load(json_ops), []
    for fid in facts:
        fact = fact_file.by_id(known, fid)
        if fact and "public" not in fact["holders"] and not fact_file.seen_through(fact, known, ["player"]):
            notes.tell(fid, ["player"], found_out=True)
            fired += notes.last_fired
    return fired


def caught(json_ops, who: str) -> list[str]:
    """What a person has caught of today's news: always the same for the same person, and never
    all of it."""
    return [_plain(item) for item in load(json_ops)["items"]
            if zlib.crc32(f"{who}: {item['text']}".encode()) % 3 == 0][:CAUGHT]


# ---------- the command line ----------

WRITE_HELP = """gm-news.sh write <<'EOF'
{
  "channels": [{"name": "<what people call it>", "how": "<how one comes across it>"}],
  "items": [{"on": "<channel>", "text": "<a line or two>", "from": ["<id of what is being said>"]},
            {"on": "<channel>", "text": "<made up>"}]
}
EOF
"channels" the first time, and later for a new one. "from" only for an item that is made of
something that is being said."""


def build_parser():
    from campaign_manager import active_files
    from cli_output import JSON_AFTER, Parser
    parser = Parser("gm-news.sh", "the news of the world: what comes along of it, and what carries it.",
                    manager=active_files,
                    notes="A piece of it comes along by itself every few hours of the game, with a journey or as "
                          "time passes. The agent newsmonger writes it, a stock for each day.")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("read", run=_cmd_read, help="the character looks at the news, or a scene opens with some",
                       description="Some of the day's news, for the scene to carry. What is on record behind it, the "
                                   "character knows from then on; the rest is made up.")
    p.add_argument("n", nargs="?", type=int, default=0, metavar="N", help=f"how many; left out: {READ[0]} to {READ[1]}, by the dice")
    sub.add_parser("list", run=_cmd_list, help="what carries the news here, and today's stock, seen and unseen")
    sub.add_parser("view", run=_cmd_view, help="what the one who writes the news knows", description=(
        "All that the one who writes the news knows: the world, what is public or said in the street, what "
        "carries the news. Read by the agent newsmonger."))
    p = sub.add_parser("write", run=_cmd_write, help="a new stock, from the one who writes the news", notes=WRITE_HELP)
    p.add_argument("news", nargs="?", metavar="JSON", default="-", help=JSON_AFTER)
    return parser


def _listed(json_ops) -> list[str]:
    data = load(json_ops)
    if not data["channels"]:
        return ["No news yet.", *do_line(json_ops)]
    return ["What carries it, the most common first:", *(f"  {c['name']}: {c['how']}" for c in data["channels"]),
            f"The stock of {data['written'].replace('T', ' ')}:",
            *(f"  {'seen  ' if item.get('seen') else 'unseen'} {_plain(item)}"
              + (f" [on record: {', '.join(item['from'])}]" if item.get("from") else "") for item in data["items"])]


def _cmd_read(ops, args) -> None:
    print("\n".join(read(ops, args.n)))


def _cmd_list(ops, _args) -> None:
    print("\n".join(_listed(ops)))


def _cmd_view(ops, _args) -> None:
    print(view(ops))


def _cmd_write(ops, args) -> None:
    from cli_output import json_input
    print(f"[SUCCESS] {write(ops, json_input(args.news, 'the news'))} items are in the news")
