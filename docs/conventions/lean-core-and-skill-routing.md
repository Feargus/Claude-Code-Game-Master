# Lean core, skills on demand

*Not rewritten yet: some details may be out of date (the code decides).*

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

- `tests/test_lean_core.py`: every skill in `.claude/skills/` has matching `name:`
  frontmatter, and is named in `CLAUDE.md` or in a command file, so that something says when
  to load it.
- `tests/test_commands_in_the_instructions.py`: every command written in `CLAUDE.md`, the
  skills, the command files and the agents exists, with its options.

Nothing checks the wording, or the length of `CLAUDE.md`: that is looked at by hand from
time to time.

## Related

- [A play turn](../flows/play-turn.md) — where routing happens in the loop
