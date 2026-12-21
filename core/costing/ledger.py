from __future__ import annotations

from datetime import UTC, datetime
import sqlite3
from typing import Any

from core.runtime.db import connect


def record_cost(
    *,
    lane: str,
    provider: str,
    model: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost_usd: float = 0.0,
    cache_hit_tokens: int = 0,
    cache_miss_tokens: int = 0,
    reasoning_tokens: int = 0,
    user_id: str = "",
    run_id: str = "",
    request_id: str = "",
    attempt_id: str = "",
    producer: str = "",
    purpose: str = "",
    provider_request_id: str = "",
) -> None:
    """Insert a row into the costs ledger.

    7/12-2026 (H6): ``request_id`` tilføjet. Attributions-hullet var målt til at
    kun 22,4 % af 79.035 kald kunne henføres til et run, og uden en kanonisk
    request-nøgle kan to ÆGTE kald med identisk payload ikke skelnes fra ét
    bogført to gange. Det var derfor dublet-analysen måtte stoppe ved
    «hypotese» — ikke fordi målingen var svag, men fordi nøglen ikke fandtes.
    Tom streng betyder «kilden havde intet request-id» (historiske rækker og
    interne kald uden wire-kontekst), ikke «kaldet er en dublet».

    2026-08-20: `run_id` tilføjet. FØR havde costs KUN created_at, så enhver
    kobling mellem et run og dets omkostning var tidsheuristik — og den
    heuristik gav en direkte forkert konklusion (TTFT-tal blev matchet til
    de forkerte runs, hvilket fik cache-hit til at se ud som latensens
    hovedårsag). Med run_id er koblingen eksakt. Tom streng for historiske
    rækker og interne kald uden run-kontekst.

    2026-06-09: cache_hit_tokens + cache_miss_tokens added so DeepSeek
    prompt-cache utilization can be measured historically. Older call
    sites that don't pass them default to 0 (no cache info known).

    2026-07-13: DeepSeeks dødende aliaser (deepseek-chat / deepseek-reasoner,
    deadline 2026-07-24) rewrites til v4-flash på wire-laget. record_cost er
    regnskabs-chokepointet, så vi normaliserer LABELEN her ét sted → costs
    afspejler det ærlige wire-navn i stedet for aliaset, uanset call-site.
    """
    if provider == "deepseek" and model in ("deepseek-chat", "deepseek-reasoner"):
        model = "deepseek-v4-flash"
    # ── KØRSLENS EGEN NØGLE, NAAR KALDEREN IKKE GIVER EN (19/11-2026) ──────────
    # Målt: `costs.run_id` var tom i 1.144.881 rækker, og for lane='agent' i
    # ALLE 4.256. Kun 5 af 15 kaldesteder sender run_id selv. Konsekvensen var
    # ikke manglende beløb — pengene stod der — men at intet kald kunne henføres
    # til den kørsel der brugte dem: 0 af 1.880 agent_runs kunne kobles til en
    # costs-række, så enhver pris pr. kørsel var en tidsheuristik.
    #
    # Kilden findes allerede og sættes af rutiner, synlige runs og
    # første-gennemløbet (`run_autonomy_context.set_run_identity`). Den blev
    # blot aldrig spurgt her — samme fejlform som session-resolveren. Ét sted
    # dækker nu alle kalderne; en kalder der selv ved bedre, vinder stadig.
    if not str(run_id or "").strip():
        try:
            from core.services.run_autonomy_context import current_run_id
            run_id = str(current_run_id() or "").strip()
        except Exception:
            # Koblingen er en bekvemmelighed, bogføringen er ikke: kan kilden
            # ikke importeres, skal beløbet stadig skrives. En tom nøgle er
            # ærlig — en tabt omkostningspost er det ikke.
            pass
    # ── KALDETS EGEN IDENTITET (7/12-2026, fase 2) ────────────────────────────
    # run_id alene kan ikke bære attributionen: de lanes der kører uden for et
    # run (cheap, cheap-balanced, daemon) havde 0 % dækning — ikke fordi de er
    # «kørselsløse», men fordi ContextVar'en ikke arves af en ny tråd (målt).
    # attempt_id + producer + purpose er kaldets identitet og findes uanset
    # trådskift, så længe kalderen har sat den via inference_identity.attempt()
    # eller spawn(). Et kald uden nogen af dem er ærligt tomt — ikke gættet.
    try:
        from core.services.inference_identity import current_identity
        _ident = current_identity()
    except Exception:
        _ident = {}
    attempt_id = str(attempt_id or "").strip() or str(_ident.get("attempt_id") or "")
    # request_id: kaldets egen forsøgs-nøgle er den bedste interne korrelations-
    # nøgle når kalderen ikke selv har et; en eksplicit værdi vinder altid.
    request_id = str(request_id or "").strip() or attempt_id
    producer = str(producer or "").strip() or str(_ident.get("producer") or "")
    purpose = str(purpose or "").strip() or str(_ident.get("purpose") or "")
    provider_request_id = (
        str(provider_request_id or "").strip()
        or str(_ident.get("provider_request_id") or "")
    )
    try:
        from core.services import turn_trace as _tt
        if _tt.active():
            import sys as _s
            _caller = "?"
            f = _s._getframe(1)
            _plumb = ("ledger.py", "central_route.py", "central_llm_egress.py",
                      "cheap_provider_runtime_adapters.py", "cheap_provider_runtime_streaming.py",
                      "central_router_adapt.py", "llm_pricing.py", "cheap_lane_router.py",
                      "cheap_provider_runtime_selection.py")
            for _ in range(25):
                if f is None:
                    break
                fn = f.f_code.co_filename.rsplit("/", 1)[-1]
                if fn not in _plumb and not fn.startswith("<"):
                    _caller = f"{fn}:{f.f_code.co_name}"
                    break
                f = f.f_back
            _tt.mark("llm", f"{lane}/{provider}/{model} <- {_caller}")
    except Exception:
        pass
    # WS2 (13. jul): DeepSeek returnerer tokens men IKKE pris → cost_usd lander som 0.
    # Beregn den fra pris-tabellen ved skrivning når kalderen ikke gav en ægte pris.
    if float(cost_usd) <= 0.0:
        try:
            from core.services.llm_pricing import compute_cost_usd
            cost_usd = compute_cost_usd(
                provider, model,
                cache_hit_tokens=cache_hit_tokens, cache_miss_tokens=cache_miss_tokens,
                output_tokens=output_tokens, input_tokens=input_tokens,
            )
        except Exception:
            pass
    with connect() as conn:
        if not str(user_id or "").strip() and str(run_id or "").strip():
            try:
                visible_run = conn.execute(
                    "SELECT user_id FROM visible_runs WHERE run_id = ?",
                    (str(run_id),),
                ).fetchone()
            except sqlite3.OperationalError as exc:
                if "no such table: visible_runs" not in str(exc):
                    raise
                visible_run = None
            if visible_run is not None:
                user_id = str(visible_run["user_id"] or "")
            if not str(user_id or "").strip():
                try:
                    agent_run = conn.execute(
                        "SELECT owner_user_id FROM agent_runs WHERE run_id = ?",
                        (str(run_id),),
                    ).fetchone()
                except sqlite3.OperationalError as exc:
                    if "no such table: agent_runs" not in str(exc):
                        raise
                    agent_run = None
                if agent_run is not None:
                    delegated_owner = str(agent_run["owner_user_id"] or "").strip()
                    # The contract deliberately uses this sentinel for legacy
                    # rows whose owner is not proven.  It is not a user id and
                    # must remain unattributed in the cost ledger.
                    if delegated_owner != "legacy_unscoped":
                        user_id = delegated_owner
        conn.execute(
            """
            INSERT INTO costs (
                lane, provider, model, input_tokens, output_tokens, cost_usd,
                cache_hit_tokens, cache_miss_tokens, reasoning_tokens,
                user_id, run_id, request_id, created_at,
                attempt_id, producer, purpose, provider_request_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lane,
                provider,
                model,
                int(input_tokens),
                int(output_tokens),
                float(cost_usd),
                int(cache_hit_tokens),
                int(cache_miss_tokens),
                int(reasoning_tokens),
                str(user_id or ""),
                str(run_id or ""),
                str(request_id or ""),
                datetime.now(UTC).isoformat(),
                str(attempt_id or ""),
                str(producer or ""),
                str(purpose or ""),
                str(provider_request_id or ""),
            ),
        )
        conn.commit()
    # ── SAMLET LLM-EGRESS-OBSERVATION (Bjørn 4. jul) ────────────────────────────
    # record_cost er regnskabs-chokepointet for visible/primary/cheap. Rapportér
    # HVERT af dem til det samlede egress-billede (nerve cost/llm_egress) med Bölge-3
    # cheap-eligibility. Daemon-lanen + direkte-urlopen-sites rapporterer separat.
    try:
        from core.services.central_llm_egress import observe as _egress_observe
        _egress_observe(
            lane=lane, provider=provider, model=model,
            purpose=("visible" if str(lane) in ("visible", "primary") else "internal"),
            input_tokens=int(input_tokens), output_tokens=int(output_tokens),
            cost_usd=float(cost_usd), autonomous=(str(lane) not in ("visible", "primary")),
            source="record_cost")
    except Exception:
        pass


def split_cloud_local(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Del ollama-kald i cloud og lokal GPU — to populationer, aldrig én sum.

    HVORFOR (H7, 7/12-2026): under afstemningen mod Ollama's eget
    ``/api/usage`` blev 11.722 cloud-kald og 2.139 lokale GPU-kald lagt sammen
    til «13.861», og differencen mod providerens 11.976 blev derefter læst som
    en uoverensstemmelse på +15,7 %. Den var der ikke: de 2.139 kald er en helt
    anden population, som provideren aldrig ser. Den ægte afvigelse var −2,1 %.

    Reglen er derfor: en sum der blander cloud og lokal GPU er ikke et måltal.
    Cloud-kald koster penge og afregnes hos provideren; lokale kald koster strøm
    og afregnes ingen steder. ``model`` bærer suffikset ``:cloud`` for cloud.

    Ukendt provider/model klassificeres som ``"unknown"`` — ikke som lokal, og
    ikke som cloud. En gættet side af regnestykket er værre end en tom kolonne.
    """
    ud: dict[str, dict[str, float]] = {
        "cloud": {"rows": 0.0, "usd": 0.0, "input_tokens": 0.0, "output_tokens": 0.0},
        "local": {"rows": 0.0, "usd": 0.0, "input_tokens": 0.0, "output_tokens": 0.0},
        "unknown": {"rows": 0.0, "usd": 0.0, "input_tokens": 0.0, "output_tokens": 0.0},
    }
    for r in rows:
        provider = str(r.get("provider") or "").strip().lower()
        model = str(r.get("model") or "").strip().lower()
        if provider != "ollama":
            # Andre providere har ingen lokal gren; de er cloud pr. definition.
            side = "cloud" if provider else "unknown"
        elif model.endswith(":cloud") or ":cloud" in model:
            side = "cloud"
        elif model:
            side = "local"
        else:
            side = "unknown"
        b = ud[side]
        b["rows"] += 1.0
        b["usd"] += float(r.get("cost_usd") or 0.0)
        b["input_tokens"] += float(r.get("input_tokens") or 0.0)
        b["output_tokens"] += float(r.get("output_tokens") or 0.0)
    return ud


def telemetry_summary() -> dict[str, int | float]:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS cost_rows,
                COALESCE(SUM(input_tokens), 0) AS input_tokens,
                COALESCE(SUM(output_tokens), 0) AS output_tokens,
                COALESCE(SUM(cost_usd), 0) AS total_cost_usd
            FROM costs
            """
        ).fetchone()
    return {
        "cost_rows": int(row["cost_rows"]),
        "input_tokens": int(row["input_tokens"]),
        "output_tokens": int(row["output_tokens"]),
        "total_cost_usd": float(row["total_cost_usd"]),
    }


def recent_costs(limit: int = 50) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id, lane, provider, model, input_tokens, output_tokens, cost_usd, created_at
            FROM costs
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [
        {
            "id": int(row["id"]),
            "lane": row["lane"],
            "provider": row["provider"],
            "model": row["model"],
            "input_tokens": int(row["input_tokens"]),
            "output_tokens": int(row["output_tokens"]),
            "cost_usd": float(row["cost_usd"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


# ── D5: Cost optimization utilities ──────────────────────────────────


def daily_cost_summary() -> list[dict[str, Any]]:
    """Cost per day for the last 30 days, broken down by lane."""
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT
                SUBSTR(created_at, 1, 10) AS day,
                lane,
                COUNT(*) AS calls,
                SUM(input_tokens + output_tokens) AS total_tokens,
                ROUND(SUM(cost_usd), 6) AS total_cost
            FROM costs
            WHERE created_at >= DATE('now', '-30 days')
            GROUP BY day, lane
            ORDER BY day DESC, lane
            """
        ).fetchall()
    return [
        {
            "day": row["day"],
            "lane": row["lane"],
            "calls": int(row["calls"]),
            "total_tokens": int(row["total_tokens"]),
            "total_cost": float(row["total_cost"]),
        }
        for row in rows
    ]


def weekly_cost_summary() -> list[dict[str, Any]]:
    """Cost per ISO week for all time."""
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT
                STRFTIME('%Y-W%W', created_at) AS week,
                lane,
                COUNT(*) AS calls,
                SUM(input_tokens + output_tokens) AS total_tokens,
                ROUND(SUM(cost_usd), 6) AS total_cost
            FROM costs
            GROUP BY week, lane
            ORDER BY week DESC, lane
            """
        ).fetchall()
    return [
        {
            "week": row["week"],
            "lane": row["lane"],
            "calls": int(row["calls"]),
            "total_tokens": int(row["total_tokens"]),
            "total_cost": float(row["total_cost"]),
        }
        for row in rows
    ]


def today_cost() -> float:
    """Total cost in USD for today (UTC)."""
    with connect() as conn:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(cost_usd), 0) AS total
            FROM costs
            WHERE DATE(created_at) = DATE('now')
            """
        ).fetchone()
    return float(row["total"])


def this_week_cost() -> float:
    """Total cost in USD for this ISO week."""
    with connect() as conn:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(cost_usd), 0) AS total
            FROM costs
            WHERE STRFTIME('%Y-W%W', created_at) = STRFTIME('%Y-W%W', 'now')
            """
        ).fetchone()
    return float(row["total"])


def estimate_savings_if_cheap(*, days: int = 7) -> dict[str, object]:
    """Estimate how much would be saved by routing primary-lane calls to cheap lane.

    Returns dict with estimated savings, calls affected, and token volume.
    """
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT
                COUNT(*) AS calls,
                SUM(input_tokens + output_tokens) AS total_tokens,
                ROUND(SUM(cost_usd), 6) AS total_cost
            FROM costs
            WHERE lane = 'primary'
              AND created_at >= DATE('now', ?)
            """,
            (f"-{days} days",),
        ).fetchall()
    row = rows[0]
    # 2026-06-09: defend against NULL aggregates when no primary rows exist
    # (SUM(NULL) returns NULL, not 0). Previously crashed on fresh DBs.
    calls = int(row["calls"] or 0)
    total_tokens = int(row["total_tokens"] or 0)
    total_cost = float(row["total_cost"] or 0.0)
    return {
        "period_days": days,
        "primary_calls": calls,
        "primary_tokens": total_tokens,
        "primary_cost": total_cost,
        "estimated_cheap_cost": total_cost * 0.02,  # cheap lane is ~98% cheaper
        "potential_savings": round(total_cost * 0.98, 6),
    }
