# /create-character: who the player is

An interview, not a rules engine: you suggest values, but the player may choose whatever they want, and fun matters more than balance. Ask in plain text, phone-friendly, with numbered choices where they help.

Load the `gm-skills` skill first: what the attributes mean, and the index of skills. Then what this world plays with (`bash tools/gm-bible.sh show`, "Plays with"): each of those skills brings more of them, and says under "A new character here" what fits.

## Who

**Who are they in this world?** Ask it in the world's own tone. They can be:
- **their own character:** a one-line concept ("a courier who owes the wrong people");
- **a role from this world:** six, from its factions, places and trades, each a few words and a short line ("a ride-house sleeper: rents out her nights to rich riders"), and a last line saying they can name their own. Never a named person: the people are made after the character, and a name here would give them away before play;
- **in a world from a book, someone the book has:** name a few you have found in it. If they have no record yet, create one first (`gm-npc.sh create`, from what the book says), then read it, `bash tools/gm-npc.sh show "<name>"`. It is the base: what they have is your first suggestion, whatever its size, and what you leave out of the JSON is taken from it.

**What trouble are they in when the story starts?** Six that fit the concept and the world as it moves now, a few words each ("owes money", "is in hiding", "someone they love is missing", "was framed", "wants out", "is being blackmailed"), and a last line saying they can name their own. It becomes the main plot, which you make concrete afterwards: the player knows its shape, not its secrets. It belongs in the background (`identity.background`: "…, and owes the Knackers money"). Someone from a book brings theirs from the book.

**Fast or slow,** unless they have said so already:
- **Fast (the default):** you propose one complete character, with the standard kit and the options for traits and upgrades in it, and the player picks and changes what they like.
- **Slow:** entry by entry, with more options at each step, back and forth until the player is happy with it.

Either way show the numbers, since they build the character from them: the die of each attribute, each skill's value, luck, and exactly what each trait does. Keeping numbers hidden is for play.

## The default character

A starting character in numbers. Improvise from it to fit the concept: a pacifist gets other skills than a soldier. Within ±20% of these totals is fine, ±50% too much; don't count exactly.

| | Default |
|---|---|
| Attributes | d12 in all nine (STR, AGI, DFT, VIG, LOG, ITU, NRV, PRS, EMP): 108 in total |
| Skills | a pyramid: one at 4, two at 3, three at 2, four at 1 (20 points) |
| Common skills | at 0 at least, added by the script |
| Luck | 7 |
| Traits | you offer 3, the player picks 1 or 2 |
| Gear | the standard kit first; then you offer 4 upgrades, the player picks 2 |
| Credits | 20 |

## The entries

They are the sections of the sheet. What stays empty can be filled in later (`gm-player.sh set`).

1. **Identity.** The name, and its `aliases`, the shorter names the story will use (`["Mara"]` for Mara Voss): facts, triggers and rolls find the character only by a name they know. Never a family name others share; `[]` if there really is none. Race (mostly flavor, whatever this world has), role (a job: courier, smith, smuggler), background (education, former jobs, where they come from), and an affiliation if they have one (a crew, a house, a gang).
2. **Attributes.** Nine dice, from d12 up and down to fit: a d14 here, a d10 there.
3. **Skills.** The pyramid, from the index, fitting the background. A craft of theirs that no index has (a gravedigger's, a witch's) is made first: `gm-skill.sh add "<name>" <ATTR> "<what it is>"`. The script adds the **common** ones at 0 (everyday fighting, defense, moving, noticing, talking). Whoever truly lacks one (a pacifist who never threw a punch) has it under `"untrained"`. All others are untrained (−3) and stay off the sheet; never write a negative value.
4. **Luck.** 7.
5. **Traits.** Three offered, one or two picked; the others are gone. A trait is part of who they are and stays, barring a major intervention: what they were born with, a disease, an old injury, a bad sense, a stiff joint. It makes them different, with a good and a bad side like a perk but stronger: advantage or disadvantage on an attribute in some situation, ±4, or something they can't do at all or always manage. Not only skills. "Old knee: disadvantage on AGI when running or jumping; +4 Composure when in pain, it has hurt for years".
6. **Gear.** First the **standard kit**, before any choice: what someone like them carries. Flavor items (a lighter, a photo, a lucky coin), a simple armor (a padded jacket, 1 box), a simple weapon, and the tools of their trade, always: a smith is never without a hammer, a soldier never without a weapon. Then **four upgrades, two picked.** An upgrade takes the place of a piece of the kit (a better armor, a stronger tool, a weapon with better numbers or an extra effect) or comes beside it (a second weapon for another range or skill). Say which it is with each. **Only the picks change the kit,** and nothing of the others moves into it. The final sheet names the two first, and what each replaced.
   - **Armor** goes under `body`: which zones, and how many boxes, usually 1, the outermost layer first.
   - **An item** has a short name, one to four words, and a note with everything else: what it does, a bonus, its state, where it came from. `"Provenance rig: +2 Netrunning when forging a record; battered, won at cards"`, or an object with `name`, `note` and `concealed`. **A weapon** has two numbers besides, `bonus` (it counts like skill) and `damage` (once it has hit): an ordinary knife or club `"damage": 5`, a good blade 8 (more in `gm-combat` → Weapons).
   - **gear** is worn or within reach, and others see it unless it is `"concealed": true`; **inventory** is packed away: spare weapons, tools, loot.
7. **Possessions.** Credits, a trivial amount; vehicles, a home (`lodging`), stashes if the concept has them.
8. **The world's own rules** that the character holds (`bash tools/gm-rule.sh list`) start at the rule's start. Only if the concept suggests another value, at the top of the JSON: `"rules": {"Bleed": 1}`.
9. **Look.** Three short descriptions: `physique` (sex, age, ethnicity, build, distinguishing features), `style` (outfit, overall aesthetic, scent), `presence` (how they carry themselves and fill a room).
10. **Personality,** optional, a few lines that keep them consistent. `big_five` in OCEAN order, each −3 to +3, 0 the average person ("O1 C-1 E1 A0 N1"; N+ anxious, N− calm under pressure); `demeanor`, `voice` (vocabulary, accent, tics), `mannerisms` (habits), `tells` (what gives them away when they lie), `drive` (what they strive for all their life, whatever they are doing today: power, riches, fame, being close to someone), `values`, `fears`.

Level, XP, perks and wounds start empty; don't ask about them.

## Save

Show a short summary and let the player confirm. Then:

```bash
bash tools/gm-player.sh create <<'EOF'
{"identity": {"name": "Mara Voss", "aliases": ["Mara"], "race": "augmented human", "role": "courier", "background": "grew up in the Rust, ran parcels for the Lanternside clinics, and owes the Knackers money"},
 "look": {"physique": "female, mid 20s, lean and wind-burned, cropped bleached hair, restless grey eyes", "style": "padded jacket, cargo pants, courier bag across the chest; smells of chain oil", "presence": "always half-moving, as if the next delivery were already late"},
 "personality": {"big_five": "O1 C-1 E1 A0 N1", "demeanor": "cheerful, impatient", "voice": "fast, clipped, Rust slang", "tells": "drums her fingers when she lies", "drive": "to owe nobody anything", "values": "loyalty to her crew", "fears": "being cornered"},
 "stats": {"attributes": {"STR": 11, "AGI": 14, "DFT": 12, "VIG": 12, "LOG": 11, "ITU": 13, "NRV": 12, "PRS": 11, "EMP": 12}, "skills": {"Piloting": 4, "Athletics": 3, "Streetwise": 3, "Evasion": 2, "Stealth": 2, "Awareness": 2, "Handguns": 1, "Persuasion": 1, "Tech": 1, "Medicine": 1}, "luck": 7, "traits": {"Iron lungs": "advantage on VIG over any distance; disadvantage on NRV when cornered"}},
 "untrained": ["Brawling"],
 "body": {"armor": [{"name": "Padded jacket", "zones": {"chest": 1, "left_arm": 1, "right_arm": 1}}], "cyberware": [{"name": "Reflex wire", "zone": "chest", "effect": "quick starts"}]},
 "items": {"gear": ["Street clothes", "Burner phone: prepaid, three numbers in it", {"name": "Holdout pistol", "note": "two shots, her uncle's", "damage": 5, "concealed": true}], "inventory": ["Bike tools", "Spare battery: half full"]},
 "possessions": {"credits": 20, "vehicles": ["a patched cargo bike"], "lodging": ["a bunk above the clinic"]}}
EOF
```

- **Someone from the book, or a companion who takes over:** `--canon "<NPC>"`. Their sheet is the base, what you give overrides it, and what they knew the player's character knows now.
- **After a death:** `--replace` (`gm-death`).

What you leave out gets its default, and the output says so. Then tell the player in plain text that the character is ready, and go on with the world around them: in a new world `/new-game` → E, in a world from a book `/import` → 6.
