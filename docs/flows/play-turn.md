# One turn of play

Every turn goes through four steps, always in this order: what everybody intends, what comes of it,
what is written down, and only then the story.

1. **Intentions.** You say what your character says, does and wants. Every person with a name who has
   a reason to act now is asked the same, through [an actor of their own](../modules/npc-model.md#their-own-view);
   the GM plays everyone else. An intention is never a fact: it may come to nothing.
2. **Result.** What nothing stands against happens. Where two intentions collide, the dice decide. A
   script rolls, keeps the dice to itself, and tells the GM only how well it went. What both sides
   said stays said, and whoever wins has the last word. A struggle that is a scene of its own
   [takes several rolls](#a-struggle-over-several-turns).
3. **Record.** Every change is written down before it is told: a wound, money, who knows what now, a
   place that isn't as it was.
4. **Scene.** One scene out of all this, up to the next moment at which you could act. There is no
   menu of options and no question at the end.

A place or a person that isn't on record yet is made at this moment, not ahead of it
([only what play reaches](new-campaign.md#only-what-play-reaches)).

## A struggle over several turns

A chase, a break-in while somebody traces you, an argument before a whole council: one roll would be over
too soon. So here every turn is one roll, and what they are worth adds up (`lib/roll_counters.py`). As soon as
one side is 10 ahead, it has won, but never with the first roll. What that means for either side is settled
before it.

- **You see how it stands** only in the story: the steps behind you, the faces of the council. In every turn
  you may try something else, and so may whoever is against you.
- **How long it takes:** two turns at least, mostly three, seldom more than six. Luck counts for less than in one roll:
  who is a little better wins three times out of four instead of two out of three.
- **It can be longer or shorter:** the GM can ask for more than 10 with the first roll, for a trial or a siege.
- **Against a mere thing nothing need be lost** (a hole drilled into a vault): what is done stays done, and a roll
  that fails only brings nothing forward. There the question is not whether, but how long, and what presses is
  the patrol that comes back, or the air that runs out.

## What happens by itself on the way

| When | What |
|---|---|
| The party goes somewhere (`gm-session.sh move`) | The time of the trip passes. What waits at a place on the way happens there, and may stop the trip. Those left behind are asked what they want now, and the card of the new place is printed. |
| Time passes (`gm-time.sh advance`) | Clocks, rules, wounds, factions and the news move, moment by moment. Time stops at the first thing to play now. |
| Somebody joins the scene (`gm-scene.sh enter`) | Their card is printed, and what waited for them happens. |
| A fact is recorded (`gm-note.sh`) | It is linked to the people and places it names. Recall compares it with the plots, with what waits, and with earlier facts. |

So going somewhere is never only that: something may be waiting. How all this works is in [the living
world](../modules/living-world.md).

## Nothing gets lost

**Written down first, told afterwards.** What isn't on record hasn't happened, as far as the next
session is concerned: Claude's memory ends with the conversation, or shrinks to a summary when it gets
too long. No script can force the GM to write something down. Its instructions do, and two things
catch what was missed:

- **The story file.** What you typed and what you read is written along, turn after turn, in the
  campaign's `story.md` (`.claude/hooks/story.py`), under the day you played it. The game's own commands
  and their answers are left out.
- **The scribe.** When a session ends, this agent compares the new part of the story with the records
  (`gm-session.sh story`, `lib/scribe.py`). It looks above all for what is still on record though it isn't so
  any more: a place described as it was before it changed, a thing that somebody else has now. It
  answers with a list, each entry with the command that puts it right, and the GM runs those that are
  right. Plots, clocks and what waits it leaves alone: the GM goes through those with every turn of the
  story.

## The beginning and the end of a session

- **`/gm`** lists the campaigns, or starts [a new one](new-campaign.md). When you have picked one, the GM
  reads [the brief](../modules/scene-context.md) and opens the scene where you left it.
- **`/gm end`** writes down where each plot stands, what hangs in the air, and what the people want next.
  Then the agents whose turn it is are asked, all at once: for the secrets of new people, for places
  where the plots cross, and the scribe. It invents nothing: the next session begins exactly where this
  one stops.
