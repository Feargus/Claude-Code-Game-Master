#!/usr/bin/env python3
"""Recall by meaning: facts ranked by how close they are to a question.

`gm-note.sh find --like "<question>"` (docs/modules/campaign-memory.md). The ranking:

- **Who knows it is a hard filter** (`--held-by`, `--hidden`, `--secret`, `--truth`,
  `--text`, `--since`/`--until`): those are recorded, not guessed.
- **What comes from matching words is a bonus, never a filter.** `about` and `at`
  are found by names in the text, and plots are linked by hand, so all three can
  be missing ("the clown came back" isn't linked to Pagliacci). With `--like`,
  `--about`, `--at` and `--plot` raise a fact's score instead of excluding it.
- **Near-misses are shown:** facts that would rank among the shown ones but a hard
  filter removed are named by id, with the reason, so a gap in the data shows.

The score: similarity to the question (−1 … 1), plus 0.10 when the fact is about
someone or something given with `--about`, 0.05 when it happened at `--at`, 0.05
when it belongs to `--plot`, and up to 0.05 for recency (the newest fact, fading
to nothing over the last 50). The numbers are first guesses, to tune in play.

- **The question is asked without the character's name** (and aliases): nearly every
  fact names them, so the name only drowns the rest.
- **A question that reads like one person** by their sheet ("the ripperdoc"), when
  no `--about` is given, ranks that person's facts higher, as `--about` would; the
  output says so.
- **Attitudes are left out**: their text is only adjectives.
- **The output shows each score**, which compares only within one question, and
  marks a clear drop after the top results.

Without semantic recall installed (embedder.py), a question is refused, saying how
to install it.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

ABOUT_BONUS, AT_BONUS, PLOT_BONUS, RECENCY_BONUS, RECENCY_SPAN = 0.10, 0.05, 0.05, 0.05, 50
EMBED_AT_ONCE = 10      # facts not embedded yet that a query embeds itself; the rest count as average
NEAR_MISSES = 3
# Measured on the Neon Sump playtest (2026-11-29), five questions: scores don't compare
# between questions (right facts at 0.38-0.44 for one, wrong ones at 0.51-0.57 for
# another), but a clear match stands out from the rest of its own list (0.76, then 0.65;
# 0.60, then 0.47). A role finds its person among the sheets ("has met a preacher
# before?": Brother Aurelio 0.38, the next 0.25; "the ripperdoc": Doc Sol 0.53, next
# 0.32), and of eight questions about no one, none had a person at 0.35 and 0.08 ahead.
# First guesses.
SCORE_GAP = 0.08        # a drop this big after the top results is marked
PERSON_FLOOR, PERSON_LEAD = 0.35, 0.08   # a question read as about one person


import facts as fact_file  # noqa: E402 (after the path line above, like every lib import)
import sites  # noqa: E402

_number = fact_file.number


# ---------- similarity by meaning ----------

def _prepared(campaign_dir, question: str, needs: str = "asking by meaning"):
    """(embedder, stored vectors, the question's vector). Raises EmbedderError when
    semantic recall isn't installed (or is off: GM_EMBEDDER=off)."""
    from embedder import EmbedderError, require_embedder
    from embedding_store import EmbeddingStore
    embedder = require_embedder(needs)
    if embedder is None:
        raise EmbedderError(f"Semantic recall is off (GM_EMBEDDER=off), and {needs} needs it.")
    return embedder, EmbeddingStore(campaign_dir).vectors(embedder.name), embedder.query(question)


def similarities(question: str, facts: list[dict], prepared) -> tuple[dict, int]:
    """({fact id: similarity}, how many weren't embedded yet); `prepared` from
    _prepared."""
    embedder, stored, q = prepared
    sims, missing = {}, []
    for f in facts:
        v = stored.get(f"fact:{f['id']}")
        if v is None:
            missing.append(f)
        else:
            sims[f["id"]] = float(v @ q)
    for f in missing[:EMBED_AT_ONCE]:          # just recorded: embed it here (not saved:
        sims[f["id"]] = float(embedder.document(f["fact"]) @ q)    # the background job does)
    rest = missing[EMBED_AT_ONCE:]
    if rest:
        average = sum(sims.values()) / len(sims) if sims else 0.0
        for f in rest:
            sims[f["id"]] = average
    return sims, len(rest)


# ---------- the question ----------

def without_character(json_ops, question: str) -> tuple[str, str]:
    """(the question without the character's name and aliases, the name left out or
    ''): nearly every fact names the character, so the name only drowns the rest
    ("has Rook met a preacher before?" found every fact about Rook)."""
    import sheet as sheet_mod
    character = json_ops.load_json("character.json") or {}
    names = sorted({n for n in [sheet_mod.name(character), *sheet_mod.aliases(character)] if n},
                   key=len, reverse=True)
    asked = question
    for name in names:
        asked = re.sub(rf"\b{re.escape(name)}(?:'s|\u2019s)?\b", " ", asked, flags=re.IGNORECASE)
    asked = " ".join(asked.split())
    if asked == " ".join(question.split()) or not re.search(r"\w", asked):
        return question, ""
    return asked, sheet_mod.name(character)


def reads_like_person(prepared) -> str:
    """The person a question reads like, by their sheet ("the ripperdoc": Doc Sol),
    when one leads clearly (PERSON_FLOOR, PERSON_LEAD); else ''."""
    _, stored, q = prepared
    ranked = sorted(((float(v @ q), k) for k, v in stored.items() if k.startswith("npc:")),
                    reverse=True)
    if not ranked or ranked[0][0] < PERSON_FLOOR:
        return ""
    if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < PERSON_LEAD:
        return ""
    return ranked[0][1]


# ---------- the ranking ----------

def _bonus(fact: dict, abouts, place, plot_key, newest: int) -> float:
    bonus = 0.0
    if abouts and set(abouts) & set(fact.get("about") or []):
        bonus += ABOUT_BONUS
    if place and sites.at(fact.get("at") or "", place):
        bonus += AT_BONUS
    if plot_key and plot_key in (fact.get("plots") or []):
        bonus += PLOT_BONUS
    age = newest - _number(fact)
    if 0 <= age < RECENCY_SPAN:
        bonus += RECENCY_BONUS * (1 - age / RECENCY_SPAN)
    return bonus


REASONS = {"held_by": "not held by {v}", "hidden": "the character knows it",
           "secret": "someone knows it", "truth": "not {v}",
           "text": "lacks the words of --text", "since": "before {v}", "until": "after {v}"}


def _why_out(notes, fact: dict, hard: dict) -> str:
    """Which hard filter removed a fact, in a few words."""
    for name, value in hard.items():
        if value and fact["id"] not in {f["id"] for f in notes.find(**{name: value})}:
            shown = ", ".join(value) if isinstance(value, list) else value
            return REASONS[name].format(v=shown)
    return "filtered"


def find_like(notes, question: str, limit: int = 10, held_by=None, about=None, secret=False,
              hidden=False, truth=None, text=None, at=None, since=None,
              until=None, plot=None) -> dict:
    """{"facts": ranked facts (each with "score"), "near_misses": [(id, reason)],
    "not_embedded": n, ...}. Raises ValueError for an unknown id, as find does, and
    EmbedderError without semantic recall."""
    hard = {"held_by": held_by, "secret": secret, "hidden": hidden, "truth": truth,
            "text": text, "since": since, "until": until}
    allowed = notes.find(**hard)              # resolves and checks the hard filters
    # The soft ones, resolved the same way find does (an unknown name is still an error).
    from world_ids import WorldIds
    ids = WorldIds(notes.json_ops)
    abouts, errors = ids.resolve_all(about)
    place = None
    if at:
        place, error = ids.resolve_as(at, ("location",))
        errors += [error] if error else []
    plot_key = ""
    if plot:
        from plot_manager import resolve_plots
        keys, more = resolve_plots(notes.json_ops, [plot])
        errors += more
        plot_key = keys[0] if keys else ""
    if errors:
        raise ValueError("; ".join(errors))

    # An attitude is only its adjectives ("grim, listening"): it matches any vague
    # question, and the cards show it anyway.
    everything = [f for f in notes.find() if not f.get("attitude")]
    allowed = [f for f in allowed if not f.get("attitude")]
    newest = max((_number(f) for f in everything), default=0)
    asked, dropped = without_character(notes.json_ops, question)
    prepared = _prepared(notes.campaign_dir, asked)
    scores, not_embedded = similarities(asked, everything, prepared)
    read_as = "" if abouts else reads_like_person(prepared)
    if read_as:
        abouts = [read_as]
    ranked_all = sorted(everything, key=lambda f: -(scores.get(f["id"], 0.0) + _bonus(
        f, abouts, place, plot_key, newest)))
    allowed_ids = {f["id"] for f in allowed}
    by_id = {f["id"]: f for f in allowed}      # find marks public matches; keep its copies
    shown = [dict(by_id[f["id"]], score=round(scores.get(f["id"], 0.0)
                                               + _bonus(f, abouts, place, plot_key, newest), 3))
             for f in ranked_all if f["id"] in allowed_ids][:limit or None]
    cutoff = shown[-1]["score"] if shown else float("inf")
    near = []
    if any(hard.values()):
        for f in ranked_all:
            score = scores.get(f["id"], 0.0) + _bonus(f, abouts, place, plot_key, newest)
            if score < cutoff or len(near) >= NEAR_MISSES:
                break
            if f["id"] not in allowed_ids:
                near.append((f["id"], _why_out(notes, f, hard)))
    return {"facts": shown, "near_misses": near, "not_embedded": not_embedded,
            "total": len(allowed), "without": dropped, "read_as": read_as}


def print_found(result: dict, fact_line) -> None:
    """Each fact with its score, best first; the scores compare within this question
    only, and a clear drop after the top results is marked (SCORE_GAP)."""
    print("Facts ranked by meaning, best first (a score compares only within this question):")
    if result.get("without"):
        print(f"  (asked without {result['without']}'s name, which nearly every fact has)")
    if result.get("read_as"):
        print(f"  (read as about {result['read_as']}: their facts rank higher; "
              f"--about \"<who>\" to say whom)")
    facts = result["facts"]
    drop = next((i for i in range(len(facts) - 1)
                 if facts[i]["score"] - facts[i + 1]["score"] >= SCORE_GAP), None)
    for i, f in enumerate(facts):
        print(f"{f['score']:.2f} {fact_line(f)}")
        if i == drop:
            print("— a clear drop: the rest score lower —")
    if not result["facts"]:
        print("No facts match.")
    more = result["total"] - len(result["facts"])
    if more > 0:
        print(f"+{more} more, ranked lower (--limit 0 for all)")
    if result["near_misses"]:
        print("Close by meaning, but filtered out: " + ", ".join(
            f"{fid} ({why})" for fid, why in result["near_misses"]))
    if result["not_embedded"]:
        print(f"({result['not_embedded']} facts are not embedded yet and count as average: "
              f"bash tools/gm-recall.sh embed)")


# ---------- a new plot: which recorded facts look part of it ----------

SUGGESTING = "suggesting the facts of a new plot"


def suggest_for_plot(notes, plot_key: str, limit: int = 3) -> list[dict]:
    """The facts not in the plot that are closest in meaning to what it is about,
    best first, for the GM to link: those that reach recall_notes.PLOT_NOTE (the
    score a recorded fact needs to be offered a plot), at most `limit`. Facts about
    the people and places it involves get the --about bonus. Raises EmbedderError
    without semantic recall; none with GM_EMBEDDER=off (tests without vectors)."""
    from embedder import require_embedder
    facts = [f for f in notes.find() if not f.get("attitude")
             and plot_key not in (f.get("plots") or [])]
    if not facts or require_embedder(SUGGESTING) is None:
        return []
    plot = (notes.json_ops.load_json("plots.json") or {}).get(plot_key) or {}
    from embedding_store import plot_text
    text = plot_text(plot_key, plot)
    scores, _ = similarities(text, facts, _prepared(notes.campaign_dir, text, SUGGESTING))
    involved = set(plot.get("involves") or [])

    def score(f):
        return scores.get(f["id"], 0.0) + (ABOUT_BONUS if involved & set(f.get("about") or []) else 0)
    from recall_notes import PLOT_NOTE
    return sorted((f for f in facts if score(f) >= PLOT_NOTE), key=score, reverse=True)[:limit]


# ---------- a new person or place: someone like this exists already ----------

SAME_MEANING = 0.70     # measured 2026-11-15: a person re-described scored 0.63-0.74
                        # against the original; different people at most 0.65, typically 0.37.
                        # Raised from 0.60 after the carnaval playtest (2026-11-20), where both
                        # refusals were wrong (0.62, 0.67); watch for doubles that now get through.
SAME_SITE_MEANING = 0.75  # Tithonus: the rooms of one site, plainly different, 0.62-0.72 against
                          # each other (they share where they are and what they are like); a
                          # first guess above them


def close_in_meaning(json_ops, kind: str, text: str, among=None, needed=None):
    """(name, similarity) of the existing person or place (`kind` "npc" or
    "location") closest in meaning to `text` that reaches `needed(name)`
    (SAME_MEANING if not given), among the names `among` keeps (all if not given);
    else None. Only once play has begun (the opening has run): building a world makes
    many records at once, and each check loads the model (about 7 s). Raises
    EmbedderError without semantic recall; with GM_EMBEDDER=off (tests without
    vectors) nothing is checked."""
    if not (json_ops.load_json("campaign-overview.json") or {}).get("opened"):
        return None
    from embedder import require_embedder
    from embedding_store import EmbeddingStore, location_text, npc_text
    embedder = require_embedder(f"comparing a new {'person' if kind == 'npc' else 'place'} "
                                f"with those recorded")
    if embedder is None:
        return None
    records = json_ops.load_json("npcs.json" if kind == "npc" else "locations.json") or {}
    if not records:
        return None
    stored = EmbeddingStore(json_ops.world_state_dir).vectors(embedder.name)
    new = embedder.document(text)
    best, inline = None, 0
    for name, record in records.items():
        if not isinstance(record, dict) or (among is not None and not among(name)):
            continue
        v = stored.get(f"{kind}:{name}")
        if v is None and inline < EMBED_AT_ONCE:
            inline += 1
            v = embedder.document(npc_text(name, record) if kind == "npc" else
                                  location_text(name, record))
        if v is not None:
            sim = float(v @ new)
            if sim >= (needed(name) if needed else SAME_MEANING) and (best is None or sim > best[1]):
                best = (name, sim)
    return best


def meaning_refusal(kind: str, new: str, hit) -> str:
    what, tool = ("person", "gm-npc.sh show") if kind == "npc" else ("place", "gm-location.sh show")
    alias = "gm-npc.sh alias" if kind == "npc" else "gm-location.sh alias"
    who = "who" if kind == "npc" else "which"
    return (f"'{new}' reads like {hit[0]}, {who} exists already (closeness {hit[1]:.2f}). The same "
            f"{what} under two names splits what is known about them, so this is refused: look "
            f"at bash tools/{tool} \"{hit[0]}\". If it is the same {what}, give it the new name "
            f"as an alias ({alias}). If it really is another {what}, add --another.")


# ---------- the scene: what the cards and the brief rank by ----------

class SceneRanker:
    """Ranks facts by how well they fit the scene, with no model loaded: the query
    is the average of vectors that exist already: the
    place's description, the last 3 facts recorded here, and the sentence of each
    open plot that involves the place or someone in the scene (a site: the site or one
    of its locations, sites.py). The score adds the
    same bonuses as find --like, with "here" meaning the place and the people in
    the scene. Without vectors (semantic recall off, or not embedded yet), the
    bonuses and recency alone decide: the place's and the people's own facts first,
    newest first among them."""

    def __init__(self, json_ops, location: str, present=()):
        from embedder import get_embedder
        from embedding_store import EmbeddingStore
        embedder = get_embedder()
        self.vectors = (EmbeddingStore(json_ops.world_state_dir).vectors(embedder.name)
                        if embedder else {})
        everything = [f for f in fact_file.load(json_ops) if f.get("id")]
        self.newest = max((_number(f) for f in everything), default=0)
        self.place = f"location:{location}" if location else ""
        self.here = {self.place} | {f"npc:{n}" for n in present} - {""}
        plots = json_ops.load_json("plots.json") or {}
        self.plots_here = {k for k, p in plots.items() if isinstance(p, dict)
                           and p.get("status", "open") == "open"
                           and any(self._here(i) for i in p.get("involves") or [])}
        parts = [self.vectors.get(self.place)]
        recent_here = sorted((f for f in everything if self.place and sites.at(f.get("at") or "",
                                                                                self.place)),
                             key=_number, reverse=True)[:3]
        parts += [self.vectors.get(f"fact:{f['id']}") for f in recent_here]
        parts += [self.vectors.get(f"plot:{k}") for k in sorted(self.plots_here)]
        parts = [v for v in parts if v is not None]
        self.query = None
        if parts:
            import numpy as np
            q = np.mean(parts, axis=0)
            self.query = q / (np.linalg.norm(q) or 1)
        self._sims = None

    def _similarity(self, fact: dict) -> float:
        if self.query is None:
            return 0.0
        if self._sims is None:
            self._sims = {k: float(v @ self.query) for k, v in self.vectors.items()
                          if k.startswith("fact:")}
            self._average = sum(self._sims.values()) / len(self._sims) if self._sims else 0.0
        return self._sims.get(f"fact:{fact.get('id')}", self._average)

    def _here(self, cid: str) -> bool:
        """Whether an id is here: the place (a site: any of its locations, sites.py)
        or someone in the scene."""
        return cid in self.here or (bool(self.place) and str(cid).startswith("location:")
                                    and sites.at(cid, self.place))

    def score(self, fact: dict) -> float:
        bonus = 0.0
        if any(self._here(a) for a in fact.get("about") or []):
            bonus += ABOUT_BONUS
        if self.place and sites.at(fact.get("at") or "", self.place):
            bonus += AT_BONUS
        if self.plots_here & set(fact.get("plots") or []):
            bonus += PLOT_BONUS
        age = self.newest - _number(fact)
        if 0 <= age < RECENCY_SPAN:
            bonus += RECENCY_BONUS * (1 - age / RECENCY_SPAN)
        return self._similarity(fact) + bonus

    def rank(self, facts: list[dict]) -> list[dict]:
        """Best fit first; newest first on a tie."""
        return sorted(facts, key=lambda f: (-self.score(f), -_number(f)))

