"""The log of why each consequence fired (gm-consequence.sh log)."""

import json
from pathlib import Path

from lib.consequence_manager import ConsequenceManager


def _path(tithonus):
    return Path(tithonus) / "campaigns" / "tithonus" / "consequences.json"


def test_firing_is_logged_with_its_reason(tithonus):
    cm = ConsequenceManager(tithonus)
    cm.tick({"location": "The Keel#Scrubber Plant", "present_npcs": []})
    rec = next(p for p in cm.get_provenance() if p["id"] == "c61")
    assert rec["reason"] and rec["fired_at"]
    stored = json.loads(_path(tithonus).read_text(encoding="utf-8"))
    waiting = next(c for c in stored["active"] if c["id"] == "c61")
    assert waiting["fired"]["reason"] == rec["reason"]          # the consequence says so too
