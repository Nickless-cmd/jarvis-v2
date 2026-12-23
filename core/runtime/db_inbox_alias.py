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
from typing import Any

logger = logging.getLogger(__name__)

_FLAG = "inbox_alias_laesning"
_FLAG_SKRIV = "inbox_kanonisk_skrivning"
_FLAG_TTL_S = 5.0
_lock = threading.Lock()
_flag_cache: dict[str, tuple[float, bool]] = {}

#: Tællere til observation: hvor ofte et alias faktisk blev brugt, hvor ofte et opslag var tvetydigt, og hvad skrivningen gjorde.
tael: dict[str, int] = {"alias_brugt": 0, "tvetydig": 0, "ukendt_ejer": 0, "skrevet_kanonisk": 0, "skrevet_uaendret": 0}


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
    with _lock:
        _flag_cache.clear()
        for k in tael:
            tael[k] = 0


def kandidater(bruger_id: str) -> tuple[str, ...]:
    """(bruger_id, *verificerede aliaser af samme kanoniske bruger). Aldrig bredere end kaldets egen person."""
    b = str(bruger_id or "").strip()
    if not b or not aktiv():
        return (b,) if b else ()
    try:
        from core.services import inbox_identity
        k = inbox_identity.kanonisk_ejer(b)             # FRISK: en tilbagekaldt/slettet identitet udvider intet
        if not k:
            tael["ukendt_ejer"] += 1
            return (b,)
        alle = inbox_identity.verificerede_aliaser(k)
        if b not in alle:                               # kaldets id slår ikke tilbage til k: tvetydigt → ingen udvidelse
            tael["ukendt_ejer"] += 1
            return (b,)
        return (b, *[a for a in alle if a != b])
    except Exception:  # resolverfejl: ingen udvidelse (fail-closed mod alias, ikke mod kaldets eget id)
        logger.warning("db_inbox_alias: identitetsopslag fejlede — ingen alias", exc_info=True)
        tael["ukendt_ejer"] += 1
        return (b,)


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
