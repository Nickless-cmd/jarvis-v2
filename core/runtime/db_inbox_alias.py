"""Alias-bevidste opslag (del 1, flag ``inbox_alias_laesning``) og kanonisk skrivning (del 2, flag ``inbox_kanonisk_skrivning``, kræver del 1) — begge standard SLUKKET.

Hvorfor: producenterne skriver ejerens Discord-id, de kanoniske læsere kræver det kanoniske id. Så længe rækkerne endnu ikke er
migreret skal et opslag på det ene id finde rækken under det andet — ellers melder ``afgoer`` «ukendt» for en post der findes, og
en producent der går over til kanonisk skrivning opretter en dublet af en eksisterende legacy-post.

Reglerne (ingen af dem udvider authority):

* **Kandidatmængden er kun de VERIFICEREDE aliaser for den kaldende identitets kanoniske bruger** (``inbox_identity``: friskt, to-vejs
  verificeret, fail-closed). Ukendt, tvetydig, slettet eller uverificeret identitet → kun kaldens eget id (uændret adfærd).
  Workspace-navne («bjorn») og andre brugeres id'er er aldrig kandidater.
* **Præcist match vinder altid.** Findes rækken under kaldets eget id, bruges den; aliaser konsulteres kun ved et miss.
* **Flere match vælges aldrig vilkårligt.** Findes nøglen under mere end ét alias (og ikke under kaldets eget id), er opslaget
  TVETYDIGT: det behandles som «ikke fundet», logges og tælles — hverken en mutation eller en dedup rammer nogen af dem.
* **Kun opslag/nøgle-oversættelse.** Modulet ændrer ikke hvem der må hvad: scope, binding, session, ``verificeret_ejer`` og gates er
  uændrede og afgøres stadig af kalderen. Den scopede visning (``inbox_binding.scoped_items``) berøres ikke.
* **Identitetskontrakt (rev. 24/12):**
  - *ukendt* → ingen alias-udvidelse, ingen authority; en producent skriver uændret under sit eget id (aldrig til ejeren);
  - *tvetydig* (nøgle under flere aliaser) → ikke fundet; mutation afvises; ny post oprettes IKKE (``tvetydig_ejer``);
  - *tilbagekaldt/ensrettet alias* → udvider intet og normaliseres ikke (frisk, to-vejs verifikation ved hvert opslag);
  - *præcist match + åben post under et andet alias* → ``afgoer``/``genaabn_af_kilde`` returnerer ``kollision`` (intet lukkes) indtil
    kollisionen er løst eksplicit; listerne viser begge;
  - *tombstonet* → se erasure-commit (frossen aliasmængde + trigger-fence på ``inbox_items``).
* **Atomicitet:** ``opret_eller_hent`` tager skrivelåsen (``BEGIN IMMEDIATE``) FØR opslaget, ``register_occurrence`` gør det allerede; en
  FREMMED transaktion (pause-reconciliation, ydre kalder) respekteres — modulet begynder, committer og ruller den aldrig tilbage.
* **Lister** (``liste``/``liste_aktiv``/``claim_high_for_run``) udvides til ``bruger_id IN (kandidater)``; rækkefølge og grænser
  er uændrede.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from typing import Any

logger = logging.getLogger(__name__)

_FLAG = "inbox_alias_laesning"
_FLAG_SKRIV = "inbox_kanonisk_skrivning"
_FLAG_TTL_S = 5.0
_lock = threading.Lock()
_flag_cache: dict[str, tuple[float, bool]] = {}

#: Tællere til observation: hvor ofte et alias faktisk blev brugt, hvor ofte et opslag var tvetydigt, og hvad skrivningen gjorde.
tael: dict[str, int] = {"alias_brugt": 0, "tvetydig": 0, "ukendt_ejer": 0, "skrevet_kanonisk": 0, "skrevet_uaendret": 0,
                        "afvist_identitet": 0, "resolver_fejl": 0, "resolver_kald": 0}

#: Resolverens latens (ms) i det løbende vindue — en lille ring (ikke en event pr. opslag). Se ``flush_telemetri``.
_lat: deque = deque(maxlen=512)
_sidste_flush = 0.0
_flush_baseline: dict[str, int] = {}
FLUSH_INTERVAL_S = 60.0


def _procentil(vaerdier: list[float], p: float) -> float:
    """Nærmeste-rang-procentil (ingen interpolation); tom liste → 0.0."""
    if not vaerdier:
        return 0.0
    v = sorted(vaerdier)
    return round(v[min(len(v) - 1, max(0, int(-(-p * len(v) // 100)) - 1))], 3)


def flush_telemetri(*, tvungen: bool = False, nu: float | None = None) -> dict[str, Any] | None:
    """Aggregeret telemetri til Mission Control via den EKSISTERENDE tidsserie (``central_timeseries``): højst ÉN sample pr. vindue
    (``FLUSH_INTERVAL_S``) med tællerne som delta, resolverens p50/p95/p99 og antal kald — aldrig en event pr. almindeligt opslag.
    Kaldes opportunistisk fra resolver-stierne (ingen tråd); intet at skrive i et stille vindue. Best-effort, kaster aldrig."""
    global _sidste_flush
    t = time.monotonic() if nu is None else nu
    with _lock:
        if not tvungen and _sidste_flush == 0.0:
            _sidste_flush = t                              # vinduet starter ved første aktivitet (ikke ved procesopstart)
            return None
        if not tvungen and t - _sidste_flush < FLUSH_INTERVAL_S:
            return None
        delta = {k: tael[k] - _flush_baseline.get(k, 0) for k in tael}
        lat = list(_lat)
        if not any(delta.values()) and not lat:
            _sidste_flush = t
            return None
        _flush_baseline.update(tael)
        _lat.clear()
        _sidste_flush = t
    # Deltaer (dette vindue) OG kumulative totaler siden procesopstart: Mission Controls proces-snapshot viser kun den SENESTE sample, så de
    # kumulative tal er dem en læser kan summere på tværs af processer; et fald i en total = procesgenstart (tællerne nulstilles).
    kum = {f"kum_{k}": v for k, v in tael.items()}
    sample = {**delta, **kum, "resolver_p50_ms": _procentil(lat, 50), "resolver_p95_ms": _procentil(lat, 95),
              "resolver_p99_ms": _procentil(lat, 99), "resolver_n": len(lat),
              "flag_laes": bool(aktiv()), "flag_skriv": bool(skriv_aktiv())}
    try:
        from core.services.central_timeseries import record
        record("inbox", "alias_identitet", value=float(delta.get("alias_brugt", 0)), meta=sample)
    except Exception:  # telemetri må aldrig påvirke indbakken
        logger.debug("db_inbox_alias: telemetri kunne ikke skrives", exc_info=True)
    return sample


def _flag(navn: str) -> bool:
    """Flag læses højst hvert 5. sekund; en læsefejl er «slukket» (uændret adfærd)."""
    nu = time.monotonic()
    with _lock:
        hit = _flag_cache.get(navn)
        if hit is not None and hit[0] > nu:
            return hit[1]
    try:
        from core.runtime.secrets import read_runtime_key
        v = str(read_runtime_key(navn) or "").strip().lower() in ("on", "1", "true", "yes")
    except Exception:  # ingen runtime.json/nøgle: slukket
        logger.debug("db_inbox_alias: kunne ikke læse %s", navn, exc_info=True)
        v = False
    with _lock:
        _flag_cache[navn] = (nu + _FLAG_TTL_S, v)
    return v


def aktiv() -> bool:
    """Alias-bevidste opslag (trin 1b del 1)."""
    return _flag(_FLAG)


def skriv_aktiv() -> bool:
    """Kanonisk skrivning (trin 1b del 2). Kræver ALTID også alias-bevidste opslag: ellers ville en kanonisk producent oprette en
    dublet af en eksisterende legacy-post, og legacy-læserne kunne ikke se de nye rækker."""
    return aktiv() and _flag(_FLAG_SKRIV)


def ryd_til_test() -> None:
    global _sidste_flush
    with _lock:
        _flag_cache.clear()
        for k in tael:
            tael[k] = 0
        _flush_baseline.clear()
        _lat.clear()
        _sidste_flush = 0.0


def kandidater(bruger_id: str) -> tuple[str, ...]:
    """(bruger_id, *verificerede aliaser af samme kanoniske bruger). Aldrig bredere end kaldets egen person.

    Frisk ved hvert kald (ingen cache): en tilbagekaldt/slettet identitet udvider intet. Latens og udfald tælles aggregeret."""
    b = str(bruger_id or "").strip()
    if not b or not aktiv():
        return (b,) if b else ()
    t0 = time.perf_counter()
    try:
        from core.services import inbox_identity
        fejl0 = inbox_identity.resolver_fejl
        k = inbox_identity.kanonisk_ejer(b)             # FRISK: en tilbagekaldt/slettet identitet udvider intet
        if not k:
            tael["ukendt_ejer"] += 1
            if inbox_identity.resolver_fejl != fejl0:   # resolveren FEJLEDE (fail-closed) — skal kunne skelnes fra et ægte «ukendt»
                tael["resolver_fejl"] += 1
            return (b,)
        alle = inbox_identity.verificerede_aliaser(k)
        if b not in alle:                               # kaldets id slår ikke tilbage til k: tvetydigt → ingen udvidelse
            tael["ukendt_ejer"] += 1
            tael["afvist_identitet"] += 1
            return (b,)
        return (b, *[a for a in alle if a != b])
    except Exception:  # resolverfejl: ingen udvidelse (fail-closed mod alias, ikke mod kaldets eget id)
        logger.warning("db_inbox_alias: identitetsopslag fejlede — ingen alias", exc_info=True)
        tael["ukendt_ejer"] += 1
        tael["resolver_fejl"] += 1
        return (b,)
    finally:
        _lat.append((time.perf_counter() - t0) * 1000.0)
        tael["resolver_kald"] += 1
        flush_telemetri()


def _find(conn: Any, b: str, kilde_id: str, kildetype: str | None) -> tuple[str, str]:
    """(``eget``|``alias``|``tvetydig``|``ingen``, ejer). Se modulets regler."""
    sql = "SELECT 1 FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?"
    args: tuple[Any, ...] = (b, kilde_id)
    if kildetype is not None:
        sql += " AND kildetype = ?"
        args += (kildetype,)
    if conn.execute(sql, args).fetchone():
        return "eget", b
    ramt = [c for c in kandidater(b) if c != b and conn.execute(sql, (c, *args[1:])).fetchone()]
    if len(ramt) == 1:
        return "alias", ramt[0]
    if len(ramt) > 1:
        tael["tvetydig"] += 1
        logger.warning("db_inbox_alias: %s findes under %d aliaser for samme ejer — behandles som ikke fundet", kilde_id, len(ramt))
        return "tvetydig", b
    return "ingen", b


def gemt_ejer(conn: Any, bruger_id: str, kilde_id: str, *, kildetype: str | None = None) -> str:
    """Det ``bruger_id`` rækken (kilde_id[, kildetype]) faktisk er gemt under — eller kaldets eget id.

    Eget id findes → eget id. Ellers præcis ÉN kandidat har rækken → den. Flere → tvetydigt: kaldets eget id (= «ikke fundet»).
    """
    b = str(bruger_id or "").strip()
    if not b or not aktiv():
        return b
    hvad, ejer = _find(conn, b, kilde_id, kildetype)
    if hvad == "alias":
        tael["alias_brugt"] += 1
    return ejer


def kanonisk_for_skrivning(bruger_id: str) -> str | None:
    """Det kanoniske id en producent skal skrive under, hvis ``bruger_id`` er et to-vejs-verificeret alias af en aktiv bruger.
    Ellers ``None`` (ukendt/tvetydig/tilbagekaldt/workspace-navn): kalderen skriver uændret. Aldrig et gæt."""
    b = str(bruger_id or "").strip()
    if not b:
        return None
    try:
        from core.services import inbox_identity
        k = inbox_identity.kanonisk_ejer(b)
        if k and b in inbox_identity.verificerede_aliaser(k):
            return k
    except Exception:  # resolverfejl: ingen kanonisering
        logger.warning("db_inbox_alias: kanonisering fejlede", exc_info=True)
    return None


def aabne_kollision(conn: Any, ejer: str, kilde_id: str) -> list[int]:
    """Række-id'er for ÅBNE poster med samme kilde_id under et ANDET verificeret alias end ``ejer``.

    Et præcist match skjuler ellers en anden aktiv forpligtelse: lukker man den ene, ser den anden stadig åben ud for ingen. Statusskift
    (``afgoer``/``genaabn_af_kilde``) afviser derfor med en typet ``kollision`` indtil kollisionen er løst eksplicit (migreringens
    kollisionsløsning). Tom liste når flaget er slukket eller der ikke er nogen."""
    if not aktiv():
        return []
    andre = [c for c in kandidater(ejer) if c != ejer]
    ud: list[int] = []
    for c in andre:
        for r in conn.execute("SELECT id FROM inbox_items WHERE bruger_id = ? AND kilde_id = ? AND status = 'aaben'", (c, kilde_id)):
            ud.append(int(r[0]))
    if ud:
        tael["tvetydig"] += 1
    return ud


def skrivende_ejer(conn: Any, bruger_id: str, kilde_id: str, *, kildetype: str) -> str | None:
    """Det ``bruger_id`` en producent skal SKRIVE under (trin 1b del 2, flag ``inbox_kanonisk_skrivning``).

    1. Findes posten allerede (eget id eller ét alias) → dens eksisterende ejer (dedup; ingen ny række).
    2. Tvetydig (nøglen findes under flere aliaser og ikke under kaldets eget id) → ``None``: der oprettes INGEN tredje række;
       kalderen får en typet fejl (``tvetydig_ejer``) og tilstanden skal afgøres af en eksplicit kollisionsløsning.
    3. Ny post og kaldets id er et VERIFICERET alias af en aktiv kanonisk bruger → det KANONISKE id (ingen nye legacy-rækker).
    4. Ukendt/tvetydig/workspace-navn/andre → uændret og talt (``ukendt_ejer``); en systempost afvises aldrig, og ejeren gættes aldrig.
    """
    b = str(bruger_id or "").strip()
    if not b or not aktiv():
        return b
    hvad, ejer = _find(conn, b, kilde_id, kildetype)
    if hvad == "alias":
        tael["alias_brugt"] += 1
        return ejer
    if hvad == "tvetydig":
        return None
    if hvad == "eget" or not skriv_aktiv():
        return b
    k = kanonisk_for_skrivning(b)
    if k:
        if k != b:
            tael["skrevet_kanonisk"] += 1
        return k
    tael["skrevet_uaendret"] += 1                      # ``ukendt_ejer`` er allerede talt af ``kandidater``
    return b


def in_klausul(bruger_id: str) -> tuple[str, tuple[str, ...]]:
    """(``bruger_id = ?`` | ``bruger_id IN (?,?)``, parametre) til lister."""
    k = kandidater(bruger_id)
    if len(k) <= 1:
        return "bruger_id = ?", k
    return f"bruger_id IN ({','.join('?' for _ in k)})", k
