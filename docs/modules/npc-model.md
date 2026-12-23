# The NPC model

*Not rewritten yet: some details may be out of date (the code decides).*

An NPC in `npcs.json` is four things stacked on one key: a description, an **inner life**,
a **voice**, and — if promoted — a full **character sheet**. The stacking is additive by
design, so an NPC extracted from a book with nothing but a name still loads.

## Inner life defaults

`INNER_LIFE_FIELDS = ('goal', 'current_mood', 'voice', 'bonds')`, all optional,
all defaulted on read (`current_mood` → `'neutral'`). `current_mood` persists across
sessions — an NPC you angered stays angry.

There is no `secret` field any more (2026-11-07): what an NPC hides is a fact with the NPC
as its only holder, shown under them in the brief and marked `[HIDDEN FROM PLAYER]`.

## Party members carry a second sheet, in a different shape

Promote copies existing combat stats into the party sheet when the NPC has them
(written by the GM); defaults apply only to a
genuinely statless NPC, and the output says which. Note what this is **not**: it is a
nested sheet on the NPC record, not the flat top-level shape the PC uses
(see [player character](player-character.md)). The two never converge except in
`gm-player.sh become`, which copies a party sheet into `character.json` and flattens it.

`demote_from_party_member` keeps the `character_sheet` — history is preserved, only the
flag flips. Party membership is also what makes an NPC count as *present* everywhere,
regardless of location tags (`lib/consequence_manager.py:263`).

## Combat stats are written by the GM

Extracted NPCs carry no game numbers. When an NPC needs to roll, the GM gives them
`stats` (the nine attributes as die sizes), `skills` and `wounds` in `npcs.json`, scaled
by `.claude/skills/gm-skills/mobs.json`. The skill contest refuses an NPC without stats
and says so. (The old `npc_stats.py`, which assigned D&D HP/CR tiers, is gone.)

## Location tags: one field, since 2026-08-13

`tags.locations` is the only location field — the legacy `location_tags` split was
unified (`lib/tag_unify.py`, run at import normalize). Campaigns imported before then
need the one-time `gm-npc.sh unify-tags`; see
the tag-split gotcha.

## Related

- [Entity graph](entity-graph.md) — how NPC names resolve despite drift
- [Book search](rag-stack.md) — what the book says of someone, at the end of `gm-npc.sh show`
