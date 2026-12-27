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
| **C — The rules and the frame** | the world's own rules; the factions' power and relations; the districts and landmarks, the world's words; what each faction is after, by an agent each. No people yet | — |
| **D — The character** | the `/create-character` interview: their own concept or one of six roles (never a named person), their trouble in broad strokes, fast or slow (`gm-player.sh create`) | — |
| **E — The character's world** | where and when to start; Standing, and what each faction knows of them; their places and people; the main plot, which is the character's trouble; the secrets; the opponent's clock; what the agents add (what the people hide, the news, where the plots cross, how the factions regard the character); last `gm-session.sh begin` | `begin` names what is missing |

## The stage, not the planet

Phase E writes only what tonight needs: one location you can stand in, 2–4 people
in the room, the exits you can see, and the problem that will not wait — never a
continent. When play walks toward a name that isn't in the journal yet,
`gm-npc.sh create` or `gm-location.sh add` makes it then. Do not census ahead.

## The world first, the character last

Everything is made with the commands of play, one step after the other, so a mistake costs
one command, and a start that was interrupted goes on where it stopped. The factions make their
plans once the frame stands, before there is a character: the world is in motion and doesn't
turn around them. The main plot is the character's trouble from the interview, made concrete.

**Until the story begins the character is nowhere,** so nobody is there to learn anything: a
fact is known to nobody unless it says who knows it, and no secret slips to the character
because they happen to stand in the scene. Once all that the GM makes is there, the agents add what goes by it: something that everyone
keeps to themselves, and what ties them to each other
([what an NPC carries](../modules/npc-model.md#what-they-keep-to-themselves-and-what-ties-them)),
the news, and what happens where the plots cross.

`gm-session.sh begin "<place>" "<who is there>"...` (`lib/begin.py`) comes last. It names everything
that is still missing, or it brings the character into the first scene and prints it. The brief of a
campaign whose story hasn't begun ends with the same list.

## Related

- [Import a book](import-a-book.md) — a world from a book
- [Onboarding and death](onboarding-and-death.md) — the one question and the interview
- [Play a turn](play-turn.md) — the core loop the stage opens into
