"""Hemmeligheder ud af PROMPTEN — men ikke ud af det han redigerer.

Alle noegler herunder er OPDIGTEDE og indeholder ordet EKSEMPEL, saa den der
senere auditerer .secrets.baseline kan se paa ét blik at de er ufarlige.

Den vigtigste test her er `test_redigerings_stien_er_uroert`. Renser man
tool-resultater, laeser Jarvis en konfigfil, faar masken tilbage og skriver
den tilbage ved naeste redigering — vaernet ville oedelaegge noeglerne i
stedet for at beskytte dem.
"""
import pytest

from core.services.secret_redaction import contains_secret, read_for_prompt, redact


@pytest.mark.parametrize("hemmelig", [
    "sk-EKSEMPELnoegle1234567890",
    "ghp_EKSEMPELtoken1234567890AB",
    "AKIAEKSEMPEL12345678",
    "xoxb-EKSEMPEL1234567890",
    "glpat-EKSEMPELnoegle1234",
])
def test_kendte_noegleformer_maskeres(hemmelig):
    ud = redact(f"her er den: {hemmelig} slut")
    assert hemmelig not in ud
    assert "slut" in ud, "resten af teksten skal overleve"


def test_tildeling_beholder_navnet_men_skjuler_vaerdien():
    """Man skal stadig kunne SE at der stod en nøgle — og hvilken slags."""
    ud = redact("api_key = EKSEMPELvaerdi1234567890")
    assert "api_key" in ud
    assert "EKSEMPELvaerdi1234567890" not in ud


def test_almindelige_tal_er_ikke_hemmeligheder():
    """Et vaern der raaber ved hvert tal laerer én at overse det."""
    for t in ("port: 8080", "token: 42", "timeout = 30", "version: 0.2.10"):
        assert redact(t) == t, t


def test_ren_tekst_er_uroert():
    t = "En helt normal dagbogsnote om arbejdet i dag, med æøå."
    assert redact(t) == t
    assert contains_secret(t) is False


def test_manglende_fil_giver_None_ikke_tom_streng(tmp_path):
    """Kaldere skelner paa `is None`; '' ville faa en manglende fil til at se tom ud."""
    assert read_for_prompt(str(tmp_path / "findes-ikke.md")) is None


def test_tom_fil_giver_tom_streng(tmp_path):
    p = tmp_path / "tom.md"; p.write_text("")
    assert read_for_prompt(str(p)) == ""


def test_noegle_i_workspace_fil_naar_ikke_prompten(tmp_path):
    p = tmp_path / "MEMORY.md"
    p.write_text("min note\napi_key: sk-EKSEMPELnoegle1234567890\nmere note")
    ud = read_for_prompt(str(p))
    assert "sk-EKSEMPELnoegle1234567890" not in ud
    assert "min note" in ud and "mere note" in ud


def test_redigerings_stien_er_UROERT(tmp_path):
    """Den delte laeser maa IKKE redigere — ellers skrives masken tilbage.

    Det er hele grunden til at der findes to funktioner med hver sit navn.
    """
    from core.services.workspace_crypto import read_text_for_path
    p = tmp_path / "config.json"
    hemmelig = 'api_key: sk-EKSEMPELnoegle1234567890'
    p.write_text(hemmelig)
    assert read_text_for_path(str(p)) == hemmelig, \
        "redigerings-laeseren skal give den AEGTE tekst tilbage"


def test_tool_resultater_roeres_heller_ikke():
    """Samme grund: han redigerer ud fra dem."""
    from core.services.simple_tool_executor import _finalize_call
    from core.tools.simple_tools import format_tool_result_for_model as fmt
    tok = {"name": "read_file", "arguments": {}, "signature": "x", "soft_warn": ""}
    r = _finalize_call(tok, {"status": "ok", "text": "api_key: sk-EKSEMPELnoegle1234567890"},
                       controller=None, exec_fmt=fmt)
    assert "sk-EKSEMPELnoegle1234567890" in r["result_text"]


def test_authorization_bearer_maskeres():
    """MELLEMRUM, ikke kolon — saa tildelings-moensteret ramte den ikke.
    Fundet 9/9-2026 ved at maale de gemte vaerktoejsresultater: 84 matchede et
    token-moenster, og 62 havde det i argumenterne, naesten alle en
    `curl -H "Authorization: Bearer …"`. Den form gaar ogsaa i prompten.
    """
    from core.services.secret_redaction import redact
    ud = redact('curl -H "Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345"')
    assert "abcdefghijklmnopqrstuvwxyz012345" not in ud
    assert "Bearer" in ud


@pytest.mark.parametrize("tekst", [
    "Bearer token er et begreb i OAuth",
    "han er en bearer of bad news",
    "bearer kort",
])
def test_ordet_bearer_i_prosa_maskeres_ikke(tekst):
    """Moensteret kraever en laang, token-agtig hale. Ellers ville dansk og
    engelsk prosa blive maskeret i prompten — praecis den fejl `sk-` allerede
    havde med et filnavn."""
    from core.services.secret_redaction import redact
    assert redact(tekst) == tekst


# ── R3 (review 7/12-2026): tre hemmelighedstyper der slap igennem ─────────────
# Alle værdier er opdigtede og bygges af dele, så .secrets.baseline ikke flagger.
_DISCORD = "MTIzNDU2" + "EKSEMPEL1234567890" + "." + "GabcDE" + "." + "EKSEMPEL" + "x" * 20
_AWS_SECRET = "wJalrXUtnFEMI" + "/K7MDENG/bPxRfiC" + "YEKSEMPELKE"  # pragma: allowlist secret


@pytest.mark.parametrize("tekst, hemmelig", [
    (f"DISCORD_TOKEN={_DISCORD}", _DISCORD),
    (f"bot token {_DISCORD} slut", _DISCORD),
    ("postgres://admin:" + "EKSEMPELpw123" + "@db.internal:5432/x", "EKSEMPELpw123"),
    ("redis://:" + "EKSEMPELpw456" + "@cache:6379", "EKSEMPELpw456"),
    (f"secret {_AWS_SECRET}", _AWS_SECRET),
    (f"aws_secret_access_key = {_AWS_SECRET}", _AWS_SECRET),
])
def test_r3_discord_url_credentials_og_aws_secret_maskeres(tekst, hemmelig):
    ud = redact(tekst)
    assert hemmelig not in ud
    assert "[hemmelighed fjernet]" in ud
    assert contains_secret(tekst)


def test_r3_url_credentials_bevarer_vaert_og_bruger():
    ud = redact("postgres://admin:" + "EKSEMPELpw123" + "@db.internal:5432/x")
    assert ud.startswith("postgres://admin:")
    assert "@db.internal:5432/x" in ud


@pytest.mark.parametrize("ufarlig", [
    "https://example.com/path",                      # URL uden credentials
    "mailto:bjorn@example.com",
    "version 1.2.3 af pakken",
    "eyJhbGciOiJ" + "IUzI1NiJ9.eyJzdWIiOiIx" + "MjM0In0.sig",  # JWT håndteres af bearer-mønstret
])
def test_r3_nye_moenstre_rammer_ikke_ufarligt(ufarlig):
    assert redact(ufarlig) == ufarlig


# ── R9 (review 7/12-2026): redaktion skal ske på VÆRDIERNE, ikke på JSON ──────
from core.services.secret_redaction import redact_structure  # noqa: E402

_NOEGLE = "sk-" + "EKSEMPEL1234567890abcdef"


@pytest.mark.parametrize("foran", ["\n", "\t", "linje1\n", "a\tb\n"])
def test_r9_redact_structure_maskerer_efter_linjeskift_og_tab(foran):
    """json.dumps skriver \\n som to tegn, så `\\bsk-` stod efter bogstavet n."""
    for tekst in (f"{foran}{_NOEGLE}", f"{foran}api_key=EKSEMPELvaerdi123456"):
        ud = redact_structure({"excerpt": tekst})
        assert "EKSEMPEL" not in ud["excerpt"]
        assert "[hemmelighed fjernet]" in ud["excerpt"]


def test_r9_redact_structure_gaar_gennem_indlejring_og_bevarer_resten():
    data = {
        "path": "core/x.py", "n": 3, "ok": True, "none": None,
        "read_evidence": [{"excerpt": f"# config\n{_NOEGLE}\nresten"}],
        "dybt": {"a": ("x", f"\npassword: EKSEMPELhemmelig123")},
    }
    ud = redact_structure(data)
    assert ud["path"] == "core/x.py" and ud["n"] == 3 and ud["ok"] is True and ud["none"] is None
    assert "resten" in ud["read_evidence"][0]["excerpt"]
    assert "EKSEMPEL" not in str(ud)
    assert data["read_evidence"][0]["excerpt"].count("EKSEMPEL") == 1, "inddata må ikke muteres"
