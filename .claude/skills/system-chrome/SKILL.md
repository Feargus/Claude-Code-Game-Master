---
name: system-chrome
description: Chrome, as one of the packages a campaign plays with — machines built into the body, and the skill Rigging. Load only when the brief or /new-game names it for this world.
---

# Chrome

A machine built into a body: an arm, an eye, a wire along the spine. It lies in a zone, has boxes of its own beside the flesh, and takes its share of the wounds there; with none left it stops working. What it does, how it breaks and is repaired: `gm-combat` (Wounds, Healing, Repair).

```
bash tools/gm-body.sh cyberware "Reflex wire" chest 1 --effect "quick starts"
bash tools/gm-body.sh cyberware "Dockhand arm" right_arm 3 --effect "its grip never tires" --replaces
```

It has one box unless it is a whole limb. Putting it in is surgery (Medicine) by somebody who knows how, or a clinic's work for money.

## Index

| Skill | Category | Anchor | Common | In short |
| --- | --- | --- | --- | --- |
| Rigging | Vehicles | AGI | | Being the machine. |

## Rigging

*Anchor: AGI · Status: canon*

Jacked into a vehicle or drone, steering by muscle memory and proprioception: its sensors become your senses and its body yours, while your own body fades. Requires a control rig. A simple command to a drone ("move there") needs no roll; steering by hand is Piloting.

- Combat driving, jacked in: **AGI**, ITU, NRV
- Reading the machine's senses (radar, thermal): **AGI**, LOG, ITU
- Keeping hold of your own body, jumping back out: **AGI**, VIG, NRV

## A new character here

Chrome can be one of the four upgrades, or in place of a limb that was lost before the story. It goes under `body.cyberware`: the zone, one box unless it is a whole limb, and what it does.
