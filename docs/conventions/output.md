# Output: what the commands print

*A target, not a description: new output follows it, and older output moves over when its
module is touched for another reason. "Where we are" at the end lists what is still to move.*

## Who reads it

The GM: a language model reading the output in its context. It reads all of it: `CLAUDE.md`
tells it never to cut or silence the tools' output, and a hook
(`.claude/hooks/game-tools.py`) refuses a command that pipes it into `head` or
`tail` (or `grep`, `sed`, `cut`) or sends it to `/dev/null`, before it runs. Claude Code cuts too: of an output longer
than 30,000 characters the GM would get the first 2,000 and the name of a file. The brief of
a longer campaign is over that, so `.claude/settings.json` raises the limit to 100,000
(`bashOutputMaxChars`).

That is fair only while **every line is useful to the GM**. A line is useful when it says
what happened, something the GM doesn't know yet, or what to do next. Everything else is
noise and goes: what the GM already knows (its own text read back), a check that is
usually wrong (fix it or drop it, don't leave it to be ignored), a line that asks nothing
of the GM and changes nothing it will do. Noise teaches the GM to skip lines, and then it
skips the one that mattered.

So output is short, readable text that says what happened and what to do next. There is
no machine format: the tests call the Python functions, not the commands, and no script
parses a command's output (there is no `--json`).

## Streams and exit codes

- **Standard output:** everything but errors.
- **Standard error:** `[ERROR]` lines, and only those.
- **Exit code:** 0 when the command did what it was asked, 1 when it didn't.

## Square brackets: for the GM

Text in square brackets is for the GM and is never narrated as it stands. At the start
of a line it is a **marker** (what to do with the line); before a fact's text it is a
**mark** (what the character knows of it). Nothing else uses square brackets.

## Markers

A marker is the first word of a line the GM scans, and says what the GM does with it.
Lines that only add detail to the line above are indented two spaces and carry none.

| Marker | Meaning | The GM … |
|---|---|---|
| `[SUCCESS]` | The command did what it was asked. The first line, naming what it made or changed, with its id: `[SUCCESS] Recorded f83` | nothing |
| `[ERROR]` | It didn't (below). On standard error | fixes it |
| `[CHECK]` | Something to judge now, with the command if the answer is yes: `[CHECK] f43 may trigger c12: "Pell bids …"`, `[CHECK] holders: player, npc:Tod; about: …; at: …` | judges it |
| `[DO]` | Something to play now, no judgment needed: faction turns owed, a growth due, a rule result's "Do now" | acts |
| `[FIRED]` | Something happened by itself: a consequence fired, a clock filled | plays it out |
| `[STOPPED]` | Time stopped partway through a step: what happened then, and the command to go on | decides: play it or go on |
| `[NOTE]` | Worth knowing, nothing to do: `[NOTE] f52 put in The Sold Contract by recall; if wrong: …` | knows it |

A new marker is added here first, with its meaning, and only when none of these fits.

## Lines

- **The first line alone says whether it worked, and the id** of what was made or changed.
- **Everything after it is something the GM doesn't already know.** Never read back what
  the GM just typed (the fact's own text, every field that was set).
- **An action ends with the full command**, ready to run: `bash tools/gm-note.sh plot f52 --add "The Sold Contract"`.
- **No pointer into the code.** Output never sends the GM to `lib/`, `tools/` or the
  campaign's JSON files ("the fields: `lib/sheet.py`"): what it needs to know or write is
  in the output itself, the command's help or the GM's instructions.
- **Nothing to report: no line.** Not `(nothing triggered)`, not `No facts match.` after a
  command whose job was something else. A lookup that finds nothing says so in one line.
- **One thing per line.** A list of several is several lines, not one line with semicolons;
  one record's fields to check together (a new fact's holders, about and place) are one thing.
- **Numbers the player must not see** are never in text meant for narration (the GM's
  instructions keep them out of the story); output for the GM may show them.

## Ids

A record with a short name that never changes is called by its name; a record without
one gets a letter and a number, in the order made.

| Record | Id | Written as |
|---|---|---|
| fact | `f` and a number | `f43` |
| consequence | `c` and a number | `c12` |
| NPC | the name | `npc:Matron Ysabet Corvane` in ids, the name in text |
| location | the name; one in a site `<site>#<location>` | `location:The Saffron House`, `location:The Saffron House#Ilaria's Room` in ids, the name in text |
| faction | a short id | `faction:houses` in ids, the name in text |
| plot, clock, world rule, glossary term | the name (one to four words; never changes) | `The Sold Contract`, `Sealing`, `Hunger` |
| the character | `player` in ids | the character's name in text |

## Triggers in words

A consequence's trigger is shown in as few words as it takes, the same words while it
waits and in the reason it fired with (`trigger_words`, `lib/consequence_triggers.py`):

| Trigger | Waits for | Fired because |
|---|---|---|
| `on_clock` | `clock Sealing at 2/3` | the same |
| `on_location` | `at The Saffron House` | the same |
| `on_npc` | `Wren is here` | the same |
| `on_time` | `it is dusk (19:00–20:59)` | the same |
| `on_death` | `Wren dies` | `Wren died (shot)` |
| `on_learn` | `the street learns f12`, `anyone learns about Wren` | `the street learned f12: <its text>` |
| `on_rule` | `Hunger of Ilaria at 4`, `Addiction of Wren is hooked` | `Hunger of Ilaria went from 3 to 4` |
| `on_fact` | the GM's own text | `fact f43: <its text>` |

Only an `on_fact` trigger has text of its own; text given with another trigger is
ignored, with a `[NOTE]`.

## What the character knows: the marks inside a line

Put before the text they mark, in square brackets, upper case.

| Target mark | Meaning | Today |
|---|---|---|
| `[SECRET]` | Nobody knows it but the GM (a fact with no holders) | `[SECRET]`, worked out from the holders each time |
| `[HIDDEN]` | The character doesn't know it; others may (no `player` or `public` among the holders) | `[HIDDEN FROM PLAYER]`, worked out from the holders each time |
| `[SIGNS ONLY]` | A world rule's value the character sees only by its effects | `[HIDDEN: show only its signs]`, stored per rule and holder |
| `[MEMBERS ONLY]` | A faction membership only its members know | `(SECRET: only its members know; nobody else acts on it)`, stored at `join --secret` |
| `[WRONG → f12]`, `[PARTIAL → f12]` | A wrong or partial version, and the fact that holds the truth | `[WRONG; the truth is f12]`, `[PARTIAL; fuller: f12]`, stored |

One mark stands in place of a text: `[SEALED]`, a fact an agent recorded that the GM isn't to know
yet (what a faction really did, what someone keeps to themselves). The GM reads its id, its place and who knows it, and opens it when the character
looks into it (`gm-note.sh open`).

`SECRET` and `HIDDEN` mean one thing each: today both words also name a second thing (a
membership, a rule's value). The character is part of the public but not of the street
(for now: the street is not properly built yet), so a fact the street
knows is still hidden from the character.

## Errors

- A function that can't do its job raises an error whose message says what is wrong and
  how to fix it (the module's own error class, or `ValueError`). It never prints
  `[ERROR]` and returns `False`, `{}` or `""`.
- The command line catches it (`Parser.run`, `lib/cli_output.py`), prints `[ERROR] <message>`
  on standard error (not `Error:`, not standard output) and exits with 1. Every error of ours is a
  `ValueError`, except the one for a damaged file (below); any other is a bug, and shows where
  it happened.
- Several things wrong at once are one error that says them all (`refused`, `lib/validators.py`).
- A file that can't be read or written raises `JsonFileError` (`lib/json_ops.py`), which
  stops any command with one plain message. It is no `ValueError`, so nothing that catches
  those on the way carries on with a damaged file.
- A refusal says that nothing was changed, when that isn't obvious: "Nothing was recorded."

## Words

One word, one meaning, the same in the output, `CLAUDE.md`, the skills and the command
files. A new idea gets its word here before it is used.

| Word | Means | Not |
|---|---|---|
| **fact** | One sentence or two that happened or is true (`gm-note.sh`) | note, event, entry |
| **holders** | Who knows a fact | witnesses, known by |
| **about** | Who or what a fact concerns | tags |
| **version** | A wrong or partial fact pointing to the true one | lie, rumour (those are what a version is in the story) |
| **consequence** | What happens when one of its triggers matches; it **fires** once, is **resolved** once played out, and can be **set back** (`rearm`) when the moment was wrong | event, reaction |
| **trigger** | What a consequence waits for; a recorded fact **triggers** an `on_fact` one | condition, event |
| **clock** | Segments that fill; **full**, or **due** at a time | timer, countdown |
| **plot** | What the story turns on; it **stands** somewhere, has an **owner**, **involves** NPCs, locations and factions | thread, quest, arc |
| **scene** | Who is **present** where the character is; NPCs **enter** and **leave** | |
| **listener** | An NPC or faction who learns what is said in the scene without being in it (`gm-scene.sh listen`: a bug, a tapped comm, eyes in public places): a default holder until the next move, never present | eavesdropper, watcher |
| **NPC** | Anyone in the world but the character (`gm-npc.sh`, `npc:<name>`) | person |
| **location** | A place in the world (`gm-location.sh`, `location:<name>`) | place, spot |
| **site** | A location that holds others (`<site>#<location>`, `lib/sites.py`); one level only | area, zone, building |
| **link**, **suggest** | Recall *links* a fact to a plot or NPC by itself, or *suggests* it | tag, offer |
| **world rule** | A rule of the campaign's own (`gm-rule.sh`); **Standing**, **Relation**, the **powers** are the repo's | signature system, mechanic |
| **line** | What a faction's people are told of the character (`gm-faction.sh regard`) | policy, orders |
| **case** | A situation from the world and how a world rule is judged in it: the player's (canon), the GM's **from play**, or **banned** | example, precedent, anchor |
| **package** | What only some worlds have, as a skill of the GM's (`world-…`, `magic-…`, `system-…`); a world **plays with** it | module, add-on, setting |
| **condition** | What somebody is for a while (`gm-condition.sh`): the rolls **count** it, and it **ends** | status, effect, buff |
| **contest over several rolls** | One whose rolls add up until one side is far enough ahead; it is **won** or **lost** from the character's side | extended test, race |
| **body**, **zone**, **build** | What can be hit, its parts, and what a **thing** is made of (a car, a ship) with what each zone **needs** | frame, hit location |
| **system**, **node**, **link**, **port** | A computer system (`gm-net.sh`): its parts, what joins two of them, and where in the house one plugs in | network, layer, access point |
| **run**, **icon**, **trace** | Somebody is in a system; what they are there; how plainly the system sees it, in percent | hack, avatar, heat |
| **ICE** | What guards a system: it goes its round, **bites** and **holds** the icon | |
| **the character** | The player's character, in text | the player, the PC |
| **currency** | What amounts are shown in (the world bible's word) | credits (only the data's name) |

## Where we are

- A marker still in the code that this retires: `Do now:` (`[DO]`).
- Semantic recall's lines after a fact carry no marker yet, but for an earlier fact it may
  repeat (they become `[CHECK]` for a consequence it may trigger, `[NOTE]` for a link it
  made, `[CHECK]` for a suggestion).
- The hiding marks are today's (the table above).
