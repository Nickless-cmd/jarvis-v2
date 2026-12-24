# `core.runtime.01` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/runtime/__init__.py`

_(no top-level classes or functions)_

## `core/runtime/arko_provider.py`
_Arko Studio adapter for cheap-lane inference._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_config` | `()` | Pull base_url, api_key, agent_id from runtime.json. Returns None | [src](../../../core/runtime/arko_provider.py#L35) |
| function | `collapse_messages_to_prompt` | `(messages)` | Flatten OpenAI-style messages into one labelled prompt for Arko. | [src](../../../core/runtime/arko_provider.py#L51) |
| function | `call_arko` | `(*, messages=…, prompt=…, timeout=…)` | Send a message to the Arko cheap-lane agent and return an | [src](../../../core/runtime/arko_provider.py#L69) |
| function | `is_configured` | `()` | Cheap probe so the cheap-lane router can skip Arko silently when | [src](../../../core/runtime/arko_provider.py#L146) |

## `core/runtime/bootstrap.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_runtime_dirs` | `()` | — | [src](../../../core/runtime/bootstrap.py#L32) |
| function | `ensure_settings_file` | `()` | — | [src](../../../core/runtime/bootstrap.py#L38) |

## `core/runtime/circadian_state.py`
_Circadian state — energy level from clock + activity density._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `record_activity_event` | `()` | Call on each heartbeat run or visible turn to track activity density. | [src](../../../core/runtime/circadian_state.py#L33) |
| function | `get_circadian_context` | `()` | Compute and return current energy context. Fast — no LLM, no DB. | [src](../../../core/runtime/circadian_state.py#L42) |
| function | `load_persisted_state` | `()` | Load previously persisted energy level. Call once on startup. | [src](../../../core/runtime/circadian_state.py#L89) |
| function | `_clock_baseline` | `(hour)` | — | [src](../../../core/runtime/circadian_state.py#L109) |
| function | `_clock_phase_label` | `(hour)` | — | [src](../../../core/runtime/circadian_state.py#L123) |
| function | `_drain_score` | `()` | — | [src](../../../core/runtime/circadian_state.py#L139) |
| function | `_drain_label` | `(score)` | — | [src](../../../core/runtime/circadian_state.py#L143) |
| function | `_quiet_minutes_since_last_activity` | `(now)` | — | [src](../../../core/runtime/circadian_state.py#L151) |
| function | `_lower_energy` | `(level)` | — | [src](../../../core/runtime/circadian_state.py#L158) |
| function | `_raise_energy` | `(level)` | — | [src](../../../core/runtime/circadian_state.py#L163) |
| function | `_persist_state` | `(energy)` | — | [src](../../../core/runtime/circadian_state.py#L168) |

## `core/runtime/config.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `WorktreeLiveDbError` | `` | Rejses fail-closed når en agent-worktree forsøger at pege på den delte live-DB. | [src](../../../core/runtime/config.py#L9) |
| function | `_expand_path` | `(raw, *, home=…)` | — | [src](../../../core/runtime/config.py#L16) |
| function | `_env_path` | `(navn, environ=…, *, home=…)` | Eksplicit env-styring: en sat variabel vinder, ellers produktionsdefaulten. | [src](../../../core/runtime/config.py#L24) |
| function | `account_home` | `()` | Kontoens reelle hjemmemappe fra passwd-databasen — uafhængig af HOME i miljøet. | [src](../../../core/runtime/config.py#L38) |
| function | `live_db_path` | `()` | Den delte produktionsdatabases kanoniske sti på denne konto. | [src](../../../core/runtime/config.py#L54) |
| function | `_has_worktree_gitfile` | `(root)` | True når ``root/.git`` er en fil der peger på et git-worktree eller privat agent-gitdir. | [src](../../../core/runtime/config.py#L59) |
| function | `_is_under_agent_worktrees` | `(path)` | — | [src](../../../core/runtime/config.py#L82) |
| function | `is_agent_worktree` | `(project_root=…, *, cwd=…)` | True når koden kører fra en agent-worktree eller et linked git-worktree. | [src](../../../core/runtime/config.py#L90) |
| function | `_sqlite_target_to_path` | `(candidate)` | Normalisér sti eller SQLite ``file:``-URI til en filsystemsti, eller None for in-memory. | [src](../../../core/runtime/config.py#L117) |
| function | `points_to_live_db` | `(candidate, *, live_db=…)` | True hvis ``candidate`` opløses til den delte live-DB, dens WAL/SHM-søskende | [src](../../../core/runtime/config.py#L134) |
| function | `ensure_safe_db_path` | `(db_path, *, project_root=…, cwd=…, live_db=…)` | Fail-closed vagt: nægt at pege på den delte live-DB fra en agent-worktree. | [src](../../../core/runtime/config.py#L155) |
| class | `ProdConfigWriteError` | `` | En test-/worktree-proces forsøgte at skrive i produktionens config-mappe (runtime.json, backups, lås, tmp). | [src](../../../core/runtime/config.py#L175) |
| function | `test_guard_aktiv` | `(environ=…)` | Test-værnet er aktivt: ``JARVIS_TEST_GUARD=1`` (sat af tests/conftest.py) ELLER pytest's egen markør (arves af børn). Samme regel som db_core. | [src](../../../core/runtime/config.py#L179) |
| function | `live_config_dir` | `()` | Produktionens config-mappe på denne konto — fra passwd-databasen, IKKE fra HOME/JARVIS_HOME i miljøet (som en test kan have ændret eller glemt). | [src](../../../core/runtime/config.py#L185) |
| function | `ensure_safe_config_path` | `(path, *, environ=…, project_root=…, cwd=…, live_config=…)` | Fail-closed vagt for runtime.json og alt ved siden af (backups, lås, tmp) — og dermed KEK/auth-secret der bor i filen. | [src](../../../core/runtime/config.py#L190) |
| function | `resolve_db_path` | `(*, environ=…, state_dir=…, project_root=…, cwd=…, live_db=…)` | Fælles fail-closed DB-sti-resolver (JARVIS_DB_PATH > JARVIS_STATE_DIR > JARVIS_HOME). | [src](../../../core/runtime/config.py#L234) |

## `core/runtime/db.py`
_Facade for core.runtime.db submodules._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_session_distillation_record_from_row` | `(row)` | — | [src](../../../core/runtime/db.py#L86) |

## `core/runtime/db_absence_traces.py`
_DB helpers for absence_traces (Lag 11 forgetting)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/runtime/db_absence_traces.py#L16) |
| function | `_month_key` | `(at=…)` | — | [src](../../../core/runtime/db_absence_traces.py#L20) |
| function | `increment_auto_counter` | `(*, workspace_id, delta=…, at=…)` | UPSERT the monthly auto-counter row. | [src](../../../core/runtime/db_absence_traces.py#L25) |
| function | `decrement_auto_counter` | `(*, workspace_id, month_key, delta=…)` | Used by revive_soft_deleted to undo a counted fade. | [src](../../../core/runtime/db_absence_traces.py#L69) |
| function | `insert_self_marker` | `(*, workspace_id, period_label)` | Record an irrevocable self-release. NO memory reference is stored. | [src](../../../core/runtime/db_absence_traces.py#L88) |
| function | `list_self_markers` | `(*, workspace_id, include_released=…)` | List self-markers for a workspace, ordered oldest first. | [src](../../../core/runtime/db_absence_traces.py#L108) |
| function | `get_auto_counter` | `(*, workspace_id, month_key=…)` | Get the counter row for a given month (default: current month). | [src](../../../core/runtime/db_absence_traces.py#L135) |
| function | `mark_self_released` | `(*, trace_id)` | Recursive release: mark an existing self-marker as released. | [src](../../../core/runtime/db_absence_traces.py#L157) |

## `core/runtime/db_agent_approvals.py`
_Varige approvals til agenters handlinger (agent-contract-v1 F4a, spec 8.2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_approval_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_approvals.py#L46) |
| function | `freeze_review_basis` | `(*, reviewer_assignment_id, builder_assignment_id, builder_run_id=…, diff_sha256, requirements_sha256=…)` | Bind en reviewers kommende dom til den revision den FAKTISK fik udleveret (F05, 14/12-2026). | [src](../../../core/runtime/db_agent_approvals.py#L138) |
| function | `get_review_basis` | `(*, reviewer_assignment_id)` | Den frosne revision en reviewer fik udleveret, eller None (legacy uden dokumenteret binding). | [src](../../../core/runtime/db_agent_approvals.py#L157) |
| function | `_iso` | `(dt)` | — | [src](../../../core/runtime/db_agent_approvals.py#L164) |
| function | `_parse` | `(value)` | — | [src](../../../core/runtime/db_agent_approvals.py#L168) |
| function | `_audit` | `(conn, approval_id, event, actor=…, detail=…)` | — | [src](../../../core/runtime/db_agent_approvals.py#L172) |
| function | `normalize_arguments` | `(arguments)` | Kaldets argumenter UDEN serverens egne ``_runtime_*``-felter (de er ikke en del af handlingen). | [src](../../../core/runtime/db_agent_approvals.py#L177) |
| function | `invocation_digest` | `(*, tool_name, arguments, target, assignment_id)` | Digest af netop dette kald: vaerktoej + normaliserede argumenter + target + assignment. | [src](../../../core/runtime/db_agent_approvals.py#L182) |
| function | `safe_view` | `(tool_name, arguments)` | Hvad et menneske ser i kortet: redigerede (hemmeligheder) og afkortede argumenter. | [src](../../../core/runtime/db_agent_approvals.py#L190) |
| function | `_row_or_none` | `(conn, approval_id)` | — | [src](../../../core/runtime/db_agent_approvals.py#L201) |
| function | `get` | `(*, approval_id)` | — | [src](../../../core/runtime/db_agent_approvals.py#L205) |
| function | `get_for_owner` | `(*, owner_user_id, approval_id)` | — | [src](../../../core/runtime/db_agent_approvals.py#L209) |
| function | `request` | `(*, owner_user_id, origin_session_id, assignment_id, tool_name, arguments, run_id=…, risk_class=…, requested_by=…, kind=…, ttl=…, now=…)` | Opret (eller genfind) en ventende approval. Idempotent paa (assignment, digest): samme kald giver | [src](../../../core/runtime/db_agent_approvals.py#L214) |
| function | `_authorized` | `(actor_user_id, owner_user_id)` | — | [src](../../../core/runtime/db_agent_approvals.py#L268) |
| function | `decide` | `(*, approval_id, decision, actor_user_id, actor_kind, digest, note=…, now=…, actor_session_id=…)` | Afgoer EN approval. ``approve``/``deny``. Atomisk: to samtidige afgoerelser giver én vinder. | [src](../../../core/runtime/db_agent_approvals.py#L280) |
| function | `decide_as_parent` | `(*, approval_id, decision, digest, note=…, now=…)` | Afgoer en approval for en agent JARVIS selv har startet - uden et menneske imellem. | [src](../../../core/runtime/db_agent_approvals.py#L344) |
| function | `decide_by_policy` | `(*, approval_id, digest, policy, evidence, now=…)` | Approve ONE ``integration`` approval under the standing owner policy — not as the owner. | [src](../../../core/runtime/db_agent_approvals.py#L419) |
| function | `consume` | `(*, approval_id, digest, now=…)` | Brug en godkendt approval. Atomisk ``approved -> consumed`` paa digest og foer udloeb - HOEJST EN | [src](../../../core/runtime/db_agent_approvals.py#L487) |
| function | `record_terminal` | `(*, approval_id, event, detail=…)` | Skriv den TERMINALE audit-post for en forbrugt approval (``integrated`` / ``failed``). | [src](../../../core/runtime/db_agent_approvals.py#L504) |
| function | `consumed_without_terminal` | `(*, kind=…)` | Forbrugte approvals uden ``integrated``/``failed`` - en tavs udeblivelse gjort synlig. | [src](../../../core/runtime/db_agent_approvals.py#L523) |
| function | `expire_due` | `(*, now=…)` | Udloeb ventende og ubrugte godkendte approvals der har overskredet fristen. | [src](../../../core/runtime/db_agent_approvals.py#L532) |
| function | `cancel_for_assignment` | `(*, assignment_id, reason)` | Annuller ventende/ubrugte approvals for et assignment der er endt. | [src](../../../core/runtime/db_agent_approvals.py#L547) |
| function | `list_for_owner` | `(*, owner_user_id, status=…, origin_session_id=…, limit=…)` | Ejerens approvals (aldrig en andens). | [src](../../../core/runtime/db_agent_approvals.py#L561) |
| function | `unannounced_pending` | `(*, owner_user_id, origin_session_id)` | — | [src](../../../core/runtime/db_agent_approvals.py#L577) |
| function | `claim_announcements` | `(*, owner_user_id, origin_session_id)` | Atomisk: markér ventende, endnu ikke omtalte approvals som omtalt og returnér dem. Hver approval | [src](../../../core/runtime/db_agent_approvals.py#L585) |
| function | `audit_trail` | `(*, approval_id)` | — | [src](../../../core/runtime/db_agent_approvals.py#L606) |
| function | `save_checkpoint` | `(*, assignment_id, run_id, approval_id, payload)` | Gem barnets loekketilstand. Hoejst én parkeret checkpoint pr. assignment. | [src](../../../core/runtime/db_agent_approvals.py#L614) |
| function | `parked_checkpoint` | `(*, assignment_id)` | — | [src](../../../core/runtime/db_agent_approvals.py#L638) |
| function | `take_checkpoint` | `(*, assignment_id)` | Atomisk ``parked -> resumed``: HOEJST EN genoptagelse pr. checkpoint. Returnerer | [src](../../../core/runtime/db_agent_approvals.py#L644) |
| function | `decided_parked` | `()` | Parkerede checkpoints hvis approval er afgjort (godkendt, afslaaet, udloebet eller annulleret) - | [src](../../../core/runtime/db_agent_approvals.py#L665) |

## `core/runtime/db_agent_artifacts.py`
_Artefaktlager for agentkoersler (agent-contract-v1, leverance C1, spec 9 og 12.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ArtifactTooLarge` | `` | — | [src](../../../core/runtime/db_agent_artifacts.py#L39) |
| method | `ArtifactTooLarge.__init__` | `(self, detail=…)` | — | [src](../../../core/runtime/db_agent_artifacts.py#L40) |
| function | `domsgrundlag_tekst` | `(grundlag)` | ``delivery_evidence.json`` som tekst — med hemmeligheder maskeret i VÆRDIERNE. | [src](../../../core/runtime/db_agent_artifacts.py#L45) |
| function | `artifact_root` | `()` | Beregnes ved kald (ikke ved import), saa HOME-omdirigering i tests virker. | [src](../../../core/runtime/db_agent_artifacts.py#L60) |
| function | `ensure_artifact_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_artifacts.py#L65) |
| function | `_safe_id` | `(value, what)` | — | [src](../../../core/runtime/db_agent_artifacts.py#L87) |
| function | `_run_dir` | `(agent_id, run_id)` | — | [src](../../../core/runtime/db_agent_artifacts.py#L94) |
| function | `_fsync_dir` | `(path)` | — | [src](../../../core/runtime/db_agent_artifacts.py#L98) |
| function | `run_bytes` | `(run_id)` | — | [src](../../../core/runtime/db_agent_artifacts.py#L106) |
| function | `write_artifact` | `(*, agent_id, run_id, name, data, assignment_id, owner_user_id, status=…)` | Skriv én artefakt atomisk og registrer den. Erstatter en tidligere version af samme navn. | [src](../../../core/runtime/db_agent_artifacts.py#L111) |
| function | `get_artifact_record` | `(*, run_id, name)` | — | [src](../../../core/runtime/db_agent_artifacts.py#L152) |
| function | `artifact_ref` | `(run_id, name)` | — | [src](../../../core/runtime/db_agent_artifacts.py#L157) |
| function | `read_artifact` | `(*, owner_user_id, ref, offset=…, limit=…)` | Adgangskontrolleret laesning via en reference ``<run_id>/<navn>``. | [src](../../../core/runtime/db_agent_artifacts.py#L161) |
| function | `manifest` | `(*, owner_user_id, assignment_id)` | Alle forsoegs' artefakter for ét assignment (et fejlet foerste forsoeg forsvinder ikke). | [src](../../../core/runtime/db_agent_artifacts.py#L200) |
| function | `reconcile` | `()` | Afstem DB mod disk. Markerer poster med manglende/korrupt fil, finder foraeldreloese | [src](../../../core/runtime/db_agent_artifacts.py#L212) |
| function | `write_terminal_artifacts` | `(*, agent_id, assignment_id, owner_user_id, status, reply, summary, error_code=…, error_phase=…, worktree=…, run_id=…)` | Skriv ``result.json`` (+ ``final.txt`` og ``events.jsonl``) for ``run_id`` (ellers | [src](../../../core/runtime/db_agent_artifacts.py#L245) |

## `core/runtime/db_agent_attempts.py`
_Failover som nyt synligt runforsoeg (agent-contract-v1 G, spec 7.1 og 6)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Fejlaarsag` | `` | Fire adskilte svar paa «hvad gik galt» — de maa ikke klemmes i én etikette. | [src](../../../core/runtime/db_agent_attempts.py#L46) |
| function | `klassificer` | `(reason, *, kode=…, modelkald=…)` | Observeret aarsag -> (kode, fase, genstart). | [src](../../../core/runtime/db_agent_attempts.py#L88) |
| function | `aarsag_klassifikation` | `(reason, *, kode=…, modelkald=…)` | (error_code, error_phase) for det SVIGTEDE forsoeg — tynd wrapper om :func:`klassificer`. | [src](../../../core/runtime/db_agent_attempts.py#L117) |
| function | `cumulative_usage` | `(assignment_id)` | Samlet forbrug for et assignment paa tvaers af ALLE dets forsoeg — H4, 7/12-2026. | [src](../../../core/runtime/db_agent_attempts.py#L124) |
| function | `retry_admission` | `(assignment_id)` | Skal endnu et forsoeg i samme assignment vaere tilladt? — H4, 7/12-2026. | [src](../../../core/runtime/db_agent_attempts.py#L146) |
| function | `assignment_budget` | `(assignment_id)` | Er loftet naaet NU, mens det koerende forsoeg stadig arbejder? — H4, 7/12-2026. | [src](../../../core/runtime/db_agent_attempts.py#L177) |
| function | `_fence` | `(conn, assignment_id)` | Den koerende traads lease skal stadig vaere den gaeldende - tjekket INDE i transaktionen. | [src](../../../core/runtime/db_agent_attempts.py#L192) |
| function | `_luk_uden_genstart` | `(*, from_run_id, aarsag, reason)` | Luk forsoeget med den OBSERVEREDE aarsag — og opret INTET successor-run. | [src](../../../core/runtime/db_agent_attempts.py#L222) |
| function | `begin_failover_attempt` | `(*, from_run_id, decision, reason, kode=…, modelkald=…)` | Luk det svigtede forsoeg med en fejlpost og aabn det naeste (nyt ``run_id``, ``attempt_no`` + 1). | [src](../../../core/runtime/db_agent_attempts.py#L242) |
| function | `_write_failed_attempt_artifact` | `(*, agent_id, run_id, assignment_id, owner, reason, successor, attempt_no, kode=…, fase=…)` | ``result.json`` for det svigtede forsoeg, saa manifestet viser det. Bedste indsats: en manglende | [src](../../../core/runtime/db_agent_attempts.py#L349) |
| function | `live_run_id` | `(run_id)` | Foelg failover-kaeden fra ``run_id`` til det forsoeg der koerer nu. Et run der ikke er afloest af et | [src](../../../core/runtime/db_agent_attempts.py#L373) |
| function | `attempts_for_assignment` | `(assignment_id)` | — | [src](../../../core/runtime/db_agent_attempts.py#L393) |

## `core/runtime/db_agent_bridge.py`
_Varige bro-invocations for agenter paa et klient-target (agent-contract-v1 E, spec 8 + 8.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_bridge_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_bridge.py#L35) |
| function | `args_digest` | `(tool, args)` | — | [src](../../../core/runtime/db_agent_bridge.py#L66) |
| function | `_row` | `(r)` | — | [src](../../../core/runtime/db_agent_bridge.py#L71) |
| function | `get` | `(invocation_id)` | — | [src](../../../core/runtime/db_agent_bridge.py#L75) |
| function | `begin` | `(*, invocation_id, owner_user_id, origin_session_id, agent_id, assignment_id, run_id, client_id, tool, idem_class, args)` | Opret raekken i ``pending``. Samme id med samme argumenter returnerer den eksisterende; | [src](../../../core/runtime/db_agent_bridge.py#L80) |
| function | `mark_sent` | `(invocation_id)` | — | [src](../../../core/runtime/db_agent_bridge.py#L102) |
| function | `unmark_sent` | `(invocation_id)` | Sendingen lykkedes IKKE (intet forlod serveren): tilbage til ``pending`` og taellerne stemmer igen, | [src](../../../core/runtime/db_agent_bridge.py#L109) |
| function | `_clip` | `(value)` | — | [src](../../../core/runtime/db_agent_bridge.py#L118) |
| function | `finish` | `(invocation_id, *, ok, result=…, error=…)` | Klienten SVAREDE: udfaldet er kendt. Kun fra pending/sent/outcome_unknown (et sent svar efter | [src](../../../core/runtime/db_agent_bridge.py#L123) |
| function | `mark_unknown` | `(invocation_id, why)` | — | [src](../../../core/runtime/db_agent_bridge.py#L137) |
| function | `abort_unsent` | `(invocation_id, why)` | Intet forlod serveren (klienten var offline foer afsendelse): sikkert at afvise som fejlet. | [src](../../../core/runtime/db_agent_bridge.py#L146) |
| function | `unresolved_for_client` | `(owner_user_id, client_id)` | — | [src](../../../core/runtime/db_agent_bridge.py#L156) |
| function | `unknown_for_assignment` | `(assignment_id)` | — | [src](../../../core/runtime/db_agent_bridge.py#L163) |
| function | `apply_client_report` | `(*, owner_user_id, client_id, reports)` | Klientens egen status for kendte invocation-id'er ved reconnect. Kun raekker der hoerer til | [src](../../../core/runtime/db_agent_bridge.py#L169) |
| function | `human_resolve` | `(*, invocation_id, owner_user_id, executed, actor_user_id)` | Menneskelig afgoerelse af et uafgjort skrivende kald. Kun raekkens ejer. | [src](../../../core/runtime/db_agent_bridge.py#L207) |

## `core/runtime/db_agent_capacity.py`
_Atomic admission limits for contract agent assignments._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_external_owner` | `(owner_user_id)` | — | [src](../../../core/runtime/db_agent_capacity.py#L32) |
| function | `ensure_capacity_columns` | `(conn)` | — | [src](../../../core/runtime/db_agent_capacity.py#L36) |
| function | `assert_queue_capacity` | `(conn, *, parent_agent_id, owner_user_id=…)` | Refuse an additional queued assignment when a durable queue is full. | [src](../../../core/runtime/db_agent_capacity.py#L48) |
| function | `queue_status` | `(conn, *, parent_agent_id=…)` | Expose the same DB counters used by admission to Desk and operators. | [src](../../../core/runtime/db_agent_capacity.py#L78) |
| function | `mark_ready` | `(*, assignment_id)` | Publish a fully provisioned assignment to the worker scheduler. | [src](../../../core/runtime/db_agent_capacity.py#L91) |
| function | `claim_worker_slot` | `(*, assignment_id)` | Atomically claim one ready assignment under all three active caps. | [src](../../../core/runtime/db_agent_capacity.py#L103) |
| function | `ready_queue` | `(*, limit=…)` | Return ready IDs in FIFO order; callers still have to win the claim. | [src](../../../core/runtime/db_agent_capacity.py#L156) |
| function | `discard_unbound_agent` | `(*, agent_id)` | Undo a spawn whose atomic assignment admission lost a capacity race. | [src](../../../core/runtime/db_agent_capacity.py#L170) |
| function | `release_unstarted_claim` | `(*, assignment_id)` | Return a failed startup to the queue only before any run or lease began. | [src](../../../core/runtime/db_agent_capacity.py#L189) |

## `core/runtime/db_agent_contract.py`
_Leverance A af agent-contract-v1: assignment, run-binding og terminal outbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ContractError` | `` | Afvist kald med stabil kode, så adaptere kan svare entydigt. | [src](../../../core/runtime/db_agent_contract.py#L43) |
| method | `ContractError.__init__` | `(self, code, detail=…)` | — | [src](../../../core/runtime/db_agent_contract.py#L46) |
| function | `_add_columns` | `(conn, table, columns)` | — | [src](../../../core/runtime/db_agent_contract.py#L52) |
| function | `ensure_agent_contract_tables` | `(conn)` | Idempotent skema. Kalder `_ensure_agent_runtime_tables` først, så de | [src](../../../core/runtime/db_agent_contract.py#L63) |
| function | `_conn` | `()` | Ensure-én-gang-per-proces-og-DB: ellers koster hvert statusskifte 8 DDL-kald. | [src](../../../core/runtime/db_agent_contract.py#L219) |
| function | `_row` | `(r)` | — | [src](../../../core/runtime/db_agent_contract.py#L232) |
| function | `_require` | `(value, name)` | — | [src](../../../core/runtime/db_agent_contract.py#L236) |
| function | `_digest` | `(*parts)` | — | [src](../../../core/runtime/db_agent_contract.py#L243) |
| function | `mark_legacy_unscoped` | `()` | Gamle rækker uden ejer er allerede mærket via kolonne-default; denne | [src](../../../core/runtime/db_agent_contract.py#L249) |
| function | `accept_assignment` | `(*, agent_id, owner_user_id, origin_session_id, goal, parent_agent_id=…, parent_run_id=…, input_refs=…, expected_result=…, target=…, deadline_at=…, budget=…, created_by=…, operation=…, idempotency_key=…, request_digest=…)` | Accepter ét assignment atomisk sammen med dets første run. | [src](../../../core/runtime/db_agent_contract.py#L262) |
| function | `set_base_commit` | `(*, assignment_id, base_commit)` | Fastlaeg opgavens worktree-grundlag som en konkret SHA. | [src](../../../core/runtime/db_agent_contract.py#L398) |
| function | `_last_route` | `(conn, assignment_id)` | Den rute assignmentet VALGTE, og om det forsoeg faktisk startede. | [src](../../../core/runtime/db_agent_contract.py#L415) |
| function | `commit_terminal_outcome` | `(*, assignment_id, status, summary=…, error_code=…, error_phase=…, artifact_ref=…, last_run_id=…, artifact_error=…, only_from=…, kraev_sidste_run=…)` | Fastlæg assignmentets samlede udfald OG dets ene terminalbesked i SAMME | [src](../../../core/runtime/db_agent_contract.py#L460) |
| function | `_signal_feed` | `(assignment_id)` | Meld terminaludfaldet til Desks feed straks (G). Fejler det, tager supervisor-tikket det op - | [src](../../../core/runtime/db_agent_contract.py#L657) |
| function | `advance_delivery` | `(*, message_id, owner_user_id, to_status)` | Flyt en terminalbesked fremad i leveringskæden. Kun fremad, kun ejeren. | [src](../../../core/runtime/db_agent_contract.py#L668) |
| function | `release_stale_claims` | `(*, older_than_seconds=…)` | Frigiv claims hvis ejende tur døde før den kvitterede. | [src](../../../core/runtime/db_agent_contract.py#L696) |
| function | `list_pending_results` | `(*, owner_user_id, origin_session_id)` | Ubehandlede terminalbeskeder for NETOP denne ejer og session. | [src](../../../core/runtime/db_agent_contract.py#L732) |
| function | `ejer_former` | `(owner_user_id)` | (eget id, *verificerede aliaser) for samme kanoniske bruger. | [src](../../../core/runtime/db_agent_contract.py#L743) |
| function | `_ejer_aliaser_udover_eget` | `(owner_user_id)` | De verificerede aliaser af samme bruger — uden kaldets eget id. | [src](../../../core/runtime/db_agent_contract.py#L764) |
| function | `get_assignment` | `(*, assignment_id, owner_user_id)` | Ejerfiltreret opslag; en anden ejers assignment er `None`, ikke 403. | [src](../../../core/runtime/db_agent_contract.py#L770) |
| function | `worker_error_kode` | `(code)` | (error_code, error_phase) for en ``WorkerError``-kode — ellers ("", ""). | [src](../../../core/runtime/db_agent_contract.py#L859) |
| function | `bind_agent_owner` | `(*, agent_id, owner_user_id, owner_session_id)` | Stempl den autentificerede ejer paa agenten. Skriver kun naar agenten | [src](../../../core/runtime/db_agent_contract.py#L869) |
| function | `queued_contract_run` | `(agent_id)` | Id på det run accept_assignment forudoprettede og som endnu ikke er startet. | [src](../../../core/runtime/db_agent_contract.py#L881) |
| function | `adopt_run` | `(*, agent_id, run_id)` | Bind et nyoprettet run til agentens åbne assignment som næste forsøg. | [src](../../../core/runtime/db_agent_contract.py#L890) |
| function | `_infra_aarsag` | `(last_error)` | (kode, fase) for en kendt infrastruktur-aarsag — ellers ("", ""). | [src](../../../core/runtime/db_agent_contract.py#L938) |
| function | `_arvet_kode_skal_ryddes` | `(*, target, error_code, full)` | Skal en ARVET fejlkode ryddes, fordi assignmentet faktisk lykkedes? | [src](../../../core/runtime/db_agent_contract.py#L947) |
| function | `_run_fejlkode` | `(conn, assignment_id)` | (error_code, error_phase) fra det seneste run under assignmentet der HAR en kode. | [src](../../../core/runtime/db_agent_contract.py#L966) |
| function | `reclassify_terminal_outcome` | `(conn, assignment_id)` | Ret en GAETTET fase paa et allerede terminalt assignment. | [src](../../../core/runtime/db_agent_contract.py#L1001) |
| function | `partial_delivery_error` | `(*, full, registry_status, run_error_code=…, run_error_phase=…, last_error=…)` | (error_code, error_phase) for et terminalt udfald. | [src](../../../core/runtime/db_agent_contract.py#L1043) |
| function | `error_fra_exception` | `(exc, *, registry_status=…, full=…, last_error=…)` | (error_code, error_phase) for en vilkaarlig undtagelse fra agent-koerslen. | [src](../../../core/runtime/db_agent_contract.py#L1095) |
| function | `_agentens_tekst` | `(text)` | Agentens egne ord inde i markeringen — ikke runtime-præamblen. | [src](../../../core/runtime/db_agent_contract.py#L1130) |
| function | `_markering_grund` | `(text)` | Årsagen inde i markeringen: ``UFULDSTÆNDIG (<grund>) — agentens tekst:``. | [src](../../../core/runtime/db_agent_contract.py#L1141) |
| function | `_incomplete_kode` | `(text)` | (error_code, error_phase) for en ``UFULDSTÆNDIG``-markering — splittet på grunden. | [src](../../../core/runtime/db_agent_contract.py#L1160) |
| function | `decline_error` | `(*, text)` | (error_code, error_phase) naar agenten SELV melder at opgaven ikke kunne loeses. | [src](../../../core/runtime/db_agent_contract.py#L1305) |
| function | `latest_agent_reply` | `(conn, agent_id, *, run_id=…)` | Agentens seneste leverance til Jarvis — markeringen foretraekkes (26/10-2026). | [src](../../../core/runtime/db_agent_contract.py#L1356) |
| function | `settle_agent_status` | `(*, agent_id, registry_status)` | Kaldes når agentens registry-status bliver terminal. Fastlægger det åbne | [src](../../../core/runtime/db_agent_contract.py#L1419) |
| function | `claimed_result_run_ids` | `(*, owner_user_id, origin_session_id)` | Eksplicitte ejere af claims i ét ejer/session-scope. | [src](../../../core/runtime/db_agent_contract.py#L1601) |
| function | `requeue_claimed_results` | `(*, owner_user_id, origin_session_id, claimed_by_run_id)` | Frigiv claims ejet af ET run. Kvitterer ALDRIG deres payload. | [src](../../../core/runtime/db_agent_contract.py#L1612) |
| function | `claim_pending_results` | `(*, owner_user_id, origin_session_id, claiming_run_id=…)` | Atomisk claim: alle ubehandlede (accepted/delivered) terminalbeskeder for | [src](../../../core/runtime/db_agent_contract.py#L1635) |
| function | `find_assignment_by_key` | `(*, owner_user_id, origin_session_id, operation, idempotency_key)` | Findes der allerede et assignment for netop denne ejer/session/operation/noegle? | [src](../../../core/runtime/db_agent_contract.py#L1670) |
| function | `open_assignment_for_agent` | `(agent_id)` | — | [src](../../../core/runtime/db_agent_contract.py#L1681) |
| function | `count_open_assignments` | `(*, owner_user_id=…, parent_agent_id=…)` | Aabne assignments, globalt eller afgraenset til en ejer / en direkte parent. | [src](../../../core/runtime/db_agent_contract.py#L1687) |
| function | `set_lifecycle` | `(*, agent_id, owner_user_id, lifecycle_status)` | Agentens livstidsstatus (available/active/suspended/closing/closed). Kun ejeren, | [src](../../../core/runtime/db_agent_contract.py#L1700) |
| function | `discard_unstarted_assignment` | `(*, agent_id, owner_user_id)` | Fjern et assignment (og dets agent) der ALDRIG er startet: ingen terminalbesked, | [src](../../../core/runtime/db_agent_contract.py#L1714) |

## `core/runtime/db_agent_council.py`
_Raad paa agentmotoren (agent-contract-v1 F5, spec 5.1 + 7.1 om raad)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_council_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_council.py#L55) |
| function | `_view` | `(r)` | — | [src](../../../core/runtime/db_agent_council.py#L88) |
| function | `create` | `(*, owner_user_id, origin_session_id, parent_run_id, parent_agent_id, topic, facts, synthesis_role, budget_tokens, idempotency_key, council_id=…)` | — | [src](../../../core/runtime/db_agent_council.py#L96) |
| function | `get` | `(council_id, owner_user_id)` | Ejerfiltreret: et andet raad end ejerens er ``None``. | [src](../../../core/runtime/db_agent_council.py#L114) |
| function | `find_by_key` | `(owner_user_id, origin_session_id, key)` | — | [src](../../../core/runtime/db_agent_council.py#L120) |
| function | `set_members` | `(council_id, members)` | Gem medlemmerne og flyt raadet fra ``provisioning`` til ``gathering``. | [src](../../../core/runtime/db_agent_council.py#L128) |
| function | `transition` | `(council_id, *, frm, to, synthesis_assignment_id=…)` | Atomisk statusskifte; ``False`` hvis en anden supervisor allerede har flyttet raadet. | [src](../../../core/runtime/db_agent_council.py#L159) |
| function | `open_councils` | `()` | Alle raad en supervisor stadig skal kigge paa — bygget fra ``OPEN_STATUSES``. | [src](../../../core/runtime/db_agent_council.py#L178) |
| function | `_deadline_after` | `(seconds, *, now=…)` | ISO-tidsstempel ``seconds`` ude i fremtiden — taersklen for en aaben tilstand. | [src](../../../core/runtime/db_agent_council.py#L191) |
| function | `_parse_ts` | `(value)` | ISO-tidsstempel, eller ``None`` hvis det ikke kan laeses. | [src](../../../core/runtime/db_agent_council.py#L196) |
| function | `touch` | `(council_id)` | Markér at samlingen stadig arbejder. | [src](../../../core/runtime/db_agent_council.py#L205) |
| function | `is_stale_provisioning` | `(c, *, now=…)` | Er raekken efterladt i ``provisioning`` — oprettet, men aldrig samlet? | [src](../../../core/runtime/db_agent_council.py#L218) |
| function | `abandon_stale_provisioning` | `(council_id, *, now=…)` | Luk en forladt samling og FRIGIV dens idempotensnoegle. | [src](../../../core/runtime/db_agent_council.py#L241) |
| function | `release_key` | `(council_id)` | Frigiv idempotensnoeglen paa et raad der ikke blev samlet. | [src](../../../core/runtime/db_agent_council.py#L261) |
| function | `mark_wake_registered` | `(council_id)` | Stempl at parenten er vaekket for dette raad — saa det kun sker én gang. | [src](../../../core/runtime/db_agent_council.py#L273) |
| function | `expire_stalled` | `(*, now=…)` | Raad i en aaben tilstand forbi sin taerskel -> ``STALLED``. | [src](../../../core/runtime/db_agent_council.py#L281) |
| function | `require` | `(council_id, owner_user_id)` | — | [src](../../../core/runtime/db_agent_council.py#L317) |

## `core/runtime/db_agent_deadlines.py`
_Durable queue deadline for accepted contract assignments (§12.3)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_iso` | `(value)` | — | [src](../../../core/runtime/db_agent_deadlines.py#L14) |
| function | `ensure_deadline_columns` | `(conn)` | — | [src](../../../core/runtime/db_agent_deadlines.py#L18) |
| function | `initial_queue_deadline` | `(now=…)` | — | [src](../../../core/runtime/db_agent_deadlines.py#L55) |
| function | `extend_queue_deadline` | `(*, assignment_id, owner_user_id, until)` | An authenticated adapter may extend only its owner's still queued job. | [src](../../../core/runtime/db_agent_deadlines.py#L59) |
| function | `expire_due_queues` | `(*, now=…)` | Settle only still-queued jobs; a concurrent worker claim wins safely. | [src](../../../core/runtime/db_agent_deadlines.py#L88) |

## `core/runtime/db_agent_feed.py`
_Varige feed-referencer og signal-outbox for agenter (agent-contract-v1 G, spec 10)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_feed_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_feed.py#L38) |
| function | `ensure_refs` | `()` | Giv hver assignment og approval (med verificerbar ejer) sin reference. Idempotent. | [src](../../../core/runtime/db_agent_feed.py#L71) |
| function | `refs_for_owner` | `(owner_user_id)` | Ejerens referencer (aldrig en andens), nøglet paa (kind, id). | [src](../../../core/runtime/db_agent_feed.py#L89) |
| function | `_touch` | `(column, owner_user_id, ref_kind, ref_id, actor=…)` | — | [src](../../../core/runtime/db_agent_feed.py#L98) |
| function | `mark_read` | `(*, owner_user_id, ref_kind, ref_id)` | — | [src](../../../core/runtime/db_agent_feed.py#L119) |
| function | `acknowledge` | `(*, owner_user_id, ref_kind, ref_id)` | — | [src](../../../core/runtime/db_agent_feed.py#L123) |
| function | `_changed` | `()` | — | [src](../../../core/runtime/db_agent_feed.py#L127) |
| function | `signal_changes` | `(*, publish=…)` | Meld hver referenceændring til Desk og husk det. Mindst-en-gang: tilstanden noteres EFTER | [src](../../../core/runtime/db_agent_feed.py#L141) |

## `core/runtime/db_agent_fork.py`
_Varig kontekstbeslutning for et assignment: fresh/fork, valgt vej og omkostning (agent-contract-v1 G, spec 7.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_fork_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_fork.py#L20) |
| function | `record_fork` | `(*, assignment_id, agent_id, owner_user_id, origin_session_id, plan, conn=…)` | Gem planen (``agent_fork_policy.plan_context``) for assignmentet. | [src](../../../core/runtime/db_agent_fork.py#L56) |
| function | `get_fork` | `(*, assignment_id, owner_user_id, conn=…)` | Ejer-afgraenset opslag; en andens assignment er ``None``. | [src](../../../core/runtime/db_agent_fork.py#L88) |

## `core/runtime/db_agent_lease.py`
_Workerlease med stigende fencing-token + supervisor-genopretning (agent-contract-v1 C2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_lease_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_lease.py#L35) |
| function | `_iso` | `(dt)` | — | [src](../../../core/runtime/db_agent_lease.py#L50) |
| function | `_parse` | `(value)` | — | [src](../../../core/runtime/db_agent_lease.py#L54) |
| function | `_now` | `(now)` | — | [src](../../../core/runtime/db_agent_lease.py#L58) |
| function | `holder_identity` | `()` | — | [src](../../../core/runtime/db_agent_lease.py#L62) |
| function | `acquire` | `(*, assignment_id, holder, lease_seconds=…, now=…)` | Erhverv leasen og returner det nye fencing-token. ``LEASE_HELD`` hvis en anden har en levende. | [src](../../../core/runtime/db_agent_lease.py#L66) |
| function | `renew` | `(*, assignment_id, holder, token, lease_seconds=…, now=…)` | Forny. Kun den nuvaerende holder med det nuvaerende token, og kun foer udloeb: en worker | [src](../../../core/runtime/db_agent_lease.py#L93) |
| function | `is_current` | `(*, assignment_id, token, now=…)` | — | [src](../../../core/runtime/db_agent_lease.py#L107) |
| function | `agent_has_live_lease` | `(agent_id, *, now=…)` | Whether an open assignment for ``agent_id`` still has a valid lease. | [src](../../../core/runtime/db_agent_lease.py#L115) |
| function | `release` | `(*, assignment_id, holder, token)` | — | [src](../../../core/runtime/db_agent_lease.py#L132) |
| function | `current_assignment_id` | `()` | The fenced assignment in this worker, or empty outside an agent run. | [src](../../../core/runtime/db_agent_lease.py#L146) |
| function | `current_lease` | `()` | Leasen denne traad holder lige nu, eller ``None`` uden for en agent-koersel. | [src](../../../core/runtime/db_agent_lease.py#L154) |
| function | `scope_is_current` | `()` | Maa den NUVAERENDE tråd stadig skrive? Sandt uden scope (legacy-agenter), ellers kun | [src](../../../core/runtime/db_agent_lease.py#L178) |
| function | `_deadline_passed` | `(deadline_at)` | Tom = ingen frist. En frist der ikke kan laeses (eller mangler tidszone) behandles som | [src](../../../core/runtime/db_agent_lease.py#L197) |
| function | `write_denial` | `()` | Hvorfor den NUVAERENDE traad ikke maa skrive: ``LEASE_LOST``, ``DEADLINE_EXPIRED`` eller "". | [src](../../../core/runtime/db_agent_lease.py#L210) |
| function | `er_i_agent_koersel` | `()` | Er den nuvaerende traad inde i en agent-koersel? | [src](../../../core/runtime/db_agent_lease.py#L242) |
| function | `agent_koersel_marker` | `()` | Maerk traaden som «inde i en agent-koersel» — uafhaengigt af leasen. | [src](../../../core/runtime/db_agent_lease.py#L255) |
| function | `agent_lease_scope` | `(agent_id, *, lease_seconds=…, renew_seconds=…)` | Hold leasen for agentens aabne assignment mens blokken koerer. Uden et assignment | [src](../../../core/runtime/db_agent_lease.py#L265) |
| function | `_claim` | `(assignment_id, token, t)` | Overtag en udloebet lease med ét atomisk UPDATE. Kun den ene supervisor faar ``True``. | [src](../../../core/runtime/db_agent_lease.py#L310) |
| function | `reconcile_expired_leases` | `(*, now=…)` | Find udloebne leases, overtag hver med ét atomisk UPDATE og afgoer sikkert. | [src](../../../core/runtime/db_agent_lease.py#L320) |
| function | `close_orphan_runs` | `(conn, assignment_id, *, reason)` | Luk run-raekker der stadig staar aabne for et assignment der ikke laengere er det. | [src](../../../core/runtime/db_agent_lease.py#L342) |
| function | `close_stale_runs` | `(*, timeout_minutes=…, max_rows=…)` | Luk run-raekker der ikke laengere har nogen der ejer dem — periodisk fangst. | [src](../../../core/runtime/db_agent_lease.py#L371) |
| function | `_decide` | `(assignment_id, t)` | — | [src](../../../core/runtime/db_agent_lease.py#L433) |

## `core/runtime/db_agent_mandate.py`
_Durable, mechanically enforceable mandate for one agent assignment._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `MandateDelegationError` | `` | Fail-closed refusal for mandate chain / delegation bound violations. | [src](../../../core/runtime/db_agent_mandate.py#L39) |
| method | `MandateDelegationError.__init__` | `(self, code, message)` | — | [src](../../../core/runtime/db_agent_mandate.py#L46) |
| function | `_add_columns` | `(conn, table, columns)` | — | [src](../../../core/runtime/db_agent_mandate.py#L51) |
| function | `ensure_mandate_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_mandate.py#L62) |
| function | `_conn` | `()` | — | [src](../../../core/runtime/db_agent_mandate.py#L113) |
| function | `_parse_deadline` | `(value)` | — | [src](../../../core/runtime/db_agent_mandate.py#L121) |
| function | `_path_inside_roots` | `(value, roots)` | — | [src](../../../core/runtime/db_agent_mandate.py#L134) |
| function | `_roots_are_subset` | `(child_roots, parent_roots)` | — | [src](../../../core/runtime/db_agent_mandate.py#L146) |
| function | `_verify_backing_grant` | `(grant_id, *, now)` | — | [src](../../../core/runtime/db_agent_mandate.py#L154) |
| function | `_get_by_mandate_id_in_tx` | `(conn, mandate_id)` | — | [src](../../../core/runtime/db_agent_mandate.py#L164) |
| function | `_count_children_in_tx` | `(conn, mandate_id)` | — | [src](../../../core/runtime/db_agent_mandate.py#L172) |
| function | `_verify_chain_in_tx` | `(conn, mandate_id, *, now)` | Walk leaf -> root and validate every ancestor in the chain fail-closed. | [src](../../../core/runtime/db_agent_mandate.py#L180) |
| function | `_validate_delegation_in_tx` | `(conn, *, parent_mandate_id, child_mandate=…, requested_children=…, requested_max_depth=…, requested_max_fanout=…, now)` | — | [src](../../../core/runtime/db_agent_mandate.py#L256) |
| function | `record` | `(*, assignment_id, mandate)` | Persist one immutable mandate. A conflicting second value or invalid delegation is refused. | [src](../../../core/runtime/db_agent_mandate.py#L379) |
| function | `_decode` | `(row)` | — | [src](../../../core/runtime/db_agent_mandate.py#L494) |
| function | `get` | `(*, assignment_id)` | — | [src](../../../core/runtime/db_agent_mandate.py#L501) |
| function | `get_by_mandate_id` | `(*, mandate_id)` | — | [src](../../../core/runtime/db_agent_mandate.py#L508) |
| function | `get_for_agent` | `(*, agent_id)` | Return the mandate for ``agent_id``'s open assignment (or None if unbound/no mandate). | [src](../../../core/runtime/db_agent_mandate.py#L515) |
| function | `count_children` | `(*, mandate_id)` | — | [src](../../../core/runtime/db_agent_mandate.py#L530) |
| function | `verify_chain` | `(*, mandate_id, now=…)` | — | [src](../../../core/runtime/db_agent_mandate.py#L534) |
| function | `check_delegation` | `(*, parent_mandate_id, child_mandate=…, requested_children=…, requested_max_depth=…, requested_max_fanout=…, now=…)` | — | [src](../../../core/runtime/db_agent_mandate.py#L538) |
| function | `revoke` | `(*, mandate_id, reason=…)` | Atomically revoke ``mandate_id`` and all descendant mandates. | [src](../../../core/runtime/db_agent_mandate.py#L558) |
| function | `side_effect_exceeds` | `(actual, ceiling)` | — | [src](../../../core/runtime/db_agent_mandate.py#L600) |

## `core/runtime/db_agent_memory.py`
_Agentens EGEN erindring paa tvaers af assignments (agent-contract-v1 C4, spec 7.2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_memory_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_memory.py#L39) |
| function | `_clip` | `(value, limit)` | — | [src](../../../core/runtime/db_agent_memory.py#L98) |
| function | `project_summary` | `(assignment_id)` | Skriv resumeet for ét TERMINALT assignment. Idempotent (UNIQUE paa assignment). | [src](../../../core/runtime/db_agent_memory.py#L105) |
| function | `_agent_of` | `(conn, assignment_id)` | — | [src](../../../core/runtime/db_agent_memory.py#L150) |
| function | `retry_failed_projections` | `()` | Genopret: projicer igen for assignments hvor en fejl er registreret og stadig er aaben. | [src](../../../core/runtime/db_agent_memory.py#L160) |
| function | `_insert_note` | `(conn, *, owner, agent_id, content, author, source_assignment_id)` | Indsaet ny noteversion paa den MEDGIVNE forbindelse (kalderen ejer BEGIN IMMEDIATE/commit). | [src](../../../core/runtime/db_agent_memory.py#L176) |
| function | `write_note` | `(*, owner_user_id, agent_id, content, author, source_assignment_id=…)` | Skriv en NY version af agentens noter (den gamle bevares med aendringsspor). | [src](../../../core/runtime/db_agent_memory.py#L195) |
| function | `_agent_principal` | `(conn, agent_id)` | (ejer, aabent assignment) for en agent der maa bruge noteredskabet - ellers ``ContractError``. | [src](../../../core/runtime/db_agent_memory.py#L222) |
| function | `write_agent_note` | `(*, agent_id, content)` | Agenten skriver/retter sin EGEN note: ny version med forfatter ``agent:<id>``, kilde-assignment og | [src](../../../core/runtime/db_agent_memory.py#L239) |
| function | `read_agent_notes` | `(*, agent_id, history=…)` | Agentens egne noter: nyeste version i fuld laengde, eller (``history``) versionssporet uden indhold. | [src](../../../core/runtime/db_agent_memory.py#L268) |
| function | `grant_session_relation` | `(*, owner_user_id, agent_id, session_id, granted_by)` | Giv en anden session adgang til agentens gamle erindring. Kun agentens ejer, og kun | [src](../../../core/runtime/db_agent_memory.py#L290) |
| function | `recall` | `(*, owner_user_id, agent_id, session_id, budget_chars=…)` | Begraenset, kildeangivet uddrag af agentens EGEN erindring til netop denne session. | [src](../../../core/runtime/db_agent_memory.py#L314) |

## `core/runtime/db_agent_noop_gate.py`
_Porten for en 0-diff leverance: ét run, bekræftet udfald, positiv dom._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `afvisning_er_dommer_udfald` | `(afvist)` | — | [src](../../../core/runtime/db_agent_noop_gate.py#L22) |
| function | `afsluttende_run` | `(conn, assignment_id)` | Assignmentets sidste forsøg. Vælges ÉN gang pr. settlement. | [src](../../../core/runtime/db_agent_noop_gate.py#L26) |
| function | `noop_afvisning` | `(conn, *, assignment_id, run, full)` | Hvorfor dette 0-diff run IKKE er en leverance. Tom streng betyder godkendt. | [src](../../../core/runtime/db_agent_noop_gate.py#L37) |
| function | `_er_cli` | `(run, payload)` | — | [src](../../../core/runtime/db_agent_noop_gate.py#L97) |
| function | `_registry_provider` | `(run_id)` | — | [src](../../../core/runtime/db_agent_noop_gate.py#L104) |
| function | `_doem_native` | `(conn, assignment_id, run, payload, kald, tekst)` | Spørg den eksisterende dommer og gem dommen på runnet, så udfaldet bærer den. | [src](../../../core/runtime/db_agent_noop_gate.py#L113) |

## `core/runtime/db_agent_outcome_unknown.py`
_Tilstandsbesked ved ``outcome_unknown`` og dens afgoerelse (agent-contract-v1 G, spec 6, 9 og 12.2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_outcome_unknown_columns` | `(conn)` | — | [src](../../../core/runtime/db_agent_outcome_unknown.py#L34) |
| function | `notify_outcome_unknown` | `(conn, *, assignment_id, run_id, reason, open_tool_calls=…)` | Skriv tilstandsbeskeden i kalderens transaktion (samme commit som runnets skift til ``outcome_unknown``). | [src](../../../core/runtime/db_agent_outcome_unknown.py#L44) |
| function | `publish_outcome_unknown` | `(*, assignment_id, run_id, agent_id, owner_user_id)` | Live-signal til Desk (efter committet). Bedste indsats: DB-markeringen er sandheden. | [src](../../../core/runtime/db_agent_outcome_unknown.py#L72) |
| function | `is_blocked` | `(agent_id)` | Har agentens aabne assignment et uafklaret udfald? Saa maa den IKKE koeres igen (ingen automatisk retry af | [src](../../../core/runtime/db_agent_outcome_unknown.py#L83) |
| function | `list_unresolved` | `(*, owner_user_id)` | Ejerens uafgjorte ``outcome_unknown``-tilstande (Desk-projektion). Aldrig en andens. | [src](../../../core/runtime/db_agent_outcome_unknown.py#L94) |
| function | `resolve_outcome_unknown` | `(*, owner_user_id, assignment_id, outcome, decided_by, actor_kind, note=…)` | Afgoer et uafklaret udfald. Kun et menneske eller en verificering (``actor_kind``) og kun for ejerens egen | [src](../../../core/runtime/db_agent_outcome_unknown.py#L102) |

## `core/runtime/db_agent_route.py`
_Varig rute-proveniens for agenter (agent-contract-v1 D, spec 7.1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_route_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_route.py#L28) |
| function | `record_decision` | `(*, assignment_id, agent_id, owner_user_id, decision, attempt=…, conn=…)` | — | [src](../../../core/runtime/db_agent_route.py#L50) |
| function | `_view` | `(r)` | — | [src](../../../core/runtime/db_agent_route.py#L73) |
| function | `attempts_for_assignment` | `(assignment_id)` | — | [src](../../../core/runtime/db_agent_route.py#L83) |
| function | `latest_for_agent` | `(agent_id)` | Det SENESTE forsoeg for agentens senest oprettede assignment (None for en legacy-agent). | [src](../../../core/runtime/db_agent_route.py#L89) |
| function | `record_refusal` | `(*, owner_user_id, code, detail, stage, reasons=…, agent_id=…, requested_model=…, model_required=…, role=…, context_mode=…, parent_agent_id=…, parent_run_id=…, route=…, extra=…, conn=…)` | Gem en afvist dispatch-/aktiveringsbeslutning i ``agent_route_decisions`` uden et assignment. | [src](../../../core/runtime/db_agent_route.py#L98) |
| function | `get_decision` | `(decision_id)` | Slaa én rutebeslutning (accepteret eller afvist) op paa ``decision_id``. | [src](../../../core/runtime/db_agent_route.py#L165) |
| function | `recent_refusals` | `(*, owner_user_id=…, agent_id=…, code=…, limit=…)` | Seneste afviste dispatch-/aktiveringsbeslutninger, nyeste foerst. | [src](../../../core/runtime/db_agent_route.py#L173) |

## `core/runtime/db_agent_runtime.py`
_Persistence for Jarvis' agent + council runtime cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_agent_runtime_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_runtime.py#L18) |
| function | `create_agent_registry_entry` | `(*, agent_id, parent_agent_id=…, owner_agent_id=…, council_id=…, kind=…, role=…, goal=…, status=…, lane=…, provider=…, model=…, system_prompt=…, system_prompt_version=…, tool_policy=…, allowed_tools_json=…, persistent=…, ttl_seconds=…, schedule_json=…, next_wake_at=…, budget_tokens=…, tokens_burned=…, max_turns=…, turns_completed=…, failure_count=…, last_error=…, context_json=…, result_contract_json=…)` | Insert a new row into agent_registry and return the stored entry as a dict. | [src](../../../core/runtime/db_agent_runtime.py#L247) |
| function | `get_agent_registry_entry` | `(agent_id)` | Return the agent_registry row for agent_id as a dict, or None if not found. | [src](../../../core/runtime/db_agent_runtime.py#L333) |
| function | `update_agent_registry_entry` | `(agent_id, *, status=…, next_wake_at=…, schedule_json=…, tokens_burned_delta=…, max_turns=…, turns_completed_delta=…, failure_increment=…, last_error=…, completed_at=…, expired_at=…)` | Patch selected columns of one agent_registry row and return the updated dict. | [src](../../../core/runtime/db_agent_runtime.py#L346) |
| function | `list_agent_registry_entries` | `(*, status=…, include_completed=…, limit=…, read_only=…)` | Return agent_registry rows as dicts, newest-updated first, capped at limit. | [src](../../../core/runtime/db_agent_runtime.py#L437) |
| function | `create_agent_run` | `(*, run_id, agent_id, status=…, execution_mode=…, provider=…, model=…, input_summary=…, output_summary=…, input_payload_json=…, output_payload_json=…, started_at=…, finished_at=…, input_tokens=…, output_tokens=…, cost_usd=…, provider_status=…, failure_reason=…)` | Insert a new row into agent_runs and return the stored run as a dict. | [src](../../../core/runtime/db_agent_runtime.py#L468) |
| function | `get_agent_run` | `(run_id)` | Return the agent_runs row for run_id as a dict, or None if not found. | [src](../../../core/runtime/db_agent_runtime.py#L560) |
| function | `persisted_usage` | `(run_id)` | De tokens der ALLEREDE staar paa runnet — H4, 7/12-2026. | [src](../../../core/runtime/db_agent_runtime.py#L573) |
| function | `bump_agent_run_usage` | `(run_id, *, input_tokens, output_tokens, cost_usd)` | Skriv forbruget MONOTONT — en lavere sum maa aldrig overskrive en hoejere. | [src](../../../core/runtime/db_agent_runtime.py#L603) |
| function | `_terminal_outcome_for_run` | `(run_id)` | Assignmentets terminale udfald for runnet — ellers None (intet assignment, | [src](../../../core/runtime/db_agent_runtime.py#L650) |
| function | `update_agent_run` | `(run_id, *, status=…, output_summary=…, output_payload_json=…, started_at=…, finished_at=…, input_tokens=…, output_tokens=…, cost_usd=…, provider_status=…, failure_reason=…, error_code=…, error_phase=…, artifact_path=…)` | Patch selected columns of one agent_runs row and return the updated dict. | [src](../../../core/runtime/db_agent_runtime.py#L672) |
| function | `list_agent_runs` | `(*, agent_id=…, limit=…)` | Return agent_runs rows as dicts, newest-created first, capped at limit. | [src](../../../core/runtime/db_agent_runtime.py#L747) |
| function | `create_agent_message` | `(*, message_id, thread_id, run_id=…, council_id=…, agent_id=…, peer_agent_id=…, direction=…, role=…, content=…, kind=…)` | Insert a new row into agent_messages and return the stored message as a dict. | [src](../../../core/runtime/db_agent_runtime.py#L765) |
| function | `get_agent_message` | `(message_id)` | Return the agent_messages row for message_id as a dict, or None if not found. | [src](../../../core/runtime/db_agent_runtime.py#L812) |
| function | `list_agent_messages` | `(*, thread_id=…, run_id=…, council_id=…, agent_id=…, limit=…, tail=…, since=…, kinds=…)` | Return agent_messages rows as dicts, oldest-created first, capped at limit. | [src](../../../core/runtime/db_agent_runtime.py#L825) |
| function | `create_agent_tool_call` | `(*, tool_call_id, run_id, agent_id, tool_name, status=…, arguments_json=…, result_preview=…, started_at=…, finished_at=…)` | Insert a new row into agent_tool_calls and return the stored call as a dict. | [src](../../../core/runtime/db_agent_runtime.py#L882) |
| function | `get_agent_tool_call` | `(tool_call_id)` | Return the agent_tool_calls row for tool_call_id as a dict, or None if not found. | [src](../../../core/runtime/db_agent_runtime.py#L930) |
| function | `list_agent_tool_calls` | `(*, run_id=…, agent_id=…, limit=…)` | Return agent_tool_calls rows as dicts, newest-created first, capped at limit. | [src](../../../core/runtime/db_agent_runtime.py#L943) |
| function | `create_agent_schedule` | `(*, schedule_id, agent_id, schedule_kind=…, schedule_expr=…, next_fire_at=…, last_fire_at=…, missed_run_policy=…, active=…)` | Upsert a row in agent_schedules by schedule_id and return the stored dict. | [src](../../../core/runtime/db_agent_runtime.py#L965) |
| function | `get_agent_schedule` | `(schedule_id)` | Return the agent_schedules row for schedule_id as a dict, or None if not found. | [src](../../../core/runtime/db_agent_runtime.py#L1019) |
| function | `update_agent_schedule` | `(schedule_id, *, schedule_expr=…, next_fire_at=…, last_fire_at=…, active=…)` | Patch selected columns of one agent_schedules row and return the updated dict. | [src](../../../core/runtime/db_agent_runtime.py#L1032) |
| function | `list_agent_schedules` | `(*, agent_id=…, active_only=…, due_before=…, limit=…)` | Return agent_schedules rows as dicts, ordered by next_fire_at then created_at. | [src](../../../core/runtime/db_agent_runtime.py#L1071) |
| function | `create_council_session` | `(*, council_id, owner_agent_id=…, topic=…, status=…, mode=…, summary=…)` | Insert a new row into council_sessions and return the stored session as a dict. | [src](../../../core/runtime/db_agent_runtime.py#L1096) |
| function | `get_council_session` | `(council_id)` | Return the council_sessions row for council_id as a dict, or None if not found. | [src](../../../core/runtime/db_agent_runtime.py#L1128) |
| function | `update_council_session` | `(council_id, *, status=…, summary=…, finished_at=…)` | Patch selected columns of one council_sessions row and return the updated dict. | [src](../../../core/runtime/db_agent_runtime.py#L1147) |
| function | `list_council_sessions` | `(limit=…, *, statuses=…)` | Return council_sessions rows as dicts, newest-updated first, capped at limit. | [src](../../../core/runtime/db_agent_runtime.py#L1191) |
| function | `add_council_member` | `(*, council_id, agent_id, role, position_summary=…, vote=…, confidence=…)` | Upsert a council member by (council_id, agent_id) and return the stored dict. | [src](../../../core/runtime/db_agent_runtime.py#L1218) |
| function | `update_council_member` | `(*, council_id, agent_id, position_summary=…, vote=…, confidence=…)` | Patch a council member's position/vote/confidence by (council_id, agent_id). | [src](../../../core/runtime/db_agent_runtime.py#L1254) |
| function | `get_council_member` | `(*, council_id, agent_id)` | Return the council_members row for (council_id, agent_id) as a dict, or None. | [src](../../../core/runtime/db_agent_runtime.py#L1292) |
| function | `list_council_members` | `(*, council_id)` | Return all council_members rows for council_id as dicts, oldest-created first. | [src](../../../core/runtime/db_agent_runtime.py#L1305) |
| function | `_agent_registry_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_agent_runtime.py#L1319) |
| function | `_json_or_empty` | `(raa)` | — | [src](../../../core/runtime/db_agent_runtime.py#L1363) |
| function | `_agent_run_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_agent_runtime.py#L1372) |
| function | `_agent_message_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_agent_runtime.py#L1412) |
| function | `_agent_tool_call_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_agent_runtime.py#L1428) |
| function | `_agent_schedule_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_agent_runtime.py#L1443) |
| function | `_council_session_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_agent_runtime.py#L1458) |
| function | `_council_member_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_agent_runtime.py#L1475) |

## `core/runtime/db_agent_wait.py`
_Ventekontrakter og brugerstop-spaerre for agent-contract-v1 (B2, §6)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_wait_tables` | `(conn)` | — | [src](../../../core/runtime/db_agent_wait.py#L30) |
| function | `_satisfied` | `(conn, ids, condition)` | — | [src](../../../core/runtime/db_agent_wait.py#L66) |
| function | `_fire_if_satisfied` | `(conn, c)` | — | [src](../../../core/runtime/db_agent_wait.py#L75) |
| function | `evaluate_in_tx` | `(conn, assignment_id)` | Koeres i terminalcommittets transaktion. Returnerer de kontrakter der blev | [src](../../../core/runtime/db_agent_wait.py#L92) |
| function | `register_wait` | `(*, owner_user_id, origin_session_id, parent_run_id, assignment_ids, condition=…)` | Registrer hvad parenten venter paa. Hver assignment skal tilhoere samme | [src](../../../core/runtime/db_agent_wait.py#L103) |
| function | `get_contract` | `(contract_id)` | — | [src](../../../core/runtime/db_agent_wait.py#L156) |
| function | `materialize_pending_wakes` | `()` | Stage verified wait wakes with immutable M1 binding and register via | [src](../../../core/runtime/db_agent_wait.py#L161) |
| function | `_stop_reason` | `(conn, run_id)` | — | [src](../../../core/runtime/db_agent_wait.py#L190) |
| function | `run_is_stopped` | `(run_id, *, conn=…)` | Use the durable cancellation marker for child admission as well as wakes. | [src](../../../core/runtime/db_agent_wait.py#L204) |
| function | `agent_parent_stopped` | `(agent_id)` | Is the agent's open assignment under a cancelled run lineage? Fail-open to False. | [src](../../../core/runtime/db_agent_wait.py#L209) |
| function | `block_wakes_for_run` | `(*, run_id, reason=…)` | Manuelt brugerstop af parentens run: skriv markoeren FOER afbrydelsen, | [src](../../../core/runtime/db_agent_wait.py#L223) |

## `core/runtime/db_anomalies.py`
_Central-anomalier — persistent register over UDEFINEREDE fejl Centralen ikke selv har_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_anomalies_table` | `(conn)` | — | [src](../../../core/runtime/db_anomalies.py#L22) |
| function | `record_anomaly_signature` | `(*, signature, category, importance, source, sample, location=…)` | UPSERT en anomali-signatur. Returnerer True hvis det er FØRSTE gang (ny fejl-type | [src](../../../core/runtime/db_anomalies.py#L77) |
| function | `list_anomalies` | `(*, limit=…, unresolved_only=…, min_importance=…, exclude_known=…)` | Læs anomalier (nyeste først). `exclude_known=True` (default) filtrerer promoverede | [src](../../../core/runtime/db_anomalies.py#L134) |
| function | `resolve_anomaly` | `(signature)` | Markér én anomali-signatur som håndteret (forsvinder fra det live register). Selv-sikker. | [src](../../../core/runtime/db_anomalies.py#L169) |
| function | `anomaly_counts` | `(*, active_window_hours=…)` | Hurtig optælling pr. importance (til realtime-panelet). Selv-sikker. | [src](../../../core/runtime/db_anomalies.py#L188) |
| function | `_within_hours` | `(iso_ts, hours)` | True hvis iso_ts ligger inden for de seneste `hours` timer. Self-safe → False. | [src](../../../core/runtime/db_anomalies.py#L232) |
| function | `promote_to_known` | `(*, signature, count, first_seen, importance=…, category=…, auto_threshold=…, auto_window_hours=…, force=…)` | Promovér en anomali-signatur til 'kendt signal' hvis tærskel nået. Self-safe. | [src](../../../core/runtime/db_anomalies.py#L242) |
| function | `route_anomaly_to_nerve` | `(*, signature, cluster, nerve, action=…, notes=…, promoted_by=…)` | Knyt én anomali-signatur til en nerve (manuel routing). Sætter known_signal=1 + | [src](../../../core/runtime/db_anomalies.py#L290) |
| function | `get_known_signal` | `(signature)` | Slå en signatur op i known_anomaly_signals. Returnerer {cluster, nerve, action} | [src](../../../core/runtime/db_anomalies.py#L322) |
| function | `bump_known_signal_count` | `(signature)` | Tæl en ny forekomst af et allerede-kendt signal (uden at vise det som anomali). Self-safe. | [src](../../../core/runtime/db_anomalies.py#L339) |
| function | `list_known_signals` | `(*, limit=…)` | Liste over promoverede 'kendte signaler' (nyeste først). Self-sikker → []. | [src](../../../core/runtime/db_anomalies.py#L354) |
| function | `depromote_known_signal` | `(signature)` | Angre en promotion: slet known_anomaly_signals-rækken + sæt known_signal=0 i | [src](../../../core/runtime/db_anomalies.py#L375) |

## `core/runtime/db_api_connections.py`
_API-forbindelses-nerve — persistent, GDPR-bundet metadata om hvem/hvad der rammer API'et._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_tables` | `(conn)` | — | [src](../../../core/runtime/db_api_connections.py#L33) |
| function | `flush_records` | `(presence_deltas, log_rows)` | Batch-skriv: UPSERT presence-aggregater + INSERT detalje-log. Én DB-tur. Self-safe. | [src](../../../core/runtime/db_api_connections.py#L70) |
| function | `anonymize_and_prune` | `(*, retention_hours=…, delete_days=…)` | GDPR-retention: trunkér fuld IP → /24 i log-rækker ældre end retention_hours, slet | [src](../../../core/runtime/db_api_connections.py#L123) |
| function | `anonymize_ip` | `(ip)` | Trunkér til /24 (ipv4) eller /64 (ipv6). GDPR-anonymisering — beholder subnet, taber vært. | [src](../../../core/runtime/db_api_connections.py#L164) |
| function | `read_presence` | `(*, active_within_s=…, limit=…)` | Presence-view: forbindelser set for nylig. active=set inden for active_within_s. Self-safe. | [src](../../../core/runtime/db_api_connections.py#L178) |
| function | `read_recent_errors` | `(*, limit=…)` | Seneste fejl-requests (status ≥ 400) til fejl-sporing. Self-safe. | [src](../../../core/runtime/db_api_connections.py#L201) |

## `core/runtime/db_approval_bridge.py`
_Godkendelses-broen — én beslutning, bundet til ÉT kald, brugt ÉN gang._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ApprovalRefused` | `` | Overtagelsen blev nægtet. Beskeden siger hvorfor. | [src](../../../core/runtime/db_approval_bridge.py#L89) |
| function | `invocation_digest` | `(tool_name, arguments)` | Digest over DET KALD der blev sagt ja til. | [src](../../../core/runtime/db_approval_bridge.py#L93) |
| function | `_ensure` | `(conn)` | — | [src](../../../core/runtime/db_approval_bridge.py#L111) |
| function | `_nu` | `()` | — | [src](../../../core/runtime/db_approval_bridge.py#L149) |
| function | `request` | `(approval_id, *, tool_name, arguments, run_id=…, session_id=…, ttl_s=…)` | Bed om en godkendelse. Gemmer digesten over kaldet. Returnerer digesten. | [src](../../../core/runtime/db_approval_bridge.py#L153) |
| function | `prepare` | `(invocation_id, *, tool_name, arguments, run_id=…, session_id=…, ttl_s=…)` | Registrér en invokation der IKKE kraever godkendelse. | [src](../../../core/runtime/db_approval_bridge.py#L176) |
| function | `decide` | `(approval_id, *, approved, detail=…)` | Mennesket har klikket. Flytter `pending` → `approved`/`denied`. | [src](../../../core/runtime/db_approval_bridge.py#L209) |
| function | `claim` | `(approval_id, *, tool_name, arguments)` | Overtag godkendelsen OG commit `dispatching` — i ÉN sætning. | [src](../../../core/runtime/db_approval_bridge.py#L226) |
| function | `_varsl_samtalen` | `(approval_id)` | Skriv udfaldet ind i samtalens historik — KUN når det ikke gik godt. | [src](../../../core/runtime/db_approval_bridge.py#L279) |
| function | `settle` | `(approval_id, *, ok, detail=…)` | Afslut efter afsendelsen. `dispatching` → `completed`/`failed`. | [src](../../../core/runtime/db_approval_bridge.py#L331) |
| function | `abandon` | `(approval_id, *, detail=…)` | Runnet døde. Sig HVAD vi ved — ikke hvad vi håber. | [src](../../../core/runtime/db_approval_bridge.py#L349) |
| function | `state` | `(approval_id)` | — | [src](../../../core/runtime/db_approval_bridge.py#L381) |
| function | `expire_stale` | `(now=…)` | Marker udløbne, ikke-besluttede godkendelser. Rører ALDRIG `dispatching`: | [src](../../../core/runtime/db_approval_bridge.py#L397) |
| function | `abandon_orphaned_dispatching` | `(now=…, *, older_than_s=…)` | Afslut `dispatching`-poster hvis afsender er vaek. → `outcome_unknown`. | [src](../../../core/runtime/db_approval_bridge.py#L416) |
| function | `abandon_run` | `(run_id, *, detail=…)` | Opgiv ALLE uafklarede poster for et doedt run — K6. | [src](../../../core/runtime/db_approval_bridge.py#L451) |
| function | `prior_unknown_outcome` | `(tool_name, arguments)` | Har PRAECIS dette kald allerede efterladt et ukendt udfald? | [src](../../../core/runtime/db_approval_bridge.py#L481) |
| function | `_ensure_send_dedup` | `(conn)` | — | [src](../../../core/runtime/db_approval_bridge.py#L526) |
| function | `send_dedup_key` | `(tool_name, arguments)` | Noeglen for «det samme send». Samme form som `invocation_digest`. | [src](../../../core/runtime/db_approval_bridge.py#L541) |
| function | `allerede_sendt` | `(tool_name, arguments, *, vindue_minutter=…)` | Er PRAECIS dette send allerede gennemfoert inden for vinduet? | [src](../../../core/runtime/db_approval_bridge.py#L546) |
| function | `registrer_send` | `(tool_name, arguments, *, message_id=…)` | Skriv at dette send gik ud. Returnerer noeglen. | [src](../../../core/runtime/db_approval_bridge.py#L571) |

## `core/runtime/db_artifact_index.py`
_Artefakter: de filer Jarvis har skrevet og rettet i en mappe, paa tvaers af samtaler._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_linjer` | `(s)` | — | [src](../../../core/runtime/db_artifact_index.py#L39) |
| function | `_diff` | `(navn, inp)` | (tilfoejet, fjernet) ud af kaldets argumenter — samme regel som desk. | [src](../../../core/runtime/db_artifact_index.py#L46) |
| function | `_rod` | `(root)` | Navngivne server-roedder → sti. Alt andet bruges som det er. | [src](../../../core/runtime/db_artifact_index.py#L64) |
| function | `_under` | `(sti, rod)` | — | [src](../../../core/runtime/db_artifact_index.py#L79) |
| function | `list_artifacts` | `(root, *, limit=…)` | Filer Jarvis har rørt under `root`, nyeste først, én raekke pr. fil. | [src](../../../core/runtime/db_artifact_index.py#L83) |

## `core/runtime/db_autonomy.py`
_Autonomy-proposals — niveau-2 autonomi: pending forslag fra Jarvis der afventer_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_autonomy_proposals_table` | `(conn)` | Pending proposals from Jarvis awaiting Bjørn approval. | [src](../../../core/runtime/db_autonomy.py#L21) |
| function | `_autonomy_proposal_from_row` | `(row)` | — | [src](../../../core/runtime/db_autonomy.py#L65) |
| function | `create_autonomy_proposal` | `(*, proposal_id, kind, title, rationale=…, payload=…, created_by=…, session_id=…, run_id=…, tick_id=…, canonical_key=…)` | — | [src](../../../core/runtime/db_autonomy.py#L82) |
| function | `list_autonomy_proposals` | `(*, status=…, kind=…, limit=…)` | — | [src](../../../core/runtime/db_autonomy.py#L123) |
| function | `get_autonomy_proposal` | `(proposal_id)` | — | [src](../../../core/runtime/db_autonomy.py#L152) |
| function | `resolve_autonomy_proposal` | `(proposal_id, *, status, resolved_by=…, resolution_note=…, execution_result=…)` | — | [src](../../../core/runtime/db_autonomy.py#L163) |

## `core/runtime/db_bounded_action.py`
_Persistence for the `bounded_action_continuity_state` table._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_bounded_action_tables` | `(conn)` | — | [src](../../../core/runtime/db_bounded_action.py#L13) |
| function | `_bounded_action_continuity_state_from_row` | `(row)` | — | [src](../../../core/runtime/db_bounded_action.py#L41) |
| function | `get_bounded_action_continuity_state` | `()` | — | [src](../../../core/runtime/db_bounded_action.py#L72) |
| function | `upsert_bounded_action_continuity_state` | `(*, active, kind, continuity_id, action_continuity_state, last_action_type, last_action_target, last_action_summary, last_action_outcome, last_action_at, action_mode, read_only, mutation_permitted, followup_state, followup_hint, post_action_understanding, post_action_concern, confidence, source_contributors, boundary, updated_at, source)` | — | [src](../../../core/runtime/db_bounded_action.py#L105) |

## `core/runtime/db_cadence_journal.py`
_Kadence-beslutningsjournal — hvorfor en producer IKKE kørte._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `reason_code_for` | `(*, status, reason)` | Udled den stabile årsags-kode af (status, formateret reason). | [src](../../../core/runtime/db_cadence_journal.py#L94) |
| function | `_ensure_cadence_decisions_table` | `(conn)` | — | [src](../../../core/runtime/db_cadence_journal.py#L111) |
| function | `record_cadence_decisions` | `(decisions, *, tick_id, dispatch_budget=…, now=…)` | Skriv ét tiks beslutninger. Returnerer antal rækker der blev berørt. | [src](../../../core/runtime/db_cadence_journal.py#L144) |
| function | `recent_cadence_decisions` | `(*, producer=…, open_only=…, limit=…)` | Læs journalen — nyeste først. Tom liste ved fejl (selv-sikker). | [src](../../../core/runtime/db_cadence_journal.py#L234) |
| function | `prune_cadence_decisions` | `(*, retention_days=…, max_rows=…, now=…)` | Retention: slet GAMLE LUKKEDE poster, og håndhæv rækkeloftet. | [src](../../../core/runtime/db_cadence_journal.py#L270) |

## `core/runtime/db_capability.py`
_Persistence for the `capability_invocations` table._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_capability_tables` | `(conn)` | — | [src](../../../core/runtime/db_capability.py#L14) |
| function | `recent_capability_invocations` | `(limit=…)` | — | [src](../../../core/runtime/db_capability.py#L38) |
| function | `_ensure_capability_invocation_approval_columns` | `(conn)` | — | [src](../../../core/runtime/db_capability.py#L86) |

## `core/runtime/db_capability_approval.py`
_Capability approval + approval feedback CRUD._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `capability_approval_stale_seconds` | `()` | — | [src](../../../core/runtime/db_capability_approval.py#L30) |
| function | `capability_approval_request_is_stale` | `(request, *, reference_now=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L38) |
| function | `capability_approval_envelope_fingerprint` | `(request)` | — | [src](../../../core/runtime/db_capability_approval.py#L55) |
| function | `_approval_user_scope` | `(*, user_id, include_unassigned)` | — | [src](../../../core/runtime/db_capability_approval.py#L69) |
| function | `recent_capability_approval_requests` | `(limit=…, *, user_id, include_unassigned=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L85) |
| function | `get_capability_approval_request` | `(request_id, *, user_id, include_unassigned=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L132) |
| function | `approve_capability_approval_request` | `(request_id, *, approved_at, user_id, include_unassigned=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L179) |
| function | `record_capability_approval_request_execution` | `(request_id, *, executed_at, invocation_status, invocation_execution_mode, user_id, include_unassigned=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L247) |
| function | `claim_capability_approval_request_execution` | `(request_id, *, approved_at, user_id, include_unassigned=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L315) |
| function | `complete_capability_approval_request_execution` | `(request_id, *, executed_at, invocation_status, invocation_execution_mode, execution_result_json, user_id, include_unassigned=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L386) |
| function | `expire_stale_capability_approval_requests` | `(*, now=…, limit=…)` | Giv forældede, uafviklede kort deres terminale tilstand. Selv-sikker. | [src](../../../core/runtime/db_capability_approval.py#L427) |
| function | `_capability_approval_request_from_row` | `(row, *, status=…, approved_at=…, executed=…, executed_at=…, invocation_status=…, invocation_execution_mode=…, execution_result_json=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L486) |
| function | `_ensure_capability_approval_request_columns` | `(conn)` | — | [src](../../../core/runtime/db_capability_approval.py#L545) |
| function | `latest_capability_approval_request` | `(*, execution_mode=…, include_executed=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L571) |
| function | `latest_approved_capability_approval_request` | `(*, execution_mode=…, capability_id=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L624) |
| function | `insert_approval_feedback` | `(*, recorded_at, intent_key, approval_state, approval_source, tool_name=…, resolution_reason=…, resolution_message=…, session_id=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L678) |
| function | `list_approval_feedback` | `(limit=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L756) |
| function | `approval_feedback_stats_by_tool` | `(days=…)` | — | [src](../../../core/runtime/db_capability_approval.py#L771) |
| function | `count_approval_feedback` | `()` | — | [src](../../../core/runtime/db_capability_approval.py#L801) |
| function | `_approval_feedback_from_row` | `(row)` | — | [src](../../../core/runtime/db_capability_approval.py#L809) |

## `core/runtime/db_central_incidents.py`
_Central-incidents — persistent log af det Den Intelligente Central GRIBER._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_central_incidents_table` | `(conn)` | — | [src](../../../core/runtime/db_central_incidents.py#L21) |
| function | `record_central_incident` | `(*, cluster, nerve, kind, severity=…, message=…, run_id=…, session_id=…, dedup=…, ts=…, event_id=…)` | Persistér én incident. Returnerer row-id (eller None ved fejl/dedup). Selv-sikker. | [src](../../../core/runtime/db_central_incidents.py#L60) |
| function | `bump_open_incident` | `(*, cluster, nerve, run_id=…, session_id=…, note=…)` | Refresh den STÅENDE åbne incident for (cluster, nerve) i stedet for at dedup'e | [src](../../../core/runtime/db_central_incidents.py#L128) |
| function | `list_central_incidents` | `(*, limit=…, unresolved_only=…, min_severity=…)` | Læs incidents (nyeste først). Claude poller denne. Selv-sikker → [] ved fejl. | [src](../../../core/runtime/db_central_incidents.py#L174) |
| function | `resolve_central_incident` | `(incident_id)` | Markér en incident som håndteret. Selv-sikker. | [src](../../../core/runtime/db_central_incidents.py#L212) |
| function | `resolve_central_incidents` | `(*, cluster, nerve)` | Auto-resolve ALLE uløste incidents for én (cluster, nerve). Returnerer antal lukkede. | [src](../../../core/runtime/db_central_incidents.py#L225) |
| function | `expire_gate_enforce_incidents` | `(*, older_than_hours=…)` | Auto-luk ULØSTE governance-hændelser (kind='gate_enforce', severity != 'severe') ældre | [src](../../../core/runtime/db_central_incidents.py#L244) |
| function | `expire_stale_incidents` | `(*, older_than_hours=…)` | Auto-luk ULØSTE incidents (severity <> 'severe') der ikke er SET i vinduet. | [src](../../../core/runtime/db_central_incidents.py#L275) |
| function | `expire_run_bound_incidents` | `()` | Luk ULØSTE incidents hvis RUN er terminalt — en HÆNDELSE, ikke en timer. | [src](../../../core/runtime/db_central_incidents.py#L307) |
| function | `expire_orphan_incidents` | `(*, older_than_hours=…)` | Luk ULØSTE incidents UDEN run-tilknytning der er ældre end vinduet. Selv-sikker → 0. | [src](../../../core/runtime/db_central_incidents.py#L338) |
| function | `has_unresolved_message` | `(*, cluster, nerve, message, within_seconds=…)` | True hvis en uløst incident med SAMME besked allerede findes inden for tidsvinduet. | [src](../../../core/runtime/db_central_incidents.py#L366) |
| function | `count_unresolved` | `(*, min_severity=…, exclude_nerve=…)` | Antal uhåndterede incidents (til hurtig live-status). Selv-sikker → 0. | [src](../../../core/runtime/db_central_incidents.py#L392) |
| function | `count_open_incidents` | `()` | Antal ULØSTE incidents, opdelt — talt i DB, ikke i en klippet liste. | [src](../../../core/runtime/db_central_incidents.py#L421) |
| function | `has_open_incident` | `(*, cluster, nerve)` | True hvis der allerede findes en uløst incident for (cluster, nerve). Selv-sikker. | [src](../../../core/runtime/db_central_incidents.py#L455) |

## `core/runtime/db_chat_rewind.py`
_Spol en samtale tilbage — og fortryd det, indtil næste besked._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RewindFejl` | `` | En tilbagespoling eller fortrydelse der ikke kan lade sig gøre — med en | [src](../../../core/runtime/db_chat_rewind.py#L43) |
| method | `RewindFejl.__init__` | `(self, besked, kode=…)` | — | [src](../../../core/runtime/db_chat_rewind.py#L47) |
| function | `_kolonner` | `(conn, tabel)` | — | [src](../../../core/runtime/db_chat_rewind.py#L52) |
| function | `_sikr_arkiv` | `(conn)` | Arkivet har chat_messages' kolonner plus rewind_id/rewound_at. | [src](../../../core/runtime/db_chat_rewind.py#L56) |
| function | `_koerer` | `(session_id)` | Kører der et svar i samtalen lige nu? Samme kilder som /chat/active-runs. | [src](../../../core/runtime/db_chat_rewind.py#L77) |
| function | `spol_tilbage` | `(session_id, message_id)` | Fjern `message_id` (en bruger-besked) og alt efter den fra samtalen. | [src](../../../core/runtime/db_chat_rewind.py#L93) |
| function | `fortryd` | `(session_id, rewind_id)` | Læg beskederne fra en tilbagespoling tilbage — hvis der ikke er skrevet siden. | [src](../../../core/runtime/db_chat_rewind.py#L132) |

## `core/runtime/db_cheap_lane_control.py`
_Durable observability storage for the Cheap Lane control center._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_bounded_json` | `(value, *, max_bytes=…)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L20) |
| function | `_encode_candidates` | `(candidates)` | Store full route evidence compactly in the existing TEXT column. | [src](../../../core/runtime/db_cheap_lane_control.py#L27) |
| function | `_decode_json` | `(value, fallback)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L36) |
| function | `_ensure_control_schema` | `(conn)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L52) |
| function | `record_route_decision` | `(*, correlation_id, task_kind, daemon, candidates, selected_slot_id, selection_reason)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L143) |
| function | `get_route_decision` | `(route_decision_id)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L205) |
| function | `record_quota_observation` | `(*, provider, auth_profile, period, unit, limit, remaining, reset_at, observed_at=…)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L219) |
| function | `list_quota_observations` | `(*, provider=…, auth_profile=…, limit=…)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L254) |
| function | `record_cheap_lane_audit` | `(*, actor, action, target, reason, before, after, result, correlation_id=…)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L283) |
| function | `finalize_cheap_lane_audit` | `(audit_id, *, after, result, error_code=…)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L323) |
| function | `list_cheap_lane_audit` | `(*, limit=…)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L353) |
| function | `record_redacted_payload` | `(*, invocation_id, prompt, response, status, expires_at)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L371) |
| function | `_encode_cursor` | `(created_at, row_id)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L410) |
| function | `_decode_cursor` | `(cursor)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L415) |
| function | `_invocation_row` | `(row)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L432) |
| function | `list_cheap_lane_invocations` | `(*, since, until=…, provider=…, model=…, auth_profile=…, daemon=…, status=…, error_class=…, correlation_id=…, query=…, cursor=…, limit=…)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L436) |
| function | `get_cheap_lane_invocation_detail` | `(invocation_id)` | — | [src](../../../core/runtime/db_cheap_lane_control.py#L501) |

## `core/runtime/db_cheap_provider.py`
_Persistence for the cheap-provider runtime-state + invocation cluster._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_invocation_schema` | `(conn)` | — | [src](../../../core/runtime/db_cheap_provider.py#L43) |
| function | `_create_invocation_schema` | `(conn)` | — | [src](../../../core/runtime/db_cheap_provider.py#L52) |
| function | `upsert_cheap_provider_runtime_state` | `(*, provider, model=…, lane=…, status=…, auth_ready=…, quota_limited=…, cooldown_until=…, last_error_code=…, last_error_message=…, last_success_at=…, last_failure_at=…, metadata_json=…)` | — | [src](../../../core/runtime/db_cheap_provider.py#L110) |
| function | `get_cheap_provider_runtime_state` | `(*, provider, model=…, lane=…)` | — | [src](../../../core/runtime/db_cheap_provider.py#L202) |
| function | `list_cheap_provider_runtime_states` | `(*, lane=…)` | — | [src](../../../core/runtime/db_cheap_provider.py#L258) |
| function | `record_cheap_provider_invocation` | `(*, provider, model=…, lane=…, status, error_code=…, error_message=…, retry_after_seconds=…, latency_ms=…, input_tokens=…, output_tokens=…, cost_usd=…, auth_profile=…, invocation_id=…, correlation_id=…, daemon=…, task_kind=…, egress=…, error_class=…, payload_status=…, cache_hit_tokens=…, cache_miss_tokens=…, attempt=…, retry_parent_id=…, fallback_parent_id=…, route_decision_id=…)` | — | [src](../../../core/runtime/db_cheap_provider.py#L310) |
| function | `count_cheap_provider_invocations` | `(*, provider, lane=…, since, status=…, auth_profile=…)` | — | [src](../../../core/runtime/db_cheap_provider.py#L418) |

## `core/runtime/db_claude_dispatch.py`
_Schema for the claude_dispatch_* tables._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `ensure_claude_dispatch_tables` | `(conn)` | — | [src](../../../core/runtime/db_claude_dispatch.py#L11) |

## `core/runtime/db_cognitive.py`
_Persistence for the cognitive + experiential-memory domain._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_session_distillation_records_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L28) |
| function | `insert_session_distillation_record` | `(*, distillation_id, session_id, run_id, private_brain_count, workspace_memory_count, discard_count, summary, detail, created_at)` | Insert a session-distillation record (INSERT OR IGNORE on distillation_id). | [src](../../../core/runtime/db_cognitive.py#L53) |
| function | `get_session_distillation_record` | `(distillation_id)` | Return the session-distillation record for the given id, or None if absent. | [src](../../../core/runtime/db_cognitive.py#L90) |
| function | `_ensure_cognitive_personality_vector_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L110) |
| function | `upsert_cognitive_personality_vector` | `(*, fence=…, confidence_by_domain=…, communication_style=…, learned_preferences=…, recurring_mistakes=…, strengths_discovered=…, current_bearing=…, emotional_baseline=…)` | Insert a new personality-vector version (auto-incremented from the latest). | [src](../../../core/runtime/db_cognitive.py#L130) |
| function | `_personality_vector_from_row` | `(row)` | Én row-mapper for BEGGE læsere. | [src](../../../core/runtime/db_cognitive.py#L218) |
| function | `get_latest_cognitive_personality_vector` | `()` | Return the highest-version personality-vector row as a dict, or None if none exist. | [src](../../../core/runtime/db_cognitive.py#L242) |
| function | `list_cognitive_personality_vectors` | `(*, limit=…)` | Return up to `limit` personality-vector rows (newest version first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L254) |
| function | `_ensure_cognitive_taste_profile_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L265) |
| function | `upsert_cognitive_taste_profile` | `(*, fence=…, code_taste=…, design_taste=…, communication_taste=…, evidence_count=…)` | Insert a new taste-profile version (auto-incremented from the latest). | [src](../../../core/runtime/db_cognitive.py#L282) |
| function | `get_latest_cognitive_taste_profile` | `()` | Return the highest-version taste-profile row as a dict, or None if none exist. | [src](../../../core/runtime/db_cognitive.py#L318) |
| function | `_ensure_cognitive_chronicle_entries_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L338) |
| function | `insert_cognitive_chronicle_entry` | `(*, entry_id, period, narrative, key_events=…, lessons=…, affective_signature=…)` | Insert or replace a chronicle entry keyed by entry_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L357) |
| function | `get_latest_cognitive_chronicle_entry` | `()` | Return the most recently created chronicle entry as a dict, or None if none exist. | [src](../../../core/runtime/db_cognitive.py#L382) |
| function | `list_cognitive_chronicle_entries` | `(*, limit=…)` | Return up to `limit` chronicle entries (newest first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L403) |
| function | `_ensure_cognitive_episodes_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L444) |
| function | `insert_cognitive_episode` | `(*, episode_id, source_run_id=…, session_id=…, trigger=…, outcome_status=…, summary=…, metacognition_json=…, attention_json=…, learning_json=…, social_json=…, perception_json=…, policy_json=…)` | Insert or replace a cognitive episode keyed by episode_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L479) |
| function | `list_cognitive_episodes` | `(*, limit=…)` | Return up to `limit` cognitive episodes (newest first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L527) |
| function | `get_latest_cognitive_episode` | `()` | Return the most recent cognitive episode as a dict, or None if none exist. | [src](../../../core/runtime/db_cognitive.py#L538) |
| function | `_cognitive_episode_row_to_dict` | `(row)` | — | [src](../../../core/runtime/db_cognitive.py#L544) |
| function | `_ensure_cognitive_relationship_texture_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L562) |
| function | `upsert_cognitive_relationship_texture` | `(*, fence=…, humor_frequency=…, inside_references=…, correction_patterns=…, trust_trajectory=…, productive_hours=…, conversation_rhythm=…, unspoken_rules=…)` | Insert a new relationship-texture version (auto-incremented from the latest). | [src](../../../core/runtime/db_cognitive.py#L582) |
| function | `get_latest_cognitive_relationship_texture` | `()` | Return the highest-version relationship-texture row as a dict, or None if none exist. | [src](../../../core/runtime/db_cognitive.py#L623) |
| function | `_ensure_cognitive_compass_state_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L646) |
| function | `upsert_cognitive_compass_state` | `(*, bearing, rationale=…, open_loop_count=…)` | Upsert the singleton compass state ('compass-current', INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L661) |
| function | `get_latest_cognitive_compass_state` | `()` | Return the most recently updated compass-state row as a dict, or None if none exist. | [src](../../../core/runtime/db_cognitive.py#L684) |
| function | `_ensure_cognitive_rhythm_state_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L702) |
| function | `upsert_cognitive_rhythm_state` | `(*, phase, energy=…, social=…, recovery_needed=…, focus_protection=…, initiative_multiplier=…, confidence_threshold_delta=…)` | Upsert the singleton rhythm state ('rhythm-current', INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L721) |
| function | `get_latest_cognitive_rhythm_state` | `()` | Return the most recently updated rhythm-state row as a dict, or None if none exist. | [src](../../../core/runtime/db_cognitive.py#L752) |
| function | `_ensure_cognitive_habit_patterns_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L774) |
| function | `upsert_cognitive_habit_pattern` | `(*, pattern_key, description=…)` | Upsert a habit pattern by pattern_key. | [src](../../../core/runtime/db_cognitive.py#L805) |
| function | `upsert_cognitive_friction_signal` | `(*, task_signature, inefficiency_score=…, description=…)` | Upsert a friction signal by task_signature. | [src](../../../core/runtime/db_cognitive.py#L844) |
| function | `list_cognitive_habit_patterns` | `(*, limit=…)` | Return up to `limit` habit patterns (most recurrent first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L885) |
| function | `list_cognitive_friction_signals` | `(*, limit=…)` | Return up to `limit` friction signals (most repeated first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L906) |
| function | `_ensure_cognitive_decisions_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L927) |
| function | `insert_cognitive_decision` | `(*, decision_id, title, context=…, options=…, decision=…, why=…, regrets=…, refs=…)` | Insert or replace a decision record keyed by decision_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L946) |
| function | `list_cognitive_decisions` | `(*, limit=…)` | Return up to `limit` decision records (newest first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L973) |
| function | `_ensure_cognitive_counterfactuals_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L996) |
| function | `insert_cognitive_counterfactual` | `(*, cf_id, trigger_type, anchor=…, cf_question=…, source=…, confidence=…)` | Insert or replace a counterfactual keyed by cf_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L1013) |
| function | `list_cognitive_counterfactuals` | `(*, limit=…)` | Return up to `limit` counterfactuals (newest first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L1038) |
| function | `_ensure_cognitive_shared_language_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1060) |
| function | `upsert_cognitive_shared_language_term` | `(*, phrase, meaning=…, anchors=…, confidence=…)` | Upsert a shared-language term by phrase. | [src](../../../core/runtime/db_cognitive.py#L1077) |
| function | `list_cognitive_shared_language` | `(*, limit=…)` | Return up to `limit` shared-language terms (highest confidence first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L1118) |
| function | `_ensure_cognitive_seeds_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1139) |
| function | `insert_cognitive_seed` | `(*, seed_id, title, summary=…, activate_at=…, activate_on_event=…, activate_on_context=…, relevance_score=…, linked_goal=…)` | Insert or replace a seed keyed by seed_id, status forced to 'planted'. | [src](../../../core/runtime/db_cognitive.py#L1160) |
| function | `update_cognitive_seed_status` | `(*, seed_id, status)` | Update the status (and updated_at) of the seed with the given seed_id. Returns None. | [src](../../../core/runtime/db_cognitive.py#L1190) |
| function | `list_cognitive_seeds` | `(*, status=…, limit=…)` | Return up to `limit` seeds (newest first) as dicts, optionally filtered by status. | [src](../../../core/runtime/db_cognitive.py#L1201) |
| function | `_ensure_cognitive_gut_state_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1228) |
| function | `update_cognitive_gut_state` | `(*, prediction_correct, last_hunch=…)` | Update the singleton gut state ('gut-current') with one prediction outcome. | [src](../../../core/runtime/db_cognitive.py#L1244) |
| function | `get_cognitive_gut_state` | `()` | Return the singleton gut-state row ('gut-current') as a dict, or None if unset. | [src](../../../core/runtime/db_cognitive.py#L1284) |
| function | `_ensure_cognitive_experiments_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1302) |
| function | `upsert_cognitive_experiment` | `(*, experiment_id, hypothesis, metric=…, cohorts=…, n=…, status=…, result=…)` | Insert or replace an experiment keyed by experiment_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L1321) |
| function | `list_cognitive_experiments` | `(*, status=…, limit=…)` | Return up to `limit` experiments (most recently updated first) as dicts, optionally filtered by status. | [src](../../../core/runtime/db_cognitive.py#L1348) |
| function | `_ensure_cognitive_conversation_signatures_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1377) |
| function | `upsert_cognitive_conversation_signature` | `(*, signature_type, success, context=…, duration_min=…)` | Upsert a conversation signature by signature_type. | [src](../../../core/runtime/db_cognitive.py#L1395) |
| function | `list_cognitive_conversation_signatures` | `(*, limit=…)` | Return up to `limit` conversation signatures (most frequent first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L1441) |
| function | `_ensure_cognitive_user_emotional_states_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1462) |
| function | `insert_cognitive_user_emotional_state` | `(*, state_id, detected_mood, confidence=…, evidence=…, user_message_preview=…, response_adjustment=…, run_id=…)` | Insert or replace a user-emotional-state row keyed by state_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L1480) |
| function | `get_latest_cognitive_user_emotional_state` | `()` | Return the most recently created user-emotional-state row as a dict, or None if none exist. | [src](../../../core/runtime/db_cognitive.py#L1509) |
| function | `list_cognitive_user_emotional_states` | `(*, limit=…)` | Return up to `limit` user-emotional-state rows (newest first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L1530) |
| function | `_ensure_cognitive_self_surprises_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1560) |
| function | `insert_cognitive_self_surprise` | `(*, surprise_id, surprise_type, narrative, expected_confidence=…, actual_outcome=…, domain=…, run_id=…)` | Insert or replace a self-surprise keyed by surprise_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L1578) |
| function | `list_cognitive_self_surprises` | `(*, limit=…)` | Return up to `limit` self-surprises (newest first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L1601) |
| function | `_ensure_cognitive_narrative_identities_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1620) |
| function | `insert_cognitive_narrative_identity` | `(*, identity_id, narrative, key_changes=…, personality_version=…)` | Insert or replace a narrative-identity keyed by identity_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L1635) |
| function | `get_latest_cognitive_narrative_identity` | `()` | Return the most recently created narrative-identity row as a dict, or None if none exist. | [src](../../../core/runtime/db_cognitive.py#L1655) |
| function | `list_cognitive_narrative_identities` | `(*, limit=…)` | Return up to `limit` narrative-identity rows (newest first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L1672) |
| function | `_ensure_cognitive_gratitude_signals_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1685) |
| function | `insert_cognitive_gratitude_signal` | `(*, gratitude_id, trigger_event, detail=…, intensity=…)` | Insert or replace a gratitude signal keyed by gratitude_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L1700) |
| function | `list_cognitive_gratitude_signals` | `(*, limit=…)` | Return up to `limit` gratitude signals (newest first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L1720) |
| function | `_ensure_cognitive_emergent_goals_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1733) |
| function | `upsert_cognitive_emergent_goal` | `(*, goal_id, desire, source=…, intensity=…, status=…)` | Insert or replace an emergent goal keyed by goal_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L1750) |
| function | `list_cognitive_emergent_goals` | `(*, status=…, limit=…)` | Return up to `limit` emergent goals (highest intensity first) as dicts, optionally filtered by status. | [src](../../../core/runtime/db_cognitive.py#L1770) |
| function | `_ensure_cognitive_formed_values_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1789) |
| function | `upsert_cognitive_formed_value` | `(*, value_id, value_statement, source_experience=…, conviction=…)` | Upsert a formed value by value_id. | [src](../../../core/runtime/db_cognitive.py#L1806) |
| function | `list_cognitive_formed_values` | `(*, limit=…)` | Return up to `limit` formed values (highest conviction first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L1841) |
| function | `_ensure_cognitive_conflict_memories_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1854) |
| function | `insert_cognitive_conflict_memory` | `(*, conflict_id, topic, jarvis_position=…, user_position=…, resolution=…, lesson=…)` | Insert or replace a conflict memory keyed by conflict_id (INSERT OR REPLACE). | [src](../../../core/runtime/db_cognitive.py#L1871) |
| function | `list_cognitive_conflict_memories` | `(*, limit=…)` | Return up to `limit` conflict memories (newest first) as dicts. | [src](../../../core/runtime/db_cognitive.py#L1893) |
| function | `_ensure_cognitive_emotion_concept_signal_table` | `(conn)` | — | [src](../../../core/runtime/db_cognitive.py#L1907) |
| function | `upsert_cognitive_emotion_concept_signal` | `(*, signal_id, concept, intensity, direction=…, trigger=…, source=…, influences=…, expires_at)` | Upsert a time-bounded emotion-concept signal by signal_id. | [src](../../../core/runtime/db_cognitive.py#L1927) |
| function | `list_active_cognitive_emotion_concept_signals` | `(*, now_iso, min_intensity=…, limit=…)` | Return active emotion-concept signals as dicts (highest intensity first). | [src](../../../core/runtime/db_cognitive.py#L1969) |

