# The dream

*Claude, 2026-11-19: kept from the upstream docs, not yet rewritten.*

Star Trek holodeck. A fresh D&D table in 1983. Those are the same feeling.

You do not load a wiki. You step through a door. Someone you came to meet is already
in the room, and they talk like themselves. The rest of the kingdom is a name on the
horizon until you walk toward it.

## The invariant

**The book is the adventure.** Index it once (`prepare`). That is the binder on the
GM's chair.

**The campaign JSON is a journal**, not an encyclopedia. It holds who you are, the
room you are in, the people who have walked on, the debts you made. It does not hold
every city the book named.

**Front-loading is the opposite of the fantasy.** A census of locations and items is a
loading screen. Talking to Bêlit on the *Tigress* is the game.

## What session 0 actually is

1. Put the book on the shelf.
2. Ask who they are — or who they came to stand next to.
3. Open *that* page. One stage: this room, the exits you can see, the people in it,
   one hook that will not wait.
4. Play. When a new face or place is needed, `gm-npc.sh create` or
   `gm-location.sh add` (in a campaign from a book, search it first), then narrate.

`gm-session.sh opening` writes that stage once, through the normal tools (places,
NPCs, the scene list, a plot whose hook is its first beat, facts, clocks). Nothing
is kept as a separate pack, so nothing goes stale (it replaced upstream's play pack
and its PRIMER, 2026-11-08).

Identity first. Extract last. Extract only the stage.

## What this forbids

Do not scrape the book into NPCs / locations / items / plots "so they're ready."

Someone or somewhere named but not met yet is a **sketch**: a name and a line, filled in
when play gets there. `/new-game` makes the character's own people and places that way,
`/import` a roster of the book's. A place is described before the party goes there (a
`move` to one that isn't is refused), and its first visit asks the book for a brief.
That is the loop: the journal is filled from play.

## Related

- [Importing a book](../flows/import-a-book.md) — index, identity, stage
- [A play turn](../flows/play-turn.md) — materialize on need
- [Onboarding](../flows/onboarding-and-death.md) — the holodeck door
