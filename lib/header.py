#!/usr/bin/env python3
"""The header: one line at the end of every reply in play, below the narration, where
the player reads it while answering. It is printed from the records, never written
by hand (a line written by hand goes stale):

    Bleach Alley · Friday, 26 October 2187 · 04:30 · 28 credits
    Lake Bed · Sunday, 14 June 2189 · 18:40 · Air 4/5 · Spin 4/5 · Seals 3/5 · 20 scrip
    Clinic Nine · Monday, 2 May 2187 · 23:10 · Bleed 2/6 · 11 credits
    The Back Lanes · Tuesday, 15 March 2089 · 16:55 · 3 credits · right arm critical · level-up due

- the place (a location in a site by its own name), the date and the time;
- the values of the campaign's own rules that the player may see: the world's (Air 4/5,
  Curfew: on), then the character's (Bleed 2/6), unless hidden;
- the credits, in the world's word for money;
- the worst wound still healing (bruised, injured, critical), while there is one;
- "level-up due" while growth is due.

The GM runs `gm-session.sh header` after the beat's other commands, so it shows the
time at the end of the narration, and copies its line as the reply's last line.
"""

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

WORDS = {1: "bruised", 2: "injured", 3: "critical"}
LABELS = {"head": "head", "chest": "chest", "groin": "groin", "left_arm": "left arm",
          "right_arm": "right arm", "left_leg": "left leg", "right_leg": "right leg"}


def worst_wound(sheet: dict[str, Any]) -> str:
    """'right arm critical', 'left arm, chest injured', or '' (a destroyed limb, for
    good, is on the sheet, not in the header)."""
    zones = ((sheet.get("body") or {}).get("zones") or {})
    healing = {z: int(p.get("wounds", 0)) for z, p in zones.items()
               if 0 < int(p.get("wounds", 0)) < 4}
    if not healing:
        return ""
    worst = max(healing.values())
    return f"{', '.join(LABELS.get(z, z) for z, n in healing.items() if n == worst)} {WORDS[worst]}"


def known_values(json_ops) -> list[str]:
    """The values of the campaign's own rules that the player may see, one part each ('Air
    4/5', 'Curfew: on', in each kind of rule's own summary): the world's, then the
    character's, unless hidden. Values held by anyone else (Standing, a faction's power)
    never are."""
    import world_rules
    state = world_rules.load_state(json_ops)
    parts = []
    for holder in ("world", "player"):
        for rule in world_rules.own_rules(json_ops):
            kind = world_rules.block(rule)
            if holder not in (rule.get("held_by") or []) or not kind.HOLDS:
                continue
            stored = world_rules.entry(json_ops, rule, holder, state)
            if world_rules.is_known(rule, stored):
                parts.append(kind.summary(rule, stored))
    return [p for p in parts if p]


def line(json_ops) -> str:
    """The header, from the records."""
    import growth
    import sites
    from game_time import current_time
    from time_manager import derive_date
    from world_bible import currency
    overview = json_ops.load_json("campaign-overview.json") or {}
    sheet = json_ops.load_json("character.json") or {}
    here = (overview.get("player_position") or {}).get("current_location")
    parts = [sites.own_name(here) if here else "nowhere yet"]   # the player reads it: no site key
    now = current_time(json_ops)
    if now is not None:
        parts += [derive_date(now), f"{now:%H:%M}"]
    parts += known_values(json_ops)
    money = (sheet.get("possessions") or {}).get("credits")
    if money is not None:
        parts.append(f"{money} {currency(json_ops)}")
    wound = worst_wound(sheet)
    if wound:
        parts.append(wound)
    if sheet and growth.growth_due(sheet):
        parts.append("level-up due")
    return " · ".join(parts)
