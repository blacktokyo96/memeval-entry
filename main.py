#!/usr/bin/env python3
"""Memory retrieval for the memeval bounty.

One case per run: read /input/<id>.in ({"events": [...], "request": {...}}),
write the ranked evidence ids as a JSON array to /output/<id>.out, or [] when
nothing supports the query. Standard library only, no network, deterministic.

Method: memeval's own eligibility rule first (who may ever be cited), then
BM25 over the eligible events. Non-gold ids cost nothing under the pass rule,
so this ranks by recall; the abstention step decides when to answer [].
"""

import json
import math
import os
import re
import sys

# Same stopwords as memeval's built-in baseline.
STOP = set(
    "a an the is are was were be been to of for from in on at and or as by "
    "with my me i we our you your it this that these those how what why when "
    "where should would can could do does did about any all so use using us "
    "its into has have had tell give please".split()
)
TOKEN_RE = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]")


def stem(tok):
    """Light suffix strip, applied identically to query and doc tokens."""
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 4 and tok.endswith("ing"):
        return tok[:-3]
    if len(tok) > 4 and tok.endswith("ed"):
        return tok[:-2]
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith(("ss", "us")):
        return tok[:-1]
    return tok


def tokens(text):
    """Lowercase word tokens, stopwords removed. CJK chars are own tokens."""
    text = text.replace("\u0130", "i\u0307")
    return [stem(t) for t in TOKEN_RE.findall(text.lower()) if t not in STOP]


def raw_tokens(text):
    """Unstemmed lowercase word tokens (for the prefix guard: a shorter form
    that is itself a word used in the case must not match a longer word)."""
    text = text.replace("\u0130", "i\u0307")
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOP]


def name_forms(texts):
    """Terms the case itself writes as names: capitalized mid-sentence, so
    sentence-initial capitals ("Chapter" at a sentence start) and emphasis
    ("NOT") do not count. A query term is a name the query asks about when
    it appears here ("Mara", "Redis", "Kubernetes", "Express")."""
    forms = set()
    for text in texts:
        for m in re.finditer(r"[A-Za-z0-9]+", text):
            tok = m.group(0)
            if not tok[0].isupper() or len(tok) < 2:
                continue
            k = m.start() - 1
            while k >= 0 and text[k] == " ":
                k -= 1
            if k < 0 or text[k] in ".!?":
                continue
            term = stem(tok.lower())
            if term in STOP or term == "not":
                continue
            forms.add(term)
    return forms


def entities(query, forms):
    """Query terms the case writes as names. Case-insensitive by design:
    the query's own capitalization must not change the answer."""
    return {t for t in tokens(query) if t in forms}


def damerau(a, b, limit):
    """Damerau-Levenshtein distance, capped at limit+1 (terms are short)."""
    la, lb = len(a), len(b)
    if abs(la - lb) > limit:
        return limit + 1
    prev = list(range(lb + 1))
    prev2 = None
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], (prev2[j - 2] if prev2 else 10**9) + 1)
        prev2, prev = prev, cur
    return prev[lb]


def _transpositions(term):
    """All single adjacent swaps of a term ("monogd" -> "mongod")."""
    out = []
    for j in range(len(term) - 1):
        if term[j] == term[j + 1]:
            continue
        out.append(term[:j] + term[j + 1] + term[j] + term[j + 2:])
    return out


def expand_query(query_terms, vocab, vocab_raw):
    """Map each query term to vocabulary tokens.

    Exact match scores full weight 1.0. Otherwise a vocab token counts as a
    fuzzy match (weight 0.7) in exactly two guarded cases:
      * prefix: one of the two strings is a prefix of the other, the shorter
        at least 4 chars, at least 60% of the longer, and not itself a word
        used in the case ("mongod" -> "mongodb", "writ" -> "write"; "auth"
        is not "authentication", "over" is not "overview", "model" is not
        "mode");
      * typo: Damerau distance 1, query term at least 6 chars
        ("typsecript" -> "typescript", "mongoose" -> "moongoose").
    Anything looser misfires on the guards: "mango" is not "mongo" (one edit
    but a different word, 5 chars), "connection" is not "collection" (two
    edits), "component" is not "composition" (shared prefix, neither a
    prefix of the other). At most 3 fuzzy targets per query term.
    """
    expanded = {}
    for term in sorted(set(query_terms)):
        if term in vocab:
            expanded[term] = (1.0, term)
            continue
        best = []
        for cand in vocab:
            if len(cand) < 4 or len(term) < 4:
                continue
            forms = [term] + _transpositions(term)
            hit = None
            for form in forms:
                if cand.startswith(form) or form.startswith(cand):
                    # A true truncation: the shorter string must cover at
                    # least 60% of the longer one, and must not itself be a
                    # word used in the case (else it is a different word,
                    # not a stem). Transposed forms count: "monogd" is a
                    # mistyped "mongod", still a prefix of "mongodb".
                    shorter = form if len(form) < len(cand) else cand
                    if shorter in vocab_raw:
                        continue
                    if min(len(form), len(cand)) / max(len(form), len(cand)) >= 0.6:
                        hit = 0
                        break
            if hit is not None:
                best.append((0, cand))
                continue
            if len(term) >= 6 and damerau(term, cand, 1) <= 1:
                best.append((1, cand))
        best.sort(key=lambda p: (p[0], p[1]))
        for _, cand in best[:3]:
            if cand not in expanded or expanded[cand][0] < 0.7:
                expanded[cand] = (0.7, term)
    return [(v, w, q) for v, (w, q) in sorted(expanded.items())]


def doc_text(event):
    """Retrieval text of one event: content plus its name and aliases."""
    attrs = event.get("attributes") or {}
    parts = [event.get("content") or ""]
    name = attrs.get("canonical_name") or ""
    parts.append(str(name).replace("_", " "))
    for alias in attrs.get("aliases") or []:
        parts.append(str(alias))
    return " ".join(parts)


def is_eligible(event, user, query_scopes):
    """Memeval's gold-eligibility rule (rules: which events are evidence).

    An event can be gold only when it is the asking user's own, not
    superseded or archived, not resolved, not an open question, not pinned,
    its scope is not user:universal, and its scope shares a domain with the
    query's scope (an event with no scope is in every scope).
    """
    if event.get("owner") != user:
        return False
    attrs = event.get("attributes") or {}
    if (attrs.get("epistemic_status") or "") in ("superseded", "archived"):
        return False
    if attrs.get("superseded_by"):
        return False
    if attrs.get("resolved_at"):
        return False
    if attrs.get("type") == "open_question":
        return False
    if attrs.get("pinned"):
        return False
    scopes = attrs.get("scope") or []
    if "user:universal" in scopes:
        return False
    if query_scopes and scopes and not set(scopes) & set(query_scopes):
        return False
    return True


def bm25_scores(expanded, docs):
    """Classic BM25, k1=1.5, b=0.75, as in memeval's baseline.

    expanded is a list of (vocab term, weight, query term); fuzzy matches
    contribute at reduced weight. Returns (scores, matched, hit_vocab), where
    matched[i] is the set of query terms that scored for doc i and
    hit_vocab[i] the set of vocabulary terms that scored for it.
    """
    token_docs = []
    counts = []
    doc_freq = {}
    total_len = 0
    for doc in docs:
        toks = tokens(doc)
        token_docs.append(toks)
        total_len += len(toks)
        counter = {}
        for tok in toks:
            counter[tok] = counter.get(tok, 0) + 1
        counts.append(counter)
        for tok in counter:
            doc_freq[tok] = doc_freq.get(tok, 0) + 1
    n_docs = len(docs)
    avg_len = (total_len / n_docs) if n_docs else 1.0
    if avg_len == 0:
        avg_len = 1.0
    scores = [0.0] * n_docs
    matched = [set() for _ in range(n_docs)]
    hit_vocab = [set() for _ in range(n_docs)]
    for term, weight, qterm in expanded:
        df = doc_freq.get(term, 0)
        if df == 0:
            continue
        idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
        for i, counter in enumerate(counts):
            tf = counter.get(term, 0)
            if tf:
                dl = len(token_docs[i])
                scores[i] += weight * idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * dl / avg_len))
                matched[i].add(qterm)
                hit_vocab[i].add(term)
    return scores, matched, hit_vocab


def identity_tokens(event):
    """Tokens of an event's name and aliases: what the event IS, as opposed
    to what its content merely mentions."""
    attrs = event.get("attributes") or {}
    parts = [str(attrs.get("canonical_name") or "").replace("_", " ")]
    for alias in attrs.get("aliases") or []:
        parts.append(str(alias))
    out = set()
    for part in parts:
        out.update(tokens(part))
    return out


def successor_of(event, by_id):
    """Follow an event's superseded_by link to the live head of its chain.
    Returns the head event, or None when the event is not superseded."""
    seen = set()
    cur = event
    while True:
        attrs = cur.get("attributes") or {}
        nxt = attrs.get("superseded_by")
        if isinstance(nxt, list):
            nxt = nxt[0] if nxt else None
        if not nxt or nxt in seen:
            return None if cur is event else cur
        seen.add(nxt)
        nxt_event = by_id.get(nxt)
        if nxt_event is None:
            return None
        cur = nxt_event


def retrieve(case):
    """Return the ranked evidence ids for one case (at most top_k).

    Abstain (return []) unless one of the three best-scoring candidates is
    supported: it matches a query term in its own identity (name or alias);
    an event with no name or alias at all (a bare user turn) cannot fail
    that check. When the query names exactly one person or thing, the
    supporting candidate must also mention it: a lone content-word match
    ("go" in "Go-style...", "open" in "fails open", "Mara" merely mentioned
    in passing) is not evidence. A query naming several things is composite:
    its evidence is spread over events, so no single candidate has to
    mention them all. A query asking for open questions has no evidence to
    return at all: open questions are never gold.
    """
    request = case.get("request") or {}
    query = request.get("query") or ""
    user = request.get("user")
    query_scopes = request.get("scope") or []
    budget = request.get("budget") or {}
    top_k = budget.get("top_k") or 10
    if not query.strip():
        return []
    qterms = tokens(query)
    if {"open", "question"} <= set(qterms):
        # A query asking for open questions routes to the OpenQuestions tier,
        # which is never returned as evidence: the answer is [].
        return []
    events = case.get("events") or []
    eligible = [e for e in events if is_eligible(e, user, query_scopes)]
    if not eligible:
        return []
    by_id = {e.get("id"): e for e in events}
    eligible_ids = {e.get("id") for e in eligible}
    all_docs = [doc_text(e) for e in events]
    vocab = set()
    vocab_raw = set()
    for doc in all_docs:
        vocab.update(tokens(doc))
    for e in events:
        # The prefix guard reads the case's own words (content only: a
        # canonical name like lint_biome is an identifier, not prose).
        vocab_raw.update(raw_tokens(e.get("content") or ""))
    forms = name_forms(all_docs)
    expanded = expand_query(qterms, vocab, vocab_raw)
    all_scores, all_matched, all_hit = bm25_scores(expanded, all_docs)
    index = {e.get("id"): k for k, e in enumerate(events)}
    scores = []
    matched = []
    hit_vocab = []
    for e in eligible:
        k = index[e.get("id")]
        scores.append(all_scores[k])
        matched.append(set(all_matched[k]))
        hit_vocab.append(set(all_hit[k]))
    # A superseded belief's relevance flows to the live head of its chain:
    # the query may use the old wording while the current version of that
    # belief is the evidence. The head keeps the best score of its chain.
    for old in events:
        if old.get("id") in eligible_ids:
            continue
        head = successor_of(old, by_id)
        if head is None or head.get("id") not in eligible_ids:
            continue
        j = next(i for i, e in enumerate(eligible) if e.get("id") == head.get("id"))
        k = index[old.get("id")]
        if all_scores[k] > scores[j]:
            scores[j] = all_scores[k]
        matched[j] |= all_matched[k]
        hit_vocab[j] |= all_hit[k]
    ranked = sorted(
        (i for i, s in enumerate(scores) if s > 0),
        key=lambda i: (-scores[i], eligible[i].get("sequence", i)),
    )
    if not ranked:
        return []
    wanted = entities(query, forms)
    for i in ranked[:3]:
        ident = identity_tokens(eligible[i])
        if ident and not (hit_vocab[i] & ident):
            continue
        if len(wanted) == 1 and not wanted <= matched[i]:
            continue
        return [eligible[j].get("id") for j in ranked[:top_k]]
    return []


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
    if not names:
        return 0
    in_name = names[0]
    stem = in_name[:-3]
    out_path = os.path.join(out_dir, stem + ".out")
    try:
        with open(os.path.join(in_dir, in_name), "r", encoding="utf-8") as fh:
            case = json.load(fh)
        answer = retrieve(case)
    except Exception:
        answer = []
    os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
