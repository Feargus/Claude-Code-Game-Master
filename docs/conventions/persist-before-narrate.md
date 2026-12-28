# Persist before narrate

*Not rewritten yet: some details may be out of date (the code decides).*

**Nothing happened until it is written to disk.** Every state change — wounds, XP, credits,
inventory, mood, location, condition, consequence, death — is persisted *before* a word of
narration reaches the player. This is what makes a campaign survive a crash, a context
reset, a week away, or a different machine.

The failure it prevents is specific and expensive: the model narrates a transformative
beat, the context window rolls, and the beat never existed. The player loses something they
watched happen.

## Enforcement is advisory. There is no guard.

This convention is worth recording precisely because **nothing blocks a missed persist.**
One hook in `.claude/settings.json` only sees to it that the tools are called plainly and their
output is read whole, and the other writes the story along.
A change that was narrated but never persisted is missing until somebody notices: the discipline is
on the author of the turn.

## What got lost all the same

An agent looks for it when a session ends: the `scribe` (`.claude/agents/scribe.md`, `lib/scribe.py`).

- **The story is written along** in the campaign's `story.md`, turn after turn: what the player typed and
  what they read then (`.claude/hooks/story.py`). The game's own commands and their answers are left out, and
  whatever comes before the story begins.
- **The scribe compares it with the records:** `gm-session.sh story` gives it what has been told since the
  last time, and what is on record of the places, people, things and facts that come up in it. What it
  looks for most is what the records still say though it isn't so any more: a place described as it was
  before it changed, a thing that somebody else has now.
- **It changes nothing.** Its answer is a list, each entry with the command that puts it right, and the GM runs
  those that are right. It can be wrong: a hidden thing that was told in the story doesn't belong into a
  description, which is what everybody sees.
- **Plots, clocks and what waits are not its business:** the GM goes through those with every turn of the story
  (the plot check, `CLAUDE.md`).
- **It is asked whenever a session ends** and something new has been told (`do_line`). It looks through all of
  that, also what is left from a session that was broken off.

## Ordering inside a beat

Persist-first also fixes ordering *within* the beat, and two cases are called out
explicitly in the project instructions because they are easy to get backwards:

- **Loot is persisted before the loot box is shown.**
- **A death is persisted before it is narrated, and the hand-off menu comes after the
  narration** — see [onboarding and the death hand-off](../flows/onboarding-and-death.md).

## Related

- [The tool wrapper contract](tool-wrapper-contract.md) — the commands that do the persisting
- [A play turn](../flows/play-turn.md) — where this sits in the loop
