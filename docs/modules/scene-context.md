# What the GM is shown

The GM doesn't have to remember a campaign, nor to ask for the right thing. The scripts hand it what it needs:
the whole at the start of a session (the brief), and what belongs to a scene whenever the scene changes
(the cards).

## The brief

`gm-session.sh context` (`lib/brief.py`), read once at the start. It is ordered by plots, because what matters
is what belongs to one:

1. **Where and when,** and the fight, if one is on.
2. **Every open plot,** the most pressing first: where it stands, in a sentence; its clocks; what waits for a
   recorded fact; and what the character doesn't know of it, with who knows each. The secrets are what the GM
   must not forget, and couldn't look for without knowing that they are there. After that, what belongs to no
   plot.
3. **The character and their companions,** and what the character gets wrong, with the truth beside it.
4. **The world:** what was agreed when it was made, its own rules with their values, what the factions owe,
   and the voice it is told in.
5. **The scene:** the cards of the place and of everyone there.
6. **The newest facts** that haven't been shown yet.

In between stand the `[DO]` lines: what is owed now, such as an agent to ask.

## The cards

They come with the commands that change the scene (`lib/cards.py`), and `gm-scene.sh` alone shows them all.

- **A place:** what it is like, its exits, which factions are there and who has eyes, who is usually found
  there, which plots touch it, and the facts that fit it best: what the character knows, and what they don't.
- **A person:** who they are and how they look, how they regard the character, what they are after now, what
  they know that the character doesn't, and what they get wrong. How they talk and what drives them only
  [their actor](npc-model.md#their-own-view) reads.

Which facts fit best is judged [by meaning](campaign-memory.md): closest to the place, to what has just
happened there, and to its plots. A fact is printed once and then only named by its id, and never cut short.
Of a [sealed](factions.md#what-really-happened-is-sealed) fact the GM sees only that it is there and who knows
it.

## Who is here

Only the scene list decides who is present (`gm-scene.sh enter` and `leave`): whose card is shown, who learns
what is said, and what happens. Companions are always there. Where somebody is *usually* found is only a hint
on the place's card. A move leaves everyone behind, unless they come along (`--together`).

Somebody can hear a scene without being in it: a bug, a tapped line, eyes in a public place
(`gm-scene.sh listen`). They learn what is recorded there until the party moves on.

## The line at the end of a reply

`gm-session.sh header` (`lib/header.py`) makes it from the records: place, date and time, the values of the
world's own rules that you may see, money, and the worst wound. The GM copies it.
