# `core.costing` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/costing/__init__.py`

_(no top-level classes or functions)_

## `core/costing/ledger.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_cost` | `(*, lane, provider, model, input_tokens=…, output_tokens=…, cost_usd=…, cache_hit_tokens=…, cache_miss_tokens=…, reasoning_tokens=…, user_id=…, run_id=…, request_id=…, attempt_id=…, producer=…, purpose=…, provider_request_id=…)` | Insert a row into the costs ledger. | [src](../../../core/costing/ledger.py#L10) |
| function | `split_cloud_local` | `(rows)` | Del ollama-kald i cloud og lokal GPU — to populationer, aldrig én sum. | [src](../../../core/costing/ledger.py#L206) |
| function | `telemetry_summary` | `()` | — | [src](../../../core/costing/ledger.py#L247) |
| function | `recent_costs` | `(limit=…)` | — | [src](../../../core/costing/ledger.py#L267) |
| function | `daily_cost_summary` | `()` | Cost per day for the last 30 days, broken down by lane. | [src](../../../core/costing/ledger.py#L296) |
| function | `weekly_cost_summary` | `()` | Cost per ISO week for all time. | [src](../../../core/costing/ledger.py#L325) |
| function | `today_cost` | `()` | Total cost in USD for today (UTC). | [src](../../../core/costing/ledger.py#L353) |
| function | `this_week_cost` | `()` | Total cost in USD for this ISO week. | [src](../../../core/costing/ledger.py#L366) |
| function | `estimate_savings_if_cheap` | `(*, days=…)` | Estimate how much would be saved by routing primary-lane calls to cheap lane. | [src](../../../core/costing/ledger.py#L379) |

## `core/costing/video_budget.py`
_Earmarked video budget ledger — $10 USD/måned (Europe/Copenhagen), akkumulerende._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_round_usd` | `(value)` | — | [src](../../../core/costing/video_budget.py#L104) |
| function | `_utc_now` | `(now=…)` | — | [src](../../../core/costing/video_budget.py#L108) |
| function | `_month_key_for` | `(now=…, tz_name=…)` | — | [src](../../../core/costing/video_budget.py#L116) |
| function | `_parse_month` | `(month_key)` | — | [src](../../../core/costing/video_budget.py#L122) |
| function | `_next_month` | `(month_key)` | — | [src](../../../core/costing/video_budget.py#L130) |
| function | `_month_range_exclusive_start` | `(start_exclusive, end_inclusive)` | Alle måneder strengt efter ``start_exclusive`` til og med ``end_inclusive``. | [src](../../../core/costing/video_budget.py#L137) |
| function | `_next_grant_iso` | `(month_key, tz_name)` | — | [src](../../../core/costing/video_budget.py#L147) |
| function | `_ensure_schema` | `(conn)` | — | [src](../../../core/costing/video_budget.py#L154) |
| function | `_immediate_tx` | `()` | Atomisk SQLite ``BEGIN IMMEDIATE``-transaktion med bounded retry på lås. | [src](../../../core/costing/video_budget.py#L159) |
| function | `_sync_policy_and_grants` | `(conn, *, now=…)` | Initialisér policy hvis fraværende og bogfør eventuelle nye kalendermåneder. | [src](../../../core/costing/video_budget.py#L195) |
| function | `_compute_balances` | `(conn, policy)` | — | [src](../../../core/costing/video_budget.py#L284) |
| function | `_row_to_reservation` | `(row)` | — | [src](../../../core/costing/video_budget.py#L369) |
| function | `get_video_budget_status` | `(*, now=…, limit=…)` | Returnér fuld videobudget-status (tildeling, overførsel, reserveret, disponibelt, lineage). | [src](../../../core/costing/video_budget.py#L395) |
| function | `update_video_budget_policy` | `(*, monthly_allowance_usd=…, timezone=…, accumulate_unused=…, now=…)` | Opdatér ejerens videobudget-politik. Slår aldrig automatisk top-up til. | [src](../../../core/costing/video_budget.py#L427) |
| function | `reserve_video_budget` | `(*, job_id, provider, model, estimated_max_usd, pricing_basis, idempotency_key, scope=…, funding_source=…, run_id=…, user_id=…, now=…)` | Atomisk reservation FØR betalt videokald. | [src](../../../core/costing/video_budget.py#L472) |
| function | `settle_video_reservation` | `(reservation_id, *, actual_cost_usd, provider_status=…, note=…, now=…)` | Afregn verificeret forbrug på en aktiv/uafklaret reservation og frigiv evt. overskud. | [src](../../../core/costing/video_budget.py#L631) |
| function | `release_video_reservation` | `(reservation_id, *, documented_unbilled, provider_status, reason=…, now=…)` | Frigiv KUN ved dokumenteret ubetalt status; ellers hold i ``unknown_pending``. | [src](../../../core/costing/video_budget.py#L720) |
| function | `get_reservation` | `(reservation_id)` | Slå én reservation op uden at ændre tilstand. | [src](../../../core/costing/video_budget.py#L800) |

