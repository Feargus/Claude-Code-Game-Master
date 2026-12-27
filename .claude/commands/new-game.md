# /new-game - Create Your World

Author tonight's table, not a planet. Same dream as `/import`: the world's rules, voice, one
street. The campaign file is a **journal of where the table has
been**. The world grows AS YOU PLAY — seed a clock, a thread, or a plot when you
see a long-game opportunity, materialize the next face or place when play walks
toward it. Do not pre-build the universe: author tonight's one stage, then let the
living-world tools grow it from the table.

Two ways, as the player chose in `/gm`:
- **Together:** Phases A–E below, a conversation at each step.
- **From one sentence:** QUICK WORLD at the end. The same phases and files, built by
  you without questions, and setting and lore only, unless the player asks for rules of
  its own.

**The order:** the world's frame first, with factions that are after something already
(A–C), then the character (D), then the people, places and plots around the character (E).
The world is in motion before the character comes into it, and it doesn't turn around them;
the cast needs the character, so the people in the first scene are the character's own, and
none are shown to the player before play.

---

## PHASE A — SEED (genre-aware questionnaire)

Create + switch the campaign first:

```bash
bash tools/gm-campaign.sh create "<CAMPAIGN_NAME>"
bash tools/gm-campaign.sh switch "<CAMPAIGN_NAME>"
CAMPAIGN_DIR=$(bash tools/gm-campaign.sh path)
```
(If the name exists: offer switch / rename / recreate.)

Run the questionnaire in plain text, one question at a time: each a numbered list
of **six** suggestions that fit what the player has said so far, each a few words
and a short line, and a last line saying they can answer in their own words. (Not
AskUserQuestion: it holds only four.) Phone-friendly, no box-drawing frames. Ask for:
a one-line **premise** (free text — "Conan but on a drowned coast"), **tone**, **magic
level** (in a world without magic: the tech, and how much chrome is in people), and
**setting type**. Then ALWAYS ask the **genre bend** — the single most important
anti-generic lever:

Also ask the **voice** question — *"Whose voice should this world be narrated in?"*
— with genre-adaptive suggestions + free text (e.g. sword-and-sorcery → Robert E.
Howard; high fantasy → Tolkien / Le Guin; sci-fantasy → Gibson; whimsical →
Pratchett). This is what makes narration read like a real author instead of a
generic narrator.

Right after it, ask **how it is told**: the person and tense, the same in every reply.
The first option is the default, second person, present tense ("You climb down the
ladder."); the others are the third person ("She climbs…") and the past tense ("She
climbed…").

Genre bend options (examples of the kind: suggest six that fit the premise, a
climate cyberpunk world gets cyberpunk bends):

- *Sword-and-sorcery (Conan):* magic = blood/curse-priced and villainous; bronze-age
  tech; decadent kingdoms vs. barbarian frontier.
- *High fantasy (Tolkien):* deep lineage/ancestry; a pantheon + old songs; pastoral
  vs. rising dark.
- *Tech / sci-fantasy:* nanomagic or charged tech; infrastructure + corporate/clan
  politics.
- *Folk / cosmic horror:* fragile sanity; small community; a wrongness beneath.

Capture the genre bend as a sentence or two of distinct commitments. You do NOT
need a full axis list to sit down — the world's shape emerges at the table. The
answers go into the bible (Phase B); nothing is written before.

**The world's own rules.** Load the `gm-rules` skill now. While the player describes
the world (and later their character), listen for what could be a rule of its own (a
pressure that grows, two things pulling against each other, a price for power) and
suggest one to three, each in a plain sentence: "The water level could be a counter
that rises by itself." The player picks, changes or drops them. They are approved
with the bible (Phase B) and written in Phase C.

---

## PHASE B — THE BIBLE AND THE FACTIONS (one pass, while the answers are fresh)

YOU (the main GM agent) author the world's identity NOW, in one pass. Get it right
here; everything else grows from the table.

**The bible.** The command checks it, saves it and says what it still lacks.
Given again with some of the fields, it changes only those (`{"tone": "…"}`).
```bash
bash tools/gm-bible.sh write <<'EOF'
{
  "name": "<the world's name>",
  "premise": "<what the world is, in two to four sentences: the player's premise, where it is, who lives there, how much magic or chrome there is>",
  "genre_bend": "<the distinct commitments, in a sentence or two>",
  "tone": "<a sentence or two>",
  "themes": ["<three to five, a line each>"],
  "voice": {
    "narration": "<the person and tense the player chose: 'second person, present tense'>",
    "style": "<the author's prose, as a fingerprint>",
    "sample_passages": ["<two or three short ones>"]
  },
  "glossary": {"Lantern papers": {"description": "the certificate of a ghost; forged ones are expensive and fragile"}},
  "currency": "<the world's word for its money, plural: 'tallies'>"
}
EOF
```
The premise, genre bend, tone, themes and voice are in the brief at the start of every
session: they keep the world itself when you invent in play.
- `style`: a concrete prose fingerprint imitating the author the player named (sentence
  rhythm, diction, imagery) — not "epic fantasy" but e.g. "Howard's terse, muscular
  cadence; sensory violence; archaic but plain diction."
- `sample_passages`: 2-3 SHORT passages YOU write *in that author's voice*, in the
  narration's person and tense (original imitation, NOT copied from the real author's
  text) so you have a concrete target.
- `glossary`: the world's own words, each with a line on what it means here. A few to
  start; more join in play (`gm-glossary.sh add`).
- `currency`: every amount is shown in it (the header, the sheet); without it, "credits".

**The factions** (3–5 groups with a goal: a gang, a corp, a church, the claimers on
the plain) are records of their own, not part of the bible. Write each one, with a
short id that never changes:
```bash
bash tools/gm-faction.sh create "<name>" --id <short id> --kind "<gang, megacorp…>" \
  --description "<what it is, a sentence or two>" \
  --impulses "<what drives it, a sentence>"... --values "<what it stands for or never does>"...
```
One to three impulses, one or two values; a value only where the faction really cares.
**No named people yet,** but the leaders the frame needs (a faction's boss the whole city knows by
name): the people come with the character (Phase E). **Wire 2–4 ties** between factions, each as one of them sees the other
(`gm-faction.sh tie <id> <other id> "<a tension, in words>"`; a tie can run both ways,
seen differently from each side). Groups with no ties are a cast list, not a world.

**The places** become records in Phase C. Settle on the frame now, for the player's
approval: the districts and landmarks the story will move between, and a few horizon
names. Do not author the continent.

Then present it for approval:
```bash
bash tools/gm-bible.sh show
bash tools/gm-faction.sh list
```

Show the user the name, premise, genre bend, tone, themes, voice style and narration, the
factions, the districts and landmarks, and the world's own rules you suggest, each in a
sentence or two with its numbers and its cases (`gm-rules`, "Cases: how a rule is
judged"): how you will judge it in play, for the player to correct.
**Gate play on their approval** — let them edit (`gm-bible.sh write` with what changes)
or accept. Then Phase C.

---

## PHASE C — THE RULES AND THE FRAME

1. **Write the world's own rules** as the player approved them, in the formats of the
   `gm-rules` skill: `bash tools/gm-rule.sh define <<'EOF'`, the list, a line `EOF`; what
   is no mechanic (prices, customs) with `gm-rule.sh plain`; starting values of the
   world and the factions with `gm-rule.sh set`. Check with `gm-rule.sh list`: that is
   what the brief will show. The player's starting values come with the character.
   Attributes, rolls and growth are always the repo's (`gm-skills`, `gm-growth`); the
   world only adds its own rules.
2. **The factions' power and relations**, in every world, a quick one too: the repo's
   faction rules (`gm-rules`, "The repo's faction rules"), not the world's. Unset, every
   power is 3 and every relation 0, which makes all factions alike.
   - **Power:** Military, Economic, Political, Covert, 0–10, about 3 on average per
     faction but shaped by what it is: the police strong in Military, weaker in
     Economic; a megacorp rich and political, with little muscle of its own; a street
     church political and poor. `gm-rule.sh set "Military" "faction:<id>" N` for each
     power that isn't 3.
   - **Relation:** every pair with a tie gets the number its words say, −5 open war to
     +5 allies (`gm-rule.sh set "Relation" "<id>+<id>" N`; one value for both sides,
     so a tie seen differently from each side gets the value between them). A pair
     with no tie may stay 0 when nothing is between them; give it a value when the
     descriptions imply one (the police and the gang they raid).
   - A resting point where a faction should drift back, if any (`gm-rule.sh rate
     "<power>" "faction:<id>" --by 1 --toward N`), or a pair (`gm-rule.sh rate
     "Relation" "<id>+<id>" --toward N`: a Relation drifts toward its point by itself).
   Check with `bash tools/gm-faction.sh show <id>`: Power and Relations.
3. **The frame's places and words:** the districts and landmarks the player approved,
   each faction's stronghold, with who is around where; a few of the world's own words.
   No people yet (Phase E), and no kinds of enemy: each is made in play, the first time
   one appears, fitted to the scene (`CLAUDE.md`, the stats row).
   ```bash
   bash tools/gm-location.sh add "<place>" "<where it is>" --exit "<place>" "<how one gets there>"   # a bare place: described before it is narrated
   bash tools/gm-location.sh presence "<place>" <faction id>=N ...          # who is around: 0 (never: a rival's HQ) to 5 (they run it)
   bash tools/gm-glossary.sh add "<term>" "<what it means here>"            # relics, institutions, slang
   ```
   A name close to one already made is refused (one record per person or place). Every place
   but the first comes with its exits, one `--exit` for each place on record it leads to:
   the party can only go where the exits lead, so give the ways the world has now.
4. **What each faction is after.** The frame stands, so each faction makes its first plan,
   before there is a character it could be about. Ask the agent `faction` once for each, all
   in one message, with "You decide for <Name>." and nothing more, and wait. Then read what
   they are after, `bash tools/gm-plot.sh list`; how they mean to get there is theirs to know.
   What follows grows out of this too: who gains by it, who loses, who does the work.

---

## PHASE D — THE CHARACTER

Tell the player in a few lines what world they're in, then:

```
Your world awaits its hero. Who are you in this world?
```

Run the `/create-character` interview. It asks:
- **who:** someone of their own (a one-line concept), or **a role from this world**:
  six roles drawn from the factions, places and trades of the frame ("a ride-house
  sleeper", "a clinic surgeon working off his debt"), never a named person, so
  nothing of the cast is given away. The role becomes the concept;
- **their trouble**, in broad strokes: what they are in when the story starts ("owes
  money", "is in hiding", "someone they love is missing"), six options that fit the
  concept and the world as it moves now. It becomes the main plot (Phase E), so the player knows its shape and none
  of its secrets;
- **fast or slow**, and saves with `gm-player.sh create`.

---

## PHASE E — THE CHARACTER'S WORLD

Built around the character, now that they exist, with the commands you play with, one step
after the other: what is refused, put right, and go on. The player sees none of it until play.

**Until the story begins, nobody is there to learn anything:** a fact is known to nobody unless
you say who knows it (`--holders`). So whatever is secret goes on record before the character
comes in, which is the last step. What turns out to be missing later is recorded in play.

1. **Where and when to start:** ask (in a quick world, choose it yourself). Offer a fitting
   default but let them name their own: a specific location, scene, or point in the
   timeline. It is the last question: now you build, and then you narrate.
   ```bash
   bash tools/gm-time.sh set "<YYYY-MM-DD HH:MM>"
   ```
2. **Standing**, how each faction regards the character (`gm-rules`, "Standing"):
   define it in the world's words (`gm-rule.sh define`), then for each faction its
   value and the point it rests at, from the character's background and trouble
   (`gm-rule.sh set "Standing" "faction:<id>" N`, `gm-rule.sh rate "Standing"
   "faction:<id>" --toward N`). Check with `bash tools/gm-rule.sh list`.
3. **Their places,** 4–8: where they sleep, work and drink, the street between, and **the
   place where it starts** (a street, a room, a deck), with 2–5 exits one can see from there.
   That place and its exits get what they are like, a sentence or two: what is there every
   time one comes, not the moment. The others may stay bare until the story goes there.
   ```bash
   bash tools/gm-location.sh add "<place>" "<where it is>" "<what it is like>" --exit "<place>" "<how one gets there>" --alias "<short name>"
   bash tools/gm-location.sh add "<place>#<a room or an alley of it>" "<where in it>" "<what it is like>"     # part of the place, needs no exit
   bash tools/gm-location.sh describe "<a place of the frame>" "<what it is like>"                          # it is on record already
   bash tools/gm-location.sh presence "<place>" <faction id>=N ...
   ```
4. **Their people,** about 6–10, recognizable, not a gazetteer, invented from the character and
   the world as it moves now:
   - **their people,** from their background and trouble: a friend, family, someone
     they owe or who owes them, a rival, the one they wouldn't sell out;
   - **the faces of the factions** they will meet: the bouncer at their door, the
     cop on their street, the boss's right hand.
   ```bash
   bash tools/gm-npc.sh create "<Name>" "<who they are>" ["<attitude towards the character: adjectives>"] \
     --location "<place>" --alias "<short name>" [--faction <id>] [--background "<one sentence>"]
   ```
   **Every person needs a way back into the story on its own:** a usual place (`--location`:
   the card of that place lists them whenever the story goes there), or a part in the
   opponent's clock or in a consequence. A sketch tied only to "when they are in the
   scene" is forgotten, since nothing brings them into the scene.

   **The 2–4 who are there when it starts,** someone the character cares about among them, also
   get a look and a personality, grounded in the bible: `--physique --style --presence
   --big-five "O1 C0 E2 A-1 N1" --voice --drive`. Leave out `mannerisms` and `tells`: they are
   drawn by lot, and the cards say who has which. The others get theirs when they walk on.

   **What the character knows of everyone they would know,** a sentence each: who they are
   to the character, and what anyone like them would know. It stands on that person's card,
   and the narration introduces them by it.
   ```bash
   bash tools/gm-note.sh beat <<'EOF'
   [{"fact": "<what the character knows of them>", "holders": ["player"], "about": ["npc:<Name>"]}]
   EOF
   ```
5. **The main plot: the character's trouble,** from the interview, made concrete. It
   involves the character specifically: it is theirs, the reason tonight is not like
   other nights. It stands at the problem that won't wait, which becomes the first beat.
   ```bash
   bash tools/gm-plot.sh add "<short name>" --goal "<what it is after: the owner's aim, or what solving the trouble means>" \
     --stands "<the problem that won't wait>" --owner "<who makes the trouble>" --involves "<who or where>"...
   ```
6. **The premise and the secrets** as facts, each with who knows it (`"holders"`; none for what
   nobody knows yet), in as many calls as you like: what is behind the trouble, what the
   opponent has done and plans, what the people around the character hide from them. A
   fact is true or done by now; never write what is still to come as one.
   ```bash
   bash tools/gm-note.sh beat --plot "<plot>" <<'EOF'
   [{"fact": "<the premise, or a secret>", "holders": ["<who knows it: npc:<name>, faction:<id>, street, player>"]},
    {"fact": "<what somebody wrongly believes of it>", "holders": ["<who>"], "truth": "wrong", "version_of": "#1"}]
   EOF
   ```
7. **The story's spine: the opponent's clock,** of whoever stands behind the main plot. A
   stage without a countdown is inert. It comes to a head whether or not the player engages,
   due when it would if nobody interferes (`3d`, `2w`). One clock, not a doom gazetteer. A sign
   on the way, what the character may notice when it reaches 2, is a consequence.
   ```bash
   bash tools/gm-clock.sh add "<short name>" 4 --due-in 3d --text "<the opponent's aim>" \
     --consequence "<what happens in the world when it is full>" --plot "<plot>"
   bash tools/gm-consequence.sh add "<the sign, as the fact it will be>" --trigger-type on_clock --match "<clock>:2" --fact --plot "<plot>"
   ```
8. **What the agents add.** They go by everything on record, so ask them once all of it is
   there, in one message, and wait:
   - `secret-keeper`, "Give the cast what is theirs.": it gives everyone something they keep to
     themselves, which you don't get to read, and ties them to each other;
   - `newsmonger`, "Write the news.": it says what carries the news in this world, and writes the first;
   - `plot-weaver`, "Weave the plots. The story begins at <place>.": it finds where all these plots cross.
9. **Begin.** The character comes into the first scene, last of all, with whoever is there:
   ```bash
   bash tools/gm-session.sh begin "<place>" "<who is there>"...
   ```
   If anything is missing, it says all of it, and nothing has begun. Otherwise it prints the
   scene. Take a piece of the news into it, if anything there can carry it
   (`bash tools/gm-news.sh read 1`), and open it from what is printed: the place, who is here,
   the problem that won't wait.

When a new name walks on in play: `gm-npc.sh create "<name>" "<role>" ["<attitude: adjectives>"] [--location "<place>"] --alias "<short name>"` or `gm-location.sh add "<place>" "<where>" "<what it is like>" --exit "<place>" "<how one gets there>"`.

---

## QUICK WORLD (from one sentence)

The player gives one sentence about the world. That is the only question about the
world: you build everything else from it, with no questionnaire and no approval
gate. **Setting and lore only,** unless the player asks for more:
no rules of its own but `Standing`, which every world has (Phase E step 2); the
campaign plays by the repo's rules (`gm-skills`, `gm-combat`, `gm-growth`).

When you ask for the sentence, say in a line that a world can have rules of its own (a
pressure that grows, a price for power: the air running out, a debt that grows by
itself), and that this one has none unless they ask for some. If they ask, load
`gm-rules`: suggest one to three that fit the sentence, each a plain sentence with its
cases, and write the ones they approve (Phase C step 1).

1. **Name the world** from the sentence, then create and switch the campaign
   (Phase A's commands). If the name exists, pick another.
2. **The bible and the factions:** Phase B, every field chosen by you: the `premise`
   is their sentence with what fits it; genre bend, tone, themes and voice grow from it.
   The narration is second person, present tense, unless the player asked for another.
   Don't present it for approval.
3. **The frame:** Phase C steps 2–4 (the factions' power and relations, the frame's
   places, what each faction is after), and step 1 only for the rules the player asked for.
4. **The character:** Phase D, the `/create-character` interview (their own, or one
   of six roles from this world; their trouble; fast or slow).
5. **The character's world:** Phase E, all of it; choose the start yourself, don't
   ask where or when. Then play.

---

## COMPLETION CHECKLIST (play tonight)
- [ ] the world bible: it lacks nothing, and the player approved it
- [ ] the world's own rules (`gm-rule.sh list`)
- [ ] the frame: factions with power, relations and a plan of their own, the districts and landmarks
- [ ] the `/create-character` interview (`gm-player.sh create`): who, their trouble, fast or slow
- [ ] the character's world, step by step, everything secret in it
- [ ] what the agents add: the cast's secrets and ties, the first news, where the plots cross
- [ ] `gm-session.sh begin`: it lacks nothing, and the character is in the first scene

## ERROR RECOVERY
- Stopped halfway → everything made so far is on record: `gm-session.sh context` ends with what the
  story still needs; go on from there.
- Campaign exists → switch / rename / recreate.
- The bible lacks something → `gm-bible.sh write` with that field.
