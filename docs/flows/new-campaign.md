# A new campaign

`/gm` → NEW ADVENTURE asks how the world comes about, and whom you want to play, if you know already.
There are two ways to a world, and most of the steps are the same:

- **A world of your own** (`/new-game`), made together step by step, or by the GM from one sentence.
- **A world from a book** (`/import`): a novel or an adventure module, as PDF, Word, Markdown or text.

## Only what play reaches

The records of a campaign are a diary, not an encyclopedia. They hold who you are, where you have
been, whom you have met and what you owe. So nobody lays out the whole city in advance. What the first
evening needs is made before it, and the rest when the story gets there.

Somebody or something only named so far is a **sketch**: a name and a line, filled in when play
reaches it. A place needs a description before the party can go there.

## The steps

| Step | What is made |
|---|---|
| A. The questions | Premise, tone, magic or tech, the kind of place, what sets this world apart, whose prose it is told in, person and tense, rules of its own. Only if you make it together. |
| B. The bible and the factions | [What the world is, how it is told and what it plays with](../modules/world-bible.md), and three to five [factions](../modules/factions.md) with their ties. You approve it. |
| C. The frame | [The world's own rules](../modules/world-rules.md), districts and landmarks. Then each faction makes its first plan. |
| D. The character | [The interview](onboarding-and-death.md), with the trouble they are in. |
| E. The character's world | Where and when it begins, what each faction knows of them, their places and their people, the main plot (which is their trouble), and what is hidden. Then the agents add secrets, ties, the news and crossings, and the factions judge the character. |
| Begin | The character walks into the first scene (`gm-session.sh begin`). |

- **The world first, the character last.** The factions are after something before there is a character,
  so the world doesn't turn around them. And until the story begins the character is nowhere: nobody
  is there to learn anything, so no secret slips to them by accident.
- **Everything is made with the commands of play,** one after the other. A mistake costs one command, and a
  beginning that was interrupted goes on where it stopped. `begin` (`lib/begin.py`) names everything
  that is still missing, and so does the brief of a campaign that hasn't begun.
- **What makes a world its own.** Any model asked for "a fantasy world" invents the same one. Three
  things work against that: what sets the world apart from others of its kind, an author's voice, and
  rules that only this world has. More places and names don't.

## With a book

The book stays the world, and is looked into whenever play needs it. Only its names are taken out
beforehand.

1. **On the shelf.** `gm-extract.sh prepare` takes the text out of the file, cuts it into pieces and has
   them indexed in the background ([book search](../modules/rag-stack.md)). Nothing uses the index before it
   is finished.
2. **Who and where.** You say whom you play and where it begins. A book has more than one first page:
   the young Conan and the king are different stories.
3. **The bible** is written from the book, and its sample passages are the book's own words, checked
   against the text. The factions are a handful of the book's, and so are the rules of its own.
4. **The names** in it: a few agents (`index-extractor`) list people, places and things, a sentence for
   each. They become sketches, so that the GM reaches for the book's people instead of inventing others.
5. **The factions' plans** come from the book where it tells them, else from the factions themselves.
6. **The character and the first scene** are made as above, from the chapters that fit. When somebody new
   walks on later, the GM looks them up in the book first, and the first visit to a place prints its
   chapter.

## Related

- [Who you are, and what follows a death](onboarding-and-death.md)
- [One turn of play](play-turn.md)
