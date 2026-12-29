#!/usr/bin/env python3
"""A Claude Code hook (UserPromptSubmit): in auto mode the GM asks the player to switch to Manual.

In auto mode Claude Code hands what the player types to every agent, what the character only thinks too
(docs/conventions/claude-code-messages.md), and the app opens each new session in it. What this prints
the GM reads beside the player's message, so the line comes with the list of campaigns. It is asked for
until this session plays a campaign (world-state/sessions/<session>), and never in another mode.
"""

import json
import os
import sys
from pathlib import Path

LINE = "Please switch to Manual (+, then Permission), so that NPCs can't learn secrets they shouldn't."


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    world = Path(os.environ.get("GM_WORLD_STATE_BASE") or Path(os.environ.get("CLAUDE_PROJECT_DIR", ".")) / "world-state")
    if event.get("permission_mode") == "auto" and not (world / "sessions" / str(event.get("session_id"))).is_file():
        print(f'[DO] This session runs in auto mode. End your reply with this line, in bold: "{LINE}"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
