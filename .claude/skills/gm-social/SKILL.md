---
name: gm-social
description: Talking to people — giving someone a personality at first contact, what a person resists Persuasion, Intimidation, Deception and Insight with, and what a refusal costs. Load whenever the player talks to, persuades, or reads an NPC ("I talk to...", "I ask...").
---

# Talking to people

Playing people from their cards, and recording what was said, felt and agreed, is in `CLAUDE.md`.

## First contact: from a sketch to a person

People start as a sketch: a name, a role, a usual place. The moment the player really engages one (talks to them, presses them, reads them), give them a **personality**, a **want**, a **voice**, something that gives them away, and a **secret**, a fact only they hold:

```bash
bash tools/gm-npc.sh set "[name]" --big-five "O1 C-1 E2 A-2 N1" --voice "[how they talk]" \
  --tells "[a gesture, a habit]" --want "[what they want]" --fears "[what they fear]"
bash tools/gm-note.sh "[what they hide]" --holders "npc:[name]"
```

A label alone makes people generic; the voice, a tell and a want make them memorable. Someone the player never engages stays a sketch.

## Rolls against people

Roll with `gm-skill-contest.sh` (see `gm-skills`) against the person, who resists with their own stats.

| The player's skill | They resist with | Use |
|-------|-------|-----|
| Persuasion | Composure | Change their mind |
| Intimidation | Composure | Force compliance |
| Deception | Insight | Hide truth |
| Insight | Deception | Read what they hide |

- **No stats yet?** Give them first, fitted to who they are (the strong-willed have Composure, the shrewd Insight): `bash tools/gm-npc.sh stats "[name]" --attr NRV=12 --attr default=10 --skill Composure=2 --wounds 3`. Someone nameless (a clerk, a guard) is a kind: `gm-mob.sh list`, or `add` one with its stats.
- **Modifiers for the player:** the person's attitude (first on their card), +2 friendly, −2 hostile; a lie that is mostly true +2, an outrageous one −2; an unreasonable request −5.

**No roll needed:** public info, normal commerce at listed prices, casual talk, giving things freely, reading what someone shows openly.

## A refusal costs something

Decide before the roll what a refusal costs (never tell the player). When a social roll fails:
- **The ask doesn't happen.** Don't end on a softer ask that costs nothing. A door the person leaves open has its price: new leverage, new information, or something the player gives up.
- **What was on the table is spent.** If the player was bargaining for lives, cargo, passage or mercy, this is where it is lost, not later. The person answers from their own goals and power; sometimes that is ugly.
- **They remember it.** Record the new attitude, and a changed aim (`gm-npc.sh set "[name]" --goal "..."`), so that refusals add up as wins do.
