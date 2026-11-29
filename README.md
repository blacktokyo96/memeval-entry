# Memory retrieval for memeval

A retrieval program for the memeval bounty: given one case (a small memory
of events plus a query), it returns the event ids that are evidence for the
query, or `[]` when nothing in the case supports it.

## How it works

1. **Eligibility first.** Only events the rules allow as evidence are ever
   ranked: the asking user's own events, not superseded or archived, not
   resolved, not open questions, not pinned, not `user:universal` in scope,
   and sharing a scope domain with the query. This is memeval's own
   gold-eligibility rule, not tuning.
2. **BM25 ranking** (k1=1.5, b=0.75, same tokenization and stopwords as
   memeval's baseline) over the eligible events, on content plus each
   event's canonical name and aliases. Non-gold ids cost nothing under the
   pass rule, so the ranking optimizes recall.
3. **Guarded fuzzy matching.** A query term may match a vocabulary token by
   prefix (one is a prefix of the other, the shorter at least 60% of the
   longer and not itself a word used in the case's prose) or by a single
   Damerau edit for terms of length 6 or more, including a transposed
   prefix. The guards matter: "mango" is not "mongo", "connection" is not
   "collection", "auth" is not "authentication".
4. **Supersession propagation.** A superseded belief's relevance flows to
   the live head of its chain, so a query using the old wording still finds
   the current version of the belief.
5. **Abstention.** The ranked list is returned only when one of the three
   best candidates is supported: it matches a query term in its own
   identity (canonical name or aliases), and, when the query names exactly
   one person or thing, it mentions that name. A lone content-word match
   ("go" in "Go-style...", "open" in "fails open") is not evidence. A query
   asking for open questions returns `[]`: open questions are never gold.

## Running it

The grader runs `python3 -P -s main.py` with one case mounted at `/input`
and expects `/output/<id>.out`. Locally:

```
mkdir -p out && MAKEFUN_INPUT_DIR=<dir with one .in file> MAKEFUN_OUTPUT_DIR=out python3 main.py
```

Standard library only, no network, deterministic (fixed tie-breaks, no
clock, no randomness). Worst dev-case wall time ~0.15 s against the 0.9 s
cap.
