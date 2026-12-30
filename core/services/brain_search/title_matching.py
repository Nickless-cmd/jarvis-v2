"""Exact lexical component of brain ranking."""
from __future__ import annotations

import os
import re
from contextvars import ContextVar
from contextlib import contextmanager
from functools import lru_cache

# Spørgeord og funktionsord der står i næsten enhver titel-kontekst uden at
# sige noget om emnet. Uden dem ville «hvilken» og «hvad» give hit hos alle.
_TITLE_STOPWORDS = frozenset({
    "hvad", "hvilken", "hvilket", "hvilke", "hvordan", "hvornaar", "hvornår",
    "hvorfor", "hvor", "hvem", "gerne", "ogsaa", "også", "meget", "mere",
    "bare", "altsaa", "altså", "faktisk", "egentlig", "sadan", "sådan",
    "noget", "nogle", "nogen", "dette", "denne", "disse", "mine", "dine",
    "siger", "sige", "sagde", "ved", "har", "have", "haft", "kan", "kunne",
    "skal", "skulle", "vil", "ville", "bliver", "blev", "vaere", "være",
    "vaeret", "været", "denne", "selv", "ogsaa", "igen", "lige", "siden",
})

_TITLE_WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)

# Under denne lighed er ordene ikke i nærheden af hinanden. Uden gulvet gav
# «cykle» mod «michelle» stadig 0,375 (de deler bigrammet «le») og bidrog med
# 0,056 — nok til at flytte rangordenen i støj-båndet omkring cos 0,6.
_TITLE_MIN_SIM = 0.5


@lru_cache(maxsize=64)
def _title_tokens(query_text: str) -> tuple[str, ...]:
    """Emne-ordene i et spørgsmål. Cachet: samme streng spørges for hver kandidat."""
    return tuple(
        t for t in _TITLE_WORD_RE.findall((query_text or "").lower())
        if len(t) >= 4 and t not in _TITLE_STOPWORDS
    )


def _title_bigrams(word: str) -> set[str]:
    return {word[i:i + 2] for i in range(len(word) - 1)}


def _damerau_similarity(a: str, b: str) -> float:
    """1 - (Damerau-Levenshtein afstand / længste ord). 0.0-1.0.

    Damerau og ikke ren Levenshtein: «cykle» og «cykel» er ÉN ombytning fra
    hinanden (e/l), ikke to substitutioner. Målt 15/11-2026 var det præcis den
    ombytning der gjorde at spørgsmålet «hvilken cykle har jeg?» ikke fandt
    «Gogobest GF750+ cykel» — en simpel tegn-praefiks ramte slet ikke.
    """
    la, lb = len(a), len(b)
    if la == 0 or lb == 0:
        return 0.0
    prev2: list[int] = []
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if (
                i > 1 and j > 1
                and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]
            ):
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return max(0.0, 1.0 - prev[lb] / max(la, lb))


def _title_lexical_score(query_text: str, title: str) -> float:
    """Hvor meget af spørgsmålets emne-ord der faktisk står i titlen. 0.0-1.0.

    Bigram-overlap bruges som GRATIS forfilter (deler to ord ikke ét eneste
    bigram, er de ikke i nærheden af hinanden), og først derefter regnes
    Damerau-afstanden — den er dyrere og skal kun køres på reelle kandidater.
    """
    paired = _pair.get()
    if paired is not None and paired[0] == query_text:
        return paired[1](title)
    tokens = _title_tokens(query_text or "")
    if not tokens or not title:
        return 0.0
    words = [
        (w, _title_bigrams(w))
        for w in _TITLE_WORD_RE.findall(title.lower())
        if len(w) >= 3
    ]
    if not words:
        return 0.0

    total = 0.0
    for token in tokens:
        tb = _title_bigrams(token)
        if not tb:
            continue
        best = 0.0
        for word, wb in words:
            if not (tb & wb):
                continue
            sim = _damerau_similarity(token, word)
            if sim >= _TITLE_MIN_SIM and sim > best:
                best = sim
        total += best
    return total / len(tokens)


_pair: ContextVar = ContextVar("brain_paired_title_scores", default=None)


@contextmanager
def paired_title_scores(query: str):
    """Reuse only word comparisons, never candidates or their order.

    recall copies this context into its source workers. Current rows, authorisation,
    vectors, dates, prior relations and the two final rankings remain independent.
    All data belongs to this assembly, including on concurrent requests.
    """
    query = " ".join(str(query or "").split())
    tokens = _title_tokens.__wrapped__(query)  # Keep the new scope out of the legacy global LRU.
    if not tokens or len(tokens) > 64 or os.getenv("JARVIS_PAIRED_TITLE_SCORES", "1") == "0":
        yield
        return
    grams = {token: _title_bigrams(token) for token in tokens}

    @lru_cache(maxsize=16384)
    def comparison(token, word):
        # Even the best possible edit distance is at least the length difference.
        if 1.0 - abs(len(token) - len(word)) / max(len(token), len(word)) < _TITLE_MIN_SIM:
            return 0.0
        if not grams[token].isdisjoint(_title_bigrams(word)):
            sim = _damerau_similarity(token, word)
            if sim >= _TITLE_MIN_SIM:
                return sim
        return 0.0

    def score(title):
        if not title:
            return 0.0
        words = [w for w in _TITLE_WORD_RE.findall(title.lower()) if len(w) >= 3]
        if not words:
            return 0.0
        total = 0.0
        for token in tokens:  # Including repeated words, in the original order.
            total += max(comparison(token, w) for w in words)
        return total / len(tokens)

    binding = _pair.set((query, score))
    try:
        yield
    finally:
        _pair.reset(binding)
        comparison.cache_clear()
