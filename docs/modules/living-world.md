# The living world

*Not rewritten yet: some details may be out of date (the code decides).*

Three systems claim to run without the player: consequences fire on triggers, threat
clocks tick toward a beat, and a between-sessions world tick advances off-screen
developments. **They are wired to very different degrees.** Verified 2026-08-13:

| System | Automatic trigger | How it actually runs |
|---|---|---|
| Consequences | **Yes** | `gm-time.sh advance` checks them at each moment of its walk (below), `set` once, `gm-session.sh move` at each place it passes and at the destination (between them only the time can fire one) |
| Threat clocks | **Time-clocks: yes** (since 2026-08-13) | `gm-time.sh advance <duration>` (or `set`) moves the campaign's `game_time`, and every `advance_on: "time"` clock is recomputed from it: it stores `starts_at` and `due_at`, and its filled share is the share of that span that has passed. A clock with no due time gets one day per segment. Event clocks stay manual: `gm-clock.sh advance "<name>" [--ticks N]`; a time clock is refused there, since a push by hand would only stall it until time caught up. A time clock is sped up or slowed down by moving its due time instead: `gm-clock.sh due "<name>" --earlier|--later <duration>` (or `--due-in`, `--due`). The start stays, and the clock is recomputed at once, so bringing it forward may fill segments and fire them on the spot; pushing it back never empties it. Filling one fires its consequence (below) |
| World tick | **No** — GM-invoked by design (`/gm world`) | the developments are a model call; `gm-session.sh world-tick <<'EOF'` (the JSON, then `EOF`) records each as a fact, plus an optional consequence (with real triggers) and/or clock (since 2026-11-06; before, each was a consequence with no usable trigger), is all-or-nothing, warns (naming the overflow) when the count exceeds the advisory cap of 3, and stays logged / rollback-able. Before 2026-08-13 `WorldTick` had no caller at all |

**The walk, and where time stops (since 2026-11-18, `lib/time_walk.py`, `lib/time_stops.py`).**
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
moment it is recorded (`gm-location.sh add --exit`, or the opening's `path`), so the map is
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
--consequence`, a development's or a `start_clock` effect's clock), so it is shown,
compared, fired and resolved like any other consequence, and the brief shows it under the
clock as "When full". Each fires when the clock reaches its segment (`_fire_on_clock`,
after the clocks file is saved), with the reason "clock <name> at 3/3", and only once,
since a fired consequence matches nothing and clocks never empty. A clock with no outcome
fires nothing when it fills. A full clock leaves the brief once what it set off is resolved
(`played_out`); `gm-clock.sh list` keeps it. `gm-clock.sh remove` takes the consequences
still waiting only on the clock with it; one that also waits on something else keeps its
other triggers, and what has fired stays.

## Waiting, fired, resolved

A consequence fires **once**. Firing writes `fired` (the reason, the real time, the game
time, the fact that set it off) onto it and leaves it in `active`; from then on it matches
no trigger, whatever its triggers and however long it stays. Each time time passes
(`gm-time.sh advance` and `set`, `gm-session.sh move --takes`) it is listed again as a
`[CHECK]`, until `gm-consequence.sh resolve` moves it to `resolved`. `gm-consequence.sh rearm` removes
`fired`, so it waits again (the moment was wrong, or it should happen once more); what its
effects did stays done.

## The log of firings

Every firing appends to `provenance` in `consequences.json` (`gm-consequence.sh log`).
There is no rollback: git is the undo.

## Presence is shared: the scene list

`tick_from_session` calls `npcs_present`, the same party-or-scene-list test as the
session brief and the place brief, so `on_npc` fires only for NPCs the GM put in the
scene (`gm-scene.sh enter`, which also runs the tick at once). See
[scene context](scene-context.md).

## Async plot planning — the plot desk (since 2026-08-16)

Mid/long-game planning gained a live plot-creation path and an async worker. Two facts
that span files:

- **`gm-plot.sh add` is the only run-time way to CREATE a plot** (`plot_manager.add_plot`).
  Before it, `plots.json` was populated solely by the `/import` extractor; the GM could
  only `update`/`complete`/`fail` existing rows. A seeded thread defaults to
  `status: dormant`, so it stays OUT of active STORY THREADS. Advancing it wakes it:
  `update_plot` flips `dormant`/`available` -> `active` (a not-yet-active thread that gets
  progress is now in play). `add` refuses to clobber an existing name — extend that one
  instead.
- **Dormant threads resurface on their own via READY THREADS.** `SessionManager._ready_threads`
  surfaces a dormant plot when one of its linked `npcs` is present (same `npcs_present`
  predicate as everything else), its linked `location` is current, or a clock whose
  `linked_plot` names it is at least half full — rendered as `--- READY THREADS ---` in the
  brief. It only *nudges*; the GM wakes the thread with `gm-plot.sh update`. The plot's
  `npcs`/`locations` are therefore load-bearing metadata, not decoration.

The **`plot-weaver`** agent (`.claude/agents/plot-weaver.md`) is the async front door:
spawned in the background from a one-line seed, it grounds the idea in RAG, weaves it onto
existing entities/edges/clocks (via the WORLD INDEX), and persists ONE dormant thread —
`add` + a `--plot` clock + an `on_npc` surfacing consequence — then returns one line.
It fits "plan as you go,
never pre-build": one small dormant thread, not a gazetteer.

## Related

- [Scene context](scene-context.md) — where clocks, pending consequences, and READY THREADS surface
- [Importing a book](../flows/import-a-book.md) — where clocks and consequences get seeded
