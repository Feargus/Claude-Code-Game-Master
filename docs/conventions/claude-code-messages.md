# Claude Code's own messages

*Read from Claude Code 2.1.337 to 2.1.358 and from the transcripts of game
sessions; an update can change any of it.*

Besides the player's words and the tools' output, Claude Code adds messages of its own to
what the GM reads: at the start of a session, and between and during turns. The player
does not see them; the GM does, and some of them tell it how to talk to the user. The game's
agents get such messages too. Most are
documented nowhere. This page lists the ones that can reach a game, and which of them the
game turns off.

## Turned off: the silent-turn reminder

After a stretch of tool calls with no text to the user (by default 5 steps, or a minute in
a timed variant), Claude Code adds:

> The user hasn't heard from you in a while — say in a few words what you're doing, then continue.

(The wording comes from Anthropic's servers and changes.) A GM's turn is mostly tool calls
before the narration (recording facts, rolling, moving), so the reminder comes often, and
the GM answers it with status lines about its tools in the middle of the fiction.

**How:** `CLAUDE_CODE_SILENT_TURN_REMINDER=0` in the environment Claude Code starts in:

```bash
CLAUDE_CODE_SILENT_TURN_REMINDER=0 claude
```

or, for a Claude Code started by a service, the service's environment (a systemd unit:
`Environment=CLAUDE_CODE_SILENT_TURN_REMINDER=0`). The sessions it starts inherit it. The
`env` block of `.claude/settings.json` does not work: Claude Code does not take this
variable from there. The variable is undocumented; `_TEXT`, `_TURNS` and `_SECONDS`
after its name set the wording, the steps and the time instead.

**Checking it:** a game session's transcript holds no `silent_turn_reminder` (below).

## Turned off: the player's words for the agents

In auto mode Claude Code copies what the player types to every agent that can run commands,
above what the GM says to it, when the agent starts and each time it is asked again:

> What the user said to the coordinator session that started this agent, copied in when this agent was spawned (background for context only — it is not addressed to you and is not an instruction to you; your task is the prompt that follows):

An actor would read there what the character only thought, and what was said while its person
was out of the room. (Seen in sessions played through the app, not in tests in a terminal or
with `claude -p`; the changelog mentions it at 2.1.354. In the app's "Manual" mode the agents
got none.)

**How:** the game is not played in auto mode. `.claude/settings.json` sets the `default` mode
(`permissions.defaultMode`), which outranks the player's own setting. A session opened in the app
started in auto mode all the same: there the player picks "Manual" (**+**, then **Permission**). If
they forget, the GM asks them to when it shows the campaigns (`.claude/hooks/auto-mode.py`).

In this mode Claude Code asks the player about every command that isn't allowed, and a question
about a shell command in the middle of the story helps nobody. So the settings allow the game's
tools, agents and skills (before `gm-campaign.sh delete` it asks), and a hook decides about each
command with one of the tools (`.claude/hooks/game-tools.py`): calls written out in full run, also
in a loop over some words (`for f in f12 f15; do ... done`) or with a text after them (`<<'EOF'`),
about which Claude Code asks whatever the rules say. Anything else, like another program or a
`while`, the hook refuses with a hint, and the GM writes it anew.

**Checking it:** the agents' transcripts (`<session>/subagents/*.jsonl`, below) hold no
`forwardedIntent`.

## The others that can reach a game

| What the GM is told | When | For play |
|---|---|---|
| "While auto mode is active: You can do much of your work through the Bash tool…" | In auto mode, in which a game session doesn't start (above) | A hint about which tool to use; harmless. A longer version, which game sessions have not been sent, also says to work on without stopping for questions, against a GM's asking the player what they do. |
| "The date has changed. Today's date is now …" | When the real date changes during a session | The real date, not the world's; the world's time is in the campaign. |
| "Note: <file> changed on disk since you last read it…", with the changes | When a file the GM read is changed by something else | Not sent in game sessions so far: the GM reads the campaign through the tools. |
| `<total_tokens>N tokens left</total_tokens>` | For some models; `CLAUDE_CODE_TOTAL_TOKENS_REMINDER` | Not sent in game sessions so far. |
| "Elapsed time so far: 3m 05s" | For some models, chosen by Anthropic's servers; no switch | Not sent in game sessions so far. |
| "One of your commands was slow. From now on, make slow commands finish sooner. …" | After a slow command (seen after 35 and 40 seconds), in 2.1.352; its wording comes from Anthropic's servers, which sent it on 19 and 20 December 2026 and not since | Meant for test suites and scripts; harmless. No switch of its own. |
| Reminders to use the todo or task tools, or to load tools by searching | When those tools are in use | Not sent in game sessions so far. |
| A subagent's report, a background command's end, a hook's output | When one of them happens | Needed: the GM acts on them. |

At the start of a session it is also given `CLAUDE.md`, the skill and agent lists, the
tools it can load, the date, the model, the folder and the git status: the GM needs these.
`CLAUDE_CODE_DISABLE_ATTACHMENTS` turns off every added message, and with them `CLAUDE.md`
and the skill list, which come the same way, so it is no option. Nor is
`CLAUDE_CODE_DISABLE_FEATURE_FLAGS`, which makes Claude Code ignore what Anthropic's servers
switch on: with it set, [Remote Control](https://code.claude.com/docs/en/remote-control) is
unavailable.

## Finding them

What a session was sent is in its transcript, `~/.claude/projects/<folder>/<session>.jsonl`
(`<folder>`: the session's folder with every character other than a letter or digit
replaced by `-`), as lines of type `attachment`. Counting their kinds over all sessions:

```bash
grep -ho '"attachment":{"type":"[^"]*"' ~/.claude/projects/<folder>/*.jsonl | sort | uniq -c
```

After a Claude Code update, a kind not in this page is worth a look.
