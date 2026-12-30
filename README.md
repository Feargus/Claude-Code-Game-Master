# HearsayHarness

**A solo tabletop RPG with Claude Code as the game master, in which secrets stay secret and the world remembers.**

You play one character, in any world you like, by writing what they say and do. Claude runs everything else: the
people, the powers behind them, the weather. Dice decide what works. You need to know no rules.

The name: nobody in this game knows more than they have seen, heard or been told, your character neither, and much of
that is hearsay. The harness holds Claude to it.

> **Work in progress.** It is being playtested and changes often. Expect rough edges, and updates that don't fit a
> campaign which has already begun: finish that one with the version it began with.

## Secrets hold

A language model that plays everybody at once lets everybody know everything. The barkeep hints at what only the
murderer can know, and a secret is out as soon as it is invented.

Here every fact is kept together with who knows it, and **every person with a name is played by an agent of their
own:** a separate Claude that has only what this person has seen, heard or been told.

A scene from a test run, shortened. You are Jonna, a crane mechanic, and have just hidden a relay under the notice
screen of the union hall. Tamsin, the hacker you have hired, sits in a van behind the house. The relay lets her into the
hall's computers, and she hears you over the handset. "Now make your tea, and drink it slow," she has told you, so that
you have a reason to stand there.

> **You:** "What do you see? Look around first, and keep your head down." I stand where I can see the door and
> pretend to read the notice board.
>
> […] "It's a small house. […] Front desk's next door, post tray's behind that with the lid locked. […] Drink your
> tea."
>
> You have no tea. The urn beside you mutters about it. […]
>
> In the hall a chair scrapes. One of the members gets up, buttons a coat to the chin, says goodnight to the table
> and goes out by the street door. The rain comes in for as long as the door is open, and then it's shut out again.
> […]
>
> **You:** "Go for the book, the one with the members. Read whatever has Matti's name on it."
>
> […] "You've not said who came in," says Tamsin. "One word, Jonna. If you can't talk, tap the cup."
>
> There is no cup.

Nobody came in: somebody went out. And there is no cup, because you never made yourself that tea. You know both, and so
does the game master. Tamsin can't. Her agent was told only what carries over a handset, that "a door has opened and shut
once", and drew its own conclusions.

What follows from that:

- **People can lie to you,** and hold back, and find out about you what you didn't mean to tell.
- **Your character can be wrong,** for weeks. The story shows things as they look to them.
- **What nobody saw costs you nothing,** until somebody talks.
- **The game master doesn't know everything either.** What people hide, another agent has thought up; what a faction
  really did, its own agent has decided. The game master sees that there is something, and reads what it is only when you
  look into it.

## The world remembers

A long chat forgets, and what a model doesn't remember, it makes up. Here everything is **written down before it is
told:** who said what and who heard it, wounds, debts, what is in whose pocket, the hour of the day. The next session
begins where the last one stopped, in the middle of a scene if need be.

A small language model on your own computer finds things by what they mean ("have we met a clown before?"). And when
you stop for the day, an agent compares the story with the records, so that what slipped through gets in after all.

## The rest, in brief

- **Try anything.** You write what your character is trying to do, and the others have plans of their own. Where two of
  them collide, a script rolls the dice and does the sums, and the result stands. You read what comes of it, not the
  numbers.
- **It can go wrong.** There are no hit points: a wound is in an arm or in the head, and takes its days to heal. Your
  character can die, and the story goes on with somebody else.
- **The world doesn't wait.** While time passes in the game, factions act, against each other too. People go after
  what they want, deadlines run out, and you hear of it in passing, from a screen in the lift or the radio at the bar.
  Cross the wrong person, and they may turn against you for good.
- **Places are what they are.** The vault or the tower you mean to get into is laid out before you arrive, so no door
  appears because you need one. The same goes for its computers, which are
  [a game of their own](docs/modules/netrunning.md).
- **Any world will do:** from one sentence, from a conversation, or from a book you bring. Skills and gear are there for a
  cyberpunk dystopia (guns, vehicles, machines in the body, netrunning), for a medieval world, and for magic by seven
  elements. And any world can have a rule that no other has: air that runs out, a debt that grows, a rising sea.

## Getting started

You need [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (with a paid plan or an API key), git and Python
3.11 or newer.
Any ordinary computer will do, even a Raspberry Pi 4: it takes about 450 MB on the disk and half a gigabyte of free
memory. It is developed on Linux. macOS should work; Windows is untested, and WSL is the best bet there.

In a terminal:

```bash
git clone https://github.com/Feargus/HearsayHarness.git
cd HearsayHarness
./install.sh        # installs what is missing, with the language model for the memory (217 MB)
claude
```

Then type `/gm`. It lists your campaigns and makes new ones. From one sentence about a world to the first scene takes
about ten minutes: that long, because its people, its factions and their secrets are there before you are. A reply in
play takes about a minute.

**It uses a lot of your plan,** far more than a chat. The game master reads all its papers before it begins and does much
between two replies, and every person in a scene is an agent of its own. How many evenings a plan is good for, only trying
will tell. (Measured: some twenty turns read 14 million tokens, nearly all of them from the cache, and wrote 80,000.) The
more capable the model, the better it keeps to all this.

**If you play in the Claude app** instead of a terminal, one setting matters: switch each new session to "Manual" before
you begin (**+**, then **Permission**). The app opens it in auto mode, in which the agents get to read all you type, your
character's thoughts too. The game master reminds you.

## Playing

Write what your character says, does and wants, in a few words or in fine prose. What they only think you may write
too: nobody in the world gets to read it.

| You type | |
|---|---|
| `(OoC: …)` | A word to the game master beside the story: a question, a correction, a wish ("less blood, please"). |
| `/gm plot` | A new story: say what you're in the mood for, or nothing at all. |
| `/gm character` | Your character sheet, with all its numbers. |
| `/gm end` | Stop for now. Nothing is made up to round it off; the next time goes on right there. |

- **Let time pass,** on a journey, overnight, in a week of lying low: that is when things happen elsewhere.
- **Your story, to read again,** is in `world-state/campaigns/<name>/story.md`: what you typed and what you read, turn
  after turn.
- **Long sessions:** when a conversation gets too long, Claude Code replaces it by a summary. Nothing on record is lost,
  but the game master now knows it only from that summary: type `/gm` and pick your campaign again, and it reads all of
  it afresh. Better still, stop before that, at a quiet moment: `/gm end`, then `/clear` and `/gm`. (`/context` shows how
  full the conversation is.)
- **Back up `world-state/campaigns/` yourself.** Git ignores it.

## Under the hood

[docs/index.md](docs/index.md) explains the parts in plain words: what runs by itself, who knows what, how the world
moves. [docs/levers.md](docs/levers.md) lists what you can change, by a word in play, in the instructions or in the code.

| Folder | Contents |
|---|---|
| `CLAUDE.md` | What the game master always has before it. |
| `.claude/skills/` | The rules, read when needed: `gm-…` for every world, `world-…`, `magic-…` and `system-…` for those that have such things. |
| `.claude/agents/` | Those who know only their side: the people, the factions, the writer of the news. And a few helpers: one gives everybody something to hide, one finds where plots cross, one lays out the vault. |
| `.claude/commands/` | `/gm` and what it leads to: a new world, a new character, a book. |
| `tools/`, `lib/` | The scripts that keep the records, roll the dice and move the world. The game master uses them, you don't have to. |
| `tests/` | Their tests. |

```bash
uv sync --extra dev     # with the tools for development
uv run pytest
```

## Credits and license

Based on [Claude Code Game Master](https://github.com/Sstobo/Claude-Code-Game-Master) by Sean Stobo, and heavily
modified. The idea comes from there: Claude Code as the game master, with scripts that save the state, clocks,
consequences, plots, recall and the import of a book. The rules are new; D&D 5e is gone. Maintained by
[Feargus](https://github.com/Feargus), built with Claude.

Licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), like the original: free to share
and adapt for non-commercial use, with attribution, under the same license. See [LICENSE](LICENSE).
