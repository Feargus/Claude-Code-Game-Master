# /import — Step into a book

The book **is** the adventure. Index it. Ask who they came to be. Open that page.
Do not scrape Hyboria into a wiki first.

The dream: a holodeck door and a 1983 D&D table. Someone they love is already in
the room. The rest of the book stays on the GM's chair until play walks toward it.

## Usage

```
/import <file-path> [campaign-name]
```

**Arguments:**
- `file-path` — PDF, DOCX, TXT, or MD
- `campaign-name` — optional (defaults to a sane name, never the OceanofPDF filename)

---

## Step 1: Get the file

If arguments weren't provided, check `source-material/`:

```bash
ls -la source-material/ 2>/dev/null | grep -E '\.(pdf|docx|txt|md)$'
```

List what you found, or ask them to drop a file / paste a path. Then ask for a
campaign name (or pick a short one from the title — `conan`, not the dump filename).

---

## Step 2: Put the book on the shelf

This is the only expensive, once-per-book step. Local embeddings. No LLM census.

```
Reading the book and putting it on the shelf...
```

```bash
bash tools/gm-extract.sh prepare "<file-path>" "<campaign-name>"

# REQUIRED here — every RAG read resolves against the ACTIVE campaign.
bash tools/gm-campaign.sh switch "<campaign-name>" || exit 1
CAMPAIGN_DIR=$(bash tools/gm-campaign.sh path)
```

**If this block exits non-zero, STOP.** Do not draft a bible. Do not build a stage.

Then wait until the book is indexed. It is indexed in the background (about 15 to 30
minutes for a novel on a Raspberry Pi; seconds if this book was indexed for an earlier
campaign), and nothing that searches it runs before:

```bash
bash tools/gm-extract.sh wait "<campaign-name>"
```

It waits up to 9 minutes. While it says "Still indexing", tell the player how far it is
in a line, and run it again; go on only when it says the book is indexed.

The book is now searchable. That is enough of a "world" to start.

---

## Step 3: The door, not the gazetteer

Do **not** launch extractor agents yet (they only list the book's names, Step 5). Do **not** preview entity counts. Do **not**
ask "what should I extract?"

Ask, in the book's tone:

**Who are you in this world — or who did you come to meet?**

Two doors (same as `/gm` identity-first):

- someone from the book (name a few you can actually find via RAG — Conan, Bêlit, Valeria…)
- someone of their own

The `/create-character` interview (Step 6) also asks their trouble, in broad strokes
("owes money", "is in hiding"): it becomes the main plot. Someone from the book brings
theirs from the book.

They came for the fantasy of talking to a favorite character. Spend the spike on
that, not on ability scores and not on a loading screen.

Then, before you build the stage, ask **one more** question — where/when they want
to begin:

**Where — or when — do you want to start?** Offer a fitting default (an iconic
opening scene for this book/character) but make it plain they can name their own:
a specific location, a particular moment or scene from the source, or a point in
the character's timeline ("the night Bêlit dies," "before he was king," "the sack
of such-and-such city"). Build Step 6's stage around **that** start, not the
book's default first page.

---

## Step 4: World identity (tone, not inventory)

Draft the bible and voice so the holodeck *sounds* like the book.
This is identity. It is not a census.

Read large spans of `current-document.txt` (the chapters that carry the world's
voice), then write the bible. The command checks it, saves it and says what it still
lacks; given again with some of the fields, it changes only those.

```bash
bash tools/gm-bible.sh write <<'EOF'
{
  "name": "<World/Book Name>",
  "premise": "<the book's world in two to four sentences: where it is, who lives there, how much magic or chrome there is>",
  "genre_bend": "<what sets it apart from others of its genre, in a sentence or two>",
  "tone": "...",
  "themes": ["..."],
  "voice": {
    "narration": "second person, present tense",
    "style": "...",
    "sample_passages": ["<verbatim 1>", "<verbatim 2>"]
  },
  "currency": "<the book's word for its money, plural: 'gold pieces', 'marks'>"
}
EOF
```

The sample passages are verbatim excerpts only: one that isn't in the book word for word
is left out, and the output says so. They keep the book's person and tense; `narration`
is yours, the person and tense of every reply: second person, present tense, unless the
player asked for another.

The factions are records of their own, not part of the bible (`gm-faction.sh create
"Thieves of the Maul" --id thieves --kind "guild" --description "…" --impulses "…"
--values "…"`, then `--id yara` for the Priesthood of Yara), and so are their ties
(`gm-faction.sh tie yara thieves "preys on them"`, `gm-faction.sh tie thieves yara
"fears them"`).

Keep them a **handful**, not a gazetteer — but **wire 2–4 ties** (a tension between two
factions). Factions with no ties are a cast list, not a world; a couple of real
relationships (the villain's faction vs the player's, the caravan vs the hunt)
pay off in every scene. Do not build a full relationship map.

Then give the factions their power and relations as the book has them: `/new-game`'s Phase C
step 2 (`.claude/commands/new-game.md`). Unset, every faction has 3 in each power and 0 with
every other, which makes them all alike.

Attributes are always the nine from `gm-skills`, actions are skill contests, and growth is `gm-growth`'s.

**The book's own rules.** Load the `gm-rules` skill. Model what the book's world
runs on (a menace that grows, a price for sorcery, a city's patience) with its
building blocks: one to three rules, each a plain sentence for the player with its
cases (`gm-rules`, "Cases: how a rule is judged"), which the player approves with the
bible. Then write them:

```bash
bash tools/gm-rule.sh define <<'EOF'
[{"name": "Menace", "block": "counter", "held_by": "player", "range": [0, 6],
  "summary": "How much the city has come to fear the character.",
  "when": "+1 for each killing seen in public, +2 for a noble's.",
  "cases": [{"case": "The character knifes a cutpurse in a crowded market", "then": "+1"},
            {"case": "The character kills a guard in an empty alley, unseen", "then": "no change: nobody saw it"},
            {"case": "The character hangs a count from the city gate", "then": "+2: a noble's, in public"}],
  "results": [{"from": 3, "text": "Men step aside for the character; nobody meets their eye."},
              {"from": 6, "text": "The city turns out to hunt them."}]}]
EOF
bash tools/gm-rule.sh plain <<'EOF'
<a rule line that is no mechanic: prices, customs>
EOF
bash tools/gm-rule.sh list
```

Then show the player the world, with its factions and rules:

```bash
bash tools/gm-bible.sh review
```

Ask them: **looks right — play it** / **change something**. Go on only after they say so.

---

## Step 5: The book's people, places, creatures and things (sketches, NOT a census)

A light roster of the named things that actually exist in this book, so the GM
reaches for real names (Yara, the Elephant Tower, Yag-kosha) instead of inventing
generic ones. Each becomes a bare record, a sketch filled in when play walks
toward it: a name with only a sketch means not on stage yet. No full records, no stats.

Spawn the `index-extractor` agent over the campaign's chunk files
(`chunks/chunk_NNN.txt`) — **hard cap 6 agents, and state that 6-agent cap INSIDE
each prompt**. Give each one kind (`npcs`, `locations`, `items` or `monsters`) and
the chunks to read (split a long book's chunks between agents of the same kind).
Each answers with a JSON list of `{name, note}`, the note ONE sentence, named
things only. Merge the lists by name, then make one record per entry, places first:

```bash
bash tools/gm-location.sh add "<place>" "<where it is, from the book>" --exit "<the place it lies next to>" "<how one gets there>"   # bare: described before it is narrated
bash tools/gm-npc.sh create "<Name>" --background "<the note>" --location "<place>" --alias "<short name>" # a sketch
bash tools/gm-mob.sh add "<creature>" --note "<the note>"                         # stats before it is fought
bash tools/gm-glossary.sh add "<item or term>" "<the note>"                       # relics, institutions, the book's words
```

A name close to one already made is refused: give the existing record an alias
(`gm-npc.sh alias`) if the book uses both names for one person.
**Every person needs a way back into the story on its own:** a usual place
(`--location`, a bare place is fine: the location card lists them as "usually
found here" whenever the story goes there), or a part in the opponent's clock or in a
consequence. A sketch tied only to "when they are in the scene" is forgotten,
since nothing brings them into the scene.

Also put the book's own words (the voice's terms) into the glossary, one line each.

**What each faction is after.** A faction whose plan the book tells gets it from you,
`bash tools/gm-faction.sh plan "<faction>"` (`--help` has the fields). Ask the agent `faction` once for
each of the others, all in one message, with "You decide for <Name>." and nothing more, and wait.

---

## Step 6: The character and the STAGE — only this room

Create the character first: the `/create-character` interview, with the answer to who they
are (someone from the book, or their own concept), fast or slow as the player chooses. Save with
`bash tools/gm-player.sh create` with the JSON after it (`<<'EOF'`, the JSON, a line `EOF`), adding `--canon "<NPC name>"` for someone from
the book; if that person has no record yet, they get one first (`gm-npc.sh create`, from what the book says).

Then read the book for **the start they picked,** and build that. Persist nothing else. A stage is:

- **1 location** you can stand in (a room, a deck, an alley — not a kingdom)
- **2–4 exits** you can see from here (names + connections; do not fully build the destinations)
- **2–4 people** in this room
- **0–2 objects** in hand or in reach
- **1 problem** that will not wait until morning

```bash
bash tools/gm-search.sh "<character or opening scene>" -n 8
bash tools/gm-lore.sh "<place>" --important
```

**Make it as `/new-game` does in Phase E** (`.claude/commands/new-game.md`), its steps 1 to 8 with their
commands, one after the other, with the book in place of invention: when it starts (you have asked
already), `Standing`, the place, the people, the main plot, the premise and the secrets, the opponent's
clock, and what the agents add. Until the story begins nobody is there to learn anything: a fact is
known to nobody unless you say who knows it. With a book:

- **What the roster has already** gets what it lacks: `gm-location.sh describe`, `gm-npc.sh set`.
- **The people in this room** speak as they do in the book: read what it says of each before
  writing their `voice` (`gm-npc.sh show "<Name>"` ends with it).
- **A character of their own** gets people of their own (a friend, someone they owe, a rival: from
  their background and trouble) and places; someone from the book has theirs in the book.
- **The opponent's clock** is the book's looming danger (Yara's sorcery, the caravan fleeing the
  city, the cult's ritual): one, not a gazetteer of doom. A stage without it is inert.

---

## Step 7: Open the door

```bash
bash tools/gm-session.sh begin "<place>" "<who is there>"...
```

The character comes into the room, last of all. If anything is missing, it says all of it, and
nothing has begun; otherwise it prints the scene, with the passages of the book that fit it.

Narrate the room. Let them talk. One beat. The book is right there — `gm-search.sh`
when someone new walks on, `gm-lore.sh` for a place. Persist that one new face
or place, then keep playing.

The campaign JSON is a journal of where you've been. Grow it from the table.

---

## Done

```
The book is on the shelf. The door is open.
```

Hand off to `/gm`. Do not present a second menu. Identity already happened.
