---
name: world-medieval
description: A medieval world, as one of the packages a campaign plays with — the skills Craft, Lore, Riding, Archery and Courtesy, its weapons and enemies, and who a new character there can be. Load only when the brief or /new-game names it for this world.
---

# A medieval world

Walls and fields and a road between them. What is made is made by hand, what is known is told, and everybody is somebody's man or woman. Whether there are elves, saints or dragons is this world's own. The skills are rolled like all others (`gm-skills`).

## Index

| Skill | Category | Anchor | Common | In short |
| --- | --- | --- | --- | --- |
| Craft | Tradecraft | DFT | | Making and mending by hand. |
| Lore | Knowledge | LOG | | What is written, told and remembered. |
| Riding | Physical | AGI | | Going where a beast carries you. |
| Archery | Combat | DFT | | Bows, crossbows and slings. |
| Courtesy | Social | EMP | | Knowing your betters. |

## Craft

*Anchor: DFT · Status: canon*

The smith's, the carpenter's, the weaver's: whatever is made or mended by hand. What breaks is repaired by the rules in `gm-combat` (Repair), with Craft.

- Forging, or a beam set in place: STR, **DFT**, NRV
- Carving, sewing, fine joints: **DFT**, DFT, ITU
- Seeing how a thing was made, and where it gives: **DFT**, LOG, ITU
- Making do with what there is: **DFT**, LOG, NRV

## Lore

*Anchor: LOG · Status: canon*

Law and faith, herbs and stars, coats of arms, and old tales with what is true in them.

- Recalling a tale, a law or a lineage: **LOG**, LOG, ITU
- Reading an old hand, or a strange tongue: **LOG**, ITU, NRV
- Finding the right herb, and the right dose: DFT, **LOG**, ITU
- Arguing a point of law or faith: **LOG**, NRV, PRS

## Riding

*Anchor: AGI · Status: canon*

Horses, mules and whatever else carries you, and a cart or a sledge behind them.

- A gallop over broken ground: **AGI**, VIG, ITU
- Turning in the saddle in a fight: STR, **AGI**, NRV
- A shying horse: **AGI**, ITU, EMP
- A day and a night without dismounting: **AGI**, VIG, VIG

## Archery

*Anchor: DFT · Status: canon*

Bows, crossbows and slings. Whoever is shot at defends with Evasion.

- Aimed shot: **DFT**, ITU, NRV
- A war bow at its full draw: STR, **DFT**, VIG
- Loosing on the move: AGI, **DFT**, NRV
- An arrow over the wall: **DFT**, LOG, ITU

## Courtesy

*Anchor: EMP · Status: canon*

Rank and manners, and what may be said to whom: at a court, in an abbey, at a guild's table.

- At a high table without a slip: ITU, PRS, **EMP**
- Knowing who is whose: LOG, ITU, **EMP**
- A petition that is heard: LOG, PRS, **EMP**
- Getting past the steward: NRV, PRS, **EMP**

## Weapons and armor

Bonus and damage, as in `gm-combat` → Weapons:

| Weapon | Bonus | Damage |
|---|---|---|
| Hunting bow, sling | 0 | +5 |
| Spear | +2 | +5 |
| War bow, longsword | 0 | +8 |
| Crossbow, which takes a beat to span | +2 | +10 |

Armor, in boxes for each zone it covers: a padded coat 1, mail 2, a breastplate 3 with a DR of 1; a helmet 1 or 2 on the head, a shield 2 on the arm that carries it.

## Enemies

`gm-mob.sh list` has this world's examples beside those of every world: a bandit, a man-at-arms, a wolf, a hill troll.

## A new character here

- **Race,** mostly flavor: human, or whatever else this world has.
- **Role:** smith, midwife, sellsword, poacher, runaway novice, somebody's youngest. **Affiliation:** a lord, a guild, an order, a village.
- **In the kit:** a knife, a tinderbox, a cloak that has seen weather. A horse or a cart goes under `possessions.vehicles`.
