"""The skill list: the canon skills of gm-skills and of a world's packages, and a campaign's improvised
ones.

Every roll names a skill, and so do the sheets. This module is the one place
that knows which skills exist, so a name that isn't one is refused where it is
typed: "Lockpicking" (the skill is Larceny) would otherwise roll as an untrained
skill, and then be taught to the character.

    canon        the index table at the end of .claude/skills/gm-skills/SKILL.md, the skills of
                 every world: name, category, anchor, whether it is common, a line on what it is;
                 and the same table of each package the world plays with (packages.py)
    improvised   the campaign's improvised-skills.md, which `gm-skill.sh add` writes (improvise),
                 in the form the canon skill files use:

                     ## Ratcatching

                     *Anchor: AGI · Status: improvised*

                     Catching small fast things alive.

                 `Status: banned` marks one the player disliked: never used again.

A canon skill can't be redefined by a campaign: the canon entry counts.
"""

import difflib
import re
from pathlib import Path
from typing import Any

import packages
from sheet import ATTRIBUTES

SKILLS_DIR = Path(__file__).parent.parent / ".claude" / "skills" / "gm-skills"
SKILLS_FILE = SKILLS_DIR / "SKILL.md"
IMPROVISED_FILE = "improvised-skills.md"
STATUSES = ("canon", "improvised", "banned")
# Words of five letters or more that say nothing about a skill (suggestions).
COMMON_WORDS = {"about", "after", "against", "always", "another", "before", "between", "every",
                "other", "their", "there", "under", "where", "which", "while", "without",
                "anything", "something"}


class SkillError(ValueError):
    """A skill name that can't be used. The message says how to fix it."""


def _key(name: str) -> str:
    return " ".join(str(name).split()).lower()


def canon(campaign_dir=None) -> dict[str, dict[str, Any]]:
    """The canon skills of a campaign's world, those of every world first, in the order of the
    index: {lowercase name: skill}; without a campaign, those of all packages too. A skill is
    {"name", "category", "anchor", "common", "short", "status"}, and "package" if it has one."""
    out = _indexed(SKILLS_FILE.read_text(encoding="utf-8"))
    for package in packages.of(campaign_dir):
        out |= {key: {**skill, "package": package} for key, skill in _indexed(packages.text(package)).items()}
    return out


def _indexed(text: str) -> dict[str, dict[str, Any]]:
    out = {}
    for line in text.split("## Index", 1)[-1].splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5 or cells[0] in ("", "Skill") or set(cells[0]) <= {"-", " ", ":"}:
            continue
        category = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cells[1])
        out[_key(cells[0])] = {"name": cells[0], "category": category, "anchor": cells[2].upper(),
                               "common": cells[3].lower() == "yes", "short": cells[4],
                               "status": "canon"}
    return out


def improvised(campaign_dir) -> dict[str, dict[str, Any]]:
    """The campaign's own skills: every heading of improvised-skills.md that has
    an anchor or a status under it. Other headings are just headings."""
    path = Path(campaign_dir) / IMPROVISED_FILE if campaign_dir else None
    if path is None or not path.exists():
        return {}
    out, current = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        heading = re.match(r"#{2,4}\s+(.+?)\s*#*\s*$", line)
        if heading:
            current = {"name": " ".join(heading.group(1).split()), "category": "", "anchor": "",
                       "common": False, "short": "", "status": ""}
            continue
        if current is None:
            continue
        anchor = re.search(r"anchor\W+([A-Za-z]{3})\b", line, flags=re.IGNORECASE)
        status = re.search(r"status\W+([A-Za-z]+)", line, flags=re.IGNORECASE)
        anchor = anchor.group(1).upper() if anchor and anchor.group(1).upper() in ATTRIBUTES else ""
        status = status.group(1).lower() if status and status.group(1).lower() in STATUSES else ""
        if anchor or status:
            current["anchor"] = anchor or current["anchor"]
            current["status"] = status or current["status"] or "improvised"
            out[_key(current["name"])] = current
        elif line.strip() and not current["short"] and _key(current["name"]) in out:
            current["short"] = line.strip()
    return out


def table(campaign_dir=None) -> dict[str, dict[str, Any]]:
    """Every skill the campaign has: its improvised ones, then the canon ones,
    which win over an improvised skill of the same name."""
    return {**improvised(campaign_dir), **canon(campaign_dir)}


def _mentions() -> dict[str, str]:
    """{lowercase canon name: everything the skill files say about the skill}: its line
    in the index, and its section in its category file or its package."""
    out = {key: f"{s['name']} {s['category']} {s['short']}" for key, s in canon().items()}
    files = [path.read_text(encoding="utf-8") for path in SKILLS_DIR.glob("*.md") if path != SKILLS_FILE]
    for text in files + [packages.text(name) for name in packages.there_are()]:
        for section in text.split("\n## ")[1:]:
            name, _, body = section.partition("\n")
            if _key(name) in out:
                out[_key(name)] += " " + body
    return out


def _alike(a: str, b: str) -> bool:
    """Two words that start the same: "lockpicking" and "locks", "dodge" and "dodging"."""
    shared = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        shared += 1
    return shared >= 4


def suggestions(name: str, skills: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Up to four skills a wrong name may have meant, the likeliest first: those
    of a category of that name ("Perception"), those spelled nearly the same,
    then those whose text in gm-skills uses words like it, most such words first
    ("Lockpicking": Larceny, for "locks" and "picking a lock"). A hint, not a
    ruling: the GM picks from the index."""
    usable = {k: s for k, s in skills.items() if s["status"] != "banned"}
    wanted = _key(name)
    found = [k for k, s in usable.items() if s["category"].lower() == wanted]
    found += [k for k in difflib.get_close_matches(wanted, list(usable), n=3, cutoff=0.75)
              if k not in found]
    words = [w for w in re.findall(r"[a-z]+", wanted) if len(w) >= 4]
    counted = []
    for key, text in _mentions().items():
        said = {s for s in re.findall(r"[a-z]+", text.lower())
                if len(s) >= 5 and s not in COMMON_WORDS}
        hits = sum(1 for s in said if any(_alike(w, s) or (len(s) >= 6 and s in w) for w in words))
        if hits and key in usable and key not in found:
            counted.append((-hits, key))
    found += [key for _, key in sorted(counted, key=lambda pair: pair[0])]
    return [usable[k] for k in found[:4]]


def find(campaign_dir, name: str) -> dict[str, Any]:
    """The skill `name` means, spelled as its entry spells it. Raises SkillError
    for one that doesn't exist (with the skills it may have meant, and how to
    improvise a new one) or is banned."""
    if _key(name) == "default":
        raise SkillError("'default' is not a skill: on an NPC's or a mob's sheet it is the "
                         "value of the skills the sheet doesn't list.")
    skills = table(campaign_dir)
    skill = skills.get(_key(name))
    if skill is None and (elsewhere := canon().get(_key(name))):
        raise SkillError(f"This world has no {elsewhere['name']}: it comes with {elsewhere['package']}, which it doesn't play "
                         f"with. Take a skill it has (the gm-skills index, and its packages'), or improvise one of its own "
                         f"({IMPROVISED_FILE}).")
    if skill is None:
        shown = " ".join(str(name).split())
        close = suggestions(shown, skills)
        hint = (" Did you mean: " + "; ".join(f"{s['name']} ({s['short'].rstrip('.')})" if s["short"]
                                              else s["name"] for s in close) + "?") if close else ""
        raise SkillError(
            f"No skill '{shown}'.{hint} The skills are in the gm-skills index and those of what this world plays with "
            f"(all: gm-skill.sh list). Only if none fits, make it first: bash tools/gm-skill.sh add \"{shown}\" <ATTR> \"<what it "
            f"is, a line>\"")
    if skill["status"] == "banned":
        raise SkillError(f"'{skill['name']}' is banned in this campaign ({IMPROVISED_FILE}): "
                         f"never use it, or anything like it. Use a canon skill.")
    return skill


def check_anchor(skill: dict[str, Any], attributes: list[str]) -> None:
    """The anchor is always one of the three dice (gm-skills, Building a roll).
    Raises SkillError when it isn't, or when an improvised skill has none."""
    anchor = skill.get("anchor")
    if not anchor:
        raise SkillError(
            f"{skill['name']} has no anchor yet. It needs one in the campaign's {IMPROVISED_FILE}, "
            f"under its heading: *Anchor: <{'|'.join(ATTRIBUTES)}> · Status: improvised*")
    if anchor not in attributes:
        raise SkillError(
            f"{skill['name']} is anchored on {anchor}: one of the three dice must be {anchor} "
            f"(gm-skills, Building a roll). {', '.join(attributes)} is another skill's roll.")


# ---------- skills of the world's own ----------

def improvise(campaign_dir, name: str, anchor: str, what: str, uses=()) -> dict[str, Any]:
    """Write a new skill into the campaign's improvised-skills.md: there from then on, for rolls and
    sheets. `uses`: "<how>: <ATTR>, <ATTR>, <ATTR>". Raises SkillError."""
    from validators import SHORT, short_name
    if not (short := short_name(name)):
        raise SkillError(f"A skill's name is {SHORT} (\"Gravecraft\"); what it is goes into the line. Got '{name}'.")
    if have := table(campaign_dir).get(_key(short)):
        raise SkillError(f"There is {have['name']} already, {have['status']}, anchored on {have['anchor'] or 'nothing yet'}: "
                         f"{have['short']} Nothing was changed.")
    anchor, line = _attribute(anchor), " ".join(what.split())
    if not line:
        raise SkillError("Say in a line what the skill is.")
    entry = [f"## {short}", "", f"*Anchor: {anchor} · Status: improvised*", "", line]
    entry += ["", *(f"- {_use(use, anchor)}" for use in uses)] if uses else []
    path = Path(campaign_dir) / IMPROVISED_FILE
    before = path.read_text(encoding="utf-8") if path.exists() else "# Improvised skills\n"
    path.write_text(before.rstrip("\n") + "\n\n" + "\n".join(entry) + "\n", encoding="utf-8")
    return improvised(campaign_dir)[_key(short)]


def _attribute(text: str) -> str:
    if (found := text.strip().upper()) not in ATTRIBUTES:
        raise SkillError(f"Unknown attribute '{text}'. Use one of: {', '.join(ATTRIBUTES)}.")
    return found


def _use(text: str, anchor: str) -> str:
    """A way of using it with its three dice, the anchor in bold, as the skill files have them."""
    how, _, dice = text.rpartition(":")
    found = [_attribute(a) for a in dice.split(",")]
    if not how.strip() or len(found) != 3 or anchor not in found:
        raise SkillError(f"A use is \"<how>: <ATTR>, <ATTR>, <ATTR>\", with {anchor} among the three; got '{text}'.")
    return f"{' '.join(how.split())}: {', '.join(f'**{a}**' if a == anchor else a for a in found)}".replace(f"**{anchor}**, **{anchor}**", f"**{anchor}**, {anchor}")


def ban(campaign_dir, name: str) -> str:
    """The player disliked an improvised skill: it is never used again. Returns its name."""
    path, skill = Path(campaign_dir) / IMPROVISED_FILE, improvised(campaign_dir).get(_key(name))
    if skill is None:
        raise SkillError(f"No improvised skill '{name}' (there are: "
                         f"{', '.join(s['name'] for s in improvised(campaign_dir).values()) or 'none'}).")
    head, rest = re.split(rf"(?mi)(?<=^## ){re.escape(skill['name'])}[ \t]*$", path.read_text(encoding="utf-8"), maxsplit=1)
    path.write_text(head + skill["name"] + re.sub(r"(?i)(status\W+)improvised", r"\1banned", rest, count=1), encoding="utf-8")
    return skill["name"]


# ---------- the command line ----------

def build_parser():
    from campaign_manager import active_files
    from cli_output import Parser
    parser = Parser("gm-skill.sh", "the skills this world has, and new ones of its own.", manager=active_files,
                    notes="How a skill is rolled: gm-skill-contest.sh, and the gm-skills skill.")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("list", run=_cmd_list, help="every skill this world has, with its anchor, and those made for it")
    p = sub.add_parser("add", run=_cmd_add, help="a new skill, where none of those there are fits", description=(
        "A skill of this world's own, where none of those there are fits: a gravedigger's craft, a witch's. It is there from "
        "then on, for rolls and for sheets."), notes=(
        'gm-skill.sh add "Ratcatching" AGI "Catching small fast things alive." --use "A grab in the dark: AGI, DFT, ITU"'))
    p.add_argument("name", help="one to four words")
    p.add_argument("anchor", metavar="ATTR", help=f"the attribute that makes it this skill: {', '.join(ATTRIBUTES)}")
    p.add_argument("what", help="what it is, in a line")
    p.add_argument("--use", action="append", metavar="how: ATTR, ATTR, ATTR", help="a way of using it, with its three dice")
    p = sub.add_parser("ban", run=_cmd_ban, help="the player disliked an improvised skill: it is never used again")
    p.add_argument("name", help="which")
    return parser


def _cmd_list(ops, _args) -> None:
    for skill in table(ops.world_state_dir).values():
        marks = [skill["anchor"] or "no anchor yet", *(["common"] if skill["common"] else []),
                 *([skill["status"]] if skill["status"] != "canon" else [])]
        print(f"{skill['name']} ({', '.join(marks)}): {skill['short']}")


def _cmd_add(ops, args) -> None:
    skill = improvise(ops.world_state_dir, args.name, args.anchor, args.what, args.use or ())
    print(f"[SUCCESS] {skill['name']} is a skill of this world's now, anchored on {skill['anchor']}. Whoever has learned it: "
          f"gm-npc.sh stats \"<npc>\" --skill \"{skill['name']}=2\"; the character's comes with creation, or by use")


def _cmd_ban(ops, args) -> None:
    print(f"[SUCCESS] {ban(ops.world_state_dir, args.name)} is banned: never use it, or anything like it")
