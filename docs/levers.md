# Levers: what you can change, and where

There are three ways, from the easiest to the deepest.

## Say it in play

Write to the GM out of character, `(OoC: …)`. That is enough for whatever belongs to one campaign:

| You would like | What the GM changes |
|---|---|
| another tone, another person or tense | the [world bible](modules/world-bible.md) |
| a world without guns, or with ships | what it [plays with](modules/world-bible.md#what-a-world-plays-with) |
| one of the world's own rules faster, milder, gone, or a new one | the [rule](modules/world-rules.md): its limits, its pace, its results |
| such a rule judged otherwise | its cases: one becomes fixed or is banned only on your word |
| a skill made for this world, or one of those never used again | `gm-skill.sh add` or `ban`; they stand in the campaign's `improvised-skills.md` |
| a story of a certain kind | `/gm plot` |
| something on record put right | there is a command for everything on record |

## Change the instructions

They are plain text, and count from the next session on.

| What it changes | Where |
|---|---|
| When dice are rolled, how deadly the game is, how the story is told | `CLAUDE.md` |
| Difficulties, what counts as an advantage, what a failure costs, how a result is told | `.claude/skills/gm-skills/SKILL.md` |
| The skills themselves, and examples of enemies | the other files in `.claude/skills/gm-skills/`; machines, guns, vehicles, chrome, netrunning, magic and a world's own in `.claude/skills/system-…`, `magic-…` and `world-…` |
| Weapons, aiming, wounds, healing, repair | `.claude/skills/gm-combat/SKILL.md`; the numbers of guns in `system-firearms` |
| How loud each thing is that an icon does in a computer system; what its ICE is like; what makes a good system | in `.claude/skills/system-netrunning/`: the table in `SKILL.md` (the scripts read it from there), `mobs.json`, `systems.md` |
| The ready-made conditions (drunk, exhausted): what each does, and how long it lasts | the table in `.claude/skills/gm-conditions/SKILL.md`; the scripts read it from there |
| What earns XP, and how a level-up goes | `.claude/skills/gm-growth/SKILL.md` |
| How a new plot comes about | `.claude/skills/gm-plots/SKILL.md` |
| How people, factions, secrets, news and crossings are written | the agent's file in `.claude/agents/` |
| The questions before a new world or a new character | `.claude/commands/new-game.md`, `create-character.md` |

## Change a number

Each stands near the top of its file in `lib/`, with a comment. Most are first guesses, meant to be
changed after play. `uv run pytest` shows afterwards what else counted on one.

| What it changes | File | Name |
|---|---|---|
| **The pace of the world** | | |
| How often something is drawn for the factions | `faction_rules.py` | `minutes` in `bag_rule` |
| How many of the draws are turns, jobs, requests or nothing | `faction_rules.py` | `OWN_TOKENS`, `JOB_TOKENS`, `BLANKS` |
| How long a job or a request waits for its moment | `faction_rules.py` | `WAITS` |
| How fast two factions get over a quarrel, or cool down | `faction_rules.py` | `RELAX_DAYS` |
| How many steps a faction's plan may have | `faction_plan.py` | `STEPS` |
| From when a faction acts against or for the character unasked | `regard.py` | `FAR` |
| How often a piece of news comes along, and how many at once | `news.py` | `EVERY`, `ALONG` |
| How much of the news is true | `news.py` | `REAL`, `REAL_SHARE` |
| How many crossings of two plots there may be | `weave.py` | `AT_ONCE`, `WAITING` |
| **Rolls and fights** | | |
| What a skill counts that nobody has learned | `skill_contest.py` | `UNTRAINED` |
| How far ahead one side must be to win a struggle over several rolls, when the GM asks for nothing else | `roll_counters.py` | `ENOUGH` |
| How good a hit has to be for one more wound | `attack.py` | `POINTS_PER_WOUND` |
| What aiming costs | `attack.py` | `AIM` |
| How many wounds a part of the body takes, and where the last one kills | `body.py` | `FLESH_BOXES`, `FATAL` |
| From when a hurt zone hampers, for any number of boxes | `body.py` | `state` |
| How fast wounds heal and luck returns, and what care does | `body_time.py` | `HALF_LIFE_DAYS`, `LUCK_HALF_LIFE_DAYS`, `REST`, `FIRST_AID`, `DOCTOR` |
| From which trace on the ICE comes, hunts and throws out, and how fast a trace fades | `nets.py` | `FLICKERS`, `PLAIN`, `BLAZES`, `FULL`, `FADES` |
| What a bite of ICE does, and how long hiding from it or fighting it off helps | `net_ice.py` | `BITE`, `SYMPTOMS`, `SYMPTOM_LASTS`, `PAST`, `STUNNED`, `GONE` |
| **Growth and beginnings** | | |
| What a roll teaches, and how much a skill point takes | `growth.py` | `LEARNING_BANDS`, `LEARNINGS_PER_RANK` |
| XP for a skill point, an enemy, an achievement | `growth.py` | `XP_PER_RANK`, `XP_PER_WOUND_SQUARED`, `ACHIEVEMENT_SHARE` |
| What a new character has where nothing is said | `new_character.py` | `DEFAULT_ATTRIBUTE`, `DEFAULT_LUCK`, `DEFAULT_CREDITS` |
| **People** | | |
| Who has a habit, and who a tell | `sheet.py` | `drawn` |
| Whether what someone hides is harmless or weighs | `cast.py` | `LOT` |
| **What the GM is shown** | | |
| How many facts a card lists | `cards.py` | `PER_LIST` |
| How many secrets of a plot the brief shows, and how many new facts | `brief.py` | `SECRETS_PER_PLOT`, `LATEST` |
| When two texts count as meaning the same | `recall_notes.py`, `recall.py` | the names in capitals, each with what was measured |
