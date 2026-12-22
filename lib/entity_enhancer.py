#!/usr/bin/env python3
"""
Entity Enhancer Module for GM Tools

Provides RAG-based enhancement for campaign entities (NPCs, locations, sites, plots).
Queries the campaign's vector store for passages mentioning an entity and returns
context that can be used to enrich the entity with additional details.
"""

import contextlib
import io
import json
import sys
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

# Add lib directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from campaign_manager import CampaignManager
from json_ops import JsonOperations

# Query templates for each entity type
ENTITY_QUERIES = {
    "npc": [
        "{name} personality traits characteristics",
        "{name} dialogue speaks says",
        "{name} appearance description",
        "{name} background history motivation",
        "{name} relationships allies enemies",
    ],
    "location": [
        "{name} description atmosphere",
        "{name} features rooms areas",
        "{name} inhabitants who lives",
        "{name} hazards dangers traps",
        "{name} secrets hidden",
    ],
    "site": [
        "{name} layout areas floors levels",
        "{name} entrance way in access",
        "{name} security guards defenses",
        "{name} valuables data what is kept there",
        "{name} traps hazards dangers secrets",
        "{name} owner who runs it leader",
        "{name} history origin built purpose",
        "{name} description atmosphere feel",
    ],
    "plot": [
        "{name} objectives goals",
        "{name} complications obstacles",
        "{name} rewards consequences",
        "{name} connections related",
    ],
}



def _is_site(name: str, locations: dict[str, Any]) -> bool:
    """A location is a laid-out site when other locations are in it, named
    '<name>#<location>' (sites.py)."""
    import sites
    return any(other != name and sites.at(other, name) for other in locations)

class EntityEnhancer:
    """
    RAG-based entity enhancement for campaign entities.

    Searches the campaign's vector store for passages related to an entity,
    then provides suggested enhancements based on the source material.
    """

    def __init__(self, world_state_dir: str = None):
        """
        Initialize the entity enhancer for the active campaign.

        Args:
            world_state_dir: Base world state directory (defaults to "world-state")
        """
        base_dir = world_state_dir or "world-state"
        self.campaign_mgr = CampaignManager(base_dir)

        # Get active campaign directory
        self.campaign_dir = self.campaign_mgr.get_active_campaign_dir()
        self.json_ops = JsonOperations(str(self.campaign_dir))

        # Lazy-load RAG components
        self._vector_store = None
        self._embedder = None

    def _ensure_rag(self) -> bool:
        """
        Lazy-load RAG components.

        Returns:
            True if RAG is available, False otherwise
        """
        if self._vector_store is None:
            try:
                from embedder import get_embedder
                from lib.rag.vector_store import CampaignVectorStore

                if not CampaignVectorStore.is_available():
                    return False

                store = CampaignVectorStore(str(self.campaign_dir))
                # A half-indexed book is not searched: what isn't indexed yet would
                # quietly be missing (gm-extract.sh wait).
                self.not_ready = store.not_ready()
                if self.not_ready:
                    return False
                self._vector_store = store
                self._embedder = get_embedder()
                return self._embedder is not None
            except ImportError as e:
                print(f"[ERROR] RAG components not available: {e}", file=sys.stderr)
                return False
            except ValueError:
                # No active campaign to point the store at — RAG simply off.
                return False
        return True

    def find_entity(self, name: str) -> dict[str, Any] | None:
        """
        Search for an entity by name across all entity types.

        Search order: NPCs -> Locations -> Items -> Plots
        Uses exact match first, then fuzzy matching.
        A location with locations in it ('<name>#<location>') is typed as 'site'.

        Args:
            name: Entity name to search for

        Returns:
            Dict with 'type', 'name', 'data' if found, None otherwise
        """
        entity_files = [
            ("npc", "npcs.json"),
            ("location", "locations.json"),
            ("plot", "plots.json"),
        ]

        name_lower = name.lower()

        # First pass: exact match (case-insensitive)
        for entity_type, filename in entity_files:
            data = self.json_ops.load_json(filename)
            if not isinstance(data, dict):
                continue

            for key in data:
                if key.lower() == name_lower:
                    actual_type = entity_type
                    if entity_type == "location" and _is_site(key, data):
                        actual_type = "site"
                    return {
                        "type": actual_type,
                        "name": key,
                        "data": data[key]
                    }

        # Second pass: substring match (search term contained in entity name)
        for entity_type, filename in entity_files:
            data = self.json_ops.load_json(filename)
            if not isinstance(data, dict):
                continue

            for key in data:
                if name_lower in key.lower():
                    actual_type = entity_type
                    if entity_type == "location" and _is_site(key, data):
                        actual_type = "site"
                    return {
                        "type": actual_type,
                        "name": key,
                        "data": data[key]
                    }

        # Third pass: fuzzy match (similarity > 0.5)
        best_match = None
        best_score = 0.5  # Minimum threshold

        for entity_type, filename in entity_files:
            data = self.json_ops.load_json(filename)
            if not isinstance(data, dict):
                continue

            for key in data:
                # Use sequence matching for similarity
                score = SequenceMatcher(None, name_lower, key.lower()).ratio()
                if score > best_score:
                    best_score = score
                    actual_type = entity_type
                    if entity_type == "location" and _is_site(key, data):
                        actual_type = "site"
                    best_match = {
                            "type": actual_type,
                            "name": key,
                            "data": data[key]
                        }

        return best_match

    def unsearchable(self) -> str:
        """Why the book can't be searched now, or ''."""
        if not self._ensure_rag():
            return getattr(self, 'not_ready', '') or 'The book search is off: bash tools/gm-recall.sh status'
        if self._vector_store.count() == 0:
            return "The book search has nothing to search: import a book first (/import)."
        return ""

    def search_raw(self, query: str, n_results: int = 15) -> list[dict[str, Any]]:
        """
        Direct RAG search without entity filtering.

        Returns raw passages for the GM to evaluate relevance.
        No name matching, no strict filtering - just semantic search.

        Args:
            query: Search query (keywords, phrases, questions)
            n_results: Max results to return

        Returns:
            List of passage dicts with 'text', 'distance', 'metadata'
        """
        if reason := self.unsearchable():
            print(f"[ERROR] {reason}", file=sys.stderr)
            return []

        results = self._vector_store.query_by_text(
            query,
            self._embedder,
            n_results=n_results
        )

        passages = []
        seen_passages = set()  # Deduplicate only

        for doc, distance, metadata in zip(
            results['documents'],
            results['distances'],
            results['metadatas'],
            strict=False,
        ):
            # Skip duplicates only
            doc_key = doc[:200].lower()
            if doc_key in seen_passages:
                continue
            seen_passages.add(doc_key)

            # Clean the passage
            clean_doc = self._clean_passage(doc)

            passages.append({
                "text": clean_doc,
                "distance": distance,
                "metadata": metadata
            })

        return passages

    @staticmethod
    def _enhancement_queries(name: str, entity_type: str) -> list[str]:
        """Retrieval strings for one entity: name+type, then type-specific templates."""
        templates = ENTITY_QUERIES.get(entity_type, ["{name}"])
        lead = f"{name} {entity_type}".strip()
        return [lead] + [t.format(name=name) for t in templates]

    def query_passages(self, name: str, entity_type: str, n_results: int = 10) -> list[dict[str, Any]]:
        """
        Query the vector store for passages related to an entity.

        Uses name+type plus entity-type-specific templates. Returns semantically
        relevant passages; the caller still runs the relevance gate.

        Args:
            name: Entity name to search for
            entity_type: Type of entity (npc, location, site, plot)
            n_results: Max results per query

        Returns:
            List of passage dicts with 'text', 'distance', 'metadata'
        """
        if not self._ensure_rag():
            print(f"[ERROR] {getattr(self, 'not_ready', '') or 'The book search is off: bash tools/gm-recall.sh status'}",
                  file=sys.stderr)
            return []

        # Check if vector store has data
        if self._vector_store.count() == 0:
            print("[ERROR] The book search has nothing to search: import a book first (/import).",
                  file=sys.stderr)
            return []

        passages = []
        seen_passages = set()  # Deduplicate

        queries = self._enhancement_queries(name, entity_type)

        for query in queries:
            results = self._vector_store.query_by_text(
                query,
                self._embedder,
                n_results=n_results
            )

            for doc, distance, metadata in zip(
                results['documents'],
                results['distances'],
                results['metadatas'],
                strict=False,
            ):
                # Skip duplicates (use first 200 chars as key)
                doc_key = doc[:200].lower()
                if doc_key in seen_passages:
                    continue

                # Skip only very low-relevance results (distance > 1.5)
                # Let GM judge everything else
                if distance > 1.5:
                    continue

                seen_passages.add(doc_key)

                # Clean the passage
                clean_doc = self._clean_passage(doc)

                passages.append({
                    "text": clean_doc,
                    "distance": distance,
                    "metadata": metadata
                })

        # Sort by relevance (lower distance = more relevant)
        passages.sort(key=lambda x: x['distance'])

        return passages[:20]  # Return more results, let GM filter

    def _clean_passage(self, text: str, max_length: int = 600) -> str:
        """Remove noise and cap length of passages."""
        import re

        # Remove page markers
        text = re.sub(r'---\s*Page\s*\d+\s*---\n?', '', text)
        # Remove OceanofPDF watermarks
        text = re.sub(r'OceanofPDF\.com\s*', '', text)
        # Clean up excessive whitespace
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = text.strip()

        # Cap length, try to break at sentence boundary
        if len(text) > max_length:
            truncated = text[:max_length]
            last_period = truncated.rfind('. ')
            last_newline = truncated.rfind('\n')
            break_at = max(last_period, last_newline)
            if break_at > max_length // 2:
                text = truncated[:break_at + 1].strip()
            else:
                text = truncated.strip() + "..."

        return text

    def get_enhancement_summary(self, entity: dict, passages: list[dict]) -> dict[str, Any]:
        """
        Generate a summary of what can be enhanced for an entity.

        Args:
            entity: Entity dict from find_entity()
            passages: Passages from query_passages()

        Returns:
            Summary dict with entity info and passage count
        """
        return {
            "entity_type": entity["type"],
            "entity_name": entity["name"],
            "current_description": entity["data"].get("description")
            or (entity["data"].get("identity") or {}).get("background") or "No description",
            "existing_context_count": len(entity["data"].get("context", [])),
            "found_passages": len(passages),
            "passages": passages
        }

    def _enhance_npc_sheet(self, data: dict, name: str, passages: list[str],
                           description: str | None) -> bool:
        """An NPC sheet (sheet.py) keeps the book's passages in its source section,
        at most 20, deduplicated; a description fills identity.background if empty."""
        entity = data[name]
        source = entity.setdefault("source", {})
        kept = list(source.get("passages") or [])
        seen = {p[:100].lower() for p in kept}
        for passage in passages:
            if passage[:100].lower() not in seen:
                seen.add(passage[:100].lower())
                kept.append(passage)
        source["passages"] = kept[:20]
        source["enhanced_at"] = self.json_ops.get_timestamp()
        if description and not (entity.get("identity") or {}).get("background"):
            entity.setdefault("identity", {})["background"] = description
        if self.json_ops.save_json("npcs.json", data):
            print(f"[SUCCESS] Enhanced npc: {name}")
            print(f"  - Source passages: {len(source['passages'])}")
            return True
        return False

    def apply_enhancements(
        self,
        entity_type: str,
        entity_name: str,
        new_context: list[str],
        new_description: str | None = None,
        additional_fields: dict | None = None
    ) -> bool:
        """
        Apply enhancements to an entity by updating its JSON file.

        Uses additive merge strategy - new context is appended, not replaced.
        Existing user-added data is preserved.

        Args:
            entity_type: Type of entity (npc, location, site, plot)
            entity_name: Name of the entity to update
            new_context: List of new context passages to add
            new_description: Optional new/enhanced description
            additional_fields: Optional dict of other fields to update

        Returns:
            True on success, False on failure
        """
        filename_map = {
            "npc": "npcs.json",
            "location": "locations.json",
            "site": "locations.json",  # Sites are stored in locations
            "plot": "plots.json",
        }

        filename = filename_map.get(entity_type)
        if not filename:
            print(f"[ERROR] Unknown entity type: {entity_type}", file=sys.stderr)
            return False

        # Load current data
        data = self.json_ops.load_json(filename)
        if entity_name not in data:
            print(f"[ERROR] Entity '{entity_name}' not found in {filename}", file=sys.stderr)
            return False

        entity = data[entity_name]
        if entity_type == "npc":
            return self._enhance_npc_sheet(data, entity_name, new_context, new_description)

        # Merge context (additive, deduplicated)
        existing_context = entity.get("context", [])
        seen_keys = {p[:100].lower() for p in existing_context}

        for passage in new_context:
            p_key = passage[:100].lower()
            if p_key not in seen_keys:
                seen_keys.add(p_key)
                existing_context.append(passage)

        # Limit total context
        entity["context"] = existing_context[:20]

        # Update description if provided and it's an enhancement
        if new_description:
            old_desc = entity.get("description", "")
            # Only update if new description is longer or different
            if len(new_description) > len(old_desc) or not old_desc:
                entity["description"] = new_description

        # Apply additional fields (with care not to overwrite important data)
        if additional_fields:
            for key, value in additional_fields.items():
                # Don't overwrite certain protected fields
                if key in ["name", "created", "source"]:
                    continue
                # Merge lists additively
                if isinstance(value, list) and isinstance(entity.get(key), list):
                    existing = set(entity[key])
                    for item in value:
                        if item not in existing:
                            entity[key].append(item)
                # Update other fields
                else:
                    entity[key] = value

        # Mark as enhanced
        entity["enhanced"] = True
        entity["enhanced_at"] = self.json_ops.get_timestamp()

        # Save
        data[entity_name] = entity
        if self.json_ops.save_json(filename, data):
            print(f"[SUCCESS] Enhanced {entity_type}: {entity_name}")
            print(f"  - Context passages: {len(entity['context'])}")
            return True

        return False

    def get_site_info(self, site_name: str) -> dict[str, Any]:
        """A site's locations: those saved as '<site>#<location>' (site-architect)."""
        import sites
        locations = self.json_ops.load_json("locations.json")
        if not isinstance(locations, dict):
            locations = {}
        inside = sorted(name for name in locations if name != site_name and sites.at(name, site_name))
        return {
            "site_name": site_name,
            "location_count": len(inside),
            "has_structure": bool(inside),
            "locations": inside,
        }

    def get_scene_context(self, location_name: str) -> dict[str, Any] | None:
        """
        Get scene context for GM use. Returns None if no RAG available.

        This method provides internal context for the GM to craft scenes,
        without exposing raw passages to the player. It also auto-enhances
        locations on first visit.

        Args:
            location_name: Name or description of the location

        Returns:
            Dict with 'source', 'location', and context data, or None if no RAG
        """
        # Check if vectors exist
        vectors_dir = self.campaign_dir / "vectors"
        if not vectors_dir.exists() or not any(vectors_dir.iterdir()):
            return None  # No RAG for this campaign

        # Try to find location in locations.json
        locations = self.json_ops.load_json("locations.json")
        location_data = None
        location_key = None

        if isinstance(locations, dict):
            # Try exact match first
            for name, data in locations.items():
                if location_name.lower() == name.lower():
                    location_key = name
                    location_data = data
                    break

            # Try substring match
            if not location_key:
                for name, data in locations.items():
                    if location_name.lower() in name.lower():
                        location_key = name
                        location_data = data
                        break

        # If enhanced, return stored context
        if location_data and location_data.get("enhanced") and location_data.get("context"):
            return {
                "source": "stored",
                "location": location_key,
                "context": location_data["context"][:5],  # Top 5 for GM reference
            }

        # Query RAG
        passages = self.search_raw(
            f"{location_name} atmosphere inhabitants features",
            n_results=8
        )

        if not passages:
            return None

        # Auto-enhance: store passages for future visits
        if location_key:
            context_texts = [p["text"][:500] for p in passages[:5]]  # Top 5, truncated
            with contextlib.redirect_stdout(io.StringIO()):           # in passing, no news
                self.apply_enhancements("location", location_key, context_texts)

        return {
            "source": "rag",
            "location": location_name,
            "passages": passages
        }

    def scene_lines(self, place: str) -> list[str]:
        """get_scene_context in a few lines, for the GM; [] when the book has nothing on it."""
        found = self.get_scene_context(place)
        if found is None:
            return []
        if found["source"] == "stored":
            return [f"[GM Context: {found['location']}]",
                    *(f"  • {passage[:100]}..." for passage in found["context"])]
        return [f"[GM Context: {found['location']} (from source)]",
                *(f"  • {passage['text'][:100]}..." for passage in found["passages"][:3])]

    def list_unenhanced(self, entity_type: str | None = None) -> list[dict[str, Any]]:
        """
        List entities that haven't been enhanced yet.

        Background-tiered entities (`background: true`, set by the old import census) are
        skipped: the import keeps the book's whole cast, but a RAG round-trip per
        entity would then cost several times what the playable core costs. They are
        enhanced when they are promoted into play, not up front.

        Args:
            entity_type: Optional filter by type (npc, location, site, plot)

        Returns:
            List of entity dicts with type, name, has_context
        """
        entity_files = {
            "npc": "npcs.json",
            "location": "locations.json",
            "plot": "plots.json",
        }

        # A site is a special case of location
        if entity_type == "site":
            entity_files = {"location": "locations.json"}
        elif entity_type:
            entity_files = {entity_type: entity_files.get(entity_type)}

        unenhanced = []

        for etype, filename in entity_files.items():
            if not filename:
                continue
            data = self.json_ops.load_json(filename)
            if not isinstance(data, dict):
                continue

            for name, entity_data in data.items():
                if not isinstance(entity_data, dict) or entity_data.get("background"):
                    continue
                if not (entity_data.get("enhanced")
                        or (entity_data.get("source") or {}).get("enhanced_at")):
                    actual_type = etype
                    if etype == "location" and _is_site(name, data):
                        actual_type = "site"

                    if entity_type == "site" and actual_type != "site":
                        continue

                    unenhanced.append({
                        "type": actual_type,
                        "name": name,
                        "has_context": len(entity_data.get("context", [])) > 0
                    })

        return unenhanced

    # Relevance gate tuning.
    RELEVANCE_FLOOR = 1.0   # max distance for a non-name-bearing passage to be kept
    KEEP_TARGET = 4         # target passages per entity
    LOW_RELEVANCE_WARN_FRACTION = 0.25  # batch warns + exits non-zero at/above this share of total

    @staticmethod
    def _gate_passages(name, aliases, passages, floor=RELEVANCE_FLOOR, keep_target=KEEP_TARGET):
        """Relevance-gate raw passages for one entity.

        - Force-include every passage that literally names the entity or an alias.
        - Fill remaining slots only with passages at/under the similarity floor
          (drop below-floor instead of padding to a fixed N).
        - If nothing names the entity, attach nothing (wrong neighbours are worse
          than a thin sheet).
        - Return (kept_passages_sorted_by_distance, name_match_fraction).

        name_match_fraction = kept passages that name the entity / kept total
        (0.0 and empty kept when nothing names it).
        """
        terms = [t.lower() for t in ([name] + list(aliases or [])) if t]

        def names_entity(p):
            text = (p.get("text") or "").lower()
            return any(term in text for term in terms)

        name_bearing = [p for p in passages if names_entity(p)]
        if not name_bearing:
            return [], 0.0
        others = [p for p in passages if not names_entity(p) and p.get("distance", 99) <= floor]

        # Force-include all name-bearing; fill the rest from floor-passing others.
        fill = max(0, keep_target - len(name_bearing))
        others_sorted = sorted(others, key=lambda p: p.get("distance", 99))
        kept = name_bearing + others_sorted[:fill]
        kept.sort(key=lambda p: p.get("distance", 99))

        frac = (len(name_bearing) / len(kept)) if kept else 0.0
        return kept, frac

    @staticmethod
    def format_batch_summary(result: dict[str, Any]) -> tuple[str, int]:
        """Render the batch summary. Exit 1 at/above LOW_RELEVANCE_WARN_FRACTION of total."""
        enhanced = result.get("enhanced", 0)
        skipped = result.get("skipped", 0)
        low = result.get("low_relevance", 0)
        total = result.get("total", 0) or 0
        names = list(result.get("low_relevance_names") or [])
        frac = (low / total) if total else 0.0
        warn = frac >= EntityEnhancer.LOW_RELEVANCE_WARN_FRACTION

        lines = []
        if warn:
            lines.extend([
                "!" * 40,
                f"WARNING: {low}/{total} ({frac:.0%}) entities had 0 name-bearing passages.",
                f"Nothing attached. Threshold: {EntityEnhancer.LOW_RELEVANCE_WARN_FRACTION:.0%} of total.",
                "!" * 40,
                "",
            ])
        lines.extend([
            f"Enhanced: {enhanced}",
            f"Skipped:  {skipped}",
            f"Low-relevance (0 name-bearing, not attached): {low}",
            f"Total:    {total}",
        ])
        if names:
            lines.append("")
            lines.append("Worst offenders (0 name-bearing):")
            for n in names:
                lines.append(f"  - {n}")
        return "\n".join(lines), (1 if warn else 0)

    def batch_enhance(self, max_entities: int | None = None) -> dict[str, Any]:
        """
        Batch enhance all unenhanced entities, relevance-gated.

        Queries RAG for each entity, force-includes name-bearing passages, drops
        below-floor neighbours, and persists per-passage scores + a name-match
        fraction. Entities with zero name-bearing passages are reported (not
        enhanced) and get nothing attached.

        Returns:
            Dict with counts: enhanced, skipped, low_relevance, total,
            plus low_relevance_names.
        """
        unenhanced = self.list_unenhanced()

        if max_entities:
            unenhanced = unenhanced[:max_entities]

        total = len(unenhanced)
        enhanced = 0
        skipped = 0
        low_relevance = 0
        low_relevance_names: list[str] = []

        print(f"Found {total} unenhanced entities\n")

        for i, entity in enumerate(unenhanced, 1):
            etype = entity['type']
            name = entity['name']

            print(f"[{i}/{total}] {etype}: {name}... ", end="", flush=True)

            # Pull a wider candidate set, then gate.
            passages = self.query_passages(name, etype, n_results=8)

            if not passages:
                print("skipped (no passages)")
                skipped += 1
                continue

            found = self.find_entity(name)
            aliases = (found or {}).get("data", {}).get("aliases", []) if found else []
            kept, frac = self._gate_passages(name, aliases, passages)

            if not kept:
                low_relevance += 1
                low_relevance_names.append(name)
                print("reported (0 name-bearing — nothing attached)")
                continue

            context_texts = [p.get('text', '')[:500] for p in kept if p.get('text')]
            if not context_texts:
                print("skipped (no relevant passages)")
                skipped += 1
                continue

            scores = [round(float(p.get('distance', 0.0)), 4) for p in kept if p.get('text')]
            success = self.apply_enhancements(
                etype, name, context_texts,
                additional_fields={
                    "context_scores": scores,
                    "context_name_match_fraction": round(frac, 3),
                },
            )

            if success:
                print(f"enhanced! (name-match {frac:.0%})")
                enhanced += 1
            else:
                print("failed")
                skipped += 1

        return {
            "enhanced": enhanced,
            "skipped": skipped,
            "low_relevance": low_relevance,
            "low_relevance_names": low_relevance_names,
            "total": total
        }


def build_parser():
    from cli_output import Parser
    kinds = list(ENTITY_QUERIES)
    parser = Parser(
        "gm-enhance.sh", "what the source book says of a person, place or plot on record, and adding it to "
                         "the record. For a campaign made from a book (/import).",
        notes="To search the book for anything else: gm-search.sh \"<question>\".")
    sub = parser.add_subparsers(dest='action')
    p = sub.add_parser('find', help="what is on record under a name, and of which kind")
    p.add_argument('name', help="a person, place or plot")
    p = sub.add_parser('query', help="the book's passages on something on record")
    p.add_argument('name', help="a person, place or plot")
    p.add_argument('--type', choices=kinds, help="what kind to look for, if not the one on record")
    p.add_argument('-n', '--num', type=int, metavar="N", default=10, help="how many at most (10)")
    p = sub.add_parser('apply', help="add passages, or a new description, to a record")
    p.add_argument('name', help="a person, place or plot")
    p.add_argument('--context', action='append', metavar="passage", help="a passage to add")
    p.add_argument('--description', metavar="text", help="the new description")
    p = sub.add_parser('summary', help="a record and the book's passages on it, as JSON")
    p.add_argument('name', help="a person, place or plot")
    p = sub.add_parser('list-unenhanced', help="the records without passages from the book")
    p.add_argument('--type', choices=kinds, help="only this kind")
    p = sub.add_parser('batch', help="add passages to every record without any")
    p.add_argument('-n', '--max', type=int, metavar="N", help="at most so many records")
    p = sub.add_parser('site-check', help="the locations of a site")
    p.add_argument('name', metavar="site", help="the site")
    p = sub.add_parser('scene', help="the book on a place, in a few lines")
    p.add_argument('name', metavar="place", help="a place, or what to look for")
    return parser


def main():
    """CLI interface for entity enhancement."""
    args = build_parser().parse_args()
    enhancer = EntityEnhancer()

    if args.action == 'find':
        result = enhancer.find_entity(args.name)
        if result:
            print(f"Found {result['type'].upper()}: {result['name']}")
            print(json.dumps(result['data'], indent=2))
        else:
            print(f"No entity found matching: {args.name}")
            sys.exit(1)

    elif args.action == 'query':
        # First find the entity to get its type
        entity = enhancer.find_entity(args.name)
        if not entity:
            print(f"No entity found matching: {args.name}")
            sys.exit(1)

        entity_type = args.type or entity['type']
        print(f"Querying passages for {entity_type}: {entity['name']}")

        passages = enhancer.query_passages(entity['name'], entity_type, args.num)

        if passages:
            print(f"\nFound {len(passages)} relevant passages:\n")
            for i, p in enumerate(passages, 1):
                print(f"--- Passage {i} (relevance: {1 - p['distance']:.2f}) ---")
                print(p['text'][:500])
                print()
        else:
            print("No passages found. Is the vector store populated?")

    elif args.action == 'apply':
        entity = enhancer.find_entity(args.name)
        if not entity:
            print(f"No entity found matching: {args.name}")
            sys.exit(1)

        context = args.context or []
        if not context and not args.description:
            print("Provide --context or --description to apply")
            sys.exit(1)

        success = enhancer.apply_enhancements(
            entity['type'],
            entity['name'],
            context,
            args.description
        )
        if not success:
            sys.exit(1)

    elif args.action == 'list-unenhanced':
        unenhanced = enhancer.list_unenhanced(args.type)
        if unenhanced:
            print(f"Unenhanced entities: {len(unenhanced)}\n")
            for e in unenhanced:
                ctx_marker = "[has context]" if e['has_context'] else ""
                print(f"  [{e['type']}] {e['name']} {ctx_marker}")
        else:
            print("All entities have been enhanced!")

    elif args.action == 'summary':
        entity = enhancer.find_entity(args.name)
        if not entity:
            print(f"No entity found matching: {args.name}")
            sys.exit(1)

        print(f"Searching passages for: {entity['name']} ({entity['type']})")
        passages = enhancer.query_passages(entity['name'], entity['type'])

        summary = enhancer.get_enhancement_summary(entity, passages)
        print(json.dumps(summary, indent=2, default=str))

    elif args.action == 'site-check':
        info = enhancer.get_site_info(args.name)
        print(f"Site: {info['site_name']}")
        print(f"Locations: {info['location_count']}")
        if info['locations']:
            for name in info['locations']:
                print(f"  {name}")
        else:
            print("None is laid out yet: the site-architect agent does it.")

    elif args.action == 'scene':
        for line in enhancer.scene_lines(args.name):
            print(line)

    elif args.action == 'batch':
        print("Batch Enhancement")
        print("=" * 40)
        print()

        max_entities = getattr(args, 'max', None)
        result = enhancer.batch_enhance(max_entities)

        print()
        print("=" * 40)
        text, code = EntityEnhancer.format_batch_summary(result)
        print(text)
        if code:
            sys.exit(code)


if __name__ == "__main__":
    main()
