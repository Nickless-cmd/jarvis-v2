"""Cosine scoring for the actual SQLite tool catalogue, with a synthetic embedding."""
import math
import random
import struct
import sys

import pytest

from core.services import tool_embeddings as te


def reference(q, vec):
    numerator = sum(x*y for x, y in zip(q, vec))
    norms = math.sqrt(sum(x*x for x in q)) * math.sqrt(sum(y*y for y in vec))
    return numerator / norms if norms else 0.0


@pytest.mark.parametrize("size", [0, 3, 768, 3072])
def test_same_every_score_stable_ties_and_order_without_python_per_component(tmp_path, monkeypatch, size):
    rng = random.Random(705)
    q = [rng.uniform(-1, 1) for _ in range(size)]
    vectors = [[rng.uniform(-1, 1) for _ in range(size)] for _ in range(71)]
    vectors += [q, q, [0.] * size, [-x for x in q]]
    if size >= 3:
        vectors.append([1e20 / q[0], 1. / q[1], -1e20 / q[2]] + [0.] * (size - 3))
    rows = [(str(i), struct.pack(f"<{size}f", *v)) for i, v in enumerate(vectors)]
    expected = [(n, reference(q, struct.unpack(f"<{size}f", b))) for n, b in rows]
    expected.sort(key=lambda hit: hit[1], reverse=True)
    monkeypatch.setattr(te, "_DB_PATH", tmp_path / "vectors.sqlite")
    with te._connect() as con:
        con.executemany("INSERT INTO tool_embeddings(name,embedding) VALUES (?,?)",
                        rows + [("other-model", b"\0" * (4 * (size + 1)))])
    seen = []
    def embed(text, *, timeout_s):
        seen.append((text, timeout_s))
        return q

    monkeypatch.setattr(te, "_compute_embedding", embed)
    if size >= 768 and sys.implementation.name == "cpython" and sys.version_info[:2] == (3, 11):
        monkeypatch.setattr(te, "_cosine", lambda *_: pytest.fail("one scalar loop per tool"))
    actual = te.top_k_similar("tjek havnen", k=len(rows)+1, timeout_s=1.75)
    assert [(n, s.hex()) for n, s in actual] == [(n, s.hex()) for n, s in expected]
    assert te.top_k_similar("tjek havnen", k=30, timeout_s=1.75) == expected[:30]
    assert seen == [("tjek havnen", 1.75)] * 2


@pytest.mark.parametrize("scalar", [False, True])
def test_skill_matches_read_once_per_catalogue_and_refresh_changed_candidates(tmp_path, monkeypatch, scalar):
    from core.tools import skill_engine_tools as tools

    monkeypatch.setattr(te, "_DB_PATH", tmp_path / "vectors.sqlite")
    monkeypatch.setattr(te, "_embed_model_id", lambda: "test")
    monkeypatch.setattr(tools, "_dansk_udtryk", lambda name: None)
    monkeypatch.setattr(tools.skill_engine, "list_skills", lambda: [
        {"name": name, "description": "find " + name}
        for name in ("havnekort", "broplan", "vejkort", "skibsrute")
    ])
    if scalar:
        monkeypatch.setattr(te, "_ordered_scores", lambda *_: None)
    embeddings = []
    opens = []
    connect = te._connect

    def counted():
        opens.append(1)
        return connect()

    def embed(text):
        embeddings.append(text)
        if "havnekort" in text:
            return [1., 0.]
        return [0., 1.]

    monkeypatch.setattr(te, "_connect", counted)
    monkeypatch.setattr(te, "_compute_embedding", embed)
    cold = tools._suggest_skills_for_query("vis havnekort")
    assert [item["name"] for item in cold] == ["havnekort"]
    assert cold[0]["score"] == 1 and cold[0]["anker"] == ["havnekort"]
    opens.clear()
    embeddings.clear()
    assert tools._suggest_skills_for_query("vis havnekort") == cold
    assert not embeddings
    assert len(opens) == 2  # one query lookup and one catalogue read
    with connect() as db:
        db.execute("UPDATE tool_embeddings SET description_hash='stale' WHERE name LIKE 'skillcand:%'")
    assert tools._suggest_skills_for_query("vis havnekort") == cold
    assert len(embeddings) == 8
