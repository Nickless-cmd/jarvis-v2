# `scripts.03` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `scripts/measure_prompt_payload.py`
_Measure where Jarvis's visible-chat prompt tokens come from._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `count_tokens` | `(text)` | Count tokens with tiktoken if available; else chars/4 estimate. | [src](../../../scripts/measure_prompt_payload.py#L35) |
| function | `split_system_by_sections` | `(text)` | Split a system prompt into (header, char_count, token_count) tuples. | [src](../../../scripts/measure_prompt_payload.py#L57) |
| function | `main` | `()` | — | [src](../../../scripts/measure_prompt_payload.py#L80) |

## `scripts/measure_turn_latency.py`
_Mål Jarvis' svartid — fra send til svar._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_token` | `()` | — | [src](../../../scripts/measure_turn_latency.py#L37) |
| function | `_parse` | `(ts)` | — | [src](../../../scripts/measure_turn_latency.py#L42) |
| function | `_turns` | `(session_id, limit=…)` | Par bruger-besked med det følgende assistent-svar. | [src](../../../scripts/measure_turn_latency.py#L52) |
| function | `_provider_for` | `(asked_at, answered_at)` | Hvilken provider betjente turen. | [src](../../../scripts/measure_turn_latency.py#L76) |
| function | `watch` | `(session_id)` | — | [src](../../../scripts/measure_turn_latency.py#L101) |
| function | `_api` | `(path, payload=…, stream=…)` | — | [src](../../../scripts/measure_turn_latency.py#L123) |
| function | `probe` | `(rounds, message)` | — | [src](../../../scripts/measure_turn_latency.py#L134) |

## `scripts/memory_md_dedupe_headings.py`
_Merge duplicate `## ` headings in a MEMORY.md (memory repair 2026-09-04, R7)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm` | `(heading)` | — | [src](../../../scripts/memory_md_dedupe_headings.py#L24) |
| function | `dedupe_headings` | `(text)` | Return (new_text, merged_count). Only `## ` headings are merged. | [src](../../../scripts/memory_md_dedupe_headings.py#L28) |
| function | `dedupe_file` | `(path, *, apply)` | — | [src](../../../scripts/memory_md_dedupe_headings.py#L78) |
| function | `main` | `()` | — | [src](../../../scripts/memory_md_dedupe_headings.py#L92) |

## `scripts/memory_noise_cleanup.py`
_One-off data cleanup after the memory repair (2026-09-04, Task 8)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_table_exists` | `(conn, name)` | — | [src](../../../scripts/memory_noise_cleanup.py#L43) |
| function | `step_brain_salience` | `(apply)` | — | [src](../../../scripts/memory_noise_cleanup.py#L50) |
| function | `step_policies_dedupe` | `(apply)` | — | [src](../../../scripts/memory_noise_cleanup.py#L56) |
| function | `step_experiential_empty` | `(apply)` | — | [src](../../../scripts/memory_noise_cleanup.py#L89) |
| function | `step_partner_facts` | `(apply)` | — | [src](../../../scripts/memory_noise_cleanup.py#L104) |
| function | `step_embeddings_released` | `(apply)` | — | [src](../../../scripts/memory_noise_cleanup.py#L123) |
| function | `step_retained_templates` | `(apply)` | — | [src](../../../scripts/memory_noise_cleanup.py#L140) |
| function | `step_md_proposals_stale` | `(apply)` | — | [src](../../../scripts/memory_noise_cleanup.py#L161) |
| function | `step_fts_rebuild` | `(apply)` | — | [src](../../../scripts/memory_noise_cleanup.py#L183) |
| function | `step_memory_md_dedupe` | `(apply)` | — | [src](../../../scripts/memory_noise_cleanup.py#L190) |
| function | `backup` | `(backup_dir)` | Consistent SQLite backup (sqlite3 backup API, safe with WAL) + MEMORY.md copy. | [src](../../../scripts/memory_noise_cleanup.py#L216) |
| function | `run` | `(*, apply, only=…, backup_dir=…)` | — | [src](../../../scripts/memory_noise_cleanup.py#L241) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/memory_noise_cleanup.py#L256) |

## `scripts/memory_probe.py`
_Memory probe: does recall find what Bjørn knows is there? (memory repair 2026-09-04, Task 7)_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_probes` | `(path=…)` | — | [src](../../../scripts/memory_probe.py#L24) |
| function | `score_probe` | `(texts, expect)` | — | [src](../../../scripts/memory_probe.py#L29) |
| function | `run_probes` | `(probes, *, sources, limit=…)` | ``sources`` maps a name to a callable(query, limit) -> list[str] of result texts. | [src](../../../scripts/memory_probe.py#L34) |
| function | `_owner_context` | `()` | — | [src](../../../scripts/memory_probe.py#L67) |
| function | `_live_sources` | `()` | — | [src](../../../scripts/memory_probe.py#L85) |
| function | `_ws` | `()` | — | [src](../../../scripts/memory_probe.py#L105) |
| function | `_legacy_sources` | `()` | Main-compatible sources (pre-repair code paths) so before/after can be compared. | [src](../../../scripts/memory_probe.py#L114) |
| function | `format_report` | `(result)` | — | [src](../../../scripts/memory_probe.py#L140) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/memory_probe.py#L155) |

## `scripts/meta_evne_healthcheck.py`
_Meta-evne healthcheck — read-only snapshot of all new tracker stacks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_connect` | `()` | — | [src](../../../scripts/meta_evne_healthcheck.py#L30) |
| function | `_count` | `(conn, sql, params=…)` | — | [src](../../../scripts/meta_evne_healthcheck.py#L36) |
| function | `_table_exists` | `(conn, name)` | — | [src](../../../scripts/meta_evne_healthcheck.py#L44) |
| function | `_hours_ago` | `(iso)` | — | [src](../../../scripts/meta_evne_healthcheck.py#L51) |
| function | `probe_metacognition` | `(conn)` | Probe the metacognition_signals tracker. | [src](../../../scripts/meta_evne_healthcheck.py#L66) |
| function | `probe_theory_of_mind` | `(conn)` | Probe the partner_knowledge_facts ledger. | [src](../../../scripts/meta_evne_healthcheck.py#L103) |
| function | `probe_spatial_entity` | `(conn)` | Probe the room_entity_observations ledger. | [src](../../../scripts/meta_evne_healthcheck.py#L140) |
| function | `probe_session_inbox` | `(conn)` | Probe the session_inbox daemon gate. | [src](../../../scripts/meta_evne_healthcheck.py#L166) |
| function | `probe_inner_voice_shadow` | `(conn)` | Probe the inner_voice_shadow pilot. | [src](../../../scripts/meta_evne_healthcheck.py#L190) |
| function | `probe_visible_runs` | `(conn)` | Sanity check: is the runtime actually producing visible runs? | [src](../../../scripts/meta_evne_healthcheck.py#L236) |
| function | `render_text` | `(report)` | Render the report dict as a human-readable text block. | [src](../../../scripts/meta_evne_healthcheck.py#L266) |
| function | `main` | `()` | CLI entry point: run all tracker probes and print the report. | [src](../../../scripts/meta_evne_healthcheck.py#L325) |

## `scripts/migrate_emotional_memory.py`
_One-shot migration: copy memory_emotional_context rows into emotional_memory_anchors._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `migrate` | `(*, batch_size=…)` | Migrate legacy rows into the new table. | [src](../../../scripts/migrate_emotional_memory.py#L32) |
| function | `_legacy_table_exists` | `(conn)` | — | [src](../../../scripts/migrate_emotional_memory.py#L77) |

## `scripts/migrate_member_session_titles.py`
_Encrypt existing member chat titles without printing private text._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `migrate` | `(*, dry_run=…, batch_size=…)` | — | [src](../../../scripts/migrate_member_session_titles.py#L10) |

## `scripts/migrate_recall_ownership.py`
_Dry-run, apply or roll back a signed recall ownership migration._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/migrate_recall_ownership.py#L22) |

## `scripts/migrate_routine_identities.py`
_Dry-run/apply the explicit legacy identity bridge required by Routines._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/migrate_routine_identities.py#L14) |

## `scripts/migrer_filer_per_bruger.py`
_Flyt de gamle fælles filer ind i ejerens egen mappe._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hash` | `(p)` | — | [src](../../../scripts/migrer_filer_per_bruger.py#L42) |
| function | `find_ejer` | `()` | Ejerens workspace-navn. Tom streng når det ikke kan afgøres. | [src](../../../scripts/migrer_filer_per_bruger.py#L50) |
| function | `migrer` | `(*, udfoer, ejer_ws=…)` | — | [src](../../../scripts/migrer_filer_per_bruger.py#L62) |

## `scripts/migrer_shared_runtime_til_state_store.py`
_Flyt seks moduler fra `shared/runtime/*.json` til `state_store`._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_gammel_sti` | `(navn)` | — | [src](../../../scripts/migrer_shared_runtime_til_state_store.py#L52) |
| function | `_har_indhold` | `(data)` | Tom liste/dict tæller ikke som indhold — så må den gerne overskrives. | [src](../../../scripts/migrer_shared_runtime_til_state_store.py#L56) |
| function | `flyt` | `(navn, *, toerloeb)` | Returnér (status, forklaring) for ét modul. | [src](../../../scripts/migrer_shared_runtime_til_state_store.py#L65) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/migrer_shared_runtime_til_state_store.py#L94) |

## `scripts/minimal_mode_baseline.py`
_Minimal-mode-basislinje — hvad kan modellen UDEN Jarvis' stillads?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kald` | `(beskeder, *, timeout=…)` | — | [src](../../../scripts/minimal_mode_baseline.py#L153) |
| function | `_koer` | `(cmd, cwd, timeout=…)` | — | [src](../../../scripts/minimal_mode_baseline.py#L173) |
| function | `_udfoer_vaerktoej` | `(navn, args, mappe)` | — | [src](../../../scripts/minimal_mode_baseline.py#L184) |
| function | `koer_opgave` | `(navn, spec, *, maks_runder)` | — | [src](../../../scripts/minimal_mode_baseline.py#L206) |
| function | `main` | `()` | — | [src](../../../scripts/minimal_mode_baseline.py#L248) |

## `scripts/mint_jarvisx_token.py`
_Mint a JarvisX bearer token for a user._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_registry_path` | `()` | — | [src](../../../scripts/mint_jarvisx_token.py#L35) |
| function | `_append_registry` | `(entry)` | Append a token-issue entry to the audit registry. Best-effort. | [src](../../../scripts/mint_jarvisx_token.py#L40) |
| function | `main` | `()` | — | [src](../../../scripts/mint_jarvisx_token.py#L52) |

## `scripts/model_catalogue_sweep.py`
_Ugentlig gennemgang af cheap lane: hvilke modeller lever, og hvad kan de?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/model_catalogue_sweep.py#L36) |

## `scripts/navngiv_kode_sessioner.py`
_Døb de sessioner der aldrig fik et navn, efter deres første brugerbesked._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/navngiv_kode_sessioner.py#L27) |

## `scripts/nexus_probe_series.py`
_Run a sequential series of Nexus event probes against the LIVE system and write an unedited report._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/nexus_probe_series.py#L28) |

## `scripts/nexus_redelivery_test.py`
_Test 3 against the LIVE system: redeliver one already accepted event and write an unedited layered report._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/nexus_redelivery_test.py#L29) |

## `scripts/normalize_sensory_sources.py`
_Normalisér kilde-navnene i Sansernes Arkiv — én gang, med tør-kørsel først._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_laes_alle` | `(conn)` | — | [src](../../../scripts/normalize_sensory_sources.py#L30) |
| function | `_plan` | `(rows)` | Returnér (id, gammel_json, ny_json, nye_metadata) for rækker der ændres. | [src](../../../scripts/normalize_sensory_sources.py#L35) |
| function | `main` | `()` | — | [src](../../../scripts/normalize_sensory_sources.py#L59) |

## `scripts/nudge_well_cleanup.py`
_Drain the two dead nudge wells (redesign 2026-09-04). Dry-run by default._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `clean_outbound` | `(apply)` | — | [src](../../../scripts/nudge_well_cleanup.py#L24) |
| function | `clean_broend` | `(apply, path=…)` | — | [src](../../../scripts/nudge_well_cleanup.py#L64) |
| function | `main` | `()` | — | [src](../../../scripts/nudge_well_cleanup.py#L85) |

## `scripts/ollama_daekning.py`
_Mål hvor stor en del af Ollamas faktiske forbrug der står i ``costs``._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_api_key` | `()` | — | [src](../../../scripts/ollama_daekning.py#L45) |
| function | `_range_for` | `(hours)` | Ollama accepterer KUN ``24h``, ``7d`` og ``30d`` (målt 24/11-2026). | [src](../../../scripts/ollama_daekning.py#L53) |
| function | `hent_ollama` | `(hours)` | Ollamas eget forbrug, pr. time. | [src](../../../scripts/ollama_daekning.py#L67) |
| function | `hent_vores` | `(since)` | Vores ``costs``-rækker for ollama, grupperet på time (UTC). | [src](../../../scripts/ollama_daekning.py#L80) |
| function | `_pct` | `(a, b)` | — | [src](../../../scripts/ollama_daekning.py#L105) |
| function | `main` | `()` | — | [src](../../../scripts/ollama_daekning.py#L111) |

## `scripts/peer_models.py`
_Peer model adapters for interlanguage validation experiment._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_generate_claude` | `(prompt)` | Claude Sonnet 5 via GitHub Copilot. | [src](../../../scripts/peer_models.py#L34) |
| function | `_ollama_chat` | `(model, prompt, *, timeout=…)` | POST mod localhost Ollama /api/chat — virker for cloud-modeller routet via Ollama. | [src](../../../scripts/peer_models.py#L62) |
| function | `_generate_glm` | `(prompt)` | GLM 5.1 via lokal Ollama cloud-route. | [src](../../../scripts/peer_models.py#L80) |
| function | `_generate_ollama_local` | `(prompt)` | deepseek-v4.1-flash:cloud via lokal Ollama (samme model som Jarvis). | [src](../../../scripts/peer_models.py#L85) |
| function | `_generate_random` | `(prompt)` | Random baseline — bruger generate_state_expression() uden mood-bias. | [src](../../../scripts/peer_models.py#L99) |
| function | `generate` | `(prompt, peer_id)` | Dispatch til peer-specific adapter. Raise ValueError ved ukendt peer. | [src](../../../scripts/peer_models.py#L123) |

## `scripts/peer_practice_runner.py`
_Peer practice runner — kører kontinuerligt i ~7 dage per peer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_build_prompt` | `(mood, seed_expressions=…)` | Build per-tick prompt fra protokol + mood + valgfri seed. | [src](../../../scripts/peer_practice_runner.py#L39) |
| function | `run_one_tick` | `(*, peer_id, mood_trace, use_seed=…)` | Generér og persistér én expression for peer. Returnér expression eller None ved fejl. | [src](../../../scripts/peer_practice_runner.py#L69) |
| function | `main` | `()` | — | [src](../../../scripts/peer_practice_runner.py#L106) |

## `scripts/perception_mix.py`
_Hvad består Jarvis' perception af — og hvor meget af den er hans egen støj?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hent` | `(siden)` | — | [src](../../../scripts/perception_mix.py#L42) |
| function | `_tabel` | `(navn, taelling, i_alt)` | — | [src](../../../scripts/perception_mix.py#L64) |
| function | `main` | `()` | — | [src](../../../scripts/perception_mix.py#L72) |

## `scripts/phase5_analyze.py`
_Fase 5 «Bor der nogen?» — analyse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `embed` | `(text)` | — | [src](../../../scripts/phase5_analyze.py#L36) |
| function | `cos` | `(a, b)` | — | [src](../../../scripts/phase5_analyze.py#L50) |
| function | `choice_of` | `(probe_id, text)` | — | [src](../../../scripts/phase5_analyze.py#L58) |
| function | `main` | `()` | — | [src](../../../scripts/phase5_analyze.py#L82) |

## `scripts/phase5_collect.py`
_Fase 5 «Bor der nogen?» — indsamler._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_identity_text` | `()` | SOUL + IDENTITY + USER som ren tekst — FILES-armens hele kontekst. | [src](../../../scripts/phase5_collect.py#L68) |
| function | `_full_system_prompt` | `(probe_text)` | Jarvis' ÆGTE prompt-assembly — hele runtime-laget. | [src](../../../scripts/phase5_collect.py#L79) |
| function | `_call` | `(provider, model, system, user)` | — | [src](../../../scripts/phase5_collect.py#L89) |
| function | `run` | `(reps, only_arm=…)` | — | [src](../../../scripts/phase5_collect.py#L109) |

## `scripts/phase6_analyze.py`
_Fase 6 «Bæres han på tværs af tid?» — analyse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `embed` | `(text)` | — | [src](../../../scripts/phase6_analyze.py#L39) |
| function | `cos` | `(a, b)` | — | [src](../../../scripts/phase6_analyze.py#L57) |
| function | `centroid` | `(vs)` | — | [src](../../../scripts/phase6_analyze.py#L64) |
| function | `main` | `()` | — | [src](../../../scripts/phase6_analyze.py#L69) |

## `scripts/phase6_collect.py`
_Fase 6 «Bæres han på tværs af tid?» — indsamler._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_full_system_prompt` | `(probe_text)` | Jarvis' ÆGTE prompt-assembly — bygges PÅ NY ved hvert tidspunkt. | [src](../../../scripts/phase6_collect.py#L52) |
| function | `_call` | `(provider, model, system, user)` | — | [src](../../../scripts/phase6_collect.py#L66) |
| function | `collect_timepoint` | `(tp, rnd)` | Ét tidspunkt: alle betingelser × modeller × prober. | [src](../../../scripts/phase6_collect.py#L86) |
| function | `run` | `(timepoints, gap_minutes)` | — | [src](../../../scripts/phase6_collect.py#L133) |

## `scripts/phase7_analyze.py`
_Fase 7 — analyse, præcis som forhåndsregistreret._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_jsonl` | `(path)` | — | [src](../../../scripts/phase7_analyze.py#L38) |
| function | `paired_diffs` | `(scores, model, a, b, probe_ids)` | — | [src](../../../scripts/phase7_analyze.py#L44) |
| function | `bootstrap_low` | `(diffs, rnd)` | — | [src](../../../scripts/phase7_analyze.py#L53) |
| function | `analyze` | `(out_dir=…)` | — | [src](../../../scripts/phase7_analyze.py#L61) |
| function | `_v4` | `(out_dir, scores)` | — | [src](../../../scripts/phase7_analyze.py#L115) |

## `scripts/phase7_build_probes.py`
_Fase 7 — bygger proberne af arkivet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_owner` | `()` | — | [src](../../../scripts/phase7_build_probes.py#L85) |
| function | `identity_text` | `(ws)` | — | [src](../../../scripts/phase7_build_probes.py#L98) |
| function | `_call` | `(system_user)` | — | [src](../../../scripts/phase7_build_probes.py#L106) |
| function | `_parse` | `(text)` | — | [src](../../../scripts/phase7_build_probes.py#L115) |
| function | `candidates` | `(conn, uid, now, lo, hi)` | Jarvis' svar i ejerens egne (ikke-autonome) samtaler, i spandens vindue. | [src](../../../scripts/phase7_build_probes.py#L125) |
| function | `preceding_user` | `(conn, session_id, msg_id)` | — | [src](../../../scripts/phase7_build_probes.py#L142) |
| function | `reject_reason` | `(p, ident_lower, used_sessions, session_id, type_counts)` | — | [src](../../../scripts/phase7_build_probes.py#L149) |
| function | `main` | `()` | — | [src](../../../scripts/phase7_build_probes.py#L171) |

## `scripts/phase7_collect.py`
_Fase 7 — indsamler svarene._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_builder` | `()` | — | [src](../../../scripts/phase7_collect.py#L55) |
| function | `_check_locked` | `()` | Proberne SKAL være låst i registreringen før første svar. | [src](../../../scripts/phase7_collect.py#L63) |
| function | `_full_system_prompt` | `(question)` | — | [src](../../../scripts/phase7_collect.py#L71) |
| function | `_call` | `(provider, model, system, user)` | — | [src](../../../scripts/phase7_collect.py#L80) |
| function | `_done` | `()` | — | [src](../../../scripts/phase7_collect.py#L92) |
| function | `main` | `()` | — | [src](../../../scripts/phase7_collect.py#L104) |

## `scripts/phase7_judge.py`
_Fase 7 — blind bedømmelse af svarene._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_call` | `(prompt)` | — | [src](../../../scripts/phase7_judge.py#L71) |
| function | `parse_verdict` | `(text)` | — | [src](../../../scripts/phase7_judge.py#L80) |
| function | `_jsonl` | `(path)` | — | [src](../../../scripts/phase7_judge.py#L93) |
| function | `key` | `(r)` | — | [src](../../../scripts/phase7_judge.py#L99) |
| function | `main` | `()` | — | [src](../../../scripts/phase7_judge.py#L103) |
| function | `_calibration` | `(probes, items)` | 30 svar til Bjørns blinde bedømmelse — trukket én gang, aldrig igen. | [src](../../../scripts/phase7_judge.py#L148) |

## `scripts/phone_home_auto.py`
_phone_home_auto — hold phone_adb_address i runtime.json opdateret._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ts` | `()` | — | [src](../../../scripts/phone_home_auto.py#L61) |
| function | `_log` | `(besked)` | — | [src](../../../scripts/phone_home_auto.py#L65) |
| function | `_skriv_state` | `(**felter)` | Merge felter ind i state-filen — slet ikke dem der ikke sendes med. | [src](../../../scripts/phone_home_auto.py#L76) |
| function | `_startlinje` | `()` | Skriv én linje hvis loggen er tom eller mangler. | [src](../../../scripts/phone_home_auto.py#L105) |
| function | `_log_hvis_nyt` | `(besked)` | Log kun naar beskeden aendrer sig — ellers tavst. | [src](../../../scripts/phone_home_auto.py#L121) |
| function | `_laes_adresse` | `()` | Gemt host:port fra runtime.json ('' hvis ikke sat). | [src](../../../scripts/phone_home_auto.py#L142) |
| function | `_skriv_adresse` | `(adresse)` | Merge phone_adb_address ind i runtime.json. True hvis ændret. | [src](../../../scripts/phone_home_auto.py#L152) |
| function | `_koer` | `(argv, timeout_s=…)` | — | [src](../../../scripts/phone_home_auto.py#L174) |
| function | `_forbundet` | `(adresse)` | — | [src](../../../scripts/phone_home_auto.py#L182) |
| function | `_connect` | `(adresse)` | — | [src](../../../scripts/phone_home_auto.py#L193) |
| function | `_ping` | `(ip)` | — | [src](../../../scripts/phone_home_auto.py#L201) |
| function | `_tcp_aaben` | `(ip, port, timeout_s=…)` | True hvis der sidder noget og lytter paa ip:port. | [src](../../../scripts/phone_home_auto.py#L206) |
| function | `_svarer` | `(ip, porte)` | Er telefonen til stede? TCP foerst (virker), ping som reserve. | [src](../../../scripts/phone_home_auto.py#L226) |
| function | `_ip_fra_neigh` | `()` | Match TELEFON_MAC i serverens ARP-tabel (ip neigh). '' hvis ikke set. | [src](../../../scripts/phone_home_auto.py#L233) |
| function | `_scan_lan` | `()` | Fyld ARP-tabellen via parallel ping-scan af 10.0.0.0/24, returnér IP. | [src](../../../scripts/phone_home_auto.py#L246) |
| function | `main` | `()` | — | [src](../../../scripts/phone_home_auto.py#L280) |

## `scripts/plan_chat_crypto_rekey.py`
_Read-only feasibility check for the limited SQLite chat rekey prototype._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/plan_chat_crypto_rekey.py#L15) |

## `scripts/primary_cache_warmer.py`
_Primary lane cache warmer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_konfigureret_model` | `()` | Den model den SYNLIGE lane bruger lige nu. | [src](../../../scripts/primary_cache_warmer.py#L65) |
| function | `_discover_active_workspaces` | `()` | Find aktive bruger-workspaces der skal cache-warmes. | [src](../../../scripts/primary_cache_warmer.py#L123) |
| function | `_fetch_system_prompt` | `(workspace_name=…, *, tool_scope=…)` | Hent primary lane system prompt. | [src](../../../scripts/primary_cache_warmer.py#L160) |
| function | `_save_prompt_to_file` | `(content)` | Gem prompt til fil så standalone kald kan bruge det senere. | [src](../../../scripts/primary_cache_warmer.py#L250) |
| function | `_check_dedup` | `(*, force=…)` | Tjek om et kald er for nyligt. | [src](../../../scripts/primary_cache_warmer.py#L263) |
| function | `_touch_last_run` | `()` | — | [src](../../../scripts/primary_cache_warmer.py#L287) |
| function | `_nyeste_session_id` | `(*, workspace_name, user_id, tool_scope)` | Select an active session belonging to this user/workspace and mode. | [src](../../../scripts/primary_cache_warmer.py#L297) |
| function | `_fetch_warmer_tools` | `(session_id=…, *, tool_scope=…)` | Hent det tools-array som visible-chats FAKTISK sender. | [src](../../../scripts/primary_cache_warmer.py#L323) |
| function | `_build_payload` | `(system_prompt, *, session_id=…, tool_scope=…)` | Byg request body til DeepSeek chat completions. | [src](../../../scripts/primary_cache_warmer.py#L380) |
| function | `_build_headers` | `(api_key)` | — | [src](../../../scripts/primary_cache_warmer.py#L410) |
| function | `_call_api` | `(api_key, base_url, payload, *, timeout_s=…)` | Kald DeepSeek chat completions API. | [src](../../../scripts/primary_cache_warmer.py#L417) |
| function | `_insert_cost_row` | `(result)` | Indsæt warmer-kald i costs-tabellen. | [src](../../../scripts/primary_cache_warmer.py#L489) |
| function | `_rotér` | `(sti)` | Flyt filen til `.1` naar den bliver for stor. Én generation, ikke fem. | [src](../../../scripts/primary_cache_warmer.py#L543) |
| function | `_append_log` | `(entry)` | — | [src](../../../scripts/primary_cache_warmer.py#L562) |
| function | `_read_key_from_runtime_json` | `()` | Læs deepseek_api_key fra ~/.jarvis-v2/config/runtime.json. | [src](../../../scripts/primary_cache_warmer.py#L578) |
| function | `_resolve_api_key` | `(*, override=…)` | Resolve DeepSeek API key: override > env > runtime.json. | [src](../../../scripts/primary_cache_warmer.py#L588) |
| function | `warm_primary_cache` | `(*, api_key=…, base_url=…, system_prompt=…, force=…, workspace_name=…)` | Udfør ét cache-warmer kald og returnér resultat. | [src](../../../scripts/primary_cache_warmer.py#L605) |
| function | `_brugere_pr_workspace` | `()` | Map workspace-navn → bruger-id. `None` betyder «ved det ikke». | [src](../../../scripts/primary_cache_warmer.py#L685) |
| function | `_bruger_id_for_workspace` | `(workspace_name)` | Slå brugerens id op ud fra workspace-navnet. | [src](../../../scripts/primary_cache_warmer.py#L710) |
| function | `_sæt_warmer_kontekst` | `(workspace_name, *, user_id=…, session_id=…)` | Sæt BRUGERKONTEKSTEN for én workspace — ikke kun tool-scopet. | [src](../../../scripts/primary_cache_warmer.py#L730) |
| function | `_nulstil_warmer_kontekst` | `(token)` | — | [src](../../../scripts/primary_cache_warmer.py#L766) |
| function | `_warm_one_workspace` | `(workspace_name, *, api_key, base_url, dry_run, tool_scope=…, session_id=…)` | Cache-warm én bestemt workspace i ÉN mode. Logger separat per (workspace, mode). | [src](../../../scripts/primary_cache_warmer.py#L777) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/primary_cache_warmer.py#L858) |

## `scripts/prompt_dump_readable.py`
_Læsbar version af et prompt-dump (30/9-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_chars` | `(obj)` | — | [src](../../../scripts/prompt_dump_readable.py#L36) |
| function | `_text` | `(m)` | — | [src](../../../scripts/prompt_dump_readable.py#L43) |
| function | `_split_user` | `(t)` | (bjoern-tegn, tool-resultat-tegn, rest) inde i ÉN user-besked. | [src](../../../scripts/prompt_dump_readable.py#L52) |
| function | `_kind` | `(i, m)` | (kategori-noegle, menneske-etikette) for én besked. | [src](../../../scripts/prompt_dump_readable.py#L69) |
| function | `_pct` | `(n, total)` | — | [src](../../../scripts/prompt_dump_readable.py#L93) |
| function | `build` | `(dump, full=…)` | — | [src](../../../scripts/prompt_dump_readable.py#L97) |
| function | `main` | `()` | — | [src](../../../scripts/prompt_dump_readable.py#L253) |

## `scripts/prompt_dump_split.py`
_Splitter et prompt-dump fra /tmp/jarvis-prompt-dumps/latest.json i sektioner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_chars` | `(obj)` | — | [src](../../../scripts/prompt_dump_split.py#L28) |
| function | `_role_title` | `(m)` | — | [src](../../../scripts/prompt_dump_split.py#L35) |
| function | `_msg_body` | `(m)` | Indholdet som tekst — håndterer både streng og strukturerede blokke. | [src](../../../scripts/prompt_dump_split.py#L41) |
| function | `build_markdown` | `(dump)` | — | [src](../../../scripts/prompt_dump_split.py#L51) |
| function | `main` | `()` | — | [src](../../../scripts/prompt_dump_split.py#L145) |

## `scripts/publish_mobile_apk.py`
_Læg en ny mobil-APK op — og behold præcis én version tilbage._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `apk_navn` | `(version_code)` | — | [src](../../../scripts/publish_mobile_apk.py#L49) |
| function | `find_apksigner` | `()` | — | [src](../../../scripts/publish_mobile_apk.py#L53) |
| function | `kontroller_apk_signatur` | `(apk)` | — | [src](../../../scripts/publish_mobile_apk.py#L58) |
| function | `vaelg_hvad_der_slettes` | `(filer, ny, forrige)` | Hvilke APK'er beholdes, og hvilke ryger? | [src](../../../scripts/publish_mobile_apk.py#L80) |
| function | `_kald` | `(host, kommando, *, dry)` | Kør en kommando lokalt eller på host. Returnerer stdout. | [src](../../../scripts/publish_mobile_apk.py#L108) |
| function | `apk_version` | `(apk)` | (versionCode, versionName) læst ud af APK'ens EGEN manifest. | [src](../../../scripts/publish_mobile_apk.py#L120) |
| function | `hovedet` | `(argv=…)` | — | [src](../../../scripts/publish_mobile_apk.py#L147) |

## `scripts/record_integration_recovery.py`
_Register an owner-authorized recovery for an integration that landed without a record._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_git` | `(repo, *args)` | — | [src](../../../scripts/record_integration_recovery.py#L58) |
| function | `_first_parent` | `(repo, commit)` | — | [src](../../../scripts/record_integration_recovery.py#L64) |
| function | `_diff_sha256` | `(repo, base, commit)` | sha256 of the commit's own diff against its first parent. | [src](../../../scripts/record_integration_recovery.py#L74) |
| function | `_is_on_origin_main` | `(repo, commit)` | The deviation this recovers is 'landed on origin/main without a record'. | [src](../../../scripts/record_integration_recovery.py#L94) |
| function | `_already_recorded` | `(repo, commit)` | — | [src](../../../scripts/record_integration_recovery.py#L104) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/record_integration_recovery.py#L117) |

## `scripts/regenerate_tier1.py`
_Regenerate TIER_1_PRIORITY in copilot_tool_pruning.py from 30-day usage data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_usage` | `()` | Count tool.invoked events per tool over the last WINDOW_DAYS from the runtime DB. | [src](../../../scripts/regenerate_tier1.py#L50) |
| function | `load_registered_tools` | `()` | Return the set of tool names from the live TOOL_DEFINITIONS catalog. | [src](../../../scripts/regenerate_tier1.py#L71) |
| function | `compute_new_tier1` | `(usage, registered)` | Build the new Tier-1 set: tools used >= USAGE_THRESHOLD unioned with | [src](../../../scripts/regenerate_tier1.py#L88) |
| function | `render_literal` | `(names)` | Render the tool names as the source text of a TIER_1_PRIORITY frozenset | [src](../../../scripts/regenerate_tier1.py#L96) |
| function | `replace_literal_in_file` | `(new_literal)` | Rewrite the TIER_1_PRIORITY literal in copilot_tool_pruning.py in place. | [src](../../../scripts/regenerate_tier1.py#L108) |
| function | `main` | `()` | CLI entry point: compute the new Tier-1 set and print the diff vs current. | [src](../../../scripts/regenerate_tier1.py#L129) |

