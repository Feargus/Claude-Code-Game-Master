#!/usr/bin/env python3
"""A Claude Code hook (UserPromptSubmit, Stop): the story is written along while it is told.

Each campaign's `story.md` has, turn after turn, what the player typed (after >) and what they read
then, under the day it was played. The player can read it like a book, and the agent `scribe` compares
it with the records (lib/scribe.py). What the player types waits in world-state/sessions/<session>.typed
until the GM has answered.

Left out: whatever is typed before a story has begun (the menu, the making of a world), the game's own
commands with their answers (/gm end, /gm inventory), and what the player never typed: Claude Code hands an
agent's report to the GM as if it were a prompt, and what people hide or lie about stands in it. A turn that
was interrupted has no answer, so what was typed for it stands with the next one.

Reads the hook's JSON on standard input; set in `.claude/settings.json`. It prints nothing, since Claude
Code would hand that to the GM, and if it can't write, the game goes on without it.
"""

import contextlib
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

NOT_TYPED = re.compile(r"\s*(<[a-z][a-z-]*[\s>]|\[SYSTEM NOTIFICATION)")     # <agent-message from="...">, <task-notification>


def in_play(world: Path, session: str) -> tuple[Path, str] | None:
    """The story of the campaign this session plays, once it has begun, and the campaign's name."""
    chosen = world / "sessions" / session
    if not chosen.is_file():
        return None
    folder = world / "campaigns" / chosen.read_text(encoding="utf-8").strip()
    overview = json.loads((folder / "campaign-overview.json").read_text(encoding="utf-8"))
    return (folder / "story.md", overview.get("campaign_name") or folder.name) if overview.get("opened") else None


def typed_words(waiting: Path) -> list[str]:
    """What the player has typed since the last answer; it waits no longer."""
    if not waiting.is_file():
        return []
    try:
        return [text for line in waiting.read_text(encoding="utf-8").splitlines() if (text := json.loads(line).strip())]
    finally:
        waiting.unlink()


def write(story: Path, name: str, words: list[str], said: str) -> None:
    before = story.read_text(encoding="utf-8") if story.is_file() else ""
    today = f"## {date.today().day} {date.today():%B %Y}"
    days = re.findall(r"(?m)^## \d+ \w+ \d{4}$", before)
    new = [*([] if before else [f"# {name}"]), *([] if days and days[-1] == today else [today]),
           *("\n".join(f"> {line}" for line in text.splitlines()) for text in words), said]
    with story.open("a", encoding="utf-8") as file:
        file.write(("\n" if before else "") + "\n\n".join(new) + "\n")


def write_along(event: dict) -> None:
    session = str(event.get("session_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", session):
        return
    world = Path(os.environ.get("GM_WORLD_STATE_BASE") or Path(os.environ["CLAUDE_PROJECT_DIR"]) / "world-state")
    playing, waiting = in_play(world, session), world / "sessions" / f"{session}.typed"
    if playing is None:
        return
    if event.get("hook_event_name") == "UserPromptSubmit":
        if not NOT_TYPED.match(typed := event.get("prompt") or ""):
            with waiting.open("a", encoding="utf-8") as file:
                file.write(json.dumps(typed) + "\n")
        return
    words, said = typed_words(waiting), (event.get("last_assistant_message") or "").strip()
    if said and not (words and words[-1].startswith("/")):
        write(*playing, [text for text in words if not text.startswith("/")], said)


def main() -> int:
    with contextlib.suppress(OSError, ValueError, KeyError):
        write_along(json.load(sys.stdin))
    return 0


if __name__ == "__main__":
    sys.exit(main())
