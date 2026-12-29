# The world's own rules

Every campaign plays by the same rules: rolls, wounds, growth, clocks, facts. A world can add a few of
its own, for what makes it unlike others: air that runs out, a debt that grows, a sea that rises, a
city's patience. They are agreed when the world is made (the skill `gm-rules`), and shown to the GM at
the start of every session.

## Six building blocks

Each rule is one block with this world's numbers and words (`gm-rule.sh`, `lib/world_rules.py`):

| Block | What it is | For example |
|---|---|---|
| counter | a number between two ends, with results along the way | the air in a station, a debt |
| states | stages, and the ways from one to the next | an alert, an addiction |
| plane | two numbers that only matter together | chrome against what ties you to people |
| bag | tokens drawn at random | a job's luck |
| budget | something split up, and used up | a week of free time, a gang's soldiers |
| roll | dice, read from a list of results; keeps nothing | how a gang meets a stranger |

A counter can do more: move by itself as time passes (a rate), stay tipped over until things have really
calmed down (hysteresis), leave a lasting mark when it runs over (overflow), or count a run that one
failure ends (streak).

**A roll can move a counter by itself.** What a try takes (mana, the charge of a deck, the last cartridges)
goes with the roll, whatever comes of it, and without enough of it there is no roll. A chase and the like
are a counter too, [only for as long as they last](../flows/play-turn.md#a-struggle-over-several-turns).

**Who has the value:** the character, a person, a faction, a place, or the whole world. Each has their own.
You see the character's and the world's in the line at the end of every reply, unless they are hidden; then
the GM shows only their signs.

## How a rule is judged

A rule comes with **cases:** what could happen, and what it does to the value ("a body left in the street: the city's patience −1").
The GM judges by them, and keeps its own judgments from play as new cases, so that it judges alike next
time. A case becomes fixed, or is banned, only on your word.

## Results that act

A result can do things by itself (`lib/rule_effects.py`): move another rule, change how fast a value moves,
start or move a clock, put tokens into a bag, take money, or give the character a condition. One result can
set off another; a chain ends after a few steps. Whatever a script can't do is printed for the GM as "Do
now:". A [consequence](living-world.md#what-waits-consequences) can move a rule, and can wait for a value.

## Rules that every campaign has

[The factions](factions.md) run on the same blocks (`lib/faction_rules.py`): power and relations are
counters, and a bag decides who acts next. `Standing`, how each faction regards the character, is a counter
too, in the world's own words. Its number belongs to the factions, not to the GM.

## Where they are

The rules are in the campaign's `ruleset.json`, the values in `rule-state.json`, and every change with its
reason in `rules.log`. When the story passes to another character, the values stay with the people they
belong to.

Each block is a module of its own (`lib/rule_counter.py`, `rule_states.py`, …) with the same functions. A new
one is a new module and a line in `BLOCKS` (`lib/world_rules.py`).
