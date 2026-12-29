# /import: a world from a book

`/import <file> [campaign name]`: a PDF, DOCX, TXT or MD. Without a file, show what is in `source-material/`, or ask for one. Without a name, take a short one from the title (`conan`, not the file's name).

**The book is the world.** Nothing is copied out of it in advance but its names; whoever and whatever play comes to is looked up then: `gm-search.sh "<a name or a question>"`, and `gm-lore.sh "<place>"` for the chapter that fits a place. Everything else is made as in `/new-game`, with the book in place of invention: read `.claude/commands/new-game.md` now. What is different stands here.

## 1. The book on the shelf

```bash
bash tools/gm-extract.sh prepare "<file>" "<campaign name>"
bash tools/gm-extract.sh wait
```

`prepare` makes the campaign and switches to it, and the book is indexed in the background: 15 to 30 minutes for a novel on a Raspberry Pi, seconds if an earlier campaign had it. `wait` takes up to 9 minutes; while it says "Still indexing", tell the player in a line how far it is, and run it again. Nothing that searches the book works before. If one of the two fails, stop there.

## 2. Who, and where it begins

Ask both before you build anything, since they decide which pages count, and ask them in the book's tone:
- **Who are you in this world, or whom did you come to meet?** Someone from the book (name a few you have found in it), or a character of their own.
- **Where, or when, do you want to start?** Suggest a fitting scene of the book, and let them name their own: a place, a moment ("the night Bêlit dies"), a point in somebody's life ("before he was king"). You build that start, not the book's first page.

## 3. The bible, the factions, the rules

`/new-game` → B and C 1, after reading large parts of the text: the chapters that carry its voice, from `source/current-document.txt` in the campaign's folder (`bash tools/gm-campaign.sh path`).
- **The sample passages** are the book's own, word for word: one that isn't in it is left out, and the output says so. They keep the book's person and tense; `narration` is the one you will play in.
- **What it plays with** (`packages`) is what the book has: guns, engines, magic of many kinds, or none of it.
- **The factions** are a handful of the book's, with the ties that drive it: the villain's and the hero's, the caravan and the hunt.
- **Rules of its own:** one to three for what the book's world runs on (a menace that grows, a price for sorcery, a city's patience). Load `gm-rules`.

The player approves it, as there.

## 4. The names

The names the book has, as bare records, so that you reach for Yara, the Elephant Tower and Yag-kosha instead of inventing others. A record with a name and a line is a sketch, filled in when play gets there: no full sheets, no stats.

Spawn the agent `index-extractor` over the pieces of the text (`chunks/` in the campaign's folder), **six agents at most:** one kind each (`npcs`, `locations`, `items` or `monsters`), with the pieces it is to read. Each answers with a list of names, one sentence to each. Merge the lists, then make the records, places first:

```bash
bash tools/gm-location.sh add "<place>" "<where it is>" --exit "<the place it lies next to>" "<how one gets there>"
bash tools/gm-npc.sh create "<Name>" --background "<the sentence>" --location "<where they are usually found>" --alias "<short name>"
bash tools/gm-mob.sh add "<creature>" --note "<the sentence>"
bash tools/gm-glossary.sh add "<item, or a word of the book's>" "<the sentence>"
```

If a name is refused because it is close to another, the book may have two names for one: `gm-npc.sh alias`.

## 5. What each faction is after

`/new-game` → C 3. If the book tells a faction's plan, you hand it in: `bash tools/gm-faction.sh plan "<faction>"` (`--help` has the fields). The others make theirs themselves.

## 6. The character and the first scene

`/create-character`, with the answer they gave you (`--canon "<NPC>"` for someone from the book). Then read the book for the start they picked:

```bash
bash tools/gm-search.sh "<the scene, or who is in it>" -n 8
bash tools/gm-lore.sh "<place>" --important
```

Build only that, `/new-game` → E: one place to stand in, the exits one can see from there, the two to four who are in it.
- **What is a sketch already** gets what it lacks: `gm-location.sh describe`, `gm-npc.sh set`.
- **The people speak as in the book:** read what it says of each before you write their `voice` (`gm-npc.sh show "<Name>"` ends with it).
- **Someone from the book** has their people, their trouble and their opponent in the book: the clock is its looming danger (Yara's sorcery, the caravan that leaves the city). A character of their own gets people of their own, too.
