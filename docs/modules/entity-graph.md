# Names and ids

A campaign's files point at each other by name: a fact is about `npc:Auntie Ro`, a plot involves
`location:The Dry Quay`, an exit leads to `The Ledger Hall`. That keeps the files readable, but a
name written a little differently would point at nothing. So every command finds people and places
loosely, stores the exact name, and refuses what it can't find.

## Finding someone by a name

`resolve_entity_name` (`lib/entity_aliases.py`) tries, in this order: the exact name; the same in
another case; an alias; the name without accents, punctuation, brackets and a title in front (`the`,
`lady`, `captain`, …; one that is a word of its own too, like `inspector` or `judge`, only where two
names are left); for a location in a site, its own name, if no other site has one like it; and a title
with an alias ("Commander Feyre"). `lib/world_ids.py` puts ids on top of that (`player`, `npc:`,
`location:`, `faction:`, `street`, `public`), and `here` for the place the character is at. What it
doesn't know is refused, with the close names in the message, so a typo never becomes a new, empty
person. No command looks a name up in another way ([how a command takes its
words](../conventions/tool-wrapper-contract.md#how-a-command-takes-its-words)).

A name that is only a title finds nobody.

## Names in the text of a fact

A new fact's text is searched for the names and aliases on record, and whoever it names is added
to what the fact is `about`. So the GM needn't remember to list them. That works only with the
names the story uses: a name of several words needs a short one as an alias ("Ishbel" for Ishbel
Rue), and an alias must not be a common word or a family name that others share.

## One person, one record

Two records for one person split what is known about them. So a new person or place is refused
when its name is close to an existing one ("Ilse Varga" beside "Director Ilse Varga"), and, once
play has begun, when its description reads like an existing one's (`close_in_meaning` in
`lib/recall.py`). If it is the same one, the new name becomes an alias; if it really is someone
else, `--another` says so.

## Names that never change

Plots, clocks and the world's own rules are called by a short name that is also their id, so it
stays. Factions have a short id beside their name; facts and consequences have a letter and a
number (`f43`, `c12`).

## Related

- [The campaign's files](../schema-reference.md): what points at what
- [What an NPC carries](npc-model.md)
