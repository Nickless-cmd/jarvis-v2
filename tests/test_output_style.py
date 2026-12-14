"""Svarstil pr. bruger — core.context.output_style."""
from __future__ import annotations

import json

import pytest

from core.context import output_style as os_


@pytest.fixture
def kv(monkeypatch, tmp_path):
    lager: dict = {}
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value",
                        lambda k, d=None: lager.get(k, d))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value",
                        lambda k, v: lager.__setitem__(k, v))
    monkeypatch.setattr("core.runtime.config.CONFIG_DIR", tmp_path)
    return lager


def test_standard_uden_valg(kv):
    assert os_.hent_stil("u-a") == "balanced"
    assert os_.hint_for_bruger("u-a") == ""


def test_valget_er_pr_bruger(kv):
    os_.saet_stil("u-a", "concise")
    assert os_.hent_stil("u-a") == "concise"
    # En anden brugers valg må ikke styre dette svar.
    assert os_.hent_stil("u-b") == "balanced"


def test_hint_naevner_ingen_navn(kv):
    for stil in ("concise", "detailed", "technical"):
        os_.saet_stil("u-a", stil)
        h = os_.hint_for_bruger("u-a")
        assert h.startswith("Output style:")
        assert "Bjørn" not in h


def test_laengdevalg_regulerer_kernen_uden_at_slukke_hierarki(kv):
    os_.saet_stil("u-a", "concise")
    kort = os_.hint_for_bruger("u-a")
    assert "shared chat core down in length, not in presence" in kort
    assert "preserve useful headings or bullets" in kort

    os_.saet_stil("u-a", "detailed")
    assert "readable hierarchy" in os_.hint_for_bruger("u-a")


def test_ukendt_stil_og_ingen_bruger_afvises(kv):
    with pytest.raises(ValueError):
        os_.saet_stil("u-a", "poetisk")
    with pytest.raises(ValueError):
        os_.saet_stil("", "concise")


def test_gammel_fil_er_faldback(kv, tmp_path):
    (tmp_path / "jarvisx_prefs.json").write_text(json.dumps({"output_style": "technical"}))
    assert os_.hent_stil("u-a") == "technical"
    os_.saet_stil("u-a", "concise")
    assert os_.hent_stil("u-a") == "concise"


def test_prompt_contract_bruger_modulet():
    """Kilde-vagt via AST: prompt_contract kalder hint_for_bruger og læser ikke filen selv."""
    import ast
    import inspect
    from core.services import prompt_contract
    kilde = inspect.getsource(prompt_contract)
    navne = {n.id for n in ast.walk(ast.parse(kilde)) if isinstance(n, ast.Name)}
    assert "hint_for_bruger" in navne
    assert "jarvisx_prefs.json" not in kilde


def test_tur_bruger_samtalens_ejers_arbejdsrum(kv, monkeypatch):
    """Valget gemmes under arbejdsrummet og findes igen, selv når turens
    kontekst er tom — ejerens stempel slås op til hans arbejdsrum."""
    monkeypatch.setattr("core.services.chat_sessions.get_session_owner", lambda sid: "id-123")
    monkeypatch.setattr("core.identity.session_access.arbejdsrum_for",
                        lambda u: {"id-123": "rum-a"}.get(u, u))
    os_.saet_stil("rum-a", "technical")
    assert os_.rum_for_tur("sess-1") == "rum-a"
    assert os_.hint_for_bruger(os_.rum_for_tur("sess-1")).startswith("Output style: TECHNICAL")


def test_tur_uden_ejer_falder_tilbage_til_anmodningens_rum(kv, monkeypatch):
    monkeypatch.setattr("core.services.chat_sessions.get_session_owner", lambda sid: "")
    from core.identity.workspace_context import current_workspace_name
    assert os_.rum_for_tur("sess-x") == current_workspace_name()


def test_chat_style_er_pr_bruger_og_fletter_updates(kv):
    assert os_.hent_chat_style("u-a") == os_.CHAT_STYLE_DEFAULTS
    profil = os_.saet_chat_style("u-a", {"tone": "playful", "emoji": "expressive"})
    assert profil["tone"] == "playful"
    assert profil["emoji"] == "expressive"
    assert profil["visuals"] == "adaptive"
    assert os_.hent_chat_style("u-b") == os_.CHAT_STYLE_DEFAULTS


def test_chat_style_afviser_ukendte_felter_og_vaerdier(kv):
    with pytest.raises(ValueError):
        os_.saet_chat_style("u-a", {"tone": "robot"})
    with pytest.raises(ValueError):
        os_.saet_chat_style("u-a", {"hemmelig": "ja"})


# ── adhd: ayghri/i-have-adhd vendoret 1:1 ────────────────────────────────────

_UPSTREAM_SHA256 = "88955c019bbb1419ff4b49dbb1f80a867467de6233d7865af2e06a7d7b76c7d3"  # pragma: allowlist secret — SHA-256 af upstream-filen, ikke en nøgle


def test_adhd_skill_er_byte_identisk_med_upstream():
    import hashlib
    assert hashlib.sha256(os_._ADHD_SKILL.read_bytes()).hexdigest() == _UPSTREAM_SHA256


def test_adhd_er_en_gyldig_stil_og_staar_ikke_i_standarden(kv):
    assert "adhd" in os_.STILE
    assert os_.saet_stil("u-a", "adhd") == "adhd"
    assert os_.hent_stil("u-a") == "adhd"
    assert os_.hent_stil("u-b") == "balanced"
    assert os_.hint_for_bruger("u-b") == ""


def test_adhd_hint_er_skillens_krop_uden_frontmatter_plus_adapter(kv):
    os_.saet_stil("u-a", "adhd")
    h = os_.hint_for_bruger("u-a")
    raw = os_._ADHD_SKILL.read_text(encoding="utf-8")
    krop = raw[raw.index("\n---\n", 4) + 5:].strip()
    assert h == krop + "\n\n" + os_._ADHD_ADAPTER
    assert not h.startswith("---")
    assert "disable-model-invocation" not in h
    assert "### 10. No preamble, no recap, no closing pleasantries" in h
    assert h.rstrip().endswith("Svarstil must be set to Normal in settings.")
    assert "Bjørn" not in h


def test_adhd_hint_er_tom_naar_filen_mangler(kv, monkeypatch, tmp_path):
    os_.saet_stil("u-a", "adhd")
    monkeypatch.setattr(os_, "_ADHD_SKILL", tmp_path / "findes-ikke.md")
    assert os_.hint_for_bruger("u-a") == ""


def test_de_andre_stile_er_uaendrede_af_adhd(kv):
    for stil in ("concise", "detailed", "technical"):
        os_.saet_stil("u-a", stil)
        assert os_.hint_for_bruger("u-a") == os_._HINTS[stil]
