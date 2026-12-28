# Factions

Gangs, corps, churches, the police: groups with a goal of their own, who act whether the character is
there or not (`gm-faction.sh`, `lib/factions.py`). For each of them an agent decides
(`.claude/agents/faction.md`), who knows only what that faction knows.

## What a faction is

- **What drives it:** one to three impulses, and one or two values, which it stands for or would never
  betray. How it sees the others, in a line each.
- **Power,** 0 to 10, in four numbers: Military, Economic, Political, Covert. About 3 on average.
- **Presence** at a place, 0 (never there) to 5 (they run it). From 4 on it has eyes there, and knows what
  can be seen.
- **Relations** with the others, −5 (open war) to +5 (allies). What they do to each other moves them, and in
  the weeks after that they go back to where they have long been.
- **Members.** What the faction knows, every member knows. What a member learns, the faction learns only
  when they tell it. Some memberships are secret.

## When it acts

As time passes, tokens are drawn from a bag (`lib/faction_rules.py`), two or three in a session:

| Token | What it brings |
|---|---|
| a faction's own | a turn for this faction |
| its job token | it has a job for the character |
| the people's | somebody the character knows wants something of them |
| the joker | a turn for every faction at once |
| a blank | nothing |

However much time has passed, the GM gets one message for all that is owed, and each faction is asked
once for all of its turns.

## A turn

1. **What it sees** (`gm-faction.sh mind`): its own plan and strength, and the facts it holds. Of the others
   only what anyone could see.
2. **What it does** (`gm-faction.sh decide`): one action for each turn, and beforehand what really happens if
   it succeeds or fails, and who notices what of it.
3. **What comes of it** (`gm-faction.sh turn`, `lib/faction_turns.py`): the script rolls the turns in the order
   they were drawn, moves the numbers and the plans, and records the facts.

| Action | What it does |
|---|---|
| build, reinforce | more power; more presence at a place |
| push back | less presence for a rival there |
| strike | a blow against a rival's presence at a place |
| seize | takes something that is the rival's |
| take | kidnaps, arrests or blackmails somebody |
| spy, expose | learns a secret of the rival; makes one known |
| deal | a pact, a truce or a bribe |

Building up, reinforcing and pushing back cost nothing. The others cost power, more if they fail, and leave
traces. A contest is one die for each side plus the same kind of power.

## Its plan

A faction makes its plan itself (`gm-faction.sh plan`, `lib/faction_plan.py`): the first one when the
world is made, and a new one when the last has succeeded or failed. The plan is a plot with a clock of a few
steps. Every deed that succeeds for it moves it a step, and others hear something of it on the way. The GM
knows what the faction is after, but not how it means to get there.

## What really happened is sealed

What a faction really did is a fact whose text the GM sees only as `[SEALED]`, so that it can't slip into
the story. The GM reads what others noticed, and tells what of that the character would see. Those who
know the fact act on it: the members through their actors, the faction in its next turn. It opens when the
character or the street learns it, or when the character looks into it.

## Jobs and requests

- **A job** (`lib/faction_jobs.py`) is written by the faction's agent: what the character is told, what it
  pays, who brings it, and what they aren't told. If the character refuses or fails, the faction does it
  itself.
- **A request** comes from a person, and their actor says what they want and how they go about it.

Both wait about a day for a moment that fits. After that the faction does the job itself, and whoever
wanted something has found somebody else.

## How it regards the character

`Standing`, −5 (an enemy) to +5 (one of their own); with the police it is the heat. The faction's agent
judges it, by what the faction knows of the character (`gm-faction.sh regard`, `lib/regard.py`). **So what
nobody saw costs nothing until it comes out.** A faction learns of the character

- from its people: when a scene ends, the actor of whoever belongs to it says what they tell it, and
  when. Until then the character can stop them;
- from its eyes at a place;
- from anybody else who tells it.

A fact that doesn't name the character ("a woman with a chrome arm") isn't held against them until the
faction finds out who it was.

With the number comes a line, what its people are told of the character, and their actors go by it: which
doors open, what tone they take. An enemy or a friend may also do something about the character unasked.
The GM doesn't know what, until it happens. As time passes, the number goes back towards what the faction
won't forget.

## Related

- [The living world](living-world.md): clocks, plots and the news
- [People](npc-model.md): members, and what they tell their side
- [The world's own rules](world-rules.md): power, relations, the bag and `Standing` are built from the same blocks
