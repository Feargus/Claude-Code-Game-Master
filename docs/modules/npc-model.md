# What an NPC carries

An NPC is a sheet in `npcs.json`, in the same format as the character's
([the campaign's files](../schema-reference.md)). It begins as a sketch, a name and one more
word, and is filled in when play needs more.

## The sheet: who they are and how to play them

- **Look and personality:** what others see, the Big Five, a voice, what drives them all their
  life, what they fear and value. A mere sketch says on its card what it still needs before the
  character deals with them.
- **Mannerisms and tells:** a mannerism is a habit that means nothing and shows at any time; a
  tell gives someone away, and shows only when they lie or hide something. Who has which is drawn
  by lot (`drawn` in `lib/sheet.py`), so a habit the player notices can be either.
- **Attributes, skills, wounds:** written before their first roll or fight, on the scale of the
  examples in `gm-skills` (`mobs.json`). A roll with someone who has none is refused, and says so.
- **Items:** in their gear (seen, unless concealed) or packed away.
- **Factions:** their memberships, some of them secret.

## Facts: what they know, feel and hide

None of that is on the sheet. What someone knows is the facts they hold, and those their
factions hold. What they hide is a fact only they hold. How they regard the character is a fact
too, in adjectives, and what they are after now is another: of both the newest one counts. A
person's card, printed when they enter the scene
(`lib/cards.py`), puts together what the GM needs: who they are and how they look, what they know
that the character doesn't, what they believe wrongly, and which of the lies they told or have seen
through.

## Their own view

An NPC with a name is played by an agent of their own, the actor (`.claude/agents/actor.md`), so
that nobody acts on what only the GM knows. All it gets of the records is `gm-npc.sh mind "<name>"`
(`lib/mind.py`): the sheet, the factions they belong to, the world's own words, every fact they
hold, what they feel, and the place as anyone in it sees it. What they believe wrongly stands
there like the rest; a fact about them that they don't know is missing without a sign, and so is
who else is in the scene, since the character may be hiding there. What they see and hear at the
moment the GM tells the actor, who answers with what they say, do and want. A hook
(`.claude/hooks/one-view-only.py`, set in the agent's own file) refuses the actor every other
command. What a faction does is decided the same way
([factions act by themselves](living-world.md#factions-act-by-themselves)).

One actor stays with its person until the scene ends, so it remembers the conversation. Claude Code
continues an agent in the background, and the GM's reply would be over before the answer is there;
`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` in `.claude/settings.json` makes the GM wait. It holds for
every agent and command in this folder.

## What they are after now

When the party leaves people behind, or someone leaves the scene, the output names those who have
been through something, and the GM asks the actor who has just played them what they want now and
what they do about it (`gm-npc.sh aim`, `lib/aims.py`). So their plans come from what they know, not
from the GM's. The step they take is a [clock](living-world.md): it falls due off-screen, and the GM
decides what comes of it as of any other intention; time stops for it only if it names the
character. The next time they appear, their actor reads the aim as their own.

One person may become **the antagonist** (`lib/antagonist.py`): someone the character wronged, or who
can't have their way beside the character, and who works against them from then on. They own an open
plot of the kind `antagonist`, there is never more than one, and `gm-plot.sh add` asks for the
recorded fact they hold it for. They are asked for the next step whenever one has played out, not
only when a scene with them ends. Usually it is their own actor who says that it has come to that.

## Where they are

`places.usual` says where someone is usually found. Whether they are *here* is decided only by the
scene list (`gm-scene.sh enter` and `leave`), and that list decides whose card is shown, who
learns what is said, and which consequences fire. Party members (`gm-npc.sh promote`) are always
where the character is.

## Kinds of enemy

Thugs, guards and drones are interchangeable: a kind of enemy is one sheet without a personality
in `mobs.json` (`gm-mob.sh`), and each of them in a fight has a line of its own (`gm-combat.sh`).

## Related

- [Names and ids](entity-graph.md): how an NPC is found by any of their names
- [What the GM is shown](scene-context.md): the brief and the cards
- [Book search](rag-stack.md): what a book says of someone, at the end of `gm-npc.sh show`
