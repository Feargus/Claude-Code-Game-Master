# Rust & Chrome: a Cyberpunk Game Master for Claude Code

A solo tabletop RPG run by Claude Code, with homebrew rules and a cyberpunk setting.

> **Work in progress.** The rules are a homebrew system that is still being playtested and changes often. Expect rough edges and breaking changes.

## About

The idea: move one step away from fixed rulebooks towards the LLM's judgment, while dice still decide outcomes.

- **Claude judges.** It reads what you describe and turns it into a roll: which skill, which attributes, how hard, what helps or hinders.
- **The dice decide,** rolled by a script that does all the arithmetic and logs every die.
- **Claude narrates** the result. You never see dice, numbers or difficulties, only what happens to your character.

The game keeps its state on disk (character, NPCs, places, threads, clocks, consequences), so a campaign survives across sessions, and the world keeps moving while you're away.

## How it plays

| Area | |
|---|---|
| **Rolls** | Every roll is a skill contest: nine attributes as die sizes (d6 to d20), 31 skills, advantage and disadvantage per attribute, labeled modifiers, automatic luck. One script, `tools/gm-skill-contest.sh`. |
| **Harm** | No HP. Seven body zones with four wounds each; armor and cyberware absorb hits. `tools/gm-body.sh`. |
| **Time** | A real in-game clock. Moves take time, and threat clocks fill as time passes. |
| **Who knows what** | Every fact is kept together with who knows it: your character, an NPC, a faction, the street, everyone. So people can lie, keep secrets and find things out, and your character can be wrong about something. |
| **People** | Everyone with a name is played by a subagent that knows only what that person knows. When you leave them they go on with their lives: what they want next is their own idea, and it happens whether you are there or not. Wrong the wrong one, and they may turn against you for good. An enemy who got away can come back, with a name, a grudge and chrome where you hurt them. |
| **Factions** | Gangs, corps and churches with goals of their own. They act as time passes, against each other too, and come to you with jobs. Each judges you by what it knows of you: what nobody saw costs you nothing until somebody talks. Then doors open or close, and somebody may be waiting on your stairs. |
| **The news** | What the factions do, and what you do in front of strangers, comes back to you in passing: as an advert on your own device, on a screen in the lift, from the radio at the bar. Most of it is noise. |
| **A world's own rules** | Every world can have some: air that runs out, a debt that grows, a rising sea. They are built from a few kinds of parts, and judged by examples you agree on when the world is made. |
| **Runs** | Targets of a job (a vault, a corp tower, a computer system) are laid out before you arrive, so exits can't appear just because you need one. |
| **Characters** | Created in a short interview: the GM proposes everything from a one-line concept, you change what you like. Leveling raises attributes and skills, plus improvised perks. |

## Requirements

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code)
- Python 3.11 or newer and [uv](https://docs.astral.sh/uv/) (the install script sets these up)
- Developed on Linux; macOS should work, Windows is untested.

## Installation

```bash
git clone https://github.com/Feargus/Claude-Code-Game-Master.git
cd Claude-Code-Game-Master
./install.sh
```

### Semantic recall (required)

Facts are found and ranked by what they mean, not only by their words ("the clown" finds
"Pagliacci took off his makeup and wept"), and each new fact is compared at once with the
consequences waiting for one, the plots and the people. It runs locally, without PyTorch:
Google's EmbeddingGemma-300m in its 4-bit form on ONNX Runtime. It is part of the game:
without the model, no campaign can be played.

```bash
uv sync                                # includes numpy, onnxruntime, tokenizers (about 150 MB)
bash tools/gm-recall.sh setup          # the model files: 217 MB, downloaded once and checked
bash tools/gm-recall.sh status         # ready? and how much of the campaign is embedded
```

- **Where things go:** the model into `models/` beside `lib/` (or the folder `GM_MODELS_DIR`
  names); each campaign's vectors into its own `embeddings.npz` (derived data: keep it out
  of git, it is rebuilt when missing).
- **When it works:** a new fact is embedded as it is recorded, about a second with the
  model loaded. After a command describes a place or rewrites a plot, a background job
  embeds the new texts (about 6 s to load the model, under a second per text). One job runs
  at a time.
- **Fast after the first use:** a helper process keeps the model loaded, so a question by
  meaning takes about 1.3 s instead of 7. It starts by itself when a command first needs the
  model and stops after 30 minutes unused; `bash tools/gm-recall.sh stop` ends it at once.
  It listens on a Unix socket in a RAM folder (`/run/user/<uid>`), no network port.
- **What it needs:** about 0.5 GB of RAM while the helper or a job runs. Measured on a Raspberry Pi 4
  (4 GB); `uv` and the model download write their caches to your home folder unless told
  otherwise (`UV_CACHE_DIR`, `GM_MODELS_DIR`), worth pointing at a hard disk on a machine
  that runs from an SD card.

## Usage

Start Claude Code in the repo folder and run `/gm`:

```bash
claude
```

```
/gm
```

`/gm` lets you pick a campaign or start a new one (`/new-game` builds a world from a questionnaire, `/import` turns a book into one), then creates your character and starts playing. Useful commands during play:

| Command | What it does |
|---|---|
| `/gm end` | Stop for now: where everything stands and what the people want next is written down, and the records are compared with the story. Invents nothing. |
| `/gm plot` | A new story: say what you're in the mood for, or nothing at all. |
| `/gm character` | Show your character sheet. |

**The world moves while time passes in the game,** on a journey, overnight, in a week of lying low: factions act, people go after what they want, deadlines run out. There is no command for it: let time pass.

**Your story, to read again:** what you typed and what you read is written along, turn after turn, in `world-state/campaigns/<name>/story.md`. The game's own commands (`/gm …`) and their answers are left out.

**Permission mode:** in the Claude app, set each new session to "Manual" before you type `/gm` (**+**, then **Permission**). In auto mode Claude Code hands what you type to the agents who play the people, so they would read your character's thoughts. You won't be asked about the game's own commands: they are allowed. If you forget, the GM reminds you when it shows the campaigns.

**Long sessions:** when a conversation gets too long, Claude Code summarizes it by itself ("compacts" it). Everything recorded is safe on disk, but of what the GM read at the start (the plots, the secrets, who is in the scene) it now has only the summary. Type `/gm` and pick your campaign again: it reads all of that afresh and goes on where you were. Better still, don't let it come to that. `/context` shows how full the conversation is; when it fills up, stop at a quiet moment with `/gm end`, then start a new conversation with `/clear` and `/gm`.

Campaign data lives in `world-state/campaigns/`, which git ignores: **back it up yourself.**

## How it's organized

| Folder | Contents |
|---|---|
| `CLAUDE.md` | The GM's always-loaded instructions. |
| `.claude/skills/` | The rules, loaded when needed: `gm-skills` (rolls, attributes, skills), `gm-combat` (fights and wounds), `world-…`, `magic-…` and `system-…` (what only some worlds have: guns, vehicles, chrome, magic), `gm-conditions`, `gm-growth`, `gm-death`, `gm-sites`, `gm-factions`, `gm-plots` (a new plot), `gm-rules` (a world's own rules). |
| `.claude/commands/` | The slash commands (`/gm`, `/new-game`, `/create-character`, …). |
| `.claude/agents/` | Helpers the GM starts by itself (the people in a scene, what they hide, what the factions do, plot threads, what got lost in the records, site layouts, book extraction). |
| `tools/` | The shell commands the GM runs; each wraps a Python module in `lib/`. |
| `tests/` | The test suite. |
| `docs/` | How the parts work, what runs by itself and what you can change, in plain words: start with `docs/index.md`. |

## Development

```bash
uv sync --extra dev                  # tests (semantic recall comes with every uv sync)
uv run pytest                     # run the tests
```

## Credits and license

Based on [Claude Code Game Master](https://github.com/Sstobo/Claude-Code-Game-Master) by Sean Stobo, and heavily modified. The idea and the harness come from there: Claude Code as the GM, scripts that save the state, threat clocks, consequences, plots, book import and recall. The rules are new; D&D 5e is gone. Maintained by [Feargus](https://github.com/Feargus), built with Claude.

Licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), like the original: free to share and adapt for non-commercial use, with attribution, under the same license. See [LICENSE](LICENSE).
