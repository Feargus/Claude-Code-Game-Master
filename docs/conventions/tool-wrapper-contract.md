# The tool wrapper contract

Three layers: **`tools/gm-<tool>.sh` → `lib/<module>.py` → the campaign's JSON files** in
`world-state/campaigns/<name>/`. The GM runs `bash tools/gm-<tool>.sh <command> …`; the
module reads the words, does the work and prints what happened.

**The GM knows the tools only from outside:** their output, their help and its own
instructions (`CLAUDE.md`, the skills, the command files). It never reads `lib/`, `tools/`
or the campaign's JSON files, and nothing it reads sends it there. A format the GM has to
write (an opening, a rule's definition) is given in full in the command's help or in its
instructions, never as "the fields: `lib/opening.py`". When something the GM needs is
missing there, the fix is to add it there, not to let the GM read the code.

## A wrapper only passes the words on

Every wrapper is the same two lines: it loads `common.sh`, then calls
`run_tool <module>.py "$@"`. `common.sh` does three things:

- It goes to the project's folder, wherever the command was typed: the managers look for
  `world-state/` in the working directory.
- It keeps the place where the command was typed in `CALLER_PWD`, for a path given
  relative to it (`gm-extract.sh prepare <file>`, the only one). Such a path is looked for
  there first, then in the project's folder, which is how a tool prints one.
- It finds Python: `uv run python` where there is `uv`, else `python3` or `python`.

## The module defines its words

Each module has a `build_parser()`: the tool's commands, and every word and option with its
explanation, beside the code that reads them (`Parser`, `lib/cli_output.py`). A tool whose
commands live in several modules collects them: `gm-session.sh move` is defined in
`travel.py`, the opening in `opening.py`, the world tick in `world_tick.py`. From that one
definition come:

- **The help.** `gm-x.sh --help`, or the tool alone, lists its commands, each with its usage
  and a line; `gm-x.sh <command> --help` explains every word, and gives the form of any JSON
  it takes. Help needs no campaign.
- **The mistakes.** One `[ERROR]` line naming the tool as the GM calls it, with the usual
  cause or the usage of the command that was called; exit code 1.
- **The active campaign.** A command needs one unless it is defined with
  `needs_campaign=False`. Without one it stops, and says how to get one
  (`require_campaign`). The words are read first, so a typo is reported as a typo.
- **The commands' turns.** One command at a time works on a campaign, since each reads the
  files, changes them and writes them back (`lib/command_lock.py`). A command that changes
  no records and may run for minutes is defined with `takes_turns=False`.

`tests/test_help.py` checks that every wrapper only passes its words on, that every command
has its line and every word its explanation. `tests/test_commands_in_the_instructions.py`
checks that every command written in `CLAUDE.md`, the skills, the command files and the
agents exists, with its options.

## Which world-state, which campaign

- `world-state/` in the project's folder, unless `GM_WORLD_STATE_BASE` names another: the
  tests point it at a temporary one instead of the player's campaigns. A manager made
  without a folder of its own reads it (`resolve_world_state_base`,
  `lib/campaign_manager.py`); one that bypasses that works on the player's campaigns
  whatever the variable says.
- The active campaign is the one this Claude Code session switched to
  (`world-state/sessions/<id>`), else the last one any session did
  (`world-state/active-campaign.txt`): `CampaignManager.get_active`.

## Output is text, for the GM

What a command prints, and how, is in [output.md](output.md). There is no machine format:
the tests call the managers' functions, or read the campaign files a command wrote. JSON is
only ever input (`cli_output.json_input`: the opening, a beat, a character).

## Input is checked by the managers

The parser checks the form of the words; what they mean (a known place, a skill that
exists, an attitude in adjectives) is checked by the manager before it writes, so that a
JSON input and another module's call are held to the same.

## Related

- [A play turn](../flows/play-turn.md) — where these calls sit in the loop
- [Persist before narrate](persist-before-narrate.md) — when to call them
- [Output](output.md) — what the commands print
