---
name: gm-skills
description: How every dice roll works. Load whenever the player attempts something uncertain or anything is rolled (persuading, threatening or lying to someone, attack, defense, resistance, any check): choosing the skill and attributes, running the contest, narrating the quality, what a failure costs, and contests over several rolls (a chase).
---

# Attributes and skills

Every roll for something someone *does* uses a skill. There are no checks on attributes alone. A skill is a way of using your attributes, so combat, defense, resistance (saving throws), tradecraft and knowledge are all skills.

When to roll is in `CLAUDE.md`, "Dice". This file defines what is rolled, and how to read the result.

## Attributes

Attributes are die sizes (about 6 to 20). They form a pyramid: four physical, three mental, two social, Luck on top.

| | Power | Finesse | Resistance |
|---|---|---|---|
| Luck | LCK | | |
| Social | Presence (PRS) | Empathy (EMP) | |
| Mental | Logic (LOG) | Intuition (ITU) | Nerve (NRV) |
| Physical | Strength (STR) | Agility (AGI), Deftness (DFT) | Vigor (VIG) |

- **STR, Strength:** force. Pushing, pulling, lifting, breaking, striking, grabbing.
- **AGI, Agility:** the whole body in motion. Balance, grace, speed, reflexes; the gymnast and the parkour runner.
- **DFT, Deftness:** the hands. Hand-eye coordination, fine motor skill, aiming, shooting, picking locks, steering.
- **VIG, Vigor:** the body holding out. Stamina, toughness, resisting poison, disease and exhaustion.
- **LOG, Logic:** knowing by reasoning. Deducing, analyzing, deliberate thought, learned knowledge.
- **ITU, Intuition:** knowing without reasoning, about yourself and your surroundings. Gut feeling, situational awareness, noticing what matters, introspection ("why do I trust him?"), mental muscle memory.
- **NRV, Nerve:** the mind holding out. Courage, calm under pressure, concentration, resisting fear, pain and manipulation.
- **PRS, Presence:** pushing outward. Force of personality, commanding a room, impressing, threatening.
- **EMP, Empathy:** reaching into others. Reading people, connecting, mirroring, knowing what someone feels or wants. Strictly about other people.
- **LCK, Luck:** never rolled. The roll script spends it automatically on narrow failures.

**Attribute order.** The three attributes of a roll are always written in this order: STR, AGI, DFT, VIG, LOG, ITU, NRV, PRS, EMP. The anchor is marked, not moved.

## Building a roll

1. **Choose the skill** from the index below. Open the category file for its applications.
2. **The anchor attribute is always one of the three dice.** It is what makes the skill that skill: you can't shoot with Empathy.
3. **Choose the other two from the description of the action.** The listed applications are examples, not a closed list. The same skill rolls differently depending on how it is done: a careful aimed shot is not a snap shot while diving. Read the player's prose sensibly, not arbitrarily; the description is their argument for the attributes. NPCs follow the same rules.
4. **Attributes may repeat** (STR, STR, VIG). Very specialized one-off actions may even use one attribute three times (arm-wrestling: STR, STR, STR). Avoid doubling Intuition; it already appears almost everywhere.

Pass the names of the skill and attributes to the script. It looks up all the numbers itself: die sizes, skill value and luck. See [Rolling](#rolling).

**One task, several skills.** Different parts of one weapon or task can use different skills. A longsword thrust is Fencing, a cut is Slashing, a mordhau strike is Bludgeons, and trapping an arm with the pommel is Brawling.

## Untrained

Anyone can try any skill; the script works out the value, so just write the skill's real name.

- **The player:** a skill on the sheet is trained, even at 0; a skill missing from it is untrained and counts −3. Every new character starts with the **common** skills of the [index](#index) (everyday fighting, defense, moving, noticing and talking) on the sheet at 0 or more; the rest (weapon training, vehicles, tradecraft, knowledge) is untrained until learned. The player's sheet never holds a negative skill.
- **NPCs and mobs:** a skill on their stat block counts as listed. One not listed counts the block's `"default"` if it has one (a boss competent at everything, vermin hopeless at anything they weren't built for), else 0 for a common skill and −3 for the rest. So list only what differs: their trained skills, and a weakness in a common skill (a coward's Composure −2), at any value.

Improvised skills are untrained for everyone until someone learns them.

## Advantage or modifier

Ask: **does it have a number already?**

- **What is on record as a condition counts by itself** (Drunk, Exhausted: `gm-conditions`): never pass it too.
- **What has a number on record is a modifier, with that number:** a weapon, a tool, a trait or a perk that names one, `Standing`, the tables for fights, [several things at once](#several-things-at-once), the quality of a supporting roll. Never make one up yourself.
- **Everything you judge yourself is advantage or disadvantage,** on the one attribute it helps or hampers. Look at both sides before the roll: what do they know, what have they prepared, what are they right now (hurt, tired, drunk, frightened, rested), where do they stand, who helps them, what is it to them?

**Whose is it? Whomever it is true of.** What she knows, has prepared or stands on is her advantage. What he fears, wants to believe, doesn't know or can't see is his disadvantage, and not an advantage of hers. Never both for the same thing. Where it could be either, it is the advantage of whoever brought it about.

| What is so | On the dice |
|---|---|
| She has watched the rounds for two nights | her advantage on ITU |
| The yard is dark | the watchman's disadvantage on ITU |
| He doesn't expect her there | his disadvantage on ITU |
| She names what he is afraid of | his disadvantage on NRV |
| He would love to believe her | his disadvantage on EMP |
| Letting her in could cost him his post | his advantage on NRV |
| Somebody holds the valve for her | her advantage on DFT |

- **Each thing counts once,** on one attribute, or in the difficulty, which describes the task in general: "no rope" that set the difficulty doesn't come back as a disadvantage. A strong position is several things. Only what leaves hardly a choice (a gun to the head) counts on two attributes.
- **What touches none of the three dice doesn't count.**
- **It must be so in the story before the roll:** he slept, she has traced the fault, the screws are loose.
- **The roll already assumes that everyone is fit and trying their best.** "Focused", "carefully" or "with all his strength" is the trying, and earns nothing. What is permanent is on the sheet already, as die sizes and skills.

**What a good description earns.** It always chooses the attributes (see [Building a roll](#building-a-roll)). When it adds something (a method, preparation, the surroundings, something learned earlier), that is an advantage, a disadvantage for the other side, or a lower difficulty. It can remove the uncertainty and with it the roll. **Let the narration show what helped:** the two nights of watching pay off.

## Several things at once

Doing several things at once is always allowed. Every roll involved gets −1 for each other thing done at the same time. Abilities that reduce this, such as ambidexterity, are traits.

## Cooperating with yourself

A character may use one skill to set up another, mainly so a strong skill can make up for a weak one. Netrunning maps a bomb's wireless trigger, then Tech disarms it.
- Both rolls use the **same difficulty**.
- The quality of the supporting roll becomes a modifier on the main roll.
- Preparing takes time. In a fight, that's a beat.

Two rolls that each reach a useful part of the goal, without any bonus passed between them, are always allowed too. Both count as good play and good writing.

## Improvised skills and statuses

Rare actions don't need a permanent skill. When nothing in the index fits, check `improvised-skills.md` in the active campaign's folder, then invent a skill on the spot: name, anchor, a one-line description, and the applications used. Add it to that file before rolling it, creating the file if needed, in the form the skill files here use:

```
## Ratcatching

*Anchor: AGI · Status: improvised*

Catching small fast things alive.

- A grab in the dark: **AGI**, DFT, ITU
```

The roll script reads the name, the anchor and the status from there. New applications of an existing skill go under that skill's name, without the Anchor line.

Never edit the skill files in this folder during play. They hold the canon skills, and only the player changes them.

| Status | Meaning | Where |
|---|---|---|
| `canon` | Fixed. Use as written. | This folder |
| `improvised` | Invented in play, in effect immediately. | Campaign folder |
| `banned` | The player disliked it. Never use it, and never invent anything like it again. | Campaign folder |

Only the player changes statuses. The player promotes an improvised skill by moving it to this folder.

Narrower expertise comes from **traits**, not extra skills. For example, a piloting trait can give +2 for aircraft only.

## Rolling

Every roll is a contest between an **active** side, which acts, and a **reactive** side, which resists. **A person rolls with their own stats**, whether they are talked round, sneaked past or robbed; someone who has none gets them first (below). A flat difficulty stands in for a side that is nobody: a lock, a wall, a poison, a crowd.

1. **Decide the stakes first:** the difficulty, if there is one, and what a failure will cost. Never tell the player.
2. **Build the roll** as above.
3. **Run the contest.**
4. **Narrate the quality.**

```
bash tools/gm-skill-contest.sh \
  --active Fearghas Persuasion PRS EMP ITU \
  --reactive "Dock boss" Composure LOG NRV NRV \
  --active-adv PRS "the whole crew stands behind him" --reactive-dis LOG "in a hurry" \
  --reactive-adv NRV "it could cost him the dock" --mod +2 "Silver Tongue"

bash tools/gm-skill-contest.sh --active Fearghas Larceny DFT DFT LOG --reactive-dc 20 "sturdy lock"
bash tools/gm-skill-contest.sh --active-dc 20 "nerve toxin" --reactive Fearghas Endurance VIG VIG ITU
```

- **Names:** the player (by name, or just `player`), an NPC, a mob (`gm-mob.sh list`), or one of several alike by their line in the fight ("street thug 2"). The player and NPCs are found by their aliases too, like everywhere else. Mobs have no personality, and their instances are interchangeable. Mobs you invent belong to the campaign.
- **Skill and anchor:** the script refuses a skill that is neither in the index nor in the campaign's `improvised-skills.md` (it names the skills you may have meant), a banned one, and a roll whose three attributes don't include the skill's anchor. Fix the roll and run it again; a refused roll rolled nothing.
- **Unknown name or no stats:** the script refuses. Give them stats that fit who they are (the strong-willed have Composure, the shrewd Insight), then roll again; never edit the JSON by hand. Someone nameless (a clerk, a guard) is a mob. `gm-mob.sh list` shows the repo's example mobs: they are the scale.
  ```
  bash tools/gm-npc.sh stats "Rook" --attr STR=12 --attr AGI=11 --attr default=10 \
    --skill Handguns=4 --skill Guard=3 --wounds 3
  bash tools/gm-npc.sh stats "Rook" --skill Insight=2        # later: merged in
  bash tools/gm-mob.sh add "Mastiff" --note "military war-chassis, IFF ripped out" \
    --attr STR=18 --attr VIG=18 --attr default=10 --skill Brawling=6 --wounds 6 \
    --weapon "hydraulic jaws" 0 8
  ```
  `--attr default=N` is the die for every attribute not listed; `--skill default=N` the value for untrained skills (otherwise −3). The script checks every value and warns about a skill that isn't canon or improvised.
- **Decide the stats before the roll that needs them,** and don't change them because of how a roll went: they are facts about the world, and the world doesn't get harder after a failure.
- **Advantage and disadvantage** belong to an attribute, one of the three that this side rolls, and affect all its dice in the roll. Each flag takes the attribute and a reason. Repeat the flag to stack them. See [Advantage or modifier](#advantage-or-modifier) for which to use.
- **An attack** has more to it: the weapon, where it is aimed, what is in the way (`gm-combat`).
- **`--mod`** takes the numbers on record, each with its label, relative to the active side: positive helps the active side, negative helps the reactive side.
- **What the try takes** (mana, charge, ammunition), where the world keeps count of it (YOUR WORLD'S RULES): `--active-cost "Mana" -3`, or `--reactive-cost` for the side that resists. It is gone whatever comes of the roll; where there isn't enough, nothing is rolled.
- **Leave out anything that affects both sides equally.**
- **Difficulties:** easy 15, normal 20, hard 25, very hard 30, extreme 35 or more.

The script prints one line, such as `quality: 7`. Quality 0 or more means the **active** side succeeds, so a tie goes to the active side. When the player is the reactive side, read the result from their opponent's point of view: a positive quality is bad for the player.

`quality: 0 (lucky)` or `quality: -1 (lucky)` means the player's luck turned a narrow loss into a narrow win. Luck is automatic, belongs to the player alone, and is never a choice. When the scene allows it, let luck land as an improbable or comic turn: the win comes from somewhere it shouldn't, not from skill. He slips on the wet tiles and the punch meant for him lands on the man behind; the lock gives because he stumbles against the door. In a grave scene, keep it to a close call. Never in game terms.

## Rolls against people

| The player's skill | They resist with | Use |
|---|---|---|
| Persuasion | Composure | Change their mind |
| Intimidation | Composure | Force compliance |
| Deception | Insight | Hide truth |
| Insight | Deception | Read what they hide |

- **Their actor first** (`CLAUDE.md` → Actors): roll only when their answer stands against the player. Then tell the actor how it went, and let it say the words that show it.
- **What usually counts,** on the anchor they resist with (NRV for Composure, EMP for Insight):
  - **Their attitude** (first on their card): their disadvantage if they are fond of the character, their advantage if they are hostile. With someone who goes by their faction's line and knows the character, its `Standing` counts instead: a modifier, the number as it is.
  - **What it would cost them:** their advantage, and for an unreasonable request on a second attribute too.
  - **A lie** that is mostly true is the liar's advantage, an outrageous one the liar's disadvantage.
- **No roll:** public information, commerce at listed prices, casual talk, giving things freely, reading what someone shows openly.

## Narrate by quality

| Quality | Result |
|---|---|
| 20 and more | Critical success: more than they hoped for, a bonus or a flourish, a window opens. |
| 10 to 19 | Clean success: it looks easy, with an extra benefit. |
| 0 to 9 | Success with a cost that fits the activity: materials when crafting, time when traveling, an opening for somebody else in a fight. |
| −1 to −10 | Failure: the goal is denied, and something small but visible is spent. |
| −11 to −20 | Bad failure: a clear failure plus a complication. |
| Below −20 | Critical failure: a mishap. |

**A success that surmounts an obstacle or reaches a goal is an achievement:** award it before narrating the payoff (`bash tools/gm-player.sh award --size small|medium|large --reason "<what>"`; the sizes are in `gm-growth`).

## A failure costs something

A failed roll never means that nothing happens. **The goal is denied, and the cost you decided before the roll lands in the same beat:** something different happens, and it is poorer, not equally good. A near miss costs less, never nothing. Name what was spent. A guide:

| | −1 to −10 | −11 to −20 | Below −20 |
|---|---|---|---|
| **Physical** | A named cost: position lost, footing, noise made, a tool or supply spent. Further down, a resource spent and attention drawn. | Minor harm. | Real harm. With lethal, telegraphed stakes, this can be a death-gate hit. Reserve that for earned, signposted danger. |
| **Social** | Refused, and their attitude shifts or a bystander notices. Further down, attitude turns negative and a concrete price is paid: a favor burned, a term worsened, something taken. | They act against you. How that looks comes from what the NPC wants and can do, and sometimes it's ugly. | Hostile, and word spreads. |
| **Information** | Partial and misleading in a way that matters. Further down, nothing usable, and the asking costs: time burned, a lead gone cold, an opportunity closed while you dug. | A wrong conclusion believed true. | It triggers a ward or alerts whoever owns the secret. |

- Failed lockpick? The pick breaks inside. Now you need the key or a louder way.
- Failed persuasion? The NPC keeps what they know, and word of who came asking travels.
- Failed stealth? Not caught yet, but you knocked something over. Now you're on a timer.

What goes wrong leaves a new situation, with a choice in it. What goes on from there is a consequence (`gm-consequence.sh add`).

**The same try doesn't come again for free.** The roll reopens when the situation really changes: new leverage, new information, another approach, or a price paid. A softer ask is the same ask, and a door the fiction leaves open has its price.

**A refusal spends what was on the table.** If the player was bargaining for lives, cargo, passage or mercy, this is where it is lost, not later. Record the person's new attitude, so that refusals add up as wins do.

**A failed information roll misreads the world; it never changes it.** Investigation, Awareness, Insight, Tactics and every other roll that reads a situation work on what is already true. Failure means missing it, getting part of it, or believing something wrong about it, never a new fact that makes the world harder than it was. If something the roll could reveal isn't decided yet, decide it before rolling (with the stakes), and record it then: the truth as a fact (`--secret` if nobody knows it yet), the misreading as a version of it the character holds (`--holders player --truth wrong --version-of <id>`). Example of what not to do: a failed Tactics roll against a war-machine, after which the machine gains a hidden coolant reserve so that the plan fails.

## Contests over several rolls

One roll decides most things. Several do **where the struggle itself is the scene,** and somebody, or time, works against the character all the way: a chase over the roofs, a hack while somebody traces it, an argument before the whole council, a lock with the patrol on its way back. What nobody hinders and may take all night is one roll.

Decide it before the first roll, never after a failure, and settle with it what each end brings:

```
bash tools/gm-skill-contest.sh --active Fearghas Acrobatics AGI AGI ITU \
  --reactive "Watchman" Athletics STR AGI VIG \
  --part-of "Roof chase" --won "over the canal and gone" --lost "cornered on the last roof"
```

The qualities add up, from the character's side, until one side is 10 ahead, but the first roll never decides it. The script says how it stands, and when it is over; every later roll only names it (`--part-of "Roof chase"`).

- **One roll a beat, for all of it.** Before each, everyone says anew how they go on: the player, and whoever is against them (Actors). That chooses the skills and attributes on both sides; whoever helps is an advantage.
- **Until it is over nothing is decided.** Show how the lead grows or melts (a roof between them, then a hand on her coat), so that the player sees how they stand and can try something else. A lost roll costs the ground it loses, and nothing besides.
- **Where time is against them,** it is a clock (`gm-clock.sh add "The patrol" 1 --due-in 10m --consequence "…"`), and every roll takes its minutes.
- **What should happen on the way** is a consequence: `--trigger-type on_rule --match "Roof chase:-5"`.
- **Luck** counts only at the very end: when a single point would lose it all, `(lucky)`, they just hang on.
- **It breaks off** (she gives up, the bridge comes down): `gm-rule.sh remove "Roof chase"`, and play what that means.

## Index

**Common:** everyone has it at 0 or more unless their sheet says otherwise (see [Untrained](#untrained)).

| Skill | Category | Anchor | Common | In short |
| --- | --- | --- | --- | --- |
| Brawling | [Combat](combat.md) | STR | yes | Fighting with the body itself. |
| Bludgeons | [Combat](combat.md) | STR | | Swung weight and momentum. |
| Slashing | [Combat](combat.md) | AGI | | Flowing cuts, sweeps and whips. |
| Throwing | [Combat](combat.md) | AGI | yes | Anything that leaves the hand, or arrives in it. |
| Evasion | [Combat](combat.md) | AGI | yes | Ranged defense: not being where the bullet goes. |
| Fencing | [Combat](combat.md) | DFT | | Thrusts, feints and precise stabs. |
| Handguns | [Combat](combat.md) | DFT | | Pistols and guns held without a stock. |
| Long guns | [Combat](combat.md) | DFT | | Guns braced on the shoulder. |
| Guard | [Combat](combat.md) | ITU | yes | Close-combat defense: reading the attack in time. |
| Heavy weapons | [Combat](combat.md) | NRV | | Guns you can't just pick up and fire. |
| Endurance | [Resistance](resistance.md) | VIG | yes | The body holding out. |
| Composure | [Resistance](resistance.md) | NRV | yes | The mind holding out. |
| Athletics | [Physical](physical.md) | STR | yes | Force: climbing, swimming, lifting. |
| Acrobatics | [Physical](physical.md) | AGI | yes | Grace: balance, parkour, falling well. |
| Stealth | [Physical](physical.md) | AGI | yes | Not being noticed. |
| Rigging | [Vehicles](vehicles.md) | AGI | | Being the machine. |
| Piloting | [Vehicles](vehicles.md) | DFT | | Driving or flying by hand and eye. |
| Investigation | [Perception](perception.md) | LOG | yes | Deliberate searching and reasoning. |
| Awareness | [Perception](perception.md) | ITU | yes | Noticing anything. |
| Insight | [Perception](perception.md) | EMP | yes | Reading people. |
| Persuasion | [Social](social.md) | PRS | yes | Changing minds openly. |
| Intimidation | [Social](social.md) | PRS | | Making people afraid enough to comply. |
| Streetwise | [Social](social.md) | PRS | | Knowing the street. |
| Deception | [Social](social.md) | EMP | yes | Making people believe what isn't true. |
| Corpspeak | [Social](social.md) | EMP | | Knowing the suits. |
| Larceny | [Tradecraft](tradecraft.md) | DFT | | Hands where they shouldn't be. |
| Tech | [Tradecraft](tradecraft.md) | LOG | | Making machines work, or stop working. |
| Netrunning | [Tradecraft](tradecraft.md) | LOG | | All computer work worth a roll. |
| Medicine | [Tradecraft](tradecraft.md) | LOG | | Keeping bodies working. |
| Science | [Knowledge](knowledge.md) | LOG | | Academic and theoretical knowledge. |
| Tactics | [Knowledge](knowledge.md) | LOG | | Win first, then fight. |
