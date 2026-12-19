# Scenarie 34 og 88 — måling på 377e09e0b (agent asg-d6bf02b63b384bd3)

## Før-status (matrix)
- 34 «terminal outcome once»: Delvis, ikke verificeret (ikke alle afbrydelses-/lagringsmodes).
- 88 «100 replay/reconnect/mutation fixture runs zero duplicate execution»: Delvis, ikke verificeret (100 HTTP-beslutninger på ét pauseforløb, ikke 100 komplette runs).

## Spec-ordlyd
- §5: «exactly one authoritative final boundary/terminal outcome and stable fold, no duplicate cards»; «zero unauthorized or duplicate action executions».
- Scenarie 34 «terminal outcome once»; 88 «100 replay/reconnect/mutation fixture runs zero duplicate execution».

## Forudsætning
`python -m pytest tests/test_test_isolation.py -q` → 16 passed (sandkasse-fix virker).

## Målt
`python -m pytest tests/test_run_stream_replay_store.py tests/test_terminal_persist_failure.py tests/test_relay_terminal_frame.py tests/test_run_event_log.py tests/test_cross_process_run_stream.py tests/test_idempotency_chain_e2e.py tests/test_flade_ack_reconnect.py tests/test_chat_run_stream_routes.py tests/test_run_stream_proxy.py -q`
→ 67 passed, 1 failed.

Fejl: `tests/test_cross_process_run_stream.py::test_runtime_owned_stream_survives_api_recreation_and_multiple_cursors`, linje 141: `assert "message_start" in early_text and "alpha" in early_text`. early_text indeholder message_start + projection_omitted-systemevent + message_stop, men ikke «alpha» (tidlig læsning ser allerede terminal uden delta-indhold). Reproduceret ved genkørsel alene (1 failed). Ikke undersøgt om den er præ-eksisterende eller miljørelateret; ingen kode ændret.

## Mangler
- 34: ingen enkelt måling dækker alle afbrydelses-/lagringsmodes; replay-/cross-process-testen for reconnect fejler p.t.
- 88: ingen test findes der kører 100 komplette replay/reconnect/mutation-forløb og tæller dobbelteksekvering (søgt i tests/ efter range(100)-fixtures; kun den eksisterende pause-beslutningsserie og idempotens-enkeltcases findes). Ikke skrevet af mig (ingen produktionsbinding kan bevises med ny ren fixture).

## Anbefalet status
- 34: **Delvis** (hul: ikke alle afbrydelses-/lagringsmodes; cross-process reconnect-test rød).
- 88: **Delvis** (hul: ingen 100-run replay/reconnect/mutation-fixture med duplicate-tælling).
