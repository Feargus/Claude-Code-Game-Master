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
The hooks in `.claude/settings.json` only see to it that the tools' output is read whole and that
the tools run without a question.
A change that was narrated but never persisted is lost: the discipline is on the author of
the turn.

## Ordering inside a beat

Persist-first also fixes ordering *within* the beat, and two cases are called out
explicitly in the project instructions because they are easy to get backwards:

- **Loot is persisted before the loot box is shown.**
- **A death is persisted before it is narrated, and the hand-off menu comes after the
  narration** — see [onboarding and the death hand-off](../flows/onboarding-and-death.md).

## Related

- [The tool wrapper contract](tool-wrapper-contract.md) — the commands that do the persisting
- [A play turn](../flows/play-turn.md) — where this sits in the loop
