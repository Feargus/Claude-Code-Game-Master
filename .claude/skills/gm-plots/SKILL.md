---
name: gm-plots
description: A new plot for the character, main or side (the questions for the player, the ideas, the form it is recorded in), and what to do when the main plot has ended. Load when the player types /gm plot or asks for a story of some kind, when a command or the brief says that there is no main plot, when a favour grows into more, and while a world is made (/new-game, E).
---

# A new plot

The character has one **main** plot, their own trouble, which carries the campaign, and any number of **side** plots, small stories done in an evening or two. The factions make their plans themselves (`gm-factions`), and nobody looks for an antagonist (`CLAUDE.md` → The living world).

## When the main plot has ended

- **Its end gets a scene of its own:** what it has cost, who is there, what is different now. Whoever has won or lost by it hears of it (a fact they hold; a faction judges the character by it), and the actors of those who lost say what they want now.
- **Then some quiet.** No new trouble the same evening. The player decides how long it lasts, an evening or weeks (`gm-time.sh advance 3w --through`), and the world goes on meanwhile.
- **What the character takes up by themselves is the next main plot:** make it, without the questions. If they take up nothing, ask once the quiet is over.
- **After a success it is bigger:** it reaches more people, or somebody stronger has taken notice. After a failure it is smaller and closer: what can still be saved.
- **Or the campaign ends here,** if the player wants that. Then the actor of each of their people says in a sentence or two what has become of them, and you tell it as an epilogue.

## The questions

Out of character, in two messages at most; then go on exactly where the story stopped. Ask as at the start of a campaign: six suggestions that fit, numbered, a few words each, and a last line saying that they can answer in their own words or let the dice decide (`gm-dice.sh "1d6"`). What they have said already isn't asked again.

1. **What kind of story would they like?** A riddle, a conspiracy, somebody to save, a heist, a hunt, an old debt, a choice between two people: whatever fits this world and hasn't just been told.
2. **Which one, and how does it find them?** Ask the agent `plot-weaver` first: "What could come next? A side plot: <what they would like>." (or "A main plot: …"). It answers with a few ideas, each with what it grows from and a way in, both for you alone; put ideas of your own beside them. Show the player the ideas, and after them the ways in: people they have hardly met, places they haven't been to, the news. Never say what stands behind one.

## Making it

`bash tools/gm-plot.sh plan` takes all of it at once; its `--help` has the form. **The spine and the branches are yours.** Later the plot-weaver adds a detail here and there, where two plots cross, when the session ends.

- **What it grows from,** if an idea came with ids: read it first, `gm-note.sh show <id>`, or `gm-note.sh open <id>` if it is sealed.
- **The goal, and where it stands:** a problem that won't wait. The main plot is the character's own, the reason why tonight isn't like other nights.
- **Behind it:** what is really going on, and who knows it. One thing that nobody expects is enough; what else belongs to it goes on record as facts, `gm-note.sh beat --plot "<plot>"`. A fact is true or done by now, never what is still to come.
- **The branches:** two or three ways it can go, by what the character might do: whose side they take, what they find out too early, what they let pass. Each happens when the story gets there, and none is the right one.
- **The clock:** when it comes to a head if nobody interferes, a main plot in days or weeks, a side plot in hours or not at all. One clock, not a list of dooms. The signs are what somebody notices on the way.
- **The way in:** where the character comes upon it by themselves, as the player chose. At the start of a campaign there is none, since the story begins in the middle of it.
- **Not everything hangs together.** A link or two to what is there already is plenty, and a plot may be new from top to bottom, with people and places nobody has heard of. Make those first (`gm-npc.sh create`, `gm-location.sh add`).
