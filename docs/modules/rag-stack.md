# Book search

A campaign made from a book (`/import`) looks things up in it by meaning, with the model of the
facts' [recall](campaign-memory.md). In a campaign without a book these commands are refused:

| Command | What it gives |
|---|---|
| `gm-search.sh "<question>"` | the passages closest to a question |
| `gm-lore.sh "<place>"` | the chapter that fits a place, and how it begins (`--full`: all of it) |

The book also speaks up by itself: at the end of a person's sheet (`gm-npc.sh show`), in the
brief about the place the party is at, and on the first visit to a place, with its chapter.

## The pieces and their index

`gm-extract.sh prepare` takes the text out of the document, keeps it whole
(`source/current-document.txt`), cuts it into pieces of at most 1,500 characters (at headings,
else between paragraphs, lines or sentences), and stores them in seconds
(`vectors/chunks.json`). The model reads at most 512 tokens per text, so the end of a longer
piece would never be found. A background job
(`vector_store.index_job`: one at a time, a lock) embeds the pieces into `vectors/book.npz`,
saving every 10, so it resumes where it stopped. About 4 s per piece on a Raspberry Pi 4: 15 to
30 minutes for a novel (*The Hound of the Baskervilles*, 373,000 characters, has about 300
pieces), longer for a big module.

A file that gives no text is refused before anything is made: a damaged one, Word's old `.doc`,
a scan without text, another kind of file (`lib/content_extractor.py`).

- **Nothing uses a half-done index.** `/import` waits for it (`gm-extract.sh wait`, up to 9
  minutes a call, run again while it says so), and whatever reads the book refuses it with what
  to do (`CampaignVectorStore.not_ready`).
- **A book is indexed once.** The finished index is kept in `world-state/book-index/<key>/` (the
  key: the book's text and how it is cut; not in git), and a later campaign from the same book
  copies it in seconds.
- **There is no database.** A question is compared with every piece directly, a few thousand in
  milliseconds. Pieces are embedded as documents and questions as queries, the model's own
  prompts; distances are cosine distances, 1 − similarity.

## The chapter of a place

The Loremaster (`lib/loremaster.py`, `gm-lore.sh`) lets the 12 pieces closest to a place vote for
the chapters they lie in, each with its similarity. So the chapters need no index of their own,
and one longer than the model reads is no problem. On the test book, "the swamp where ponies sink"
finds Chapter 7, with the pony in the Grimpen Mire.

What was found is kept for each place, with the beginning of the chapter
(`loremaster-cache.json`): a later visit costs nothing, and `--important` looks again. `--full`
reads the whole chapter from the book's text.

## Related

- [A new campaign](../flows/new-campaign.md#with-a-book): what `/import` does before and after
- [Scene context](scene-context.md): what else the GM is shown
