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

import hashlib
import json
import logging
import math
import sqlite3
from dataclasses import dataclass

logger = logging.getLogger(__name__)


def _oploes_vaerktoej(tool_name: str, arguments: object = None) -> tuple[str, object]:
    """Opløs det egentlige værktøj og dets argumenter — inkl. `call_loaded_tool`.

    `call_loaded_tool` er kun en transport: både operationsnøgle og effektklasse
    skal se det indre værktøj, så to forskellige indpakkede værktøjer aldrig
    deler nøgle, og en indpakket mutation aldrig klassificeres forkert.
    """
    navn = str(tool_name or "").strip()
    args = arguments
    if isinstance(args, str):
        try:
            args = json.loads(args) if args.strip() else {}
        except (TypeError, ValueError):  # argumenterne er ikke JSON; behandl dem som den raa streng
            pass
    if navn == "call_loaded_tool" and isinstance(args, dict):
        try:
            from core.tools.kaldt_vaerktoej import KALD_NAVN, pak_ud
        except ImportError:  # udpakningsmodulet er valgfrit; navnefelterne nedenfor er fallback
            pak_ud = None
            KALD_NAVN = ""
        if pak_ud is not None:
            try:
                res_navn, res_args = pak_ud(navn, args)
            except Exception:  # defekt indpakning: fald tilbage til navnefelterne i stedet for at vaelte
                res_navn = ""
            if res_navn and res_navn != KALD_NAVN:
                return str(res_navn).strip(), res_args
        # Defensiv fallback hvis kalderen brugte `tool_name`/`name` i stedet for `navn`.
        indre = str(
            args.get("navn") or args.get("tool_name") or args.get("name") or ""
        ).strip()
        if indre and indre != "call_loaded_tool":
            for _ak in ("argumenter", "arguments", "args"):
                if _ak in args:
                    raa = args.get(_ak)
                    if isinstance(raa, dict):
                        return indre, raa
                    if isinstance(raa, str) and raa.strip():
                        try:
                            parset = json.loads(raa)
                        except (TypeError, ValueError):  # ugyldig JSON: kaldet maa ikke naa frem med halve argumenter
                            return indre, {}
                        return indre, (parset if isinstance(parset, dict) else {})
                    return indre, {}
            return indre, {
                k: v for k, v in args.items()
                if k not in ("navn", "tool_name", "name")
            }
    return navn, args


def effektklasse(tool_name: str, arguments: dict | None = None) -> str:
    """Genbrug den eksisterende effektklassifikation fra `execution_outcome`.

    Konservativ: alt andet end beviseligt `read_only` (herunder `unknown`)
    behandles som potentielt skrivende. Pakker `call_loaded_tool` ud først.
    """
    navn, args = _oploes_vaerktoej(tool_name, arguments)
    try:
        from core.services.execution_outcome import _effekt
    except ImportError:  # klassifikatoren er ikke monteret; konservativt svar er "unknown"
        return "unknown"
    try:
        eff = str(_effekt(navn, args if isinstance(args, dict) else None) or "unknown").strip()
    except Exception:  # klassifikatoren fejlede paa disse argumenter; behandl som skrivende
        return "unknown"
    return eff or "unknown"


def er_laesende(effect_class: str) -> bool:
    """Kun eksplicit og beviseligt `read_only` — alt andet behandles som skrivende."""
    return str(effect_class or "").strip() == "read_only"

#: Vaerktoejer hvor den UDFOERENDE tjeneste selv haandhaever noeglen — dvs. et
#: gentaget kald med samme noegle returnerer det SAMME resultat i stedet for at
#: udfoere virkningen igen. Kun disse maa slippe en mutation igennem et uafklaret
#: udfald paa en identisk noegle: en noegle VI skriver i ledgeren er ikke et bevis
#: — beviset er haandhaevelsen i den anden ende.
#:
#: Hver post kraever et konkret sted i kilden der viser haandhaevelsen. Tilfoej
#: aldrig et navn her fordi det «lyder idempotent».
IDEMPOTENS_HAANDHAEVET: dict[str, str] = {
    # UNIQUE-kolonne + opslag FOER oprettelse: samme noegle genbruger jobbet.
    "veo_video_generate": "core/services/veo_job_store.py:30 (UNIQUE) + get_job_by_idempotency_key",
    # principal+noegle hashes til besked-id; et retry finder og fuldfoerer SAMME besked.
    "nexus_post": "core/services/nexus_inbox.py:20-26,279",
}


def haandhaever_idempotens(tool_name: str) -> bool:
    """True kun naar den udfoerende tjeneste beviseligt haandhaever noeglen selv.

    En tom vaerdi er et NEJ: et kald uden et kendt vaerktoejsnavn kan ikke loefte
    bevisbyrden for at en mutation maa gentages.
    """
    return str(tool_name or "").strip() in IDEMPOTENS_HAANDHAEVET


def byg_operationsnoegle(
    tool_name: str,
    arguments: object = None,
    *,
    owner: str = "",
    workspace: str = "",
    target: str = "",
    session_id: str = "",
    mandate: str = "",
    tool_scope: str = "",
) -> tuple[str, dict[str, str]]:
    """Byg en afgrænset logisk operationsnøgle der overlever `round_key`.

    Binder operationen til autoritativ owner/workspace, execution-target/world
    og intent/mandat — ud over det opløste værktøj (inkl. udpakket
    `call_loaded_tool`) og kanoniske (ikke-`_runtime_*`) argumenter.
    Indeholder ALDRIG `round_key` eller `call_id`, så ny runde eller nyt id
    aldrig kan fungere som ny autorisation.
    """
    navn, args = _oploes_vaerktoej(tool_name, arguments)
    if isinstance(args, dict):
        args = {k: v for k, v in args.items() if not str(k).startswith("_runtime_")}
    try:
        kanonisk = json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        kanonisk = str(args)

    scope = {
        "owner": str(owner or "").strip(),
        "workspace": str(workspace or "").strip(),
        "target": str(target or "").strip(),
        "session_id": str(session_id or "").strip(),
        "mandate": str(mandate or "").strip(),
        "tool_scope": str(tool_scope or "").strip(),
    }
    payload = json.dumps(
        {"scope": scope, "tool": navn, "args": kanonisk},
        sort_keys=True,
        ensure_ascii=False,
    )
    key = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]
    return key, scope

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
    """De adskilte budget-akser: pr. run, pr. runde, concurrency, forsøg, tid og fælles/ancestor.

    Ejerens grænser — ikke Centralens. Et per-round-loft er IKKE i sig selv en
    run-grænse; `max_dispatched` og `max_seconds` gælder hele kørslen (run),
    mens `max_dispatched_per_round`, `max_seconds_per_round` og
    `max_shared_dispatched` bevarer særskilte per-round- og ancestor/shared-lofter.
    """

    #: 1a. Kald pr. RUN: hvor mange må dispatches i alt på tværs af runder (0 = ubegrænset).
    max_dispatched: int = DEFAULT_MAX_DISPATCHED
    #: 2a. Concurrency: hvor mange må køre samtidig (bølgestørrelse).
    max_concurrent: int = DEFAULT_MAX_CONCURRENT
    #: 2b/3. Forsøg: hvor mange gange må én logisk operation forsøges i runnet.
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    #: 3a. Tid pr. RUN: kørslens samlede væg-tid i sekunder (0 = ingen grænse).
    max_seconds: float = DEFAULT_MAX_SECONDS
    #: Kunne ejerens grænse ikke LÆSES, er 0 ikke «ubegrænset» men «ukendt».
    utilgaengelig: bool = False
    #: 1b. Særskilt per-round-loft (0 = intet ekstra loft ud over run-loftet).
    max_dispatched_per_round: int = 0
    #: 3b. Særskilt per-round-tidsgrænse i sekunder (0 = ingen ekstra grænse).
    max_seconds_per_round: float = 0.0
    #: 4. Særskilt ancestor/shared budgetloft (0 = intet fælles loft).
    max_shared_dispatched: int = 0

    def med_adaptiv(self, *, max_dispatched: int | None = None,
                    max_concurrent: int | None = None,
                    max_dispatched_per_round: int | None = None) -> "Graenser":
        """Centralens justering. Kan kun SÆNKE — aldrig hæve over ejerens loft."""
        def _sænk(haard: int, adaptiv: int | None) -> int:
            if adaptiv is None or adaptiv <= 0:
                return haard
            if haard <= 0:
                return int(adaptiv)
            return min(int(haard), int(adaptiv))

        return Graenser(
            max_dispatched=_sænk(self.max_dispatched, max_dispatched),
            max_concurrent=_sænk(self.max_concurrent, max_concurrent),
            max_attempts=self.max_attempts,
            max_seconds=self.max_seconds,
            utilgaengelig=self.utilgaengelig,
            max_dispatched_per_round=_sænk(
                self.max_dispatched_per_round, max_dispatched_per_round,
            ),
            max_seconds_per_round=self.max_seconds_per_round,
            max_shared_dispatched=self.max_shared_dispatched,
        )


def _utilgaengelige_graenser(grund: str) -> Graenser:
    logger.warning(
        "ejerens budget-graenser er utilgaengelige (%s) — execution skal stoppe "
        "(fail-closed), ikke fortsaette uden haandhaevelse",
        grund,
    )
    return Graenser(
        max_dispatched=0,
        max_concurrent=1,
        max_attempts=DEFAULT_MAX_ATTEMPTS,
        max_seconds=DEFAULT_MAX_SECONDS,
        utilgaengelig=True,
    )


def haarde_graenser() -> Graenser:
    """Ejerens grænser. Læses fra runtime-state, så de kan sættes uden deploy.

    Fail-closed: en manglende/ulæselig DB-tilstand eller en ugyldig/malformed
    værdi åbner ALDRIG loftet til `0` (ubegrænset), men markerer grænserne
    `utilgaengelig=True` så execution stopper.
    """
    try:
        from core.runtime.db import get_runtime_state_value
        raw = get_runtime_state_value("execution_budget_hard_limits", {})
    except Exception as exc:  # state utilgængelig: 0 er da IKKE «ubegrænset», men «ukendt»
        return _utilgaengelige_graenser(f"db-fejl: {type(exc).__name__}")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        return _utilgaengelige_graenser(f"ugyldig rodtype: {type(raw).__name__}")

    def _i(key: str, default: int) -> int:
        if key not in raw:
            return default
        val = raw[key]
        if val is None or isinstance(val, bool):
            raise ValueError(f"ugyldig int-graense for {key}: {val!r}")
        if isinstance(val, float):
            if not math.isfinite(val) or not val.is_integer():
                raise ValueError(f"ugyldig int-graense for {key}: {val!r}")
            val = int(val)
        elif isinstance(val, str):
            s = val.strip()
            if not s:
                raise ValueError(f"tom int-graense for {key}")
            val = int(s)
        else:
            val = int(val)
        if val < 0:
            raise ValueError(f"negativ int-graense for {key}: {val}")
        return val

    def _f(key: str, default: float) -> float:
        if key not in raw:
            return default
        val = raw[key]
        if val is None or isinstance(val, bool):
            raise ValueError(f"ugyldig float-graense for {key}: {val!r}")
        if isinstance(val, str):
            s = val.strip()
            if not s:
                raise ValueError(f"tom float-graense for {key}")
            val = float(s)
        else:
            val = float(val)
        if not math.isfinite(val) or val < 0.0:
            raise ValueError(f"ugyldig float-graense for {key}: {val!r}")
        return val

    try:
        return Graenser(
            max_dispatched=_i("max_dispatched", DEFAULT_MAX_DISPATCHED),
            max_concurrent=_i("max_concurrent", DEFAULT_MAX_CONCURRENT),
            max_attempts=_i("max_attempts", DEFAULT_MAX_ATTEMPTS),
            max_seconds=_f("max_seconds", DEFAULT_MAX_SECONDS),
            max_dispatched_per_round=_i("max_dispatched_per_round", 0),
            max_seconds_per_round=_f("max_seconds_per_round", 0.0),
            max_shared_dispatched=_i("max_shared_dispatched", 0),
        )
    except (TypeError, ValueError) as exc:  # ugyldig graense: utilgaengelig er fail-closed, ikke ubegraenset
        return _utilgaengelige_graenser(str(exc))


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
    #: Run-niveau + ancestor/shared ledger (Trin 4). Adskilt fra per-round-tabellen
    #: så per-round-, per-run- og ancestor/shared-budgetter håndhæves hver for sig.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS execution_budget_runs (
            run_id           TEXT NOT NULL PRIMARY KEY,
            parent_run_id    TEXT NOT NULL DEFAULT '',
            shared_budget_id TEXT NOT NULL DEFAULT '',
            reserved         INTEGER NOT NULL DEFAULT 0,
            dispatched       INTEGER NOT NULL DEFAULT 0,
            settled          INTEGER NOT NULL DEFAULT 0,
            haard_loft       INTEGER NOT NULL DEFAULT 0,
            adaptiv_loft     INTEGER NOT NULL DEFAULT 0,
            shared_loft      INTEGER NOT NULL DEFAULT 0,
            max_seconds      REAL    NOT NULL DEFAULT 0,
            aabnet_at        TEXT    NOT NULL DEFAULT ''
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
            "ALTER TABLE execution_budget_ledger "
            "ADD COLUMN round_loft INTEGER NOT NULL DEFAULT 0"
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
    for _ddl in (
        "ALTER TABLE execution_budget_calls ADD COLUMN operation_key TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE execution_budget_calls ADD COLUMN effect_class TEXT NOT NULL DEFAULT 'unknown'",
        "ALTER TABLE execution_budget_calls ADD COLUMN outcome_state TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE execution_budget_calls ADD COLUMN operation_scope TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE execution_budget_calls ADD COLUMN receipt TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE execution_budget_calls ADD COLUMN reconciled INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE execution_budget_calls ADD COLUMN idempotency_key TEXT NOT NULL DEFAULT ''",
        #: Hvilket vaerktoej operationen blev udfoert med. Noeglen alene siger
        #: intet om hvorvidt nogen haandhaever den (8/12-2026).
        "ALTER TABLE execution_budget_calls ADD COLUMN tool_name TEXT NOT NULL DEFAULT ''",
    ):
        try:
            conn.execute(_ddl)
        except sqlite3.OperationalError:
            pass  # kolonnen findes allerede


def _conn():
    from core.runtime import db_core
    conn = db_core.connect()
    # Sæt busy_timeout i SAMME kald som skrivningen (QUICK_FACTS): uvicorn
    # holder DB'en åben, og uden timeout fejler en samtidig skrivning straks.
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _min_positiv(*vaerdier: int) -> int:
    """Mindste positive loft (0 = ubegrænset)."""
    pos = [int(v) for v in vaerdier if v is not None and int(v) > 0]
    return min(pos) if pos else 0


def _ensure_run_row(
    conn: sqlite3.Connection,
    run_id: str,
    *,
    g: Graenser,
    adaptiv: int = 0,
    parent_run_id: str = "",
    shared_budget_id: str = "",
    shared_loft: int = 0,
) -> None:
    """Opret per-run-række hvis den ikke findes. Nulstiller aldrig `aabnet_at` eller `reserved`."""
    rid = str(run_id)
    prid = str(parent_run_id or "").strip()
    sbid = str(shared_budget_id or "").strip()
    sloft = _min_positiv(int(shared_loft or 0), int(g.max_shared_dispatched or 0))
    conn.execute(
        "INSERT OR IGNORE INTO execution_budget_runs "
        "(run_id, parent_run_id, shared_budget_id, haard_loft, adaptiv_loft, "
        " shared_loft, max_seconds, aabnet_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))",
        (rid, prid, sbid, int(g.max_dispatched), int(adaptiv or 0),
         int(sloft), float(g.max_seconds or 0.0)),
    )
    # En tokenautorisation kan have oprettet run-rækken før første runde. I så
    # fald må INSERT OR IGNORE ikke fryse tom lineage eller nul-lofter. Opdater
    # kun governancefelterne; tællerne og åbningstidspunktet bevares.
    conn.execute(
        "UPDATE execution_budget_runs SET "
        "parent_run_id=CASE WHEN parent_run_id='' AND ?!='' THEN ? ELSE parent_run_id END, "
        "shared_budget_id=CASE WHEN shared_budget_id='' AND ?!='' THEN ? ELSE shared_budget_id END, "
        "haard_loft=CASE WHEN ? > 0 AND (haard_loft=0 OR ? < haard_loft) THEN ? ELSE haard_loft END, "
        "adaptiv_loft=CASE WHEN ? > 0 AND (adaptiv_loft=0 OR ? < adaptiv_loft) THEN ? ELSE adaptiv_loft END, "
        "shared_loft=CASE WHEN ? > 0 AND (shared_loft=0 OR ? < shared_loft) THEN ? ELSE shared_loft END, "
        "max_seconds=CASE WHEN ? > 0 AND (max_seconds=0 OR ? < max_seconds) THEN ? ELSE max_seconds END "
        "WHERE run_id=?",
        (prid, prid, sbid, sbid,
         int(g.max_dispatched), int(g.max_dispatched), int(g.max_dispatched),
         int(adaptiv or 0), int(adaptiv or 0), int(adaptiv or 0),
         int(sloft), int(sloft), int(sloft),
         float(g.max_seconds or 0.0), float(g.max_seconds or 0.0), float(g.max_seconds or 0.0),
         rid),
    )
    if sbid:
        conn.execute(
            "INSERT OR IGNORE INTO execution_budget_runs "
            "(run_id, parent_run_id, shared_budget_id, haard_loft, adaptiv_loft, "
            " shared_loft, max_seconds, aabnet_at) "
            "VALUES (?, '', ?, ?, 0, ?, ?, datetime('now'))",
            (sbid, sbid, int(sloft), int(sloft), float(g.max_seconds or 0.0)),
        )


def _ancestor_keys(conn: sqlite3.Connection, run_id: str) -> list[str]:
    """Find særskilte ancestor/shared budget-rækker for et run (cyklus-sikret)."""
    keys: list[str] = []
    seen = {str(run_id)}
    cur_id = str(run_id)
    for _ in range(8):
        row = conn.execute(
            "SELECT parent_run_id, shared_budget_id FROM execution_budget_runs "
            "WHERE run_id = ?",
            (cur_id,),
        ).fetchone()
        if row is None:
            break
        prid = str(row[0] or "").strip()
        sbid = str(row[1] or "").strip()
        if sbid and sbid not in seen:
            seen.add(sbid)
            keys.append(sbid)
        if prid and prid not in seen:
            seen.add(prid)
            keys.append(prid)
            cur_id = prid
        else:
            break
    return keys


def aabn_runde(
    run_id: str,
    round_key: str,
    *,
    bestilt: int,
    adaptiv: int | None = None,
    round_loft: int = 0,
    parent_run_id: str = "",
    shared_budget_id: str = "",
    shared_loft: int = 0,
) -> None:
    """Åbn rundens ledger og sikre run-ledgeren. Kaster ``RundeFindes`` hvis runden allerede findes.

    Per-run-rækken oprettes én gang pr. `run_id` og nulstilles aldrig af nye runder.
    """
    g = haarde_graenser()
    if g.utilgaengelig:
        raise RuntimeError("ejerens budget-graenser er utilgaengelige (fail-closed)")
    if adaptiv is not None:
        g = g.med_adaptiv(max_dispatched=adaptiv)
    r_loft = _min_positiv(int(round_loft or 0), int(g.max_dispatched_per_round or 0))
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "INSERT OR IGNORE INTO execution_budget_ledger "
                "(run_id, round_key, bestilt, haard_loft, adaptiv_loft, round_loft, aabnet_at) "
                "VALUES (?, ?, ?, ?, ?, ?, datetime('now'))",
                (str(run_id), str(round_key), int(bestilt),
                 int(g.max_dispatched), int(adaptiv or 0), int(r_loft)),
            )
            if cur.rowcount != 1:
                raise RundeFindes(f"runden findes: {run_id}/{round_key}")
            _ensure_run_row(
                conn,
                str(run_id),
                g=g,
                adaptiv=int(adaptiv or 0),
                parent_run_id=parent_run_id,
                shared_budget_id=shared_budget_id,
                shared_loft=shared_loft,
            )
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
    nulstiller ikke tællerne og flytter ikke åbningstiden: et forsøg eller tid
    der allerede er brugt, er stadig brugt. Kaster ``LookupError`` hvis runden
    ikke findes, så en manglende ledger aldrig ligner en gyldig åbning.
    """
    logger.info("genaabner budget-runde %s/%s — taellere bevares", run_id, round_key)
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE execution_budget_ledger SET bestilt = bestilt "
                "WHERE run_id = ? AND round_key = ?",
                (str(run_id), str(round_key)),
            )
            if cur.rowcount != 1:
                raise LookupError(f"runden findes ikke: {run_id}/{round_key}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def reserver(run_id: str, round_key: str, call_id: str, *,
             operation_key: str = "",
             effect_class: str = "unknown",
             operation_scope: dict[str, str] | str | None = None,
             idempotency_key: str = "",
             tool_name: str = "") -> bool:
    """Reservér dispatch-plads for ÉT bestemt kald — atomisk og identitetsbaseret.

    True = reserveret, False = afvist. Afvisningen kan skyldes:

    * rundens/kørslens samlede plads er brugt (``max_dispatched``)
    * tidsgrænsen er overskredet (``max_seconds``)
    * den logiske operation har et uafklaret udfald på tværs af runder (for
      tilstand 4 ``unknown_outcome`` blokeres retry automatisk når effektklassen
      ikke er beviseligt ``read_only`` og operationen ikke bærer samme
      ``idempotency_key`` *og* det udførende værktøj beviseligt håndhæver den
      selv — se ``IDEMPOTENS_HAANDHAEVET``)
    * den logiske operation har brugt sine forsøg (``max_attempts``, på tværs af runder)
    * samme ``call_id`` er allerede reserveret/udført

    Et afvist kald brænder IKKE sine forsøg: tælleren rulles tilbage sammen med
    transaktionen, så et kald der blev nægtet plads stadig kan køre senere.
    """
    cid = str(call_id or "").strip()
    if not cid:
        return False
    op = str(operation_key or "").strip() or cid
    eff = str(effect_class or "unknown").strip() or "unknown"
    idem = str(idempotency_key or "").strip()
    if isinstance(operation_scope, dict):
        scope_json = json.dumps(operation_scope, sort_keys=True, ensure_ascii=False)
    else:
        scope_json = str(operation_scope or "")
    g = haarde_graenser()
    if g.utilgaengelig:
        logger.warning("budget: afviser reservation — ejerens graenser er utilgaengelige")
        return False
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            # 1a. Tidsgrænse pr. RUN (på tværs af alle runder i runnet — ny runde
            # nulstiller aldrig uret). Tjekker tidligste åbningstid mellem
            # run-rækken og rundens ledger-rækker.
            run_row = conn.execute(
                "SELECT reserved, haard_loft, adaptiv_loft, max_seconds, aabnet_at "
                "FROM execution_budget_runs WHERE run_id = ?",
                (str(run_id),),
            ).fetchone()
            eff_run_seconds = float(g.max_seconds or 0.0)
            if run_row is not None and float(run_row[3] or 0.0) > 0:
                eff_run_seconds = (
                    min(eff_run_seconds, float(run_row[3]))
                    if eff_run_seconds > 0
                    else float(run_row[3])
                )
            if eff_run_seconds > 0:
                row = conn.execute(
                    "SELECT MAX((julianday('now') - julianday(t)) * 86400.0) FROM ("
                    "  SELECT aabnet_at AS t FROM execution_budget_ledger WHERE run_id = ? "
                    "  UNION ALL "
                    "  SELECT aabnet_at AS t FROM execution_budget_runs WHERE run_id = ? AND aabnet_at != ''"
                    ")",
                    (str(run_id), str(run_id)),
                ).fetchone()
                if row is not None and row[0] is not None and float(row[0]) > eff_run_seconds:
                    conn.execute("ROLLBACK")
                    logger.warning(
                        "budget: run %s overskred tidsgraensen (%.1fs > %.1fs)",
                        run_id, float(row[0]), eff_run_seconds,
                    )
                    return False

            # 1b. Særskilt per-round-tidsgrænse (hvis konfigureret).
            if float(g.max_seconds_per_round or 0.0) > 0:
                row_rsec = conn.execute(
                    "SELECT (julianday('now') - julianday(aabnet_at)) * 86400.0 "
                    "FROM execution_budget_ledger WHERE run_id = ? AND round_key = ?",
                    (str(run_id), str(round_key)),
                ).fetchone()
                if (row_rsec is not None and row_rsec[0] is not None
                        and float(row_rsec[0]) > float(g.max_seconds_per_round)):
                    conn.execute("ROLLBACK")
                    logger.warning(
                        "budget: runden %s/%s overskred per-round tidsgraense (%.1fs > %.1fs)",
                        run_id, round_key, float(row_rsec[0]), g.max_seconds_per_round,
                    )
                    return False

            # 1c. Ancestor/shared tidsgrænse.
            ancestors = _ancestor_keys(conn, str(run_id))
            for anc_id in ancestors:
                anc_row = conn.execute(
                    "SELECT max_seconds, (julianday('now') - julianday(aabnet_at)) * 86400.0 "
                    "FROM execution_budget_runs WHERE run_id = ?",
                    (anc_id,),
                ).fetchone()
                if (anc_row is not None and float(anc_row[0] or 0.0) > 0
                        and anc_row[1] is not None
                        and float(anc_row[1]) > float(anc_row[0])):
                    conn.execute("ROLLBACK")
                    logger.warning(
                        "budget: ancestor/shared %s overskred tidsgraensen", anc_id,
                    )
                    return False

            # 2a. Operationstilstand på tværs af runder (Trin 3 + C durable outcomes):
            # Tilstand 4 (`unknown_outcome`) blokerer automatisk retry når
            # effektklassen ikke er beviseligt `read_only` (på både tidligere og
            # nyt kald) OG operationen ikke bærer samme ikke-tomme idempotensnøgle.
            # Øvrige uafklarede tilstande (`dispatched`, `requested`, `partial`)
            # blokerer altid indtil afslutning eller eksplicit reconciliation.
            uafklarede = conn.execute(
                "SELECT call_id, round_key, effect_class, outcome_state, idempotency_key, "
                "       tool_name "
                "FROM execution_budget_calls "
                "WHERE run_id = ? AND operation_key = ? "
                "  AND ((dispatched = 1 AND settled = 0) "
                "       OR outcome_state IN ('unknown_outcome', 'partial', 'requested', "
                "                             'confirmed_applied', 'confirmed_partial', "
                "                             'known_effect', 'succeeded', "
                "                             'compensated', 'confirmed'))",
                (str(run_id), op),
            ).fetchall()
            for uafklaret in uafklarede:
                tidligere_eff = str(uafklaret[2] or "unknown")
                tidligere_tilstand = str(uafklaret[3] or "")
                tidligere_idem = str(uafklaret[4] or "").strip()
                tidligere_navn = str(uafklaret[5] or "").strip()
                if tidligere_tilstand in _REPLAY_BLOKERET:
                    # Afklaret OG udfoert: kaldet er afsluttet, men operationen
                    # maa ikke gentages. Replay-beskyttelsen overlever
                    # reconciliation — det er to beslutninger (GPT, 8/12-2026).
                    conn.execute("ROLLBACK")
                    logger.warning(
                        "budget: operation %s i run %s er afsluttet som %s og "
                        "maa ikke gentages (call_id=%s)",
                        op[:16], run_id, tidligere_tilstand, uafklaret[0],
                    )
                    return False
                if tidligere_tilstand == "unknown_outcome":
                    if er_laesende(tidligere_eff) and er_laesende(eff):
                        continue
                    # En identisk noegle er IKKE i sig selv et bevis: uden en
                    # tjeneste der selv haandhaever den ville et retry udfoere
                    # mutationen igen med noeglen som undskyldning.
                    # En række UDEN dokumenteret værktøjsidentitet kan ikke
                    # løfte bevisbyrden: et nyt navn må ikke give en gammel
                    # række tillid (GPT, 8/12-2026). Begge sider skal navngive
                    # det SAMME værktøj, og det skal håndhæve nøglen selv.
                    if (tidligere_idem and idem == tidligere_idem
                            and tidligere_navn and tidligere_navn == tool_name
                            and haandhaever_idempotens(tool_name)):
                        continue
                conn.execute("ROLLBACK")
                logger.warning(
                    "budget: operation %s i run %s blokeret af uafklaret "
                    "tilstand=%s (call_id=%s, round=%s, effect=%s/%s)",
                    op[:16], run_id, tidligere_tilstand or "inflight",
                    uafklaret[0], uafklaret[1], eff, tidligere_eff,
                )
                return False

            # 2b. Samme call_id må aldrig genbruges på tværs af runder i samme run.
            brugt_id = conn.execute(
                "SELECT 1 FROM execution_budget_calls "
                "WHERE run_id = ? AND call_id = ? "
                "  AND (forsog > 0 OR dispatched = 1 OR settled = 1) "
                "LIMIT 1",
                (str(run_id), cid),
            ).fetchone()
            if brugt_id is not None:
                conn.execute("ROLLBACK")
                return False

            # 2c. Forsøgs-grænsen for den LOGISKE OPERATION på tværs af runder
            # og call_id'er: ny runde eller nyt id åbner ikke et frisk budget.
            # Beviseligt `read_only`-læsninger der allerede er afregnet som
            # vellykkede må dog fortsat gentages inden for det autoriserede
            # dispatch-budget — kun fejlede/uafklarede forsøg tæller mod
            # `max_attempts`, så gentagne læsninger ikke blokeres efter 3 kald.
            if int(g.max_attempts) > 0:
                if er_laesende(eff):
                    row = conn.execute(
                        "SELECT COALESCE(SUM(forsog), 0) FROM execution_budget_calls "
                        "WHERE run_id = ? AND operation_key = ? "
                        "  AND NOT (settled = 1 AND outcome_state IN ('ok', 'succeeded'))",
                        (str(run_id), op),
                    ).fetchone()
                else:
                    row = conn.execute(
                        "SELECT COALESCE(SUM(forsog), 0) FROM execution_budget_calls "
                        "WHERE run_id = ? AND operation_key = ?",
                        (str(run_id), op),
                    ).fetchone()
                if row is not None and int(row[0]) >= int(g.max_attempts):
                    conn.execute("ROLLBACK")
                    return False

            # 2d. Kaldets egen række — identiteten der gør afregningen idempotent.
            conn.execute(
                "INSERT OR IGNORE INTO execution_budget_calls "
                "(run_id, round_key, call_id, forsog, settled, operation_key, "
                " effect_class, outcome_state, operation_scope, receipt, reconciled, idempotency_key, "
                " tool_name) "
                "VALUES (?, ?, ?, 0, 0, ?, ?, 'reserved', ?, '', 0, ?, ?)",
                (str(run_id), str(round_key), cid, op, eff, scope_json, idem,
                 str(tool_name or "").strip()),
            )
            cur = conn.execute(
                "UPDATE execution_budget_calls "
                "SET forsog = forsog + 1, operation_key = ?, effect_class = ?, "
                "    outcome_state = 'reserved', idempotency_key = ?, "
                "    operation_scope = CASE WHEN ? != '' THEN ? ELSE operation_scope END "
                "WHERE run_id = ? AND round_key = ? AND call_id = ? "
                "  AND settled = 0 AND forsog = 0",
                (op, eff, idem, scope_json, scope_json, str(run_id), str(round_key), cid),
            )
            if cur.rowcount != 1:
                conn.execute("ROLLBACK")
                return False

            # 3a. Per-round plads (bevarer særskilt per-round-loft og adaptivt loft).
            eff_round_cap = _min_positiv(int(g.max_dispatched_per_round or 0))
            cur = conn.execute(
                "UPDATE execution_budget_ledger "
                "SET reserved = reserved + 1, forsog = forsog + 1 "
                "WHERE run_id = ? AND round_key = ? "
                "  AND (haard_loft = 0 OR reserved + 1 <= haard_loft) "
                "  AND (adaptiv_loft = 0 OR reserved + 1 <= adaptiv_loft) "
                "  AND (round_loft = 0 OR reserved + 1 <= round_loft) "
                "  AND (? = 0 OR reserved + 1 <= ?)",
                (str(run_id), str(round_key), eff_round_cap, eff_round_cap),
            )
            if cur.rowcount != 1:
                conn.execute("ROLLBACK")
                return False

            # 3b. Per-run plads (gælder på tværs af ALLE runder i samme run).
            if run_row is None:
                _ensure_run_row(conn, str(run_id), g=g)
                run_row = conn.execute(
                    "SELECT reserved, haard_loft, adaptiv_loft, max_seconds, aabnet_at "
                    "FROM execution_budget_runs WHERE run_id = ?",
                    (str(run_id),),
                ).fetchone()
            eff_run_cap = _min_positiv(
                int(run_row[1] or 0) if run_row is not None else 0,
                int(run_row[2] or 0) if run_row is not None else 0,
                int(g.max_dispatched or 0),
            )
            cur_run = conn.execute(
                "UPDATE execution_budget_runs "
                "SET reserved = reserved + 1 "
                "WHERE run_id = ? AND (? = 0 OR reserved + 1 <= ?)",
                (str(run_id), eff_run_cap, eff_run_cap),
            )
            if cur_run.rowcount != 1:
                conn.execute("ROLLBACK")
                return False

            # 3c. Ancestor/shared budgetloft (hvis runnet har parent eller fælles budget).
            for anc_id in ancestors:
                anc_r = conn.execute(
                    "SELECT haard_loft, adaptiv_loft, shared_loft "
                    "FROM execution_budget_runs WHERE run_id = ?",
                    (anc_id,),
                ).fetchone()
                if anc_r is None:
                    continue
                eff_anc_cap = _min_positiv(
                    int(anc_r[0] or 0),
                    int(anc_r[1] or 0),
                    int(anc_r[2] or 0),
                    int(g.max_shared_dispatched or 0),
                )
                cur_anc = conn.execute(
                    "UPDATE execution_budget_runs "
                    "SET reserved = reserved + 1 "
                    "WHERE run_id = ? AND (? = 0 OR reserved + 1 <= ?)",
                    (anc_id, eff_anc_cap, eff_anc_cap),
                )
                if cur_anc.rowcount != 1:
                    conn.execute("ROLLBACK")
                    return False

            ok = True
            conn.execute("COMMIT")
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
                "UPDATE execution_budget_calls "
                "SET dispatched = 1, outcome_state = 'dispatched' "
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
            conn.execute(
                "UPDATE execution_budget_runs SET dispatched = dispatched + 1 "
                "WHERE run_id = ?",
                (str(run_id),),
            )
            for anc_id in _ancestor_keys(conn, str(run_id)):
                conn.execute(
                    "UPDATE execution_budget_runs SET dispatched = dispatched + 1 "
                    "WHERE run_id = ?",
                    (anc_id,),
                )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return True


#: De fire durable afbrydelses-/udfaldstilstande i ledgeren:
#: 1. ``requested`` — afbrydelse anmodet, kaldet kan stadig være i gang (settled=0).
#: 2. ``confirmed`` — værten bekræftede at kaldet stoppede, intet blev udført (settled=1).
#: 3. ``known_effect`` — kaldet blev udført, effekten er kendt og afregnet (settled=1).
#: 4. ``unknown_outcome`` — afbrydelse anmodet, udfaldet er ukendt; sideeffekt mulig (settled=0).
DURABLE_UDFALDSTILSTANDE = frozenset({
    "requested",
    "confirmed",
    "known_effect",
    "unknown_outcome",
})
_UAFKLAREDE_TILSTANDE = frozenset({"unknown_outcome", "partial", "requested"})
_AFSLUTTEDE_AFBRYDELSESTILSTANDE = frozenset({
    "confirmed",
    "known_effect",
    # `confirmed_absent` afslutter kaldet (intet blev udfoert), men aabner
    # samtidig for et nyt autoriseret forsoeg: settlement og retry-politik er
    # to beslutninger (Bjoern + GPT, 8/12-2026). Den laa tidligere kun i det
    # noterbare saet, saa tilstanden blev skrevet UDEN at saette `settled`.
    "confirmed_absent",
})
_NOTERBARE_UDFALDSTILSTANDE = (
    _UAFKLAREDE_TILSTANDE | _AFSLUTTEDE_AFBRYDELSESTILSTANDE
)
_TILLADTE_OVERGANGE: dict[str, frozenset[str]] = {
    "dispatched": frozenset({"requested", "confirmed", "known_effect", "unknown_outcome", "partial"}),
    "requested": frozenset({"requested", "confirmed", "confirmed_absent", "known_effect", "unknown_outcome", "partial"}),
    "unknown_outcome": frozenset({"unknown_outcome"}),
    "partial": frozenset({"partial", "unknown_outcome"}),
}
_GYLDIGE_AFREGNINGS_UDFALD = frozenset({
    "ok",
    "succeeded",
    "error",
    "failed_documented",
    "blocked",
    "approval_needed",
    "rejected_before_execution",
    "cancelled",
    "confirmed",
    "known_effect",
    "reconciled",
    "confirmed_absent",
    "confirmed_applied",
    "compensated",
})


def _opdater_settled_taellere(
    conn: sqlite3.Connection, run_id: str, round_key: str, forbrugt_ms: float = 0.0,
) -> None:
    """Tæl `settled` op i runde-, run- og ancestor-ledgere i en åben transaktion."""
    conn.execute(
        "UPDATE execution_budget_ledger "
        "SET settled = settled + 1, forbrugt_ms = forbrugt_ms + ? "
        "WHERE run_id = ? AND round_key = ?",
        (max(0.0, float(forbrugt_ms or 0.0)), run_id, round_key),
    )
    conn.execute(
        "UPDATE execution_budget_runs SET settled = settled + 1 WHERE run_id = ?",
        (run_id,),
    )
    for anc_id in _ancestor_keys(conn, run_id):
        conn.execute(
            "UPDATE execution_budget_runs SET settled = settled + 1 WHERE run_id = ?",
            (anc_id,),
        )


def noter_ukendt_udfald(run_id: str, round_key: str, call_id: str, *,
                        grund: str = "", receipt: str = "",
                        tilstand: str = "unknown_outcome",
                        forbrugt_ms: float = 0.0) -> bool:
    """Persistér en af de fire durable udfalds-/afbrydelsestilstande (eller `partial`).

    * ``requested`` / ``unknown_outcome`` / ``partial`` bevarer ``dispatched=1, settled=0``.
    * ``confirmed`` / ``known_effect`` afslutter kaldet (``settled=1``) og opdaterer
      ledgerens tællere, når overgangen fra ``dispatched`` eller ``requested`` er gyldig.
    * Tilstand 4 (``unknown_outcome``) kan ikke nedgraderes eller afregnes som ren fejl;
      den kræver eksplicit reconciliation (``afklar_operation``).
    """
    cid = str(call_id or "").strip()
    if not cid:
        return False
    st_val = str(tilstand or "unknown_outcome").strip()
    if st_val not in _NOTERBARE_UDFALDSTILSTANDE:
        raise ValueError(
            f"noter_ukendt_udfald kraever tilstand i {sorted(_NOTERBARE_UDFALDSTILSTANDE)}, "
            f"fik {st_val!r}"
        )
    kvit = str(receipt or grund or st_val)[:500]
    afslutter = st_val in _AFSLUTTEDE_AFBRYDELSESTILSTANDE
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT dispatched, settled, outcome_state "
                "FROM execution_budget_calls "
                "WHERE run_id = ? AND round_key = ? AND call_id = ?",
                (str(run_id), str(round_key), cid),
            ).fetchone()
            if row is None or int(row[0] or 0) != 1 or int(row[1] or 0) != 0:
                conn.execute("ROLLBACK")
                return False
            raa_nuv = str(row[2] or "")
            nuv = raa_nuv.strip() or "dispatched"
            if st_val not in _TILLADTE_OVERGANGE.get(nuv, frozenset()):
                conn.execute("ROLLBACK")
                return False
            if afslutter:
                cur = conn.execute(
                    "UPDATE execution_budget_calls "
                    "SET settled = 1, outcome_state = ?, receipt = ? "
                    "WHERE run_id = ? AND round_key = ? AND call_id = ? "
                    "  AND dispatched = 1 AND settled = 0 AND outcome_state = ?",
                    (st_val, kvit, str(run_id), str(round_key), cid, raa_nuv),
                )
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    return False
                _opdater_settled_taellere(conn, str(run_id), str(round_key), forbrugt_ms)
                conn.execute("COMMIT")
                return True
            cur = conn.execute(
                "UPDATE execution_budget_calls "
                "SET outcome_state = ?, receipt = ? "
                "WHERE run_id = ? AND round_key = ? AND call_id = ? "
                "  AND dispatched = 1 AND settled = 0 AND outcome_state = ?",
                (st_val, kvit, str(run_id), str(round_key), cid, raa_nuv),
            )
            ok = cur.rowcount == 1
            conn.execute("COMMIT" if ok else "ROLLBACK")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return ok


def afregn(run_id: str, round_key: str, *, call_id: str, udfald: str,
           forbrugt_ms: float = 0.0, receipt: str = "") -> bool:
    """Afregn ÉT kald — identitetsbaseret, idempotent og med `settled <= dispatched`.

    Returnerer True hvis denne afregning var den FØRSTE for kaldet. En bølge
    der køres igen, eller et resultat der kommer to gange, tæller ikke dobbelt:
    rækken kræver ``dispatched = 1 AND settled = 0`` i WHERE. Et kald der
    aldrig blev dispatchet kan dermed aldrig afregnes som afsluttet.

    ``requested``, ``partial`` og ``unknown_outcome`` afregnes ALDRIG som
    afsluttede fejl: de bevares som uafklarede tilstande (`settled = 0`) og
    returnerer False. En række der allerede er i ``unknown_outcome`` eller
    ``partial`` kan ikke efterfølgende afregnes som en ren fejl.
    """
    udf = str(udfald or "").strip()
    if not udf:
        raise ValueError("afregn kraever et udfald — et uklassificeret kald maa ikke se afregnet ud")
    cid = str(call_id or "").strip()
    if not cid:
        raise ValueError("afregn kraever et call_id — uden identitet kan afregningen ikke goeres idempotent")
    if udf in _UAFKLAREDE_TILSTANDE:
        noter_ukendt_udfald(
            run_id, round_key, cid, grund=udf, receipt=receipt, tilstand=udf,
        )
        return False
    if udf not in _GYLDIGE_AFREGNINGS_UDFALD:
        raise ValueError(
            f"afregn kraever et dokumenteret udfald i {sorted(_GYLDIGE_AFREGNINGS_UDFALD)}, "
            f"fik {udf!r}"
        )
    kvit = str(receipt or udf)[:500]
    with _conn() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE execution_budget_calls "
                "SET settled = 1, outcome_state = ?, receipt = ? "
                "WHERE run_id = ? AND round_key = ? AND call_id = ? "
                "  AND dispatched = 1 AND settled = 0 "
                "  AND outcome_state NOT IN ('unknown_outcome', 'partial')",
                (udf, kvit, str(run_id), str(round_key), cid),
            )
            if cur.rowcount != 1:
                conn.execute("ROLLBACK")
                return False
            _opdater_settled_taellere(conn, str(run_id), str(round_key), forbrugt_ms)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return True


def operation_tilstand(run_id: str, *, call_id: str = "",
                       operation_key: str = "") -> dict[str, object]:
    """Læs operationens tilstand på tværs af runder i samme run."""
    cid = str(call_id or "").strip()
    op = str(operation_key or "").strip()
    with _conn() as conn:
        _ensure(conn)
        uafklaret = None
        if op:
            uafklaret = conn.execute(
                "SELECT call_id, round_key, effect_class, outcome_state, receipt, idempotency_key "
                "FROM execution_budget_calls "
                "WHERE run_id = ? AND operation_key = ? AND reconciled = 0 "
                "  AND ((dispatched = 1 AND settled = 0) "
                "       OR outcome_state IN ('unknown_outcome', 'partial', 'requested')) "
                "LIMIT 1",
                (str(run_id), op),
            ).fetchone()
        if uafklaret is None and cid:
            uafklaret = conn.execute(
                "SELECT call_id, round_key, effect_class, outcome_state, receipt, idempotency_key "
                "FROM execution_budget_calls "
                "WHERE run_id = ? AND call_id = ? AND reconciled = 0 "
                "  AND ((dispatched = 1 AND settled = 0) "
                "       OR outcome_state IN ('unknown_outcome', 'partial', 'requested')) "
                "LIMIT 1",
                (str(run_id), cid),
            ).fetchone()
        samme_id_brugt = False
        if cid:
            row_id = conn.execute(
                "SELECT 1 FROM execution_budget_calls "
                "WHERE run_id = ? AND call_id = ? "
                "  AND (forsog > 0 OR dispatched = 1 OR settled = 1) "
                "LIMIT 1",
                (str(run_id), cid),
            ).fetchone()
            samme_id_brugt = row_id is not None
        forsog_i_alt = 0
        if op:
            row_f = conn.execute(
                "SELECT COALESCE(SUM(forsog), 0) FROM execution_budget_calls "
                "WHERE run_id = ? AND operation_key = ?",
                (str(run_id), op),
            ).fetchone()
            forsog_i_alt = int(row_f[0]) if row_f is not None else 0
    return {
        "uafklaret_ukendt": uafklaret is not None,
        "uafklaret_call_id": str(uafklaret[0]) if uafklaret is not None else "",
        "uafklaret_round_key": str(uafklaret[1]) if uafklaret is not None else "",
        "effect_class": str(uafklaret[2]) if uafklaret is not None else "unknown",
        "outcome_state": str(uafklaret[3]) if uafklaret is not None else "",
        "receipt": str(uafklaret[4]) if uafklaret is not None else "",
        "idempotency_key": str(uafklaret[5]) if uafklaret is not None else "",
        "samme_call_id_brugt": samme_id_brugt,
        "forsog_i_alt": forsog_i_alt,
    }


@dataclass(frozen=True)
class ReconciliationEvidens:
    """Struktureret, verificerbar evidens til reconciliation af ukendt/delvist udfald.

    En vilkårlig ikke-tom tekststreng er aldrig bevis. Reconciliation kræver:
    - `call_id`: identiteten på det konkrete uafklarede kald i ledgeren
    - `receipt_id`: faktisk kvittering, verifikations-call_id eller ekstern reference
      (må ikke være identisk med det fejlede `call_id` selv)
    - `verified_by`: hvem eller hvilket verifikationskald der dokumenterede tilstanden
    - `konklusion`: dokumenteret sluttilstand fra det lukkede vokabular
    """

    call_id: str
    receipt_id: str
    verified_by: str
    konklusion: str = "confirmed_absent"
    detalje: str = ""


#: Konklusioner der AFSLUTTER kaldet og tæller i `settled`. At et kald er
#: afsluttet er ÉN beslutning; om operationen maa gentages er en ANDEN
#: (GPT + Bjoern, 8/12-2026). Foer fjernede `reconciled = 1` begge egenskaber
#: paa én gang, saa en bekreaftet udfoert mutation kunne koeres igen som
#: bivirkning af at den blev afklaret. `confirmed_absent` afslutter kaldet —
#: intet blev udfoert — og aabner derfor for et nyt autoriseret forsoeg.
_AFSLUTTENDE_RECONCILIATION = frozenset({
    "confirmed_applied",
    "confirmed_absent",
    "confirmed_partial",
    "known_effect",
    "succeeded",
    "compensated",
    "confirmed",
})

#: Konklusioner der PERMANENT blokerer gentagelse af den logiske operation.
#: Replay-beskyttelsen læses af `reserver` uafhængigt af `reconciled`: en
#: afklaring flytter tilstanden, den ophæver ikke vaernet.
_REPLAY_BLOKERET = frozenset({
    "confirmed_applied",
    "confirmed_partial",
    "known_effect",
    "succeeded",
    "compensated",
    "confirmed",
})

_GYLDIGE_RECONCILIATION_TILSTANDE = frozenset({
    "reconciled",
    "confirmed_absent",
    "confirmed_applied",
    "confirmed_partial",
    "confirmed",
    "known_effect",
    "compensated",
    "failed_documented",
    "succeeded",
})



def _ensure_transitions(conn: sqlite3.Connection) -> None:
    """Append-only historik over reconciliation- og settlement-overgange.

    `execution_budget_calls` baerer den AKTUELLE tilstand pr. kald og maa
    opdateres — det er saadan tilstanden flyttes. Historikken maa ikke forsvinde
    med den: en `confirmed_applied` der senere afklares igen skal kunne ses som
    to overgange, ikke som én overskrevet vaerdi (Bjoern, 8/12-2026:
    «Overskrivning af outcome_state og receipt alene er ikke append-only
    historik»). Tabellen skrives derfor KUN til — ingen UPDATE/DELETE.
    """
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS execution_budget_transitions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            round_key TEXT NOT NULL DEFAULT '',
            call_id TEXT NOT NULL,
            operation_key TEXT NOT NULL DEFAULT '',
            fra_tilstand TEXT NOT NULL DEFAULT '',
            til_tilstand TEXT NOT NULL,
            receipt TEXT NOT NULL DEFAULT '',
            verified_by TEXT NOT NULL DEFAULT '',
            detalje TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )


def reconciliation_historik(
    run_id: str, operation_key: str = "",
) -> list[dict[str, object]]:
    """Alle tilstandsovergange for en operation — Centralens lineage-visning."""
    with _conn() as conn:
        _ensure(conn)
        _ensure_transitions(conn)
        if operation_key:
            rows = conn.execute(
                "SELECT call_id, operation_key, fra_tilstand, til_tilstand, "
                "       receipt, verified_by, detalje, created_at "
                "FROM execution_budget_transitions "
                "WHERE run_id = ? AND operation_key = ? ORDER BY id",
                (str(run_id), str(operation_key)),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT call_id, operation_key, fra_tilstand, til_tilstand, "
                "       receipt, verified_by, detalje, created_at "
                "FROM execution_budget_transitions WHERE run_id = ? ORDER BY id",
                (str(run_id),),
            ).fetchall()
    noegler = ("call_id", "operation_key", "fra_tilstand", "til_tilstand",
               "receipt", "verified_by", "detalje", "created_at")
    return [dict(zip(noegler, r)) for r in rows]


def afklar_operation(
    run_id: str,
    operation_key: str,
    *,
    evidens: ReconciliationEvidens | dict[str, object],
    ny_tilstand: str = "",
) -> int:
    """Eksplicit reconciliation af et ukendt/delvist udfald før fornyet udførelse.

    Kræver faktisk struktureret evidens (`ReconciliationEvidens` eller dict med
    `call_id`, `receipt_id` og `verified_by`) bundet til den konkrete uafklarede
    række i ledgeren. En vilkårlig ikke-tom tekststreng afvises.
    """
    op = str(operation_key or "").strip()
    if not op:
        raise ValueError("afklar_operation kraever operation_key")
    if isinstance(evidens, ReconciliationEvidens):
        ev_call_id = str(evidens.call_id or "").strip()
        ev_receipt_id = str(evidens.receipt_id or "").strip()
        ev_verified_by = str(evidens.verified_by or "").strip()
        ev_konklusion = str(ny_tilstand or evidens.konklusion or "").strip()
        ev_detalje = str(evidens.detalje or "").strip()
    elif isinstance(evidens, dict):
        ev_call_id = str(evidens.get("call_id") or "").strip()
        ev_receipt_id = str(
            evidens.get("receipt_id") or evidens.get("receipt") or ""
        ).strip()
        ev_verified_by = str(
            evidens.get("verified_by") or evidens.get("kilde") or ""
        ).strip()
        ev_konklusion = str(
            ny_tilstand or evidens.get("konklusion") or "reconciled"
        ).strip()
        ev_detalje = str(evidens.get("detalje") or "").strip()
    else:
        raise ValueError(
            "afklar_operation kraever struktureret evidens (ReconciliationEvidens "
            "eller dict med call_id, receipt_id og verified_by) — en vilkaarlig "
            "streng er ikke bevis"
        )
    if not ev_call_id:
        raise ValueError("afklar_operation kraever call_id paa det uafklarede kald")
    if not ev_receipt_id:
        raise ValueError("afklar_operation kraever en faktisk receipt_id/kvittering")
    if ev_receipt_id == ev_call_id:
        raise ValueError("receipt_id maa ikke vaere det fejlede call_id selv")
    if not ev_verified_by:
        raise ValueError("afklar_operation kraever verified_by (hvem/hvad der verificerede)")
    if ev_konklusion not in _GYLDIGE_RECONCILIATION_TILSTANDE:
        raise ValueError(
            f"ugyldig reconciliation-tilstand {ev_konklusion!r}; skal vaere i "
            f"{sorted(_GYLDIGE_RECONCILIATION_TILSTANDE)}"
        )
    # Kvitteringen skal vaere BUNDET til noget der faktisk findes i ledgeren for
    # dette run — en vilkaarlig ikke-tom streng er ikke bevis. Vi accepterer kun
    # en receipt_id der enten er et kendt call_id i runnet eller en receipt der
    # allerede er registreret paa en raekke.
    #: Receipten skal vaere bundet til DENNE operation. Foer blev der slaaet op
    #: paa runnet alene, saa en receipt fra en vilkaarlig anden operation i
    #: samme run kunne afklare det forkerte kald (maalt 8/12-2026).
    with _conn() as _bconn:
        _ensure(_bconn)
        _bundet = _bconn.execute(
            "SELECT 1 FROM execution_budget_calls "
            "WHERE run_id = ? AND operation_key = ? "
            "  AND (call_id = ? OR receipt = ?) LIMIT 1",
            (str(run_id), op, ev_receipt_id, ev_receipt_id),
        ).fetchone()
    if _bundet is None:
        raise ValueError(
            f"receipt_id {ev_receipt_id!r} er ikke bundet til operation {op!r} i run "
            f"{run_id} — reconciliation kraever evidens for DENNE operation, "
            f"ikke en tilfaeldig receipt fra samme run"
        )
    ev_payload = json.dumps(
        {
            "call_id": ev_call_id,
            "receipt_id": ev_receipt_id,
            "verified_by": ev_verified_by,
            "konklusion": ev_konklusion,
            **({"detalje": ev_detalje[:200]} if ev_detalje else {}),
        },
        sort_keys=True,
        ensure_ascii=False,
    )[:500]
    with _conn() as conn:
        _ensure(conn)
        _ensure_transitions(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            _afslutter = ev_konklusion in _AFSLUTTENDE_RECONCILIATION
            _forrige_row = conn.execute(
                "SELECT round_key, outcome_state FROM execution_budget_calls "
                "WHERE run_id = ? AND operation_key = ? AND call_id = ?",
                (str(run_id), op, ev_call_id),
            ).fetchone()
            _rk = str(_forrige_row[0] or "") if _forrige_row is not None else ""
            _fra = str(_forrige_row[1] or "") if _forrige_row is not None else ""
            cur = conn.execute(
                "UPDATE execution_budget_calls "
                "SET reconciled = 1, outcome_state = ?, receipt = ?, "
                "    settled = CASE WHEN ? = 1 THEN 1 ELSE settled END "
                "WHERE run_id = ? AND operation_key = ? AND call_id = ? "
                "  AND reconciled = 0 "
                "  AND ((dispatched = 1 AND settled = 0) "
                "       OR outcome_state IN ('unknown_outcome', 'partial', 'requested'))",
                (ev_konklusion, ev_payload, 1 if _afslutter else 0,
                 str(run_id), op, ev_call_id),
            )
            antal = int(cur.rowcount or 0)
            if antal == 1:
                # Append-only: overgangen skrives som en NY raekke. Kaldets
                # `outcome_state`/`receipt` er den AKTUELLE tilstand; historikken
                # lever i transitions-tabellen, ikke i en overskrivning.
                conn.execute(
                    "INSERT INTO execution_budget_transitions "
                    "(run_id, round_key, call_id, operation_key, fra_tilstand, "
                    " til_tilstand, receipt, verified_by, detalje) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (str(run_id), _rk, ev_call_id, op, _fra, ev_konklusion,
                     ev_receipt_id, ev_verified_by, ev_detalje[:200]),
                )
                if _afslutter and _rk:
                    _opdater_settled_taellere(conn, str(run_id), _rk)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    if antal == 1:
        # Distribution, ikke bevis: eventet fortaeller Centralen og lineage at
        # en verificeret overgang fandt sted. Selve beviset er transitions-
        # raekken og ledgerens tilstand — ikke eventet (Bjoern, 8/12-2026).
        try:
            from core.eventbus.bus import event_bus

            event_bus.publish("execution.reconciled", {
                "run_id": str(run_id),
                "operation_key": op,
                "call_id": ev_call_id,
                "receipt_id": ev_receipt_id,
                "verified_by": ev_verified_by,
                "fra_tilstand": _fra,
                "til_tilstand": ev_konklusion,
                "settled": bool(_afslutter),
                "replay_blokeret": ev_konklusion in _REPLAY_BLOKERET,
            })
        except Exception:  # self-safe: distribution maa ikke vaelte afregningen
            logger.warning("kunne ikke udgive execution.reconciled", exc_info=True)
    return antal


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


def run_tilstand(run_id: str) -> dict[str, int | float | bool | str]:
    """Run-niveauets samlede tællere og lofter på tværs af alle runder."""
    with _conn() as conn:
        _ensure(conn)
        row = conn.execute(
            "SELECT reserved, dispatched, settled, haard_loft, adaptiv_loft, "
            "       shared_loft, max_seconds, aabnet_at, parent_run_id, shared_budget_id "
            "FROM execution_budget_runs WHERE run_id = ?",
            (str(run_id),),
        ).fetchone()
    if row is None:
        return {
            "findes": False, "reserved": 0, "dispatched": 0, "settled": 0,
            "uafgjorte": 0, "haard_loft": 0, "adaptiv_loft": 0, "shared_loft": 0,
            "max_seconds": 0.0, "aabnet_at": "", "parent_run_id": "",
            "shared_budget_id": "",
        }
    keys = (
        "reserved", "dispatched", "settled", "haard_loft", "adaptiv_loft",
        "shared_loft", "max_seconds", "aabnet_at", "parent_run_id", "shared_budget_id",
    )
    out: dict[str, int | float | bool | str] = dict(zip(keys, row))
    out["findes"] = True
    out["uafgjorte"] = max(0, int(out["dispatched"]) - int(out["settled"]))
    return out


def resterende(run_id: str, round_key: str) -> int:
    """Hvor mange kald der stadig må reserveres — strammeste af per-round, per-run og ancestor/shared.

    ``-1`` = ubegrænset på alle niveauer.
    """
    st = tilstand(run_id, round_key)
    if not st.get("findes"):
        return -1
    g = haarde_graenser()
    if g.utilgaengelig:
        return 0
    kandidater: list[int] = []

    # 1. Per-round loft (round_loft / adaptiv_loft / haard_loft på runden).
    with _conn() as conn:
        _ensure(conn)
        r_extra = conn.execute(
            "SELECT round_loft FROM execution_budget_ledger "
            "WHERE run_id = ? AND round_key = ?",
            (str(run_id), str(round_key)),
        ).fetchone()
        round_loft = int(r_extra[0] or 0) if r_extra is not None else 0
        round_lofter = [
            int(x) for x in (
                st.get("haard_loft"), st.get("adaptiv_loft"),
                round_loft, g.max_dispatched_per_round,
            ) if int(x or 0) > 0
        ]
        if round_lofter:
            kandidater.append(max(0, min(round_lofter) - int(st.get("reserved") or 0)))

        # 2. Per-run loft på tværs af alle runder.
        run_row = conn.execute(
            "SELECT reserved, haard_loft, adaptiv_loft FROM execution_budget_runs "
            "WHERE run_id = ?",
            (str(run_id),),
        ).fetchone()
        if run_row is not None:
            run_lofter = [
                int(x) for x in (run_row[1], run_row[2], g.max_dispatched)
                if int(x or 0) > 0
            ]
            if run_lofter:
                kandidater.append(max(0, min(run_lofter) - int(run_row[0] or 0)))

        # 3. Ancestor/shared lofter.
        for anc_id in _ancestor_keys(conn, str(run_id)):
            anc_r = conn.execute(
                "SELECT reserved, haard_loft, adaptiv_loft, shared_loft "
                "FROM execution_budget_runs WHERE run_id = ?",
                (anc_id,),
            ).fetchone()
            if anc_r is None:
                continue
            anc_lofter = [
                int(x) for x in (anc_r[1], anc_r[2], anc_r[3], g.max_shared_dispatched)
                if int(x or 0) > 0
            ]
            if anc_lofter:
                kandidater.append(max(0, min(anc_lofter) - int(anc_r[0] or 0)))

    if not kandidater:
        return -1
    return min(kandidater)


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
    "DURABLE_UDFALDSTILSTANDE",
    "Graenser",
    "ReconciliationEvidens",
    "RundeFindes",
    "effektklasse",
    "er_laesende",
    "byg_operationsnoegle",
    "haarde_graenser",
    "autonom_justering",
    "aabn_runde",
    "genaabn_runde",
    "reserver",
    "afregn",
    "noter_ukendt_udfald",
    "operation_tilstand",
    "afklar_operation",
    "tilstand",
    "run_tilstand",
    "resterende",
    "noter_admitted",
    "noter_dispatch",
]
