"""One command at a time per campaign.

Every command reads the campaign's files, changes them and writes them back, so two running at
once would both start from the same old file, and the later write would erase the earlier one
(Claude Code does start independent commands side by side). So a command waits for its turn as
soon as its words are understood (cli_output.Parser), and keeps it until it ends, however it
ends: the turn is a lock on a file it holds open. Commands only wait for each other, as a rule
a fraction of a second; after GM_LOCK_WAIT seconds (30) one gives up, with nothing done.
"""

import fcntl
import os
import sys
import time
from pathlib import Path

_turn = []            # the open lock file: closed, and so given back, when the process ends


def _is_command() -> bool:
    """Whether this process is a tool's, not a test that calls its functions."""
    return Path(sys.argv[0]).resolve().parent == Path(__file__).resolve().parent


def take_turn() -> str:
    """Wait until no other command works on the active campaign, if there is one. Returns ''
    or, after waiting in vain, what is wrong."""
    from campaign_manager import CampaignManager
    manager = CampaignManager()
    campaign = manager.get_active()
    if not campaign or not _is_command():
        return ""
    path = manager.world_state_dir / "locks" / f"{campaign}.lock"
    path.parent.mkdir(exist_ok=True)
    lock = open(path, "w")                                       # noqa: SIM115 (kept open)
    seconds = float(os.environ.get("GM_LOCK_WAIT") or 30)
    end = time.time() + seconds
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _turn.append(lock)
            return ""
        except BlockingIOError:
            if time.time() >= end:
                return (f"Another command has been working on this campaign for more than {seconds:.0f} "
                        f"seconds. Nothing was done: run this one again when that one has finished.")
            time.sleep(0.05)
