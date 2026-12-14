"""Dommeren på den lokale GPU — gratis vej, ingen USD-gate.

Hvad testene fæstner
--------------------
(7/12-2026) Bjørn: «Kan du ikk bruge ollama cloud til dommeren?» Målt først:
hans ollama-cloud-konto havde nået sin månedlige grænse, så cloud-vejen var
lukket. Den lokale model på GPU'en virkede derimod — 2-3 sekunder, gyldig
JSON i skalaen, og skeptisk på den rigtige måde (en grøn test uden
adfærdsbevis gav `partial`, ikke `solved`).

Derfor er standarden nu den lokale model. Det rejser ét spørgsmål som disse
tests besvarer: skal budgetgaten blokere den?

Nej — men kun fordi der ikke er noget at betale. Gaten værner om PENGE.
En lokal model har ingen USD-udgift, så en gate der blokerer den er en bremse
uden formål. En *cloud*-model på samme daemon er en anden sag: den bruger
abonnement eller kredit, og så skal gaten virke som før.

Det er hele skelnen: `judge_provider_is_free()` siger om der er penge i
kaldet, ikke om provideren hedder ollama.

(7/12-2026) GPT's review fangede at den første udgave afgjorde dette på
modelnavnets suffiks alene, mens docstringen lovede det modsatte: en
cloud-model uden ``:cloud`` i navnet blev behandlet som gratis. Gaten så
konservativ ud og var eftergivende. Fritagelsen kræver nu strukturelt bevis
fra daemonen — se `test_hentet_model_har_modelfil_cloud_model_har_ikke`.
"""

from __future__ import annotations

import json

import pytest

from core.services import delivery_verdict as dv


@pytest.fixture(autouse=True)
def _ophæv_betalt(monkeypatch):
    """Disse tests måler den GRATIS vej, så fixturen i test_delivery_verdict.py
    gælder ikke her. Vi sætter env eksplicit i stedet."""
    monkeypatch.delenv(dv._JUDGE_PROVIDER_ENV, raising=False)
    monkeypatch.delenv(dv._JUDGE_MODEL_ENV, raising=False)
    monkeypatch.delenv(dv._JUDGE_OLLAMA_URL_ENV, raising=False)


def _evidens() -> dict:
    return dv.gather_delivery_evidence(
        mandate="Ret knækket i checkout-flowet og tilføj en regressionstest.",
        provider="codex-cli",
        model="default",
        delivery_text="Jeg har rettet knækket og tilføjet testen.",
        changed_files=["core/checkout.py", "tests/test_checkout.py"],
        files_measured=True,
        test_results=[{"command": "pytest tests/test_checkout.py", "outcome": "ok"}],
        stream_parsed=True,
    )


def test_lokal_model_er_gratis_og_springer_gaten_over(monkeypatch):
    """Standardvejen er ollama med en lokal model — altså ingen udgift."""
    assert dv._DEFAULT_JUDGE_PROVIDER == "ollama"
    monkeypatch.setattr(dv, "_ollama_model_is_local", lambda m: True)
    assert dv.judge_provider_is_free() is True


def test_cloud_model_paa_samme_daemon_er_ikke_gratis(monkeypatch):
    """En cloud-model bruger abonnement eller kredit. Gaten skal virke."""
    monkeypatch.setenv(dv._JUDGE_PROVIDER_ENV, "ollama")
    monkeypatch.setattr(dv, "_ollama_model_is_local", lambda m: False)
    monkeypatch.setenv(dv._JUDGE_MODEL_ENV, "deepseek-v4-pro:cloud")
    assert dv.judge_provider_is_free() is False

    # Også den anden observerede markering (bindestreg, ikke kolon).
    monkeypatch.setenv(dv._JUDGE_MODEL_ENV, "gemma4:31b-cloud")
    assert dv.judge_provider_is_free() is False


def test_betalt_provider_er_ikke_gratis(monkeypatch):
    monkeypatch.setenv(dv._JUDGE_PROVIDER_ENV, "deepseek")
    monkeypatch.setenv(dv._JUDGE_MODEL_ENV, "deepseek-chat")
    assert dv.judge_provider_is_free() is False


def test_ukendt_ollama_model_uden_cloud_markering_er_betalt(monkeypatch):
    """GPT's review 7/12-2026: navnet er ikke et bevis.

    Den forrige udgave afgjorde frihed på suffikset alene, så en cloud-model
    der hed noget andet end ``*:cloud`` slap gennem pengegaten som gratis.
    Fritagelsen kræver nu strukturelt bevis fra daemonen.
    """
    monkeypatch.setenv(dv._JUDGE_PROVIDER_ENV, "ollama")
    monkeypatch.setenv(dv._JUDGE_MODEL_ENV, "et-nyt-cloud-navn-uden-markering")
    monkeypatch.setattr(dv, "_ollama_model_is_local", lambda m: False)
    assert dv.judge_provider_is_free() is False, (
        "en model uden cloud-markering blev behandlet som gratis uden bevis "
        "for at den ligger lokalt"
    )


def test_daemon_der_ikke_svarer_goer_modellen_betalt(monkeypatch):
    """Kan lokal-tilstanden ikke måles, er svaret «betalt» — ikke «gratis».

    Fail-closed: en gate der åbner når den ikke kan læse sin egen betingelse
    er ikke en gate. Samme kontrakt som ``unknown`` i budgettet.
    """
    monkeypatch.setenv(dv._JUDGE_PROVIDER_ENV, "ollama")

    def _nede(*a, **k):
        raise OSError("daemonen svarer ikke")

    monkeypatch.setattr(dv.urllib_request, "urlopen", _nede)
    assert dv.judge_provider_is_free() is False


def test_hentet_model_har_modelfil_cloud_model_har_ikke(monkeypatch):
    """Det strukturelle signal gaten bygger på.

    Målt 7/12-2026 på alle 13 modeller på daemonen: hentede modeller har
    ``modelfile``/``license``/``parameters`` i ``/api/show``; cloud-modeller
    har ingen af dem, fordi de proxies til ollama.com i stedet for at ligge
    på disken. Signalet var enigt med navnekonventionen på alle 13 — men
    det er strukturen der bærer, ikke navnet.
    """
    def _svar(payload: dict):
        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps(payload).encode()

        return lambda *a, **k: _Resp()

    monkeypatch.setattr(dv.urllib_request, "urlopen",
                        _svar({"modelfile": "FROM /models/x", "license": "mit"}))
    assert dv._ollama_model_is_local("qwen3:4b") is True

    monkeypatch.setattr(dv.urllib_request, "urlopen",
                        _svar({"capabilities": ["completion"], "thinking": True}))
    assert dv._ollama_model_is_local("deepseek-v4-pro:cloud") is False


def test_gratis_vej_afgiver_dom_selv_med_loft_paa_nul(monkeypatch):
    """Kernen i valget: fail-closed-loftet på 0 må ikke blokere en gratis dom.

    Uden denne gren ville Bjørns fail-closed-valg slå dommeren helt fra, selv
    om den kører på hans egen GPU og ikke koster en krone.
    """
    monkeypatch.setattr(dv, "_judge_cap_usd", lambda: 0.0)
    monkeypatch.setattr(dv, "_ollama_model_is_local", lambda m: True)

    def _svar(**k):
        return {"message": {"content": json.dumps(
            {"verdict": "solved", "reason": "evidensen viser det"})},
            "prompt_eval_count": 100, "eval_count": 20}

    import core.services.delivery_verdict as _dv

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(_svar()).encode()

    monkeypatch.setattr(_dv.urllib_request, "urlopen", lambda *a, **k: _Resp())
    monkeypatch.setattr("core.services.ollama_usage.bogfoer_ollama_kald",
                        lambda **k: 0.0)

    dom = dv.judge_delivery(_evidens())
    assert dom["verdict"] == dv.SOLVED, (
        f"den gratis vej blev blokeret af et USD-loft: {dom!r}"
    )


def test_cloud_vej_blokeres_stadig_af_gaten(monkeypatch):
    """Modstykket: samme daemon, cloud-model, intet budget → ingen dom."""
    monkeypatch.setenv(dv._JUDGE_PROVIDER_ENV, "ollama")
    monkeypatch.setenv(dv._JUDGE_MODEL_ENV, "deepseek-v4-pro:cloud")
    monkeypatch.setattr(dv, "_judge_cap_usd", lambda: 0.0)
    monkeypatch.setattr(dv, "_ollama_model_is_local", lambda m: False)

    kaldt: list = []
    monkeypatch.setattr(dv, "_call_judge_ollama",
                        lambda *a, **k: kaldt.append(1) or "{}")

    dom = dv.judge_delivery(_evidens())
    assert dom["reason"] == "judge_budget_denied"
    assert kaldt == [], "cloud-modellen blev kaldt uden godkendt budget"


def test_ollama_kaldet_bogfoeres_paa_dommer_lanen(monkeypatch):
    """Forbruget skal stadig kunne henføres — også på ollama-vejen."""
    fanget: dict = {}

    def _bogfoer(**k):
        fanget.update(k)
        return 0.0

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({
                "message": {"content": '{"verdict": "solved", "reason": "ok"}'},
                "prompt_eval_count": 250,
                "eval_count": 30,
                "prompt_eval_cached_count": 100,
            }).encode()

    monkeypatch.setattr(dv.urllib_request, "urlopen", lambda *a, **k: _Resp())
    monkeypatch.setattr("core.services.ollama_usage.bogfoer_ollama_kald", _bogfoer)

    dv._call_judge_ollama("prompt", timeout_s=5.0)
    assert fanget.get("lane") == "delivery_judge"
    assert fanget.get("provider") == "ollama"
    assert fanget.get("input_tokens") == 250
    assert fanget.get("cache_hit_tokens") == 100
    assert fanget.get("cache_miss_tokens") == 150, (
        "cache-split mangler: alt input ville blive prissat som dyr miss"
    )


def test_thinking_modeller_maa_ikke_braende_svaret(monkeypatch):
    """En thinking-model må ikke returnere tomt, fordi reasoning spiser alt.

    Målt 7/12-2026 mod ``deepseek-v4-pro:cloud``: med ``num_predict=300`` kom
    928 tegn ``thinking`` og 0 tegn ``content``; med 1200 kom 3613 tegn
    ``thinking`` og stadig 0 tegn. Uden ``think: false`` i payloaden ville
    dommeren derfor altid melde «ollama svarede tomt» på en cloud-model —
    og hver leverance ville blive ``unverifiable`` af en forkert grund.
    """
    fanget: dict = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({
                "message": {"content": '{"verdict": "solved", "reason": "ok"}'},
                "prompt_eval_count": 10,
                "eval_count": 5,
            }).encode()

    def _fang(req, *a, **k):
        fanget.update(json.loads(req.data.decode("utf-8")))
        return _Resp()

    monkeypatch.setattr(dv.urllib_request, "urlopen", _fang)
    monkeypatch.setattr("core.services.ollama_usage.bogfoer_ollama_kald",
                        lambda **k: 0.0)

    dv._call_judge_ollama("prompt", timeout_s=5.0)
    assert fanget.get("think") is False, (
        "think-flaget mangler: en thinking-model brænder token-budgettet på "
        "reasoning og returnerer tomt content"
    )
