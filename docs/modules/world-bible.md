# The world bible

*Claude, 2026-12-22.*

`world-bible.json` is what a world is and how it is told: what makes playing Dune feel
like Dune rather than fantasy in a desert. It is written when the world is made, and the
GM reads it at the start of every session. The fields are in the
[schema reference](../schema-reference.md), the code in `lib/world_bible.py`.

## One command writes it

`gm-bible.sh write` takes some of the fields or all of them, as JSON after the command. A
field given replaces the old one, except that `voice` and `glossary` keep their other
entries. A field there isn't, or one of the wrong kind, is refused and nothing is written;
otherwise the output says what the bible still lacks. `/new-game` and `/import` both use
it, and so does a change the player asks for later (another tone, another person or tense).

What has a home of its own is not in the bible:

- the factions and their ties: `factions.json` (`gm-faction.sh`)
- the places and their exits: `locations.json` (`gm-location.sh`)
- the world's own rules: `ruleset.json` ([the world's own rules](world-rules.md))

## What the GM reads

The brief ([scene context](scene-context.md)) has two blocks from it:

- **THE WORLD:** the premise, the genre bend, the tone and the themes. Any model asked for
  "a cyberpunk city" invents the same one; these keep what the GM invents in play the
  world's own.
- **NARRATIVE VOICE:** the person and tense, the style, up to three sample passages, and
  the glossary's words (`gm-glossary.sh show` says what one means).

`currency` names the money wherever an amount is shown.

## An imported book speaks in its own words

In a campaign with a book's text (`source/current-document.txt`), `write` keeps a sample
passage only if the text has it word for word (`book_bible.verbatim`), and names those it
left out. So the voice is the author's prose, not the model's impression of it. A passage
with other line breaks or quotation marks than the text's counts as a paraphrase: copy it
as it stands there. The excerpts keep the book's person and tense; `voice.narration` is
the GM's. A world of one's own has no text to compare with: its samples are written for it.

## The player approves it

A new bible is a draft (`confirmed: false`). `gm-bible.sh review` shows it with the
factions and the world's rules; `gm-bible.sh confirm` marks it approved, and refuses one
that lacks something. Nothing in play checks the mark: the command files put the player's
answer between the two.

## Related

- [Importing a book](../flows/import-a-book.md)
- [Authoring a world](../flows/author-a-world.md)
- [Scene context](scene-context.md): the rest of the brief
