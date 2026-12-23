# Lean core, skills on demand

*Claude, 2026-11-19: kept from the upstream docs, not yet rewritten.*

`CLAUDE.md` is always in context; the `gm-*` Skills are not. The core routes; the
Skills hold the mechanics. The alternative — one large always-on ruleset — spends the
model's attention on rules that have nothing to do with the current beat, and it is what
this repo migrated *away* from (the pre-lean `CLAUDE.md` is 1227 lines, in git history).

## The line between router and skill

**Router keeps:** the core loop, persist-before-narrate, the action router table, movement,
output format, the search guide, the memory policy, and stakes/death.
These are needed *every* turn or needed to decide *which* skill to load.

**Skills hold:** anything you need only in a specific moment — combat resolution,
condition tables, what earns XP, how a site is played. What every reply needs, such as how
to narrate, belongs in `CLAUDE.md`: a skill meant for every reply isn't loaded for every
reply.

## Enforcement point

`tests/test_lean_core.py`:

- `CLAUDE.md` still has its load-bearing sections by name (Core Loop, Action Router,
  Movement, Output Format, Search Guide, Auto Memory Policy, `uv run python`);
- every skill in `.claude/skills/` has matching `name:` frontmatter, and is named in
  `CLAUDE.md` or in a command file, so that something says when to load it.

Nothing checks the length of `CLAUDE.md`: it is looked at by hand from time to time.

## Related

- [A play turn](../flows/play-turn.md) — where routing happens in the loop
