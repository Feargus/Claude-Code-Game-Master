#!/usr/bin/env python3
"""The commands around semantic recall (gm-recall.sh): get its model (embedder.py), see how it
stands, embed what is new (embedding_store.py), stop the helper that keeps the model loaded
(embed_helper.py). Recall itself is gm-note.sh find --like (recall.py)."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from cli_output import Parser, emit_error


def build_parser():
    # Nothing here changes a campaign's records, and setup and embed run for minutes: these
    # commands neither wait for the others nor make them wait.
    parser = Parser(
        "gm-recall.sh", "semantic recall: its model, and what of the campaign it has read.",
        notes='Recall itself: gm-note.sh find --like "<question>".', takes_turns=False)
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("setup", needs_campaign=False, help="get the model and check it (217 MB, once)")
    sub.add_parser("status", needs_campaign=False, help="whether it is ready, and how much is embedded")
    sub.add_parser("embed", help="embed the campaign's new texts now", description=(
        "Embed the campaign's new texts now. A background job does it by itself after each command that "
        "records some."))
    sub.add_parser("stop", needs_campaign=False, help="stop the helper that keeps the model loaded", description=(
        "Stop the helper that keeps the model loaded. It starts by itself when it is needed, and stops "
        "after 30 minutes unused."))
    return parser


def _status() -> int:
    import embed_helper
    from campaign_manager import CampaignManager
    from embedder import get_embedder, status
    from embedding_store import EmbeddingStore
    from rag.vector_store import status_line
    lines = [*status(), *embed_helper.status_lines()]
    campaign = CampaignManager().get_active_campaign_dir()
    if campaign is not None:
        embedder = get_embedder()
        if embedder is None:
            lines.append("This campaign: not embedded (semantic recall is off)")
        else:
            have, waiting = EmbeddingStore(campaign).counts(embedder.name)
            lines.append(f"This campaign: {have} texts embedded, {waiting} waiting")
        lines += filter(None, [status_line(campaign)])
    print("\n".join(lines))
    return 0


def _embed() -> int:
    from campaign_manager import CampaignManager
    from embedder import get_embedder
    from embedding_store import EmbeddingStore
    embedder = get_embedder()
    if embedder is None:
        return emit_error("Semantic recall isn't installed: bash tools/gm-recall.sh status")
    start = time.time()
    done = EmbeddingStore(CampaignManager().get_active_campaign_dir()).update(
        embedder, progress=lambda n, total: print(f"\r  {n}/{total}", end="", flush=True))
    print(f"\n[SUCCESS] Embedded {done} texts in {time.time() - start:.0f} s." if done else
          "[SUCCESS] Everything is embedded already.")
    return 0


def main() -> int:
    import embed_helper
    from embedder import EmbedderError, packages_missing, setup
    action = build_parser().parse_args().action
    try:
        if action == "status":
            return _status()
        if action == "embed":
            return _embed()
        if action == "stop":
            print("[SUCCESS] The helper stopped." if embed_helper.stop() else "The helper wasn't running.")
            return 0
        for line in setup():
            print(line)
        print("[SUCCESS] The model files are ready; the packages still need: uv sync" if packages_missing()
              else "[SUCCESS] The model is ready.")
        return 0
    except EmbedderError as error:
        return emit_error(error)


if __name__ == "__main__":
    sys.exit(main())
