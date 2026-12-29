# The character

The character is one sheet, `character.json`, in the format every sheet has
([the campaign's files](../schema-reference.md)). `gm-player.sh` changes it, and takes no name: a
campaign has one player character.

## Creation

An interview (`/create-character`) ends in `gm-player.sh create` (`lib/new_character.py`). It fills
in what was left out: d12 for an attribute, 0 for the everyday skills, 7 luck, 20 credits. It checks
only what the scripts rely on: attribute names, die sizes, body zones, short names for people and
things. Balance is not checked.

## Harm

There are no hit points. The body has seven zones with four wounds each, under armor and
cyberware (`gm-body.sh`, `lib/body.py`). Armor can be handed over, left somewhere and carried like any
other thing (`gm-item.sh give`), and keeps the damage it has. The fourth wound in the head, chest or groin kills. Wounds
and spent luck come back as time passes, faster at rest and with care (`lib/body_time.py`). Companions,
and anyone else hurt on the character's side, have the same body ([what an NPC
carries](npc-model.md#the-sheet-who-they-are-and-how-to-play-them)).

**A thing can have a body too:** a car, a ship, a walking machine, a house under fire (`gm-body.sh build`,
`lib/frames.py`). It is built of zones, each with its boxes and the zones it needs: without the hull there is no
engine, and without the engine no searchlight, while a hold that is blown open takes nothing along. For any
number of boxes the same holds as for a person's four: from half of them on it is a disadvantage, with one left it
hardly works, with none it is gone. A person is one case of this, in whom everything needs the head, the chest
and the groin. Things are repaired; they don't heal.

## What they are for a while

Drunk, exhausted, poisoned, held, cursed, blessed: such a **condition** goes on record as soon as it will last
longer than the moment (`gm-condition.sh`, `lib/conditions.py`). From then on it works by itself. Every roll it
touches counts it, as an advantage or a disadvantage. It ends when its time is over, after one roll, or when
something has happened that the GM sees to. Anybody can have one: the character, the people around them, an
enemy in a fight. Whoever plays them knows how they feel, and a [rule of the world](world-rules.md#results-that-act)
can give one and take it away.

The ready-made ones are a table in the GM's instructions (`.claude/skills/gm-conditions/SKILL.md`). You can change
it or add to it: the scripts read it from there.

## Growth: XP, levels, skills that learn

One system for every campaign (`lib/growth.py`); the GM's side is the `gm-growth` skill. Skills
learn from close contests in the dice script. A skill point gained pays 10 × its value in XP, a
defeated enemy wounds² × 10 (in `gm-combat.sh end`), an achievement 20, 50 or 100 % of the current
level (`gm-player.sh award --size`). Level N needs 100 × N² XP. XP only makes growth due (a `[DO]`
line after the award, and in the brief); `gm-player.sh grow` applies one level at a quiet moment:
one attribute, two skills, one perk. Every award goes into the campaign's `xp.log`.

## Death

`gm-player.sh kill` marks the sheet as dead, records the death as a fact and fires what waited for
it. Nothing is deleted, and there is no way back: the story passes to someone else, and the dead
character stays in the world as an NPC who can be mourned, looted and avenged. See
[the first question, and what follows a death](../flows/onboarding-and-death.md).

## Related

- [What an NPC carries](npc-model.md)
- [The world's own rules](world-rules.md): values the character may hold, such as Bleed
