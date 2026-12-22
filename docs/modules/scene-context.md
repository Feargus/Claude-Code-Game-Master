# Scene context — the brief and the cards

*Claude, 2026-11-19: kept from the upstream docs, not yet rewritten.*

This is the mechanism the whole product rests on: instead of hoping the model remembers,
the harness *pushes* the campaign at it. The start brief (`gm-session.sh context`, `Brief`
in `lib/brief.py`) at the start of a sitting; the cards (`lib/cards.py`) with every command
that changes the scene.

## What the start brief carries, and why (rebuilt 2026-11-15)

The brief is read once, at the start of a sitting; during play the cards come with the
commands that change the scene (`lib/cards.py`). It is ordered by plot, because the plots
are the spine: what matters is what belongs to a plot. `Brief.SECTIONS`, in order:

- **header**: the world's name, the place and the game time.
- the **play style** lines, only where they differ from
  what `CLAUDE.md` says by default.
- **PLOTS**, every open plot, most pressing first (`plot_manager.plot_order`): where it
  stands (its one sentence), whose goal it is, its sketches (named, not built), its clocks,
  its consequences waiting for a recorded fact (`on_fact`; the scripts fire the others
  themselves and print them then), and **what the character doesn't know of it**: secrets
  and facts only others hold, up to five, newest first, each with who knows it, then the
  `gm-note.sh find --plot … --hidden` for the rest. What the character knows is not listed
  per plot: the plot's sentence says it, and LATEST shows what just happened. The secrets
  are what the GM must not forget, and can't search for without knowing they exist.
- **IN NO PLOT**: the same three lists for what belongs to no open plot.
- **CHARACTER** and **PARTY MEMBERS**; **WHAT <NAME> GETS WRONG** (the character's wrong
  or partial beliefs, each with its truth).
- **THE WORLD**: what the player approved when it was made: the premise, the genre bend, the
  tone and the themes ([the world bible](world-bible.md)).
- **YOUR WORLD'S RULES**, never cut.
- **NARRATIVE VOICE**: the narration's person and tense, the style, the world's own words
  (the glossary's terms) and three sample passages, a prose target, not lore.
- **THE SCENE**: the place's card and a card for each person present. Each list on a card
  shows the facts that fit the scene best (`recall.SceneRanker`): by meaning when semantic
  recall is installed, the query being the average of the place's, its last facts' and its
  plots' vectors (no model is loaded); the place and the people present add bonuses. The
  place card lists what the character knows that fits, then what they don't.
- **LATEST**: the five newest facts not printed above, for picking up where play stopped;
  newer ones printed above (often on the place's card) are named by id first.

A fact is printed once; later it is named by id ("also f12"). There is no `--full`, no
KEY FACTS by category, and no session summary (the session log is gone). `DM_DEBUG_CONTEXT=1`
prints an approximate token count to stderr without changing the output.

## Which search tool

What the world remembers: `gm-note.sh find --like "<question>"`, by meaning
([recall](campaign-memory.md)). In a campaign made from a book, `gm-search.sh "<question>"`
searches the book by meaning ([RAG stack](rag-stack.md)); without a book it is refused.
`gm-enhance.sh query` is **not** a search — it takes an entity *name*.

Who is here is one helper, `npcs_present` (`lib/entity_manager.py`): party members
always, plus the NPCs on the **scene list** (`campaign-overview.json` → `scene`), which
`gm-scene.sh enter` / `leave` keep and every move resets to the party (since 2026-11-07).
A list stored for another location counts as empty. Beside it, the scene's **listeners**
(`gm-scene.sh listen`: a bug, a tapped comm, eyes in a public place) are default holders of
every fact recorded there but never present, and every move resets them too. Location tags no longer decide
presence: they say where an NPC is usually found (`npcs_usually_at`, exact,
case-insensitive), shown in the brief as "Usually found here, not in the scene". Before,
presence was the tags, so an NPC was "here" whenever the player stood where they were
tagged, and never anywhere else; in rust-chrome that meant nobody was ever present except
in "Lanternside" itself.
The cards, the consequence tick and a fact's default holders call it. "The Inn" must
not count as "The Inner Sanctum", and an untagged party member must still stand in the
room.

## Related

- [Recall by meaning](campaign-memory.md) — `gm-note.sh find --like`, and the vectors behind it
- [Living world](living-world.md) — clocks and consequences that appear in the brief
- [A play turn](../flows/play-turn.md) — where in the loop each door is called
