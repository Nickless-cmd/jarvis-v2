from __future__ import annotations

import pytest


@pytest.fixture
def _isolated_auth(tmp_path, monkeypatch):
    """Isolér auth-secret + override-store til tmp."""
    monkeypatch.setenv("JARVISX_AUTH_SECRET", "x" * 48)
    monkeypatch.setattr("core.runtime.jarvisx_auth.CONFIG_DIR", tmp_path)
    monkeypatch.setattr("core.runtime.jarvisx_auth._SETTINGS_FILE", tmp_path / "runtime.json")
    yield tmp_path


def test_token_carries_app_id(_isolated_auth) -> None:
    from core.runtime.jarvisx_auth import issue_token, verify_token

    res = issue_token(user_id="bjorn", role="owner", app_id="app-uuid-1")
    claims = verify_token(res["token"])
    assert claims["app_id"] == "app-uuid-1"


def test_token_without_app_id_defaults_empty(_isolated_auth) -> None:
    from core.runtime.jarvisx_auth import issue_token, verify_token

    res = issue_token(user_id="bjorn", role="owner")
    claims = verify_token(res["token"])
    assert claims.get("app_id", "") == ""


def test_bound_owner_session_needs_no_override(_isolated_auth) -> None:
    from core.runtime.jarvisx_auth import issue_token, session_needs_override, verify_token

    claims = verify_token(issue_token(user_id="bjorn", role="owner", app_id="owner-app")["token"])
    # App-ID matcher den registrerede owner-app → ingen TOTP
    assert session_needs_override(claims, owner_app_id="owner-app", session_id="s1") is False


def test_mismatched_app_id_needs_override(_isolated_auth) -> None:
    from core.runtime.jarvisx_auth import issue_token, session_needs_override, verify_token

    claims = verify_token(issue_token(user_id="bjorn", role="owner", app_id="other-app")["token"])
    # App-ID matcher ikke → TOTP krævet for owner-autoritet
    assert session_needs_override(claims, owner_app_id="owner-app", session_id="s1") is True


def test_active_override_satisfies_foreign_session(_isolated_auth, isolated_runtime) -> None:
    from core.runtime.jarvisx_auth import issue_token, session_needs_override, verify_token
    from core.services.override_store import grant

    # Fremmed session (member-token, fx Mikkels Discord)
    claims = verify_token(issue_token(user_id="mikkel", role="member", app_id="mikkel-app")["token"])
    assert session_needs_override(claims, owner_app_id="owner-app", session_id="s9", now=1000) is True
    # Efter gyldig TOTP-override → ikke længere krævet
    grant("s9", now=1000)
    assert session_needs_override(claims, owner_app_id="owner-app", session_id="s9", now=1010) is False


def test_revoked_api_key_jti_is_rejected(isolated_runtime) -> None:
    """En API-nøgle (token m. jti) der revokeres afvises live af verify_token."""
    import pytest
    from core.runtime.jarvisx_auth import issue_token, verify_token, AuthError
    from core.identity import user_db

    u = user_db.add_user(email="rv@b.dk", name="RV", password="x", role="owner", tier="owner")
    jti = user_db.get_user(u["user_id"])["api_key_jti"]
    # Frisk token m. samme jti verificerer fint før revocation
    minted = issue_token(user_id=u["user_id"], role="owner", extra_claims={"jti": jti})
    assert verify_token(minted["token"])["sub"] == u["user_id"]
    # Revokér → samme token afvises nu
    assert user_db.revoke_api_key(u["user_id"]) is True
    with pytest.raises(AuthError):
        verify_token(minted["token"])


# ── bloklisten fejler LUKKET (3/12-2026) ────────────────────────────────────
# Maalt: `verify_token` havde `except Exception: pass`, OG `is_api_key_revoked`
# laeste en korrupt blokliste som en tom liste. To lag der hver for sig gjorde
# «jeg ved det ikke» til «den er gyldig». Ukendt maa ikke betyde gyldig.


def test_en_korrupt_blokliste_laeses_ikke_som_tom(isolated_runtime) -> None:
    """Det inderste lag: en vaerdi der ikke kan parses maa KASTE, ikke give False."""
    import pytest

    from core.identity.user_db import is_api_key_revoked
    from core.runtime.db import connect
    from core.runtime.db_core import RuntimeStateUnreadable, _RS_CACHE, _RS_LOCK

    with connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO runtime_state_kv (key, value_json, updated_at) "
            "VALUES (?, ?, ?)",
            ("revoked_api_tokens", "{ikke json", 0),
        )
    with _RS_LOCK:
        _RS_CACHE.pop("revoked_api_tokens", None)

    with pytest.raises(RuntimeStateUnreadable):
        is_api_key_revoked("en-jti")


def test_verify_token_afviser_naar_bloklisten_er_utilgaengelig(isolated_runtime, monkeypatch) -> None:
    """Det yderste lag: en blokliste der kaster maa afvise tokenet, ikke slippe det."""
    import pytest

    from core.runtime import db as db_mod
    from core.runtime.db_core import RuntimeStateUnreadable
    from core.runtime.jarvisx_auth import AuthError, issue_token, verify_token

    minted = issue_token(user_id="external:claude", role="external_peer", ttl_days=180)
    assert verify_token(minted["token"])["sub"] == "external:claude"

    def braender(key, default=None):
        raise RuntimeStateUnreadable("bloklisten kan ikke laeses")

    monkeypatch.setattr(db_mod, "get_runtime_state_value_strict", braender)

    with pytest.raises(AuthError):
        verify_token(minted["token"])


def test_fornyelse_afvises_naar_bloklisten_er_utilgaengelig(isolated_runtime, monkeypatch) -> None:
    """Fornyelse udsteder et NYT token — ukendt tilstand maa ikke forlaenge livet."""
    from core.runtime import db as db_mod
    from core.runtime import token_renewal as tr
    from core.runtime.db_core import RuntimeStateUnreadable
    from core.runtime.jarvisx_auth import issue_token

    minted = issue_token(user_id="external:claude", role="external_peer", ttl_days=180)

    def braender(key, default=None):
        raise RuntimeStateUnreadable("bloklisten kan ikke laeses")

    monkeypatch.setattr(db_mod, "get_runtime_state_value_strict", braender)

    svar = tr.renew(minted["token"])
    assert svar["ok"] is False
    assert svar["reason"] == "revocation state unavailable"


def test_token_without_jti_unaffected(isolated_runtime) -> None:
    """Almindelige tokens uden jti påvirkes ikke af revocation-tjekket."""
    from core.runtime.jarvisx_auth import issue_token, verify_token
    minted = issue_token(user_id="plain", role="member")
    assert verify_token(minted["token"])["sub"] == "plain"


# ── En ULÆSELIG runtime.json er ikke det samme som en TOM ────────────────────


def test_en_ULAESELIG_runtime_json_maa_ikke_overskrives(tmp_path, monkeypatch) -> None:
    """`_read_secret` skriver HELE runtime.json tilbage — og ved en korrupt fil er
    det læste dict TOMT. Så genereres en ny secret, og filen erstattes af én nøgle.

    Målt 4/10-2026: runtime.json bærer 163 nøgler (alle API-nøgler). Ét u-parsbart
    tegn — fx en afbrudt skrivning — ville slette dem alle sammen i det stille.

    En fil der FINDES men ikke kan læses er ikke en fil der ikke findes. Den
    første må ikke skrives over: nøglerne er stadig i den, og nogen kan måske
    redde dem. Den anden har intet at tabe.
    """
    monkeypatch.delenv("JARVISX_AUTH_SECRET", raising=False)
    fil = tmp_path / "runtime.json"
    monkeypatch.setattr("core.runtime.jarvisx_auth.CONFIG_DIR", tmp_path)
    monkeypatch.setattr("core.runtime.jarvisx_auth._SETTINGS_FILE", fil)

    korrupt = '{"agnes_api_key": "hemmelig", "app_name": "jarvis", "trailing": '  # pragma: allowlist secret
    fil.write_text(korrupt, encoding="utf-8")

    from core.runtime import jarvisx_auth as ja

    ja._read_secret()

    assert fil.read_text(encoding="utf-8") == korrupt, (
        "en ulæselig runtime.json blev overskrevet af secret-genereringen — "
        "konfigurationen er tabt"
    )


def test_en_MANGLENDE_runtime_json_oprettes_med_secret(tmp_path, monkeypatch) -> None:
    """Modprøven: findes filen slet ikke, er der intet at tabe — så må den oprettes.

    Uden denne kunne rettelsen gøre enhver skrivning umulig og stadig være grøn.
    """
    import json

    monkeypatch.delenv("JARVISX_AUTH_SECRET", raising=False)
    fil = tmp_path / "runtime.json"
    monkeypatch.setattr("core.runtime.jarvisx_auth.CONFIG_DIR", tmp_path)
    monkeypatch.setattr("core.runtime.jarvisx_auth._SETTINGS_FILE", fil)

    from core.runtime import jarvisx_auth as ja

    s = ja._read_secret()

    assert len(s) >= 32
    assert json.loads(fil.read_text(encoding="utf-8"))["jarvisx_auth_secret"] == s


def test_en_ULAESELIG_runtime_json_slaar_ikke_auth_fra(tmp_path, monkeypatch) -> None:
    """En fil vi ikke kan læse er ikke et svar på om auth er slået til.

    `auth_required()` faldt tilbage til `False` når `_load_settings()` gav `{}`
    — og `{}` er også hvad en KORRUPT fil giver. Så ét u-parsbart tegn slog
    stille auth fra: API'et ville acceptere `X-JarvisX-User`-headere uden
    verifikation, hvilket er præcis det modulet er skrevet for at forhindre.

    Fail-closed er det sikre svar: vi kan ikke bekræfte nogen, så vi afviser.
    """
    monkeypatch.delenv("JARVISX_AUTH_REQUIRED", raising=False)
    fil = tmp_path / "runtime.json"
    monkeypatch.setattr("core.runtime.jarvisx_auth.CONFIG_DIR", tmp_path)
    monkeypatch.setattr("core.runtime.jarvisx_auth._SETTINGS_FILE", fil)
    fil.write_text('{"jarvisx_auth_required": true, "trailing": ', encoding="utf-8")

    from core.runtime.jarvisx_auth import auth_required

    assert auth_required() is True


def test_en_MANGLENDE_runtime_json_slaar_ikke_auth_til(tmp_path, monkeypatch) -> None:
    """Modprøven: en fil der slet ikke findes er det dokumenterede dev-default.

    Uden denne kunne rettelsen gøre enhver manglende fil til «auth påkrævet»
    og låse en frisk installation ude.
    """
    monkeypatch.delenv("JARVISX_AUTH_REQUIRED", raising=False)
    fil = tmp_path / "findes-ikke.json"
    monkeypatch.setattr("core.runtime.jarvisx_auth.CONFIG_DIR", tmp_path)
    monkeypatch.setattr("core.runtime.jarvisx_auth._SETTINGS_FILE", fil)

    from core.runtime.jarvisx_auth import auth_required

    assert auth_required() is False


def test_en_GYLDIG_men_forkert_formet_json_er_ogsaa_ulaeselig(tmp_path, monkeypatch) -> None:
    """`[1, 2, 3]` er gyldig JSON og ikke et settings-dokument.

    Uden skelnen ville `data.get(...)` kaste AttributeError — eller, værre,
    `_read_secret` ville skrive en liste tilbage med én nøgle i.
    """
    monkeypatch.delenv("JARVISX_AUTH_SECRET", raising=False)
    fil = tmp_path / "runtime.json"
    monkeypatch.setattr("core.runtime.jarvisx_auth.CONFIG_DIR", tmp_path)
    monkeypatch.setattr("core.runtime.jarvisx_auth._SETTINGS_FILE", fil)
    fil.write_text("[1, 2, 3]", encoding="utf-8")

    from core.runtime import jarvisx_auth as ja

    s = ja._read_secret()

    assert len(s) >= 32
    assert fil.read_text(encoding="utf-8") == "[1, 2, 3]"


# ── jti paa ALLE tokens (3/12-2026) ─────────────────────────────────────────
# Maalt: `external:claude` havde claims uden `jti`, og `verify_token` sprang
# blokliste-tjekket HELT over naar claimet manglede. Et token med 180 dages
# levetid kunne derfor ikke tilbagekaldes enkeltvis — kun ved at rotere
# hemmeligheden, som smider alle ud. En blokliste uden jti er en doer uden laas.


def test_ethvert_token_faar_en_jti(isolated_runtime) -> None:
    """Ogsaa tokens der ikke er API-noegler — fx eksterne principaler."""
    from core.runtime.jarvisx_auth import issue_token, verify_token

    minted = issue_token(user_id="external:claude", role="external_peer", ttl_days=180)
    claims = verify_token(minted["token"])
    assert claims.get("jti"), "token uden jti kan ikke tilbagekaldes"
    assert claims["jti"] == minted["jti"]


def test_extra_claims_jti_respekteres(isolated_runtime) -> None:
    """Fornyelsen saetter sin egen jti for at kunne bogfoere den — den maa ikke
    overskrives af en tilfaeldig standard-vaerdi."""
    from core.runtime.jarvisx_auth import issue_token, verify_token

    minted = issue_token(user_id="u1", role="member", extra_claims={"jti": "valgt-jti"})
    assert verify_token(minted["token"])["jti"] == "valgt-jti"


def test_ekstern_principal_kan_tilbagekaldes(isolated_runtime) -> None:
    """Afbryderen skal ogsaa virke for en principal der ikke er en bruger.

    Maalt 3/12-2026: `revoke_user_tokens("external:claude")` svarede 0, fordi
    principalen aldrig havde faaet et jti-indeks. Nu bogfoerer `issue_token`
    sin egen jti, saa listen findes og afbryderen rammer.
    """
    import pytest

    from core.runtime import token_renewal as tr
    from core.runtime.jarvisx_auth import AuthError, issue_token, verify_token

    minted = issue_token(user_id="external:claude", role="external_peer", ttl_days=180)
    assert verify_token(minted["token"])["sub"] == "external:claude"

    assert tr.revoke_user_tokens("external:claude") >= 1

    with pytest.raises(AuthError):
        verify_token(minted["token"])


# ── enheds-grenen fejler lukket (3/12-2026) ─────────────────────────────────
# Maalt: `verify_token` havde `except Exception: pass` omkring `telefon_status`.
# Et register der ikke kunne laeses betoed «vi ved ikke om denne telefon er
# fjernet» — og det blev laest som «den er her». Samme form som bloklisten, og
# samme svar: ukendt tilstand afviser.


def test_enhedsregister_utilgaengeligt_afviser_token(isolated_runtime, monkeypatch) -> None:
    """Kan vi ikke afgoere om enheden er fjernet, maa tokenet ikke slippe ind."""
    import pytest

    from core.runtime import db_devices
    from core.runtime.jarvisx_auth import AuthError, issue_token, verify_token

    minted = issue_token(
        user_id="u-telefon", role="member", extra_claims={"enhed": "tlf-1"},
    )

    def braender(_eid):
        raise RuntimeError("register utilgaengeligt")

    monkeypatch.setattr(db_devices, "telefon_status", braender)

    with pytest.raises(AuthError) as exc:
        verify_token(minted["token"])
    assert "device" in str(exc.value)


def test_ukendt_enhed_er_en_KENDT_tilstand_og_afviser_ikke(isolated_runtime, monkeypatch) -> None:
    """Modproeven: `telefon_status` svarer `None` for en enhed der ikke er en
    telefon. Det er ikke «ukendt tilstand» — det er et svar. Uden denne kunne
    fail-closed laase enhver principal med et `enhed`-claim ude."""
    from core.runtime import db_devices
    from core.runtime.jarvisx_auth import issue_token, verify_token

    minted = issue_token(
        user_id="u-ekstern", role="member", extra_claims={"enhed": "ikke-en-telefon"},
    )
    monkeypatch.setattr(db_devices, "telefon_status", lambda _eid: None)

    assert verify_token(minted["token"])["sub"] == "u-ekstern"


def test_fjernet_enhed_afviser_stadig(isolated_runtime, monkeypatch) -> None:
    """Den oprindelige egenskab maa ikke gaa tabt i rettelsen."""
    import pytest

    from core.runtime import db_devices
    from core.runtime.jarvisx_auth import AuthError, issue_token, verify_token

    minted = issue_token(
        user_id="u-fjernet", role="member", extra_claims={"enhed": "tlf-2"},
    )
    monkeypatch.setattr(db_devices, "telefon_status", lambda _eid: "fjernet")

    with pytest.raises(AuthError) as exc:
        verify_token(minted["token"])
    assert "device removed" in str(exc.value)


# ── eksterne tokens SKAL have jti (3/12-2026) ───────────────────────────────
# Målt: `external:claude`s gamle token havde claims uden `jti` og 180 dages
# levetid. Uden `jti` springer verify_token blokliste-tjekket over, så tokenet
# kunne ikke slås ihjel enkeltvis — kun ved at rotere hemmeligheden og smide
# alle ud. Et eksternt token uden `jti` er derfor ikke «gyldigt med en mangel»;
# det er et token vi ikke kan tilbagekalde, og ukendt må ikke betyde gyldig.


def _jwt_uden_jti(sub: str, role: str = "external_peer", ttl_days: int = 30) -> str:
    """Byg et token ad samme vej som issue_token gjorde FØR jti-rettelsen."""
    import jwt as _jwt

    from core.runtime.jarvisx_auth import _ALGO, _ISSUER, _read_secret

    now = int(__import__("time").time())
    payload = {
        "sub": sub,
        "role": role,
        "iss": _ISSUER,
        "iat": now,
        "exp": now + ttl_days * 86400,
    }
    return _jwt.encode(payload, _read_secret(), algorithm=_ALGO)


def test_eksternt_token_uden_jti_afvises(isolated_runtime) -> None:
    from core.runtime.jarvisx_auth import AuthError, verify_token

    with pytest.raises(AuthError) as exc:
        verify_token(_jwt_uden_jti("external:claude"))
    assert "jti" in str(exc.value)


def test_eksternt_token_MED_jti_virker(isolated_runtime) -> None:
    """Modprøven: reglen må ikke afvise det token der netop er udstedt."""
    from core.runtime.jarvisx_auth import issue_token, verify_token

    minted = issue_token(user_id="external:claude", role="external_peer", ttl_days=30)
    claims = verify_token(minted["token"])
    assert claims["sub"] == "external:claude"
    assert claims["jti"] == minted["jti"]


def test_husets_eget_token_uden_jti_rammes_ikke(isolated_runtime) -> None:
    """Afgrænsningen: kun `external:`-principaler. Bjørns egne tokens har `sub`
    uden det præfiks, og en gammel enhed uden `jti` må ikke låses ude af en
    regel der findes for at beskytte noget andet."""
    from core.runtime.jarvisx_auth import verify_token

    assert verify_token(_jwt_uden_jti("u-bjorn", role="owner"))["sub"] == "u-bjorn"
