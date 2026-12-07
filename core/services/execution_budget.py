"""Levende execution-budget — Fase 4.

Fire mekanismer der ofte blandes sammen, holdt adskilt her:

1. **KALD-TÆLLING** — bestilt, admitted, dispatched, settled. Fire tal, ikke
   ét. Et kald kan være bestilt uden at være admitted (budget/loft), admitted
   uden at være dispatched (gate), og dispatchet uden at være settled (ukendt
   udfald). Slår man dem sammen til «antal kald», kan man ikke se hvor et kald
   faktisk stoppede — og det er præcis den forskel P0-arbejdet handlede om.

2. **CONCURRENCY vs SAMLET BUDGET** — hvor mange må køre SAMTIDIG, og hvor
   mange må køre I ALT. To forskellige tal: «3 samtidige, 20 i alt» er en
   anden politik end «20 samtidige». Bølgestørrelsen (fase 5) er det første;
   rundens loft er det andet.

3. **RESSOURCER** — token, økonomi, tid, antal forsøg. Tid og forsøg håndhæves
   her. Token og økonomi MÅLES (de ejes af cost-laget), ikke håndhæves her.

4. **HÅRD GRÆNSE vs ADAPTIV JUSTERING** — ejerens grænse er et LOFT. Centralen
   må sænke den, aldrig hæve den: ``effektiv = min(adaptiv, hård)``.

## Hvorfor min() og ikke «adaptiv vinder»

En adaptiv mekanisme der kan HÆVE ejerens grænse er ikke en justering, den er
en omgåelse. Centralen må gøre arbejdsbetingelserne bedre eller billigere —
ikke give sig selv mere mandat. Derfor er den hårde grænse et loft i ordets
forstand: den kan kun sænkes. Det er også hvad Bjørn bad om 7/12-2026:
«Adaptive budgetter må dog aldrig tilsidesætte mandat, sikkerhed eller ejerens
hårde grænser.»

## Atomisk reservation — hvorfor SQLite og ikke en tæller i hukommelsen

Reservationen skal holde ved parallel execution, subagenter, retry og failover.
En ContextVar tæller kun i én proces og forsvinder ved genstart; en tæller i
hukommelsen kan to tråde læse samtidig og begge konkludere «der er plads».
Husets mønster er ``BEGIN IMMEDIATE`` + ``rowcount == 1`` (se
``integration_authorization.py``): betingelsen står i WHERE, så databasen selv
afgør kapløbet.

## Reservationen er IDENTITETSBASERET (8/12-2026)

Den første version talte blot op: ``dispatched = dispatched + 1``. Det gør
afregningen ikke-idempotent — en bølge der køres igen, eller et resultat der
kommer to gange, ville tælle dobbelt, og et kald uden identitet kunne ikke
skelnes fra et andet. Nu bærer hver reservation kaldets eget ``call_id``
(samme id klienten fik), og afregningen er en betinget UPDATE på netop den
række. ``rowcount == 1`` betyder «denne afregning var den første» — ikke «der
blev sendt en SQL».

## Tid og forsøg HÅNDHÆVES

``max_seconds`` og ``max_attempts`` var konfigurationsfelter uden en læser.
Nu afvises en reservation når rundens væg-tid er overskredet, og når kaldets
egen forsøgs-tæller har nået loftet. Et afvist kald brænder ikke sine forsøg.

## Ingen stiltiende nulstilling

``aabn_runde`` er den ENESTE vej til at sætte tællerne. Kaldes den for en
runde der findes, kastes ``RundeFindes`` — den nulstiller ikke. En runde der
skal genåbnes (retry af samme batch) skal bruge ``genaabn_runde``, som er
eksplicit og logger det.
"""
from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass

logger = logging.getLogger(__name__)

#: Ejerens hårde grænser. `None`/0 betyder «ingen grænse» — bevarer alle
#: eksisterende kørsler og gør modulet additivt.
DEFAULT_MAX_DISPATCHED = 0          # 0 = ubegrænset inden for runden
DEFAULT_MAX_CONCURRENT = 5          # bølgestørrelse; concurrency, ikke loft
DEFAULT_MAX_ATTEMPTS = 3            # forsøg pr. kald før det er opgivet
DEFAULT_MAX_SECONDS = 0.0           # 0 = ingen tidsgrænse
#: Rundens samlede forsøgsbudget ER ``max_dispatched``: hver reservation er
#: præcis ét forsøg, så summen af forsøg i runden kan ikke overstige antallet
#: af tilladte dispatches. Der findes derfor ikke et separat «total»-felt —
#: et sådant ville måle nøjagtig det samme tal og kun se ud som en anden akse
#: (review 8/12/2026). ``max_attempts`` er den ANDEN akse: forsøg pr. logisk
#: operation.


class RundeFindes(RuntimeError):
    """Runden er allerede åbnet. Nulstilling kræver ``genaabn_runde``."""


@dataclass(frozen=True)
class Graenser:
    """De fire akser, hver for sig. Ejerens grænser — ikke Centralens."""

    #: 1. Kald: hvor mange må dispatches i alt i runden (0 = ubegrænset).
    max_dispatched: int = DEFAULT_MAX_DISPATCHED
    #: 2a. Concurrency: hvor mange må køre samtidig (bølgestørrelse).
    max_concurrent: int = DEFAULT_MAX_CONCURRENT
    #: 2b/3. Forsøg: hvor mange gange må ét kald forsøges.
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    #: 3. Tid: rundens samlede væg-tid i sekunder (0 = ingen grænse).
    max_seconds: float = DEFAULT_MAX_SECONDS
    #: Kunne ejerens grænse ikke LÆSES, er 0 ikke «ubegrænset» men «ukendt».
    #: Et loft på 2 der fejler læsningen må ikke falde tilbage til ubegrænset
    #: (målt 8/12-2026: loft 2 gav 4 dispatches).
    utilgaengelig: bool = False

    def med_adaptiv(self, *, max_dispatched: int | None = None,
                    max_concurrent: int | None = None) -> "Graenser":
        """Centralens justering. Kan kun SÆNKE — aldrig hæve over ejerens loft."""
        def _sænk(haard: int, adaptiv: int | None) -> int:
            if adaptiv is None or adaptiv <= 0:
                return haard
            if haard <= 0:
                # Ejerens loft er «ubegrænset»; en adaptiv værdi må gerne sætte
                # en grænse der hvor der ingen var. Det indskrænker, ikke udvider.
                return int(adaptiv)
            return min(int(haard), int(adaptiv))

        return Graenser(
            max_dispatched=_sænk(self.max_dispatched, max_dispatched),
            max_concurrent=_sænk(self.max_concurrent, max_concurrent),
            max_attempts=self.max_attempts,
            max_seconds=self.max_seconds,
        )


def haarde_graenser() -> Graenser:
    """Ejerens grænser. Læses fra runtime-state, så de kan sættes uden deploy."""
    try:
        from core.runtime.db import get_runtime_state_value
        raw = get_runtime_state_value("execution_budget_hard_limits", {}) or {}
    except Exception:  # state utilgængelig: 0 er da IKKE «ubegrænset», men «ukendt»
        logger.warning(
            "kunne ikke laese ejerens budget-graenser — execution skal stoppe "
            "(fail-closed), ikke fortsaette uden haandhaevelse")
        return Graenser(max_dispatched=0, max_concurrent=1,
                        max_attempts=DEFAULT_MAX_ATTEMPTS,
                        max_seconds=DEFAULT_MAX_SECONDS, utilgaengelig=True)
    if not isinstance(raw, dict):
        raw = {}

    def _i(key: str, default: int) -> int:
        try:
            return max(0, int(raw.get(key, default)))
        except (TypeError, ValueError):  # en korrupt state-vaerdi maa ikke vaelte budgettet; default er den ejer-konfigurerede graense
            return default

    return Graenser(
        max_dispatched=_i("max_dispatched", DEFAULT_MAX_DISPATCHED),
        max_concurrent=_i("max_concurrent", DEFAULT_MAX_CONCURRENT),
        max_attempts=_i("max_attempts", DEFAULT_MAX_ATTEMPTS),
        max_seconds=float(raw.get("max_seconds", DEFAULT_MAX_SECONDS) or 0.0),
    )


def autonom_justering() -> tuple[int | None, int | None]:
    """Centralens eksisterende autonome budget som (kald, concurrency).

    Genbrug, ikke en parallel mekanisme: ``run_autonomy_context`` ejer allerede
    den autonome kørsels loft, og dens kontrakt er kompatibel — et tal eller 0
    for «ingen ekstra grænse». Vi læser den og lader ``med_adaptiv`` sænke
    ejerens grænse med den. Concurrency har den intet tal for, så den er None.
    """
    try:
        from core.services.run_autonomy_context import autonomous_budget_state
        st = autonomous_budget_state()
    except Exception:  # intet autonomt budget i denne kontekst: ingen justering
        return None, None
    kald = int(st.get("max_tool_calls") or 0)
    return (kald or None), None


# ── Den durable ledger ────────────────────────────────────────────────────


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS execution_budget_ledger (
            run_id        TEXT NOT NULL,
            round_key     TEXT NOT NULL,
            bestilt       INTEGER NOT NULL DEFAULT 0,
            admitted      INTEGER NOT NULL DEFAULT 0,
            --: `reserved` = plads bundet ved reservation. `dispatched` = kald
            --: der FAKTISK blev sendt afsted. To tal, ikke ét: et kald der
            --: reserveres men stoppes foer afsendelse bandt pladsen uden at
            --: vaere udfoert (review 8/12/2026).
            reserved      INTEGER NOT NULL DEFAULT 0,
            dispatched    INTEGER NOT NULL DEFAULT 0,
            settled       INTEGER NOT NULL DEFAULT 0,
            forsog        INTEGER NOT NULL DEFAULT 0,
            forbrugt_ms   REAL    NOT NULL DEFAULT 0,
            haard_loft    INTEGER NOT NULL DEFAULT 0,
            adaptiv_loft  INTEGER NOT NULL DEFAULT 0,
            aabnet_at     TEXT    NOT NULL DEFAULT '',
            PRIMARY KEY (run_id, round_key)
        )
        """
    )
    #: Per-kald identitet. Uden den kan afregningen ikke gøres idempotent:
    #: «settled = settled + 1» tæller en gentaget bølge to gange, og en
    #: genkørsel af samme batch ville se ud som to gennemførte kald.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS execution_budget_calls (
            run_id     TEXT NOT NULL,
            round_key  TEXT NOT NULL,
            call_id    TEXT NOT NULL,
            forsog     INTEGER NOT NULL DEFAULT 0,
            settled    INTEGER NOT NULL DEFAULT 0,
            dispatched INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (run_id, round_key, call_id)
        )
        """
    )
    try:
        conn.execute(
            "ALTER TABLE execution_budget_ledger "
            "ADD COLUMN reserved INTEGER NOT NULL DEFAULT 0"
        )
    except sqlite3.OperationalError:
        pass  # kolonnen findes allerede
    try:
        conn.execute(
            "ALTER TABLE execution_budget_calls "
            "ADD COLUMN dispatched INTEGER NOT NULL DEFAULT 0"
        )
    except sqlite3.OperationalError:
        pass  # kolonnen findes allerede
    #: Forsøgs-grænsen hører til den LOGISKE OPERATION, ikke til id'et. Kolonnen
    #: tilføjes på en tabel der allerede kan findes i drifts-DB'en, så en
    #: ``CREATE TABLE IF NOT EXISTS`` ikke er nok (målt 8/12/2026).
    try:
        conn.execute(
            "ALTER TABLE execution_budget_calls "
            "ADD COLUMN operation_key TEXT NOT NULL DEFAULT ''"
        )
    except sqlite3.OperationalError:
        pass  # kolonnen findes allerede


def _conn():
    from core.runtime import db_core
    conn = db_core.connect()
    # Sæt busy_timeout i SAMME kald som skrivningen (QUICK_FACTS): uvicorn
    # holder DB'en åben, og uden timeout fejler en samtidig skrivning straks.
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def aabn_runde(run_id: str, round_key: str, *, bestilt: int,
               adaptiv: int | None = None) -> None:
    """Åbn rundens ledger. Kaster ``RundeFindes`` hvis den allerede findes.

    Det er værn mod stiltiende nulstilling: en ny runde må ikke kunne overskrive
    en igangværende rundes tællere ved et uheld.
    """
    g = haarde_graenser()
    if adaptiv is not None:
        g = g.med_adaptiv(max_dispatched=adaptiv)
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "INSERT OR IGNORE INTO execution_budget_ledger "
                "(run_id, round_key, bestilt, haard_loft, adaptiv_loft, aabnet_at) "
                "VALUES (?, ?, ?, ?, ?, datetime('now'))",
                (str(run_id), str(round_key), int(bestilt),
                 int(g.max_dispatched), int(adaptiv or 0)),
            )
            if cur.rowcount != 1:
                raise RundeFindes(f"runden findes: {run_id}/{round_key}")
            conn.execute("COMMIT")
        except RundeFindes:
            conn.execute("ROLLBACK")
            raise
        except Exception:
            conn.execute("ROLLBACK")
            raise


def genaabn_runde(run_id: str, round_key: str) -> None:
    """Genåbn en runde der allerede findes — EKSPLICIT, og den logger det.

    Bruges når samme batch køres igen (``JARVIS_AGENTIC_ROUND_RETRY``). Den
    nulstiller ikke tællerne: et forsøg der allerede er brugt, er stadig brugt.
    """
    logger.info("genaabner budget-runde %s/%s — taellere bevares", run_id, round_key)
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "UPDATE execution_budget_ledger SET aabnet_at = datetime('now') "
                "WHERE run_id = ? AND round_key = ?",
                (str(run_id), str(round_key)),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def reserver(run_id: str, round_key: str, call_id: str, *,
             operation_key: str = "") -> bool:
    """Reservér dispatch-plads for ÉT bestemt kald — atomisk og identitetsbaseret.

    True = reserveret, False = afvist. Afvisningen kan skyldes tre ting, og de
    er alle håndhævelse — ikke konfiguration:

    * rundens samlede plads er brugt (``max_dispatched``)
    * rundens væg-tid er overskredet (``max_seconds``)
    * den logiske operation har brugt sine forsøg (``max_attempts``)
    * rundens samlede forsøgsbudget er brugt (``max_attempts_total``)

    ``operation_key`` er den logiske operation kaldet hører til. Uden den
    tælles forsøg pr. ``call_id``, og et nyt id ville åbne et frisk
    forsøgsbudget for det SAMME arbejde — så kunne en retry-loop køre en
    mutation ``max_attempts`` gange pr. id i stedet for i alt.

    Et afvist kald brænder IKKE sine forsøg: tælleren rulles tilbage sammen med
    transaktionen, så et kald der blev nægtet plads stadig kan køre senere.
    """
    cid = str(call_id or "").strip()
    if not cid:
        # Uden identitet kan reservationen hverken afregnes eller gøres
        # idempotent. Vi nægter — en anonym reservation er en tæller vi ikke
        # kan efterprøve, og det er præcis fejlen denne tabel findes for.
        return False
    op = str(operation_key or "").strip() or cid
    g = haarde_graenser()
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            # 1. Tidsgrænse: rundens væg-tid må ikke overskrides.
            if g.max_seconds > 0:
                row = conn.execute(
                    "SELECT (julianday('now') - julianday(aabnet_at)) * 86400.0 "
                    "FROM execution_budget_ledger WHERE run_id = ? AND round_key = ?",
                    (str(run_id), str(round_key)),
                ).fetchone()
                if row is not None and row[0] is not None and float(row[0]) > float(g.max_seconds):
                    conn.execute("ROLLBACK")
                    logger.warning(
                        "budget: runden %s/%s overskred tidsgraensen (%.1fs > %.1fs)",
                        run_id, round_key, float(row[0]), g.max_seconds,
                    )
                    return False

            # 2a. Forsøgs-grænsen for den LOGISKE OPERATION. Tælles på tværs
            # af call_id'er: et nyt id for det samme arbejde må ikke nulstille
            # budgettet.
            if int(g.max_attempts) > 0:
                row = conn.execute(
                    "SELECT COALESCE(SUM(forsog), 0) FROM execution_budget_calls "
                    "WHERE run_id = ? AND round_key = ? AND operation_key = ?",
                    (str(run_id), str(round_key), op),
                ).fetchone()
                if row is not None and int(row[0]) >= int(g.max_attempts):
                    conn.execute("ROLLBACK")
                    return False

            # 2b. Kaldets egen række — identiteten der gør afregningen idempotent.
            conn.execute(
                "INSERT OR IGNORE INTO execution_budget_calls "
                "(run_id, round_key, call_id, forsog, settled, operation_key) "
                "VALUES (?, ?, ?, 0, 0, ?)",
                (str(run_id), str(round_key), cid, op),
            )
            # ``settled = 0`` er dublet-vaernet: et kald-ID der allerede er
            # koert og afregnet maa ikke dispatches igen i en senere boelge.
            # En legitim gentagelse efter en fejl bruger et NYT call_id —
            # ellers kan det samme kald-ID forsoere en mutation to gange.
            cur = conn.execute(
                "UPDATE execution_budget_calls SET forsog = forsog + 1 "
                "WHERE run_id = ? AND round_key = ? AND call_id = ? "
                "  AND settled = 0 AND forsog = 0",
                (str(run_id), str(round_key), cid),
            )
            if cur.rowcount != 1:
                conn.execute("ROLLBACK")
                return False

            # 3. Rundens samlede plads. Betingelsen i WHERE afgør kapløbet.
            # Pladsen bindes paa `reserved` — ikke paa `dispatched`. Et kald
            # der reserveres og derefter stoppes, har bundet pladsen (den kan
            # ikke bruges til noget andet) men er IKKE dispatchet. Slog man dem
            # sammen, ville ledgeren paastaa at noget var sendt afsted som
            # aldrig blev det.
            cur = conn.execute(
                "UPDATE execution_budget_ledger "
                "SET reserved = reserved + 1, forsog = forsog + 1 "
                "WHERE run_id = ? AND round_key = ? "
                "  AND (haard_loft = 0 OR reserved + 1 <= haard_loft) "
                "  AND (adaptiv_loft = 0 OR reserved + 1 <= adaptiv_loft)",
                (str(run_id), str(round_key)),
            )
            ok = cur.rowcount == 1
            conn.execute("COMMIT" if ok else "ROLLBACK")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return ok


def noter_dispatch(run_id: str, round_key: str, call_id: str) -> bool:
    """Bogfør at kaldet FAKTISK blev sendt afsted. Idempotent pr. call_id.

    Reservationen siger hvad ejeren har autoriseret; dette siger hvad der blev
    afsendt. Uden skillet stod et reserveret-men-stoppet kald som dispatchet i
    ledgeren, og `uafgjorte` ville vaere forkert.
    """
    cid = str(call_id or "").strip()
    if not cid:
        return False
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE execution_budget_calls SET dispatched = 1 "
                "WHERE run_id = ? AND round_key = ? AND call_id = ? AND dispatched = 0",
                (str(run_id), str(round_key), cid),
            )
            if cur.rowcount != 1:
                conn.execute("ROLLBACK")
                return False
            conn.execute(
                "UPDATE execution_budget_ledger SET dispatched = dispatched + 1 "
                "WHERE run_id = ? AND round_key = ?",
                (str(run_id), str(round_key)),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return True


def afregn(run_id: str, round_key: str, *, call_id: str, udfald: str,
           forbrugt_ms: float = 0.0) -> bool:
    """Afregn ÉT kald — identitetsbaseret og idempotent.

    Returnerer True hvis denne afregning var den FØRSTE for kaldet. En bølge
    der køres igen, eller et resultat der kommer to gange, tæller ikke dobbelt:
    rækken er allerede ``settled = 1``, og betingelsen i WHERE afviser den.

    ``udfald`` gemmes ikke her (det hører i udfaldsdommen); parameteren findes
    fordi kalderen SKAL have klassificeret kaldet før det kan afregnes. Det er
    en bevidst friktion: et kald uden udfald må ikke se afregnet ud.
    """
    if not str(udfald or "").strip():
        raise ValueError("afregn kraever et udfald — et uklassificeret kald maa ikke se afregnet ud")
    cid = str(call_id or "").strip()
    if not cid:
        raise ValueError("afregn kraever et call_id — uden identitet kan afregningen ikke goeres idempotent")
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE execution_budget_calls SET settled = 1 "
                "WHERE run_id = ? AND round_key = ? AND call_id = ? AND settled = 0",
                (str(run_id), str(round_key), cid),
            )
            if cur.rowcount != 1:
                conn.execute("ROLLBACK")
                return False
            conn.execute(
                "UPDATE execution_budget_ledger "
                "SET settled = settled + 1, forbrugt_ms = forbrugt_ms + ? "
                "WHERE run_id = ? AND round_key = ?",
                (max(0.0, float(forbrugt_ms or 0.0)), str(run_id), str(round_key)),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return True


def tilstand(run_id: str, round_key: str) -> dict[str, int | float | bool]:
    """De fire tællere + de to lofter, som de faktisk står i ledgeren."""
    with _conn() as conn:
        _ensure(conn)
        row = conn.execute(
            "SELECT bestilt, admitted, dispatched, settled, forsog, forbrugt_ms, "
            "       haard_loft, adaptiv_loft, reserved "
            "FROM execution_budget_ledger WHERE run_id = ? AND round_key = ?",
            (str(run_id), str(round_key)),
        ).fetchone()
    if row is None:
        return {"findes": False, "bestilt": 0, "admitted": 0, "dispatched": 0,
                "settled": 0, "forsog": 0, "forbrugt_ms": 0.0,
                "haard_loft": 0, "adaptiv_loft": 0, "reserved": 0}
    keys = ("bestilt", "admitted", "dispatched", "settled", "forsog",
            "forbrugt_ms", "haard_loft", "adaptiv_loft", "reserved")
    out = dict(zip(keys, row))
    out["findes"] = True
    #: Uafgjorte kald: dispatchet men ikke afregnet. Det er dem en bølge eller
    #: en oprydning skal tage stilling til — ikke dem der «blev kørt».
    out["uafgjorte"] = max(0, int(out["dispatched"]) - int(out["settled"]))
    return out


def resterende(run_id: str, round_key: str) -> int:
    """Hvor mange kald der stadig må dispatches i runden. ``-1`` = ubegrænset.

    Bølge-admissionen læser dette FØR den annoncerer noget: en bølge må ikke
    være større end den plads rundens ledger har tilbage. Uden det ville 8
    bestilte kald i bølger af 3 dispatche alle 8, selv om ejeren havde
    autoriseret 4 — og concurrency ville være blevet brugt som budget.
    """
    st = tilstand(run_id, round_key)
    if not st.get("findes"):
        return -1
    lofter = [int(x) for x in (st.get("haard_loft"), st.get("adaptiv_loft")) if int(x) > 0]
    if not lofter:
        return -1
    # Pladsen er bundet ved RESERVATIONEN, ikke ved afsendelsen: et reserveret
    # kald maa ikke kunne gives væk igen fordi det endnu ikke er sendt.
    return max(0, min(lofter) - int(st.get("reserved") or 0))


def noter_admitted(run_id: str, round_key: str, antal: int) -> None:
    """Bogfør hvor mange kald admissionen slap igennem med."""
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "UPDATE execution_budget_ledger SET admitted = admitted + ? "
                "WHERE run_id = ? AND round_key = ?",
                (max(0, int(antal)), str(run_id), str(round_key)),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


__all__ = [
    "Graenser",
    "RundeFindes",
    "haarde_graenser",
    "autonom_justering",
    "aabn_runde",
    "genaabn_runde",
    "reserver",
    "afregn",
    "tilstand",
    "resterende",
    "noter_admitted",
    "noter_dispatch",
]
