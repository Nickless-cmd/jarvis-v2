"""Værktøjs-embeddings skal ramme det samme sted som alle andre embeddings.

24/9-2026: dette modul havde sin egen adresse —
``os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")`` — og ramte derfor
det GPU Jarvis' arbejdsmodel kører på. Målt: `qwen3:4b` (4916 MiB) og
`nomic-embed-text` lå begge på GTX 1070 mens GTX 1050 Ti stod tom, og et
embed-kald gik fra 0,14 s i tomgang til 26 s under belastning.

Mekanismen til at pege embeddings et andet sted hen fandtes allerede
(`embed_ollama_base_url`). Den gjaldt bare kun ét modul.
"""
from __future__ import annotations

import importlib


def _frisk():
    import core.services.tool_embeddings as te
    return importlib.reload(te)


def test_adressen_foelger_den_faelles_resolver(monkeypatch) -> None:
    """Uden env-override skal modulet spørge `embed_base_url()`."""
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.setattr(
        "core.runtime.secrets.read_runtime_key",
        lambda navn, *a, **k: ("http://127.0.0.1:11435"
                               if navn == "embed_ollama_base_url" else None),
    )
    te = _frisk()
    assert te._embed_base() == "http://127.0.0.1:11435", (
        "tool_embeddings følger ikke med når embeddings flyttes til et andet GPU"
    )


def _fang_url(monkeypatch) -> list[str]:
    """Fang den URL `_compute_embedding` faktisk POSTer til."""
    urls: list[str] = []

    class _Svar:
        status_code = 200
        def raise_for_status(self): ...
        def json(self): return {"embedding": [0.0] * 768}

    class _Requests:
        @staticmethod
        def post(url, **kw):
            urls.append(url)
            return _Svar()

    import sys
    monkeypatch.setitem(sys.modules, "requests", _Requests)
    return urls


def test_en_bevidst_override_vinder(monkeypatch) -> None:
    """`OLLAMA_BASE_URL` fandtes før rettelsen og skal stadig virke.

    En rettelse må ikke fjerne en knap nogen kan have taget i brug. Testen
    måler den URL der FAKTISK kaldes — min første udgave sammenlignede
    positioner i kildeteksten og fandt funktionens definition i stedet for
    dens brug. Se `source_guards_need_ast`.
    """
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://et-andet-sted:9999")
    monkeypatch.setattr(
        "core.runtime.secrets.read_runtime_key",
        lambda navn, *a, **k: ("http://127.0.0.1:11435"
                               if navn == "embed_ollama_base_url" else None),
    )
    urls = _fang_url(monkeypatch)
    te = _frisk()
    te._compute_embedding("hej")
    assert urls == ["http://et-andet-sted:9999/api/embeddings"], (
        f"env-overriden vandt ikke: {urls}"
    )


def test_uden_override_bruges_den_faelles_adresse(monkeypatch) -> None:
    """Og uden env-var skal kaldet lande på den dedikerede embed-instans."""
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.setattr(
        "core.runtime.secrets.read_runtime_key",
        lambda navn, *a, **k: ("http://127.0.0.1:11435"
                               if navn == "embed_ollama_base_url" else None),
    )
    urls = _fang_url(monkeypatch)
    te = _frisk()
    te._compute_embedding("hej")
    assert urls == ["http://127.0.0.1:11435/api/embeddings"], (
        f"kaldet ramte ikke den dedikerede instans: {urls}"
    )


def test_faldbagen_kaster_ikke(monkeypatch) -> None:
    """Kan resolveren ikke nås, skal modulet stadig have en brugbar adresse.

    Et embed-kald der kaster er værre end et der er langsomt — så forsvinder
    værktøjs-routingen helt i stedet for bare at vente.
    """
    def _braekker(*a, **k):
        raise RuntimeError("ingen runtime.json")

    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.setattr("core.runtime.secrets.read_runtime_key", _braekker)
    monkeypatch.setattr(
        "core.runtime.provider_router.load_provider_router_registry", _braekker)
    te = _frisk()
    assert te._embed_base().startswith("http")


def test_ingen_hardkodet_vaert_i_embed_kaldet() -> None:
    """AST, ikke grep — en streng-literal må ikke bære både vært og sti.

    Grep måler næsten ingenting: tidligere samme dag bestod en af mine tests
    fordi navnet den ledte efter stod i en import-linje.
    """
    import ast
    import inspect

    import core.services.tool_embeddings as te

    træ = ast.parse(inspect.getsource(te))
    syndere = [
        f"linje {n.lineno}: {n.value!r}"
        for n in ast.walk(træ)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
        and "/api/embed" in n.value
        and ("://" in n.value or "localhost" in n.value or "127.0.0.1" in n.value)
    ]
    assert not syndere, "værten er skrevet ind i kaldet:\n  " + "\n  ".join(syndere)


# ── Kalderens deadline (6/10-2026) ─────────────────────────────────────────
#
# Maalt paa CT105, 1.650 router-beslutninger over 7 dage: de 243 der endte
# UDEN embedding-picks havde ALLE p50 = 15.197 ms, altsaa det gamle faste
# `timeout=15`. De ventede et kvarter og fik ingenting.

def test_timeouten_er_kalderens_valg(monkeypatch):
    """Hele rettelsen: den hotte sti skal kunne saette sin EGEN deadline."""
    import requests
    from core.services import tool_embeddings as te

    set_timeout = {}

    class _Svar:
        def raise_for_status(self): pass
        def json(self): return {"embedding": [0.1, 0.2]}

    def _post(url, json=None, timeout=None):
        set_timeout["v"] = timeout
        return _Svar()

    monkeypatch.setattr(requests, "post", _post)
    te._compute_embedding("x", timeout_s=4.0)
    assert set_timeout["v"] == 4.0, "kalderens deadline naaede ikke requesten"


def test_defaulten_er_stadig_lang(monkeypatch):
    """`warmup_all` embedder ~485 vaerktoejs-beskrivelser ved opstart og maa
    gerne tage tid. Kun den hotte sti skal vaere utaalmodig."""
    import requests
    from core.services import tool_embeddings as te

    set_timeout = {}

    class _Svar:
        def raise_for_status(self): pass
        def json(self): return {"embedding": [0.0]}

    monkeypatch.setattr(requests, "post",
                        lambda url, json=None, timeout=None: (set_timeout.__setitem__("v", timeout), _Svar())[1])
    te._compute_embedding("x")
    assert set_timeout["v"] == te._DEFAULT_TIMEOUT_S == 15.0


def test_top_k_similar_traader_deadlinen_igennem(monkeypatch):
    from core.services import tool_embeddings as te
    set_t = {}
    monkeypatch.setattr(te, "_compute_embedding",
                        lambda q, timeout_s=None: set_t.__setitem__("v", timeout_s) or [1.0])
    monkeypatch.setattr(te, "_connect", lambda: _TomDb())
    te.top_k_similar("q", k=3, timeout_s=4.0)
    assert set_t["v"] == 4.0


class _TomDb:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def execute(self, *a, **k): return self
    def fetchall(self): return []


# ── OpenAI-switch (22/12-2026) ─────────────────────────────────────────────


def test_openai_provider_bruger_openai_endpoint(monkeypatch):
    """`tool_embed_provider=openai` skal kalde OpenAI, ikke Ollama."""
    monkeypatch.setattr(
        "core.runtime.secrets.read_runtime_key",
        lambda navn, *a, **k: {
            "tool_embed_provider": "openai",
            "openai_api_key": "sk-test",  # pragma: allowlist secret
        }.get(navn),
    )
    calls = []

    class _Svar:
        def raise_for_status(self): ...
        def json(self): return {"data": [{"index": 0, "embedding": [0.5, 0.5]}]}

    import requests
    monkeypatch.setattr(
        requests, "post",
        lambda url, **kw: (calls.append((url, kw)), _Svar())[1],
    )
    te = _frisk()
    vec = te._compute_embedding("hej")
    assert vec == [0.5, 0.5]
    assert calls[0][0] == "https://api.openai.com/v1/embeddings"
    assert calls[0][1]["json"]["model"] == "text-embedding-3-large"


def test_modelskift_invaliderer_tool_cachen(monkeypatch, tmp_path):
    """Cache-nøglen skal indeholde modellen — ellers genbruges en 768-dim vektor."""
    te = _frisk()
    monkeypatch.setattr(te, "_DB_PATH", tmp_path / "tool_embeddings.sqlite")
    prov = {"v": ""}
    monkeypatch.setattr(te, "_tool_embed_provider", lambda: prov["v"])
    calls = {"n": 0}

    def _compute(text, timeout_s=None):
        calls["n"] += 1
        return [0.1, 0.2]

    monkeypatch.setattr(te, "_compute_embedding", _compute)
    te.get_embedding("x", "beskrivelse")
    te.get_embedding("x", "beskrivelse")
    assert calls["n"] == 1, "cache-hit skulle ikke kalde embedderen igen"
    prov["v"] = "openai"
    te.get_embedding("x", "beskrivelse")
    assert calls["n"] == 2, "modelskift skulle invalidere den cachede vektor"


def test_top_k_springer_forkert_dimension_over(monkeypatch):
    """En gammel 768-dim række må ikke blande sig i en 3072-dim rangering."""
    te = _frisk()
    monkeypatch.setattr(te, "_compute_embedding",
                        lambda q, timeout_s=None: [1.0, 0.0])

    class _Db:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, *a, **k): return self
        def fetchall(self):
            return [
                ("rigtig", te._pack([1.0, 0.0])),
                ("gammel", te._pack([1.0, 0.0, 0.0])),
            ]

    monkeypatch.setattr(te, "_connect", lambda: _Db())
    out = te.top_k_similar("q", k=5)
    assert [navn for navn, _ in out] == ["rigtig"]
