# Importing a book

*Not rewritten yet: some details may be out of date (the code decides).*

`/import` puts a book on the GM's chair and opens a door. It does not finish a
database of the book. The invariant lives in [the dream](../conventions/the-dream.md):
the campaign file is a journal; the book is the world.

## The shape

1. **The book on the shelf.** `gm-extract.sh prepare` takes the text out of the file, cuts it
   into pieces, has them indexed in the background, and makes the campaign the active one, so
   that every later look into the book (`gm-search.sh`, `gm-lore.sh`) finds this one.
2. **The door.** Ask who they are, or who they came to meet. Do not preview
   entity counts. Do not run the extractors *as a census* (full records) — their
   one sanctioned use is a light list of the names in it, a sentence each (`/import` → 4).
3. **World identity.** Bible → the book's own rules (`gm-rules`) → voice. Tone
   and how the holodeck *sounds*. Horizon names, not a gazetteer. The player
   approves it before anything is built on it.
4. **What the factions are after,** once the book's places and people are on record as
   sketches: from the book where it says so, else from an agent each.
5. **The stage.** The `/create-character` interview (`gm-player.sh create`), then one
   room, the exits you can see, the people in it, and a plot with a problem that will not
   wait, made step by step as in [a world of one's own](author-a-world.md); last
   `gm-session.sh begin`. Still not a fake session.
6. **Play.** When someone new walks on, search the book for them, then
   `gm-npc.sh create`, then narrate. The first visit to a place prints its chapter.

## Why identity precedes the stage

A book has more than one first page. King-era Conan and corsair-era Conan are
different rooms. Spine-position-1 as a universal opening is a lie. The
protagonist picks the page; the stage is built from that page.

## World identity is not inventory

The bible (`gm-bible.sh write`) says what the book's world is and how it sounds: premise,
genre bend, tone, themes and voice. The model writes them; the sample passages are the
book's own words, checked against `current-document.txt`. A *handful* of factions are
records of their own. The attributes and growth are always this game's; the book's own
rules are written into `ruleset.json` with `gm-rule.sh define`.

## Where an import goes wrong

- A punctuated campaign name splitting across two directories: every name goes
  through `CampaignManager._slugify` (a new one) or `_resolve_in` (one that exists),
  which never give an empty name or a folder outside `campaigns/`.
- Agents validating against a live campaign file — see
  extraction vs runtime schema
  (legacy extractors only).
- Silent entity loss at a merge — see
  wrapped vs unwrapped (legacy).

## Related

- [The dream](../conventions/the-dream.md)
- [Book search](../modules/rag-stack.md) — what `prepare` builds
- [Authoring a world](author-a-world.md) — a world of one's own
