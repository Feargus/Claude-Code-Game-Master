"""The commands around semantic recall (gm-recall.sh): get its model (embedder.py), see how it
stands, embed what is new (embedding_store.py), stop the helper that keeps the model loaded
(embed_helper.py). Recall itself is gm-note.sh find --like (recall.py)."""

import time

from cli_output import Parser


def build_parser():
    # Nothing here changes a campaign's records, and setup and embed run for minutes: these
    # commands neither wait for the others nor make them wait.
    parser = Parser(
        "gm-recall.sh", "semantic recall: its model, and what of the campaign it has read.",
        notes='Recall itself: gm-note.sh find --like "<question>".', takes_turns=False)
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("setup", run=_cmd_setup, needs_campaign=False, help="get the model and check it (217 MB, once)")
    sub.add_parser("status", run=_cmd_status, needs_campaign=False, help="whether it is ready, and how much is embedded")
    sub.add_parser("embed", run=_cmd_embed, help="embed the campaign's new texts now", description=(
        "Embed the campaign's new texts now. A background job does it by itself after each command that "
        "records some."))
    sub.add_parser("stop", run=_cmd_stop, needs_campaign=False, help="stop the helper that keeps the model loaded", description=(
        "Stop the helper that keeps the model loaded. It starts by itself when it is needed, and stops "
        "after 30 minutes unused."))
    return parser


def _cmd_status(_args) -> None:
    import embed_helper
    from campaign_manager import CampaignManager
    from embedder import model_name, status
    from embedding_store import EmbeddingStore
    from rag.vector_store import status_line
    lines = [*status(), *embed_helper.status_lines()]
    campaign = CampaignManager().get_active_campaign_dir()
    if campaign is not None:
        have, waiting = EmbeddingStore(campaign).counts(model_name())
        lines.append(f"This campaign: {have} texts embedded, {waiting} waiting")
        lines += filter(None, [status_line(campaign)])
    print("\n".join(lines))


def _cmd_embed(_args) -> None:
    from campaign_manager import CampaignManager
    from embedder import get_embedder
    from embedding_store import EmbeddingStore
    start = time.time()
    done = EmbeddingStore(CampaignManager().get_active_campaign_dir()).update(
        get_embedder(), progress=lambda n, total: print(f"\r  {n}/{total}", end="", flush=True))
    print(f"\n[SUCCESS] Embedded {done} texts in {time.time() - start:.0f} s." if done else
          "[SUCCESS] Everything is embedded already.")


def _cmd_setup(_args) -> None:
    from embedder import packages_missing, setup
    for line in setup():
        print(line)
    print("[SUCCESS] The model files are ready; the packages still need: uv sync" if packages_missing()
          else "[SUCCESS] The model is ready.")


def _cmd_stop(_args) -> None:
    import embed_helper
    print("[SUCCESS] The helper stopped." if embed_helper.stop() else "The helper wasn't running.")
