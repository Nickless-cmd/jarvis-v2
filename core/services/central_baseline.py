"""P0.5 — Centralen-baseline: read-only måling før awareness ændres.

Spec: `docs/specs/2026-12-23-intelligent-ui-v2-kortlaegning.md` (P0.5, §265).
Baseline skal findes FØR awareness ændres, så effekten kan måles isoleret.

Genbrug, ikke ny motor: `flade_projektion` (tæller/dækning/adoption),
`visible_runs` (tid til terminal, verificeret leverance), `svar_tempo_maalinger`
(TTFT), `execution_budget_calls` (runder pr. run), `chat_messages.content_json`
(synteser pr. tur) og `flade_revisioner.json` (revisioner).

Tre målepunkter findes IKKE i persisterede data endnu og meldes eksplicit som
ikke-målbare — en manglende måling må aldrig ligne et nul:
* `tid_til_foerste_syntese` — intet tidsstempel pr. tekstblok; `created_at` er
  persisteringstiden og TTFT er første token, ikke første syntese.
* `revisionsdrift` — op-vokabularet (append/update/replace/remove/finalize) er P3.
* `reconnect_konvergens` — ingen klient-reconnect-telemetri.

Self-safe og read-only: hvert målepunkt fejler for sig, og `baseline()` skriver
ikke til nogen kilde. `gem_snapshot()` er den eneste skrivende funktion, og den
skriver kun ét sample pr. nøgletal til `central_timeseries`.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_DAYS = 1
MAX_DAYS = 90


def _dage(dage: int | None) -> int:
    try:
        n = int(dage if dage is not None else DEFAULT_DAYS)
    except (TypeError, ValueError):
        n = DEFAULT_DAYS
    return max(1, min(MAX_DAYS, n))


def _vindue(dage: int) -> str:
    return (datetime.now(UTC) - timedelta(days=dage)).isoformat()


def _conn():
    """Læse-forbindelse med busy_timeout — uvicorn holder DB'en åben."""
    from core.runtime.db import connect

    conn = connect()
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _median(tal: list[float]) -> float | None:
    if not tal:
        return None
    s = sorted(tal)
    mid = len(s) // 2
    if len(s) % 2:
        return round(float(s[mid]), 1)
    return round((float(s[mid - 1]) + float(s[mid])) / 2.0, 1)


def _percentil(tal: list[float], p: float) -> float | None:
    if not tal:
        return None
    s = sorted(tal)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(float(s[idx]), 1)


def _synteser_pr_tur(conn, start: str) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT content_json FROM chat_messages "
        "WHERE role = 'assistant' AND content_json IS NOT NULL AND created_at >= ?",
        (start,),
    ).fetchall()
    antal: list[int] = []
    uparsebare = 0
    for (raa,) in rows:
        try:
            blokke = json.loads(raa)
        except (TypeError, ValueError):
            uparsebare += 1
            continue
        if not isinstance(blokke, list):
            uparsebare += 1
            continue
        antal.append(
            sum(
                1
                for b in blokke
                if isinstance(b, dict)
                and b.get("type") == "text"
                and b.get("phase") == "commentary"
            )
        )
    if not antal:
        return {
            "measurable": False,
            "reason": "ingen assistant-raekker med content_json i vinduet",
            "ture": 0,
        }
    return {
        "measurable": True,
        "ture": len(antal),
        "median": _median([float(x) for x in antal]),
        "gennemsnit": round(sum(antal) / len(antal), 2),
        "max": max(antal),
        "synteser_i_alt": sum(antal),
        "uparsebare": uparsebare,
    }


def _runder_pr_run(conn, start: str) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT c.run_id, COUNT(DISTINCT c.round_key) AS runder "
        "FROM execution_budget_calls c "
        "JOIN visible_runs v ON v.run_id = c.run_id "
        "WHERE v.started_at >= ? "
        "GROUP BY c.run_id",
        (start,),
    ).fetchall()
    if not rows:
        return {"measurable": False, "reason": "ingen runs med ledger-runder i vinduet", "runs": 0}
    runder = [float(r[1] or 0) for r in rows]
    return {
        "measurable": True,
        "runs": len(runder),
        "median": _median(runder),
        "gennemsnit": round(sum(runder) / len(runder), 2),
        "max": int(max(runder)),
    }


def _til_dt(tekst: str) -> datetime:
    return datetime.fromisoformat(str(tekst).replace("Z", "+00:00"))


def _tid_til_terminal(conn, start: str) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT started_at, finished_at FROM visible_runs "
        "WHERE status != 'running' AND started_at IS NOT NULL AND started_at != '' "
        "  AND finished_at IS NOT NULL AND finished_at != '' "
        "  AND started_at >= ?",
        (start,),
    ).fetchall()
    varigheder: list[float] = []
    for started, finished in rows:
        try:
            ms = (_til_dt(finished) - _til_dt(started)).total_seconds() * 1000.0
        except ValueError:  # ugyldigt tidsstempel i en gammel raekke — hoppes over
            continue
        if ms >= 0:
            varigheder.append(ms)
    if not varigheder:
        return {"measurable": False, "reason": "ingen afsluttede runs i vinduet", "runs": 0}
    return {
        "measurable": True,
        "runs": len(varigheder),
        "median_ms": _median(varigheder),
        "p90_ms": _percentil(varigheder, 90),
    }


def _ttft(conn, start: str) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT ttft_ms FROM svar_tempo_maalinger "
        "WHERE created_at >= ? AND ttft_ms IS NOT NULL",
        (start,),
    ).fetchall()
    tal = [float(r[0]) for r in rows]
    if not tal:
        return {"measurable": False, "reason": "ingen TTFT-maalinger i vinduet", "maalinger": 0}
    return {
        "measurable": True,
        "maalinger": len(tal),
        "median_ms": _median(tal),
        "p90_ms": _percentil(tal, 90),
    }


def _verificeret_leverance(conn, start: str) -> dict[str, Any]:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(visible_runs)").fetchall()}
    if "verified_delivery" not in cols or "verification_basis" not in cols:
        return {
            "measurable": False,
            "reason": "verified_delivery/verification_basis findes ikke i skemaet",
        }
    row = conn.execute(
        "SELECT COUNT(*), SUM(CASE WHEN verified_delivery = 1 THEN 1 ELSE 0 END) "
        "FROM visible_runs WHERE started_at >= ? AND verification_basis IS NOT NULL",
        (start,),
    ).fetchone()
    total = int(row[0] or 0)
    verified = int(row[1] or 0)
    if not total:
        return {"measurable": False, "reason": "ingen runs med verification_basis i vinduet", "runs": 0}
    return {
        "measurable": True,
        "runs_med_basis": total,
        "verificerede": verified,
        "andel_pct": round(100.0 * verified / total, 1),
    }


def _revisioner(start: str) -> dict[str, Any]:
    from core.runtime.state_store import load_json_private_strict

    raa = load_json_private_strict("flade_revisioner", {})
    if not isinstance(raa, dict):
        return {"measurable": False, "reason": "flade_revisioner.json er ikke et objekt"}
    flader = 0
    i_alt = 0
    i_vindue = 0
    for post in raa.values():
        if not isinstance(post, dict):
            continue
        revs = post.get("revisioner")
        if not isinstance(revs, list):
            continue
        flader += 1
        i_alt += len(revs)
        for r in revs:
            if isinstance(r, dict) and str(r.get("created_at") or "") >= start:
                i_vindue += 1
    if not flader:
        return {"measurable": False, "reason": "ingen flader med revisioner", "flader": 0}
    return {
        "measurable": True,
        "flader": flader,
        "revisioner_i_alt": i_alt,
        "revisioner_i_vindue": i_vindue,
    }


def _flade_og_ack(dage: int) -> tuple[dict[str, Any], dict[str, Any]]:
    from core.services import flade_projektion

    p = flade_projektion.projektion(dage)
    taelling = p.get("taelling") if isinstance(p.get("taelling"), dict) else {}
    flade_brug = {
        "measurable": isinstance(p.get("adoption"), dict),
        "adoption": p.get("adoption"),
        "taelling": p.get("taelling"),
        "daekning": p.get("daekning"),
    }
    ack_observation = p.get("ack_observation") or {}
    ack_taelling = taelling.get("ack") if isinstance(taelling.get("ack"), dict) else {}
    ack_status = {
        "ack_observation": ack_observation,
        "ack_afvist": int(ack_taelling.get("ack_afvist") or 0),
        "ack_ukendt": int(ack_taelling.get("ack_ukendt") or 0),
    }
    return flade_brug, ack_status


def _safe(navn: str, fn, *args) -> dict[str, Any]:
    """Ét målepunkt der fejler må ikke skjule de øvrige."""
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 — en baseline må ikke vælte kalderen
        logger.debug("central-baseline: maalepunkt %s fejlede: %s", navn, exc)
        return {"measurable": False, "reason": f"{type(exc).__name__}"}


#: De målepunkter der endnu ikke har nogen persisteret kilde. De står i svaret
#: med en grund i stedet for at blive udeladt eller vist som nul.
_IKKE_MAALBARE: dict[str, dict[str, Any]] = {
    "tid_til_foerste_syntese": {
        "measurable": False,
        "reason": (
            "intet tidsstempel pr. tekstblok: chat_messages.created_at er "
            "persisteringstid, og ttft er foerste token — ikke foerste syntese"
        ),
    },
    "revisionsdrift": {
        "measurable": False,
        "reason": "op-vokabular (append/update/replace/remove/finalize) findes ikke — P3",
    },
    "reconnect_konvergens": {
        "measurable": False,
        "reason": "ingen klient-reconnect-telemetri",
    },
}


def baseline(dage: int | None = None) -> dict[str, Any]:
    """De ti P0.5-målepunkter som én read-only projektion. Kaster aldrig."""
    n = _dage(dage)
    start = _vindue(n)
    points: dict[str, Any] = {k: dict(v) for k, v in _IKKE_MAALBARE.items()}
    try:
        conn = _conn()
    except Exception as exc:  # noqa: BLE001 — en baseline må ikke vælte kalderen
        logger.debug("central-baseline: DB utilgaengelig: %s", exc)
        for navn in (
            "synteser_pr_tur",
            "runder_pr_run",
            "tid_til_terminal",
            "ttft",
            "verificeret_leverance",
        ):
            points[navn] = {"measurable": False, "reason": f"DB utilgaengelig ({type(exc).__name__})"}
        return {"mode": "central-baseline-v1", "dage": n, "points": points}
    try:
        points["synteser_pr_tur"] = _safe("synteser_pr_tur", _synteser_pr_tur, conn, start)
        points["runder_pr_run"] = _safe("runder_pr_run", _runder_pr_run, conn, start)
        points["tid_til_terminal"] = _safe("tid_til_terminal", _tid_til_terminal, conn, start)
        points["ttft"] = _safe("ttft", _ttft, conn, start)
        points["verificeret_leverance"] = _safe(
            "verificeret_leverance", _verificeret_leverance, conn, start
        )
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001 — lukning maa ikke skjule maalepunkterne
            pass
    points["revisioner"] = _safe("revisioner", _revisioner, start)
    try:
        flade_brug, ack_status = _flade_og_ack(n)
        points["flade_brug"] = flade_brug
        points["ack_status"] = ack_status
    except Exception as exc:  # noqa: BLE001 — en baseline må ikke vælte kalderen
        logger.debug("central-baseline: flade/ack fejlede: %s", exc)
        points["flade_brug"] = {"measurable": False, "reason": f"{type(exc).__name__}"}
        points["ack_status"] = {"measurable": False, "reason": f"{type(exc).__name__}"}
    return {"mode": "central-baseline-v1", "dage": n, "points": points}


def gem_snapshot(dage: int | None = None) -> dict[str, Any]:
    """Kør `baseline()` og skriv nøgletallene til `central_timeseries`.

    Den eneste skrivende funktion i modulet. Kun målepunkter der faktisk har en
    værdi skrives — et ikke-målbart punkt bliver aldrig til et nul i serien.
    """
    from core.services import central_timeseries

    b = baseline(dage)
    p = b.get("points") or {}
    par = (
        ("synteser_median", (p.get("synteser_pr_tur") or {}).get("median")),
        ("runder_median", (p.get("runder_pr_run") or {}).get("median")),
        ("tid_til_terminal_median_ms", (p.get("tid_til_terminal") or {}).get("median_ms")),
        ("ttft_median_ms", (p.get("ttft") or {}).get("median_ms")),
        ("verificerede_andel_pct", (p.get("verificeret_leverance") or {}).get("andel_pct")),
    )
    skrevet: list[str] = []
    for nerve, vaerdi in par:
        if vaerdi is None:
            continue
        central_timeseries.record(
            "central_baseline", nerve, value=float(vaerdi), meta={"dage": b["dage"]}
        )
        skrevet.append(nerve)
    return {"dage": b["dage"], "skrevet": skrevet}


__all__ = ["baseline", "gem_snapshot"]
