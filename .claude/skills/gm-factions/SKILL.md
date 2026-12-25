---
name: gm-factions
description: Factions — playing what one owes (a turn, a job for the character, an ask), a full turn for all, a faction's plot, and a new faction with its members and presence. Load when a [DO] line or the brief says one owes something, for /gm world, and when a faction, its plot or a site of theirs is made.
---

# Factions

A faction is a group with a goal: a gang, a corp, a church. What it does in its turn, the agent `faction` decides, who knows only what that faction knows; the script rolls it and records what came of it; you narrate what shows. So no faction acts on what only you know, and nothing it keeps to itself slips into your narration.

## What they owe

Factions act as game time passes: the faction bag draws them, and each one it draws is a `[DO]` line after a time step or a journey, which says how it is played, and is listed as FACTION TURNS OWED in the brief (`gm-faction.sh owed` lists them any time). Play a faction's own turn (and a joker) when it is listed, oldest first; one still owed comes back each time time passes. A job or an ask is for the character, in person, by message or by call: offer it when a moment fits; it comes back at each move until you do. Each command settles what was owed:

- **A faction's turn:** ask the agent, then `gm-faction.sh turn --only <faction>`; for a joker, a full turn (both below).
- **A faction's job:** it offers the character a complex action for its plot, in person, by message or by call (a message or call may hide who sends it), with a deadline the character knows: `gm-faction.sh job offer <faction> <<'EOF'`, then `{"action": "take", "power": "Covert", "who": "<npc>", "note": "<what they want done>", "due": "2d", "how": "<how they ask>"}` and a line `EOF`; the action is one of the complex ones (below). Then `gm-faction.sh job done <faction>` (it counts as the faction's success: its plan clock moves, Standing +1), `failed` (or the deadline passed, which the clock tells you: Standing −1, and the faction does it itself, rolled) or `refused` (the faction does it itself at once). What came of it you record yourself, as the output says: the truth for the faction, and versions for the others. A faction never loses its turn; the character can only delay it.
- **An ask:** `gm-faction.sh ask` draws one of the people with an attitude toward the character (hostile ones and the party too). At the next quiet moment they bring a request, in person, by message or by call; a hostile one makes a demand. Which one, their actor says, from what drives them and what they fear (`CLAUDE.md` → Actors). A favour is a beat; anything larger is a small side plot (`gm-plot.sh add … --kind side --owner "<npc>"`). If it can't fit, `ask --again` once.

## A turn

A turn drawn for **one faction** is one action of that faction; in **a full turn** (`/gm world`, a joker) every faction takes one.

1. **Ask.** Spawn the agent `faction` with "You decide for <Name>." and nothing more: it has all that its faction knows, and what you added might be what the faction can't know. For a full turn, one agent for each faction, all in one message. The call's description is only "Ask <Name>". The agent hands its decision to the script and answers "Decided for <Name>."; what it is you never learn, so don't ask.
2. **Play.** `bash tools/gm-faction.sh turn --only <faction>`, or `bash tools/gm-faction.sh turn` for a full turn, where each action is judged from the state before any of them. The script rolls, moves the powers, presence, relations and plans, and records the facts, at the time the turn was drawn. You record nothing.
3. **Narrate** what of it the character would notice, and only when they would: talk in the street once they are among people, a shop shut, more patrols where they stand. What everyone learns reaches them too. Most of it waits until they come across it.

**What really happened is `[SEALED]`:** a fact of the faction's own (of both sides of a deal, and of whoever was taken). You see who knows it and where it happened, not what it says; those who know it act on it, through their actors and in their faction's next turn. When the character looks into it (they search the place, follow someone who knows it, go after what others noticed), read it before you go on, `bash tools/gm-note.sh open <id>`, and let them find what can be found there. When someone tells them, `gm-note.sh tell <id> player --from npc:<who>` opens it too.

- **Actions:** simple ones change only numbers (`build` a power, `reinforce` presence at a place, `push` a rival's back). Complex ones cost 2 of the power used, 3 if they fail, and make facts: `strike` (a rival's presence at a place, by force), `seize` (a rival's asset, or a place), `take` (kidnap, arrest or blackmail someone), `spy`, `expose`, `deal` (a pact, a truce, a bribe).
- **Contests:** d6 + the power used against d6 + the rival's same power. A defender has no action; its power is its defence.
- **The plan moves by deeds:** a complex action that succeeds for the faction's plot moves its plan clock one segment; the portents on it fire by themselves. When the clock fills, its consequence fires: the plan succeeds. Play it out, then `gm-plot.sh complete` with the bigger plot that replaces it (below). A plan fails only in the story: the character stops it, or the faction can no longer pursue it (`gm-plot.sh fail`, with the smaller plot that replaces it).
- **Relations move by themselves:** hostile actions and deals change them, and so does taking presence from a rival where others are present; every pair drifts back toward its resting point as time passes.

A turn can't be undone. Faction turns are about the world, not the character, and time doesn't stop for them.

## A faction's plot

A faction's plot (its first, and each that replaces it) is written from its values and impulses and where it stands now: power, assets, leader, presence, relations. It touches the character only indirectly: it plays out in a place they know or frequent, or reaches them or their people because it reaches many (a rent rise, a raid on their street). It is never aimed at the character; that is the main plot's job. With it, in one go:

1. `gm-plot.sh add "<short name>" --owner faction:<id> --goal "<what they are after, a line>"`;
2. its plan clock, an event clock, with what happens when the plan succeeds: `gm-clock.sh add "<short name>" <2–6> --on event --text "<the plan>" --consequence "<the plan succeeds: what changes>" --plot "<plot>"`; each segment is one successful action for it;
3. the true plan as a fact the faction holds (`gm-note.sh "<the plan>" --holders faction:<id> --nowhere --plot "<plot>"`);
4. its portents: a lie or a half-truth each, about the plan, which the street or the public will hear when the clock reaches its segment. Each is a consequence whose text is the rumour as it will be believed, and which becomes a fact only then: `gm-consequence.sh add "<the rumour>" --offscreen --trigger-type on_clock --match "<clock>:<segment>" --fact --holders street --truth wrong|partial --version-of <the plan's fact id> --plot "<plot>"`. One portent on a clock of 2–3 segments, two on 4–6, spread evenly.

What a plot changes for good between two factions, when it succeeds or fails, is a consequence that moves the resting point of their Relation (`--rule-effect '{"rate_of": "Relation", "of": "kin+hardtop", "shift": 1}'`).

## A new faction

`gm-faction.sh create "<name>" --description "<what it is>"` before it acts in the story, with its impulses and values (what drives it; what it stands for or never does); then its ties (`tie`), its assets (`asset`), its power and relations (`gm-rule.sh set`; unset, each power is 3 and each Relation 0), its presence and its plot. `gm-faction.sh create --help` has every field. Its id never changes.

**Members:** `gm-faction.sh join`, or `gm-npc.sh create … --faction`. What a faction knows, every member knows: joining fires what waits on them learning it, leaving loses it (`tell` them what they take along).

**A secret membership** (`join --secret`: a secret society, a double agent) is known only to the faction's members: the card marks it SECRET. Someone finding out is a fact (`"Jax is in the Coven" --about npc:Jax --about faction:coven`) held by who found out; drop the flag (`join --open`) only when it is common knowledge.

**Presence:** `gm-location.sh presence "<site>" <faction>=N...`, 0 (known not to be there: a rival's headquarters) to 5 (they run it). Write it for each site as it is made; its locations share it.
