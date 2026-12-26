# /gm: choose a campaign and play

| Typed | Go to |
|---|---|
| `/gm` | CAMPAIGN SELECTION |
| `/gm character` | CHARACTER DISPLAY |
| `/gm end` | STOPPING FOR NOW: record what is, invent nothing |
| `/gm cliffhanger` | STOPPING FOR NOW, ending on a cliffhanger |
| `/gm world` | OFF-SCREEN DEVELOPMENTS (does not stop play) |
| `/gm world cliffhanger`, `/gm cliffhanger world` | OFF-SCREEN DEVELOPMENTS first, then STOPPING FOR NOW on a cliffhanger |

---

## CAMPAIGN SELECTION

**Always show the campaign menu first,** made from `bash tools/gm-campaign.sh list`: the saved campaigns as a numbered list (campaign; character with race, role and level; where they are), the active one marked, and NEW ADVENTURE as the last number. No fenced boxes; phone-friendly. Wait for the player's number:

- **a campaign:** `bash tools/gm-campaign.sh switch <name>`, then CONTINUE CAMPAIGN;
- **NEW ADVENTURE:** NEW CAMPAIGN.

---

## NEW CAMPAIGN

Two questions make a new campaign; ask them in plain text, numbered, phone-friendly.

**1. How do we make the world?**
1. **Together:** a conversation about premise, tone, voice and the world's own systems, then you build it and the player approves it. → `/new-game`
2. **From one sentence:** the player gives one sentence ("a drowned arcology where the rich live on the roof"), you build the setting and lore from it without further questions. The repo's rules only: no rules of its own but `Standing`, which every world has, unless the player asks for some. → `/new-game`, QUICK WORLD
3. **From a book:** a PDF, book or module the player provides. → `/import`

**2. How do we make the character?** Their own, or one of six roles from this world (from a book: someone the book has); their trouble, in broad strokes; fast or slow. The `/create-character` interview asks this once the world's frame exists, and before its people do: the cast is built around the character, so none of it is shown before play.

Every path ends the same way: the interview saves the character (`gm-player.sh create`), the people, places and plots around them are made, then `gm-session.sh opening` writes the first scene with the main plot (the character's trouble), its hook, clock and start time.

---

## ENTERING A WORLD

For a world that has no character yet. Ask **one question**, in the world's tone: *"Who are you in this world,
or who did you come to meet?"* The answers: **someone of their own** (a one-line concept),
**a role from this world** (six roles from its factions and trades, never a named person,
in a world made with `/new-game`), or **someone from the book** (a person the book has, in
a world from `/import`). Then run the `/create-character` interview: their trouble, fast
(the default: one complete proposal) or slow (entry by entry), and save with
`gm-player.sh create` (`--canon "<NPC>"` for someone from the book). Don't interrogate a
player who wants to start playing.

`create` refuses to overwrite a campaign that already has a PC (it names who is sitting
there). That refusal means you asked the question at the wrong moment: check before
you offer. If the player really is handing the story to someone new, add `--replace`, which
archives the outgoing sheet to `fallen/` first.

**After identity, before you open the scene, ask where/when they want to start.** Offer a
fitting default (an iconic opening for this world/character) but make it plain they can name
their own: a specific location, a particular scene, or a point in the timeline. Build the
opening around **that** start and write it in one call: `bash tools/gm-session.sh opening <<'EOF'`, the JSON, a line `EOF`
(the place, its exits, the people there and what the character knows of them, the main plot (the character's trouble) and its hook,
the premise and secrets, the opponent's clock, the start time; the fields and an example: `/new-game`, Phase E,
in `.claude/commands/new-game.md`). Then narrate the first scene from what it prints: open on the
scene itself, not on an overview of the world.

---

## CONTINUE CAMPAIGN

Complete steps 1 to 3 before presenting the scene.

### Step 1: The brief
```bash
bash tools/gm-session.sh context
```
It has a fight that is on, the plots (with their clocks, the consequences to play out or to recognise, and secrets), the character, the world's rules, the newest facts, the scene, location and time. Read and internalize ALL of it.

The brief's LATEST lists the newest facts not shown above it. For more, filter, usually by two things: `bash tools/gm-note.sh find --about "npc:<who>" --at "<where>"`, or `--plot "<plot>"`, `--held-by "<who>"`; `gm-note.sh show <id>` for one in full. Never read `facts.json` or the other campaign files yourself.

**If there is no character yet,** don't narrate a scene into a void: go to ENTERING A WORLD
above, ask the one question, then come back and finish these steps.

### Step 2: Where the story stands
The brief's location, time, plots and facts are the truth: every move, time step and fact
is recorded as it happens. A plot's "stands" is one sentence the GM wrote when it last
moved, so it can be older than the plot's latest facts: the brief's LATEST shows them. If something still doesn't add up, ask the player out of character before
narrating (`CLAUDE.md` → Scene context).

### Step 3: Who is in the scene
The brief's THE SCENE shows the place and everyone in it as cards. The scene list (who is
actually here) decides who learns what is said, and whose cards are shown. It starts empty
after a move. If the cliffhanger has someone with the character, enter them:
`bash tools/gm-scene.sh enter "<name>"...` (it prints their card).

When a card isn't enough, `bash tools/gm-npc.sh show "<name>"` has the whole sheet.

### In a campaign made from a book

`gm-session.sh context` ends with the passages of the book closest to the place, and `move`, on the first visit to a place, with its chapter too. They are for **your eyes only**: ground the scene in their details, their tone and the way their people talk, in your own words. **Never paste a passage into the narration.**

### Present the scene

Show where they are, who is present, and what is happening. If anything there can carry news, let some in: `bash tools/gm-news.sh read 2` (`CLAUDE.md` → The living world). End with the header (`bash tools/gm-session.sh header`, as every reply in play). No fenced boxes; phone-friendly.

During a fight, convey who is acting, each enemy's state (wounded, disabled parts, out), and the result. When loot lands, convey what was found and its worth (persist first).

---

## PLAY

From here on, every turn follows `CLAUDE.md`: the core loop, the dice, persistence and the
output format.

---

## STOPPING FOR NOW

When the player says they're done, or types `/gm end`: **record what is, invent nothing.**
Everything that happened is on disk already (persist before narrating). What is left:

- **For each plot that moved,** rewrite where it stands, one sentence for the whole state
  or its major turns, not every detail: `bash tools/gm-plot.sh stands "<plot>" "<…>"`.
  It prints the plot's goal: one that was reached or lost ended the plot, `gm-plot.sh
  complete|fail "<plot>" "<what came of it>" [--next "<plot>"]` (an achievement, if the
  character brought it about).
- **Stop where the story is.** If the player stopped mid-action, that is where the next
  time begins: no new events, twists, arrivals or reveals, and no off-screen developments.
- **The people go on living:** ask the actors of those in the scene, and of the companions, what
  they want now (`CLAUDE.md` → Actors). `bash tools/gm-npc.sh aim` lists what everyone is after,
  and who has been through something since. If it ends with a `[DO]` line, people have come into the
  story who have nothing of their own yet: ask the agent `secret-keeper` as it says.
- **The place where you stop** is on record as it is now, since the next time starts from its
  description: `bash tools/gm-location.sh describe "<place>" --add "<one detail>"`, or all of it anew.
- **`/gm cliffhanger`:** the same, but you may close on a real new development: a twist,
  an arrival, a reveal. Persist it properly (a fact, a consequence, a plot's `stands`), so
  the next time treats it as established.

Tell the player where the story rests: who is where, and that it is all recorded. No fenced boxes; phone-friendly.
This confirmation is for the player, so the fourth wall holds (`CLAUDE.md` → Dice): tell only
what the character knows. Never mention threat clocks, due times, pending consequences or
anything still to come ("the priests come for Ishbel at 16:30" is the GM's knowledge). A
portent that has already happened in play may be recalled ("something on Level 18 scraped,
then went still"). No numbers: no wound counts, rolls or difficulties ("the knee is wrenched",
not "1 wound").

---

## OFF-SCREEN DEVELOPMENTS

**Invoked via:** `/gm world`. Only when the player asks; never on your own, and never as part of a plain `/gm end`.

The world moves while the character is away or resting: the end of a session, a long rest, a week in hiding. **First the factions take a turn** (if the campaign has factions), **then** the people.

### The factions' turn

Load `gm-factions`, then `bash tools/gm-faction.sh joker`: every faction owes a turn now, and the output says whom to ask and how they are played.

### The people

Then propose a few SMALL developments grounded in the plots, clocks, consequences and what people are after (`bash tools/gm-npc.sh aim`; where it matters, ask someone's actor: "What do you do until then?"). Each development is something that **has happened** off-screen, so it is always a fact. If it also sets something in motion, add a consequence with a real trigger (who or where it waits for), and/or a clock for a time limit. What is only going to happen, with nothing that has happened behind it yet (the Board raises its toll next week), is no development: add it after the tick with `gm-consequence.sh add`, with `--fact` to commit to the fact it will be:

```bash
bash tools/gm-session.sh world-tick <<'EOF'
[
  {"fact": "Meridian has posted foreclosure notices across Level 40."},
  {"fact": "Dekker has hired a tracker who hunts the grey sleeve.",
   "consequence": {"text": "The tracker finds Fearghas",
                   "triggers": [{"type": "on_location", "match": "Old Iron's Yard"}]},
   "plot": "Vey Inheritance",
   "clock": {"name": "Tracker", "text": "The tracker closes in", "segments": 3, "due_in": "3d",
             "consequence": "The tracker finds Fearghas"}}
]
EOF
```

`fact` is what happened, one line; the rest is optional. `holders` is who knows it, starting with whoever did it or saw it; without it nobody does, for what nobody knows yet. `gm-session.sh world-tick --help` explains every field (`about`, `at`, a cover story or a planted lie, the plot, the clock, the consequence and its triggers).

It applies all of them (warns if more than 3). If any part is invalid, nothing from the tick is kept: fix it and send the whole list again. Afterwards it lists the consequences waiting on an event: if a development fulfils one, fire it (`gm-consequence.sh fire <id> --by <fact id>`). `gm-session.sh world-tick-rollback` undoes the last tick: its facts, consequences and clocks. Tell the player only what the character could know, or nothing, and let the rest surface in play. `/gm world` does not end the session; with `cliffhanger` as well, end the session on a cliffhanger afterwards.

---

## CHARACTER DISPLAY

**Invoked via:** `/gm character`

Run `bash tools/gm-player.sh show` and `bash tools/gm-body.sh show`, and present the finished sheet clearly, phone-friendly: name, level, race, role, background, attributes (as die sizes), skills, luck, traits, perks, the world's own rules the character holds, the body picture with its notes, armor and cyberware, features, credits, and inventory. No fenced boxes.

If there is no character yet, don't print a sheet: ask the one question (ENTERING A WORLD)
and run the `/create-character` interview.
