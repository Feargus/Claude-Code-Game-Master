# A play turn

*Not rewritten yet: some details may be out of date (the code decides).*

**INTENTIONS → RESULT → RECORD → SCENE.** The order is the product: who wants what, what comes of
it, what is written down, and only then the story.

## The loop, concretely

What the GM goes by is the session brief (`gm-session.sh context`) at the start, then the cards that
come with the commands that change the scene; see [scene context](../modules/scene-context.md).

1. **INTENTIONS** — the player says what the character says, does and wants. Every person with a
   name who has a reason to act now is asked the same, through an agent of their own, the actor, who
   knows only what that person knows ([their own view](../modules/npc-model.md#their-own-view)). The
   GM plays everyone else. The order is whatever suits the moment, as a rule with one action each.
2. **RESULT** — what nothing stands against happens. Where two intentions collide, the dice decide:
   the table in `CLAUDE.md` names the skill with the rules for it, loaded on demand
   ([lean core and skill routing](../conventions/lean-core-and-skill-routing.md)). Dice only ever
   come from `lib/dice.py`, one roll per command, never inlined. What both sides said stays said, and
   whoever wins has the last word: the actor is told how it went and answers with the words that
   show it.
3. **RECORD** — write every state change *before* narrating. See
   [persist before narrate](../conventions/persist-before-narrate.md).
4. **SCENE** — one scene around what everyone said and did. The GM may polish a line and shift the
   order, but adds nothing that says more than they said. The length matches the beat; the narration
   stops where the player could act, with no menu of options and no closing question.

When the beat needs a face or place that is not in the journal yet,
`gm-npc.sh create` or `gm-location.sh add` (in a campaign from a book, search it
first), then narrate. The world is written down as play reaches it, not ahead: `move` takes the
party only to a place that is on record with a description, and on a first visit the output has
what the book says of it, if there is a book. See [the dream](../conventions/the-dream.md).

## Three things fire without anyone asking

This is the part that is easy to forget when reasoning about a turn, because none of it
appears in the transcript:

| Trigger | What fires | Where |
|---|---|---|
| `gm-session.sh move` | from place to place: with `--takes`, time passes (clocks recomputed), then a consequence tick at each place on the way and at the destination; then a lore brief on *first* visit to a place with retained book text | `lib/travel.py`, `tools/gm-session.sh` |
| `gm-time.sh advance` / `set` | time clocks recomputed from the new time (`update_time_clocks`), then consequence tick | `tools/gm-time.sh` |

So moving the party is never *only* moving the party — it can surface a consequence that
changes the scene you were about to narrate. Check the tick output before writing the beat,
not after. See [the living world](../modules/living-world.md).

## Startup is a decision tree, not a greeting

Before the first word to the player, the harness checks: is the venv built (else `/setup`),
does any campaign exist (else route to `/gm` → New Adventure), do campaigns exist with none
active (else campaign selection — `gm-campaign.sh list`, then `switch <name>`), does the
active campaign have a `character.json` (else the one question and the `/create-character` interview). Each failure has a
specific destination — see [onboarding and the death hand-off](onboarding-and-death.md) and
install and setup.

The "exists but none active" state is its own branch because it is not a broken install and
`/setup` does not fix it: a command that needs a campaign then stops with the two commands that
fix it (`require_campaign`, `lib/cli_output.py`). Help still works, and so does a command that
names its campaign (`gm-extract.sh wait <campaign>`).

## Related

- [The world's own rules](../modules/world-rules.md) — what the rules are
