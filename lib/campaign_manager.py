"""Campaigns (gm-campaign.sh): each a folder under world-state/campaigns/. One is active, and
the tools work on it."""

import contextlib
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

# The default base dir every manager falls back to when the caller names none.
DEFAULT_WORLD_STATE = "world-state"


def resolve_world_state_base(world_state_dir):
    """Where "the default world-state" points.

    Only the default value is redirectable: GM_WORLD_STATE_BASE moves it (tests
    point the whole system at a tmp tree instead of the player's live campaign).
    A caller that named a directory always gets that directory. Unset, this is
    the literal "world-state" every caller used before.
    """
    if str(world_state_dir) == DEFAULT_WORLD_STATE:
        return os.environ.get("GM_WORLD_STATE_BASE") or DEFAULT_WORLD_STATE
    return world_state_dir


class CampaignManager:
    """Manage multiple campaigns"""

    def __init__(self, world_state_dir: str = DEFAULT_WORLD_STATE):
        self.world_state_dir = Path(resolve_world_state_base(world_state_dir))
        self.campaigns_dir = self.world_state_dir / "campaigns"
        self.active_file = self.world_state_dir / "active-campaign.txt"

        # Ensure directories exist
        self.campaigns_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _slugify(name: str) -> str:
        """Normalize a campaign name to its folder slug (matches create()).

        The ONE slug rule for the whole system: lowercase, every run of
        non-alphanumerics becomes a single dash, edge dashes trimmed. The book
        import (`AgentExtractor._sanitize_name`) routes here too, so a punctuated
        name like "Baldur's Gate: Book 1" lands in exactly one directory.

        NEVER returns an empty string. A name with no ASCII alphanumerics at all
        ("龍の伝説", "!!!") gets a deterministic hash slug instead: an empty slug
        would resolve to the campaigns root, and a caller joining it into a path
        would point rm -rf at every campaign.
        """
        slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
        if slug:
            return slug
        digest = hashlib.sha1(name.encode('utf-8')).hexdigest()[:8]
        return f'campaign-{digest}'

    def _resolve_name(self, name: str) -> str:
        """The folder of a campaign given by its name or its folder; the slug of the name if there is
        none, for a sensible "does not exist".

        A name counts only as that of a DIRECT child of campaigns/. "../rag" and absolute paths are
        folders too, and `delete`, which joins the result back onto campaigns/, would then delete
        outside of it. Matching runs against the folder's listing rather than is_dir(): on a
        case-insensitive filesystem (macOS) is_dir() says yes to "Conan" when only "conan" exists,
        and that wrong spelling then leaks into case-sensitive comparisons. Another case falls
        through to the slug, which is lower case."""
        name = name.rstrip("/")
        folders = [p.name for p in self.campaigns_dir.iterdir() if p.is_dir()] if self.campaigns_dir.is_dir() else []
        direct = name in folders and (self.campaigns_dir / name).resolve().parent == self.campaigns_dir.resolve()
        return name if direct else self._slugify(name)

    def _existing_folder(self, name: str) -> Path:
        """The folder of a campaign, or ValueError."""
        if folder := self.get_campaign_path(name):
            return folder
        raise ValueError(f"No campaign '{name}': bash tools/gm-campaign.sh list")

    def list_campaigns(self) -> list[dict[str, Any]]:
        """Every campaign: {"name" (its folder), "character" (their identity and level, if there is
        one), "where" they are, "damaged": the files that can't be read}."""
        found = []
        for folder in sorted(p for p in self.campaigns_dir.iterdir() if p.is_dir()):
            damaged: list[str] = []
            overview = _read(folder / "campaign-overview.json", damaged)
            char = _read(folder / "character.json", damaged)
            found.append({
                "name": folder.name, "where": (overview.get("player_position") or {}).get("current_location"),
                "character": {**(char.get("identity") or {}), "level": (char.get("progress") or {}).get("level", 0)}
                if char else None, "damaged": damaged})
        return found

    def _session_file(self) -> Path | None:
        """Where this Claude Code session keeps the campaign it switched to.

        Two sessions playing different campaigns would otherwise switch the one
        shared active campaign under each other. Claude Code gives each session an id
        (CLAUDE_CODE_SESSION_ID); `switch` records the campaign under it, and
        this session reads its own. Without an id, or before a switch, the
        shared active-campaign.txt counts."""
        sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", sid):
            return None
        return self.world_state_dir / "sessions" / sid

    def get_active(self) -> str | None:
        """
        Get the currently active campaign name: this session's own if it
        switched to one (_session_file), else the shared one.
        Returns None if no active campaign is set
        """
        own = self._session_file()
        for path in ([own] if own and own.exists() else []) + [self.active_file]:
            if path.exists():
                return self._existing(path)
        return None

    def _existing(self, path: Path) -> str | None:
        """The campaign named in `path`, if it exists."""
        try:
            campaign_name = path.read_text().strip()
            # Verify the campaign actually exists
            campaign_path = self.campaigns_dir / campaign_name
            if campaign_path.is_dir():
                return campaign_name
            return None
        except OSError:
            return None

    def set_active(self, name: str) -> str:
        """Make a campaign the active one, for this session and those that start later. Returns its
        folder's name; raises ValueError if there is none."""
        folder = self._existing_folder(name).name
        self.active_file.write_text(folder)
        if own := self._session_file():
            own.parent.mkdir(exist_ok=True)
            own.write_text(folder)
            self._forget_old_sessions(own.parent)
        print(f"[SUCCESS] Active campaign set to: {folder}")
        return folder

    @staticmethod
    def _forget_old_sessions(folder: Path, days: int = 30) -> None:
        """Sessions' records untouched for `days` are long over: delete them."""
        import time
        cutoff = time.time() - days * 86400
        for record in folder.iterdir():
            with contextlib.suppress(OSError):
                if record.is_file() and record.stat().st_mtime < cutoff:
                    record.unlink()

    def create(self, name: str, campaign_name: str | None = None) -> Path:
        """A new campaign with empty files, in a folder named after it; `campaign_name`: another name
        to show for it. Returns the folder; raises ValueError if it exists already."""
        folder = self.campaigns_dir / self._slugify(name)
        if folder.exists():
            raise ValueError(f"Campaign '{folder.name}' already exists")
        folder.mkdir(parents=True)
        self.init_campaign_files(folder, campaign_name or name)
        print(f"[SUCCESS] Created campaign: {folder.name}")
        return folder

    def delete(self, name: str) -> None:
        """Delete a campaign and all its data, for good (_cmd_delete asks first)."""
        folder = self._existing_folder(name)
        if self.get_active() == folder.name:
            self.active_file.unlink(missing_ok=True)
        shutil.rmtree(folder)
        print(f"[SUCCESS] Deleted campaign: {folder.name}")

    def get_campaign_path(self, name: str | None = None) -> Path | None:
        """
        Get the path to a campaign folder
        If name is None, returns path to active campaign
        Returns None if campaign doesn't exist
        """
        if name is None:
            name = self.get_active()
            if name is None:
                return None
        else:
            name = self._resolve_name(name)

        campaign_path = self.campaigns_dir / name
        if campaign_path.is_dir():
            return campaign_path
        return None

    def get_active_campaign_dir(self) -> Path | None:
        """
        Get the directory for the active campaign.
        Returns None if no active campaign is set.
        """
        active = self.get_active()
        if active:
            return self.campaigns_dir / active
        return None

    def init_campaign_files(self, folder: Path, campaign_name: str, preserve_existing: bool = False) -> None:
        """The empty files of a new campaign; with `preserve_existing`, only those that aren't there."""
        overview = {"campaign_name": campaign_name, "current_character": None,
                    "player_position": {"current_location": None, "previous_location": None}}
        for name, content in (("campaign-overview.json", overview), ("npcs.json", {}), ("locations.json", {}),
                              ("facts.json", []), ("consequences.json", {"active": [], "resolved": []})):
            if not preserve_existing or not (folder / name).exists():
                (folder / name).write_text(json.dumps(content, indent=2), encoding="utf-8")


def _read(path: Path, damaged: list[str]) -> dict[str, Any]:
    """A file's content, {} if there is none; one that can't be read goes on the list of `damaged`."""
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError) as error:
        damaged.append(f"{path.name}: {error}")
        return {}


def active_files():
    """The active campaign's files (json_ops.JsonOperations): what a tool without a manager of its
    own works on. Raises ValueError when no campaign is active."""
    from json_ops import JsonOperations
    campaign = CampaignManager().get_active_campaign_dir()
    if campaign is None:
        raise ValueError("No active campaign. Run /new-game or /import first.")
    return JsonOperations(str(campaign))


def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-campaign.sh", "campaigns: each a folder of its own; the tools work on the active one.",
        notes="A campaign is named by its folder, or by the name it was created with.", needs_campaign=False,
        manager=CampaignManager)
    sub = parser.add_subparsers(dest='action')
    sub.add_parser('list', run=_cmd_list, help="every campaign, with its character and where they are; * is the active one")
    p = sub.add_parser('switch', run=_cmd_switch, help="make another campaign the active one")
    p.add_argument('name', help="the campaign")
    p = sub.add_parser('create', run=_cmd_create, help="a new, empty campaign; it isn't active until switched to")
    p.add_argument('name', help='its name ("The Tidewater"); the folder is named after it (the-tidewater)')
    p.add_argument('--campaign-name', metavar="name", help="another name to show for it")
    p = sub.add_parser('delete', run=_cmd_delete, help="delete a campaign with everything in it, for good")
    p.add_argument('name', help="the campaign")
    p.add_argument('--yes', action='store_true', help="don't ask first (needed where there is no terminal to ask on)")
    sub.add_parser('active', run=_cmd_active, help="the active campaign's folder name")
    p = sub.add_parser('path', run=_cmd_path, help="where a campaign's folder is")
    p.add_argument('name', nargs='?', help="the campaign, if not the active one")
    return parser


def _cmd_list(manager, _args) -> None:
    import sites
    campaigns, active = manager.list_campaigns(), manager.get_active()
    if not campaigns:
        print("No campaigns found\nCreate one with: gm-campaign.sh create <name>")
        return
    print(f"{'':2}{'NAME':24}CHARACTER\n{'-' * 60}")
    for c in campaigns:
        line = f"{'*' if c['name'] == active else ' '} {c['name']:24}"
        if char := c["character"]:
            who = " ".join(x for x in (char.get("race"), char.get("role")) if x)
            line += f"{char.get('name', 'Unknown')}" + (f" ({who})" if who else "") + f" L{char['level']}"
        line += f", at {sites.own_name(c['where'])}" if c["where"] else ""
        print("\n".join([line, *(f"  [NOTE] Can't be read: {why}" for why in c["damaged"])]))
    print(f"\n* = active campaign ({active})" if active else "")


def _cmd_active(manager, _args) -> None:
    from cli_output import require_campaign
    require_campaign()
    print(manager.get_active())


def _cmd_switch(manager, args) -> None:
    manager.set_active(args.name)


def _cmd_create(manager, args) -> None:
    print(f"Campaign created at: {manager.create(args.name, args.campaign_name or args.name)}")


def _cmd_delete(manager, args) -> None:
    folder = manager._existing_folder(args.name)
    if not args.yes and not sys.stdin.isatty():
        raise ValueError(f"No terminal to confirm on. Deleting {folder.name} ({folder}) can't be undone: "
                         f"add --yes. Nothing was deleted.")
    if args.yes or input(f"Delete {folder.name} ({folder}) for good? Type 'yes': ").strip() == "yes":
        manager.delete(folder.name)
    else:
        print("Nothing was deleted.")


def _cmd_path(manager, args) -> None:
    from cli_output import require_campaign
    if args.name is None:
        require_campaign()
    print(manager._existing_folder(args.name or manager.get_active()))
