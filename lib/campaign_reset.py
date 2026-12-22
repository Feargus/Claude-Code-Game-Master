#!/usr/bin/env python3
"""A fresh start for the active campaign (gm-reset.sh): its story is cleared; the book, the
world bible and the rules stay, with every file not named here."""

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from campaign_manager import CampaignManager

# Emptied: the files every campaign has (CampaignManager.init_campaign_files). Deleted: those a
# command makes when it first needs them.
EMPTIED = ("npcs.json", "locations.json", "facts.json", "consequences.json", "campaign-overview.json")
DELETED = ("character.json", "removed-facts.json", "recall-check.log", "plots.json", "campaign-memory.json",
           "embeddings.npz", "embeddings.log", "embeddings.lock", "combat_state.json", "threat-clocks.json",
           "world-tick-log.json", "loremaster-cache.json", "rule-state.json", "rules.log", "fallen")
KEPT = "the book (source/, metadata.json, chunks/, vectors/), world-bible.json, ruleset.json"


class ResetError(RuntimeError):
    """The campaign wasn't reset. The message says why."""


def build_parser():
    from cli_output import Parser
    parser = Parser("gm-reset.sh", "a fresh start for the active campaign: its story is cleared.",
                    notes=f"Cleared: the character, people, places, facts, plots, clocks, consequences, the "
                          f"rules' values and the logs. Kept: {KEPT}.")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("preview", help="what would be cleared; nothing is changed")
    for action, how in (("archive", "copy the campaign to world-state/archive/, then clear its story"),
                        ("hard", "clear its story without a copy, for good")):
        p = sub.add_parser(action, help=how)
        p.add_argument("--yes", action="store_true",
                       help="don't ask first (needed where there is no terminal to ask on)")
    return parser


def preview(folder: Path) -> str:
    def count(name: str) -> int:                  # of a file as it stands, one of an older form too
        try:
            return len(json.loads((folder / name).read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return 0
    there = [f"{name}/" if (folder / name).is_dir() else name
             for name in (*EMPTIED, *DELETED) if (folder / name).exists()]
    return (f"The story of {folder.name}: {count('npcs.json')} NPCs, {count('locations.json')} locations, "
            f"{count('facts.json')} facts, {count('plots.json')} plots\n"
            f"  Would be cleared: {', '.join(there) or 'nothing'}\n"
            f"  Stays: {KEPT}")


def archive(folder: Path, base: Path) -> Path:
    """Copy the campaign, without vectors/ (tens of megabytes, made again from the book).
    Raises ResetError unless all of it was copied: the copy is what makes a reset safe."""
    target = base / "archive" / f"{folder.name}-{datetime.now():%Y%m%d-%H%M%S}"
    if not any(p.name != "vectors" for p in folder.iterdir()):
        raise ResetError(f"There is nothing in {folder} to archive. World unchanged.")
    try:
        shutil.copytree(folder, target, ignore=lambda where, names: (
            {"vectors"} & set(names) if Path(where) == folder else set()))
    except (OSError, shutil.Error) as error:
        raise ResetError(f"The archive failed ({error}). World unchanged.") from error
    return target


def clear(manager: CampaignManager, folder: Path) -> None:
    overview = folder / "campaign-overview.json"
    name = json.loads(overview.read_text(encoding="utf-8")).get("campaign_name") if overview.exists() else ""
    manager.init_campaign_files(folder, name or folder.name)
    for gone in (folder / name for name in DELETED):
        if gone.is_dir():
            shutil.rmtree(gone)
        else:
            gone.unlink(missing_ok=True)


def _agreed(yes: bool, question: str, answer: str) -> bool:
    if yes:
        return True
    if not sys.stdin.isatty():
        raise ResetError("No terminal to confirm on: add --yes. World unchanged.")
    return input(question).strip() == answer


def main() -> int:
    from cli_output import emit_error
    args = build_parser().parse_args()
    manager = CampaignManager()
    folder = manager.get_active_campaign_dir()
    if args.action == "preview":
        print(preview(folder))
        return 0
    try:
        keep = args.action == "archive"
        if not args.yes:
            print(preview(folder))
        if not _agreed(args.yes, f"Clear it, after copying it to {manager.world_state_dir / 'archive'}? (y/N) "
                       if keep else "Clear it for good, without a copy? Type DELETE: ", "y" if keep else "DELETE"):
            print("Nothing was changed.")
            return 0
        copy = archive(folder, manager.world_state_dir) if keep else None
        clear(manager, folder)
    except ResetError as error:
        return emit_error(error)
    print(f"[SUCCESS] The story of {folder.name} is cleared")
    if copy:
        print(f"  The campaign as it was, without vectors/: {copy}\n"
              f"  To bring it back: cp -R \"{copy}/.\" \"{folder}/\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
