# The world bible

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

## What a world plays with

The rules are the same for every world. What only some worlds have comes in **packages**, and the bible
lists those of this one (`packages`, `lib/packages.py`):

- a **world** (`world-dystopia`, `world-medieval`): its people and enemies, its gear, and the skills that only
  such a world has. One at most.
- a **magic** (`magic-elements`): how magic works, and its skills. One at most, since two ways of magic with rules of
  their own don't go together. What it costs is not in it: that is [a rule of the world's own](world-rules.md), agreed
  when the world is made.
- **systems** (`system-machines`, `system-firearms`, `system-vehicles`, `system-chrome`, `system-netrunning`):
  something one can do that needs skills or numbers of its own. As many as the world really has.

Cyberpunk is the dystopia and all systems, and with magic it is something like Shadowrun. A gangster story takes
machines, firearms and vehicles, sword and sorcery the medieval world. What no package has is made for the world:
a craft, or a magic that is one narrow art, as a skill of its own (`gm-skill.sh add`). A bible that doesn't say is a
cyberpunk world's.

**Magic by elements** is Fire, Water, Earth, Air, Life, Spirit and Death, each a skill like any other. There is no list of
spells: you say what you want to happen and how you go about it, and the GM judges its size, from what one hand
could do up to a wonder. The rest is a roll, against a difficulty or against whoever resists, and what comes of it
lands where everything lands: a wound, a condition, a gate that bursts, a contest over several rolls. Another
magic (a book of spells, each with its text) would be another package.

**Netrunning** is a game of its own inside the game: [runs through computer systems](netrunning.md).

Each package is a skill of the GM's (`.claude/skills/`), which it loads as a session starts. The scripts read from it
which skills there are and which example enemies, so a roll with Handguns is refused in a world without
firearms. A new package is a new folder: a `SKILL.md` with an index of its skills like that of `gm-skills`, a
section for each, its numbers, and what fits a new character; a `mobs.json` with its enemies, if it has any; and
a line in the table of `/new-game`.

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

`gm-bible.sh review` shows it with the factions and the world's rules. The command files
have the GM wait for the player's answer before building on it; nothing is stored about
the answer.

## Related

- [A new campaign](../flows/new-campaign.md): a world of one's own, or a book's
- [Scene context](scene-context.md): the rest of the brief
