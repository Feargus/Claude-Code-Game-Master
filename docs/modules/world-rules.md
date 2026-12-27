# The world's own rules

*Not rewritten yet: some details may be out of date (the code decides).*

Every campaign plays by the repo's rules (skill contests, wounds, growth, clocks,
consequences, facts). A world adds a few rules of its own on top, made with the world
in `/new-game` or `/import` (the `gm-rules` skill), and played from the brief.

## Where things live

| What | File | Written by |
|---|---|---|
| The rules: one building block each, with this world's numbers and words | `ruleset.json` → `rules` | `gm-rule.sh define` (at creation) |
| Rule lines that are no mechanic (prices, the currency) | `ruleset.json` → `plain_rules` | `gm-rule.sh plain` |
| Where each rule stands, per holder | `rule-state.json` | `gm-rule.sh change`/`set`/`reveal`/`hide`, the character's creation, a hand-over |
| Every change, with its cause | `rules.log` | the same |

A rule says who can hold it (`held_by`: `player`, `npc`, `faction`, `location`,
`world`). Each holder has its own value, which starts at the rule's `start` and is
written to `rule-state.json` once it is set or changes. Holders use the facts' ids
(`faction:<id>` from `factions.json`), and `world` is one value for the whole world.

## What reads them

- **The brief**, YOUR WORLD'S RULES (`world_rules.brief_lines`): the plain lines, then
  each rule (summary, when, its cases, notes, its command) with the character's, the
  world's and the factions' values, each with what it means now (the results on, in
  words). Texts are never cut. Two lists are kept short, each with the command that shows
  the rest: of a counter's other results the next one each way (`results_next`), and of the
  cases from play the newest three.
- **The cards**: a person's or a place's values, with the results on now
  (`holder_lines`).
- **The header** (`gm-session.sh header`, `lib/header.py`): the world's and the
  character's known values, `Air 4/5 · Bleed 2/6`, at the end of every reply in play.
- **`gm-player.sh show`**: the character's values, hidden ones marked.

## Hand-overs

When the story passes to another character (`handover.move_id`), the values follow the
people like the facts do: the outgoing character's become the new NPC's, a canon NPC's
become the player's. Values of rules the new holder's kind can't hold are dropped, with
a note.

## Building blocks

One module per block, each with the same names, which `world_rules.py` dispatches to
through its table `BLOCKS`: `FIELDS`, `HOLDS` (whether it keeps a value
per holder; a roll doesn't), `check`, `default`, `outcomes` (what can carry effects),
`rule_lines`, `holder_line`, `summary`, `start` and `set_start` (starting values),
`on_redefine` (fit a holder's value to a redefined rule, or say why not),
`apply_time` (what time moves) and `report_lines`. A new block is a new module and a
line in `BLOCKS`. What the blocks share, `RulesError` too, is in `lib/rule_common.py`.

Built: the **counter** (`lib/rule_counter.py`: a number in a range; results by range, cumulative unless they
have a `to`; options: a **rate**, `lib/rule_time.py`, applied by `time_manager.py` on every
advance and set, counting whole periods from each holder's `rate_from`; **hysteresis**,
a result's `off_at`, using the stored `on`; **overflow**, back to `back_to` with a mark
due, recorded by `gm-rule.sh mark`; **streak**, `gm-rule.sh break`) the **budget** (`lib/rule_budget.py`: split all at once with `gm-rule.sh split`, each
part's effects once per `per` units; then spent until `refill`, or until its `period`
passes, from `period_from`), the **bag** (`lib/rule_bag.py`: tokens per holder, drawn at random by count, kept out
or put back; `draw_every` draws once per period from `draw_from`; `put`/`take`/`refill`;
an empty bag reports `when_empty`), the **plane** (`lib/rule_plane.py`: two axes per holder, stored as `axes`; regions
by `where` conditions, all that hold are on; a change moves one axis; `rates` per
axis, each with its own `rate_from`), **states** (`lib/rule_states.py`: a named state per holder, moved along its `moves`
by `gm-rule.sh move`, or any way by `set`; an `after` moves it on as time passes, from
`entered`; a state's effects run on entering, its `when_off` on leaving) and the
**roll** (`lib/rule_roll.py`: dice plus named amounts and
optionally a counter's value, read from results by `from`; keeps nothing, logs the
roll).

## Results that act (`lib/rule_effects.py`)

A result's `effects` run when it comes on, its `when_off` when it goes off; its `gm`
line is printed as "Do now:". The effects: `change` (another rule's value, for the
same holder or `of` another), `rate_of` (a holder's rate in steps, and its own point: `toward` or `shift`), `state` (a move, allowed ones only), `tokens` (into or out of a bag), `clock` (`start` or `advance`), `condition` and `credits`
(the character's: for any other holder they are "not done", and a clock started for
another holder names them in its text). A rate with `toward` pulls the value
toward it (`by` above 0) or pushes it away (below 0), from either side
(`rule_time.step`); `rate_of` can turn a pull into a push. `world_rules.change` runs them and passes a chain along: a change an
effect makes runs its own results' effects, a rule changes once per holder in a chain,
and a chain stops after `MAX_STEPS` effects. Clocks and consequences are opened through
the active campaign, so a change on a campaign that isn't active runs neither (it says
so). What is checked when the rules are defined: the shape of each effect, that a
change names a rule that exists and can be held by the same holder (or its `of`), and
not its own rule. A rule other rules' effects change can't be removed.

**A consequence's rule effects** (`consequence_effects.py`, `"type": "rule"`, `gm-consequence.sh
add --rule-effect`): `change`, `rate_of`, `state` or `tokens`, checked when the consequence
is added as a rule's are, `of` resolved to its holder, run through `rule_effects.run` when it
fires.

**The faction bag** (`faction_rules.bag_rule`, "Faction turns"): a repo bag whose tokens
and `draw_every` are built from the current factions each time the rules are read. Two
bag options it uses, open to any bag: `top_up` (below N tokens, add some, and a kind
that ran out) and `"owed": true` on a result (the drawn token waits in the holder's
`owed` queue; `rule_bag.owed`, `settle`). `gm-faction.sh turn` plays the turns in the queue, a
joker being one of every faction
([who decides what they do](living-world.md#factions-act-by-themselves)); `gm-faction.sh job <faction> offer` settles a faction's job
token (`job:<id>`), `gm-faction.sh ask` a `people` token (`lib/faction_jobs.py`).
`faction_rules.owed_lines` and `offer_lines` say what is owed, after a time step, at a move and in
the brief.

**Relations move by themselves** (`faction_rules.add_relation`, `drift`): a faction turn's
hostile actions and deals, and taking presence where others are present
(`faction_turns._relation_deltas`); and as time passes, an exponential relaxation toward
each pair's resting point (τ = 30 days, `rule_time.apply` calls `drift` at every step). The
decimal value is kept as `exact` beside the whole number, which follows its rounding
through `world_rules.change`.

**`Standing`** (`world_rules.STANDING`): how each faction regards the character. Every
campaign defines it, and scripts read it by this name, so a rule of that name must be a
counter held by factions. Its number is each faction's own to give
([how it judges](living-world.md#factions-act-by-themselves)), so the brief shows only what
it is and where it stands, and no new fact is held against its cases. A faction's own point is a holder's rate `toward`
(`gm-rule.sh rate --toward`). While a campaign is made, `gm-rule.sh set` puts that point
where it puts the value, and so it does for a pair's Relation (`faction_rules.rests_there`):
how they stand at the start is how it has long been.

**A holder's own rate** (`rule_time.set_rate`) replaces the rule's for that holder. For a
rule with one holder (held by the world or the player alone) a rate set by command is the
rule's own instead, so there is one rate to read; one an effect sets (`rate_of`) stays the
holder's, on top. When a rate is defined or set, the output says where it takes the value
in the world's words (`rule_time.heading_check`: "goes down by itself, 1 every 7d, to 0
(\"Cascade\", at 0)"), so a sign set the wrong way round shows at once.

**`on_rule`** (`consequence_triggers.py`, an event trigger like `on_clock`): the match is
stored as `"<rule>:<value>@<holder>"`; `world_rules.change` fires it for every value the
change reached, after the effects. How the GM uses all this: the `gm-rules` skill.
