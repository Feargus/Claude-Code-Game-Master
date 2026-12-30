# Recall by meaning

The records are searched by what they mean, not only by their words: "have we met a clown?" finds
"Pagliacci took off his makeup and wept". A small language model on your own computer does it, and
nothing leaves the machine. The game doesn't run without it.

## A question

`gm-note.sh find --like "<question>"` ranks the facts by how close they are to the question
(`lib/recall.py`).

- **Who knows it is strict.** Asked for what Tod knows, it shows nothing that Tod doesn't know.
- **Whom or what it is about only helps.** Those links are made from names in the text, and one can be
  missing. So a fact about the right person ranks higher, and the others stay in.
- **What fell out is named.** If a fact would have ranked high but isn't known to the person asked about, the
  output says so, so that a gap in the records shows.

The score only compares facts within one question. In a campaign from a book, [the book](rag-stack.md) is
searched in the same way.

## What it notices by itself

Whenever a fact is recorded, it is compared with everything that could go with it (`lib/recall_notes.py`),
and the output says what to check:

| Compared with | What happens |
|---|---|
| the plots | if it clearly belongs to one, it is put there at once, with the command to undo it; if it may, the plot is suggested |
| the people | the same for somebody it seems to be about, though it doesn't name them |
| what waits for a fact | the consequence it may set off is named; the GM decides |
| what is still to come | something may just have happened early, and shouldn't happen twice |
| earlier facts | it may repeat one: then the earlier one is told to whoever learns it now |
| the cases of the world's own rules | the closest one is named, so that the rule is judged alike |

A new person or place that reads like one on record is refused, unless the GM says that it really is
another. A new event is compared with those that already wait.

How close is close enough was measured in play and stands with each number in the code. Every comparison
worth a look is written into the campaign's `recall-check.log`, so that the numbers can be corrected.

## How it runs

- **The model** (`lib/embedder.py`) is Google's EmbeddingGemma-300m in its 4-bit form on ONNX Runtime, without PyTorch:
  small enough for a Raspberry Pi. It lies in `models/`, or in the folder that `GM_MODELS_DIR` names.
- **A helper** (`lib/embed_helper.py`) keeps it loaded, so that a question takes about a second instead of seven. It
  starts when it is needed, and stops by itself after half an hour without work. It opens no network port: it
  listens on a socket in a folder in memory.
- **Each text becomes a list of numbers,** kept in the campaign's `embeddings.npz`. The file can be deleted: it is
  made again. A new fact is done at once, a new description or plot in the background.
- **It takes** about half a gigabyte of memory while the helper or a background job runs.

`install.sh` sets all of it up. By hand:

```bash
uv sync                             # the Python packages, about 220 MB
bash tools/gm-recall.sh setup       # the model, 217 MB: downloaded once, and checked
bash tools/gm-recall.sh status      # is it ready, and how much of the campaign is done
bash tools/gm-recall.sh stop        # ends the helper at once
```

On a machine that runs from a memory card, point the caches of `uv` (`UV_CACHE_DIR`) and the model at a disk.

## Related

- [What the GM is shown](scene-context.md): the cards choose their facts by meaning too
- [Names and ids](entity-graph.md): the links made from names
