---
name: magic-elements
description: Magic by elements, as one of the packages a campaign plays with — the skills Fire, Water, Earth, Air, Life, Spirit and Death, and how a working is judged, what comes of it and what it costs. Load only when the brief or /new-game names it for this world.
---

# Magic by elements

Whoever works magic says **what they want to happen,** and how they go about it. There are no spells to learn and no list of them: an element, an intention, and a roll like any other (`gm-skills`). What it looks like, who teaches it and what people think of it is this world's own.

## A working

1. **The element** is the one whose nature it is (the index below). Where two would have to work together, roll the one they know less well, or let the one prepare the other (`gm-skills` → Cooperating with yourself). What none of them does can't be done: let them feel that, and what is nearest to it.
2. **The dice:** the element's anchor, and two for how they go about it: by the book LOG, with signs drawn exactly DFT, called out loud PRS, in cold blood or cold rage NRV, danced AGI, with all the body's strength STR or VIG, listening for it ITU, out of love or pity EMP.
3. **Its size.** Count everything together: how much, how many, how far, how long.

   | As much as … could do | Against a difficulty | Against somebody | What hurts: its two numbers |
   |---|---|---|---|
   | one hand: a candle lit, a door blown shut | 15 | | 0 and 0 |
   | somebody strong with the right tool: a lock burst, a man thrown down, a yard full of fog | 20 | | 0 and +5 |
   | many hands or a great machine: a wall of fire, a bridge of ice | 25 | `--mod -5` | −5 and +15 |
   | nature itself: a storm, a landslide | 30 | `--mod -10` | −10 and +30 |
   | nobody and nothing: a wonder | 35 or more | `--mod -15` | −15 and +50 |

4. **What stands against it.** The world as it is: the difficulty. Somebody: their own skill in its place, whatever they would meet it with. What flies at them they evade (Evasion), what grips them they break (Athletics, Acrobatics), what gets into the body they endure (Endurance), what gets into the mind they hold out against (Composure), what deceives them they see through (Awareness, Insight). Who works magic too can meet it with an element.

```
bash tools/gm-skill-contest.sh --active Hester Water LOG ITU NRV --reactive-dc 25 "the river in spate, frozen from bank to bank"
bash tools/gm-skill-contest.sh --active Hester Spirit LOG PRS EMP --reactive "Watchman" Composure ITU NRV NRV
bash tools/gm-skill-contest.sh --active Hester Fire DFT NRV PRS --reactive "bandit 1" Evasion AGI ITU NRV --weapon "bolt of fire" 0 5
```

An attack has its size in its two numbers, so no `--mod` besides.

## What comes of it

It lands where everything lands:

- **What hurts** is an attack (`gm-combat`), on a gate or a ship too (`--of`).
- **What stays on somebody** is a condition (`gm-conditions`): Held by roots, Blinded by mist, Heartened, or one of its own, with what ends it.
- **What heals** is rolled like a doctor's treatment, with Life in place of Medicine (`gm-combat` → Healing). A wound closed at once is a size bigger: `gm-body.sh heal <zone> 1`.
- **What changes a place** goes into its description, or closes a way (`gm-location.sh block`).
- **What asks** (the dead, a dream, a stone) learns what is so, never what will be. Failed, it believes something wrong (`gm-skills` → A failure costs something).
- **What takes hours, or many together** (a ritual, a ward around a town) is a contest over several rolls, with a `--lost`: it can be spoiled for good.

**A failed working is not nothing: it does what it likes.** Fire takes something else, water finds another way, earth settles where it shouldn't, air carries the word to the wrong ear, life grows where nobody asked it to, a mind that was opened looks back, and death takes more than it was offered. The worse the quality, the more of it.

**What it costs is this world's own:** a strength that comes back, blood, something that grows in whoever does it. It is one of the world's own rules (`gm-rules`), and the roll takes it, more for what is bigger: `--active-cost "<its name>" -2`. Some worlds ask nothing for it.

**Who can:** whoever has an element on their sheet. For everyone else there is nothing to reach for, not even untrained, unless this world says otherwise. Once somebody or something has begun it in them (a teacher, a bargain, a fever), they learn it like any skill.

## Index

| Skill | Category | Anchor | Common | In short |
| --- | --- | --- | --- | --- |
| Fire | Magic | PRS | | It wants to be commanded: heat, light, burning. |
| Water | Magic | ITU | | It goes where it is let: flow and flood, cold, mist, washing clean. |
| Earth | Magic | VIG | | It gives way to whoever outlasts it: stone, metal, weight, walls. |
| Air | Magic | AGI | | It goes with whoever is light: wind, sound, lightning, flight. |
| Life | Magic | EMP | | It answers whoever feels with it: wounds, plants, beasts, sickness. |
| Spirit | Magic | LOG | | It opens to whoever understands it: minds, dreams, what only seems, what is hidden. |
| Death | Magic | NRV | | It comes to whoever doesn't look away: the dead, fear, withering, whatever ends. |

## Fire

*Anchor: PRS · Status: canon*

Heat and light, and whatever burns: calling it, sending it, holding it, putting it out.

- A bolt at somebody: DFT, NRV, **PRS**
- A blaze called up in anger: NRV, **PRS**, PRS
- A small flame held steady all night: VIG, NRV, **PRS**
- A fire told to go out: ITU, NRV, **PRS**

## Water

*Anchor: ITU · Status: canon*

Flood and stillness, ice and mist, and washing out what doesn't belong.

- Ice under somebody's feet: DFT, **ITU**, NRV
- A mist over the yard: LOG, **ITU**, EMP
- Holding back a flood: STR, VIG, **ITU**
- Poison drawn out of a cup, or a body: DFT, **ITU**, EMP

## Earth

*Anchor: VIG · Status: canon*

Stone and metal, weight, walls, and what lies under the ground.

- A wall out of the ground: STR, **VIG**, NRV
- Iron bent, or a lock that gives: DFT, **VIG**, NRV
- Skin that turns a blade: **VIG**, VIG, NRV
- Feeling who walks above: **VIG**, ITU, ITU

## Air

*Anchor: AGI · Status: canon*

Wind and breath, sound and silence, lightning, and not falling.

- A gust that throws a man down: STR, **AGI**, PRS
- Lightning: **AGI**, ITU, NRV
- A whisper carried across the square, or none let out: **AGI**, DFT, ITU
- A leap from the tower, landing softly: **AGI**, AGI, NRV

## Life

*Anchor: EMP · Status: canon*

Whatever grows, breathes and sickens: mending it, driving it, turning it into something else.

- Closing a wound: DFT, LOG, **EMP**
- Calming a beast, or sending it: ITU, PRS, **EMP**
- Roots that grip: VIG, NRV, **EMP**
- A sickness put on somebody: NRV, PRS, **EMP**

## Spirit

*Anchor: LOG · Status: canon*

Minds and dreams, what only seems to be, and what one isn't meant to see.

- Laying a will on somebody: **LOG**, PRS, PRS
- A thing that isn't there, seen by a whole room: DFT, **LOG**, PRS
- Walking into a dream, or a memory: **LOG**, ITU, EMP
- Seeing what is hidden: **LOG**, ITU, ITU

## Death

*Anchor: NRV · Status: canon*

The dead and what they know, fear, and the end that is in everything: withering, rust, the last breath.

- Asking the dead: **NRV**, NRV, EMP
- Bones that get up and obey: LOG, **NRV**, PRS
- A touch that withers a hand, or rusts a chain: DFT, **NRV**, NRV
- The fear of death laid on a whole gang: **NRV**, PRS, PRS
- A ghost sent to its rest, or a working brought to its end: **NRV**, PRS, EMP

## A new character here

One or two elements among the skills of the pyramid, as high as any other skill; the rest makes them a person. Ask how they came by it, and how they go about it: that chooses their dice from then on. A trait can bind it ("only by singing: +4 Air; not a word of it when gagged"). A staff or a ring is a thing like others, with a bonus in its note ("+2 Fire while it is in the hand").
