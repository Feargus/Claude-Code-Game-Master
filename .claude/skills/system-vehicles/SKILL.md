---
name: system-vehicles
description: Vehicles and ships, as one of the packages a campaign plays with — the skill Piloting, and what vehicles are built of. Load only when the brief or /new-game names it for this world.
---

# Vehicles and ships

A chase is a contest over several rolls (`gm-skills`). A vehicle that is shot at has a body of its own (`gm-combat` → Things that are hit).

## Index

| Skill | Category | Anchor | Common | In short |
| --- | --- | --- | --- | --- |
| Piloting | Vehicles | DFT | | Driving or flying by hand and eye. |

## Piloting

*Anchor: DFT · Status: canon*

Anything with controls, steered the normal way: wheel, stick, remote control. Specialization comes from traits (e.g. +2, aircraft only).

- High-speed chase: **DFT**, ITU, NRV
- Precision maneuver (a tight alley, landing on a roof): AGI, **DFT**, ITU
- Long haul: **DFT**, VIG, NRV
- Ramming: STR, **DFT**, NRV

## Built of

Examples for `gm-body.sh build`, for a feeling of what fits:

| Vehicle | Built of |
|---|---|
| Motorbike | frame:3 engine:2:frame wheels:2:frame |
| Car | body:6 engine:4:body wheels:3:body |
| Launch | hull:8 engine:4:hull helm:3:hull hold:3 |
| Walking machine | core:8 legs:6:core arms:5:core cockpit:4:core, plating with a DR of 1 or 2 |
| Tank | hull:10 tracks:5:hull gun:5:hull, plating with a DR of 5 |
| Ship | hull:20 core:6:hull engines:8:core bridge:6:core guns:6:core hold:8 |

## A new character here

A vehicle goes under `possessions.vehicles`, by its short name first ("Harrow: an old motorbike"), if the concept has one.
