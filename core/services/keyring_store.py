"""Per-bruger nøgle-håndtering (spec §16.3).

Server-side Jarvis kører headless (ingen OS keyring/dbus på containeren — verificeret),
så nøglemodellen er **KEK/DEK**:
- **KEK** (key-encryption-key, master): genereres + persisteres i runtime.json
  (config/, adskilt fra workspaces/). Forlader aldrig serveren.
- **DEK** (data-encryption-key, per bruger): tilfældig, gemt WRAPPED (AES-256-GCM
  med KEK) i runtime_state-DB. Indlæses kun under brugerens aktive session.

På en desktop med OS keyring bruges den i stedet (get_user_key prøver den først).
PBKDF2-fallback fra password findes til klient-afledte nøgler.

Lifecycle (§16.3): nøgler logges aldrig, sendes aldrig over netværk, persisteres
aldrig i klartekst (KEK i runtime.json bag config-perms; DEK kun wrapped). User-delete
sletter DEK → krypteret data bliver ulæseligt (GDPR §16.7).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time

_SERVICE = "jarvis-v2-encryption"
_PBKDF2_ITERATIONS = 600_000
_KEY_BYTES = 32
_KEK_RUNTIME_KEY = "encryption_kek"  # pragma: allowlist secret
_DEK_DB_PREFIX = "user_dek:"

#: Hvor laenge en udpakket DEK maa genbruges i processen. MAALT 22/12-2026 paa CT105: ``get_user_key`` tog
#: 12,9 ms (runtime.json laeses og parses, DB-opslag, AES-GCM-unwrap) og blev kaldt pr. routine-raekke, saa en
#: enkelt routine-liste kostede hundredvis af ms CPU og var den stoerste post i API-profilen. DEK'en er allerede
#: i processens hukommelse mens den bruges; kortvarig genbrug aendrer ikke hvad processen kan se. Sletning
#: (GDPR §16.7) rydder cachen i den proces der sletter; en ANDEN proces holder hoejst denne TTL laenger.
_DEK_TTL_S = 30.0
_dek_cache: dict[tuple[str, str], tuple[bytes, float]] = {}
_kek_cache: dict[tuple[str, int], bytes] = {}
_cache_lock = threading.Lock()


def _db_scope() -> str:
    """Cachen er afgraenset til den aktive database, saa et test-skift af DB_PATH aldrig laekker noegler."""
    from core.runtime import db_core
    return str(db_core.DB_PATH)


def clear_key_caches() -> None:
    with _cache_lock:
        _dek_cache.clear()
        _kek_cache.clear()


#: Hvor længe proben må vente på nøgleringen (en oplåst svarer på millisekunder).
#: En LÅST SecretService-samling
#: venter på en oplåsnings-dialog der aldrig kommer på en server.
_PROBE_TIMEOUT_S = 0.5
#: Sat når proben hang. Husket for processens levetid, så hvert opslag ikke
#: betaler timeouten igen og efterlader en ny hængende tråd.
_KEYRING_BLOKERET = False


def _keyring():
    global _KEYRING_BLOKERET
    if _KEYRING_BLOKERET:
        return None
    # Test-værn: en testproces må aldrig røre kontoens ÆGTE OS-nøglering (gem/læs-nøgler). Standard er AFVISNING (ingen nøglering → server-KEK/DEK);
    # kun en eksplicit opt-in (JARVIS_TEST_ALLOW_OS_KEYRING=1) slipper igennem. Manglende variabler giver derfor afvisning, ikke fallback til den rigtige.
    from core.runtime.config import test_guard_aktiv
    if test_guard_aktiv() and os.environ.get("JARVIS_TEST_ALLOW_OS_KEYRING") != "1":
        return None
    try:
        import keyring
    except Exception:
        return None
    # Proben kører i en daemon-tråd med en frist (12/11-2026). Målt på CT105: den
    # delte bash-session har DBUS_SESSION_BUS_ADDRESS, servicene har ikke. En
    # Python-proces startet derfra fik SecretService, hvis samling er låst, og
    # `get_password` ventede evigt på en oplåsnings-dialog (33 bash-kald på én
    # dag ramte 120 s-timeouten). En probe der hænger er ingen nøgleringe:
    # server-KEK/DEK bruges, som servicene gør. Det beskytter også mod en
    # split-brain-nøgle — var oplåsningen lykkedes, havde `get_user_key` gemt en
    # ANDEN tilfældig nøgle end den server-DEK servicene bruger.
    import threading

    udfald: dict[str, object] = {}

    def _probe() -> None:
        try:
            # Probe-operation: fail-backenden (headless container) består
            # .priority-tjekket men kaster NoKeyringError ved FAKTISK brug. En
            # harmløs lookup afslører det robust → fald tilbage til server-side
            # KEK/DEK.
            keyring.get_keyring().get_password("jarvis-v2-keyring-probe", "probe")
            udfald["ok"] = True
        except Exception:
            udfald["ok"] = False

    traad = threading.Thread(target=_probe, name="keyring-probe", daemon=True)
    traad.start()
    traad.join(_PROBE_TIMEOUT_S)
    if traad.is_alive():
        _KEYRING_BLOKERET = True
        return None
    return keyring if udfald.get("ok") else None


# ── Server-side KEK/DEK (headless) ──────────────────────────────────────────

def _kek_key(path: object) -> tuple[str, int] | None:
    try:
        return (str(path), os.stat(path).st_mtime_ns)
    except OSError:  # filen findes ikke (endnu): ingen cache-noegle, saa KEK'en laeses/oprettes som foer
        return None


def _cached_kek(path: object) -> bytes | None:
    key = _kek_key(path)
    with _cache_lock:
        return _kek_cache.get(key) if key else None


def _remember_kek(path: object, kek: bytes) -> None:
    key = _kek_key(path)
    if key:
        with _cache_lock:
            _kek_cache.clear()  # kun den nyeste fil-version er gyldig
            _kek_cache[key] = kek


def _get_or_create_kek() -> bytes:
    """Master-KEK fra runtime.json; genereres + persisteres atomisk ved første brug.

    Læser/skriver SAMME fil (config.SETTINGS_FILE) for symmetri — env-override via
    JARVISX_ENCRYPTION_KEK hvis sat (samme idé som read_runtime_key)."""
    from core.runtime.config import SETTINGS_FILE
    env = os.environ.get("JARVISX_ENCRYPTION_KEK")
    if env:
        return bytes.fromhex(env)
    cached = _cached_kek(SETTINGS_FILE)
    if cached is not None:
        return cached
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")) if SETTINGS_FILE.is_file() else {}
    except Exception:
        data = {}
    existing = data.get(_KEK_RUNTIME_KEY)
    if existing:
        kek = bytes.fromhex(str(existing))
        _remember_kek(SETTINGS_FILE, kek)
        return kek
    # Generér + persistér via husets centrale skriver: lås + «sæt hvis fraværende» (to processer der samtidig genererer ender med SAMME KEK — den
    # først skrevne — i stedet for at den sidste overskriver den første og efterlader data krypteret med en tabt nøgle), 0600 fra første øjeblik,
    # unik tmp-fil, backup og auditspor. (Før: læs-hele-filen → skriv-hele-filen med fast tmp-navn og stale indhold.)
    from core.runtime.runtime_json_io import set_if_absent
    kek = os.urandom(_KEY_BYTES)
    gaeldende = set_if_absent(_KEK_RUNTIME_KEY, kek.hex(), path=SETTINGS_FILE)
    kek = bytes.fromhex(str(gaeldende))
    return kek


def _server_get_dek(user_id: str) -> bytes:
    """Hent (eller generér + wrap) en brugers DEK fra DB, unwrapped med KEK."""
    from core.runtime.db import get_runtime_state_value, set_runtime_state_value
    from core.services.encryption import encrypt, decrypt
    ckey = (_db_scope(), user_id)
    now = time.monotonic()
    with _cache_lock:
        hit = _dek_cache.get(ckey)
    if hit is not None and hit[1] > now:
        return hit[0]
    kek = _get_or_create_kek()
    db_key = _DEK_DB_PREFIX + user_id
    wrapped_b64 = get_runtime_state_value(db_key, "")
    if isinstance(wrapped_b64, str) and wrapped_b64:
        dek = decrypt(base64.b64decode(wrapped_b64), kek)
    else:
        dek = os.urandom(_KEY_BYTES)
        set_runtime_state_value(db_key, base64.b64encode(encrypt(dek, kek)).decode("ascii"))
    with _cache_lock:
        _dek_cache[ckey] = (dek, now + _DEK_TTL_S)
    return dek


def get_user_key(user_id: str) -> bytes:
    """Brugerens 256-bit DEK. Prøver OS keyring; ellers server-side KEK/DEK (headless)."""
    uid = str(user_id or "").strip()
    if not uid:
        raise ValueError("user_id påkrævet")
    kr = _keyring()
    if kr is not None:
        stored = kr.get_password(_SERVICE, uid)
        if stored:
            return base64.b64decode(stored)
        key = os.urandom(_KEY_BYTES)
        kr.set_password(_SERVICE, uid, base64.b64encode(key).decode("ascii"))
        return key
    return _server_get_dek(uid)


def read_existing_headless_user_key(user_id: str, *, conn, settings_file) -> bytes | None:
    """Read an existing server DEK without creating keys or falling back to OS keyring.

    The caller selects the database and settings belonging to the same runtime.
    Missing keys return None; malformed or unavailable key material raises ValueError.
    """
    uid = str(user_id or "").strip()
    if not uid:
        raise ValueError("user_id required")
    row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key = ?",
                       (_DEK_DB_PREFIX + uid,)).fetchone()
    if row is None:
        return None
    try:
        wrapped = json.loads(row[0])
        if not wrapped:
            return None
        env = os.environ.get("JARVISX_ENCRYPTION_KEK")
        data = {} if env else json.loads(settings_file.read_text(encoding="utf-8"))
        kek = bytes.fromhex(env or str(data[_KEK_RUNTIME_KEY]))
        if len(kek) != _KEY_BYTES:
            raise ValueError("invalid KEK")
        from core.services.encryption import decrypt
        key = decrypt(base64.b64decode(wrapped, validate=True), kek)
        if len(key) != _KEY_BYTES:
            raise ValueError("invalid DEK")
        return key
    except Exception as exc:
        raise ValueError("existing headless key unavailable or invalid") from exc


def delete_user_key(user_id: str) -> bool:
    """Slet en brugers DEK (GDPR §16.7) — krypteret data bliver derefter ulæseligt."""
    uid = str(user_id or "").strip()
    if not uid:
        return False
    kr = _keyring()
    if kr is not None:
        try:
            kr.delete_password(_SERVICE, uid)
            return True
        except Exception:
            return False
    # Server-side: ryd wrapped DEK fra DB — og fra processens cache, saa den ikke kan genbruges bagefter.
    with _cache_lock:
        _dek_cache.pop((_db_scope(), uid), None)
    try:
        from core.runtime.db import get_runtime_state_value, set_runtime_state_value
        db_key = _DEK_DB_PREFIX + uid
        if not get_runtime_state_value(db_key, ""):
            return False
        set_runtime_state_value(db_key, "")
        return True
    except Exception:
        return False


def derive_key_from_password(password: str, salt: bytes) -> bytes:
    """PBKDF2-HMAC-SHA256 nøgle-derivation (fallback, §16.3). 600k iterationer."""
    return hashlib.pbkdf2_hmac(
        "sha256", str(password or "").encode("utf-8"), salt,
        _PBKDF2_ITERATIONS, dklen=_KEY_BYTES,
    )


def new_salt() -> bytes:
    """Tilfældigt 16-byte salt (gemmes pr. bruger, ikke hemmeligt)."""
    return os.urandom(16)
