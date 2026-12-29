# The campaign's files

What a campaign looks like on disk: which files there are and what is in each. Only the scripts
write them; the GM uses the commands. Where this page and the code differ, the code is right, so
each section names the module that owns the file.

## The folder

Each campaign has its own folder, `world-state/campaigns/<name>/`. Which one is played is in
`world-state/active-campaign.txt`, and for each session of Claude Code in `world-state/sessions/`
(`<session>.typed`: what the player typed, until it is answered).

```
<campaign>/
├── campaign-overview.json   # its name, the game time, where the party is, who is in the scene
├── character.json           # the character's sheet
├── npcs.json                # everyone else's sheet, by name
├── mobs.json                # kinds of enemy, by name
├── locations.json           # places, by name
├── factions.json            # factions, by id
├── faction-decisions.json   # what factions have decided, until it is played
├── news.json                # the news: what carries it, and the stock of the day
├── plots.json               # plots, by name
├── facts.json               # what happened or is true, and who knows it
├── removed-facts.json       # facts the GM took back, with when
├── consequences.json        # what waits to happen, and what has happened
├── threat-clocks.json       # clocks, by name
├── world-bible.json         # what the world is and how it is told
├── ruleset.json             # the world's own rules
├── rule-state.json          # where each of those stands, per holder
├── combat_state.json        # the fight while there is one, then its nameless enemies until the next
├── frames.json              # things with a body of their own: cars, ships, houses
├── nets.json                # computer systems, and the run through one while there is one
├── improvised-skills.md     # skills made for this world (gm-skill.sh add)
├── story.md                 # the story as the player read it, with what they typed
├── fallen/                  # sheets of characters whose story is over
├── embeddings.npz           # vectors for recall by meaning; rebuilt when missing
├── *.log                    # every roll, XP award, change of a rule and comparison by recall
└── chunks/, vectors/, loremaster-cache.json    # only from a book
```

Most files are made when they are first needed.

**Times:** `game_time`, `starts_at`, `due_at`, `stands_at` and `ended_at` are times in the story
(`1311-04-13T02:22`); `timestamp`, `created`, `resolved`, `died_at` and `fired_at` are real ones,
in UTC.

---

## campaign-overview.json

```json
{
  "campaign_name": "my-campaign",
  "current_character": "Ilaria Vane",
  "game_time": "1311-04-13T02:22",
  "player_position": {"current_location": "The Saffron House#Ilaria's Room",
                      "previous_location": "The Ledger Hall"},
  "scene": {"location": "The Saffron House#Ilaria's Room", "present": ["Jory Fenn"],
            "listening": ["faction:houses"], "after": 118},
  "opened": "1311-04-12T19:30",
  "woven": {"The Sold Contract": "open 2 Ilaria knows her contract is sold …", "Dry Hours": "open 0"},
  "paused": {"note": "Jory stands in the door, and she hasn't answered him.",
             "at": "The Saffron House#Ilaria's Room", "game_time": "1311-04-13T02:22"},
  "looked_through": {"story": 45120, "facts": 131}
}
```

- `game_time` is the only time that is stored; the date, the weekday and the time of day are
  worked out from it (`lib/game_time.py`).
- `scene`: who is there besides the party (`gm-scene.sh`), and who hears it without being
  there. A list that belongs to another place counts as empty. `after`: the number of the newest
  fact when it began; what is newer comes from this scene.
- `opened`: the time in the story at which it began (`gm-session.sh begin`, `lib/begin.py`). As long as
  it is missing, the world is still being made: the character is nowhere (no `player_position`), and
  nobody learns a fact by being there.
- `woven`: how far each plot was when the plot-weaver last looked where they cross (`lib/weave.py`):
  its status, the steps of its clocks, and where it stood.
- `paused`: the GM's note on where play stopped (`gm-session.sh pause`). The brief shows it as long as
  place and time are still the same.
- `looked_through`: how far the scribe has compared the story with the records (`lib/scribe.py`): the
  characters of `story.md`, and the number of the newest fact at that time.

---

## The sheet: character.json, npcs.json, mobs.json

One format for the character, NPCs and kinds of enemy (`lib/sheet.py`). `character.json` is one
sheet; the other two hold many, by name. A sheet is a set of sections, and most fields are
optional: they are filled in when play needs them.

| Section | Fields |
|---|---|
| `identity` | `name`, `aliases`, `race`, `role`, `background`, `affiliation`, `factions` |
| `look` | `physique`, `style`, `presence` |
| `personality` | `big_five`, `demeanor`, `voice`, `mannerisms`, `tells`, `drive`, `values`, `fears` |
| `stats` | `attributes` (nine die sizes: STR, AGI, DFT, VIG, LOG, ITU, NRV, PRS, EMP), `skills`, `traits`, `perks`, and the character's `luck` |
| `body` | `zones` with their wounds and care: the character's, and those of anyone hurt on their side; `wounds`: how many take someone out as an enemy. Also `armor`, `cyberware` |
| `items` | `gear` (worn or within reach), `inventory` (packed away): each item has a `name` and may have a `note`, a weapon's `bonus` and `damage`, `armor` (the DR and the boxes of a piece that nobody wears just now; worn, it is in `body`), `concealed`, and `where` exactly it is |
| `possessions` | `credits`, `vehicles`, `lodging`, `stashes` |
| `places` | `usual`: where an NPC is usually found |
| `progress` | `level`, `xp`, `practice` |
| `status` | `state` (alive or dead), `cause`, `died_at`, `died_game_time`, `death_fact` (the id of the fact that records it), `conditions` (`{"name", "dis", "adv", "note", "until", "ends_at", "once"}`: `lib/conditions.py`), `party_member`, `former_player_character` |

A kind of enemy has only `identity`, `look`, `stats`, `body` and `items`.

```json
{
  "Jory Fenn": {
    "identity": {"name": "Jory Fenn", "aliases": ["Jory"], "role": "doorman",
                 "factions": [{"id": "houses"}]},
    "look": {"physique": "male, 50s, broad, a broken nose", "style": "a good coat, worn thin"},
    "personality": {"big_five": "O-1 C2 E0 A1 N0", "voice": "slow and polite",
                    "mannerisms": "turns his ring", "drive": "a quiet life"},
    "stats": {"attributes": {"STR": 14, "default": 11}, "skills": {"Brawling": 3}},
    "body": {"wounds": 3},
    "items": {"gear": [{"name": "cosh", "note": "lead-filled, his father's", "damage": 5, "concealed": true}]},
    "places": {"usual": ["The Saffron House"]}
  }
}
```

- **What someone knows, feels, remembers or hides is not on the sheet:** those are facts they
  hold, and so is their attitude towards the character.
- **An item** has a short name that stays. Its note says everything else: what it does, its
  state, where it came from. Gear is seen by others unless it is `concealed`; the inventory is
  hidden anyway. `where` says where exactly on them it is ("in the back pocket").
- **An NPC needs only a name.** Attributes come before their first roll, wounds before their
  first fight; `default` is the die for every attribute not listed.
- **The world's own rules** (Bleed, a sea level) are not on the sheet either: `rule-state.json`.

More: [what an NPC carries](modules/npc-model.md), [the character](modules/player-character.md).

---

## locations.json

Places by name: a site, or `<site>#<location>` (below).

```json
{
  "The Ledger Hall": {
    "position": "across the canal from the Saffron House",
    "description": "what it is like",
    "aliases": ["the Hall"],
    "connections": [
      {"to": "The Saffron House", "path": "the footbridge"},
      {"to": "The Dry Quay", "path": "a rope bridge", "blocked": "the ropes are cut"},
      {"to": "The Vault", "path": "hidden: a crawlway behind the pumps"}
    ],
    "presence": {"houses": 4, "kin": 0},
    "items": [{"name": "burner kit", "where": "in the dry box by the gate"},
              {"name": "data chip", "note": "encrypted", "concealed": true, "where": "behind the mirror"}],
    "discovered": "ISO timestamp"
  }
}
```

- **`connections`** are its exits. A trip takes the shortest way over them; it stops before a
  `blocked` one, and takes none that is `hidden` (`lib/ways.py`, `lib/travel.py`).
- **`presence`**: how much each faction is around here, 0 (known not to be there: an enemy's
  headquarters) to 5 (they run it); a faction not listed was never written
  (`gm-location.sh presence`). Only a site has it, for all its locations. From 1 a faction gets a
  card in the scene. From 4 it has eyes here, and the place's card says so; it still learns
  what happens only when it is told (`gm-note.sh tell`).
- **`items`**: what the story left, hid, dropped or stashed here, never all that is there
  (`lib/items.py`). `where` says where in the place, until someone takes it; the note goes
  along. The place's card lists them. Who knows that a hidden one is there is a fact.

### Sites and their locations

A key with `#` is a location in a site: `"The Saffron House#Ilaria's Room"` is in the
site `"The Saffron House"`, which is recorded first and is a place too (`lib/sites.py`).
One level only; every key without `#` is a site. What is the site's counts in each of its
locations: its `presence`, an NPC's usual place there, an `on_location` trigger on it;
`gm-note.sh find --at` and the card's ranking take the facts of all its locations. Connections between the
locations of one site are its layout (site-architect); a move within a site adds none,
while a move between sites connects the two sites.

---

## facts.json

One list of facts, in the order they were recorded (`lib/facts.py`: every script reads and
writes the file through it). `gm-note.sh edit` gives a fact a new text; `gm-note.sh remove`
moves one to `removed-facts.json`, with a `removed` timestamp, so its id is never given again. A
fact something still points at (a version of it, a waiting consequence that tells it, an NPC's
death) can't be removed.

```json
[
  {"id": "f43", "fact": "The message names the drop: Pier 9 at midnight.",
   "about": ["player", "location:Pier 9"], "holders": ["player"],
   "truth": "wrong", "version_of": "f42",
   "at": "location:The Lantern", "plots": ["The Drop"],
   "game_time": "2187-10-26T05:35", "timestamp": "2026-11-07T21:50:30Z"}
]
```

- `id`: `f1`, `f2`, … counted up, so other records can point to a fact and the list is in
  id order.
- `game_time`: when it happened, in the story: the moment it was recorded, or `--when`.
- `at` (optional): where it happened, set by itself to the current place when someone here
  knows it. `plots` (optional): the plots it belongs to.
- `attitude` (only on such a fact): its text is how one person regards another, adjectives
  only. The newest one counts.
- `aim` (only on such a fact): its text is what its holder is after now; the newest one counts.
  `clock`, `then`: the clocks of the one or two steps they take about it (`gm-npc.sh aim`).
- `timestamp`: the real-world time it was recorded.
- `about` (optional): ids of who or what the fact concerns (see below). `gm-note.sh` adds
  the ids given with `--about` and every name it finds in the text (whole names or NPC
  `aliases`, first letter a capital; `--not-about` drops one); an unknown id refuses the
  fact. `gm-note.sh about <fact id> --add/--remove <id>` changes it later.
- `holders`: ids of who knows the fact: `player`, `npc:<key>`, `street`, `public` (a place
  can't be one). `gm-note.sh` defaults to the player plus the NPCs present (the party and
  the scene list, `gm-scene.sh`; never the dead) and the scene's listeners
  (`gm-scene.sh listen`); `--also` adds to that, `--holders` replaces it,
  `--secret` stores `[]`, and so does a fact that names nobody before the story has begun. `[]`
  means nobody knows it yet; what happened behind the character's back is held by whoever
  did it. `gm-note.sh tell <fact id> <holder>...` adds holders.
- `told` (optional): who told it to whom, a list of `{"to": [ids], "by": id, "at":
  location id, "game_time"}`; written by `tell --from` (the teller must hold the fact) and
  by recording with `--from` (`{"to", "by"}`; a version needs the teller to hold a version
  of its truth). Without `by`, they found it out themselves (a faction's spy).
  `gm-note.sh show` lists them.
- `sealed` (optional): an agent recorded it, and the GM isn't to read it (what a faction really
  did, `lib/faction_decisions.py`, and how it means to reach its goal, `lib/faction_plan.py`; what
  someone keeps to themselves, `lib/cast.py`): every command shows `[SEALED]` instead of the text
  (`facts.shown`). Gone once the player, the street or everyone learns it, or by `gm-note.sh open`.
- `private` (only on what someone keeps to themselves, its first holder): the ids of who else is in
  on it, often none.
- `truth` (optional): missing means true; `"partial"` is true but leaves things out;
  `"wrong"` is plain wrong. `version_of` (optional): the id of the fullest true version
  (needs a `truth`). A version of a version is stored as pointing at its root, so the
  truth is one step away; a wrong fact with no truth behind it can't be pointed at.
  `fact_text()` (`lib/note_manager.py`) marks such text `[WRONG; the truth is fN]` /
  `[PARTIAL; fuller: fN]`, a fact nobody holds (`holders: []`) `[SECRET]`, and one
  that others hold but not the player (nor `public`) `[HIDDEN FROM PLAYER]`, in the brief, the NPC lists, long-term memory and search; the
  brief lists what the player holds wrongly or partly next to the truth.
  `gm-note.sh … --truth --version-of` sets them at recording, `gm-note.sh truth <id>
  wrong|partial|true [--version-of <id> | --no-version]` later.

**Ids** for what a fact is about or held by (`lib/world_ids.py`): `player`, `npc:<key>`,
`location:<key>`, `faction:<id>`, and the rungs `street` and `public`. The stored id is the exact
key (`npc:Auntie Ro`, `faction:lull`); input may differ in case, punctuation or titles, or use an
alias, and the character's name means `player`. An unknown id is refused, with the close ones named.

---

## consequences.json

What waits to happen (`lib/consequence_manager.py`, `gm-consequence.sh`): its triggers
(`lib/consequence_triggers.py`) and what it does by itself (`lib/consequence_effects.py`). How it runs:
[the living world](modules/living-world.md).

```json
{
  "active": [
    {
      "id": "c12",
      "consequence": "string (what will happen)",
      "created": "ISO timestamp",

      "triggers": [   (what it waits for; any one fires it)
        {"type": "on_location | on_npc | on_time | on_death | on_clock | on_learn | on_rule | on_fact",
         "match": "on_location: location:<key>; on_npc: npc:<key>; on_death: npc:<key> or player;
                   on_time: a time-of-day word (its hours); on_clock: <clock>:<segment>;
                   on_learn: <who> learns <fact id> | <who> learns about:<id>;
                   on_rule: <rule>:<value>, with @<holder>; on_fact: the fact it waits for, in words"}
      ],
      "plots": ["the plots it belongs to"],
      "offscreen": true,   (OPTIONAL: it happens where the character isn't, so time doesn't stop)
      "sealed": true,   (OPTIONAL: an agent wrote it, and the GM reads it when it fires)
      "owner": "faction:houses",   (only with what a faction does about the character: lib/regard.py)
      "fired": {"reason": "…", "at": "ISO timestamp", "game_time": "…"},   (once it has fired)
      "effects": [   (OPTIONAL, carried out by the script each time it fires)
        {"type": "fact", "holders": ["street"], "secret": false, "truth": "wrong | partial",
         "version_of": "f4", "about": ["npc:Wren"], "at": "location:<key>"
         (all optional: the consequence's own text becomes this fact when it fires)},
        {"type": "start_clock", "name": "clock name", "segments": 3, "on": "time | event",
         "due_in": "3d (counted from the firing)  | or due: YYYY-MM-DD HH:MM",
         "consequence": "the started clock's outcome (optional): a consequence on its last segment"},
        {"type": "tell", "fact": "f42", "holders": ["npc:Wren", "street"],
         "by": "npc:Jory Fenn (optional: who tells them)"},
        {"type": "rule", "change": "Relation", "of": "kin+hardtop", "by": -3}
      ]
    }
  ],
  "resolved": [   (played out, or without "fired": dropped while it waited; as above, with
                   "resolved": "ISO timestamp")
  ],

  "removed": [   (waiting consequences removed with their clock: gm-clock.sh remove)
    {"id": "c27", "consequence": "…", "removed": "ISO timestamp", "removed_with": "clock <name>"}
  ],
  "provenance": [
    {"id": "…", "consequence": "…", "reason": "why it matched", "fired_at": "ISO timestamp"}
  ]
}
```

An id is `c` and a number, one past every id in `active`, `resolved` and `removed`: it is
never given twice.

`on_death` is an **event trigger**: its `match` is an NPC's key in `npcs.json` (resolved
when the consequence is added) or `player`, and it fires only inside `gm-npc.sh kill` /
`gm-player.sh kill`, never on the scene check. `gm-consequence.sh fire <id>` fires any
consequence by hand; `--because <fact id>` records the fact that fulfilled it (`fact` in its
provenance entry). `on_fact` is an event trigger too, matched by the GM: its `match` is
the awaited event in words; a new fact is compared with it by meaning, and named when it may be
the one. `on_rule` fires when a world rule reaches a value or enters a state. `on_clock` is an event trigger whose `match` is
`"<clock name>:<segment>"` (a bare clock name is stored as its last segment, i.e. full); the
clock must exist. It fires inside `gm-clock.sh advance` and the time update that moves the
clock, once for each segment the clock reaches. It may also name a clock that a waiting
consequence's `start_clock` effect will create.

`on_learn` is an event trigger whose `match` is `"<who> learns <fact id>"` or
`"<who> learns about:<id>"` (stored canonical; input may say `about <id>` and use loose
names). `<who>` is a holder id (`player`, `npc:<key>`, `street`, `public`) or `anyone`. It
fires inside every command that adds a holder to a fact: `gm-note.sh` recording a fact (its
first holders learn it) and `gm-note.sh tell`.

A `start_clock` effect runs however the consequence fires (scene check, event, or by hand),
after `consequences.json` is saved; a clock of that name that already exists is left as it
is. The fired consequence comes back with `effects_done` (what happened, in words; not
saved).

A `tell` effect (`--tell <fact id> --to <holder>`, checked when added; one per fact when
`--tell` names several, each to all the `--to` holders) adds holders to
the fact through `gm-note.sh tell`'s own path, so their `on_learn` consequences fire too
and are listed in `effects_done`. Someone who already knows learns nothing, which is what
ends a chain.
Both `kill` commands also record the death as a fact; on the sheet it is `status.state`, with
`cause`, `died_at` and `died_game_time`.

A fired consequence carries `fired` (`reason`, `at`, `game_time`, `fact` when a fact set it
off, and `recorded`, the facts its effects recorded) and stays in `active` until it is resolved; it
matches no trigger any more. `gm-consequence.sh rearm` removes `fired`; if what set it off still
holds, `rests` names where the character was, and it doesn't fire before they have left there. See
[the living world](modules/living-world.md).

**What it waits for** is its `triggers` list; `add` stores a trigger in free text as an
`on_fact` trigger with that text. There is no word matching.

**Where two plots cross** (`lib/weave.py`) is a consequence with `sealed`: until it fires, every
command shows `[SEALED]` instead of its text (`consequence_manager.shown`). Its effect, `facts`,
records several facts at once when it fires, each with `fact`, `holders`, `truth`, `version_of`, `at`
and `sealed`; `"version_of": "#1"` is the first of them.

---

## threat-clocks.json

Clocks by name, one to four words that never change (`lib/threat_clocks.py`, `gm-clock.sh`).

```json
{
  "Crackdown": {"text": "The police close the Mile", "current": 1, "max": 4,
                "advance_on": "time", "starts_at": "2187-10-25T08:00", "due_at": "2187-10-28T08:00",
                "plots": ["Mile Takeover"]}
}
```

- `advance_on`: `time` (it fills by itself between `starts_at` and `due_at`) or `event` (the GM
  moves it by hand; no times).
- A clock only counts. What it brings are consequences waiting on its segments (`on_clock`).

---

## plots.json

A dictionary keyed by the plot's short name, which is its id (`plot:<key>`) and never
changes (`lib/plot_manager.py`, whose docstring is the reference).

```json
{
  "The Sold Contract": {
    "goal": "own Ilaria's contract, and with it the jade pendant Brother Hollis gave her",
    "owner": "npc:Cantor Aurel Strake",
    "kind": "main",
    "status": "open",
    "stands": "Ilaria knows her contract is sold to an unnamed buyer …",
    "stands_at": "1311-04-13T02:22",
    "involves": ["npc:Jory Fenn", "location:The Ledger Hall"],
    "game_time": "1311-04-12T19:30",
    "created": "2026-11-21T19:08:54Z"
  }
}
```

- `goal`: what the plot is after, one line: the owner's aim, or, for a plot nobody owns,
  what solving its problem means. Required.
- `owner` (optional): `player`, `npc:<key>` or `faction:<id>`.
- `kind`: main (never more than one open), antagonist, side or background; `status`: open,
  completed or failed.
- `stands`, `stands_at`: where it stands now, one line, and the game time it was written.
- `involves`: the people, places and factions it involves; `follows`: the plot it replaces;
  `because` (the antagonist's plot only): the id of the fact its owner holds it for.
- `outcome`: what came of it, written when it ends (`gm-plot.sh complete|fail`).
- Its facts, clocks and consequences point at it (their `plots`); recall compares a plot by
  its goal, where it stands and its outcome (`embedding_store.plot_text`).

---



## ruleset.json

The world's own rules, on top of the repo's. Made by `gm-rule.sh define`; a world
without rules of its own has no file.

```json
{
  "rules": [
    {"name": "Bleed", "block": "counter", "held_by": "player", "known": true,
     "range": [0, 6], "start": 0,
     "summary": "what it is about", "when": "when the GM changes it", "notes": "the rest",
     "cases": [{"case": "what happens, in the fiction", "then": "how it is judged: +1"},
               {"case": "…", "then": "no change: why", "status": "improvised", "game_time": "2089-08-15T22:10"}],
     "results": [{"from": 2, "text": "what happens"}, {"from": 0, "to": 1, "text": "only in 0–1"}]}
  ],
  "plain_rules": ["Credits are zeds (Lull scrip). A meal costs 1."]
}
```

- `rules` and `plain_rules` are written by `gm-rule.sh define` and `plain`
  (`lib/world_rules.py`); every rule is checked when it is defined.
- `cases` show how a rule is judged: the player's (no `status`: canon), the GM's from
  play (`improvised`, with its `game_time`) or `banned`. A rule defined again keeps them
  if it gives none; if it gives some, they replace the player's, and the others stay.
- A counter with `"contest": true` is a contest over several rolls: the roll that begins it
  writes it, and the one that decides it takes it away (`lib/roll_counters.py`).
- The attributes are not set here: every campaign uses the nine in `lib/skill_contest.py`.
  Growth is the same for every campaign (`lib/growth.py`).

## frames.json

Things that have a body of their own (`gm-body.sh build`, `lib/frames.py`), by name. The `body` is a
sheet's, with what it is built of; a campaign without such things has no file.

```json
{
  "Night Heron": {
    "identity": {"name": "Night Heron", "background": "a smuggler's launch"},
    "body": {
      "build": {"hull": {"boxes": 8, "needs": []}, "engine": {"boxes": 4, "needs": ["hull"]}},
      "zones": {"hull": {"wounds": 2}, "engine": {"wounds": 0}},
      "armor": [], "cyberware": []
    }
  }
}
```

## nets.json

Computer systems (`gm-net.sh`, `lib/nets.py`), by name; the run through one stands in it as long as it lasts
(`lib/net_run.py`). See [netrunning](modules/netrunning.md).

```json
{
  "St Brannock Net": {
    "text": "The clinic's own system, bought cheap and patched for years.",
    "nodes": {"Reception": {"dc": 15, "text": "Who waits, who is late."}, "Records": {"dc": 20, "text": "Patients by name. HIDDEN: …"}},
    "links": [["Reception", "Records", "locked: 20"]],
    "ports": [{"at": "St Brannock's Clinic", "node": "Reception", "what": "the terminal at the front desk"}],
    "ice": [{"name": "watchdog", "as": "watchdog", "round": ["Reception", "Records"]}],
    "alarms": [{"at": 51, "text": "The front desk asks the night nurse who else is logged in."}],
    "trace": 31, "trace_at": "2089-03-15T23:10", "seen": ["Reception", "Records"], "read": ["Reception"],
    "run": {"who": "player", "name": "Noor", "port": "Reception", "node": "Records", "noise": "Reception", "beats": 6,
            "since": "2089-03-15T23:02", "ice": [{"name": "watchdog", "at": "Reception", "turn": 0, "holds": false,
                                                 "still": 0, "lost": 0, "down": false}]}
  }
}
```

`trace`, with the game time it was at that (`trace_at`), is what the last run left, or how far this one has got; `seen`
and `read` are the runner's map.

## rule-state.json

Where each of the world's own rules stands, per holder (the facts' ids, plus
`world`). A value is stored once it is set or
changes; until then it is the rule's `start`.

```json
{
  "player": {"Bleed": {"value": 4, "on": ["from 2", "from 4"], "since": "2089-08-15T22:10"}},
  "faction:lull": {"Patience": {"value": 1, "on": ["from 0 to 1"], "known": true}},
  "location:The Middens": {"Heat": {"value": 4, "on": ["from 3"]}}
}
```

`on` lists the results on now, `since` the game time of the last change, `known` is
there only when one holder's value differs from the rule's.

## world-bible.json (the world bible)

What the world is and how it is told (`lib/world_bible.py`, `gm-bible.sh`): the brief shows
it at the start of every session. See [the world bible](modules/world-bible.md).

```json
{
  "name": "string",
  "premise": "what the world is, in a few sentences: where, who lives there, how much magic or chrome there is",
  "genre_bend": "what sets it apart from its genre, in a sentence or two",
  "tone": "string",
  "themes": ["..."],
  "voice": { "narration": "string", "style": "string", "sample_passages": ["..."] },
  "glossary": { "<term>": { "description": "string", "plots": ["<plot>"] } },
  "currency": "the word for its money, plural",
  "packages": ["world-dystopia", "system-firearms"]
}
```

- Needed before play: all but `glossary`, `currency` (without it, "credits") and `packages` (without it, all
  that a cyberpunk world has: [what a world plays with](modules/world-bible.md#what-a-world-plays-with)).
- `voice.narration` is the person and tense the story is told in ("second person, present
  tense"), first in the brief's NARRATIVE VOICE; without it, `CLAUDE.md`'s default. The
  sample passages are written in it, except an imported book's, which are the book's own words.

The factions and their ties are in `factions.json`, the places in `locations.json`, the
world's own rules in `ruleset.json` (`gm-rule.sh define`).

## factions.json

The campaign's factions (`lib/factions.py`, `gm-faction.sh`), keyed by a short id that
never changes: `faction:<id>` is how facts, triggers and world rules name it. The record
only describes the faction; its goal is a plot it owns, its secrets are facts it holds,
its own numbers are world rules held by factions.

```json
{
  "lull": {"name": "Lull Corporation", "aliases": ["Lull"], "kind": "megacorp",
           "description": "one or two sentences",
           "impulses": ["what drives it"], "values": ["what it stands for or never does"],
           "leader": "npc:<key>", "successor": "npc:<key>",
           "assets": [{"name": "The Mesh", "note": "one sentence"}], "tags": ["corp"],
           "ties": {"psm": "how Lull sees PSM, one line"},
           "regard": {"line": "what its people are told of the character", "standing": -3,
                      "weighed": ["f12", "f31"]}}
}
```

Only `name` and `description` are required. A leader or successor is also a member. `ties`
(`gm-faction.sh tie`): the history with another faction as this one sees it; the number
is the Relation (a world rule held by the pair). `regard` (`lib/regard.py`): how it last judged the
character: what its people are told, the number then (it is `Standing`, a world rule held by the
faction), and the facts it went by.

**Membership** is on the NPC's sheet, `identity.factions`: `[{"id": "lull"}, {"id": "coven",
"secret": true}]` (`gm-faction.sh join` / `leave`, `gm-npc.sh create --faction`). An NPC knows
a fact they hold or one held by a faction they belong to (`factions.knows`); joining fires
their `on_learn` consequences for the faction's facts, and what a faction learns its living
members learn. `secret`: only the faction's members know of it (marked on the card; anyone
else finding out is a fact).

---

## news.json

The news ([how it reaches the character](modules/living-world.md#the-news); `lib/news.py`,
`gm-news.sh`):

```json
{
  "channels": [{"name": "Kettle Radio", "how": "on over the counter in every canteen"}],
  "items": [{"on": "Kettle Radio", "text": "Who sleeps without a lamp, my loves?", "from": ["f70"],
             "seen": "2189-06-21T10:32"}],
  "before": ["Kettle Radio: Bread will be dear."],
  "written": "2189-06-21T06:10", "next": "2189-06-21T13:05",
  "used": ["f70"]
}
```

- `channels`: what carries the news in this world, the most common first, and how one comes across it.
- `items`: the stock of the day. `from`: the facts a piece is made of; without it, it is made up.
  `seen`: when the character came across it.
- `before`: the stock before this one, which the newsmonger reads so that nothing comes twice.
- `written`: when the stock was written; `next`: when the next piece comes along by itself.
- `used`: the facts that have been in the news.

---

## Related

- [Names and ids](modules/entity-graph.md): how these files point at each other
- [A new campaign](flows/new-campaign.md): how they are filled
