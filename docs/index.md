# How the game works

These pages are for people, not for the GM. They say in plain words what each part of the game
does, what runs by itself, and what you can change. Where a page and the code differ, the code is
right.

## Who does what

- **You** say what your character says, does and wants.
- **The GM** is Claude with the instructions in `CLAUDE.md`, `.claude/skills/` and
  `.claude/commands/`. It judges what you do, plays everybody without a name, and tells the story.
- **The agents** (`.claude/agents/`) are Claudes of their own that know only their side, so that
  nobody acts on what only the GM knows. One plays each person with a name, one decides for each
  faction. Others give the people their secrets, write the news, find where plots cross, and look
  whether anything got lost in the records.
- **The scripts** (`tools/gm-*.sh`, the code in `lib/`) keep the records, roll the dice and do all
  the arithmetic. They move the world while time passes in the game, and tell the GM what to do next.

## What runs by itself

Nothing has to be started by hand, and nothing moves while no time passes in the game.

| What | When | More |
|---|---|---|
| Clocks that run on the calendar, and what waits for a place, a person or a moment | with every step of time and every move | [The living world](modules/living-world.md) |
| The factions: their turns, plans and jobs | drawn as time passes, two or three times in a session | [Factions](modules/factions.md) |
| How each faction regards your character | when it has learned something of them | [Factions](modules/factions.md#how-it-regards-the-character) |
| What people do about what they want | at the time they have set for it | [People](modules/npc-model.md#what-they-are-after-now) |
| The news | every few hours of the game | [The living world](modules/living-world.md#the-news) |
| A world's own rules: air that runs out, a debt that grows | with every step of time | [The world's own rules](modules/world-rules.md) |
| Wounds and luck come back | as time passes | [The character](modules/player-character.md) |
| Drunk, exhausted, poisoned: the rolls count it, and it ends | in every roll it touches, and as time passes | [The character](modules/player-character.md#what-they-are-for-a-while) |
| Skills improve with use | after a roll | [The character](modules/player-character.md#growth-xp-levels-skills-that-learn) |
| Links between a new fact, the plots and the people | as it is recorded | [Recall by meaning](modules/campaign-memory.md) |
| The story is written along, and compared with the records | after every turn, and at `/gm end` | [One turn of play](flows/play-turn.md#nothing-gets-lost) |

**What you can change** by a word in play, in the instructions or in the code: [levers](levers.md).

## All pages

| Page | What it covers |
|---|---|
| [levers.md](levers.md) | What you can change, and where |
| **How things go** | |
| [play-turn.md](flows/play-turn.md) | One turn of play, and how nothing gets lost |
| [new-campaign.md](flows/new-campaign.md) | A new world, your own or a book's, up to the first scene |
| [onboarding-and-death.md](flows/onboarding-and-death.md) | Who you are at the start, and what follows when the character dies |
| **The parts** | |
| [living-world.md](modules/living-world.md) | Time, what waits for its moment, clocks, plots, the news |
| [factions.md](modules/factions.md) | What factions are, what they do, and what they think of you |
| [npc-model.md](modules/npc-model.md) | People: what they know, hide and want, and who plays them |
| [player-character.md](modules/player-character.md) | The character: creation, harm, growth, death |
| [world-rules.md](modules/world-rules.md) | Rules that only one world has |
| [world-bible.md](modules/world-bible.md) | What a world is, how it is told, and what it plays with: guns, vehicles, chrome |
| [netrunning.md](modules/netrunning.md) | Runs through computer systems, in a world that has them |
| [scene-context.md](modules/scene-context.md) | What the GM is shown, and when |
| [campaign-memory.md](modules/campaign-memory.md) | Finding facts by what they mean |
| [rag-stack.md](modules/rag-stack.md) | Looking things up in a campaign's book |
| [entity-graph.md](modules/entity-graph.md) | Names and ids: how people, places and plots are found and linked |
| **For changing the game** | |
| [what-stands-where.md](conventions/what-stands-where.md) | What belongs in `CLAUDE.md`, a skill, a command file, an agent or a script's output |
| [tool-wrapper-contract.md](conventions/tool-wrapper-contract.md) | How the commands are built, and how they take their words |
| [output.md](conventions/output.md) | What the commands print |
| [claude-code-messages.md](conventions/claude-code-messages.md) | What Claude Code itself tells the GM and the agents |
| [schema-reference.md](schema-reference.md) | Every file of a campaign |
