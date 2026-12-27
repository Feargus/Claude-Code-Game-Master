"""What every manager begins with, and who among the NPCs is dead, in the party or here."""


from campaign_manager import CampaignManager
from json_ops import JsonOperations


def is_dead(data) -> bool:
    return ((data.get("status") or {}) if isinstance(data.get("status"), dict) else {}).get("state") == "dead"


def is_party_member(data) -> bool:
    status = data.get("status")
    return isinstance(status, dict) and bool(status.get("party_member"))


def usual_places(data) -> list:
    """An NPC sheet's usual places (sheet.py: places.usual)."""
    return list(((data.get("places") or {}).get("usual")) or [])


def scene_listeners(location, scene=None) -> list[str]:
    """Who listens to this scene without being in it (gm-scene.sh listen): holder
    ids, npc:<name> or faction:<id>. They learn every fact recorded here with the
    default holders, but are not present. Reset by every move, as the scene list
    is: a list stored for another location is stale and counts as empty."""
    if isinstance(scene, dict) and str(scene.get("location", "")).lower() == str(location or "").lower():
        return [str(h) for h in scene.get("listening") or []]
    return []


def npcs_present(npcs, location, scene=None):
    """Who is in this scene: party members, plus the NPCs on the scene list.

    `scene` is campaign-overview.json's "scene": {"location", "present"}, kept
    by gm-scene.sh enter/leave and reset by every move. A list stored for
    another location is stale and counts as empty. The dead are never present.
    Location tags don't count: they say where an NPC usually is (see
    npcs_usually_at), not who is here now.
    """
    if not isinstance(npcs, dict):
        return {}
    listed = []
    if isinstance(scene, dict) and str(scene.get("location", "")).lower() == str(location or "").lower():
        listed = [str(n) for n in scene.get("present") or []]
    out = {}
    for name, data in npcs.items():
        if not isinstance(data, dict) or is_dead(data):
            continue
        if is_party_member(data) or name in listed:
            out[name] = data
    return out


def npcs_usually_at(npcs, location):
    """NPCs whose location tags name this place (case-insensitive, exact; for a
    site, one of its locations too: sites.at), alive and not in the party: where
    they are usually found, a hint for the GM. Substring matching is search (CLI
    `--tag-location`), not this: "The Inn" must not match "The Inner Sanctum".
    """
    import sites
    if not isinstance(npcs, dict):
        return {}
    out = {}
    for name, data in npcs.items():
        if not isinstance(data, dict) or is_dead(data) or is_party_member(data):
            continue
        if location and any(sites.at(str(x), location) for x in usual_places(data)):
            out[name] = data
    return out


class EntityManager:
    """What every manager begins with: the active campaign's folder and its files."""

    def __init__(self, world_state_dir: str | None = None):
        """`world_state_dir`: where the campaigns are, if not in the default folder. Raises
        ValueError when no campaign is active."""
        self.base_dir = world_state_dir or "world-state"       # so one manager can open another on the same world
        self.campaign_dir = CampaignManager(self.base_dir).get_active_campaign_dir()
        if self.campaign_dir is None:
            raise ValueError("No active campaign. Run /new-game or /import first.")
        self.json_ops = JsonOperations(str(self.campaign_dir))

    def get_timestamp(self) -> str:
        """The real time now, in UTC."""
        return self.json_ops.get_timestamp()
