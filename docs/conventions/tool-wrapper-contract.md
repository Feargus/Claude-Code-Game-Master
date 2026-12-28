# The tool wrapper contract

Three layers: **`tools/gm-<tool>.sh` → `lib/<module>.py` → the campaign's JSON files** in
`world-state/campaigns/<name>/`. The GM runs `bash tools/gm-<tool>.sh <command> …`; the
module reads the words, does the work and prints what happened.

**The GM knows the tools only from outside:** their output, their help and its own
instructions (`CLAUDE.md`, the skills, the command files). It never reads `lib/`, `tools/`
or the campaign's JSON files, and nothing it reads sends it there. A format the GM has to
write (a character, a rule's definition) is given in full in the command's help or in its
instructions, never as "the fields: `lib/sheet.py`". When something the GM needs is
missing there, the fix is to add it there, not to let the GM read the code.

## A wrapper only passes the words on

Every wrapper is the same two lines: it loads `common.sh`, then calls
`run_tool <module> "$@"`, which starts the tool that the module defines (`lib/tool.py`).
`common.sh` does three things:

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
`travel.py`, `begin` in `begin.py`.

**Each command is a function of its own,** named where the command is defined:

```python
parser = Parser("gm-npc.sh", "NPCs: ...", manager=NPCManager)
p = sub.add_parser("kill", run=_cmd_kill, help="they die: ...")

def _cmd_kill(manager, args) -> None: ...
```

It gets what the tool's commands work with, made by `manager` (a manager, or
`active_files` for the campaign's files), and the words; it does the work and prints what
came of it. What can't be done raises an error, and `Parser.run` prints it: no command
catches errors to print them, and no manager returns "failed" ([Output](output.md), "Errors").

From that one definition come:

- **The help.** `gm-x.sh --help`, or the tool alone, lists its commands, each with its usage
  and a line; `gm-x.sh <command> --help` explains every word, and gives the form of any JSON
  it takes. Help needs no campaign.
- **The mistakes.** One `[ERROR]` line naming the tool as the GM calls it, with the usual
  cause or the usage of the command that was called; exit code 1.
- **What can't be done.** The message of the error that was raised, as one `[ERROR]` line;
  exit code 1.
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

## How a command takes its words

The GM learns a few commands from its instructions and guesses the others from them. So what
is the same is asked for in the same way by every command:

- **The command, then whom or what it is about, then the rest:** `gm-npc.sh item "<npc>" add …`,
  `gm-location.sh item "<place>" add …`, `gm-faction.sh job "<faction>" offer`.
- **A person, a place or a faction goes by any name it has:** its own (in any case, without a
  title), an alias, or its id; a location in a site also by its own name alone; the character by
  `player` or their name; `here` is the place they are at. A site stands for all of its
  locations, except where only the site can have it (a faction's presence). `lib/world_ids.py` finds
  them for every command, and no module looks a name up by itself. Plots and clocks are found by
  `resolve_plots` and `find_clock`.
- **A name that isn't on record is refused,** with those that are close. It is never answered with
  "nothing found": that would be wrong.
- **An option that may be given again takes several values at once too:** `--holders player
  npc:Tod` (`action="append"`; `Parser` does the rest).
- **`list` has every record in a line, `show` one or several in full.** A tool with one thing to
  show (a body, a scene, a fight, the time) has only `show`. A command that adds to a list takes
  something off it with `--remove <what>...`.
- **A short name** (a plot's, a clock's, a rule's, a term's, an item's) is one to four words, at most
  40 characters (`short_name`, `lib/validators.py`).
- **An option means one thing.** Those that several commands have:

| Option | Means |
|---|---|
| `--about <who or what>...` | whom or what a fact concerns |
| `--add <what>...` | what is added to what is there |
| `--alias <name>...` | a shorter name |
| `--also <holder>...` | who knows it besides |
| `--another` | it really is another one, though the name is close |
| `--at <place>` | where something happens or happened |
| `--because <fact id>` | the recorded fact that is the reason |
| `--bonus <N>` | of a weapon: counts like skill |
| `--cause <text>` | how somebody died |
| `--concealed` | hidden, at the place or on the person |
| `--damage <N>` | of a weapon: counts for the wounds, once it has hit |
| `--due <time>` | the point in time when it is due |
| `--due-in <duration>` | how long from now it is due |
| `--faction <faction>...` | the side somebody is on |
| `--from <npc>` | who told it |
| `--full` | all of it, not an excerpt |
| `--holders <holder>...` | who knows it |
| `--like <text>` | the closest in meaning |
| `--limit <N>` | how many at most |
| `--location <place>...` | where somebody is usually found |
| `--note <text>` | more about it, in a line |
| `--nowhere` | in no place |
| `--of <whose>` | whose it is, if not the character's or if that isn't clear |
| `--plot <plot>...` | a plot it belongs to |
| `--reason <text>` | why, or what happened, in words |
| `--remove <what>...` | what is taken off the list |
| `--secret` | nobody knows it, or only its members do |
| `--tell <fact id>...` | a recorded fact that somebody learns when it comes to that |
| `--through <name>...` | what doesn't stop it |
| `--to <holder>...` | who learns it |
| `--truth <partial\|wrong>` | a version of a fact that isn't the whole of it, or isn't so |
| `--version-of <fact id>` | the fact that holds the truth |
| `--weapon <weapon>` | a weapon: its name alone if it is on record, or with its bonus and its damage |
| `--when <time>` | when it happened |
| `--where <text>` | where exactly, in words |
| `--with <what>...` | what is used, or applies |

The fields of a sheet, a stat block and a faction are options by their own names (`--drive`,
`--attr`, `--impulses`). In the JSON that the GM and the agents write, the same things have the
same names: `holders` and `also`, `at`, `about`, `truth`, `version_of`, `plot`, `due` for a time and
`due_in` for a duration.

`tests/test_help.py` checks the commands against this table.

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
only ever input (`cli_output.json_input`: a character, a beat, a faction's plan).

## Input is checked by the managers

The parser checks the form of the words; what they mean (a known place, a skill that
exists, an attitude in adjectives) is checked by the manager before it writes, so that a
JSON input and another module's call are held to the same.

## Related

- [A play turn](../flows/play-turn.md) — where these calls sit in the loop
- [What stands where](what-stands-where.md) — where a command is explained to the GM
- [Output](output.md) — what the commands print
