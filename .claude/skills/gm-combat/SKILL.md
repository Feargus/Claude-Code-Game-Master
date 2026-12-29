---
name: gm-combat
description: Running a fight — tracking enemies, order, attack and defense, wounds and what they do, damage to cars, ships and houses, death, and ending it. Load when a hostile action is declared or a fight starts. How a roll works is in gm-skills.
---

# Fights

Every roll in a fight is a skill contest. How to build and run one is in [gm-skills](../gm-skills/SKILL.md), and the fighting skills are in [combat skills](../gm-skills/combat.md). This file covers only what is specific to fights.

Before a fight can kill, make the danger readable: see Stakes & Death in `CLAUDE.md`.

## Start

Track every fight with more than one enemy or more than a couple of beats. Each enemy gets its own line, numbered, and `--as` reads the number of wounds that takes it out from its sheet (an NPC or a mob):

```
bash tools/gm-combat.sh start
bash tools/gm-combat.sh add-enemy "street thug 1" --as "street thug"
bash tools/gm-combat.sh add-enemy "street thug 2" --as "street thug"
bash tools/gm-combat.sh add-enemy "Rook" --as "Rook"
```

Contests take the line's name ("street thug 1"), so that what weighs on this one counts, and the wounds go where they belong. The fight shows the faction each fights for (from the sheet, or `add-enemy … --faction <id>`). An enemy without stats gets them first, as [Rolling](../gm-skills/SKILL.md#rolling) describes. For interchangeable enemies, look for a kind that fits (`gm-mob.sh list`, `--faction <id>` for whose people they are); if none does, make one now, fitted to the scene (`CLAUDE.md`, the stats row).

**Companions need no line,** nor does anyone else who fights on the character's side: they have a body of their own (Wounds, below), and the fight's overview lists them with it. Their actors say what they try, they roll with their own stats, and enemies go for them as they do for the character.

## Order

There is no initiative roll. The GM decides who acts when, from the situation.

## Attack and defense

The attacker's weapon skill, as the active side, against the defender's Guard (close combat) or Evasion (ranged). Say with what and where it is aimed, and the script counts the rest, the wounds too:

```
bash tools/gm-skill-contest.sh --active Fearghas Handguns DFT ITU NRV \
  --reactive "street thug 1" Evasion AGI ITU NRV \
  --weapon "Slug pistol" --aim right_arm --to-hit -2 "legs behind a crate"
```

- **`--weapon`:** a thing of the attacker's, by its name (the fight lists what enemies are armed with), or whatever they grab, with its two numbers: `--weapon "fire axe" -2 10`. A blow with bare hands has none, only `--aim`; to hold, trip or push somebody takes neither, and does no wounds.
- **Several attackers:** a defender facing several attackers in the same beat defends against each, at −1 per other attacker: [several things at once](../gm-skills/SKILL.md#several-things-at-once). Flanking is this and nothing more.
- **Surprise:** the surprised side has disadvantage on ITU.
- **Held, dazed, prone:** what lasts longer than this one roll is a condition of theirs (`gm-condition.sh add "Dazed" --of "street thug 1"`), and counts by itself ([gm-conditions](../gm-conditions/SKILL.md)).

## Weapons

A weapon has two numbers. Its **bonus** counts like skill: it hits more easily, and harder. Its **damage** counts only once it has hit. Examples, for a feeling of what fits:

| Weapon | Bonus | Damage |
|---|---|---|
| Bare hands | 0 | 0 |
| Knife, pipe, pistol | 0 | +5 |
| Submachine gun, burst | +2 | +5 |
| Heavy pistol, good blade | 0 | +8 |
| Assault rifle | 0 | +10 |
| Shotgun, close | +2 | +10 |
| Sledgehammer | −2 | +10 |
| Sniper rifle, braced | +2 | +15 |

They stand on the item: `--bonus` and `--damage` with `gm-player.sh item`, `gm-npc.sh item` and `gm-location.sh item … add`, and later with `gm-item.sh describe`; a kind of enemy has them with its stats (`gm-mob.sh add … --weapon "pipe" 0 5`). A weapon without numbers counts as 0 and +5.

## Aiming, and what is in the way

These decide only whether it hits: whoever hits through the gap hits as hard as ever. **Aiming** is counted by itself: the chest, or nothing in particular, 0; a leg −2; an arm, a hand or the groin −4; the head −6. A hit lands where it was aimed. The rest is `--to-hit N "<what>"`:

| | −2 | −4 | Worse |
|---|---|---|---|
| **Cover** | legs hidden | only head and gun show | full cover: no shot |
| **Sight** | dusk, rain | dark, thick smoke | blind: −6 |
| **Size** | a dog | a rat, a small drone | |

Large things are easier to hit: a car +2, a house or a ship +4.

**Distance takes force too,** so it is a `--mod`: far for this weapon −2, at its limit −4, beyond it no shot.

Each fact counts once. Where only the head shows, aiming at it is the −6, and the cover isn't added. How somebody moves is in the dice already (firing on the move, zigzagging).

**Everything else that speaks for one side** (sand in the eyes, the higher ground, a friend who draws their fire) is advantage or disadvantage, [as in any roll](../gm-skills/SKILL.md#advantage-or-modifier).

## Wounds

A hit deals **1 wound, and 1 more for every full 10 points** of its quality and the weapon's damage together. The script says how many, with the command that records them.

**The character, and anyone with a name who is hurt on their side** (a companion above all): a body with zones. The script applies armor and cyberware itself, and prints what happened.

```
bash tools/gm-body.sh hit chest 2
bash tools/gm-body.sh hit left_arm 2 --of "Inspector Solt"
```

Narrate what it prints: armor that took the blow, chrome that broke, the wound and its effect. `gm-body.sh show` shows the whole body. Healing comes by itself (below, "Healing"); armor and chrome have to be repaired ("Repair"). What a companion is wearing or has built in goes on record the same way (`gm-body.sh armor|cyberware … --of`). Tell their actor what has hit them: whether they fight on, fall back or hide it is theirs.

**Enemies:** each wound counts toward their total, and one to a limb also disables that limb.

```
bash tools/gm-combat.sh wound "street thug 1" right_arm 1
```

At their total they are out of the fight: dead, unconscious or fled, as the fiction suggests. **One with a name** keeps the wounds after the fight, and the chrome they have counts on top of the wounds that take them out. The fight's line says what it does: use it.

## What wounds do

Each zone of a body takes four wounds. Wounds absorbed by armor or chrome don't count.

| Wounds in a zone | Effect |
|---|---|
| 1 | A bruise or scratch. It hurts, nothing more. |
| 2 | Injured: **disadvantage** on rolls that use that part, on the attribute that depends on it most (arm: STR or DFT; leg: AGI; head: LOG or ITU; chest: VIG; groin: NRV). Pass it with its reason: `--active-dis DFT "injured right arm"`. |
| 3 | Critical: nearly unusable, but still there. Only very basic use: no weapon or tool use with that arm, no running on that leg (only limping), no clear thinking (head), no cardio or exertion (chest). Rolls that need more aren't possible; basic use still has the disadvantage. |
| 4 | Destroyed. An arm or leg is severed or useless for good. Head, chest or groin: **dead**. |

A wound is a person's own state, so it's always a disadvantage, never a modifier.

**A missing or destroyed limb** (four wounds in an arm or leg, or lost before the story) works the same way, for good: **disadvantage** on every roll that would use it, on the attribute that depends on it most (as for wound 2). On top of that, some actions are simply **impossible**, or fail without a roll: one-handed, there is no two-handed lift, no climbing a rope hand over hand, no reloading a pump shotgun while holding on; one-legged, no running. Decide which before the roll, as the stakes. It is never a modifier. Chrome that replaces the limb ends both, for as long as it works.

## Healing

Wounds heal by themselves as game time passes: the time commands work it out, one box at a time, from the worst down, and print what healed, the character's and that of whoever is with them. Narrate it when the character would notice: a bruise faded, the arm working again. Never heal by hand, except to correct a mistake (`gm-body.sh heal`). All of this holds for companions too (`--of "<npc>"`); someone who isn't with the character has their wounds seen to on their own.

- **It goes faster with care,** each of these doubling the pace: lying still (asleep, or in a hospital bed: `gm-time.sh advance 8h --rest`); first aid; a doctor's treatment on top. A doctor's treatment while resting heals eight times as fast as a wound left alone.
- **First aid or treatment is a Medicine contest:** one for all the zones treated, against the difficulty of the worst wound (bruise 15, injured 20, critical 25), at −1 for each further zone (several things at once). Anyone may give first aid, the character to themselves too; a **doctor** is someone whose profession it is, back alley or hospital, and their treatment counts double again. What helps or hampers counts as always (a clinic's equipment, a dark alley, shaking hands). On a success: `gm-body.sh treat <zone>... [--doctor] [--with "<item>"]`; it says how long it takes (5 minutes a bruise, 15 an injury, 30 a critical wound, an hour at most), pass that time. The care lasts until the zone has healed or is wounded again.
- **A critical wound needs more:** it heals only after a doctor's treatment, or first aid with a medpack or the like from the items of anyone there (`--with "medpack"`, used up). Without, it stays critical.
- **Destroyed never heals:** it needs a replacement, chrome (`gm-body.sh cyberware … --replaces`) or vat-grown.
- **Luck** comes back by itself too, a point at a time, over weeks; rest doesn't speed it.

## Repair

Armor protects only where it has boxes left, and chrome with none is broken. Neither mends by itself:

- **Doing it oneself** takes time, a Tech roll and often material: about half an hour for each box, against 15 for a few dents, 20 when a zone has nothing left, 25 for chrome. After a failure the time and the material are gone, and the piece is as it was.
- **A professional** takes money, at this world's prices, and has to be found first. No roll.

Then `gm-body.sh repair "<piece>"` makes every box of it whole.

## Things that are hit

A car in a chase, a boat under fire, a walking machine, a house that is stormed: where it matters **how much of a thing still works,** it gets a body too. Its zones have boxes, and a zone can need others: with the hull gone the engine is out, and with the engine whatever needs that. For everything else a difficulty is enough, or a line in its description.

```
bash tools/gm-body.sh build "Night Heron" hull:8 engine:4:hull helm:3:hull searchlight:1:engine hold:3 --note "a smuggler's launch"
bash tools/gm-skill-contest.sh --active Rook Handguns DFT ITU NRV --reactive-dc 20 "a boat running, forty metres off" \
  --weapon "Slug pistol" --aim engine --to-hit -4 "a hatch no bigger than a hand" --of "Night Heron"
bash tools/gm-body.sh hit engine 2 --of "Night Heron"
bash tools/gm-body.sh armor "Deck plating" hull:6 --dr 2 --of "Night Heron"
```

- **Name it like the place or the vehicle that it is:** from then on their card shows how it is (`gm-body.sh list`: all of them).
- **Who resists** is whoever steers it, or a difficulty for the distance and its speed.
- **From half of its boxes on,** a zone is a disadvantage for whoever uses it, on the attribute they work it with. With one left it hardly works. With none it is gone, and so is all that needs it.
- **What shrugs off small arms** has plating with a DR. A tank: `--dr 5`.
- **It doesn't heal:** `gm-body.sh repair <zone> --of "…"`, with the work or the money that takes (Repair, above).

Examples, for a feeling of what fits:

| Thing | Built of |
|---|---|
| Motorbike | frame:3 engine:2:frame wheels:2:frame |
| Car | body:6 engine:4:body wheels:3:body |
| Launch | hull:8 engine:4:hull helm:3:hull hold:3 |
| Walking machine | core:8 legs:6:core arms:5:core cockpit:4:core, plating with a DR of 1 or 2 |
| Ship | hull:20 core:6:hull engines:8:core bridge:6:core guns:6:core hold:8 |
| House | walls:12 roof:6:walls door:3 |

## Death

The fourth wound in head, chest or groin kills. There is no dying state and no rescue roll; the earlier wounds and armor damage were the warning. It holds for a companion as for the character. The hit says what to do first: `gm-npc.sh kill` for a companion; for the character `gm-player.sh kill`, then load `gm-death` (the Death Protocol).

## End

```
bash tools/gm-combat.sh end
```

A fight is won by any means, not only by killing: driving the enemy off, an escape, a trick. When one side runs and the other goes after it, the chase is a [contest over several rolls](../gm-skills/SKILL.md#contests-over-several-rolls). `end` pays XP for every enemy taken out by itself; driving them off or escaping is an achievement (`gm-growth`). For each faction whose people fought, `end` asks what it learns of the fight, by which it judges the character then, and about its presence here.

**Enemies who come back.** Whoever lives goes on living. The actor of one with a name says what they do next, and what becomes of a ruined arm: healed, or chrome. One of the nameless may get a name after the fight, one at most, and **you don't look for one:** most are glad to be alive and stay out of the character's way. It takes someone with a reason that will still hold next week: maimed, made a fool of before their own people, the last one left of a crew. Then they are a person like any other: they come back when their actor says so, in days rather than weeks, and you play them for who they have become, not as the same thug again.
