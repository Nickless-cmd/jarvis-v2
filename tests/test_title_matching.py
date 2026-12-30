"""Fresh retrieval per lane, reuse exact string math only."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from itertools import product

from core.services import jarvis_brain as brain


def test_context_pair_reuses_only_pure_math_across_worker_threads(monkeypatch):
    from core.services.brain_search import title_matching as match

    reference = match._damerau_similarity
    distances = []
    def measured(a, b):
        distances.append((a, b))
        return reference(a, b)

    monkeypatch.setattr(match, "_damerau_similarity", measured)
    query = "hvilken cykle"
    with match.paired_title_scores(query), ThreadPoolExecutor(2) as pool:
        def score(title):
            return pool.submit(copy_context().run, brain._title_lexical_score, query, title).result()
        assert score("min cykel") == 0.8
        assert score("anden cykel") == 0.8
        assert score("fly") == 0
        assert score("cykle") == 1
        assert brain._title_lexical_score("anden", "anden cykel") == 1
    assert distances.count(("cykle", "cykel")) == 1
    assert brain._title_lexical_score(query, "min cykel") == 0.8
    assert distances.count(("cykle", "cykel")) == 2


def test_paired_title_scoring_is_bit_exact_for_duplicate_words_and_danish():
    from core.services.brain_search.title_matching import paired_title_scores

    titles = ["", "Æblet er rødt", "cykel og hjul", "høst på øen", "Gentag gentag", "abcdefg"]
    for a, b in product(["høst", "cykle", "ÆBLE", "gentag", "abcdef", "denne"], repeat=2):
        query = f"{a} {b} {b} 2026"
        expected = [brain._title_lexical_score(query, title) for title in titles]
        with paired_title_scores(query):
            for _ in range(2):
                assert [brain._title_lexical_score(query, title) for title in titles] == expected


def test_concurrent_pairs_do_not_share_rankings_or_old_content():
    from core.services.brain_search.title_matching import paired_title_scores

    def work(q, other):
        with paired_title_scores(q):
            return [brain._title_lexical_score(q, s) for s in [q, other, "", q]]
    with ThreadPoolExecutor(4) as pool:
        futures = [pool.submit(work, *pair) for pair in [
            ("havet", "cykel"), ("lysning", "havet"), ("cykel", "lysning"),
        ] * 10]
        assert [f.result() for f in futures] == [[1, 0, 0, 1]] * 30


def test_repeated_scope_in_assembly_only_reuses_exact_math(monkeypatch):
    from core.services.brain_search import title_matching as match

    calls = []
    original = match._damerau_similarity

    def counted(token, word):
        calls.append((token, word))
        return original(token, word)

    monkeypatch.setattr(match, "_damerau_similarity", counted)
    with match.paired_title_scores("cykle"):
        assert match._title_lexical_score("cykle", "cykel") == 0.8
        with match.paired_title_scores("cykle"):
            assert match._title_lexical_score("cykle", "cykel") == 0.8
            assert match._title_lexical_score("cykle", "cykle") == 1
        with match.paired_title_scores("kalender"):
            assert match._title_lexical_score("kalender", "cykel") == 0
    assert calls.count(("cykle", "cykel")) == 1
    with match.paired_title_scores("cykle"):
        assert match._title_lexical_score("cykle", "cykel") == 0.8
    assert calls.count(("cykle", "cykel")) == 2


def test_optional_osa_is_exact_including_unicode_and_transpositions(monkeypatch):
    from core.services.brain_search import title_matching as match
    import random
    import pytest

    native = pytest.importorskip("rapidfuzz.distance.OSA").distance
    rng = random.Random(729)
    words = ["", "a", "æøå", "cykle", "cykel", "åøæ", "aabb", "abab", "a\u0308", "å" * 82, "🦊"]
    words += ["".join(rng.choices("abABCæøå", k=rng.randrange(2, 15))) for _ in range(24)]
    monkeypatch.setattr(match, "_osa_distance", None)
    pairs = list(product(words, repeat=2))
    expected = [match._damerau_similarity(a, b) for a, b in pairs]
    monkeypatch.setattr(match, "_osa_distance", native)
    assert [match._damerau_similarity(a, b) for a, b in pairs] == expected
