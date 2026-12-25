---
name: gm-factions
description: Factions — playing what one owes (a turn, a job for the character, an ask), a full turn for all, a faction's plot, and a new faction with its members and presence. Load when a [DO] line or the brief says one owes something, for /gm world, and when a faction, its plot or a site of theirs is made.
---

# Factions

A faction is a group with a goal: a gang, a corp, a church. You play the factions; the script referees.

## What they owe

Factions act as game time passes: the faction bag draws them, and each one it draws is a `[DO]` line with its command after a time step or a journey, and is listed as FACTION TURNS OWED in the brief (`gm-faction.sh owed` lists them any time). Play a faction's own turn (and a joker) when it is listed, oldest first; one still owed comes back each time time passes. A job or an ask is for the character, in person, by message or by call: offer it when a moment fits; it comes back at each move until you do. Each command settles what was owed:

- **A faction's turn:** `gm-faction.sh turn --only <faction>` with that faction's one action, or a full turn for a joker. Record its facts at the time it was drawn: `--when "<time>"` (in a beat `"when"`), as the output says.
- **A faction's job:** it offers the character a complex action for its plot, in person, by message or by call (a message or call may hide who sends it), with a deadline the character knows: `gm-faction.sh job offer <faction> <<'EOF'`, the action as in a turn plus `"due"` (`"2d"`) and `"how"`, a line `EOF`. Then `gm-faction.sh job done <faction>` (it counts as the faction's success: its plan clock moves, Standing +1), `failed` (or the deadline passed, which the clock tells you: Standing −1, and the faction does it itself, rolled) or `refused` (the faction does it itself at once). A faction never loses its turn; the character can only delay it.
- **An ask:** `gm-faction.sh ask` draws one of the people with an attitude toward the character (hostile ones and the party too). At the next quiet moment they bring a request, in person, by message or by call; a hostile one makes a demand. Which one, their actor says, from what drives them and what they fear (`CLAUDE.md` → Actors). A favour is a beat; anything larger is a small side plot (`gm-plot.sh add … --kind side --owner "<npc>"`). If it can't fit, `ask --again` once.

## A turn

**One faction** (`--only`) takes one action. In **a full turn** (`/gm world`, a joker) every faction takes one: a faction that lies low builds up, and a turn with one missing is refused. Read each faction first (`gm-faction.sh show <id>`: its plot, power, presence, relations, members), and choose mostly from its current plot: the plot is its plan, its values and impulses made concrete. Play to its strengths (strong in Political: it talks, it doesn't shoot). Prefer actions that leave a thread the character can pull (a kidnapping, not a killing; a theft, a lie that can be exposed). Give them all at once: each is judged from the state before any of them, and the script applies everything together.

```bash
bash tools/gm-faction.sh turn <<'EOF'
[{"faction": "kin", "action": "build", "power": "Political", "note": "door-to-door in Lowtown"},
 {"faction": "hardtop", "action": "push", "power": "Economic", "rival": "kin", "at": "Culvert Street"},
 {"faction": "almanac", "action": "deal", "power": "Political", "rival": "kin", "note": "a cut of the toll for quiet"},
 {"faction": "afters", "action": "strike", "power": "Military", "rival": "hardtop", "at": "The Spine"}]
EOF
```

- **Simple, numbers only, never a cost:** `build` (+1 to +3 power), `reinforce` (+1 or +2 presence `at` a place), `push` (a `rival`'s presence `at` a place −0 to −2, contested).
- **Complex, they cost 2 of the power used (3 if they fail) and make facts:** `strike` (rival's presence −1 to −3), `seize` (an `asset` of the rival, or a place: ±1 or ±2), `take` (`who`: kidnap, arrest, blackmail; the `rival` is whoever protects them, or none), `spy` (learn a fact the rival holds), `expose` (a fact about the rival up the ladder), `deal` (a pact, a truce, a bribe).
- **Contests:** d6 + the power used against d6 + the rival's same power. A defender has no action; its power is its defence.
- **The plan moves by deeds:** a complex action that succeeds for the faction's plot moves its plan clock one segment; the portents on it fire by themselves. An action counts for the faction's own open plot (with several, name it: `"plot": "<plot>"`); one that isn't for the plan says `"plot": "none"` (revenge, a feud, a favour). A failure moves nothing. When the clock fills, its consequence fires: the plan succeeds. Play it out, then `gm-plot.sh complete` with the bigger plot that replaces it (below). A plan fails only in the story: the character stops it, or the faction can no longer pursue it (`gm-plot.sh fail`, with the smaller plot that replaces it).
- **Relations move by themselves:** a turn's hostile actions and deals change them, and so does taking presence from a rival where others are present; every pair drifts back toward its resting point as time passes. The turn's output lists what moved.

**After the turn:** for each complex action the output says what to record. Record at least two facts with `gm-note.sh beat`: the truth, held by the acting faction, and versions for the others (`"truth": "partial"` or `"wrong"`, `"version_of": "#1"`, held by the victims, the street or the public: "a gas main blew at the depot"). A deal's terms, and the lasting effects of a plot's success or failure, are consequences that move resting points (`--rule-effect '{"rate_of": "Relation", "of": "kin+hardtop", "shift": 1}'`). Simple actions need nothing: a change of presence is background (more patrols, a shop shut), narrated only if the character is there.

A turn can't be undone (every power change is in `rules.log`). Faction actions are about the world, not the character: their facts are held by factions, the street or the public, and time doesn't stop for them.

## A faction's plot

A faction's plot (its first, and each that replaces it) is written from its values and impulses and where it stands now: power, assets, leader, presence, relations. It touches the character only indirectly: it plays out in a place they know or frequent, or reaches them or their people because it reaches many (a rent rise, a raid on their street). It is never aimed at the character; that is the main plot's job. With it, in one go:

1. `gm-plot.sh add "<short name>" --owner faction:<id> --goal "<what they are after, a line>"`;
2. its plan clock, an event clock, with what happens when the plan succeeds: `gm-clock.sh add "<short name>" <2–6> --on event --text "<the plan>" --consequence "<the plan succeeds: what changes>" --plot "<plot>"`; each segment is one successful action for it;
3. the true plan as a fact the faction holds (`gm-note.sh "<the plan>" --holders faction:<id> --nowhere --plot "<plot>"`);
4. its portents: a lie or a half-truth each, about the plan, which the street or the public will hear when the clock reaches its segment. Each is a consequence whose text is the rumour as it will be believed, and which becomes a fact only then: `gm-consequence.sh add "<the rumour>" --offscreen --trigger-type on_clock --match "<clock>:<segment>" --fact --holders street --truth wrong|partial --version-of <the plan's fact id> --plot "<plot>"`. One portent on a clock of 2–3 segments, two on 4–6, spread evenly.

## A new faction

`gm-faction.sh create "<name>" --description "<what it is>"` before it acts in the story, with its impulses and values (what drives it; what it stands for or never does); then its ties (`tie`), its assets (`asset`), its power and relations (`gm-rule.sh set`; unset, each power is 3 and each Relation 0), its presence and its plot. `gm-faction.sh create --help` has every field. Its id never changes.

**Members:** `gm-faction.sh join`, or `gm-npc.sh create … --faction`. What a faction knows, every member knows: joining fires what waits on them learning it, leaving loses it (`tell` them what they take along).

**A secret membership** (`join --secret`: a secret society, a double agent) is known only to the faction's members: the card marks it SECRET. Someone finding out is a fact (`"Jax is in the Coven" --about npc:Jax --about faction:coven`) held by who found out; drop the flag (`join --open`) only when it is common knowledge.

**Presence:** `gm-location.sh presence "<site>" <faction>=N...`, 0 (known not to be there: a rival's headquarters) to 5 (they run it). Write it for each site as it is made; its locations share it.
