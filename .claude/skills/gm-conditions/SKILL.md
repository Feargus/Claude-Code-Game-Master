---
name: gm-conditions
description: Conditions — what somebody is for a while, good or bad (drunk, exhausted, frightened, held, poisoned, cursed, blessed), the character or anyone; the ready-made ones, and how to make others. Load when something will weigh on or help somebody for longer than the moment, or when a condition ends.
---

# Conditions

A condition is what somebody **is** for a while: drunk, exhausted, held, cursed, blessed. The character can have one, a person, or an enemy in a fight. On record, it works by itself: **every roll of theirs counts it, and time ends it.**

**What is over with the moment needs no record.** Sand in the eyes, a fright, a good footing: that is an advantage or a disadvantage of this one roll (see [advantage or modifier](../gm-skills/SKILL.md#advantage-or-modifier)). What will still be so in the next scene goes on record as soon as the story brings it about: the third drink, the second night without sleep, the poison, the priest's blessing. Wounds are not conditions; they are in [gm-combat](../gm-combat/SKILL.md).

```
bash tools/gm-condition.sh add "Exhausted"                                       # the character, a ready-made one
bash tools/gm-condition.sh add "Drunk" --of "Piet Anker" --lasts 3h              # a person, and how long
bash tools/gm-condition.sh add "Prone" --of "street thug 1"                      # an enemy, by their line in the fight
bash tools/gm-condition.sh add "Marked" --dis NRV --note "dogs growl at them" --until "the ring is given back"
bash tools/gm-condition.sh remove "Marked"
```

- **`--dis` and `--adv`** count by themselves, in every roll that uses the attribute (`ANY`: every roll at all). Never pass them again: the roll says what it counted.
- **`--note`** is what else it does: what they can't do, and what helps or hampers them only at times. That part you judge, and pass like anything else.
- **Every condition ends:** with the first roll it counts in (`--once`), after a time (`--lasts 4h`), or when something has happened (`--until "…"`). The last is yours: take it off then.
- **Show it, don't name it:** the hand that misses the glass, the step that comes too late. Their actor knows of it by itself.

## Ready-made

Their name is enough; what you give besides takes the place of what stands here. Anything else you make the same way. Exhausted comes after some two days without sleep.

| Condition | Counts by itself | Besides, for you to judge | Lasts |
|---|---|---|---|
| Exhausted | disadvantage: every roll | nods off wherever it is warm and quiet | until they have slept |
| Drunk | disadvantage: LOG, AGI | says more than they meant to | 4h |
| Drugged | disadvantage: LOG, ITU | | 4h |
| Wired | advantage: ITU | can't sleep or sit still; Exhausted afterwards | 3h |
| Poisoned | disadvantage: VIG | sick, and worse without treatment | until it is treated or has worn off |
| Feverish | disadvantage: VIG, LOG | | 2d |
| Frightened | disadvantage: NRV | won't go near what frightens them of their own will | until it is gone, or a Composure roll |
| Heartened | advantage: NRV | somebody gave them courage | one roll |
| Dazed | disadvantage: LOG, ITU | | one roll |
| Stunned | | can't do anything | until they come to, after a beat |
| Blinded | | disadvantage on DFT and ITU where sight matters; can't aim at anything out of reach | until they can see again |
| Deafened | | disadvantage on ITU where hearing matters; can't follow what is said | until they can hear again |
| Held | disadvantage: AGI | can't get away | until they break free: Brawling or Athletics against the holder's Brawling |
| Bound | disadvantage: AGI, DFT | tied, pinned or trapped: can't move | until they are cut, picked or forced free |
| Prone | | lying down: disadvantage on AGI in close combat, but it counts as cover against shots | until they get up, which takes their move |
| Unconscious | | no action, aware of nothing; whoever attacks them hits without a roll | until they wake up |
