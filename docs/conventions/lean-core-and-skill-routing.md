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

**Command files hold what is started on purpose:** a session, a new world, the interview. All
of a file comes into the conversation each time its command is typed (`/gm` and `/gm end` are
the same file), and making a world reads several of them. So each thing stands in one of them
only, the others point to it, and none explains what a script prints or checks. A pointer has its
price too: a reference to a skill makes the GM load all of it.

**The tools say the rest.** `CLAUDE.md` says when to do something and what makes it good. How a
command is written, with all its options, stands in its `--help`; what to do next, in its output
([output](output.md)); what the GM must be reminded of at a certain moment, in a `[DO]` line. Said in
`CLAUDE.md` as well, it only makes the GM miss what stands nowhere else.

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
