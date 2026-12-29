---
name: system-netrunning
description: Netrunning, as one of the packages a campaign plays with — the skill Netrunning, and runs through computer systems, maps of nodes with ICE on its rounds and a trace that grows. Load only when the brief or /new-game names it for this world.
---

# Netrunning

Every house of any size has a computer system of its own, and nobody gets into it from outside: one has to be there and plug into a **port**. Inside, the runner is an **icon** on a map of **nodes**. It goes along the links, looks into the nodes and works on them, while **ICE** makes its rounds. Whatever it does makes noise, and its **trace** grows.

**One roll is enough** for a machine with nothing around it: a handheld, a till, the lock of a single door. A system that matters to the story is a run (below).

## Index

| Skill | Category | Anchor | Common | In short |
| --- | --- | --- | --- | --- |
| Netrunning | Tradecraft | LOG | | All computer work worth a roll. |

## Netrunning

*Anchor: LOG · Status: canon*

Intrusion, data digs, digital forgery, fighting ICE. The dice of each are in the table of a run; a data dig outside of one is **LOG**, LOG, ITU, a forgery DFT, **LOG**, LOG.

## Before the run

**The system is laid out first,** like any site, as soon as somebody means to get in. The agent `site-architect` does it: tell it what the system belongs to and what has to be in it. One of three to five nodes you can make yourself, by [systems.md](systems.md). From then on it is so: nothing in it appears or goes because the runner needs it. `bash tools/gm-net.sh show "<system>"` shows all of it, for you alone.

What a run takes:
- **A port:** a console, a till, a service socket. The place's card names them. Whoever has AR (an implant, a visor, a handheld held up) sees those in sight light up when they look for them; a hidden one has to be found.
- **A deck and a cable,** on record as gear. A handheld with borrowed programs will do; a runner's own deck counts +1 or +2, one built for war or by a master +3 (`--mod +2 "the deck"`).
- **The skill, or somebody who has it.** Their actor says what the icon does (give it the map), they roll with their own stats, and the character is their hands: carries a **relay** to the port that the runner, wherever they sit, comes in by; keeps the corridor; holds the head that shakes. Who has nobody buys a **daemon** on a stick: plugged into a port it does one thing by itself, told beforehand (`--of "daemon"`; it is used up).

## A run

```
bash tools/gm-net.sh in                                     # through the port here; for somebody else: in "<node>" --of "Wren"
bash tools/gm-skill-contest.sh --active player Netrunning LOG LOG ITU --mod +2 "the deck" --net scan
bash tools/gm-net.sh go "Cameras"                           # only going; it stops where something comes near
bash tools/gm-skill-contest.sh --active player Netrunning LOG LOG ITU --net read "Mail"
bash tools/gm-net.sh wait                                   # until the ICE has passed
bash tools/gm-net.sh out
```

**One beat, one thing.** The player says what the icon does, and what the body does meanwhile. Each roll takes `--net` with what it is. The script knows who resists (the node, the lock, the ICE), counts the noise, moves the ICE and says what comes of it. A node after it: the icon goes there first, if it is next door.

| `--net` | The icon … | Mostly | Noise |
|---|---|---|---|
| `scan` | looks around: what lies up to two links away, and at 10 and more a hidden link of its own node | LOG, LOG, ITU | 5 |
| `read` | looks into its node: what stands there, and at 10 and more what is hidden in it | LOG, LOG, ITU | 10 |
| `break` | opens the lock on the link to a node | LOG, ITU, NRV | 15 |
| `edit` | changes what stands there: a log, a name, a permission | DFT, LOG, LOG | 20 |
| `control` | works what hangs on it: a door, a camera, a lift | DFT, LOG, NRV | 20 |
| `reprogram` | makes the node the runner's for good: a back door, an eye that stays blind | LOG, LOG, NRV | 30 |
| `hide` | hides from the ICE in its node; with a node, slips off there | LOG, ITU, NRV | 0 |
| `fight` | fights the ICE in its node | LOG, NRV, NRV | 0 |

**The trace grows by the noise less the quality:** who reads with a quality of 6 adds 4, who fails by 3 adds 13. A good runner is a quiet one, and a failure costs just this. The same thing can be tried again.

| Trace | The icon … | The ICE … |
|---|---|---|
| to 25 % | is dim | goes its rounds, and finds the icon only where they meet |
| from 26 | flickers | comes to look where it last made a noise |
| from 51 | is in plain sight | hunts it |
| from 76 | blazes | hunts it twice as fast, and what stood guard comes too |
| 100 | is thrown out | two wounds to the head |

**ICE in the icon's node** is a moment to choose: hide, fight, or pull out. Whatever else the icon does there, it is bitten.
- **Hidden:** the ICE looks past it for a few beats. **Fought off:** it is stunned for a moment; at 10 and more it is gone for this run.
- **Bitten** (a failure): the trace jumps by 20, and the runner's nerves play up, their body too (a condition that counts by itself: the room tilts, a hand jerks). The ICE holds the icon now, until it is hidden from or fought off.
- **Black ICE kills:** each bite is wounds to the head. Let the player see what it is before it can bite.

**Getting out** is free and takes no time (`out`), unless ICE holds the icon. Then the plug can be torn out, by the runner or by anybody else (`out --torn`): a wound to the head.

**Where the map goes on:** a scan shows it, or something the icon has read tells of a link, another port, another room of the house. Put that on the map when they have found it, and a relay that joins two parts of the system: `bash tools/gm-net.sh connect "<node or place>" "<node>" "<how>"`.

## Two worlds at once

**The room goes on.** The body sits at the port with half a mind ("Jacked in" counts by itself, in all it does there). Tell both in one scene, by turns: the light under the door and the light on the link, the hum of the cooler and the thing that sniffs at the next node. Whoever is there acts as ever. A beat is about a minute: for what waits for its time in the room (a guard's round), let it pass (`gm-time.sh advance 1m`).

**The map is what the deck shows,** and the player goes by it. While a run is on, `gm-session.sh header` prints it above its line: copy both, as they are, to the end of the reply; the first time, say in the scene what the marks are (◉ the icon, ✓ read, ⊘ locked, ↔ linked to besides, ◆ ICE and where it is going). It has only what the runner has seen. Never tell what isn't on it, nor what a node holds before it is read.

**Afterwards:** what they read, changed and gave away are facts. `out` says who may come to know of the run, by how far the trace got. It fades, in days; whoever comes back before finds the ICE awake.

## A new character here

A runner has a deck and its cable among the tools of the trade: an ordinary one in the kit, one that counts as an upgrade (`"Deck: +2 Netrunning, with a cable"`).
