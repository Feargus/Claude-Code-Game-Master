# The living world

*Not rewritten yet: some details may be out of date (the code decides).*

The world moves by itself as game time passes: consequences fire on their triggers, clocks
fill, factions take their turns (below), and people the steps they have decided on
([the NPC model](npc-model.md)). Nothing has to be started by hand, and nothing moves while no
time passes. How the first two run:

| System | Automatic trigger | How it actually runs |
|---|---|---|
| Consequences | **Yes** | `gm-time.sh advance` checks them at each moment of its walk (below), `set` once, `gm-session.sh move` at each place it passes and at the destination (between them only the time can fire one) |
| Threat clocks | **Time-clocks: yes** | `gm-time.sh advance <duration>` (or `set`) moves the campaign's `game_time`, and every `advance_on: "time"` clock is recomputed from it: it stores `starts_at` and `due_at`, and its filled share is the share of that span that has passed. A clock with no due time gets one day per segment. Event clocks stay manual: `gm-clock.sh advance "<name>" [--ticks N]`; a time clock is refused there, since a push by hand would only stall it until time caught up. A time clock is sped up or slowed down by moving its due time instead: `gm-clock.sh due "<name>" --earlier|--later <duration>` (or `--due-in`, `--due`). The start stays, and the clock is recomputed at once, so bringing it forward may fill segments and fire them on the spot; pushing it back never empties it. Filling one fires its consequence (below) |

**The walk, and where time stops (`lib/time_walk.py`, `lib/time_stops.py`).**
`advance` doesn't jump: every source of change says when it next changes (a time
clock's next segment, each world rule's block `next_time`, the time-of-day words a
waiting consequence is on), and the step goes from one such moment to the next,
setting the time, moving clocks and rules and checking consequences at each. It stops
at the first moment with something to play now (a consequence that fires and isn't
`offscreen`, a clock that fills unless all it brings is, a rule's result with a Do-now
line for a holder who is here) and prints the timeline of the routine rest, how much is
left and the command to go on. `--through "<name>"` (a rule, `"<rule>:<outcome>"`, a consequence id,
a clock) doesn't stop for those; `--through` alone never stops.
Eight days of a bag drawn every 4 hours take about 0.9 s on the RPi.

**A trip goes from place to place (`lib/travel.py`, `lib/ways.py`).** `gm-session.sh move`
takes the shortest way over the exits on record, and its travel time passes in equal
parts from one place to the next, each part a walk as above. The party arrives at each
place on the way: the consequences waiting there are checked, and one that fires stops the
trip there. A blocked exit stops it at the place before; when time stops between two
places, the party is at the last one it passed. Otherwise the output names the way and the
places passed, with the factions that have eyes there. Every site has an exit from the
moment it is recorded (`gm-location.sh add --exit`), so the map is
one piece; a move writes none.

So three weeks and ten minutes are not the same pressure: the GM passes how much time
actually elapsed, a clock is full exactly when its due time arrives, and a full clock is
announced by the consequences it fires (`[FIRED]`), or, if it brings nothing by itself, by a
`[DO]` line.
Clocks that must not move on the calendar are declared `advance_on: "event"` and only
ever move by hand.

## A clock only counts

What a clock brings are consequences waiting on its segments (`on_clock`
`"<name>:<segment>"`): signs on the way, and its outcome on the last segment. The outcome
is made with the clock from its `consequence` text (`add_clock`, `gm-clock.sh add
--consequence`, or a `start_clock` effect's clock), so it is shown,
compared, fired and resolved like any other consequence, and the brief shows it under the
clock as "When full". Each fires when the clock reaches its segment (`_fire_on_clock`,
after the clocks file is saved), with the reason "clock <name> at 3/3", and only once,
since a fired consequence matches nothing and clocks never empty. A clock with no outcome
fires nothing when it fills. A full clock leaves the brief once what it set off is resolved
(`played_out`); `gm-clock.sh list` and `gm-plot.sh show` only count it (`list --all` shows
it). `gm-clock.sh remove` takes the consequences
still waiting only on the clock with it; one that also waits on something else keeps its
other triggers, and what has fired stays.

## Waiting, fired, resolved

A consequence fires **once**. Firing writes `fired` (the reason, the real time, the game
time, the fact that set it off) onto it and leaves it in `active`; from then on it matches
no trigger, whatever its triggers and however long it stays. Each time time passes
(`gm-time.sh advance` and `set`, `gm-session.sh move --takes`) it is listed again as a
`[CHECK]`, until `gm-consequence.sh resolve` moves it to `resolved`.

`gm-consequence.sh rearm` sets back one that fired at the wrong moment: it hasn't happened, and
waits again. The facts it recorded are taken back; what else its effects did (a clock started, a
fact told) stays done, and the output says so. What set it off usually still holds (the character
sits in that very building), so it `rests` until they have left the place or room they are in.

## The log of firings

Every firing appends to `provenance` in `consequences.json` (`gm-consequence.sh log`).
There is no rollback: git is the undo.

## Presence is shared: the scene list

`tick_from_session` calls `npcs_present`, the same party-or-scene-list test as the
session brief and the place brief, so `on_npc` fires only for NPCs the GM put in the
scene (`gm-scene.sh enter`, which also runs the tick at once). See
[scene context](scene-context.md).

## Plots: what it all is for

A plot is someone's goal with progress, or the problem the story turns on (`gm-plot.sh`,
`lib/plot_manager.py`). It never moves by itself: a clock, a consequence or a faction's turn moves
it, and `gm-plot.sh add --owner` says so when nothing does. Facts, clocks and consequences name the
plots they belong to, so the brief can show each plot with what pushes it and what is still
secret, and recall can suggest where a new fact belongs. A plot ends `completed` or `failed`. The
command that ends it lists what still waits in it (`PlotManager.waiting`, as `gm-plot.sh show`
does), and the GM decides for each whether it still comes. What is left waiting goes on, and the
brief shows it as in no plot.

**The character's plots** are of two kinds: one main plot, their own trouble, which carries the
campaign, and side plots, small stories of an evening or two. Both are recorded with one form,
`gm-plot.sh plan` (`lib/plot_plan.py`), at the start of a campaign and later: what it is after and
where it stands, what is really behind it (facts, with who knows them), the ways it can go
(consequences that wait for a recorded fact), what moves it (a clock, with what others notice on the
way), and how it reaches the character (a consequence where they come by, or a piece of the news). A
faction's plan has a form of its own, made of the same parts (`lib/faction_plan.py`).

The skill `gm-plots` says how a new one comes about: the player is asked what kind of story they
would like, and which of a few ideas. Some of these come from the agent `plot-weaver`, which reads
what goes on and nobody looks at, and which is also to have new ones: not everything hangs together.
The GM then makes the spine and the branches, and the agent adds a detail here and there
(`gm-plot.sh weave`). When the main plot ends, the command and every later brief point there until
there is a new one (`plot_manager.without_main`); it follows the last one (`follows`).

People have steps of their own: what someone does about what they are after is a clock with one
segment, made when a scene with them ends
([what they are after now](npc-model.md#what-they-are-after-now)).

## Factions act by themselves

A bag draws which faction acts next as time passes, two or three times in a session
([the faction bag](world-rules.md)). What it does then is decided by an agent
(`.claude/agents/faction.md`), who knows only what that faction knows, so that no faction acts on
what only the GM knows. However much time has passed, the GM gets one message for all the turns
owed, and each faction is asked once for all of its own:

1. **Its view** (`gm-faction.sh mind`, `lib/mind.py`): its own plan and how far along it is, its own
   strength in numbers, and the facts it holds. Of the others only what anyone could see: who is
   how present where, and roughly how strong they look; how strong they are in secret, nobody can
   say.
2. **Its decision** (`gm-faction.sh decide`, `lib/faction_decisions.py`) goes to the script and not to the
   GM: one action for each turn, and beforehand what really happens if it succeeds and if it
   fails, and who notices what of it. They wait in `faction-decisions.json`.
3. **The turns** (`gm-faction.sh turn`): the script rolls them (`lib/faction_turns.py`) in the order
   they were drawn, each on what the ones before it have changed, moves the numbers and the plans,
   and records the facts. An action that can't be done any more when its turn comes becomes a
   `build`. The GM reads what others noticed, and narrates what of that the character would.

**Its plan** the faction makes itself too (`gm-faction.sh plan`, `lib/faction_plan.py`): the first one
when the world is made or the faction comes up, and a new one when its plot has succeeded or failed;
then the agent goes by what the faction knows of how it ended. Whoever has no plan is asked for one in
the same message as for the turns. The script makes the plot, its clock, what others hear on the way,
and what everyone learns when it has worked. The GM reads all that, since it judges when a goal is out
of reach; how the faction means to get there is a sealed fact.

A **job** for the character and an **ask** come out of the same bag (`lib/faction_jobs.py`). The
faction's agent writes the offer of a job when it is asked for the faction's turns: what the
character is told, what it pays, who brings it, and what they aren't told, which is sealed. If they
refuse or fail, the faction does what it had decided for that case, like a turn. What someone asks
of the character, their actor says. Both wait a day for a moment that fits; then the faction does
the job itself, as a turn of its own, and whoever wanted something has found someone else
(`faction_rules.let_pass`).

**How it regards the character** (`Standing`; with the police the heat) the faction judges itself too
(`gm-faction.sh regard`, `lib/regard.py`), by what it knows of them: as soon as a scene is over in which
it has learned something, its agent is asked in the same message as for the turns. The number moves
when the GM has the turns played, and goes back to its resting point by itself. With it comes a
line, what the faction's people are told of the character: their actors go by it, and the card shows
it to the GM. From −3 and from +3 on the faction may do something about them unasked, one thing at a
time: a consequence sealed until it goes off, which says what it sets out to do and not how it ends.

So what nobody saw costs nothing until it comes out. What a faction learns of the character comes
- from its people: when a scene ends, the actor of whoever belongs to it is asked what they tell it,
  and when ([aims](npc-model.md#what-they-are-after-now)). Until then the character can stop them;
- from its eyes at a site: when the party leaves, a `[CHECK]` names what it may have seen
  (`regard.may_have_seen`);
- from anybody else who tells it, and from what everyone knows. That alone is no reason to ask its
  agent, unless it is about the faction.

A fact that doesn't name the character ("a woman with a chrome arm") isn't held against them: the
faction doesn't know who it was, until it finds out.

**What really happened is sealed:** the faction's own fact, whose text the GM's tools show only as
`[SEALED]` (`facts.shown`), so that it can't slip into the narration. Those who know it do act on it:
the members through their actors, the faction in its next turn. The cards name it, by its id, where
it happened and with who knows it. It opens when the character or the street learns it, or when the
GM reads it because the character looks into it (`gm-note.sh open`). A faction that spies learns one
of its rival's facts, sealed or not.

## The news

What the factions do and what the character does in front of strangers is talked about in the street,
and the character hardly ever hears of it. The news brings some of it to them (`gm-news.sh`,
`lib/news.py`), inside the scene and buried in noise: an advert on their own device, a screen in the
lift, the radio at the bar.

- **A stock for each day of the game** is written by an agent, the `newsmonger`
  (`.claude/agents/newsmonger.md`), who knows only what is public or said in the street, and so can't
  give a secret away. Up to four of its ten pieces are made of that; the others are made up, on
  subjects drawn by lot, so that they don't become a habit. It is asked for in one message with the
  other agents of that moment.
- **Channels:** with the first stock the agent names what carries the news in this world and how one
  comes across it. Each piece is written for one of them, in its voice. The smallest is what people
  tell each other: what only those who live there or saw it can know goes no further, so somebody's
  private affair comes from a neighbour and not from the radio. A channel that carries something real
  carries something made up too, so that it doesn't give itself away.
- **A piece comes along** every few hours of the game, with a journey or as time passes; when the
  character looks at the news, there are more. The GM chooses what carries it in this scene. People
  have caught some of it too: a third of the pieces is in their view, a different third for each.
- **What was in it, the character knows,** as the street tells it. Noise is forgotten, unless the player
  goes after it.

The stock is where it can grow: anything can put pieces in, such as a big event announced days ahead,
and a channel can get an owner, whose slant it has.

## Where plots cross

Each plot is made by somebody who knows their own side of it, and how a faction means to get there is
sealed even from the GM. So nobody would see where two of them touch. The agent `plot-weaver`
(`.claude/agents/plot-weaver.md`, `lib/weave.py`) does: it alone reads all of them
(`gm-plot.sh threads`), and writes what happens where two cross (`gm-plot.sh weave`). When a session ends
and the plots have moved, it is asked.

- **A crossing is a consequence that belongs to both plots.** It waits for the character to come to a
  place or to be with somebody, or for anything else a consequence can wait for. At most four wait at
  once, and those that no longer fit the agent takes back.
- **Until it happens it is sealed:** the GM sees what it waits for, not what it brings.
- **When it happens,** the character comes upon something they can see, hear or hold. What is behind it
  is a sealed fact of those who know it, and what others noticed is on record for them.
- **What they do about it** the agent doesn't write. The factions and the people learn of it, and their
  own agents decide.

## Related

- [Scene context](scene-context.md) — where clocks and waiting consequences show up
- [Importing a book](../flows/import-a-book.md) — where clocks and consequences get seeded
