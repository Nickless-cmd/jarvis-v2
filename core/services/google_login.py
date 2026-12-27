"""Google app-login (§12) — kort-levende login-resultat-store + orkestrering.

Flow: appen kalder /auth/google/start → får authorize_url + nonce → åbner browser.
Google-callbacken (genbruger /api/oauth/google/callback) ser en login/link-intent i
state og kalder `complete_*` her. Appen poller /auth/google/result?nonce for at hente
det udstedte Jarvis-token (engangs, kort TTL).

Sikkerhed/GDPR:
- Google-login er IKKE self-service: kun en FORUD-oprettet konto med matchende
  google_email_hash kan logge ind. Intet match → fejl, ingen konto oprettes.
- Vi gemmer aldrig rå Google-email — kun det deterministiske hash (i user_db).
- Resultatet er engangs + udløber (TTL) så et lækket nonce ikke kan genbruges.
"""
from __future__ import annotations

import logging
import secrets
import time

logger = logging.getLogger(__name__)

_TTL = 300.0
_LOGIN_PREFIX = "__login__:"
_LINK_PREFIX = "__link__:"
_RESULTS: dict[str, dict] = {}


def _resolve_role(user_id: str) -> str:
    """Find brugerens faktiske rolle (SQLite-user_db → ellers users.json → member)."""
    try:
        from core.identity import user_db
        u = user_db.get_user(user_id)
        if u and u.get("role"):
            return str(u["role"])
    except Exception:
        pass
    try:
        from core.identity.users import find_user_by_discord_id
        u2 = find_user_by_discord_id(str(user_id))
        if u2 and getattr(u2, "role", ""):
            return str(u2.role)
    except Exception:
        pass
    return "member"


def _gc(now: float) -> None:
    for k in [k for k, v in _RESULTS.items() if v.get("exp", 0) < now]:
        _RESULTS.pop(k, None)


def begin_login(app_id: str = "", *, now: float | None = None) -> tuple[str, str]:
    """Start et login. Returnerer (nonce, state_uid) — state_uid lægges i OAuth-state."""
    t = now if now is not None else time.time()
    _gc(t)
    nonce = secrets.token_urlsafe(18)
    _RESULTS[nonce] = {"status": "pending", "exp": t + _TTL}
    return nonce, f"{_LOGIN_PREFIX}{nonce}:{app_id}"


def begin_link(user_id: str, *, now: float | None = None) -> tuple[str, str]:
    """Start en Google-linking for en EKSISTERENDE (indlogget) bruger."""
    t = now if now is not None else time.time()
    _gc(t)
    nonce = secrets.token_urlsafe(18)
    _RESULTS[nonce] = {"status": "pending", "exp": t + _TTL}
    return nonce, f"{_LINK_PREFIX}{user_id}:{nonce}"


def is_login_state(state_uid: str) -> bool:
    return (state_uid or "").startswith((_LOGIN_PREFIX, _LINK_PREFIX))


def complete(state_uid: str, google_email: str, *, now: float | None = None) -> str:
    """Kaldt af callbacken med den VERIFICEREDE Google-email. Returnerer en kort
    bruger-besked til "luk vinduet"-siden. Stasher resultatet under nonce."""
    t = now if now is not None else time.time()
    from core.identity import user_db
    if state_uid.startswith(_LOGIN_PREFIX):
        rest = state_uid[len(_LOGIN_PREFIX):]
        nonce, _, app_id = rest.partition(":")
        if not google_email:
            _RESULTS[nonce] = {"status": "error", "error": "no_email", "exp": t + _TTL}
            logger.warning("[google-login] nonce=%s app=%s AFVIST: ingen email fra Google", nonce, app_id)
            return "Kunne ikke læse din Google-email."
        user = user_db.find_user_by_google_email(google_email)
        if not user:
            _RESULTS[nonce] = {"status": "error", "error": "no_account", "exp": t + _TTL}
            logger.warning("[google-login] nonce=%s app=%s AFVIST: ingen konto knyttet til den google-email", nonce, app_id)
            return "Ingen Jarvis-konto er knyttet til denne Google-konto."
        from core.runtime.jarvisx_auth import issue_token
        try:
            from core.services.canonical_token_authority import google_binding, writer_enabled
            pilot = writer_enabled()
            args = {'user_id': user['user_id'], 'role': user.get('role', 'member'), 'app_id': app_id or ''}
            if pilot:
                binding = google_binding(google_email, user['user_id'])
                if google_binding(google_email, user['user_id']) != binding:
                    raise ValueError('account binding changed')
                args['canonical_generation'], args['role'] = binding
            elif args['role'] == 'owner':
                from core.services.flade_render_login import google_subject
                selected = google_subject(google_email, user['user_id'], args['role'])
                if selected:
                    args['user_id'], args['canonical_generation'] = selected
            if writer_enabled() != pilot:
                raise ValueError('token pilot state changed')
            tok = issue_token(**args)
        except Exception:
            _RESULTS[nonce] = {"status": "error", "error": "login_unavailable", "exp": t + _TTL}
            return "Login er midlertidigt ikke tilgængeligt."
        _RESULTS[nonce] = {
            "status": "ok", "token": tok["token"], "user_id": args["user_id"],
            "role": args['role'], "exp": t + _TTL,
        }
        # Tokens er stateless JWT'er og efterlader intet spor, saa uden denne
        # linje kan man bagefter ikke skelne «logget ind, men klienten tabte
        # tokenet» fra «afvist». Det kostede en fejlsoegning 15/9-2026.
        logger.info("[google-login] nonce=%s app=%s OK: token udstedt til user=%s rolle=%s",
                    nonce, app_id, user["user_id"], args['role'])
        return f"Logget ind som {user.get('name') or 'bruger'} — gå tilbage til appen."
    if state_uid.startswith(_LINK_PREFIX):
        rest = state_uid[len(_LINK_PREFIX):]
        uid, _, nonce = rest.rpartition(":")
        if not google_email or not uid:
            _RESULTS[nonce] = {"status": "error", "error": "no_email", "exp": t + _TTL}
            return "Kunne ikke knytte Google-kontoen."
        # Bevar brugerens FAKTISKE rolle (ellers ville en owner blive linket som
        # member og logge ind med forkert rolle via Google bagefter).
        role = _resolve_role(uid)
        user_db.set_google_email(uid, google_email, role=role)
        _RESULTS[nonce] = {"status": "ok", "linked": True, "exp": t + _TTL}
        return "Google-konto knyttet — du kan nu logge ind med Google."
    return "Ukendt login-tilstand."


def take_result(nonce: str, *, now: float | None = None) -> dict | None:
    """Engangs-hent af login-resultatet (fjernes ved hentning når det er færdigt)."""
    t = now if now is not None else time.time()
    _gc(t)
    r = _RESULTS.get(nonce)
    if not r:
        return None
    if r.get("status") == "pending":
        return {"status": "pending"}
    _RESULTS.pop(nonce, None)  # engangs
    return {k: v for k, v in r.items() if k != "exp"}
