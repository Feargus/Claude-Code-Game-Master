"""CLAUDE.md holds what the GM always needs, the skills what it needs at one moment, and each
skill is named where the GM learns when to load it."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALL_SKILLS = sorted(p.name for p in (ROOT / ".claude" / "skills").iterdir())


def _claude_md():
    return (ROOT / "CLAUDE.md").read_text(encoding="utf-8")


def test_every_skill_is_routed_to():
    """By CLAUDE.md, or by a command file for one that only a command needs (gm-rules)."""
    text = _claude_md() + "".join(
        p.read_text(encoding="utf-8") for p in sorted((ROOT / ".claude" / "commands").glob("*.md")))
    for skill in ALL_SKILLS:
        assert f"`{skill}`" in text, f"nothing says when to load {skill}"


def test_all_skills_exist_with_frontmatter():
    for name in ALL_SKILLS:
        p = ROOT / ".claude" / "skills" / name / "SKILL.md"
        assert p.exists(), f"missing skill {name}"
        assert f"name: {name}" in p.read_text(encoding="utf-8")
