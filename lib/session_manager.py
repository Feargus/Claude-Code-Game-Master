#!/usr/bin/env python3
"""
The session (gm-session.sh): where the party is, the play-style preferences and the brief.
Its other commands are defined beside what they do: a trip (travel.py), the opening
(opening.py), the world tick (world_tick.py).
"""

import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Add lib directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from entity_manager import EntityManager


class SessionManager(EntityManager):
    """Manage session operations. Inherits from EntityManager for common functionality."""

    # Per-campaign play-style defaults. `action_menu` controls whether the GM ends
    # each beat with exactly three numbered choices (on) or with the narration (off). Stored
    # under overview.preferences; surfaced in get_full_context so the GM honors it.
    # `rag_inspiration` makes the GM pull source passages every beat or so for
    # grounded narration detail rather than improvising from memory. Off by default
    # (a campaign without a book has nothing to search); on with
    # "rag_inspiration": true here or in a campaign's overview.preferences.
    DEFAULT_PREFERENCES = {"action_menu": True, "rag_inspiration": False}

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

    # ==================== Play-Style Preferences ====================

    def get_preferences(self) -> dict[str, Any]:
        """Return play-style preferences, defaults merged with any saved overrides."""
        campaign = self.json_ops.load_json(self.campaign_file) or {}
        prefs = dict(self.DEFAULT_PREFERENCES)
        saved = campaign.get("preferences")
        if isinstance(saved, dict):
            prefs.update(saved)
        return prefs

    def set_preference(self, key: str, value: Any) -> dict[str, Any]:
        """Persist a single play-style preference; returns the full merged prefs."""
        campaign = self.json_ops.load_json(self.campaign_file) or {}
        prefs = campaign.get("preferences")
        if not isinstance(prefs, dict):
            prefs = {}
        prefs[key] = value
        campaign["preferences"] = prefs
        self.json_ops.save_json(self.campaign_file, campaign)
        return self.get_preferences()

    # ==================== Party Movement ====================

    def check_destination(self, location: str) -> str:
        """The key of a place the party may move to. Raises ValueError for a place
        that isn't recorded, or has no description: a place is written to disk
        before it is narrated (gm-location.sh add / describe)."""
        from world_ids import WorldIds
        name = str(location or "").strip()
        cid, error = WorldIds(self.json_ops).resolve_as(name, ("location",))
        if error:
            raise ValueError(
                f"{error.rstrip('.')}. A new place is added before the party goes there: "
                f"bash tools/gm-location.sh add \"{name}\" \"<where it is>\" "
                f"\"<what it is like, a sentence or two>\" --exit \"<a place on record>\" "
                f"\"<how one gets there>\", then move.")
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

    def place_party(self, key: str) -> None:
        """Put the party at a recorded place, by its key. A new scene starts with only the
        party (gm-scene.sh enter adds others). A trip there: travel.py."""
        campaign = self.json_ops.load_json(self.campaign_file) or {}
        before = self.location()
        campaign.setdefault("player_position", {}).update(
            previous_location=before or None, current_location=key, arrival_time=self.get_timestamp())
        if key.lower() != before.lower():
            campaign["scene"] = {"location": key, "present": []}
        self.json_ops.save_json(self.campaign_file, campaign)

    def move_party(self, location: str) -> str:
        """Put the party at a place, by its name or an alias, without a trip (the opening).
        Returns its key; raises ValueError (check_destination)."""
        key = self.check_destination(location)
        self.place_party(key)
        return key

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
    p = sub.add_parser('header', help="the header, a reply's last line in play, from the records")
    p.set_defaults(run=_header)
    p = sub.add_parser('choices', help="the action menu, three numbered options after a beat: on, off, or shown")
    p.add_argument('value', nargs='?', choices=['on', 'off', 'toggle'], help="without it: which it is now")
    p.set_defaults(run=_choices)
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


def _header(_args) -> int:
    import header
    print(header.line(SessionManager().json_ops))
    return 0


def _choices(args) -> int:
    manager = SessionManager()
    on = manager.get_preferences().get('action_menu', True)
    if args.value is None:
        print(f"Action menu is {'on' if on else 'off'}.")
        return 0
    on = not on if args.value == 'toggle' else args.value == 'on'
    manager.set_preference('action_menu', on)
    print("Action menu turned on. Beats will end with exactly three numbered choices." if on else
          "Action menu turned off. Beats will end with the narration: no choices, no closing question.")
    return 0


def main() -> int:
    args = build_parser().parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
