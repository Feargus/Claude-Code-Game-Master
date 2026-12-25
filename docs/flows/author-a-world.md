# Authoring an original world

*Not rewritten yet: some details may be out of date (the code decides).*

`/new-game` is `/import` with the book replaced by generation. The door is the
same: the world's rules, voice, one street. There is no fan-out — you author
tonight's one stage, then the world grows AS YOU PLAY. See
[the dream](../conventions/the-dream.md).

The one problem everything upstream of play is aimed at — **any model asked for "a
fantasy world" produces the same world** — is solved at the seed, not by scale. The
anti-generic levers are the **genre bend**, the **voice exemplar** (narration reads
like a real author), and **the world's own rules, derived from this world** (never a silent 5e
default). A gazetteer authored before anyone sits down does not make a world
distinct; those three do.

## Phases

| Phase | What happens | Gate |
|---|---|---|
| **A — Seed** | genre-aware questionnaire: premise, tone, genre bend, voice, narration | — |
| **B — The bible and the factions** | the answers become the world bible (`gm-bible.sh write`); the factions and their ties; all **shown for approval** with the districts and the world's own rules | play gates on approval |
| **C — The rules and the frame** | the world's own rules; the factions' power and relations; the districts and landmarks, the world's words. No people yet | — |
| **D — The character** | the `/create-character` interview: their own concept or one of six roles (never a named person), their trouble in broad strokes, fast or slow (`gm-player.sh create`) | — |
| **E — The character's world** | Standing; their people and places; where and when to start; `gm-session.sh opening` with the main plot, the character's trouble; then agents for what the people hide and what the factions are after | — |

## The stage, not the planet

Phase E writes only what tonight needs: one location you can stand in, 2–4 people
in the room, the exits you can see, and the hook that will not wait — never a
continent. When play walks toward a name that isn't in the journal yet,
`gm-npc.sh create` or `gm-location.sh add` makes it then. Do not census ahead.

## Opening the scene

The opening is written after the character exists and the player has said where
and when to start, so it fits them: `gm-session.sh opening` (`lib/opening.py`) makes
the stage through the normal tools, all or nothing, and refuses once a session has
ended. Every campaign starts with its main plot, the character's trouble from the
interview made concrete; its hook is the plot's first beat, and the people and places it names without a record are its horizon, shown with
the plot in the brief. Before the first scene an agent gives the whole cast something they keep to themselves
and ties them to each other ([what an NPC carries](../modules/npc-model.md#what-they-keep-to-themselves-and-what-ties-them)).

## Related

- [Import a book](import-a-book.md) — a world from a book
- [Onboarding and death](onboarding-and-death.md) — the one question and the interview
- [Play a turn](play-turn.md) — the core loop the stage opens into
