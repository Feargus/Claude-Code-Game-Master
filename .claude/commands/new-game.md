# /new-game - Create Your World

Author tonight's table, not a planet. Same dream as `/import`: the world's rules, voice, one
street. The campaign file is a **journal of where the table has
been**. The world grows AS YOU PLAY — seed a clock, a thread, or a plot when you
see a long-game opportunity, materialize the next face or place when play walks
toward it. Do not pre-build the universe: author tonight's one stage, then let the
living-world tools grow it from the table.

See `docs/conventions/the-dream.md`.

Two ways, as the player chose in `/gm`:
- **Together:** Phases A–E below, a conversation at each step.
- **From one sentence:** QUICK WORLD at the end. The same phases and files, built by
  you without questions, and setting and lore only, unless the player asks for rules of
  its own.

**The order:** the world's frame first (A–C), then the character
(D), then the people, places and plots around the character (E). The character needs
the world to make sense; the cast needs the character, so the people in the first scene
are the character's own, and none are shown to the player before play.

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
Pratchett). Store as `voice_exemplar`. This is what makes narration read like a
real author instead of a generic narrator.

Right after it, ask **how it is told**: the person and tense, the same in every reply.
The first option is the default, second person, present tense ("You climb down the
ladder."); the others are the third person ("She climbs…") and the past tense ("She
climbed…"). Store as `narration`, e.g. "second person, present tense".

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
need a full axis list to sit down — the world's shape emerges at the table.

**The world's own rules.** Load the `gm-rules` skill now. While the player describes
the world (and later their character), listen for what could be a rule of its own (a
pressure that grows, two things pulling against each other, a price for power) and
suggest one to three, each in a plain sentence: "The water level could be a counter
that rises by itself." The player picks, changes or drops them. They are approved
with the bible (Phase B) and written in Phase C.

Write `world-seed.json` to the campaign dir:

```json
{
  "premise": "...", "tone": "...", "magic": "...", "setting": "...",
  "genre_bend": "<the distinct commitments, in a sentence or two>",
  "voice_exemplar": "<author/work to channel, e.g. 'Robert E. Howard'>",
  "narration": "<person and tense, e.g. 'second person, present tense'>"
}
```

---

## PHASE B — SKELETON (one pass, while the seed is fresh)

YOU (the main GM agent) author the full creative skeleton NOW, in one pass, while
all the seed context is fresh in mind. This is the world's identity — get it right
here; everything else grows from the table.

Write `world-bible.json` to the campaign dir with `confirmed: false` and ALL
required keys (validated by `lib/world_bible.py`): `name`, `voice`
(`narration`/`style`/`sample_passages`), `tone`, `themes`, `geography` (a graph of places:
`{"nodes": [...], "edges": [...]}`, below). The factions are records of their own
(`gm-faction.sh create`, below), not part of the bible.

**Author the `voice` block from `voice_exemplar`** — this is how the GM narrates
in the author's voice at play (surfaced every beat by `get_full_context`):
- `narration`: the seed's person and tense, as it is ("second person, present tense").
- `style`: a concrete prose fingerprint imitating the exemplar (sentence rhythm,
  diction, imagery) — not "epic fantasy" but e.g. "Howard's terse, muscular cadence;
  sensory violence; archaic but plain diction."
- `sample_passages`: 2-3 SHORT passages YOU write *in that author's voice*, in the
  narration's person and tense (original imitation, NOT copied from the real author's
  text) so the GM has a concrete target.
- The world's own words go into `glossary`, a key of the bible beside `voice`: each
  term with a line on what it means here, `{"glossary": {"Lantern papers":
  {"description": "the certificate of a ghost; forged ones are expensive and fragile",
  "plots": []}}}`. A few to start; more join in play (`gm-glossary.sh add`).
- The world's money goes into `currency`: its word, plural (`"currency": "tallies"`).
  Every amount is shown in it (the header, the sheet); without it, "credits".
**The factions** (3–5 groups with a goal: a gang, a corp, a church, the claimers on
the plain) are records of their own, not part of the bible. Write each one, with a
short id that never changes:
```bash
bash tools/gm-faction.sh create "<name>" --id <short id> --kind "<gang, megacorp…>" \
  --description "<what it is, a sentence or two>" \
  --impulse "<what drives it, a sentence>" --value "<what it stands for or never does>"
```
One to three impulses, one or two values; a value only where the faction really cares.
Keep geography to the frame: the districts and landmarks the story will move
between, and a few horizon names. Do not author the continent. **No named people
yet,** but the leaders the frame needs (a faction's boss the whole city knows by
name): the people come with the character (Phase E). **Wire 2–4 ties** between factions, each as one of them sees the other
(`gm-faction.sh tie <id> <other id> "<a tension, in words>"`; a tie can run both ways,
seen differently from each side), and give `geography` a graph of places (nodes and
edges, an adjacency between two places). Groups with no ties are a cast list, not a
world. The bible has no factions: they and their ties are in `factions.json`. The
world's own rules are not in the bible: they go into the ruleset in Phase C.

Validate, then present for approval:
```bash
uv run python lib/world_bible.py validate
uv run python lib/world_bible.py show
bash tools/gm-faction.sh list
```

Show the user the `name`, voice style and narration, themes, factions, and the world's own rules
you suggest, each in a sentence or two with its numbers and its cases (`gm-rules`,
"Cases: how a rule is judged"): how you will judge it in play, for the player to correct.
**Gate play on their approval** — let them edit or accept. Then Phase C. The bible stays `confirmed: false` until they accept.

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
3. **The frame's places and words:** the districts and landmarks from the geography,
   each faction's stronghold, with who is around where; a few of the world's own words.
   No people yet (Phase E), and no kinds of enemy: each is made in play, the first time
   one appears, fitted to the scene (`CLAUDE.md`, the stats row).
   ```bash
   bash tools/gm-location.sh add "<place>" "<where it is>"                  # a bare place: described before it is narrated
   bash tools/gm-location.sh presence "<place>" <faction id>=N ...          # who is around: 0 (never: a rival's HQ) to 5 (they run it)
   bash tools/gm-glossary.sh add "<term>" "<what it means here>"            # relics, institutions, slang
   ```
   A name close to one already made is refused (one record per person or place).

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
  concept. It becomes the main plot (Phase E), so the player knows its shape and none
  of its secrets;
- **fast or slow**, and saves with `gm-player.sh create`.

---

## PHASE E — THE CHARACTER'S WORLD

Built around the character, now that they exist. The player sees none of it until
play.

1. **Standing**, how each faction regards the character (`gm-rules`, "Standing"):
   define it in the world's words (`gm-rule.sh define`), then for each faction its
   value and the point it rests at, from the character's background and trouble
   (`gm-rule.sh set "Standing" "faction:<id>" N`, `gm-rule.sh rate "Standing"
   "faction:<id>" --toward N`). Check with `bash tools/gm-rule.sh list`.
2. **Their people and their street:** about 6–10 people and 4–8 places in all,
   recognizable, not a gazetteer, invented from the character and the world:
   - **their people,** from their background and trouble: a friend, family, someone
     they owe or who owes them, a rival, the one they wouldn't sell out. The first
     scene should have someone they care about in it;
   - **the faces of the factions** they will meet: the bouncer at their door, the
     cop on their street, the boss's right hand;
   - **their places:** where they sleep, work and drink, and the street between.
   ```bash
   bash tools/gm-location.sh add "<place>" "<where it is>"
   bash tools/gm-location.sh presence "<place>" <faction id>=N ...
   bash tools/gm-npc.sh create "<Name>" --background "<one sentence>" --location "<place>" --alias "<short name>" [--faction <id>]   # a sketch; any few fields
   ```
   Places first, so people can be usually found there. **Every person needs a way back
   into the story on its own:** a usual place (`--location`, a bare place is fine: the
   location card lists them as "usually found here" whenever the story goes there), or
   a part in the opening's clock or consequences. A sketch tied only to "when they are
   in the scene" is forgotten, since nothing brings them into the scene.
3. **Each faction's first plot**, its plan: written from its values and impulses and
   where it stands (power, presence, relations, leader), with its plan clock, the true
   plan as a fact it holds, and its portents, as the `/gm` command file says under "A
   faction's plot". **A faction's plot touches the character only indirectly:** it
   plays out in a place they know or frequent, or reaches them or their people because
   it reaches many (a rent rise, a raid on their street, a sweep of their block). It is
   never aimed at the character; that is the main plot's job.
4. **Where and when to start:** ask (in a quick world, choose it yourself). Offer a
   fitting default but let them name their own opening — a specific location, scene,
   or point in the timeline — and fit the sketch to it.
5. **Sketch the opening, then write it** with `gm-session.sh opening`:
   - **the place** you stand in (a street, a room, a deck), with 2–5 **exits** you can see;
     each with a sentence or two of what it is like (written before it is narrated);
   - **2–4 people** there, from step 2 or new: who they are, their attitude towards the
     player if they have one (adjectives only), their look and personality, the short
     names the story will use (aliases), and where each is usually found;
   - **the main plot: the character's trouble,** from the interview, made concrete. It
     involves the character specifically: it is theirs, the reason tonight is not like
     other nights. Its **hook** is the problem that won't wait, and becomes its first
     beat. Its owner is whoever makes the trouble. Its `npcs` and `locations` may name
     people and places on the horizon that get no record yet;
   - **the premise and the secrets** as facts with who knows them (`holders`; none
     for a secret nobody knows yet), e.g. "Auntie Ro hid the sleeve", held by Ro;
   - **the story's spine: the antagonist's clock.** A stage without a countdown is
     inert. At least one threat clock whose aim completes off-screen whether or not
     the player engages, due when it would come to a head if nobody interferes
     (`3d`, `2w`). One clock, not a doom gazetteer;
   - **the start time** (`YYYY-MM-DD HH:MM`).

   Every development is a fact: something true or done by the start (the premise, a
   secret, the antagonist's plan). Never write what is still to come as a fact. A sign
   on the way (what the character may notice when the clock reaches 2) is a consequence,
   added right after the opening, once its clock exists: `bash tools/gm-consequence.sh
   add "<the sign, as the fact it will be>" --trigger-type on_clock --match "<clock>:2"
   --fact` (who will know it: `--holders`; none given: whoever is there when it happens).
6. Optional thin binder: a short `authored-canon.md` of *this street only*, then
   `gm-extract.sh prepare` so RAG has something to pull. Do not author the continent.

**Write the opening**, all of it in one call (the example shows the fields; the others
are listed below it). It makes everything through the normal tools, and keeps nothing
if any part is refused:

```bash
bash tools/gm-session.sh opening <<'EOF'
{
  "time": "<YYYY-MM-DD HH:MM>",
  "place": {"name": "<the place>", "position": "<where it is>", "description": "<what it is like>"},
  "exits": [{"name": "<what you can see>", "position": "<where it is>",
             "description": "<what it is like, a sentence or two>", "aliases": ["<short name>"]},
            {"name": "<the place>#<a room in it>", "description": "<what it is like>"}],
  "npcs": [{"name": "<Name>", "who": "<who they are>", "attitude": "<attitude towards the player: one or more adjectives, comma separated; leave out if none>",
            "aliases": ["<short name>"], "physique": "<…>", "style": "<…>",
            "presence": "<…>", "big_five": "<O1 C0 E2 A-1 N1>", "voice": "<…>",
            "character_knows": "<what the character knows of them; leave out for a stranger>"}],
  "plot": {"name": "<short name, one to four words>", "kind": "main",
           "hook": "<the problem that will not wait: where it stands at the start>",
           "goal": "<what it is after: the owner's aim, or what solving the character's trouble means>",
           "owner": "<whose goal it is, if anyone's: an NPC>",
           "involves": ["<people and places it involves; each a record already, sketches too>"]},
  "developments": [
    {"fact": "<the premise, or a secret>", "holders": ["<who knows it>"]},
    {"fact": "<what the antagonist is doing>", "holders": ["<the antagonist: npc:<name> or faction:<id>>"],
     "clock": {"name": "<short name, one to three words>", "text": "<the antagonist's aim>",
               "segments": 4, "due_in": "<3d>",
               "consequence": "<what happens in the world when it fills>"}}]
}
EOF
```

**Fields the example leaves out**, when needed:
- a person: `location` (where they're usually found, if not here; a list), `"nowhere": true`
  (no usual place), `"present": false` (named here, not in the scene), any other sheet field
  (`tells`, `want`, `fears`, …), `"another": true` (a name close to an existing person's,
  but someone else; a place takes it too);
- an exit: `path` (how it is reached from here, e.g. `"visible from here"`);
- a development: `about`, `truth` and `version_of` (a cover story or a planted lie), `plot`
  (a plot other than the opening's), `consequence` (what it sets in motion:
  `{"text": "<what happens>", "triggers": [{"type": "on_location", "match": "<place>"}]}`);
- a place or person that exists already (an import made it): its name alone.

**A room of the place** (upstairs, the back office, its alley) is a location in its site,
`"<the place>#<the room>"`, not a place beside it: it shares the place's presence, people
and facts, and the place's card lists it.

**Give every NPC on the stage a look and a personality** in the opening (the PC gets
theirs at `/create-character`): `physique` (sex, age, ethnicity, build, distinguishing
features), `style` (outfit, aesthetic, scent), `presence` (how they carry themselves),
`big_five` (the Big Five in OCEAN order, each −3 to +3, 0 the average person) and
`voice`; `tells`, `want` and `fears` too if you know them. Ground them in the bible.
Only the people on this stage: the rest get theirs when they walk on
(`gm-npc.sh set "<NPC>" --physique "..." ...`).

**Say what the character knows of everyone they would know** (`character_knows`, a
sentence: who they are to the character, and what anyone like them would know): it
becomes a fact the character holds, on that person's card, and the narration
introduces them by it the first time their name comes up (`gm-craft`).

Then open the scene from what `opening` printed: the place, who is here, the hook.

When a new name walks on in play: `gm-npc.sh create "<name>" "<role>" ["<attitude: adjectives>"] [--location "<place>"] --alias "<short name>"` or `gm-location.sh add "<place>" "<where>" "<what it is like>"` (with a binder, search it first: `gm-search.sh "<name>"`).

---

## QUICK WORLD (from one sentence)

The player gives one sentence about the world. That is the only question about the
world: you build everything else from it, with no questionnaire and no approval
gate. **Setting and lore only,** unless the player asks for more:
no rules of its own but `Standing`, which every world has (Phase E step 1); the
campaign plays by the repo's rules (`gm-skills`, `gm-combat`, `gm-growth`).

When you ask for the sentence, say in a line that a world can have rules of its own (a
pressure that grows, a price for power: the air running out, a debt that grows by
itself), and that this one has none unless they ask for some. If they ask, load
`gm-rules`: suggest one to three that fit the sentence, each a plain sentence with its
cases, and write the ones they approve (Phase C step 1).

1. **Name the world** from the sentence, then create and switch the campaign
   (Phase A's commands). If the name exists, pick another.
2. **Seed:** write `world-seed.json` as in Phase A, every field chosen by you: the
   sentence is the `premise`; tone, setting, genre bend and voice fit it. The
   narration is second person, present tense, unless the player asked for another.
3. **Bible:** write `world-bible.json` as in Phase B, with `"confirmed": true`, and
   validate it. Don't present it for approval.
4. **The frame:** Phase C steps 2–3 (the factions' power and relations, the frame's
   places), and step 1 only for the rules the player asked for.
5. **The character:** Phase D, the `/create-character` interview (their own, or one
   of six roles from this world; their trouble; fast or slow).
6. **The character's world:** Phase E, all of it; choose the start yourself, don't
   ask where or when. Then play.

---

## COMPLETION CHECKLIST (play tonight)
- [ ] `world-seed.json` (premise, voice, narration)
- [ ] `world-bible.json` approved and confirmed (voice, factions, not a planet), with the world's own rules
- [ ] the world's own rules (`gm-rule.sh list`)
- [ ] the frame: factions with power and relations, the districts and landmarks
- [ ] the `/create-character` interview (`gm-player.sh create`): who, their trouble, fast or slow
- [ ] the character's world: Standing, their people and places, each faction's first plot
- [ ] the opening written with `gm-session.sh opening` (one place, exits, the people there,
      the main plot from the character's trouble and its hook, the premise and secrets, the
      antagonist's clock, the start time)

## Growing the world AT THE TABLE (the real "long-term planning")
You do not pre-plan the campaign — you plan it as you run it. When you see a
long-game opportunity, seed it with the living-world tools and let it tick:
- **Threat clocks** (`gm-clock.sh`) — named pressure that advances on its own.
- **Plots** (`gm-plot.sh`) — someone's goal or the problem the story turns on; what belongs to one says so (`--plot`), and its one sentence (`stands`) moves with it.
- **Consequences** (`gm-consequence.sh add`) — a seed that fires on the right trigger.
These are how the world develops mid- to long-term — reactively, from play, not
from a gazetteer built before anyone sat down.

## ERROR RECOVERY
- Campaign exists → switch / rename / recreate.
- Bible fails validation → fix the missing required key, re-validate before play.
- `prepare` finds no text → confirm the `authored-canon.md` binder is non-empty.
