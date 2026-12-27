# /gm: choose a campaign and play

| Typed | Go to |
|---|---|
| `/gm` | The menu |
| `/gm end` | Stopping for now |
| `/gm plot`, with or without a wish | A new plot: the skill `gm-plots` |
| `/gm character`, or anything else of theirs (`inventory`) | The character |

What you show the player outside the story is plain and phone-friendly: numbered lists, no fenced boxes.

## The menu

`bash tools/gm-campaign.sh list`, shown as a numbered list: each campaign with its character and where they are, the active one marked, and NEW ADVENTURE as the last number. Wait for the player's number.

**A campaign:** `bash tools/gm-campaign.sh switch <name>`, then Going on.

**NEW ADVENTURE:** two questions, in one message.

1. **How do we make the world?**
   1. **Together:** a conversation about premise, tone, voice and rules of its own; you build it, they approve it. → `/new-game`
   2. **From one sentence** ("a drowned arcology where the rich live on the roof"): you build it without further questions. → `/new-game`
   3. **From a book** they provide, a novel or a module. → `/import`
2. **Who do you want to play?** Only if they know already: a character of their own, or a role from this world (from a book: someone the book has); what trouble they are in; fast (you propose a complete character) or slow (entry by entry). The interview comes once the world stands, and takes up what they say now.

## Going on

1. `bash tools/gm-session.sh context`, and read all of it. You play from it, and what it says is so, since everything is recorded as it happens; only where a plot stands is your own sentence from when it last moved, and facts newer than that count for more. Ask the agents that its `[DO]` lines name now, all in one message.
   **If it ends with "The story hasn't begun yet",** the world was left half made: go on with what it lists (`/new-game`).
2. Open the scene: where they are, who is there, what is going on. If anything there can carry news, let some in: `bash tools/gm-news.sh read 2`.

From here on you play as `CLAUDE.md` says.

## Stopping for now

The player says they're done, or types `/gm end`. **Record what is, invent nothing:** no event, arrival or reveal, here or elsewhere. The next time begins exactly where this one stops, in the middle of something if need be.

1. **Each plot that moved:** where it stands now, all of it in one sentence, `bash tools/gm-plot.sh stands "<plot>" "<…>"`. If the goal that this prints has been reached or lost, the plot has ended: `gm-plot.sh complete|fail "<plot>" "<what came of it>"` (an achievement, if the character brought it about).
2. **What hangs in the air,** and who is doing what: `bash tools/gm-session.sh pause "<…>"`, a note for yourself in the next brief. Never a fact: nobody in the story knows that it stops.
3. **The place,** if something there has changed for good: `bash tools/gm-location.sh describe "<place>" --add "<one detail>"`.
4. **What the people want now:** ask the actors of those in the scene, and of the companions (`CLAUDE.md` → Actors). Then `bash tools/gm-npc.sh aim` lists what everyone is after, and ends with a `[DO]` line for each agent to ask: all of them in one message.

Then tell the player where the story rests, who is where, and that all of it is recorded. Only what the character knows, and nothing that is still to come ("the priests come for Ishbel at 16:30" is yours); what has shown itself in play may be recalled ("something on Level 18 scraped, then went still").

## The character

`bash tools/gm-player.sh show` and `bash tools/gm-body.sh show`: the whole sheet with its numbers and the body picture, in an order that reads well on a phone.
