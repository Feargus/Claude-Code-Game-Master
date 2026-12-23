# Recall by meaning, and the Loremaster

*Not rewritten yet: some details may be out of date (the code decides).*

## Recall by meaning (since 2026-11-15)

`gm-note.sh find --like "<question>"` ranks the facts by how close they are to the
question: "have we met a clown?" finds "Pagliacci took off his makeup and wept". It
replaced `gm-recall.sh recall` and `lib/campaign_memory.py` (keyword recall over plots and
facts, and before that session summaries and arc entries).

- **The model** (`lib/embedder.py`): EmbeddingGemma-300m, 4-bit, on ONNX Runtime; no
  PyTorch. Chosen by a benchmark on a Raspberry Pi 4: about 6 s to load, under a second per
  text, 0.5 GB of RAM. Part of the game since 2026-11-22 (the packages come with `uv sync`,
  the model with `gm-recall.sh setup`): recording a fact, `find --like`,
  `gm-plot.sh add` and, once play has begun, a new person or place are refused without it.
- **The helper** (`lib/embed_helper.py`): a process that keeps the model loaded, reached
  through a Unix socket in a RAM folder. The first command that needs the model starts it;
  it exits after 30 minutes unused; a command that finds it outdated (other model files or
  code) replaces it, and one that can't reach it loads the model itself. A question by
  meaning then takes about 1.3 s instead of 7.
- **The vectors** (`lib/embedding_store.py`): one per fact, place, person, plot and
  `on_fact` trigger (`trigger:<consequence id>`: only the fact it waits for, not what the
  consequence does), in the campaign's `embeddings.npz` (derived). A new fact
  and the triggers are embedded at once, as the fact is recorded; for the rest, saving
  `facts.json`, `locations.json` or `plots.json` starts a background job when the command
  ends; one job runs at a time (a lock), embeds what is new or changed and exits.
- **The ranking** (`lib/recall.py`): who knows a fact is a hard filter (`--held-by`,
  `--hidden`, `--secret`, `--truth`, `--text`); what comes from matching words
  is only a bonus (`--about` +0.10, `--at` +0.05, `--plot` +0.05, recency up to +0.05),
  because those links can be missing. Facts a hard filter removed but that would have
  ranked among the shown ones are named as near-misses, so a gap in the data shows.
  The question is asked without the character's name, which nearly every fact has; one
  that reads like a single person by their sheet (0.35 or more, 0.08 ahead of the next)
  gives that person's facts the `--about` bonus, and says so. Attitudes are left out.
  Each fact is shown with its score, which compares only within one question (right
  facts scored 0.38–0.44 for one, wrong ones 0.51–0.57 for another), and a drop of 0.08
  or more after the best ones is marked.
- **Suggestions:** `gm-plot.sh add` lists the recorded facts closest to the new plot; once
  play has begun, `gm-npc.sh create` and `gm-location.sh add` refuse a record that reads like
  an existing one (similarity 0.70 or more; a person re-described scored 0.63 to 0.74,
  different people at most 0.65; a room of a site against the other rooms of its site 0.75,
  since they share where they are and what they are like) unless `--another` is given.
- **The check as a fact is recorded** (`lib/recall_notes.py`): the new fact is compared
  with the `on_fact` triggers (0.65: each consequence it may trigger, with the command to
  fire it; nothing fires by itself), the open plots (0.45, clearly the best), the people
  (0.55, and closer than the character and everyone it is linked to), the consequences
  still waiting (0.60: one whose event it may already be, played before its trigger, with
  the command to resolve it; 0.75 for what a clock brings when full, which the facts leading
  up to it read like: a faction's plan, a meeting set) and the earlier facts (0.80; 0.85 for one
  from the same scene, at the same site within the hour, whose moments read alike; versions of
  one truth aside, not after an edit: a fact it may repeat, with the commands to tell the earlier one and edit
  the new one down to what is new, or to make the new one a partial version of it) and the cases written for the world's rules (0.50, a
  first guess: the closest, with how the rule is judged there and the command to change it;
  only what happens in a case is embedded; a case kept from play is left out, since whatever
  happens around the same people and places reads like it), and the fact's own output names
  what fits.
- **The check as a consequence or clock is made** (`check_events`, the same module):
  `gm-consequence.sh add`, `gm-clock.sh add` with an outcome and `/gm world` compare it
  with the consequences still waiting and the outcomes of the clocks not yet full (0.60,
  a sign on its own clock aside): the same event twice, with the commands to move or
  remove the clock, or to keep one of the two. A plot or person from 0.65 (`CONFIDENT`) is linked at once, with the
  command to undo it; a consequence is only ever named. Every comparison worth a look goes into `recall-check.log`,
  with each consequence the GM fired by a fact, to tune the thresholds.
- **A fact not embedded yet** (the background job is still running) is embedded by the
  query itself, up to 10; beyond that it counts as average.

## The Loremaster re-indexes the whole book per instance

`Loremaster.__init__` loads the campaign's book text and calls `index.build(text)` every
time it is constructed (`lib/loremaster.py:29-31`). There is no persisted index, so
construction cost scales with book size — which is why `gm-lore.sh` is an on-demand call
for new/important scenes, not something wired into every context load. It reads `source/current-document.txt` in
the campaign directory; without it, every brief comes back with empty chapters.

The gate is the point of the module: a cached location that is not flagged `important`
returns immediately with no read. Two tiers of output (since 2026-08-13):

- **Default** — pointers + a bounded `grounded_excerpt` (`EXCERPT_CHARS`). This is what
  `gm-session.sh move` auto-runs on the **first visit** to a location when the campaign
  retains book text — the cache gates it, so revisits are silent and the deep read fires
  once per place.
- **`--full`** — the same brief plus `chapter_text`, the *entire* chapter span, for the
  long-context read when the GM actually narrates the place. The full text rides the
  return, never the cache — the book file is the storage.

(Until 2026-08-13 the excerpt was 500 chars and nothing returned the full span, so the
"long-context read" the module was built for had no way to happen.)

## Related

- [Scene context](scene-context.md): the start brief and the cards
- [Book search](rag-stack.md): the search over a campaign's source book
