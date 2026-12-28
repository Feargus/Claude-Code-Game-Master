# The first question, and what follows a death

Two flows with one idea: **the mechanics are not the point, and the player should never have to
do bookkeeping to keep playing.** Entering a world costs one question, dying costs one choice.

## Entry: one question, then the interview

"Who are you in this world?" has three answers: someone of the player's own (a one-line
concept), a role from this world (six offered, never a named person: in a world made with
`/new-game` the cast is built after the character), or someone from the book (an NPC of an
imported book). The interview asks the character's trouble too, which becomes the main
plot. Then the GM runs the `/create-character` interview, the fast way by default: it proposes a complete character
and the player changes what they like. It is not a rules engine: the GM suggests values
(d12 attributes, luck 7, a few skills), the player may choose anything.

The interview is a command, not an agent: an agent runs once and can't ask the player
anything.

The finished interview is saved with **`bash tools/gm-player.sh create [--canon "<NPC>"] [--replace] <<'EOF'`**,
the JSON, then a line `EOF` (`lib/new_character.py`). It fills everything left out
with defaults, checks only what scripts rely on (attribute names and die sizes, zone
names, short names), and puts the new character in their place:

- it **refuses to overwrite a sitting PC**; `--replace` is the explicit hand-off, and it
  archives the outgoing sheet to `fallen/` before writing
- it sets `current_character` in `campaign-overview.json`
- it moves nothing: in a new campaign the character comes into the first scene last of all
  (`gm-session.sh begin`)
- with `--canon`, the character is someone the world has already: their sheet is the base, it
  moves out of `npcs.json`, and what they knew is now known to the player (below)

## Death: persist, narrate, then offer the hand-off

Order matters and is stated in `CLAUDE.md`: persist first, narrate second, menu third.
Offering the menu before the death has landed narratively is the failure mode this
ordering exists to prevent.

1. `gm-player.sh kill --cause "<how>"` marks the character dead, records the death as a fact and
   fires the consequences that waited for it.
2. Narrate the death with weight. **No menu yet.**
3. Offer three ways on: take over a **party member**, make a **new character**, or step in as
   **someone this world has already**. All three run the `/create-character` interview and end in
   `gm-player.sh create --replace`, the first and the last with `--canon "<NPC>"`.
4. Say in the story how it passes to them, and play on.

That hand-off is the only way on: death moves the story to someone else and is not undone. The
GM's instructions for it are the skill `gm-death`. See [the character](../modules/player-character.md).

## What each of them knows moves with them

Facts and consequences name people by id, and whoever is played is `player`. So when the story
passes on, the ids follow the people, not the seat (`lib/handover.py`):

- **The character before** becomes an NPC with their sheet and everything they knew; what was
  known about `player`, and what waited for `player`, is now about and waits for them. Their old
  sheet is also kept in `fallen/`.
- **Someone the world had already** (`--canon`) turns from `npc:<name>` into `player`: what they
  knew, the player's character knows now.
- **A new character** knows only what the GM tells them, what they were there for too (`gm-note.sh tell`).

Nothing is deleted, so the world can go on speaking of the dead, mourning, looting and avenging them.

## Related

- [The character](../modules/player-character.md)
- [What an NPC carries](../modules/npc-model.md)
