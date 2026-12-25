"""Adoption og ekspressivitet for ``jarvis-ui``-flader (B-skiven, 4/12-2026).

``flade_server_taeller`` måler FEJL (degraderede flader). Her måles de to
spørgsmål den ikke kan svare på:

* **Adoption** — bruger Jarvis en flade når emnet kvalificerer?
  ``noter_valg`` kaldes fra ``vaelg_flade`` (hvad kvalificerede, og blev en
  flade bygget) og ``noter_widget`` fra ``vis_widget``.
* **Ekspressivitet** — hvilke bladtyper og felter bliver faktisk brugt?
  ``noter_svar`` kaldes fra den fælles udgang
  (``visible_runs_outcomes._persist_session_assistant_message``) for HVERT
  assistent-svar, med eller uden flade — så nævneren er alle svar.

Format og drift som ``flade_server_taeller``: append-only JSONL i
``state/flade_adoption_log.jsonl``, loft pr. dag, rotation når filen er stor og
sidste linje er fra i går. Alle noter-funktioner er fail-open.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from core.runtime.config import STATE_DIR
from core.services.flade_log_reader import log_lines

logger = logging.getLogger(__name__)

_LOG_PATH: Path = STATE_DIR / "flade_adoption_log.jsonl"
_MAKS_PR_DAG = 5000
_MAKS_FIL_BYTES = 8 * 1024 * 1024
_dag_cache: tuple[str, int] | None = None

_FENCE = re.compile(r"```jarvis-ui[ \t]*(.*?)```", re.S)
# Kun kendte, runtime-udstedte run-id-formater (visible-<uuid4> / autonomous-<uuid4>)
# må skrives i telemetriloggen — aldrig fri/ukontrolleret tekst (privacy-kontrakt).
_GYLDIGT_RUN_ID = re.compile(r"^(?:visible|autonomous)-[0-9a-f]{32}$")

# Kun faste skemanavne må bruges som måledimensioner. Selv et JSON-feltnavn
# kan være model- eller brugerindhold; whitelist gælder også gamle logposter.
_KENDTE_TYPER = frozenset({
    "callout", "stats", "timeline", "comparison", "choices", "tool", "control",
    "scene", "box", "tabs", "keyvalue", "progress", "quote", "code", "table",
    "chart", "form", "tree", "diff", "leverance-status", "fil-diff",
    "maaling-over-tid", "beslutningsvalg", "location", "html", "_uparsebar",
    "gauge", "heatmap", "board",
    "checklist", "searchtable", "calendar", "network", "map",
    "sparkline", "statdelta", "emptystate", "citation", "followup", "agenda", "mapview",
    "image", "lottie", "youtube", "carousel", "icon", "badge", "list", "flashcard", "tooltip", "popover",
})
_KENDTE_FELTER = frozenset({
    "title", "body", "tone", "children", "items", "label", "value", "description", "text",
    "columns", "rows", "series", "data", "options", "fields", "content",
    "status", "variant", "icon", "actions", "tool", "arguments", "tabs",
    "src", "alt", "caption", "name", "front", "back", "ordered", "detail",
})


def _sikre_flader(flader: Any) -> dict[str, list[str]]:
    if not isinstance(flader, dict):
        return {}
    return {
        typ: [felt for felt in felter if isinstance(felt, str) and felt in _KENDTE_FELTER]
        for typ, felter in flader.items()
        if isinstance(typ, str) and typ in _KENDTE_TYPER and isinstance(felter, list)
    }


def _i_dag() -> str:
    return datetime.now(UTC).date().isoformat()


def _tael_i_dag() -> int:
    """Tæl dagens linjer. Filen er kronologisk; dagens linjer ligger i halen."""
    global _dag_cache
    d = _i_dag()
    if _dag_cache is not None and _dag_cache[0] == d:
        return _dag_cache[1]
    antal = 0
    try:
        if _LOG_PATH.exists():
            d_b = d.encode()
            with _LOG_PATH.open("rb") as fh:
                for linje in reversed(fh.read().splitlines()):
                    if not linje.strip():
                        continue
                    if d_b in linje[:40]:
                        antal += 1
                    else:
                        break
    except OSError:
        # fail-open: et loft der ikke kan måles må ikke blokere en log-linje
        return antal
    _dag_cache = (d, antal)
    return antal


def _rotér_hvis_stor() -> None:
    global _dag_cache
    try:
        if not _LOG_PATH.exists() or _LOG_PATH.stat().st_size <= _MAKS_FIL_BYTES:
            return
        with _LOG_PATH.open("rb") as fh:
            fh.seek(max(0, _LOG_PATH.stat().st_size - 4096))
            sidste = fh.read().rstrip().split(b"\n")[-1]
        if _i_dag().encode() in sidste[:40]:
            return
        _LOG_PATH.replace(_LOG_PATH.with_suffix(".jsonl.1"))
        _dag_cache = None
    except OSError:
        logger.debug("flade-adoption: kunne ikke rotere")


def _skriv(post: dict[str, Any]) -> None:
    global _dag_cache
    try:
        if _tael_i_dag() >= _MAKS_PR_DAG:
            return
        _rotér_hvis_stor()
        post = {"tid": datetime.now(UTC).isoformat(), **post}
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(post, ensure_ascii=False) + "\n")
        d = _i_dag()
        if _dag_cache is not None and _dag_cache[0] == d:
            _dag_cache = (d, _dag_cache[1] + 1)
    except (OSError, TypeError, ValueError):
        logger.debug("flade-adoption: kunne ikke skrive")


def _gennemgaa(node: Any, ud: dict[str, list[str]], dybde: int = 0) -> None:
    """Saml type -> felter for en blok og alle dens børn (rekursivt, maks 6)."""
    if dybde > 6:
        return
    if isinstance(node, list):
        for n in node:
            _gennemgaa(n, ud, dybde + 1)
        return
    if not isinstance(node, dict):
        return
    typ = node.get("type")
    if isinstance(typ, str) and typ:
        felter = ud.setdefault(typ, [])
        for k in node:
            if k != "type" and k not in felter:
                felter.append(k)
    for v in node.values():
        if isinstance(v, (list, dict)):
            _gennemgaa(v, ud, dybde + 1)


def udtraek_flader(tekst: str) -> dict[str, list[str]]:
    """Bladtype -> felter brugt, for alle parsebare ``jarvis-ui``-blokke."""
    ud: dict[str, list[str]] = {}
    for m in _FENCE.finditer(str(tekst or "")):
        try:
            _gennemgaa(json.loads(m.group(1).strip()), ud)
        except ValueError:
            ud.setdefault("_uparsebar", [])
    return ud


def noter_svar(tekst: str, *, run_id: str = "") -> None:
    """Ét assistent-svar ved udgangen: bar det en flade, og hvilke typer/felter."""
    try:
        flader = udtraek_flader(tekst)
        sikre_flader = _sikre_flader(flader)
        post: dict[str, Any] = {
            "haendelse": "svar",
            "har_flade": "```jarvis-ui" in str(tekst or ""),
            "flader": sikre_flader,
            "uklassificeret": sikre_flader != flader,
        }
        rid = str(run_id or "").strip()
        if _GYLDIGT_RUN_ID.fullmatch(rid):
            post["run_id"] = rid
        _skriv(post)
    except (TypeError, ValueError):
        logger.debug("flade-adoption: noter_svar fejlede")


def noter_valg(*, opgave: str, valg: str, bygget: bool, flade: str | None = None, uafklaret: bool = False) -> None:
    """``vaelg_flade`` afgjorde noget. ``kvalificerer`` = valget var en flade; ``uafklaret`` = opgaven kunne ikke læses (hverken flade eller prosa)."""
    post = {
        "haendelse": "valg",
        "kvalificerer": bool(flade),
        "bygget": bool(bygget),
    }
    if uafklaret:
        post["uafklaret"] = True
    _skriv(post)


def noter_widget(*, titel: str = "") -> None:
    _skriv({"haendelse": "widget"})


def maal(dage: int = 7, kendte_typer: frozenset[str] | None = None) -> dict[str, Any]:
    """Aggregér adoption og ekspressivitet over de seneste ``dage`` dage."""
    dage = max(1, int(dage or 7))
    svar = med = widgets = valg_i_alt = kval = bygget = neg = neg_bygget = 0
    typer: dict[str, int] = {}
    felter: dict[str, dict[str, int]] = {}
    uparsebare = 0
    pr_dag: dict[str, dict[str, int]] = {}
    poster_pr_dag: dict[str, int] = {}
    poster: list[dict[str, Any]] = []
    read_errors: list[bool] = []
    absent: list[bool] = []
    for linje in log_lines(_LOG_PATH, on_error=lambda: read_errors.append(True),
                           on_absent=lambda: absent.append(True)):
        try:
            poster.append(json.loads(linje))
        except ValueError:  # én korrupt linje må ikke dræbe optællingen
            read_errors.append(True)
            continue
    slutdag = datetime.now(UTC).date()
    startdag = slutdag - timedelta(days=dage - 1)
    for p in poster:
        if not isinstance(p, dict):
            read_errors.append(True)
            continue
        dag = str(p.get("tid", ""))[:10]
        try:
            dato = date.fromisoformat(dag)
        except ValueError:
            read_errors.append(True)
            continue
        if not startdag <= dato <= slutdag:
            continue
        poster_pr_dag[dag] = poster_pr_dag.get(dag, 0) + 1
        h = p.get("haendelse")
        d = pr_dag.setdefault(dag, {"svar": 0, "med_flade": 0})
        if h == "svar":
            svar += 1
            d["svar"] += 1
            if p.get("har_flade"):
                med += 1
                d["med_flade"] += 1
            ra_flader = p.get("flader") or {}
            sikre_flader = _sikre_flader(ra_flader)
            if p.get("uklassificeret") or sikre_flader != ra_flader:
                read_errors.append(True)
            for t, fl in sikre_flader.items():
                if t == "_uparsebar":
                    uparsebare += 1
                    continue
                typer[t] = typer.get(t, 0) + 1
                for f in fl:
                    felter.setdefault(t, {})[f] = felter.get(t, {}).get(f, 0) + 1
        elif h == "valg":
            valg_i_alt += 1
            if p.get("kvalificerer"):
                kval += 1
                if p.get("bygget"):
                    bygget += 1
            else:
                # Live negativ kontrol: valget afgjorde «ingen flade».
                neg += 1
                if p.get("bygget"):
                    neg_bygget += 1  # unødvendigt visuelt trods negativt valg
        elif h == "widget":
            widgets += 1
    if any(count >= _MAKS_PR_DAG for count in poster_pr_dag.values()):
        read_errors.append(True)
    ud: dict[str, Any] = {
        "dage": dage,
        # Fail-open writers and bounded rotation cannot establish completeness.
        "status": "unavailable" if absent and not read_errors else "partial",
        "coverage": "best_effort",
        "svar": svar,
        "med_flade": med,
        "daekning_pct": round(100.0 * med / svar, 1) if svar else 0.0,
        "valg_i_alt": valg_i_alt,
        "valg_kvalificerende": kval,
        "valg_bygget": bygget,
        "adoption_pct": round(100.0 * bygget / kval, 1) if kval else 0.0,
        "valg_negative": neg,
        "valg_negative_med_flade": neg_bygget,
        "unoedvendige_visuelle_pct": round(100.0 * neg_bygget / neg, 1) if neg else 0.0,
        "widgets": widgets,
        "uparsebare_blokke": uparsebare,
        "typer": dict(sorted(typer.items(), key=lambda kv: -kv[1])),
        "felter": {t: dict(sorted(f.items(), key=lambda kv: -kv[1])) for t, f in felter.items()},
        "pr_dag": pr_dag,
    }
    if kendte_typer is not None:
        ud["aldrig_brugt"] = sorted((kendte_typer & _KENDTE_TYPER) - set(typer))
    return ud
