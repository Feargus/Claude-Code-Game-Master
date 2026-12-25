#!/usr/bin/env python3
"""Who is in the current scene (gm-scene.sh).

The scene list lives in campaign-overview.json next to the location it belongs
to: {"scene": {"location": "Old Iron's Yard", "present": ["Old Iron", "Tally"]}}.
Party members are always present and never listed. A move resets the list, so
only the party comes along, unless the scene moves on as it is (gm-session.sh move
--together); a list stored for another location counts as empty. Location tags
only say where an NPC is usually found.

Listeners ({"scene": {..., "listening": ["npc:Feyre", "faction:wardens"]}}) hear the
scene without being in it (gm-scene.sh listen): a bug, a tapped comm, eyes in a
public place. They are default holders of every fact recorded here
(world_ids.present), never present, and every move resets them too.

Presence is read by entity_manager.npcs_present: the session brief's NPC block,
on_npc triggers, a fact's default holders, the ready-threads nudge.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from campaign_manager import CampaignManager
from entity_manager import is_dead, is_party_member, npcs_present
from json_ops import JsonOperations

OVERVIEW = "campaign-overview.json"


class SceneManager:
    def __init__(self, world_state_dir: str = None):
        manager = CampaignManager(world_state_dir) if world_state_dir else CampaignManager()
        campaign_dir = manager.get_active_campaign_dir()
        if campaign_dir is None:
            raise RuntimeError("No active campaign. Run /new-game or /import first.")
        self.json_ops = JsonOperations(str(campaign_dir))

    def _overview(self) -> dict:
        return self.json_ops.load_json(OVERVIEW) or {}

    def location(self) -> str:
        pos = self._overview().get("player_position") or {}
        return pos.get("current_location", "") if isinstance(pos, dict) else ""

    def _npcs(self) -> dict:
        return self.json_ops.load_json("npcs.json") or {}

    def _listed(self, overview: dict) -> list[str]:
        """The stored list, if it belongs to the current location."""
        scene = overview.get("scene") or {}
        pos = overview.get("player_position") or {}
        here = pos.get("current_location", "") if isinstance(pos, dict) else ""
        if str(scene.get("location", "")).lower() != str(here).lower():
            return []
        return list(scene.get("present") or [])

    def _save(self, overview: dict, listed: list[str], listening=None) -> None:
        """The scene list (and the listeners: kept unless given)."""
        pos = overview.get("player_position") or {}
        here = pos.get("current_location", "")
        if listening is None:
            listening = self.listening(overview)
        overview["scene"] = {"location": here, "present": listed,
                             **({"listening": listening} if listening else {})}
        self.json_ops.save_json(OVERVIEW, overview)

    def listening(self, overview: dict = None) -> list[str]:
        """The scene's listeners (holder ids)."""
        from entity_manager import scene_listeners
        overview = overview if overview is not None else self._overview()
        return scene_listeners(self.location(), overview.get("scene"))

    def _listeners(self, names) -> list[str]:
        """Holder ids of NPCs or factions, or ValueError (and nothing changes)."""
        from world_ids import WorldIds
        ids, errors = WorldIds(self.json_ops).resolve_all(names, holders=True)
        npcs = self._npcs()
        errors += [f"{h}: a listener is an NPC or a faction" for h in ids
                   if not h.startswith(("npc:", "faction:"))]
        errors += [f"{h[4:]} is dead." for h in ids
                   if h.startswith("npc:") and is_dead(npcs.get(h[4:]) or {})]
        if errors:
            raise ValueError("; ".join(errors))
        return ids

    def listen(self, names) -> dict[str, list[str]]:
        """NPCs or factions listen to the scene without being in it, until the next
        move. Returns {"listening", "already", "here"} (here: in the scene, so they
        hear it anyway); raises ValueError for an unknown or dead one."""
        ids = self._listeners(names)
        overview = self._overview()
        listening = self.listening(overview)
        here = [h for h in ids if h.startswith("npc:") and h[4:] in self.present()]
        already = [h for h in ids if h in listening]
        new = [h for h in ids if h not in listening and h not in here]
        if new:
            self._save(overview, self._listed(overview), listening + new)
        return {"listening": new, "already": already, "here": here}

    def stop_listening(self, names) -> list[str]:
        """Listeners who stop. Returns those who did; raises ValueError for an
        unknown one."""
        ids = self._listeners(names)
        overview = self._overview()
        listening = self.listening(overview)
        stopped = [h for h in ids if h in listening]
        if stopped:
            self._save(overview, self._listed(overview), [h for h in listening if h not in stopped])
        return stopped

    def present(self) -> dict[str, dict]:
        overview = self._overview()
        return npcs_present(self._npcs(), self.location(), overview.get("scene"))

    def _resolve(self, names) -> tuple[list[str], list[str]]:
        """(NPC keys, errors), through the shared resolver."""
        from world_ids import WorldIds
        ids = WorldIds(self.json_ops)
        keys, errors = [], []
        for raw in names:
            raw = str(raw).strip()
            cid, error = ids.resolve(raw if raw.lower().startswith("npc:") else f"npc:{raw}")
            if error:
                errors.append(error)
            elif cid[4:] not in keys:
                keys.append(cid[4:])
        return keys, errors

    def enter(self, names) -> dict[str, list[str]]:
        """NPCs join the scene. Returns {"entered", "already"}; raises ValueError
        (and changes nothing) for an unknown or dead NPC."""
        keys, errors = self._resolve(names)
        npcs = self._npcs()
        errors += [f"{k} is dead." for k in keys if is_dead(npcs[k])]
        if errors:
            raise ValueError("; ".join(errors))
        overview = self._overview()
        listed = self._listed(overview)
        already = [k for k in keys if k in listed or is_party_member(npcs[k])]
        entered = [k for k in keys if k not in already]
        if entered:
            self._save(overview, listed + entered)
        return {"entered": entered, "already": already}

    def leave(self, names, strict: bool = True) -> list[str]:
        """NPCs leave the scene. Returns those who left. A party member can't
        leave this way (gm-npc.sh demote). `strict=False` ignores unknown names."""
        keys, errors = self._resolve(names)
        if errors and strict:
            raise ValueError("; ".join(errors))
        npcs = self._npcs()
        party = [k for k in keys if is_party_member(npcs[k])]
        if party and strict:
            raise ValueError(f"{', '.join(party)}: party members are always present; "
                             f"gm-npc.sh demote first.")
        overview = self._overview()
        listed = self._listed(overview)
        gone = [k for k in keys if k in listed]
        if gone:
            self._save(overview, [k for k in listed if k not in gone])
        return gone


def _names(keys) -> str:
    return " and ".join([", ".join(keys[:-1]), keys[-1]] if len(keys) > 1 else keys)


def listener_names(json_ops, ids) -> list[str]:
    """How the output names listeners: an NPC by their name, a faction by its."""
    from factions import known
    factions = known(json_ops)
    return [factions.get(h[8:], {}).get("name", h[8:]) if h.startswith("faction:")
            else h.removeprefix("npc:") for h in ids]


def _listen(sm, names: list[str], stop: bool) -> None:
    label = lambda ids: _names(listener_names(sm.json_ops, ids))     # noqa: E731
    if stop:
        ids = sm._listeners(names)
        gone = sm.stop_listening(names)
        print(f"[SUCCESS] {label(gone)} no longer {'listens' if len(gone) == 1 else 'listen'}"
              if gone else f"[SUCCESS] Nothing to do: {label(ids)} wasn't listening")
        return
    result = sm.listen(names)
    new, already, here = result["listening"], result["already"], result["here"]
    if new:
        print(f"[SUCCESS] {label(new)} {'listens' if len(new) == 1 else 'listen'} to the scene, "
              f"not here, until the next move: every fact recorded here goes to them too")
    else:
        print(f"[SUCCESS] Nothing to do: {label(already + here)} "
              f"{'hears' if len(already + here) == 1 else 'hear'} it already")
    for ids, why in ((already, "listening already"), (here, "in the scene, so they hear it anyway")):
        if new and ids:
            print(f"[NOTE] {label(ids)}: {why}")


def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-scene.sh", "who is in the current scene.", default="show",
        notes="The party is always present. A move begins a new scene with the party alone and no "
              "listeners; with --together everyone here comes along. Without a command: show.")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("show", help="who is here, and who is usually found here")
    p = sub.add_parser("enter", help="NPCs join the scene; what waited for them fires")
    p.add_argument("names", nargs="+", metavar="npc", help="each who comes in")
    p = sub.add_parser("leave", help="NPCs leave the scene")
    p.add_argument("names", nargs="+", metavar="npc", help="each who goes")
    p = sub.add_parser("listen", help="someone hears the scene without being in it",
                       description="Someone hears the scene without being in it (a bug, a tapped comm, "
                                   "eyes in a public place): every fact recorded here goes to them too, "
                                   "until the next move.")
    p.add_argument("names", nargs="+", metavar="npc or faction:id", help="each who listens")
    p.add_argument("--stop", action="store_true", help="they don't hear it any more")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        sm = SceneManager()
        if args.action == "show":
            from cards import Cards
            print("\n".join(Cards(sm.json_ops).scene()))
        elif args.action == "enter":
            _enter(sm, args.names)
        elif args.action == "listen":
            _listen(sm, args.names, args.stop)
        else:
            _leave(sm, args.names)
    except (RuntimeError, ValueError) as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1
    return 0


def _were(names: list[str]) -> str:
    return "was" if len(names) == 1 else "were"


def _enter(sm: SceneManager, names: list[str]) -> None:
    """NPCs join the scene: their cards, then the consequences that waited for them."""
    result = sm.enter(names)
    entered, already = result["entered"], result["already"]
    print(f"[SUCCESS] {_names(entered)} {'is' if len(entered) == 1 else 'are'} here" if entered else
          f"[SUCCESS] Nothing to do: {_names(already)} {_were(already)} here already")
    if entered and already:
        print(f"[NOTE] {_names(already)} {_were(already)} here already")
    if entered:
        from cards import Cards
        cards = Cards(sm.json_ops)
        print("\n\n".join("\n".join(cards.npc_card(name)) for name in entered))
    from consequence_manager import ConsequenceManager, print_fired
    print_fired(ConsequenceManager().tick_from_session()["fired"])


def _leave(sm: SceneManager, names: list[str]) -> None:
    keys, _ = sm._resolve(names)
    gone = sm.leave(names)
    away = [k for k in keys if k not in gone]
    print(f"[SUCCESS] {_names(gone)} left" if gone else
          f"[SUCCESS] Nothing to do: {_names(away)} {_were(away)}n't in the scene")
    if gone and away:
        print(f"[NOTE] {_names(away)} {_were(away)}n't in the scene")
    from aims import parting
    for line in parting(sm.json_ops, gone, gone=True):
        print(line)


if __name__ == "__main__":
    sys.exit(main())
