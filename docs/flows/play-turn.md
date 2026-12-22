# A play turn

*Claude, 2026-11-19: kept from the upstream docs, not yet rewritten.*

**CONTEXT → DECIDE → EXECUTE → PERSIST → NARRATE.** The order is the product. Everything
the harness adds over "a model pretending to be a GM" lives in the first and fourth steps.

## The loop, concretely

1. **CONTEXT** — the session brief (`gm-session.sh context`) at the start, then the cards
   that come with the commands that change the scene; see
   [scene context](../modules/scene-context.md).
2. **DECIDE** — route on what the player said. The table in `CLAUDE.md` maps phrasing to a
   Skill; the Skill is loaded on demand rather than living in the always-on core. See
   [lean core and skill routing](../conventions/lean-core-and-skill-routing.md).
3. **EXECUTE** — resolve through the repo's rules and the world's own, never a hardcoded rule set.
   Dice only ever come from `lib/dice.py`, one roll per command, never inlined.
4. **PERSIST** — write every state change *before* narrating. See
   [persist before narrate](../conventions/persist-before-narrate.md).
5. **NARRATE** — prose length matched to the beat, and the action menu on or off per the
   player's stored preference.

When the beat needs a face or place that is not in the journal yet,
`gm-npc.sh create` or `gm-location.sh add` (in a campaign from a book, search it
first), then narrate. Do not
scrape ahead. The campaign file is a journal; `move` already creates a blank
destination, and first visit already asks the book for a brief. See
[the dream](../conventions/the-dream.md).

## Three things fire without anyone asking

This is the part that is easy to forget when reasoning about a turn, because none of it
appears in the transcript:

| Trigger | What fires | Where |
|---|---|---|
| `gm-session.sh move` | from place to place: with `--takes`, time passes (clocks recomputed), then a consequence tick at each place on the way and at the destination; then a lore brief on *first* visit to a place with retained book text | `lib/travel.py`, `tools/gm-session.sh` |
| `gm-time.sh advance` / `set` | time clocks recomputed from the new time (`update_time_clocks`), then consequence tick | `tools/gm-time.sh` |
| every turn end | `session-autosave.sh` Stop hook → `gm-session.sh save autosave` | `.claude/settings.json` |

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

- [Game core and the world's rules](../modules/game-core-and-rules.md) — what the rules are
