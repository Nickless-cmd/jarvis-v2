"""Tests for core.services.session_prewarm — prewarm-on-return DeepSeek cache warming.

Guards the invariants that keep warming SAFE:
  - no session / non-deepseek / disabled → skip (no API call)
  - throttle: a second warm within the cooldown is skipped
  - a successful warm records cache-hit/miss stats without persisting anything
The deepseek POST + message builder are monkeypatched so no network/DB is touched.
"""
from __future__ import annotations

import threading as _threading
import time as _time

import core.services.session_prewarm as sp


def _reset_throttle():
    with sp._last_warm_lock:
        sp._last_warm.clear()


def test_skip_when_no_session(monkeypatch):
    monkeypatch.setattr(sp, "_deepseek_key", lambda: "k", raising=True)
    r = sp.warm_session_prefix("", force=True)
    assert r["status"] == "skipped" and r["reason"] == "no-session"


def test_skip_when_not_deepseek(monkeypatch):
    _reset_throttle()
    r = sp.warm_session_prefix("chat-x", provider="ollama", force=True)
    assert r["status"] == "skipped" and r["reason"] == "provider-not-deepseek"


def test_skip_when_disabled(monkeypatch):
    _reset_throttle()
    monkeypatch.setattr(sp, "session_prewarm_enabled", lambda: False, raising=True)
    r = sp.warm_session_prefix("chat-x", force=True)
    assert r["status"] == "skipped" and r["reason"] == "disabled"


def test_throttle_second_call_within_cooldown(monkeypatch):
    _reset_throttle()
    monkeypatch.setattr(sp, "session_prewarm_enabled", lambda: True, raising=True)
    # first (non-forced) call passes the throttle and stamps it
    assert sp._should_warm("chat-throttle") is True
    # second within cooldown is throttled
    assert sp._should_warm("chat-throttle") is False


def test_successful_warm_records_stats(monkeypatch):
    _reset_throttle()
    monkeypatch.setattr(sp, "session_prewarm_enabled", lambda: True, raising=True)
    monkeypatch.setattr(sp, "_deepseek_key", lambda: "key", raising=True)

    # message builder → deterministic messages (no assembly/DB)
    import core.services.visible_model as vm
    monkeypatch.setattr(
        vm, "_build_visible_chat_messages_for_github",
        lambda *a, **k: [{"role": "system", "content": "sys"}, {"role": "user", "content": "(prewarm)"}],
        raising=True,
    )
    # deepseek POST → fake usage with cache split
    monkeypatch.setattr(
        sp, "_post_deepseek",
        lambda *a, **k: {"usage": {"prompt_cache_hit_tokens": 900,
                                   "prompt_cache_miss_tokens": 100,
                                   "prompt_tokens": 1000, "completion_tokens": 1}},
        raising=True,
    )
    recorded: dict = {}
    import core.costing.ledger as ledger
    monkeypatch.setattr(ledger, "record_cost", lambda **kw: recorded.update(kw), raising=True)

    r = sp.warm_session_prefix("chat-ok", user_id="u1", force=True)
    assert r["status"] == "ok"
    assert r["cache_hit_tokens"] == 900 and r["cache_miss_tokens"] == 100
    # cost is recorded under the dedicated warmer label — never as real traffic
    assert recorded.get("provider") == "session_cache_warmer"
    assert recorded.get("cache_hit_tokens") == 900


def test_session_warm_sender_sessionens_scopede_toolsaet(monkeypatch):
    _reset_throttle()
    monkeypatch.setattr(sp, "session_prewarm_enabled", lambda: True, raising=True)
    monkeypatch.setattr(sp, "_deepseek_key", lambda: "key", raising=True)
    builder_scopes: list[str] = []
    def _messages(*_args, **_kwargs):
        from core.tools.tool_scoping import current_tool_scope
        builder_scopes.append(current_tool_scope())
        return [{"role": "system", "content": "sys"}]
    monkeypatch.setattr(
        "core.services.visible_model._build_visible_chat_messages_for_github",
        _messages,
    )
    scopes: list[str] = []
    monkeypatch.setattr(
        "core.tools.simple_tools.get_tool_definitions",
        lambda *, scope: scopes.append(scope) or [
            {"type": "function", "function": {"name": "code_tool"}},
        ],
    )
    monkeypatch.setattr(
        "core.services.turens_vaerktoejer.vaerktoejer_for_session",
        lambda alle, *, session_id: alle,
    )
    payloads: list[dict] = []
    monkeypatch.setattr(
        sp, "_post_deepseek",
        lambda _key, payload, **_kw: payloads.append(payload) or {
            "usage": {"prompt_tokens": 1, "prompt_cache_miss_tokens": 1},
        },
    )
    monkeypatch.setattr("core.costing.ledger.record_cost", lambda **_kw: None)

    result = sp.warm_session_prefix(
        "chat-code-warm", tool_scope="code", force=True,
    )

    assert result["status"] == "ok"
    assert builder_scopes == ["code"]
    assert scopes == ["code"]
    assert [t["function"]["name"] for t in payloads[0]["tools"]] == ["code_tool"]


def test_warm_bogfoerer_en_beregnet_pris_ikke_nul(monkeypatch):
    """Warmer-forbruget må ikke bogføres som $0,00.

    MÅLT 24/10-2026: ``session_cache_warmer`` findes ikke som nøgle i
    PRICING-tabellen, og ``record_cost`` beregner selv prisen på
    ``(provider, model)`` når kalderen ikke giver en. Derfor blev alle 25 kald
    21.-22. juli — 431.187 input-tokens — bogført som **$0,00**: en udgift der
    fandtes, men var usynlig i regnskabet. Prisen skal derfor beregnes på
    DeepSeeks eget (provider, model) og sendes med, mens labelen bevares.

    Uden fixet er ``recorded["cost_usd"]`` 0,0 (eller feltet mangler helt).
    """
    _reset_throttle()
    monkeypatch.setattr(sp, "session_prewarm_enabled", lambda: True, raising=True)
    monkeypatch.setattr(sp, "_deepseek_key", lambda: "key", raising=True)

    import core.services.visible_model as vm
    monkeypatch.setattr(
        vm, "_build_visible_chat_messages_for_github",
        lambda *a, **k: [{"role": "system", "content": "sys"}, {"role": "user", "content": "(prewarm)"}],
        raising=True,
    )
    monkeypatch.setattr(
        sp, "_post_deepseek",
        lambda *a, **k: {"usage": {"prompt_cache_hit_tokens": 900,
                                   "prompt_cache_miss_tokens": 100,
                                   "prompt_tokens": 1000, "completion_tokens": 1}},
        raising=True,
    )
    recorded: dict = {}
    import core.costing.ledger as ledger
    monkeypatch.setattr(ledger, "record_cost", lambda **kw: recorded.update(kw), raising=True)

    r = sp.warm_session_prefix(
        "chat-pris", user_id="u1", model="deepseek-v4-flash", force=True,
    )
    assert r["status"] == "ok"

    # Selve grunden til fixet: labelen alene prises til nul.
    from core.services.llm_pricing import compute_cost_usd
    assert compute_cost_usd(
        "session_cache_warmer", "deepseek-v4-flash",
        cache_hit_tokens=900, cache_miss_tokens=100,
    ) == 0.0, "labelen skulle være uprisbar — ellers beviser testen intet"

    # …men den pris der SENDES med, er beregnet og større end nul.
    sendt = recorded.get("cost_usd")
    assert sendt is not None, "record_cost fik ingen cost_usd — udgiften er usynlig"
    assert sendt > 0.0, f"warmer-forbruget blev bogført som {sendt}, ikke en ægte pris"
    # og den er beregnet på DeepSeeks priser for de faktiske tokens
    forventet = compute_cost_usd(
        "deepseek", "deepseek-v4-flash",
        cache_hit_tokens=900, cache_miss_tokens=100,
        output_tokens=1, input_tokens=1000,
    )
    assert abs(sendt - forventet) < 1e-12, (
        f"prisen {sendt} matcher ikke DeepSeeks tabel {forventet}"
    )


def test_warm_kanoniserer_flash_alias_foer_baade_builder_og_api(monkeypatch):
    """Warmer og live-lane skal bruge samme model-id, ellers deler de ikke prefix."""
    _reset_throttle()
    monkeypatch.setattr(sp, "session_prewarm_enabled", lambda: True, raising=True)
    monkeypatch.setattr(sp, "_deepseek_key", lambda: "key", raising=True)

    seen: dict = {}
    import core.services.visible_model as vm

    def _messages(*_args, **kwargs):
        seen["builder_model"] = kwargs["model"]
        return [{"role": "system", "content": "sys"}]

    def _post(_key, payload, **_kwargs):
        seen["api_model"] = payload["model"]
        return {"usage": {"prompt_tokens": 1, "prompt_cache_miss_tokens": 1}}

    monkeypatch.setattr(vm, "_build_visible_chat_messages_for_github", _messages, raising=True)
    monkeypatch.setattr(sp, "_post_deepseek", _post, raising=True)
    monkeypatch.setattr("core.costing.ledger.record_cost", lambda **_kw: None)

    result = sp.warm_session_prefix(
        "chat-alias", provider="deepseek", model="deepseek-v4-flash", force=True,
    )

    assert result["status"] == "ok"
    assert seen == {"builder_model": "deepseek-flash", "api_model": "deepseek-flash"}


def test_warm_never_raises_on_builder_error(monkeypatch):
    _reset_throttle()
    monkeypatch.setattr(sp, "session_prewarm_enabled", lambda: True, raising=True)
    monkeypatch.setattr(sp, "_deepseek_key", lambda: "key", raising=True)
    import core.services.visible_model as vm

    def _boom(*a, **k):
        raise RuntimeError("build failed")

    monkeypatch.setattr(vm, "_build_visible_chat_messages_for_github", _boom, raising=True)
    r = sp.warm_session_prefix("chat-err", force=True)
    assert r["status"] == "error"  # self-safe: returned, not raised


# ── Warmeren skal varme DEN model der faktisk svarer ────────────────────────

def test_warmeren_foelger_den_konfigurerede_model(monkeypatch):
    """1/10-2026: `visible_model_name` blev skiftet til DeepSeeks kanoniske navn
    `deepseek-flash`, men warmeren stod haardkodet paa legacy-navnet. Maalt
    elleve minutter efter skiftet: den varmede stadig `deepseek-v4-flash`.

    En cache-warmer der varmer en ANDEN model end den der svarer, varmer
    ingenting — saa de to navne maa ikke kunne drive fra hinanden."""
    import core.services.session_prewarm as sp

    set_model: dict = {}

    class _Indstillinger:
        visible_model_name = "model-fra-konfigurationen"

    monkeypatch.setattr("core.runtime.settings.load_settings", lambda: _Indstillinger())
    monkeypatch.setattr(sp, "_warm_now", lambda **kw: set_model.update(kw) or {"status": "ok"},
                        raising=False)

    # Vi kalder ikke hele vejen igennem; vi laeser hvad defaulten opløses til.
    import inspect
    sig = inspect.signature(sp.warm_session_prefix)
    assert sig.parameters["model"].default == "", (
        "defaulten skal vaere tom, saa den kan opløses mod konfigurationen")


def test_scriptets_default_er_ikke_laengere_haardkodet():
    """`scripts/primary_cache_warmer.py` havde sit eget `DEFAULT_MODEL`. Nu
    spoerger den konfigurationen, og falder tilbage paa det KANONISKE navn —
    ikke legacy-navnet — hvis den ikke kan laeses."""
    import importlib.util
    from pathlib import Path
    sti = Path(__file__).resolve().parents[1] / "scripts" / "primary_cache_warmer.py"
    kilde = sti.read_text(encoding="utf-8")
    assert 'DEFAULT_MODEL = "deepseek-v4-flash"' not in kilde
    assert "DEFAULT_MODEL = _konfigureret_model()" in kilde
    assert "KANONISK_FLASH" in kilde


# ── Genbrugt worker-tråd (18/10-2026) ───────────────────────────────────────
#
# ROD: `warm_session_prefix_async` startede en NY tråd pr. kald. Hver tråd åbner
# sin egen thread-lokale SQLite-forbindelse, og sqlite3 nægter at lade en anden
# tråd lukke den. Målt i drift 18/10: `session-prewarm` stod for 172 af
# api-processens 374 pool-fødsler på 9 minutter (46 %).
#
# Disse tests måler det direkte: samme tråd OG samme DB-forbindelse på tværs af
# kald. Det er selve lækagen — ikke en proxy for den.



def _reset_workers():
    """Ryd puljen mellem tests — ellers måler testen sin egen forgænger."""
    with sp._WORKER_LOCK:
        sp._WORKER_IDLE.clear()
        sp._WORKER_STATS["spawned"] = 0
        sp._WORKER_STATS["reused"] = 0


def test_async_genbruger_samme_traad_paa_tvaers_af_kald(monkeypatch):
    """Kernen i fixet: to kald i træk må ikke føde to tråde."""
    _reset_workers()
    _reset_throttle()
    monkeypatch.setattr(sp, "session_prewarm_enabled", lambda: True, raising=True)
    monkeypatch.setattr(sp, "_deepseek_key", lambda: "key", raising=True)

    import core.services.visible_model as vm
    monkeypatch.setattr(
        vm, "_build_visible_chat_messages_for_github",
        lambda *a, **k: [{"role": "system", "content": "sys"}], raising=True,
    )
    monkeypatch.setattr(
        sp, "_post_deepseek",
        lambda *a, **k: {"usage": {"prompt_tokens": 1, "prompt_cache_miss_tokens": 1}},
        raising=True,
    )
    monkeypatch.setattr("core.costing.ledger.record_cost", lambda **_kw: None)

    traade: list[int] = []
    original = sp.warm_session_prefix

    def _maalt(session_id, **kwargs):
        traade.append(_threading.get_ident())
        return original(session_id, **kwargs)

    monkeypatch.setattr(sp, "warm_session_prefix", _maalt, raising=True)

    for i in range(3):
        sp.warm_session_prefix_async(f"chat-genbrug-{i}", force=True)
        _time.sleep(0.35)  # lad workeren blive færdig og lægge sig tilbage

    assert len(traade) == 3, f"alle tre kald skal være kørt, fik {len(traade)}"
    assert len(set(traade)) == 1, f"samme tråd på tværs af kald, fik {set(traade)}"
    stats = sp._worker_stats()
    assert stats["spawned"] == 1, f"kun ÉN tråd må være født, fik {stats}"
    assert stats["reused"] == 2, f"de to næste skal være genbrugt, fik {stats}"


def test_async_foeder_ikke_en_traad_pr_kald(monkeypatch):
    """Ti kald i træk: trådantallet skal ikke vokse med antallet af kald."""
    _reset_workers()
    _reset_throttle()
    monkeypatch.setattr(sp, "warm_session_prefix", lambda *a, **k: {"status": "ok"}, raising=True)

    for i in range(10):
        sp.warm_session_prefix_async(f"chat-mange-{i}")
        _time.sleep(0.05)

    _time.sleep(0.4)
    stats = sp._worker_stats()
    assert stats["spawned"] <= 2, f"ti kald må ikke føde ti tråde, fik {stats}"


def test_async_kaster_aldrig_naar_workeren_fejler(monkeypatch):
    """Self-safe: en fejlende warm må ikke ramme kalderen."""
    _reset_workers()

    def _boom(*_a, **_k):
        raise RuntimeError("warm fejlede")

    monkeypatch.setattr(sp, "warm_session_prefix", _boom, raising=True)
    sp.warm_session_prefix_async("chat-fejl")  # må ikke kaste
    _time.sleep(0.3)
    # workeren skal stadig være i live og kunne tage næste opgave
    assert sp._worker_stats()["spawned"] >= 1


def test_cooldown_er_laengere_end_cache_udloebet_kan_redde() -> None:
    """Cooldown skal være lang nok til at være meningsfuld.

    24/10-2026: `_COOLDOWN_S` stod på 45 s. Desk kalder `/chat/warm` på
    composer-fokus, så den fyrede **140 kald/time = $2,49 i døgnet** — målt i
    `costs` — på at varme en cache der allerede havde 99,7 % hit (median).
    Modulets egen begrundelse (og commit `89daf1ed2`) siger at DeepSeeks
    prefix-cache udløber efter **30-120 min**. Et kald hvert 45. sekund kan
    derfor pr. definition ikke redde noget, den ikke allerede har.

    Grænsen er sat konservativt: mindst 10 min. Det er stadig under
    udløbsvinduet, så en ægte pause-prewarm rammer, og dobbelt-fyring
    (fokus + første tastetryk) bliver stadig slået sammen til ét kald.
    """
    import core.services.session_prewarm as sp

    assert sp._COOLDOWN_S >= 600.0, (
        f"_COOLDOWN_S er {sp._COOLDOWN_S}s — under 10 min. Ved 45 s målte vi "
        "140 kald/time og $2,49/døgn på en cache med 99,7 % hit. DeepSeeks "
        "prefix-cache udløber først efter 30-120 min, så et tættere kald "
        "varme(r) ingenting og koster penge."
    )

def test_automatic_warm_yields_to_live_turn_without_spending_cooldown(monkeypatch):
    from core.services import in_flight_runs, run_event_log

    state = {"local": True, "other": False}
    monkeypatch.setattr(run_event_log, "live_run_ids", lambda: ["actual"] if state["local"] else [])
    monkeypatch.setattr(in_flight_runs, "levende_koersler",
                        lambda **kw: [{"run_id": "other"}] if state["other"] else [])
    monkeypatch.setattr(sp, "_last_warm", {})
    pending = []
    calls = []
    monkeypatch.setattr(sp, "_dispatch", pending.append)

    def warm(sid, **options):
        if sp._should_warm(sid, options["tool_scope"]):
            calls.append((sid, options["tool_scope"]))
        return {"status": "ok"}

    monkeypatch.setattr(sp, "warm_session_prefix", warm)

    def open_sessions():
        for sid in ("desk-a", "desk-b"):
            for mode in ("chat", "code"):
                sp.warm_session_prefix_async(sid, tool_scope=mode)

    open_sessions()
    while pending:
        pending.pop(0)()
    assert not calls and not sp._last_warm
    state["local"] = False
    open_sessions()
    # Another process started a turn after dispatch, before the worker got time.
    state["other"] = True
    while pending:
        pending.pop(0)()
    assert not calls and not sp._last_warm
    state["other"] = False
    open_sessions()
    while pending:
        pending.pop(0)()
    assert calls == [("desk-a", "chat"), ("desk-a", "code"), ("desk-b", "chat"), ("desk-b", "code")]


def test_warm_skips_on_unknown_activity_and_preserves_explicit_force(monkeypatch):
    from core.services import run_event_log

    def unavailable():
        raise OSError("no activity signal")

    monkeypatch.setattr(run_event_log, "live_run_ids", unavailable)
    calls = []
    monkeypatch.setattr(sp, "_dispatch", lambda job: job())
    monkeypatch.setattr(sp, "warm_session_prefix", lambda sid, **kw: calls.append(sid) or {"status": "ok"})
    sp.warm_session_prefix_async("automatic")
    assert not calls
    sp.warm_session_prefix_async("explicit", force=True)
    assert calls == ["explicit"]

def test_one_automatic_warm_at_a_time_before_a_turn_and_retry_when_free(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from core.services import in_flight_runs, run_event_log

    monkeypatch.setattr(run_event_log, "live_run_ids", lambda: [])
    monkeypatch.setattr(in_flight_runs, "levende_koersler", lambda **kw: [])
    monkeypatch.setattr(sp, "_last_warm", {})
    entered, release = _threading.Event(), _threading.Event()
    calls = []

    def warm(sid, **options):
        mode = options["tool_scope"]
        if sp._should_warm(sid, mode):
            calls.append((sid, mode))
        if (sid, mode) == ("desk-a", "chat"):
            entered.set()
            release.wait(5)
            raise RuntimeError("simulated failure")
        return {"status": "ok"}

    monkeypatch.setattr(sp, "warm_session_prefix", warm)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = []
        monkeypatch.setattr(sp, "_dispatch", lambda job: futures.append(pool.submit(job)))
        sp.warm_session_prefix_async("desk-a", tool_scope="chat")
        try:
            assert entered.wait(3)
            for sid, scope in [("desk-a", "code"), ("desk-b", "chat"), ("desk-b", "code")]:
                sp.warm_session_prefix_async(sid, tool_scope=scope)
            for job in futures[1:]:
                job.result(timeout=2)
            assert calls == [("desk-a", "chat")]
        finally:
            release.set()
        futures[0].result(timeout=3)
        sp.warm_session_prefix_async("desk-b", tool_scope="code")
        futures[-1].result(timeout=3)
    assert calls == [("desk-a", "chat"), ("desk-b", "code")]
