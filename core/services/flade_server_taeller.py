"""Server-side tæller for degraderede ``jarvis-ui``-flader.

## Hvorfor den findes (målt 2/12-2026)

Klientloggen (`apps/api/jarvis_api/routes/flade_log.py`) var det ENESTE sted en
brudt flade blev registreret: browseren skrev `parse-null` når
`parseNativeRichSpec` gav null. Da flade-værnet blev lagt på den fælles udgang
(`visible_runs_outcomes._persist_session_assistant_message`), degraderes en
uparsebar blok SERVER-SIDE, før den når klienten.

Konsekvensen er ikke teoretisk: klienten ser aldrig en fejlende fence, så
`parse-null` falder mod nul uden at færre blokke fejler — instrumentet bliver
blindt præcis dér hvor værnet virker. Tælleren her er den anden side af samme
måling: hvad serveren selv så og fjernede.

## Hvorfor ikke en incident

`jarvis_ui_guard._registrér` skriver allerede en incident, men med `dedup=True`,
så gentagelser kollapser til ÉN åben række med `(gentaget ×N)` i beskeden — en
streng, ikke en tælling pr. dag eller pr. run. Tælleren her er append-only og
kan aggregeres med `taelling()`.

## Format

JSONL i `state/flade_server_log.jsonl` — samme form som klientloggen
(`flade_log.jsonl`). Loftet er pr. dag, ikke pr. request, og rotation sker kun
når filens sidste linje er fra en tidligere dag, så dagens tælling aldrig deles
over to filer.

Formatet er registreret i `docs/persistens/register.json`. Nye poster
indeholder faste kategorier, ikke fejldetaljer, blokindhold eller run-id.
Ældre filer kan fortsat indeholde disse data.

"""
from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from core.identity.samtale_scope import aktuel_samtale_workspace
from core.runtime.config import STATE_DIR
from core.services.flade_log_reader import log_lines

logger = logging.getLogger(__name__)

_LOG_PATH: Path = STATE_DIR / "flade_server_log.jsonl"

#: Lukket vokabular. `ack_afvist`/`ack_ukendt` er render-kvitteringer serveren afviste eller ikke
#: kunne placere (række 78/81). De er fejltællinger: manglende/afvist kvittering er aldrig succes.
_UDFALD = frozenset({"degraderet", "repareret", "ack_afvist", "ack_ukendt"})

#: Samme loft som klientloggen. En observabilitets-fil der vokser uden grænse
#: bliver selv et problem, og 2000 linjer pr. dag er rigeligt til at se en andel.
_MAKS_PR_DAG = 2000

#: Roteres væk når filen er større end dette OG dens sidste linje er fra i går.
_MAKS_FIL_BYTES = 8 * 1024 * 1024

#: Dagens tælling holdes i hukommelsen, så loftet ikke kræver et fil-læs pr. kald.
_dag_cache: tuple[str, int] | None = None


def _i_dag() -> str:
    return datetime.now(UTC).date().isoformat()


def _tael_i_dag() -> int:
    """Tæl dagens linjer bagfra — filen er kronologisk, så de ligger i halen."""
    global _dag_cache
    d = _i_dag()
    if _dag_cache is not None and _dag_cache[0] == d:
        return _dag_cache[1]
    antal = 0
    try:
        if _LOG_PATH.exists():
            d_b = d.encode()
            with _LOG_PATH.open("rb") as fh:
                fh.seek(0, 2)
                pos = fh.tell()
                rest = b""
                faerdig = False
                while pos > 0 and not faerdig and antal < _MAKS_PR_DAG:
                    laes = min(64 * 1024, pos)
                    pos -= laes
                    fh.seek(pos)
                    dele = (fh.read(laes) + rest).split(b"\n")
                    rest = dele.pop(0) if pos > 0 else b""
                    for linje in reversed(dele):
                        if not linje.strip():
                            continue
                        if d_b in linje[:40]:
                            antal += 1
                        else:
                            faerdig = True
                            break
    except Exception:
        # fail-open: et loft der ikke kan måles må ikke blokere en log-linje
        return antal
    _dag_cache = (d, antal)
    return antal


def _rotér_hvis_stor() -> None:
    """Rotér en fyldt fil væk — kun hvis dens sidste linje er fra i går."""
    global _dag_cache
    try:
        if not _LOG_PATH.exists() or _LOG_PATH.stat().st_size <= _MAKS_FIL_BYTES:
            return
        d_b = _i_dag().encode()
        with _LOG_PATH.open("rb") as fh:
            fh.seek(max(0, _LOG_PATH.stat().st_size - 4096))
            sidste = fh.read().rstrip().split(b"\n")[-1]
        if d_b in sidste[:40]:
            return
        _LOG_PATH.replace(_LOG_PATH.with_suffix(".jsonl.1"))
        _dag_cache = None
    except Exception:
        logger.debug("flade-tæller: kunne ikke rotere")


def noter(udfald: str, *, fejl: str = "", run_id: str = "", blok: str = "") -> None:
    """Gem kun kategorier; indhold, fejltekst og id kan indeholde private data.

    Fail-open: en tæller der fejler må ikke røre svaret.
    """
    global _dag_cache
    try:
        if _tael_i_dag() >= _MAKS_PR_DAG:
            return
        _rotér_hvis_stor()
        post: dict[str, Any] = {
            "tid": datetime.now(UTC).isoformat(),
            "udfald": udfald if udfald in _UDFALD else "ukendt",
            "fejl": (udfald if udfald in _UDFALD else "ukendt") if fejl else "",
        }
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(post, ensure_ascii=False) + "\n")
        d = _i_dag()
        if _dag_cache is not None and _dag_cache[0] == d:
            _dag_cache = (d, _dag_cache[1] + 1)
    except Exception:
        logger.debug("flade-tæller: kunne ikke skrive")


def noter_fra_guard(
    *, foer: str, efter: str, aendringer: list[str], run_id: str = "",
) -> None:
    """Omsæt guardens ændringsliste til tællerlinjer.

    Kaldet sker inde i `jarvis_ui_guard._normalisér_indre`, altså på det punkt
    hvor guarden ved præcis hvad den fjernede eller reparerede. Antallet af
    degraderinger måles som forskellen i markøren `_DEGRADERET` mellem før og
    efter — en blok der allerede var degraderet på en tidligere gren tælles
    derfor ikke to gange.
    """
    try:
        from core.services.jarvis_ui_guard import _DEGRADERET
        degraderet = efter.count(_DEGRADERET) - foer.count(_DEGRADERET)
    except Exception:
        degraderet = 0

    if degraderet > 0:
        relevante = [
            a for a in aendringer
            if not a.startswith("form normaliseret")
            and not a.startswith("delvist tab")
            and not a.startswith("json repareret")
        ]
        for _ in range(degraderet):
            noter(
                "degraderet",
                fejl="; ".join(relevante)[:300] or "blok fjernet",
                run_id=run_id,
            )
    for a in aendringer:
        if a.startswith("json repareret"):
            noter("repareret", fejl=a[:300], run_id=run_id)


def taelling(dage: int = 7) -> dict[str, Any]:
    """Aggregér de seneste ``dage`` dage: pr. dag og pr. udfald, plus top-fejl."""
    dage = max(1, int(dage or 7))
    slutdag = datetime.now(UTC).date()
    startdag = slutdag - timedelta(days=dage - 1)
    pr_dag: dict[str, dict[str, int]] = {}
    fejl: dict[str, int] = {}
    i_alt = 0
    read_errors: list[bool] = []
    absent: list[bool] = []
    for linje in log_lines(_LOG_PATH, on_error=lambda: read_errors.append(True),
                           on_absent=lambda: absent.append(True)):
        try:
            post = json.loads(linje)
        except (ValueError, TypeError):
            read_errors.append(True)
            continue
        if not isinstance(post, dict):
            read_errors.append(True)
            continue
        dag = str(post.get("tid", ""))[:10]
        try:
            dato = date.fromisoformat(dag)
        except ValueError:
            read_errors.append(True)
            continue
        if not startdag <= dato <= slutdag:
            continue
        i_alt += 1
        raadt_udfald = post.get("udfald")
        udfald = raadt_udfald if raadt_udfald in _UDFALD else "ukendt"
        pr_dag.setdefault(dag, {})
        pr_dag[dag][udfald] = pr_dag[dag].get(udfald, 0) + 1
        if post.get("fejl"):
            fejl[udfald] = fejl.get(udfald, 0) + 1

    valgte = sorted(pr_dag)
    # Reaching the writer's daily limit means later observations may have
    # been discarded; an apparently complete count would be misleading.
    if any(sum(counts.values()) >= _MAKS_PR_DAG for counts in pr_dag.values()):
        read_errors.append(True)
    return {
        "dage": dage,
        # Writes are intentionally fail-open and leave no durable loss marker;
        # a readable log therefore cannot prove that every event was recorded.
        "status": "unavailable" if absent and not read_errors else "partial",
        "coverage": "best_effort",
        "i_alt": i_alt,
        "pr_dag": {d: pr_dag[d] for d in valgte},
        "fejl": dict(sorted(fejl.items(), key=lambda kv: -kv[1])[:20]),
        # Afvist/ukendt kvittering tælles for sig; de indgår i `i_alt` men aldrig som forbedring.
        "ack": {k: sum(c.get(k, 0) for c in pr_dag.values()) for k in ("ack_afvist", "ack_ukendt")},
    }


def daekning(dage: int = 7) -> dict[str, Any]:
    """Andelen af Jarvis' svar der bærer en ``jarvis-ui``-flade.

    ## To tal der blev forvekslet (målt 3/12-2026)

    ``taelling()`` ovenfor og klientloggen måler **render-succes**: blandt de
    gange en flade BLEV forsøgt renderet, hvor ofte gav det en native flade.
    Målt 2/12: 77,1 %. Det tal stod i MEMORY som «flade-andelen» — men det er
    ikke dækning. Denne funktion måler **dækning**: hvor stor en andel af alle
    assistent-svar der overhovedet bærer en flade. Målt 3/12 over 15 dage:
    202 af 1.836 læsbare svar (11,0 %), med 30,6 % den 2/12 som det højeste.

    Forskellen er ikke akademisk: «77 %» læses som «77 % af hans svar har en
    flade», hvilket er ~7x for højt. Nævneren er render-forsøg, ikke svar.

    ## Hvorfor ``content_json`` og ikke ``content``

    Målt 3/12: 91 af 115 flader (79 %) findes KUN i ``content_json``. En
    måling på ``content`` alene gav 2,6 % hvor den sande dækning var 10,4 % —
    en underdrivelse med faktor 4. ``content_json`` er den autoritative kolonne.

    ## Krypterede rækker

    Medlems-workspaces er krypterede (113 af 1.949 rækker målt 3/12). Deres
    tekst kan ikke læses, så de ville tælle som «uden flade» og trække tallet
    ned. De udelades fra nævneren — 11,0 % mod 10,4 % uden filter.

    Self-safe: returnerer ``{"fejl": …}`` ved DB-fejl, rejser aldrig.
    """
    dage = max(1, int(dage or 7))
    ws = aktuel_samtale_workspace()
    if not ws:
        return {
            "dage": dage, "svar": 0, "med_flade": 0, "andel": 0.0,
            "pr_dag": {}, "status": "unavailable",
        }
    try:
        from core.runtime.db_core import connect

        with connect() as conn:
            conn.execute("BEGIN")  # Keep numerator and excluded rows in one snapshot.
            rows = conn.execute(
                "SELECT substr(created_at,1,10) AS dag, "
                "       coalesce(content_json,'') AS cj, "
                "       coalesce(content,'') AS c "
                "FROM chat_messages "
                "WHERE role='assistant' AND coalesce(encrypted,0)=0 "
                "  AND workspace_name = ? "
                "  AND substr(created_at,1,10) BETWEEN date('now', ?) AND date('now')",
                (ws, f"-{dage - 1} days"),
            ).fetchall()
            skipped = conn.execute(
                "SELECT count(*) FROM chat_messages WHERE role='assistant' "
                "AND coalesce(encrypted,0)!=0 AND workspace_name=? "
                "AND substr(created_at,1,10) BETWEEN date('now', ?) AND date('now')",
                (ws, f"-{dage - 1} days"),
            ).fetchone()[0]
    except Exception:  # noqa: BLE001 — en måling må ikke kunne vælte en kalder
        logger.debug("flade-tæller: kunne ikke måle dækning")
        return {
            "dage": dage, "svar": 0, "med_flade": 0, "andel": 0.0,
            "pr_dag": {}, "fejl": "Målingen er ikke tilgængelig", "status": "unavailable",
        }

    pr_dag: dict[str, dict[str, Any]] = {}
    svar = 0
    med = 0
    for r in rows:
        dag = str(r["dag"] or "ukendt")
        har = ("jarvis-ui" in str(r["cj"])) or ("```jarvis-ui" in str(r["c"]))
        p = pr_dag.setdefault(dag, {"svar": 0, "med_flade": 0})
        p["svar"] += 1
        svar += 1
        if har:
            p["med_flade"] += 1
            med += 1
    for p in pr_dag.values():
        p["andel"] = round(100.0 * p["med_flade"] / p["svar"], 1) if p["svar"] else 0.0
    return {
        "dage": dage,
        "svar": svar,
        "med_flade": med,
        "andel": round(100.0 * med / svar, 1) if svar else 0.0,
        "pr_dag": {d: pr_dag[d] for d in sorted(pr_dag)},
        "status": "partial" if skipped else "ok",
    }
