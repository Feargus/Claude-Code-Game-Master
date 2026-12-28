# The living world

The world moves by itself while time passes in the game, and only then. This page is about time, about
what waits for its moment, the plots, and the news. The [factions](factions.md) have a page of their
own, and so do [people and what they do about what they want](npc-model.md#what-they-are-after-now).

## Time

`gm-time.sh advance 4h` doesn't jump. It goes from one moment at which something changes to the next, so
that every clock, rule, wound and waiting event sees the time as it is then (`lib/time_walk.py`).

**Time stops at the first moment with something to play now** (`lib/time_stops.py`): something happens
that isn't off-screen, a clock is full, or one of the world's rules asks for something. What happened
before that is listed under "Meanwhile". The GM plays the moment, or goes on with the command that the
output gives. `--through` lets time run past something by its name; given alone, past everything ("three
weeks pass").

**A trip** (`gm-session.sh move`, `lib/travel.py`) takes the shortest way over the exits on record, and its
time passes in equal parts from place to place. What waits at a place on the way happens there and stops
the trip, and so does a blocked exit. Every place has an exit from the moment it is recorded, so the
map is in one piece.

## What waits: consequences

A consequence is something still to come: what happens, and what it waits for (`gm-consequence.sh`,
`lib/consequence_manager.py`). It can wait for several things, and any one of them is enough:

| Trigger | It happens when |
|---|---|
| `on_location` | the character comes to a place |
| `on_npc` | the character is with somebody |
| `on_time` | it is a certain time of day ("night") |
| `on_clock` | a clock is full, or has come so far |
| `on_death` | somebody dies |
| `on_learn` | somebody learns a fact, or anything about somebody |
| `on_rule` | one of the world's own rules reaches a value |
| `on_fact` | the GM says that it has: for everything the others can't express. [Recall](campaign-memory.md) names it when a new fact reads like it |

- **It happens once.** Then it stays on the list until the GM has played it and resolves it. One that came at
  the wrong moment is set back (`rearm`): it hasn't happened, and waits again once the character has left
  the place.
- **It can do things by itself:** become a fact with those who know it, tell somebody a fact that is on
  record, start a clock, move one of the world's rules.
- **Off-screen,** it happens where the character isn't. It is decided when it is written, and time doesn't
  stop for it.
- `gm-consequence.sh log` says why each one happened. There is no undo but git.

## Clocks

A clock only counts: it has a few segments, and they fill (`gm-clock.sh`, `lib/threat_clocks.py`).

- **A time clock** has a moment at which it is due, and fills by itself towards it. When the story speeds a
  deadline up or slows it down, that moment is moved (`gm-clock.sh due`), never the clock.
- **An event clock** moves only when something in the story moves it: the GM by hand, or a faction's deed.

What a clock brings are consequences that wait for its segments: signs on the way, and the outcome on the
last one. A deadline, a meeting, somebody's next step and a faction's plan are all clocks.

## Plots

A plot is somebody's goal with progress, or the trouble the story turns on (`gm-plot.sh`,
`lib/plot_manager.py`). It never moves by itself: clocks, consequences, factions and the character move it.
Facts, clocks and consequences say which plot they belong to, so the GM sees each plot with what pushes
it and what is still secret about it.

| Kind | Whose |
|---|---|
| `main` | the character's own trouble, which carries the campaign. Never more than one |
| `side` | a small story of an evening or two |
| `antagonist` | [the one person](npc-model.md#what-they-are-after-now) who works against the character. Never more than one |
| `background` | a faction's plan, or the world's own business |

**A new main or side plot** (`/gm plot`, the skill `gm-plots`) begins with a question: what kind of story
would you like? You choose from a few ideas, some of which grow out of what already goes on. Then the GM
makes it (`gm-plot.sh plan`, `lib/plot_plan.py`): what is really behind it, the ways it can go, what moves
it, and how it reaches the character.

**When one ends,** it has succeeded or failed, and the output lists what still waits in it: the GM decides for
each whether it still comes. After the main plot there is a quiet stretch, and then you are asked what
comes next.

## Where plots cross

Each plot is made by somebody who knows only their own side of it, and how a faction means to get there is
hidden even from the GM. So nobody would see where two of them touch. The agent `plot-weaver`
(`lib/weave.py`) does: it alone reads all of them, before a story begins and at the end of a session in
which the plots have moved.

What it writes is an event that belongs to both plots, and waits like any other, mostly at a place or for
a person. The GM sees that it waits, not what it brings. When it happens, the character comes upon
something they can see, hear or hold. What the factions and the people do about it they decide
themselves.

## The news

What the factions do, and what your character does in front of strangers, is talked about in the street.
The news brings some of it to you, inside the scene and buried in noise: an advert on your own device, a
screen in the lift, the radio at the bar (`gm-news.sh`, `lib/news.py`).

- **A stock for each day** is written by the agent `newsmonger`, who knows only what is public or said in
  the street, and so can't give a secret away. Less than half of it is true. The rest is made up, on
  subjects drawn by lot.
- **Each world has its own channels,** from what everybody wears on the wrist to what neighbours tell each
  other. Somebody's private affair comes from a neighbour, not from the radio.
- **A piece comes along** every few hours, on a trip or as time passes, and there are more when you look.
  People have caught some of it too, each something else.
- **What was true in it, your character knows from then on,** the way the street tells it. The made-up rest
  means nothing, unless you go after it.
