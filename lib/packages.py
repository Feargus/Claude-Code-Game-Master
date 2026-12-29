"""What a world plays with beside the rules that are the same for all: its packages. Each is a skill of
the GM's (.claude/skills/), and holds content only:

    world-<name>     what there is: people and enemies, gear, words, the skills only such a world has.
                     One at most
    system-<name>    something one can do that needs skills or numbers of its own (firearms, vehicles,
                     netrunning). As many as one likes

The world bible lists them (`packages`), the brief has the GM load them as a session starts, and the
scripts read from them which skills there are ("## Index" in the package's SKILL.md: skills.py) and which
example enemies (its mobs.json: stat_block.py). A bible that says nothing of them is a cyberpunk world's.
"""

from pathlib import Path
from typing import Any

SKILLS = Path(__file__).parent.parent / ".claude" / "skills"
KINDS = ("world-", "system-")
CYBERPUNK = ("world-dystopia", "system-machines", "system-firearms", "system-vehicles", "system-chrome", "system-netrunning")
BIBLE = "world-bible.json"


def there_are() -> list[str]:
    """Every package there is, the worlds first."""
    return sorted((p.name for p in SKILLS.iterdir() if p.name.startswith(KINDS)), key=lambda name: (name.startswith("system-"), name))


def of(campaign_dir) -> list[str]:
    """The packages a campaign plays with; without a campaign, all there are."""
    if campaign_dir is None:
        return there_are()
    from json_ops import JsonOperations
    bible = JsonOperations(str(campaign_dir)).load_json(BIBLE) or {}
    listed = bible.get("packages") if isinstance(bible, dict) else None
    return list(CYBERPUNK if listed is None else listed)


def text(name: str) -> str:
    return (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")


def problems(listed: Any) -> list[str]:
    """What is wrong with a bible's `packages`."""
    if not isinstance(listed, list) or not all(isinstance(name, str) for name in listed):
        return ['packages is a list of names: ["world-dystopia", "system-firearms"]; [] for none']
    if unknown := [name for name in listed if name not in there_are()]:
        return [f"there is no package '{unknown[0]}' (there are: {', '.join(there_are())})"]
    if len(worlds := [name for name in listed if name.startswith("world-")]) > 1:
        return [f"packages has one world at most, not {' and '.join(worlds)}"]
    return []


def do_line(campaign_dir) -> list[str]:
    """What the GM loads as a session starts."""
    names = of(campaign_dir)
    return [f"[DO] Load what this world plays with, if you haven't in this session, and keep to it: the skills "
            f"{', '.join(names)}"] if names else []
