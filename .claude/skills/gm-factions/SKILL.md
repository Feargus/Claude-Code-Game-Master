---
name: gm-factions
description: Factions — playing what they owe (turns, a new plan, a job for the character, an ask), a faction's plot, and a new faction with its members and presence. Load when a [DO] line or the brief says something is owed, for /gm world, and when a faction, its plot or a site of theirs is made.
---

# Factions

A faction is a group with a goal: a gang, a corp, a church. What it does in its turn, what it is after next, and what it wants of the character, the agent `faction` decides, who knows only what that faction knows; the script rolls it and records what came of it; you narrate what shows. So no faction acts on what only you know, and nothing it keeps to itself slips into your narration.

## What they owe

Factions act as game time passes: the faction bag draws them. However many turns are owed, there is one `[DO]` for all of them, after a time step or a journey and in the brief, until they are played (`gm-faction.sh owed` shows it any time). A job or an ask is for the character: bring it when a moment fits. It comes back at each move, and waits a day; then the faction does the job itself, as a turn of its own, and whoever wanted something has found someone else. Each command settles what was owed:

- **Turns:** ask the agents, then `gm-faction.sh turn` (below).
- **A new plan,** once a faction's last one is over: its agent makes it (A faction's plot, below).
- **A faction's job:** the `[DO]` names the faction among those to ask, and its agent writes the offer: what the character is told, what it pays, who brings it, by when, and, `[SEALED]`, what they aren't told. When a moment fits, first of all `gm-faction.sh job offer <faction>`: it starts the deadline, prints the offer and lets the faction's people know it. Play it from there: whoever brings it is played by their actor, and may haggle or let something slip. Then `gm-faction.sh job done <faction>` (it counts as the faction's success: its plan clock moves, Standing +1; what the character did you record yourself), `failed` (or the deadline passed, which the clock tells you: Standing −1) or `refused`; after both the faction does it itself at once, as it had decided for that case. When the character asks a faction for work: `gm-faction.sh job wanted <faction>`.
- **An ask:** `gm-faction.sh ask` draws one of the people with an attitude toward the character (hostile ones and the party too), and says what to ask their actor: what they want, what they would give for it, and how they go about it. It stays on the list until they have come with it. A favour is a beat; anything larger is a small side plot. If it can't fit, `ask --again` once.

## Turns

A turn is one action of one faction; a joker (and `/gm world`) is a turn of every faction at once.

1. **Ask.** Spawn the agent `faction` once for each faction that the `[DO]` names, all in one message, with "You decide for <Name>." and nothing more: it has all that its faction knows, how many turns it has included, and what you added might be what the faction can't know. The call's description is only "Ask <Name>". The agent hands its decisions, and a new plan or the offer of a job if it owes one, to the script and answers "Decided for <Name>."; what they are you never learn from it, so don't ask.
2. **Play.** `bash tools/gm-faction.sh turn` plays them all, in the order they were drawn, each on what the ones before it have changed. The script rolls, moves the powers, presence, relations and plans, and records the facts, each at the time its turn was drawn. You record nothing.
3. **Narrate** what of it the character would notice, and only when they would: talk in the street once they are among people, a shop shut, more patrols where they stand. What everyone learns reaches them too. Most of it waits until they come across it. After a long time gone by, tell what has changed meanwhile, not turn by turn.

**What really happened is `[SEALED]`:** a fact of the faction's own (of both sides of a deal, and of whoever was taken). You see who knows it and where it happened, not what it says; those who know it act on it, through their actors and in their faction's next turn. When the character looks into it (they search the place, follow someone who knows it, go after what others noticed), read it before you go on, `bash tools/gm-note.sh open <id>`, and let them find what can be found there. When someone tells them, `gm-note.sh tell <id> player --from npc:<who>` opens it too.

- **Actions:** simple ones change only numbers (`build` a power, `reinforce` presence at a place, `push` a rival's back). Complex ones cost 2 of the power used, 3 if they fail, and make facts: `strike` (a rival's presence at a place, by force), `seize` (a rival's asset, or a place), `take` (kidnap, arrest or blackmail someone), `spy`, `expose`, `deal` (a pact, a truce, a bribe).
- **Contests:** d6 + the power used against d6 + the rival's same power. A defender has no action; its power is its defence.
- **The plan moves by deeds:** a complex action that succeeds for the faction's plot moves its plan clock one segment; the portents on it fire by themselves. When the clock fills, its consequence fires: the plan succeeds. Play it out, then `gm-plot.sh complete`. A plan fails only in the story, when the character or someone else has put its goal out of reach: `gm-plot.sh fail`.
- **Relations move by themselves:** hostile actions and deals change them, and so does taking presence from a rival where others are present; every pair drifts back toward its resting point as time passes.

A turn can't be undone. Faction turns are about the world, not the character, and time doesn't stop for them.

## A faction's plot

A faction's plot is its plan: a goal, a clock on which every success for it is a step, and what others hear of it on the way.

**When it ends, the faction makes the next one.** `gm-plot.sh complete|fail "<plot>" "<what came of it>"` says whom to ask, and the agent hands the new plan to the script. You read what the faction is after, what will be heard of it on the way and what changes when it works; how it means to get there is `[SEALED]`. A new faction that comes up in play gets its first plan the same way: ask its agent.

**In a new campaign you write each faction's first one,** from its values and impulses and where it stands: power, assets, leader, presence, relations. It touches the character only indirectly: it plays out in a place they know or frequent, or reaches them or their people because it reaches many (a rent rise, a raid on their street). It is never aimed at the character; that is the main plot's job. With it, in one go:

1. `gm-plot.sh add "<short name>" --owner faction:<id> --goal "<what they are after, a line>"`;
2. its plan clock, an event clock, with what happens when the plan succeeds: `gm-clock.sh add "<short name>" <2–6> --on event --text "<the plan>" --consequence "<the plan succeeds: what changes>" --plot "<plot>"`; each segment is one successful action for it;
3. the true plan as a fact the faction holds (`gm-note.sh "<the plan>" --holders faction:<id> --nowhere --plot "<plot>"`);
4. its portents: a lie or a half-truth each, about the plan, which the street or the public will hear when the clock reaches its segment. Each is a consequence whose text is the rumour as it will be believed, and which becomes a fact only then: `gm-consequence.sh add "<the rumour>" --offscreen --trigger-type on_clock --match "<clock>:<segment>" --fact --holders street --truth wrong|partial --version-of <the plan's fact id> --plot "<plot>"`. One portent on a clock of 2–3 segments, two on 4–6, spread evenly.

What a plot changes for good between two factions, when it succeeds or fails, is a consequence that moves the resting point of their Relation (`--rule-effect '{"rate_of": "Relation", "of": "kin+hardtop", "shift": 1}'`).

## A new faction

`gm-faction.sh create "<name>" --description "<what it is>"` before it acts in the story, with its impulses and values (what drives it; what it stands for or never does); then its ties (`tie`), its assets (`asset`), its power and relations (`gm-rule.sh set`; unset, each power is 3 and each Relation 0), and its presence; last, ask its agent for its plan (above). `gm-faction.sh create --help` has every field. Its id never changes.

**Members:** `gm-faction.sh join`, or `gm-npc.sh create … --faction`. What a faction knows, every member knows: joining fires what waits on them learning it, leaving loses it (`tell` them what they take along).

**A secret membership** (`join --secret`: a secret society, a double agent) is known only to the faction's members: the card marks it SECRET. Someone finding out is a fact (`"Jax is in the Coven" --about npc:Jax --about faction:coven`) held by who found out; drop the flag (`join --open`) only when it is common knowledge.

**Presence:** `gm-location.sh presence "<site>" <faction>=N...`, 0 (known not to be there: a rival's headquarters) to 5 (they run it). Write it for each site as it is made; its locations share it.
