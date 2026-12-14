"""G3: HarnessProfile — capability-laget pr. provider+model (MN-003).

Krav (Bjoern 9/12-2026): G3 er model-native provider-adapter, ikke query-adgang.
Det foerste skridt er et versionsstyret capability-lag der kan aflaeses ét sted.

Det der testes her er ikke at profilen har mange felter, men at den ikke
PASTAAR noget den ikke kan bevise: ukendte felter skal vaere ``unknown``, og
en route vi ikke kender maa ikke faa et gæt der ligner en maaling.
"""
from __future__ import annotations

from core.services import harness_profile as hp


# ── 1. kendt route: felterne udfyldes fra de faktiske kilder ──────────────

def test_deepseek_chat_completions_aflaeses_korrekt():
    p = hp.resolve("deepseek", "deepseek-v4-flash")
    assert p.api_family == "chat-completions"
    assert p.native_tools == "supported"
    assert p.discovery == "static"
    assert p.source == "cheap_provider_catalogue"


def test_thinking_model_faar_native_reasoning_kontinuitet():
    """Kun den model der FAKTISK kraever reasoning_content tilbage."""
    p = hp.resolve("deepseek", "deepseek-v4-flash")
    assert p.reasoning_continuity == "native"


def test_ikke_thinking_model_faar_ikke_paastanden():
    p = hp.resolve("deepseek", "en-model-uden-thinking")
    assert p.reasoning_continuity == "unknown"


# ── 2. ukendt route: ingen gæt ────────────────────────────────────────────

def test_ukendt_provider_giver_ukendte_felter():
    p = hp.resolve("findes-ikke", "en-model")
    assert p.api_family == "unknown"
    assert p.native_tools == "unknown"
    assert p.discovery == "unknown"
    assert p.reasoning_continuity == "unknown"
    assert p.source == "ukendt"


def test_ukendt_provider_kaster_ikke():
    """Et opslag maa aldrig vaelte et kaldested — det skal svare ærligt."""
    p = hp.resolve("", "")
    assert p.api_family == "unknown"
    assert p.id.startswith("?")


# ── 3. det der IKKE er bygget maa ikke se bygget ud ───────────────────────

def test_ptc_og_parallel_native_er_ikke_paastaaet():
    """G4 er ikke bygget. Profilen maa ikke love det."""
    for provider, model in (("deepseek", "deepseek-v4-flash"), ("ollama", "gemma4:31b")):
        p = hp.resolve(provider, model)
        assert p.ptc_presentation == "none"
        assert p.parallel_native == "unknown"


def test_profilen_er_versionsstyret():
    p = hp.resolve("deepseek", "deepseek-v4-flash")
    assert p.version == hp.PROFILE_VERSION
    assert p.canonical_schema_version == hp.CANONICAL_SCHEMA_VERSION
    assert p.cache_policy_version == hp.CACHE_POLICY_VERSION
    assert p.id == "deepseek:deepseek-v4-flash"


# ── 4. ren laesning: ingen bivirkning ─────────────────────────────────────

def test_resolve_er_ren_og_giver_samme_svar():
    a = hp.resolve("deepseek", "deepseek-v4-flash")
    b = hp.resolve("deepseek", "deepseek-v4-flash")
    assert a == b
    assert a.as_dict()["api_family"] == "chat-completions"


def test_surface_taeller_ukendte_familier():
    surface = hp.build_harness_profile_surface()
    assert surface["active"] is True
    assert surface["signals"]["routes"] > 0
    # Parallelle native kald er ikke maalt nogen steder — tallet skal vaere 0,
    # ikke et skoen.
    assert surface["signals"]["parallel_native_measured"] == 0
    assert surface["signals"]["ptc_enabled"] == 0
