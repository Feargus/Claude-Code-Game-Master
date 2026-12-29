# What stands where

Claude reads `CLAUDE.md` in every session, and keeps all of it in mind all the time. Whatever stands there and
isn't needed takes attention away from what is. So each thing stands in one place, as close as possible to
the moment it is needed:

| Where | What belongs there | When the GM reads it |
|---|---|---|
| `CLAUDE.md` | what every turn needs: the four steps, how to tell the story, when to roll, what to write down; and which skill to load when | always |
| a skill (`.claude/skills/`) | what one kind of moment needs: a fight, a level-up, a new plot | when that moment comes |
| a package (`.claude/skills/world-…`, `magic-…`, `system-…`) | what only some worlds have: [content, no rules](../modules/world-bible.md#what-a-world-plays-with) | as a session starts, if this world plays with it |
| a command file (`.claude/commands/`) | what is started on purpose: a session, a new world, the interview | when its command is typed, all of the file |
| an agent (`.claude/agents/`) | everything that this agent has to know; it doesn't read `CLAUDE.md` | never: only the agent reads it |
| a command's `--help` | how the command is written, with all its options | when it looks it up |
| a command's output | what to do next, and what must not be forgotten just now (`[DO]`, `[CHECK]`) | at that very moment |

- **How every reply is written belongs in `CLAUDE.md`.** A skill that is meant for every reply doesn't get loaded
  for every reply.
- **A line in the output, at the right moment, works better than a rule in `CLAUDE.md`** that has to be remembered.
- **Nothing twice.** The other places point to it. But a pointer has its price too: named, a skill gets loaded,
  all of it.
- **The command files don't explain what a script prints or checks.** It says so itself.

Two tests keep this in order: every skill is named somewhere, so that something says when to load it
(`tests/test_lean_core.py`), and every command written in the instructions exists, with its options
(`tests/test_commands_in_the_instructions.py`). How long `CLAUDE.md` is, and how well it reads, is looked at by
hand from time to time.
