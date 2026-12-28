"""The facts file: one list of facts, in the order they were recorded.

`facts.json` in a campaign's folder is a plain list; a fact's id ("f12") counts
them up, so the list is in id order. Every script that reads or writes the facts
goes through this module, which imports only json_ops.py, so each can import it
at the top. A file that isn't such a list is refused.

`removed-facts.json` holds the facts the GM removed (`gm-note.sh remove`), each
with when it was removed. Nothing reads them in play; they keep their ids, so an
id is never given twice.

Recording facts and looking them up is note_manager.py (`gm-note.sh`).
"""

from typing import Any

from json_ops import JsonFileError

FILE = "facts.json"
REMOVED = "removed-facts.json"
SEAL = "[SEALED]"


class FactsError(JsonFileError):
    """A facts file that can't be used. The message says why. Like any file that
    can't be read, it stops the command with one plain message (json_ops.py)."""


def as_list(data: Any, where: str = FILE) -> list[dict[str, Any]]:
    """The content of a facts file as its list of facts. An empty file's content
    ({} or nothing) is no facts; anything else but a list raises FactsError."""
    if not data:
        return []
    if isinstance(data, list):
        return data
    raise FactsError(
        f"{where} is not a list of facts, so it can't be read.")


def seen_through(version: dict[str, Any], facts: list[dict[str, Any]], who) -> bool:
    """A wrong or partial version whose truth one of `who` (ids) holds too: they told it,
    or have learned better since."""
    truth = by_id(facts, version.get("version_of") or "") or {}
    return bool({*who, "public"} & set(truth.get("holders") or []))


def is_state(fact: dict[str, Any]) -> bool:
    """How someone regards another (`attitude`) or what they are after now (`aim`), of which
    the newest counts: shown with the person, never listed among what is known."""
    return bool(fact.get("attitude") or fact.get("aim"))


def shown(fact: dict[str, Any]) -> str:
    """A fact's text as the GM may read it. What an agent recorded for its own side is
    `sealed`: the GM sees who knows it and where it happened, not what it is, so nothing can
    slip out. It opens when the character learns it or it becomes common talk, or by
    `gm-note.sh open`, when the character is about to find it out."""
    return SEAL if fact.get("sealed") else str(fact.get("fact", ""))


def load(json_ops) -> list[dict[str, Any]]:
    """Every fact, oldest first. `json_ops` is a JsonOperations on the campaign's folder."""
    return as_list(json_ops.load_json(FILE, default=[]), str(json_ops.world_state_dir / FILE))


def save(json_ops, facts: list[dict[str, Any]]) -> None:
    json_ops.save_json(FILE, facts)


def number(fact: dict[str, Any]) -> int:
    """The number in a fact's id: 12 for "f12"; 0 for a fact without a usable id."""
    digits = str(fact.get("id", ""))[1:]
    return int(digits) if digits.isdigit() else 0


def newest(json_ops) -> int:
    """The number of the newest fact, 0 without any: what is recorded from now on has a higher one."""
    return max((number(f) for f in load(json_ops)), default=0)


def newest_first(facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(facts, key=number, reverse=True)


def since(json_ops, after: int | None, site: str) -> list[dict[str, Any]]:
    """What has happened at a site since the fact with that number (a scene's `after`: the newest when it
    began), as the GM may read it; nothing without a number."""
    import sites
    return [f for f in load(json_ops) if after is not None and number(f) > after and f.get("at")
            and sites.at(f["at"], sites.site_of(site)) and not f.get("sealed") and not is_state(f)]


def by_id(facts: list[dict[str, Any]], fact_id: str) -> dict[str, Any] | None:
    """The fact with this id, or None."""
    return next((f for f in facts if f.get("id") == fact_id), None)


def load_removed(json_ops) -> list[dict[str, Any]]:
    """The facts the GM removed, oldest removal first."""
    value = json_ops.load_json(REMOVED, default=[])
    return value if isinstance(value, list) else []


def save_removed(json_ops, removed: list[dict[str, Any]]) -> None:
    json_ops.save_json(REMOVED, removed)


def next_id(facts: list[dict[str, Any]], removed=()) -> str:
    """The id the next fact gets: one past every fact recorded, removed ones too."""
    return f"f{max((number(f) for f in list(facts) + list(removed)), default=0) + 1}"
