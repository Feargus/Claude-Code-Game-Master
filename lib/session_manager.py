#!/usr/bin/env python3
"""
The session (gm-session.sh): where the party is, and the brief.
Its other commands are defined beside what they do: a trip (travel.py), the opening
(opening.py), the world tick (world_tick.py).
"""

import sys
from datetime import UTC, datetime
from pathlib import Path

# Add lib directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from entity_manager import EntityManager


class SessionManager(EntityManager):
    """Manage session operations. Inherits from EntityManager for common functionality."""

    def __init__(self, world_state_dir: str = None):
        super().__init__(world_state_dir)

        # Additional paths specific to session management
        self._wsd = world_state_dir  # passed through to sibling managers

        # Core files
        self.campaign_file = "campaign-overview.json"

        # Character file (single character per campaign)
        self.character_file = self.campaign_dir / "character.json"

    def get_timestamp(self) -> str:
        """Get formatted timestamp"""
        return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")

    # ==================== Party Movement ====================

    def check_destination(self, location: str) -> str:
        """The key of a place the party may move to. Raises ValueError for a place
        that isn't recorded, or has no description: a place is written to disk
        before it is narrated (gm-location.sh add / describe)."""
        import sites
        from world_ids import WorldIds
        name = str(location or "").strip()
        cid, error = WorldIds(self.json_ops).resolve_as(name, ("location",))
        if error:
            add = (f"bash tools/gm-location.sh add \"{name}\" \"<where it is>\" "
                   f"\"<what it is like, a sentence or two>\"")
            way = ' --exit "<a place on record>" "<how one gets there>"'
            here = sites.site_of(self.location())
            room = (f" (a room of {here}: \"{here}#{name}\", which needs no --exit)"
                    if here and not sites.in_site(name) else "")
            raise ValueError(f"{error.rstrip('.')}. A new place is added before the party goes there: "
                             f"{add}{'' if sites.in_site(name) else way}{room}, then move.")
        key = cid.partition(":")[2]
        place = (self.json_ops.load_json("locations.json") or {}).get(key) or {}
        if not str(place.get("description") or "").strip():
            raise ValueError(
                f"{key} has no description yet. Write what it is like before narrating it: "
                f"bash tools/gm-location.sh describe \"{key}\" \"<a sentence or two>\", then move.")
        return key

    def location(self) -> str:
        """The key of the place the party is at, or ''."""
        pos = (self.json_ops.load_json(self.campaign_file) or {}).get("player_position") or {}
        return (pos.get("current_location") or "") if isinstance(pos, dict) else ""

    def place_party(self, key: str, together: bool = False) -> None:
        """Put the party at a recorded place, by its key. A new scene starts with only the
        party (gm-scene.sh enter adds others), or `together` with everyone who was in the
        scene it left; listeners stay behind. A trip there: travel.py."""
        campaign = self.json_ops.load_json(self.campaign_file) or {}
        before = self.location()
        campaign.setdefault("player_position", {}).update(
            previous_location=before or None, current_location=key)
        if key.lower() != before.lower():
            left = campaign.get("scene") or {}
            here = str(left.get("location", "")).lower() == before.lower()    # else a stale list
            campaign["scene"] = {"location": key,
                                 "present": list(left.get("present") or []) if together and here else []}
        self.json_ops.save_json(self.campaign_file, campaign)

    def move_party(self, location: str) -> str:
        """Put the party at a place, by its name or an alias, without a trip (the opening).
        Returns its key; raises ValueError (check_destination)."""
        key = self.check_destination(location)
        self.place_party(key)
        return key

    def pause(self, note: str) -> None:
        """The GM's note on where play stops: who is doing what, what hangs in the air. It is no
        fact, since nobody in the story knows that it stops; the next brief has it."""
        overview = self.json_ops.load_json(self.campaign_file) or {}
        overview["paused"] = {"note": " ".join(note.split()), "at": self.location(), "game_time": overview.get("game_time")}
        self.json_ops.save_json(self.campaign_file, overview)

    def paused(self) -> str:
        """That note, as long as the story hasn't moved on: the same place, the same time."""
        overview = self.json_ops.load_json(self.campaign_file) or {}
        note = overview.get("paused") or {}
        still = note.get("at") == self.location() and note.get("game_time") == overview.get("game_time")
        return note.get("note", "") if still else ""

    def get_full_context(self) -> str:
        """The session brief (lib/brief.py)."""
        from brief import Brief
        return Brief(self).text()

    def _scene(self):
        """campaign-overview.json's scene list (see gm-scene.sh), or None."""
        return (self.json_ops.load_json(self.campaign_file) or {}).get("scene")


def build_parser():
    import opening
    import travel
    import world_tick
    from cli_output import Parser
    parser = Parser("gm-session.sh", "the session: its brief, the party's moves, what happens off-screen.")
    sub = parser.add_subparsers(dest='action')
    p = sub.add_parser('context', help="the brief: everything to play from, at the start of a session")
    p.set_defaults(run=_context)
    travel.add_command(sub)
    p = sub.add_parser('pause', help="a note for yourself on where play stops; the next brief has it")
    p.add_argument('note', help="who is doing what, and what hangs in the air")
    p.set_defaults(run=_pause)
    p = sub.add_parser('header', help="the header, a reply's last line in play, from the records")
    p.set_defaults(run=_header)
    opening.add_command(sub)
    world_tick.add_commands(sub)
    return parser


def _context(_args) -> int:
    from loremaster import scene_lines
    manager = SessionManager()
    print(manager.get_full_context())
    for line in scene_lines(manager.campaign_dir, manager.location()):
        print(line)
    return 0


def _pause(args) -> int:
    from cli_output import emit_error
    if not args.note.strip():
        return emit_error("Say where play stops, in a sentence or two.")
    SessionManager().pause(args.note)
    print("[SUCCESS] Noted where play stops; the next brief has it, and nobody in the story")
    return 0


def _header(_args) -> int:
    import header
    print(header.line(SessionManager().json_ops))
    return 0


def main() -> int:
    args = build_parser().parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
