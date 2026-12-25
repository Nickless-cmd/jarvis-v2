# `scripts.04` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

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
| function | `_try_acquire_run_lock` | `()` | Tag en eksklusiv, ikke-blokerende flock for hele kørslen. | [src](../../../scripts/primary_cache_warmer.py#L858) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/primary_cache_warmer.py#L883) |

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

## `scripts/prune_stale_worktrees.py`
_Sikker, dry-run-first audit og oprydning af foraeldede git-worktrees._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_deploy_nexus_node_modules_only` | `(st_lines)` | Sandt kun hvis samtlige status-linjer er untracked ``apps/nexus/node_modules``. | [src](../../../scripts/prune_stale_worktrees.py#L46) |
| class | `WorktreeAuditEntry` | `` | Klassifikation af ét registreret git-worktree. | [src](../../../scripts/prune_stale_worktrees.py#L59) |
| function | `_git` | `(args, *, cwd)` | — | [src](../../../scripts/prune_stale_worktrees.py#L75) |
| function | `_active_process_blob` | `()` | Saml læsbare cwd/exe/cmdline-strenge fra /proc til proces-kollisionstjek. | [src](../../../scripts/prune_stale_worktrees.py#L86) |
| function | `parse_worktree_porcelain` | `(raw)` | Parse ``git worktree list --porcelain`` til en liste af dicts. | [src](../../../scripts/prune_stale_worktrees.py#L108) |
| function | `_is_ancestor` | `(repo, commit, target_ref)` | — | [src](../../../scripts/prune_stale_worktrees.py#L125) |
| function | `_gitdir_all_merged` | `(repo, gitdir, target_ref)` | — | [src](../../../scripts/prune_stale_worktrees.py#L131) |
| function | `audit_worktrees` | `(repo, *, target_ref=…, min_age_days=…, now_ts=…, active_blob=…, protect_substrings=…)` | Auditér alle registrerede worktrees i ``repo`` uden bivirkninger. | [src](../../../scripts/prune_stale_worktrees.py#L139) |
| function | `apply_removals` | `(repo, entries)` | Fjern kun de poster som ``audit_worktrees`` har markeret ``action='remove'``. | [src](../../../scripts/prune_stale_worktrees.py#L241) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/prune_stale_worktrees.py#L272) |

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

## `scripts/repair_routine_booking.py`
_Bind legacy baggrundsrutiner til deres ejers eksakte session._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/repair_routine_booking.py#L19) |

## `scripts/repro_streaming_fault.py`
_Manuel repro af de tre streaming-fejl-former (Fase 0-harness)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_install_hermetic_mocks` | `(persisted, nerves)` | — | [src](../../../scripts/repro_streaming_fault.py#L50) |
| function | `main` | `()` | — | [src](../../../scripts/repro_streaming_fault.py#L77) |

## `scripts/requirements_gen.py`
_Scan core/+apps/+scripts for THIRD-PARTY top-level imports (filter stdlib + first-party)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `top_level_imports` | `(tree)` | Root module names of ABSOLUTE imports in one parsed file (relative imports ignored). | [src](../../../scripts/requirements_gen.py#L15) |
| function | `scan` | `(repo=…)` | — | [src](../../../scripts/requirements_gen.py#L29) |
| function | `third_party` | `(mods)` | — | [src](../../../scripts/requirements_gen.py#L40) |
| function | `main` | `()` | — | [src](../../../scripts/requirements_gen.py#L46) |

## `scripts/reset_heartbeat_state.py`
_Reset heartbeat scheduler state when it gets stuck._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/reset_heartbeat_state.py#L36) |

## `scripts/retire_execution_budget_idempotency.py`
_Retire the unused, empty legacy budget column without discarding data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `migrate` | `(conn, *, apply=…)` | — | [src](../../../scripts/retire_execution_budget_idempotency.py#L15) |
| function | `main` | `()` | — | [src](../../../scripts/retire_execution_budget_idempotency.py#L46) |

## `scripts/review_consent_registry.py`
_Read-only audit of CONSENT_REGISTRY.json. Deletes and modifies nothing._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/review_consent_registry.py#L19) |

## `scripts/rewrite_legacy_memory_provenance.py`
_Bulk-rewrite legacy `[MEMORY.md]` / `[USER.md]` prefixes in daily memory._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `rewrite_file` | `(path, *, dry_run)` | Return (matched_lines, rewritten_lines). | [src](../../../scripts/rewrite_legacy_memory_provenance.py#L36) |
| function | `main` | `()` | — | [src](../../../scripts/rewrite_legacy_memory_provenance.py#L57) |

## `scripts/run_flade_acceptance.py`
_Reproducerbar klientaccept for G5 — flade, streaming, replay og mobil._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_basis_env` | `()` | Det arvede miljø, skåret ned til det en processtart kræver. | [src](../../../scripts/run_flade_acceptance.py#L113) |
| function | `_forbudte_i` | `(env)` | Navne i `env` der bærer produktionsidentitet eller -stier. | [src](../../../scripts/run_flade_acceptance.py#L120) |
| function | `_ledig_port` | `(undgaa=…)` | En ledig TCP-port på loopback. Undgår en allerede valgt port. | [src](../../../scripts/run_flade_acceptance.py#L128) |
| function | `_start` | `(cmd, cwd, env, log)` | Start en proces med sin uddata i en logfil. | [src](../../../scripts/run_flade_acceptance.py#L139) |
| function | `_stop` | `(proc)` | — | [src](../../../scripts/run_flade_acceptance.py#L160) |
| function | `_vent_paa` | `(url, timeout=…, headers=…)` | Vent til `url` svarer 200 — og husk HVORFOR den ikke gjorde. | [src](../../../scripts/run_flade_acceptance.py#L183) |
| function | `_bind_isolated_db` | `(home, database, base)` | Lad direkte state-opslag og db_core åbne den samme isolerede fil. | [src](../../../scripts/run_flade_acceptance.py#L209) |
| function | `_skriv_home` | `(home)` | Skriv den isolerede runtime.json og users.json. Returnerer hemmeligheden. | [src](../../../scripts/run_flade_acceptance.py#L221) |
| function | `_konfigurer_real_fold` | `(home)` | Configure a real model only inside this disposable test home. | [src](../../../scripts/run_flade_acceptance.py#L260) |
| function | `_udsted_token` | `(home, *, betroet_desk=…)` | Udsted et kortlivet token med testhemmeligheden (HOME=temp). | [src](../../../scripts/run_flade_acceptance.py#L340) |
| function | `_produktion_secret_sha` | `()` | sha256 af produktionens signeringshemmelighed — til SAMMENLIGNING. | [src](../../../scripts/run_flade_acceptance.py#L376) |
| function | `_http` | `(url, *, token=…, metode=…, krop=…, timeout=…)` | — | [src](../../../scripts/run_flade_acceptance.py#L393) |
| function | `_kendt_starttilstand` | `(api, token, session)` | Verificér at flade A i DENNE session ikke har historik endnu. | [src](../../../scripts/run_flade_acceptance.py#L417) |
| class | `Kontekst` | `` | Alt et scenarie må bruge. Ét fundament, ingen parallelle arkitekturer. | [src](../../../scripts/run_flade_acceptance.py#L442) |
| method | `Kontekst.sig` | `(self, ok, navn, detalje=…)` | — | [src](../../../scripts/run_flade_acceptance.py#L461) |
| method | `Kontekst.fejlede` | `(self)` | — | [src](../../../scripts/run_flade_acceptance.py#L465) |
| function | `_verificer_isolation` | `(k, secret)` | Bevis at miljøet er adskilt — ikke bare at det har et andet navn. | [src](../../../scripts/run_flade_acceptance.py#L469) |
| function | `_scenarie_flade` | `(k)` | Den faktiske flade i en rigtig browser — desktop-viewport. | [src](../../../scripts/run_flade_acceptance.py#L515) |
| function | `_scenarie_mobil` | `(k)` | Samme harness, mobil viewport. Ingen separat mobil-harness. | [src](../../../scripts/run_flade_acceptance.py#L520) |
| function | `_koer_browser_harness` | `(k, enhed, session)` | — | [src](../../../scripts/run_flade_acceptance.py#L525) |
| function | `_parse_checks` | `(tekst)` | `OK  navn — detalje` / `FEJL navn — detalje` → strukturerede checks. | [src](../../../scripts/run_flade_acceptance.py#L552) |
| function | `_scenarie_streaming` | `(k)` | SSE-transporten mod den isolerede API — to ruter, to sandheder. | [src](../../../scripts/run_flade_acceptance.py#L571) |
| function | `_blokke_fra_fixture` | `()` | `streamFrames.json` som den persisterede blokliste (`content_json`). | [src](../../../scripts/run_flade_acceptance.py#L609) |
| function | `_scenarie_replay_samtale` | `(k)` | Gem en assistent-besked med blokke og hent den med klientens `getSession`. | [src](../../../scripts/run_flade_acceptance.py#L629) |
| function | `_scenarie_replay` | `(k)` | Replay = samtalens blokke og fladens revisioner overlever en genindlæsning. | [src](../../../scripts/run_flade_acceptance.py#L694) |
| function | `_scenarie_degradering` | `(k)` | Hændelsen 16/12: tabel uden `type` i followup-runden — se flade_degradering. | [src](../../../scripts/run_flade_acceptance.py#L743) |
| function | `_degradering_tilfaelde` | `(k, noegle, markoer, url)` | — | [src](../../../scripts/run_flade_acceptance.py#L764) |
| function | `_scenarie_e2e` | `(k)` | Den autentificerede kæde: klient -> API -> modeludbyder -> SSE -> klient. | [src](../../../scripts/run_flade_acceptance.py#L794) |
| function | `_scenarie_fold` | `(k, *, desk=…, pwa=…, real=…)` | Unified Round, Synthesis and Fold gennem den autentificerede kæde. | [src](../../../scripts/run_flade_acceptance.py#L844) |
| function | `_scenarie_intelligent_ui` | `(k, *, modes=…, navn_ui=…)` | De fire Intelligent UI-forløb gennem den autentificerede kæde. | [src](../../../scripts/run_flade_acceptance.py#L961) |
| function | `_scenarie_code_mode` | `(k)` | Code Mode-fladen: frigivet, renderet og kvitteret i code-mode-fladen. | [src](../../../scripts/run_flade_acceptance.py#L1046) |
| function | `_koer_en_runde` | `(n, scenarier, artefakt_dir)` | Kør alle scenarier i ét isoleret miljø. Rydder op uanset udfald. | [src](../../../scripts/run_flade_acceptance.py#L1086) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/run_flade_acceptance.py#L1253) |
| function | `_sammenfatning` | `(resultat)` | Resultatet som markdown — det menneske-læsbare spejl af JSON'en. | [src](../../../scripts/run_flade_acceptance.py#L1332) |

## `scripts/run_intelligent_ui_browser_fixture.py`
_Run synthetic Desk Chat/Code smoke in an isolated user/network namespace._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/run_intelligent_ui_browser_fixture.py#L24) |

## `scripts/run_isolated_api.py`
_Start the API against a throwaway database — for the standalone live probes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_account_home` | `()` | The account's home directory, even when HOME points somewhere else. | [src](../../../scripts/run_isolated_api.py#L32) |
| function | `production_db_path` | `()` | The live database, resolved the same way the runtime resolves it. | [src](../../../scripts/run_isolated_api.py#L50) |
| function | `resolve_db_path` | `(explicit=…)` | Return an isolated database path; refuse the production one. | [src](../../../scripts/run_isolated_api.py#L55) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/run_isolated_api.py#L77) |

## `scripts/ryd_ejerloese_kandidater.py`
_Ryd ejerløse kandidater i runtime_contract_candidates._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/ryd_ejerloese_kandidater.py#L33) |

## `scripts/score_frozen_predictions.py`
_Scor frosne forudsigelser om min egen adfaerd — mekanisk, ikke paa hukommelse._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kanonisk` | `(post, version=…)` | — | [src](../../../scripts/score_frozen_predictions.py#L118) |
| function | `frozen_hash` | `(post, version=…)` | Fingerprint af de felter der ikke maa aendres efter frysning. | [src](../../../scripts/score_frozen_predictions.py#L129) |
| function | `udfalds_hash` | `(post)` | Fingerprint af det udfald der blev SKREVET — None hvis intet er skrevet. | [src](../../../scripts/score_frozen_predictions.py#L148) |
| function | `_post_version` | `(post)` | Hvilken hash-regel posten blev forseglet under. | [src](../../../scripts/score_frozen_predictions.py#L162) |
| function | `_nu` | `()` | — | [src](../../../scripts/score_frozen_predictions.py#L179) |
| function | `_parse` | `(ts)` | — | [src](../../../scripts/score_frozen_predictions.py#L183) |
| function | `verificer_forsegling` | `(poster, forsegling)` | Id'er hvis frosne felter er aendret siden forseglingen blev skrevet. | [src](../../../scripts/score_frozen_predictions.py#L194) |
| function | `_arkiv_aeldste` | `()` | Foerste (aeldste) arkiverede hash pr. post-id fra governance_ledger. | [src](../../../scripts/score_frozen_predictions.py#L222) |
| function | `_arkiv_udfald` | `()` | Foerste (aeldste) arkiverede UDFALDS-hash pr. post-id. | [src](../../../scripts/score_frozen_predictions.py#L247) |
| function | `arkiver_udfald` | `(poster, ids)` | Arkivér udfaldet for netop de poster der blev scoret i DENNE koersel. | [src](../../../scripts/score_frozen_predictions.py#L272) |
| function | `stemple_versioner` | `(data)` | Saet ``_forsegling_version`` paa poster forseglet under den gamle regel. | [src](../../../scripts/score_frozen_predictions.py#L314) |
| function | `arkiver_forsegling` | `(poster)` | Skriv hashes til governance_ledger for poster der ikke er arkiveret endnu. | [src](../../../scripts/score_frozen_predictions.py#L346) |
| function | `_hent_tal` | `(conn, sql)` | Koer én laesende spoergring og returnér foerste kolonne som tal. | [src](../../../scripts/score_frozen_predictions.py#L379) |
| function | `_hent_fra_state` | `(spec)` | Laes en aggregeret vaerdi fra en state_store JSON-noegle. | [src](../../../scripts/score_frozen_predictions.py#L391) |
| function | `evaluer` | `(post, conn, nu=…)` | Afgoer om én post kan scores nu, og i saa fald om den ramte. | [src](../../../scripts/score_frozen_predictions.py#L420) |
| function | `kalibrering` | `(poster)` | Kalibrering paa HAENDELSE-niveau, ikke post-niveau. | [src](../../../scripts/score_frozen_predictions.py#L450) |
| function | `score` | `(fil=…, db=…, *, dry_run=…, nu=…, arkiver=…)` | Scor alle modne poster. Skriver kun til filen hvis noget faktisk blev scoret. | [src](../../../scripts/score_frozen_predictions.py#L537) |
| function | `_vis` | `(resultat)` | — | [src](../../../scripts/score_frozen_predictions.py#L692) |
| function | `main` | `()` | — | [src](../../../scripts/score_frozen_predictions.py#L744) |

## `scripts/seed_cognitive_state.py`
_Seed cognitive state tables with initial values based on known context._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `seed_personality_vector` | `()` | Seed personality-vektoren (confidence/stil/præferencer/fejl/styrker/baseline). | [src](../../../scripts/seed_cognitive_state.py#L33) |
| function | `seed_taste_profile` | `()` | Seed taste-profilen (kode-/design-/kommunikations-smag + evidence_count). | [src](../../../scripts/seed_cognitive_state.py#L84) |
| function | `seed_relationship_texture` | `()` | Seed relations-teksturen (humor, inside-referencer, korrektions-mønstre, | [src](../../../scripts/seed_cognitive_state.py#L118) |
| function | `seed_compass` | `()` | Seed kompas-tilstanden (bearing, rationale, open_loop_count). | [src](../../../scripts/seed_cognitive_state.py#L164) |
| function | `seed_rhythm` | `()` | Seed rytme-tilstanden ud fra nuværende UTC-time. | [src](../../../scripts/seed_cognitive_state.py#L180) |
| function | `seed_chronicle` | `()` | Seed en initial chronicle-post (2026-W14: narrativ, key_events, lessons). | [src](../../../scripts/seed_cognitive_state.py#L208) |
| function | `main` | `()` | Kør alle seed-funktioner i rækkefølge og print samlet status. | [src](../../../scripts/seed_cognitive_state.py#L241) |

## `scripts/setup_google_calendar.py`
_One-time OAuth setup for Google Calendar._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/setup_google_calendar.py#L17) |

## `scripts/signal_noise_cleanup.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_signal_archive_table` | `(conn)` | — | [src](../../../scripts/signal_noise_cleanup.py#L31) |
| function | `_archive_row` | `(conn, *, table, id_column, row, reason)` | — | [src](../../../scripts/signal_noise_cleanup.py#L52) |
| function | `_row_is_noise` | `(row)` | — | [src](../../../scripts/signal_noise_cleanup.py#L87) |
| function | `cleanup_signal_noise` | `(*, db_path=…)` | — | [src](../../../scripts/signal_noise_cleanup.py#L103) |
| function | `_archive_low_support_run_audit_rows` | `(conn, *, table, id_column, keep_latest, where_clause)` | — | [src](../../../scripts/signal_noise_cleanup.py#L160) |
| function | `main` | `()` | — | [src](../../../scripts/signal_noise_cleanup.py#L191) |

## `scripts/silent_chain_verify.py`
_Bagud-maaling af tavse kaede-knaek (10/10-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kald` | `(db, since)` | Shell-kald der baerer en exit-kode — substansen bagud-maalingen kraever. | [src](../../../scripts/silent_chain_verify.py#L48) |
| function | `_knaek` | `(kald)` | Afspil den aegte detektor over historikken. | [src](../../../scripts/silent_chain_verify.py#L68) |
| function | `_lessons` | `(db)` | Hvor mange fund har detektoren selv skrevet i drift? | [src](../../../scripts/silent_chain_verify.py#L78) |
| function | `main` | `()` | — | [src](../../../scripts/silent_chain_verify.py#L88) |

## `scripts/smoke_hermetic.py`
_Afgrænset hermetisk smoke-test — otte udvalgte beskeder, begge arme._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_corpus` | `()` | — | [src](../../../scripts/smoke_hermetic.py#L58) |
| function | `_principal` | `(data)` | — | [src](../../../scripts/smoke_hermetic.py#L62) |
| function | `_norm_tekst` | `(s)` | — | [src](../../../scripts/smoke_hermetic.py#L73) |
| function | `_kort_titel` | `(tekst, n=…)` | Samme klip som ``session_milestones._short_title`` bruger. | [src](../../../scripts/smoke_hermetic.py#L77) |
| function | `_ts_le` | `(a, b)` | a <= b som ISO-tidspunkter; ukendt format kan ikke bevise tilgængelighed. | [src](../../../scripts/smoke_hermetic.py#L84) |
| function | `_prompt_sektioner` | `(data, run_id, session_id, *, fallback_latest=…)` | — | [src](../../../scripts/smoke_hermetic.py#L98) |
| function | `_blok_kandidater` | `(sektioner)` | De faktisk injicerede kontekstposter, parset ud af prompt-sektionerne. | [src](../../../scripts/smoke_hermetic.py#L127) |
| function | `_milepael_ankre` | `(conn, msgs)` | Kapiteltitel → ankret besked-id fra gemte milepæls-segmenteringer. | [src](../../../scripts/smoke_hermetic.py#L141) |
| function | `_besked_binding` | `(base, m, *, seq_target, ts_target, db_rows, ejer, workspace, kilde, kapiteltitel)` | — | [src](../../../scripts/smoke_hermetic.py#L192) |
| function | `_bind_kandidat` | `(kind, titel, *, msgs, threads, seq_target, ts_target, milepael_ankre, db_rows, ejer, workspace)` | Bind én injiceret kontekstpost til en autoritativ kilde. | [src](../../../scripts/smoke_hermetic.py#L244) |
| function | `_verificer_relationer` | `(*, sektioner, msgs, threads, seq_target, ts_target, ejer, workspace, db_rows=…, milepael_ankre=…, flag)` | Bind de faktisk injicerede kontekstposter og mål de tre dimensioner. | [src](../../../scripts/smoke_hermetic.py#L318) |
| function | `_verificer` | `(*, data, session_id, target, fortid_ids, arm, flag, tur, pf, run_id=…, offline=…)` | — | [src](../../../scripts/smoke_hermetic.py#L381) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/smoke_hermetic.py#L569) |

## `scripts/smoke_preflight.py`
_Mekanisk preflight før første modelkald i den hermetiske smoke-test._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PreflightFejl` | `` | En preflight-invariant er brudt — evalueringen må ikke fortsætte. | [src](../../../scripts/smoke_preflight.py#L55) |
| function | `_corpus` | `()` | — | [src](../../../scripts/smoke_preflight.py#L59) |
| function | `_seq_by_id` | `()` | — | [src](../../../scripts/smoke_preflight.py#L63) |
| function | `_api_pid` | `(port)` | Den faktiske API-worker — python-processen, ikke bwrap-launcheren. | [src](../../../scripts/smoke_preflight.py#L67) |
| function | `_ppid` | `(pid)` | — | [src](../../../scripts/smoke_preflight.py#L94) |
| function | `_comm` | `(pid)` | — | [src](../../../scripts/smoke_preflight.py#L105) |
| function | `_inner_pid` | `(pid)` | Workerens PID inde i dens egen PID-namespace (sidste NSpid-felt). | [src](../../../scripts/smoke_preflight.py#L112) |
| function | `_cmdline` | `(pid)` | — | [src](../../../scripts/smoke_preflight.py#L124) |
| function | `_proc_env` | `(pid)` | — | [src](../../../scripts/smoke_preflight.py#L133) |
| function | `_health` | `(port)` | — | [src](../../../scripts/smoke_preflight.py#L143) |
| function | `_clock_probe` | `(port, token)` | Spørg den kørende API-worker hvad dens runtime-clock returnerer. | [src](../../../scripts/smoke_preflight.py#L151) |
| function | `_rigtig_deepseek_noegle` | `()` | Den rigtige DeepSeek-nøgle fra værtskontoens auth-profil (læses, logges ikke). | [src](../../../scripts/smoke_preflight.py#L165) |
| function | `_proxy_ready` | `(port)` | Spørg credential-proxyen på værten om den er klar (svarer aldrig med nøglen). | [src](../../../scripts/smoke_preflight.py#L186) |
| function | `fremtid_laekage` | `(forventet_blok, msgs, seq, tilladte_tekster)` | Skeln oprindelse og tilgængelighedstidspunkt fra tekstlig lighed. | [src](../../../scripts/smoke_preflight.py#L197) |
| function | `_tråde` | `(data_dir)` | — | [src](../../../scripts/smoke_preflight.py#L236) |
| function | `seed_forhistorie` | `(db_path, session_id, target_id, *, user_id, workspace_name)` | Indsæt KUN fortiden (seq < target) i sessionen — ingen fremtid, ingen facit. | [src](../../../scripts/smoke_preflight.py#L249) |
| function | `_forventet_kontekst` | `(*, data_dir, db_path, session_id, user_id, workspace, content)` | Hvad resolveren i denne tilstand ville injicere — målt på værten. | [src](../../../scripts/smoke_preflight.py#L311) |
| function | `preflight` | `(*, arm, port, flag, data_dir, session_id, user_id, target_id, expected_ts)` | — | [src](../../../scripts/smoke_preflight.py#L341) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/smoke_preflight.py#L742) |

