# /new-game: make a world, and begin in it

You make what the first evening needs, not a planet: the rest grows in play (`CLAUDE.md` → The living world).

**The order:** the world's frame, with factions that are after something already (A–C), then the character (D), then the people and places around them, and last of all the character walks in (E). So the world is in motion before they come into it and doesn't turn around them, and yet the people they meet first are their own. None of those is shown to the player before play.

- **Together:** A to E, and the player decides at every step.
- **From one sentence:** B to E. The sentence is the only question about the world. The premise is that sentence with what fits it; genre bend, tone, themes and voice grow from it; it is told in the second person, present tense, unless they asked for another. It gets no rules of its own: say so in a line when you ask for the sentence, and that they can have some (a pressure that grows, a price for power: the air running out, a debt that grows by itself); if they want any, load `gm-rules` and suggest one to three. Nothing else waits for approval, and where and when it starts is yours to choose. Only the character is asked for (D).

Everything is made with the commands you play with, one step after the other. What is refused, put right, and go on.

---

## A. The questions

One at a time, in plain text: six suggestions that fit what they have said so far, numbered, a few words and a short line each, and a last line saying that they can answer in their own words. (Not AskUserQuestion: it holds only four.)

1. **The premise,** in a line ("Conan, but on a drowned coast").
2. **The tone.**
3. **The magic:** how much there is, and what it costs. In a world without: the tech, and how much chrome is in people.
4. **The place:** what kind of city, coast or ship.
5. **The genre bend,** the question that matters most: what sets this world apart from every other of its genre. Suggest commitments that change what can happen, not moods: "magic is paid for in blood, and only villains pay" (sword and sorcery), "no villains, only systems" (cyberpunk), "what is wrong is the village itself" (folk horror).
6. **The voice:** whose prose it is told in, one author or two blended (Howard, Le Guin, Gibson, Pratchett), so that it reads like somebody's and not like anybody's.
7. **Person and tense,** the same in every reply: first the default, second person, present tense ("You climb down the ladder."), then the third person ("She climbs…") and the past tense ("She climbed…").
8. **Rules of its own.** Load `gm-rules`. While they talked you have listened for what could be one (a pressure that grows, two things that pull against each other, a price for power): suggest one to three, each in a plain sentence ("The water level could be a counter that rises by itself"). They pick, change or drop them.

## B. The bible and the factions

```bash
bash tools/gm-campaign.sh create "<the world's name>"
```

**The bible** keeps the world itself: the brief shows it at the start of every session, and what you invent in play fits it. The command says what it still lacks; given again with some of the fields, it changes only those.

```bash
bash tools/gm-bible.sh write <<'EOF'
{
  "name": "<the world's name>",
  "premise": "<what the world is, in two to four sentences: where, who lives there, how much magic or chrome>",
  "genre_bend": "<the commitments, in a sentence or two>",
  "tone": "<a sentence or two>",
  "themes": ["<three to five, a line each>"],
  "voice": {
    "narration": "<person and tense: 'second person, present tense'>",
    "style": "<the author's prose as a fingerprint, its rhythm, diction and imagery: 'Howard's terse, muscular cadence; sensory violence; archaic but plain diction', never 'epic fantasy'>",
    "sample_passages": ["<two or three short ones of your own, in that voice, person and tense>"]
  },
  "glossary": {"<a word of its own>": {"description": "<what it means here, a line>"}},
  "currency": "<its word for money, plural: 'tallies'>",
  "packages": ["<what it plays with, below>"]
}
EOF
```

**What it plays with** (`packages`): the skills, numbers and enemies that not every world has. One world at most, one magic at most, and as many systems as it really has; load each one you take. None that doesn't fit: a world of swords has no firearms.

| Package | For a world with |
|---|---|
| `world-dystopia` | corporations above and the street below |
| `world-medieval` | walls, lords and guilds, and everything made by hand |
| `magic-elements` | magic that can do many things: one says what is to happen, by fire, water, earth, air, life, spirit or death |
| `system-machines` | engines, electricity, laboratories: almost every one from the age of steam on |
| `system-firearms` | guns |
| `system-vehicles` | cars, boats with engines, aircraft, walking machines |
| `system-chrome` | machines built into bodies |
| `system-netrunning` | runs through computer systems: a map to be decoded, ICE on its rounds, a trace that grows |

A cyberpunk world takes the dystopia and all systems, a gangster story of the 1930s machines, firearms and vehicles, sword and sorcery the medieval world, a ghost story in a village today machines and nothing else. What no package has you make for this world: a craft, or a magic that is one narrow art (asking the dead), is a skill of its own, `gm-skill.sh add "<name>" <ATTR> "<what it is>"`. **What magic costs** is one of this world's own rules, if it costs anything (`gm-rules`).

**The factions:** three to five groups with a goal, a gang, a corp, a church, the claimers on the plain.

```bash
bash tools/gm-faction.sh create "<name>" --id "<short id>" --kind "<gang, megacorp…>" --description "<what it is, a sentence or two>" --impulses "<what drives it>"... --values "<what it stands for, or never does>"... --power Military=N Economic=N Political=N Covert=N
bash tools/gm-faction.sh tie "<id>" "<other id>" "<how the one sees the other>"
bash tools/gm-rule.sh set "Relation" "<id>+<other id>" N
```

- **Each** has one to three impulses, and one or two values, only where it really cares. **Its power** is 0 to 10 in each of the four, about 3 on average (and if left out), shaped by what it is: the police strong in Military, weaker in Economic; a megacorp rich and political, with little muscle of its own; a street church political and poor. No people yet, but for a leader whom the whole city knows by name.
- **Two to four ties,** which can run both ways and look different from each side: groups without any are a cast list, not a world. **The Relation** is how the two stand, −5 open war to +5 allies: what the words of the tie say (the value between, if they see it differently), and also for other pairs whose descriptions imply one, like the police and the gang they raid; left out, it is 0. It is where the two drift back to as well (another point: `gm-rule.sh rate "Relation" … --toward N`).

**The places:** settle on the handful of districts and landmarks the story will move between.

**Together:** the player approves it before you go on. Show them `bash tools/gm-bible.sh review`, with those places, a sentence on each faction, and the rules you suggest, each with its numbers and its cases (`gm-rules`, "Cases"): how you will judge it in play.

## C. The frame

1. **The world's own rules,** as approved, in the forms of `gm-rules`: `gm-rule.sh define`, and `gm-rule.sh set` for what the world and the factions start with. What is no mechanic (prices, customs): `gm-rule.sh plain`.
2. **The places,** those districts and landmarks and each faction's stronghold, with who is around where; and a few of the world's own words. No people yet, and no kinds of enemy: each is made in play, when the first one appears.
   ```bash
   bash tools/gm-location.sh add "<place>" "<where it is>" --exit "<place>" "<how one gets there>"
   bash tools/gm-location.sh presence "<place>" <id>=N ...
   bash tools/gm-glossary.sh add "<word>" "<what it means here>"
   ```
   Every place but the first comes with its exits, one `--exit` for each place on record it leads to: the party can only go where they lead, so give all the ways the world has now. Presence is 0 (never there: a rival's headquarters) to 5 (they run it).
3. **What each faction is after.** It makes its first plan itself, before there is a character it could be about: ask the agent `faction` once for each, all in one message, "You decide for <Name>." and nothing more, and wait. Then read what they are after, `bash tools/gm-plot.sh list`; how they mean to get there is theirs to know. What follows grows out of this too: who gains by it, who loses, who does the work.

## D. The character

Tell the player in a few lines what world they are in, then run the `/create-character` interview.

## E. The character's world

Built around the character, now that they exist. The player sees none of it until play.

**Until the story begins, nobody is there to learn anything:** a fact is known to nobody unless you say who knows it (`--holders`). So whatever is secret goes on record before the character walks in, which is the last step. What turns out to be missing later is recorded in play.

1. **Where and when it starts.** Ask, with a fitting suggestion of your own: a place, a scene, a moment. It is the last question before play.
   ```bash
   bash tools/gm-time.sh set "<YYYY-MM-DD HH:MM>"
   ```
2. **`Standing`,** how each faction regards the character: a rule that every world has, in its own words. The number is not yours to give: each faction judges the character itself, by what it knows of them (7). So record what that is, by the character's name, wherever they aren't a stranger, from their background and trouble: what they did for it or to it, what it holds against them, what it wants back.
   ```bash
   bash tools/gm-rule.sh define <<'EOF'
   [{"name": "Standing", "block": "counter", "held_by": "faction", "known": false, "range": [-5, 5], "start": 0,
     "summary": "<how a faction regards the character: friend, stranger, enemy>",
     "when": "The character helps, crosses, robs or embarrasses a faction, and it hears of it.",
     "rate": {"by": 1, "every": "14d", "toward": 0},
     "cases": [{"case": "<something the character could do here>", "then": "<-2 with whom, or no change, and why>"}],
     "results": [{"from": -5, "to": -3, "text": "<an enemy, in this world: which doors are shut to them, how they are treated, what is passed on about them>"},
                 {"from": -2, "to": -1, "text": "<not welcome: a hint of it>"},
                 {"from": 1, "to": 2, "text": "<well liked: a hint of it>"},
                 {"from": 3, "to": 5, "text": "<one of their own: which doors open, how they are treated, what they are told>"}]}]
   EOF
   bash tools/gm-note.sh "<what it knows of the character>" --holders faction:<id> --about player
   ```
3. **Their places,** 4 to 8: where they sleep, work and drink, the street between, and the place where it starts (a street, a room, a deck), with 2 to 5 exits one can see from there. That place and its exits get what they are like, a sentence or two: what is there every time one comes, not the moment. The others can wait until the story goes there.
   ```bash
   bash tools/gm-location.sh add "<place>" "<where it is>" "<what it is like>" --exit "<place>" "<how one gets there>" --alias "<short name>"
   bash tools/gm-location.sh add "<place>#<a room or an alley of it>" "<where in it>" "<what it is like>"
   bash tools/gm-location.sh describe "<a place of the frame>" "<what it is like>"
   bash tools/gm-location.sh presence "<place>" <id>=N ...
   ```
4. **Their people,** about 6 to 10, invented from the character and the world as it moves now: people of their own (a friend, family, someone they owe or who owes them, a rival, the one they wouldn't sell out), and the faces of the factions they will meet (the bouncer at their door, the cop on their street, the boss's right hand).
   ```bash
   bash tools/gm-npc.sh create "<Name>" "<who they are>" ["<attitude towards the character: adjectives>"] --location "<place>" --alias "<short name>" [--faction <id>] [--background "<one sentence>"]
   ```
   - **Each needs a way back into the story of its own:** a usual place (`--location`: its card names them whenever the story goes there), or a part in the opponent's clock or a consequence. Someone who is only "in the scene" now is forgotten afterwards.
   - **The 2 to 4 who are there when it starts,** someone the character cares about among them, also get a look and a personality that fit the bible: `--physique --style --presence --big-five "O1 C0 E2 A-1 N1" --voice --drive`. The others get theirs when they walk on.
   - **What the character knows of everyone they would know,** a sentence each: who they are to them, and what anyone like them would know. The narration introduces them by it.
     ```bash
     bash tools/gm-note.sh beat <<'EOF'
     [{"fact": "<what the character knows of them>", "holders": ["player"], "about": ["npc:<Name>"]}]
     EOF
     ```
5. **The main plot: the character's trouble,** made concrete, with whoever stands behind it, and a clock that runs whether the character does something or not. Load the skill `gm-plots` ("Making it") and hand it in with `bash tools/gm-plot.sh plan`.
6. **What else is hidden,** as facts, each with who knows it (`"holders": []` for what nobody knows yet), in as many calls as you like: the rest of what is behind the trouble, what the people around the character hide from them.
   ```bash
   bash tools/gm-note.sh beat --plot "<plot>" <<'EOF'
   [{"fact": "<a secret>", "holders": ["<who knows it: npc:<name>, faction:<id>, street, player>"]},
    {"fact": "<what somebody wrongly believes of it>", "holders": ["<who>"], "truth": "wrong", "version_of": "#1"}]
   EOF
   ```
7. **What the agents add.** They go by everything on record, so ask them once it is all there, in one message, and wait:
   - `secret-keeper`, "Give the cast what is theirs.": what everyone keeps to themselves, which you don't get to read, and what ties them to each other;
   - `newsmonger`, "Write the news.": what carries the news in this world, and the first of it;
   - `plot-weaver`, "Weave the plots. The story begins at <place>.": what happens where all these plots cross;
   - `faction`, "You decide for <Name>.", once for each that knows something of the character: how it regards them, and what its people are told.
8. **Begin.** The character walks in, with whoever is there:
   ```bash
   bash tools/gm-session.sh begin "<place>" "<who is there>"...
   ```
   If anything is missing, it says all of it, and nothing has begun. Otherwise it prints the scene. Take a piece of the news into it, if anything there can carry it (`bash tools/gm-news.sh read 1`), and open on the scene itself, not on an overview of the world: the place, who is here, the problem that won't wait.
