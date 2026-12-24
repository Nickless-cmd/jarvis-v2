# `scripts.01` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `scripts/__init__.py`

_(no top-level classes or functions)_

## `scripts/api_docs_gen.py`
_Generate per-package codebase reference under docs/reference/api/ from AST (static, stdlib only)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `iter_py` | `(root=…)` | Yield every `.py` file under the SCAN_DIRS of `root`, sorted, skipping | [src](../../../scripts/api_docs_gen.py#L30) |
| function | `_sig` | `(node)` | — | [src](../../../scripts/api_docs_gen.py#L44) |
| function | `_summary` | `(node)` | — | [src](../../../scripts/api_docs_gen.py#L62) |
| function | `module_entry` | `(text, relpath)` | Parse module source `text` into an entry dict for `relpath`: its module | [src](../../../scripts/api_docs_gen.py#L67) |
| function | `package_of` | `(relpath)` | Return the dotted package name for a module `relpath` (its directory | [src](../../../scripts/api_docs_gen.py#L92) |
| function | `page_id` | `(pkg, module_name, sorted_names, chunk=…)` | Return the page id for `module_name` within `pkg`. Packages with at most | [src](../../../scripts/api_docs_gen.py#L99) |
| function | `_is_public` | `(name)` | — | [src](../../../scripts/api_docs_gen.py#L120) |
| function | `coverage` | `(entries)` | Aggregate docstring coverage over module `entries`. Counts functions and | [src](../../../scripts/api_docs_gen.py#L124) |
| function | `render_package_md` | `(page, entries)` | Render the Markdown reference page for `page`: a header plus, per module | [src](../../../scripts/api_docs_gen.py#L147) |
| function | `render_index_md` | `(pages, cov)` | Render the API-reference index (README) Markdown: overall docstring | [src](../../../scripts/api_docs_gen.py#L172) |
| function | `render_coverage_md` | `(cov)` | Render the docstring-coverage report Markdown from a `coverage()` dict: | [src](../../../scripts/api_docs_gen.py#L198) |
| function | `build` | `()` | Scan all source modules and build the reference. Groups module entries by | [src](../../../scripts/api_docs_gen.py#L219) |
| function | `main` | `()` | Build the reference and write it to disk: one Markdown page per page id, | [src](../../../scripts/api_docs_gen.py#L237) |

## `scripts/api_reference_gen.py`
_Generate docs/reference/API_REFERENCE.md from the FastAPI app (ground truth)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `routes_from_app` | `(app)` | Read real mounted routes from a FastAPI app. Pure over the app object. | [src](../../../scripts/api_reference_gen.py#L19) |
| function | `routes_from_ast` | `(routes_dir=…)` | Fallback: scan route files for @router.<method>("path") decorators (no import). | [src](../../../scripts/api_reference_gen.py#L38) |
| function | `collect_routes` | `()` | Try the live app first; fall back to AST. Returns (rows, source). | [src](../../../scripts/api_reference_gen.py#L51) |
| function | `render_md` | `(rows, source=…)` | — | [src](../../../scripts/api_reference_gen.py#L63) |
| function | `main` | `()` | — | [src](../../../scripts/api_reference_gen.py#L74) |

## `scripts/audit_chat_crypto_v2.py`
_Read-only inventory of v2 ciphertext; never claims fleet rollback safety._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_quote` | `(identifier)` | — | [src](../../../scripts/audit_chat_crypto_v2.py#L13) |
| function | `inspect_database` | `(path)` | — | [src](../../../scripts/audit_chat_crypto_v2.py#L17) |
| function | `inspect_pastes` | `(path)` | — | [src](../../../scripts/audit_chat_crypto_v2.py#L37) |
| function | `main` | `()` | — | [src](../../../scripts/audit_chat_crypto_v2.py#L61) |

## `scripts/batch_maaling_monitor.py`
_Monitor paa vaerktoejer pr. agentisk runde. Tier medmindre tallet rykker._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `vurder_kaeder` | `(serie, *, dage=…, min_runder=…)` | (dom, snit, taellende_dage). "faerre" = kaeden kortere, "flere" = laengere. | [src](../../../scripts/batch_maaling_monitor.py#L84) |
| function | `vurder` | `(serie, *, dage=…, min_runder=…)` | Returnerer (dom, snit, antal_taellende_dage). | [src](../../../scripts/batch_maaling_monitor.py#L98) |
| function | `_spredning` | `(tal)` | — | [src](../../../scripts/batch_maaling_monitor.py#L137) |
| function | `vurder_ab` | `(arme)` | Returnerer (dom, linje). Dommen er "knappen_virker_ikke", "forskel" eller None. | [src](../../../scripts/batch_maaling_monitor.py#L144) |
| function | `_besked` | `(dom, snit)` | — | [src](../../../scripts/batch_maaling_monitor.py#L183) |
| function | `_ab_besked` | `(dom, linje)` | (ref, titel, tekst). Ref'et er stabilt pr. dom, saa hver dom siges ÉN gang. | [src](../../../scripts/batch_maaling_monitor.py#L199) |
| function | `main` | `()` | — | [src](../../../scripts/batch_maaling_monitor.py#L226) |

## `scripts/beacon_rapport.py`
_Opgørelse fra vaertens crash-beacon-log._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Proeve` | `` | — | [src](../../../scripts/beacon_rapport.py#L41) |
| function | `_parse_tid` | `(raa)` | — | [src](../../../scripts/beacon_rapport.py#L53) |
| function | `parse_linje` | `(linje)` | Én beacon-linje → Proeve. None hvis linjen ikke er en maaling. | [src](../../../scripts/beacon_rapport.py#L60) |
| function | `find_genstarter` | `(proever)` | Et FALD i uptime = maskinen har vaeret nede imellem to proever. | [src](../../../scripts/beacon_rapport.py#L95) |
| function | `_tal` | `(vaerdier, andel)` | — | [src](../../../scripts/beacon_rapport.py#L108) |
| function | `proevetakt_sekunder` | `(proever)` | Median-afstand mellem to proever. Rapportens vigtigste tal ved en | [src](../../../scripts/beacon_rapport.py#L116) |
| function | `pumpekanal` | `(proever)` | Pumpen er den hurtigste kanal. Den flyttede fra fan5 til fan2 15/9-2026, | [src](../../../scripts/beacon_rapport.py#L129) |
| function | `opgoer` | `(proever)` | — | [src](../../../scripts/beacon_rapport.py#L144) |
| function | `_linje` | `(navn, s, enhed)` | — | [src](../../../scripts/beacon_rapport.py#L174) |
| function | `skriv` | `(rapport, titel)` | — | [src](../../../scripts/beacon_rapport.py#L181) |
| function | `main` | `()` | — | [src](../../../scripts/beacon_rapport.py#L207) |

## `scripts/beacon_vagt.py`
_Vagt paa vaertens beacon-log. Læser linjer fra stdin, skriver KUN hændelser._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/beacon_vagt.py#L37) |

## `scripts/bench_ollama_concurrency.py`
_Reproducérbart latency/concurrency-benchmark for Ollama-lanen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_call` | `(model, stream, prompt)` | Returnér (ttft, total) i sekunder. ttft=None for non-stream. | [src](../../../scripts/bench_ollama_concurrency.py#L32) |
| function | `_median` | `(xs)` | — | [src](../../../scripts/bench_ollama_concurrency.py#L54) |
| function | `bench_chat` | `(model, n=…)` | Chat-responsivitet: TTFT + fuld svartid (streaming), median af n. | [src](../../../scripts/bench_ollama_concurrency.py#L58) |
| function | `bench_sequential_loop` | `(model, rounds=…, n=…)` | Agentisk kompounding: `rounds` sekventielle kald (hver venter på forrige). | [src](../../../scripts/bench_ollama_concurrency.py#L68) |
| function | `bench_concurrency` | `(model, ks=…)` | Concurrency-skalering: K parallelle kald, wall-clock pr. K. | [src](../../../scripts/bench_ollama_concurrency.py#L79) |
| function | `main` | `()` | — | [src](../../../scripts/bench_ollama_concurrency.py#L93) |

## `scripts/bench_ptc_five_tasks.py`
_Femdelt benchmark: native værktøjsvej vs. PTC run_code._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_opsaet` | `()` | — | [src](../../../scripts/bench_ptc_five_tasks.py#L32) |
| function | `_key` | `()` | — | [src](../../../scripts/bench_ptc_five_tasks.py#L64) |
| function | `http` | `(messages, tools, timeout=…)` | Ét modelkald. ``timeout`` er kalderens restbudget, ikke en fast konstant. | [src](../../../scripts/bench_ptc_five_tasks.py#L69) |
| function | `_pris_tabel` | `()` | Tabellen bor i cheap_provider_runtime_adapters, ikke central_cost_surface. | [src](../../../scripts/bench_ptc_five_tasks.py#L86) |
| function | `_cost` | `(u, tabel)` | Pris ud fra tabellens EGNE noegler: cache_hit, cache_miss, output. | [src](../../../scripts/bench_ptc_five_tasks.py#L99) |
| function | `_load` | `()` | — | [src](../../../scripts/bench_ptc_five_tasks.py#L108) |
| function | `_save` | `(results)` | — | [src](../../../scripts/bench_ptc_five_tasks.py#L117) |
| function | `_korrekt` | `(svar, forventet)` | — | [src](../../../scripts/bench_ptc_five_tasks.py#L123) |
| function | `_rens_repo_state` | `(obj)` | Fjern Jarvis' egen ``_repo_state``-blok fra et vaerktoejssvar. | [src](../../../scripts/bench_ptc_five_tasks.py#L130) |
| function | `_runde_loop` | `(prompt, tools, kald, system=…, max_runder=…)` | Kør én arm. Returnerer rå måling; kaster ikke — fejl bæres i resultatet. | [src](../../../scripts/bench_ptc_five_tasks.py#L153) |
| function | `maal` | `(navn, prompt, forventet, arm, koersel, tools, toolbox_tekst)` | — | [src](../../../scripts/bench_ptc_five_tasks.py#L237) |
| function | `main` | `()` | — | [src](../../../scripts/bench_ptc_five_tasks.py#L290) |
| function | `_opsummer_alt` | `(results)` | Genberegn pris for ALLE raekker (ogsaa dem uden) og skriv tabellen. | [src](../../../scripts/bench_ptc_five_tasks.py#L321) |

## `scripts/benchmark_chat_settings.py`
_Bounded local-only style probe; synthetic context, never production preferences._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `build_messages` | `(case, long_history)` | — | [src](../../../scripts/benchmark_chat_settings.py#L34) |
| function | `post` | `(payload)` | — | [src](../../../scripts/benchmark_chat_settings.py#L48) |
| function | `run_case` | `(model, case, long_history, send=…)` | — | [src](../../../scripts/benchmark_chat_settings.py#L54) |
| function | `main` | `()` | — | [src](../../../scripts/benchmark_chat_settings.py#L88) |

## `scripts/block_literal_credentials.py`
_Blokér credential-lignende NAVNE der får en literal streng-VÆRDI._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tokens` | `(name)` | Split MAIL_PASS / mailPass / mail-pass / mail.pass -> ['mail', 'pass']. | [src](../../../scripts/block_literal_credentials.py#L87) |
| function | `_is_credential_name` | `(name)` | — | [src](../../../scripts/block_literal_credentials.py#L93) |
| function | `_suspicious` | `(line)` | — | [src](../../../scripts/block_literal_credentials.py#L109) |
| function | `check` | `(paths)` | — | [src](../../../scripts/block_literal_credentials.py#L125) |

## `scripts/block_unattributed_rebase.py`
_Reject rebases because replayed commits retain stale actor trailers._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `(argv=…)` | — | [src](../../../scripts/block_unattributed_rebase.py#L9) |

## `scripts/block_unattributed_ref_rewrite.py`
_Block local branch rewrites that can preserve stale actor attribution._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_git` | `(args, timeout=…)` | — | [src](../../../scripts/block_unattributed_ref_rewrite.py#L24) |
| function | `_commits_entering` | `(old, new)` | Commits reachable from ``new`` but not ``old`` (fails closed on error). | [src](../../../scripts/block_unattributed_ref_rewrite.py#L30) |
| function | `_message` | `(commit)` | — | [src](../../../scripts/block_unattributed_ref_rewrite.py#L42) |
| function | `_is_integration_commit` | `(commit, ref=…)` | Is this an agent-integration commit? | [src](../../../scripts/block_unattributed_ref_rewrite.py#L49) |
| function | `_agent_branches_containing` | `(commit)` | Agent branches whose history contains ``commit`` (empty if none). | [src](../../../scripts/block_unattributed_ref_rewrite.py#L83) |
| function | `_agent_branch_deletion_carries_unintegrated_work` | `(ref)` | Would deleting this agent branch discard work that never reached main? | [src](../../../scripts/block_unattributed_ref_rewrite.py#L94) |
| function | `_is_agent_branch_merge` | `(commit, old=…)` | Is this a merge whose non-first parent brings agent-branch work in? | [src](../../../scripts/block_unattributed_ref_rewrite.py#L121) |
| function | `_any_registered_agent_commit` | `(oids)` | — | [src](../../../scripts/block_unattributed_ref_rewrite.py#L158) |
| function | `_commit_is_validly_attributed` | `(commit)` | — | [src](../../../scripts/block_unattributed_ref_rewrite.py#L164) |
| function | `_repo_path` | `()` | Main repository path (the key integration approvals are stored under). | [src](../../../scripts/block_unattributed_ref_rewrite.py#L170) |
| function | `_recovery_is_authorized` | `(commit, old, new, ref, claimed_recoveries=…)` | Owner-authorized recovery for an integration that landed without a record. | [src](../../../scripts/block_unattributed_ref_rewrite.py#L181) |
| function | `_integration_is_authorized` | `(commit, old, new, ref, claimed_recoveries=…)` | Exact-OID approval record, bound to ref and to the approved base. | [src](../../../scripts/block_unattributed_ref_rewrite.py#L232) |
| function | `_is_on_live_origin_main` | `(commit)` | Is ``commit`` an ancestor of the CURRENT origin/main (live ls-remote)? | [src](../../../scripts/block_unattributed_ref_rewrite.py#L285) |
| function | `_consume_integrations` | `(commits)` | Single use, ATOMIC: consume every authorizing record or none. | [src](../../../scripts/block_unattributed_ref_rewrite.py#L298) |
| function | `_authorize_protected_update` | `(old, new, ref, used=…)` | Gate updates of protected refs; unprotected refs always pass. | [src](../../../scripts/block_unattributed_ref_rewrite.py#L322) |
| function | `_creation_descends_from_origin` | `(new)` | Creating a protected ref must fast-forward the live origin tip (fail closed). | [src](../../../scripts/block_unattributed_ref_rewrite.py#L391) |
| function | `_is_ancestor` | `(old, new)` | — | [src](../../../scripts/block_unattributed_ref_rewrite.py#L400) |
| function | `main` | `(argv=…, *, input_text=…)` | — | [src](../../../scripts/block_unattributed_ref_rewrite.py#L410) |

## `scripts/brain_salience_reset.py`
_One-off: cap runaway salience_bumps in Jarvis' brain (memory repair 2026-09-04, R1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `reset_salience_bumps` | `(*, cap=…, apply=…)` | Cap ``salience_bumps`` at ``cap`` for every entry above it. | [src](../../../scripts/brain_salience_reset.py#L21) |
| function | `main` | `()` | — | [src](../../../scripts/brain_salience_reset.py#L65) |

## `scripts/bundt_soeg.py`
_Søg i en bundtet app (asar) og få MODULSTIEN med, ikke bare et byte-offset._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `laes_header` | `(sti)` | Returnér (header-JSON, data-start). Rejser ValueError hvis filen ikke er en asar. | [src](../../../scripts/bundt_soeg.py#L57) |
| function | `filkort` | `(header)` | Returnér {modulsti: (offset, størrelse)} for alle filer i headeren. | [src](../../../scripts/bundt_soeg.py#L89) |
| function | `modul_for` | `(offset_i_data, kort)` | Find modulstien der dækker et offset relativt til data-start. | [src](../../../scripts/bundt_soeg.py#L116) |
| function | `soeg` | `(fil, moenster, *, kontekst, maks)` | Søg efter `moenster` og berig hvert træf med modulsti. | [src](../../../scripts/bundt_soeg.py#L124) |
| function | `_hoved` | `(argv=…)` | — | [src](../../../scripts/bundt_soeg.py#L153) |

## `scripts/cache_break_report.py`
_Hvor braekker praefiks-cachen — og hvilken besked gjorde det?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_faelles_praefiks` | `(a, b)` | — | [src](../../../scripts/cache_break_report.py#L36) |
| function | `_pause_s` | `(foer, efter)` | Sekunder mellem to runders created_at. None hvis en mangler. | [src](../../../scripts/cache_break_report.py#L45) |
| function | `_hent` | `(skaer)` | — | [src](../../../scripts/cache_break_report.py#L60) |
| function | `main` | `()` | — | [src](../../../scripts/cache_break_report.py#L88) |

## `scripts/cache_rate_monitor.py`
_Cache hit rate monitor._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_aggregate_events` | `(rows)` | Aggregate hit/miss across a list of cost.recorded payloads. | [src](../../../scripts/cache_rate_monitor.py#L40) |
| function | `_by_lane` | `(rows)` | Same aggregation grouped by lane. | [src](../../../scripts/cache_rate_monitor.py#L66) |
| function | `_fetch_costs` | `(con, since_sql)` | Fetch cost rows from the costs table as dicts with cache_hit/miss keys. | [src](../../../scripts/cache_rate_monitor.py#L75) |
| function | `collect_snapshot` | `()` | Read costs from DB and produce a rich snapshot — ALL lanes. | [src](../../../scripts/cache_rate_monitor.py#L96) |
| function | `append_log` | `(snapshot)` | — | [src](../../../scripts/cache_rate_monitor.py#L120) |
| function | `main` | `()` | — | [src](../../../scripts/cache_rate_monitor.py#L126) |

## `scripts/capabilities_gen.py`
_Generate docs/reference/CAPABILITIES.md from the live tool registry. Regenerable._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tools_from_registry` | `(handlers, mutating)` | Pure: map the name→handler registry to rows with kind + mutating flag. | [src](../../../scripts/capabilities_gen.py#L15) |
| function | `render_md` | `(rows)` | — | [src](../../../scripts/capabilities_gen.py#L24) |
| function | `collect` | `()` | — | [src](../../../scripts/capabilities_gen.py#L35) |
| function | `main` | `()` | — | [src](../../../scripts/capabilities_gen.py#L44) |

## `scripts/capability_audit.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ServiceSignals` | `` | — | [src](../../../scripts/capability_audit.py#L58) |
| function | `module_name_from_path` | `(path, repo_root=…)` | Return the dotted module name for a file path relative to repo_root. | [src](../../../scripts/capability_audit.py#L75) |
| function | `find_python_files` | `(root)` | Return sorted .py files under the SCAN_ROOTS subdirs of root, skipping __pycache__. | [src](../../../scripts/capability_audit.py#L89) |
| function | `resolve_relative_import` | `(current_module, module, level)` | Resolve a relative ``from ... import`` into an absolute dotted module name. | [src](../../../scripts/capability_audit.py#L103) |
| function | `normalize_candidates` | `(candidates, known_modules)` | Reduce raw import candidates to modules that actually exist in the repo. | [src](../../../scripts/capability_audit.py#L126) |
| function | `parse_imports` | `(path, *, current_module=…, known_modules=…)` | Parse a file's AST and return the set of modules it imports. | [src](../../../scripts/capability_audit.py#L152) |
| function | `compute_reachability` | `(graph, entry_modules)` | BFS the import graph from entry_modules. | [src](../../../scripts/capability_audit.py#L205) |
| function | `score_service` | `(signals)` | Classify a service into a colored liveness label from its signals. | [src](../../../scripts/capability_audit.py#L231) |
| class | `GitTouchIndex` | `` | Repo-wide git history built from ONE ``git log`` call. | [src](../../../scripts/capability_audit.py#L263) |
| function | `build_git_touch_index` | `(repo_root=…)` | Build the repo-wide touch index in a single ``git log --name-status -M`` pass. | [src](../../../scripts/capability_audit.py#L276) |
| function | `git_last_touch` | `(path, index)` | Return (age in days, short commit) of the most recent git change to path. | [src](../../../scripts/capability_audit.py#L324) |
| class | `EntryRoot` | `` | A labelled reachability root: ``label`` says WHICH way in, ``module`` where. | [src](../../../scripts/capability_audit.py#L359) |
| function | `static_entry_roots` | `(repo_root=…)` | The original import-style roots (ENTRY_FILES + ENTRY_GLOBS) as ``import:<file>``. | [src](../../../scripts/capability_audit.py#L366) |
| function | `_resolve_script_module` | `(token, repo_root, known_modules)` | Map a script path from an ExecStart to a known module. | [src](../../../scripts/capability_audit.py#L374) |
| function | `_module_from_execstart` | `(command, repo_root, known_modules)` | Return the repo module an ExecStart command line starts, or None. | [src](../../../scripts/capability_audit.py#L390) |
| function | `discover_systemd_entries` | `(unit_dirs, repo_root, known_modules)` | Read ``*.service`` files and derive roots from their ExecStart lines. | [src](../../../scripts/capability_audit.py#L412) |
| function | `_is_command_file` | `(path)` | — | [src](../../../scripts/capability_audit.py#L445) |
| function | `_docstring_nodes` | `(tree)` | ids of Constant nodes that are docstrings (prose, not commands). | [src](../../../scripts/capability_audit.py#L449) |
| function | `discover_module_entries` | `(repo_root, known_modules)` | Find real ``python3 -m <module>`` command paths. | [src](../../../scripts/capability_audit.py#L460) |
| function | `discover_registry_entries` | `(repo_root, known_modules)` | Find ``("name", "core.services.mod", "function")`` tuples in core/services and apps. | [src](../../../scripts/capability_audit.py#L502) |
| function | `compute_entry_paths` | `(graph, roots)` | For every module reached from any root, list WHICH root labels reached it. | [src](../../../scripts/capability_audit.py#L530) |
| function | `entry_modules` | `()` | Return the dotted module names of the reachability entry points (ENTRY_FILES + ENTRY_GLOBS). | [src](../../../scripts/capability_audit.py#L555) |
| function | `service_note` | `(signals, score)` | Build a short human note explaining why a service scored low. | [src](../../../scripts/capability_audit.py#L564) |
| function | `render_markdown` | `(signals_list)` | Render the full capability matrix report as a Markdown string. | [src](../../../scripts/capability_audit.py#L582) |
| function | `analyze_services` | `()` | Scan the repo and build ServiceSignals for every module in core/services/. | [src](../../../scripts/capability_audit.py#L681) |
| function | `print_summary` | `(signals_list)` | Print the total service count and per-score counts/shares to stdout. | [src](../../../scripts/capability_audit.py#L751) |
| function | `print_entry_paths` | `(signals_list)` | Show, per service reached by a non-import source, WHICH way made it reached. | [src](../../../scripts/capability_audit.py#L763) |
| function | `main` | `()` | Run the audit, write the report to DOCS_OUTPUT, print the summary; return 0. | [src](../../../scripts/capability_audit.py#L776) |

## `scripts/central_baseline.py`
_Headless operatør-CLI: print P0.5 Centralen-baseline som JSON (read-only)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `(argv=…)` | — | [src](../../../scripts/central_baseline.py#L13) |

## `scripts/central_connectivity_audit.py`
_central_connectivity_audit.py — HOLDBART kort over hvad der er koblet til Centralen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parse_route_families` | `()` | Læs FAMILY_ROUTES ∪ PRIVATE_NO_EGRESS_ROUTES's nøgler direkte fra broen (AST). | [src](../../../scripts/central_connectivity_audit.py#L85) |
| function | `_code_only` | `(src)` | Fjern kommentarer + blank string-INDHOLD (behold koden) → signal-scan tæller ikke | [src](../../../scripts/central_connectivity_audit.py#L107) |
| function | `_family_of` | `(event_name)` | — | [src](../../../scripts/central_connectivity_audit.py#L124) |
| function | `_compliant_names` | `()` | Navne på nerver der har SELV-REGISTRERET et kontrakt-compliant manifest (Fase B). | [src](../../../scripts/central_connectivity_audit.py#L131) |
| function | `scan` | `()` | — | [src](../../../scripts/central_connectivity_audit.py#L144) |
| function | `render_md` | `(data)` | — | [src](../../../scripts/central_connectivity_audit.py#L212) |
| function | `main` | `()` | — | [src](../../../scripts/central_connectivity_audit.py#L276) |

## `scripts/cheap_lane_fuld_proeve.py`
_Prøv HVER nøgle og HVER model i cheap lane — ad præcis den vej lanen selv bruger._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `konti_med_noegle` | `(udbyder)` | Konti der HAR en nøgle — også dem balanceren ikke regner for klar. | [src](../../../scripts/cheap_lane_fuld_proeve.py#L40) |
| function | `vej` | `(udbyder, konto)` | — | [src](../../../scripts/cheap_lane_fuld_proeve.py#L70) |
| function | `udgangs_ip` | `(rute, detalje)` | — | [src](../../../scripts/cheap_lane_fuld_proeve.py#L88) |
| function | `modeller_for` | `(udbyder, konto)` | — | [src](../../../scripts/cheap_lane_fuld_proeve.py#L115) |
| function | `liste_modeller` | `(udbyder, konto)` | Udbyderens egen /models, ad samme vej. (None, None, fejl) hvis den ikke svarer. | [src](../../../scripts/cheap_lane_fuld_proeve.py#L128) |
| function | `proev_kald` | `(udbyder, konto, model, timeout)` | — | [src](../../../scripts/cheap_lane_fuld_proeve.py#L174) |
| function | `proev_udbyder` | `(udbyder, timeout)` | — | [src](../../../scripts/cheap_lane_fuld_proeve.py#L198) |
| function | `main` | `()` | — | [src](../../../scripts/cheap_lane_fuld_proeve.py#L216) |

## `scripts/commit_history_report.py`
_Generér en læsbar commit-historie grupperet pr. måned og uge._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_git` | `(*args)` | — | [src](../../../scripts/commit_history_report.py#L47) |
| function | `_commits` | `()` | — | [src](../../../scripts/commit_history_report.py#L52) |
| function | `_week_span` | `(iso_year, iso_week)` | — | [src](../../../scripts/commit_history_report.py#L72) |
| function | `_new_service_files` | `()` | Hver fil der nogensinde blev TILFØJET under core/services/, med fødselsdato. | [src](../../../scripts/commit_history_report.py#L81) |
| function | `_import_counts` | `(paths)` | Hvor mange andre filer nævner modulet? 0 = værd at kigge på først. | [src](../../../scripts/commit_history_report.py#L99) |
| function | `build` | `(out_path)` | — | [src](../../../scripts/commit_history_report.py#L125) |

## `scripts/commit_with_attribution.py`
_CLI for creating a Git commit with canonical actor attribution._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_parser` | `()` | — | [src](../../../scripts/commit_with_attribution.py#L22) |
| function | `_laes_besked` | `(args)` | Beskeden, uanset hvilken vej den kom ind. | [src](../../../scripts/commit_with_attribution.py#L50) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/commit_with_attribution.py#L58) |

## `scripts/cutoff_detector.py`
_Detektor for ture der ender uden assistent-svar ("tavse cutoffs")._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `log` | `(msg)` | — | [src](../../../scripts/cutoff_detector.py#L108) |
| class | `_Seen` | `` | Set der husker INDSAETTELSESRAEKKEFOELGEN, saa beskaering kan bevare de nyeste. | [src](../../../scripts/cutoff_detector.py#L117) |
| method | `_Seen.__init__` | `(self, items=…)` | — | [src](../../../scripts/cutoff_detector.py#L126) |
| method | `_Seen.add` | `(self, item)` | — | [src](../../../scripts/cutoff_detector.py#L132) |
| method | `_Seen.newest` | `(self, n)` | — | [src](../../../scripts/cutoff_detector.py#L137) |
| function | `load_seen` | `()` | — | [src](../../../scripts/cutoff_detector.py#L141) |
| function | `save_seen` | `(seen)` | — | [src](../../../scripts/cutoff_detector.py#L148) |
| function | `sidste_vaerktoej` | `(content)` | Vaerktoejsnavnet fra en `tool`-raekkes content — eller "-". | [src](../../../scripts/cutoff_detector.py#L160) |
| function | `til_utc` | `(tekst)` | ISO-tidsstreg -> tz-aware datetime, eller None hvis den er ulaesbar. | [src](../../../scripts/cutoff_detector.py#L185) |
| function | `api_restarted_near` | `(when)` | Blev jarvis-api genstartet omkring tidspunktet? | [src](../../../scripts/cutoff_detector.py#L201) |
| function | `doede_runs_uden_svar` | `(con, siden_ts)` | Runs der DOEDE uden at naa at skrive noget. | [src](../../../scripts/cutoff_detector.py#L245) |
| function | `aabent_run_for_session` | `(con, sid)` | Har sessionen et visible-run der er startet men ikke afsluttet? | [src](../../../scripts/cutoff_detector.py#L291) |
| function | `turen_koerer_stadig` | `(con, sid)` | Er der et LEVENDE visible-run for denne session lige nu? | [src](../../../scripts/cutoff_detector.py#L326) |
| function | `_genstart_dom` | `(restarted)` | Teksten der gaar i fundet. `None` maa ikke lyde som et svar. | [src](../../../scripts/cutoff_detector.py#L368) |
| function | `run_ids_pr_session` | `(con, cutoff_ts)` | session_id -> [run_id] for autonome runs startet i vinduet. | [src](../../../scripts/cutoff_detector.py#L377) |
| function | `svar_leveret_eksternt` | `(con, sid, run_ids, tavs_ts)` | Leverede et PAENT afsluttet run konkret sit svar i en anden session? | [src](../../../scripts/cutoff_detector.py#L408) |
| function | `run_startet_for_session` | `(con, sid, efter_ts)` | Blev der overhovedet STARTET et run for denne session efter beskeden? | [src](../../../scripts/cutoff_detector.py#L460) |
| function | `_rutine_run_startet` | `(con, sid, efter_ts)` | Blev der startet en RUTINEKOERSEL der svarer til beskeden? | [src](../../../scripts/cutoff_detector.py#L498) |
| function | `beskeder_for_session` | `(con, sid, limit=…)` | Nyeste besked foerst — med INSERTIONSRAEKKEFOELGE som tie-break. | [src](../../../scripts/cutoff_detector.py#L532) |
| function | `_kort_udfald` | `(con, message_id)` | Et godkendelses-korts udfald — ``pending`` naar det ikke kan afgoeres. | [src](../../../scripts/cutoff_detector.py#L550) |
| function | `svar_foer_sene_kort` | `(con, rows)` | Svarede turen — og kom de nyeste raekker fra godkendelses-afviklingen? | [src](../../../scripts/cutoff_detector.py#L580) |
| function | `main` | `()` | — | [src](../../../scripts/cutoff_detector.py#L619) |

## `scripts/db_backup_daglig.py`
_Daglig konsistent backup af den LEVENDE jarvis.db + rotation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `backup_sti` | `(backup_dir, nu=…)` | Filnavn for en ny backup. Tidsstempel i UTC, sorterbart. | [src](../../../scripts/db_backup_daglig.py#L56) |
| function | `eksisterende_backups` | `(backup_dir)` | Vores egne backups, nyeste først. Rører intet andet i mappen. | [src](../../../scripts/db_backup_daglig.py#L62) |
| function | `ryd_sidefiler` | `(sti)` | Fjern `-shm`/`-wal` som verificeringen efterlader. | [src](../../../scripts/db_backup_daglig.py#L75) |
| function | `verificer` | `(sti)` | Åbn backup-filen og bevis at den er en brugbar database. | [src](../../../scripts/db_backup_daglig.py#L90) |
| function | `tag_backup` | `(kilde, maal)` | Konsistent kopi via sqlite3's backup-API (sikker under WAL). | [src](../../../scripts/db_backup_daglig.py#L124) |
| function | `rotér` | `(backup_dir, behold, *, dry_run=…)` | Slet de ældste backups ud over `behold`. Returnerer de slettede stier. | [src](../../../scripts/db_backup_daglig.py#L144) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/db_backup_daglig.py#L157) |

## `scripts/db_decomposition_map.py`
_Read-only db.py dekomponerings-kort — grupperer 171 tabeller i naturlige domæner efter_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `find` | `(x)` | — | [src](../../../scripts/db_decomposition_map.py#L36) |
| function | `union` | `(a, b)` | — | [src](../../../scripts/db_decomposition_map.py#L40) |
| function | `comp_of` | `(t)` | — | [src](../../../scripts/db_decomposition_map.py#L55) |

## `scripts/db_path_fixture_audit.py`
_Audit: find test fixtures that monkeypatch DB_PATH on db but not db_core._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/db_path_fixture_audit.py#L20) |

## `scripts/db_split_baseline.py`
_Mål cold + warm import-tid for core.runtime.db._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `measure` | `(label)` | — | [src](../../../scripts/db_split_baseline.py#L18) |
| function | `main` | `()` | — | [src](../../../scripts/db_split_baseline.py#L43) |

## `scripts/deferred_restart.py`
_Udskudt genstart — vent til turen er SLUT, genstart saa._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_deploy_checkout_problem` | `()` | Recheck the deployment checkout after idle wait; absent env means ordinary restart. | [src](../../../scripts/deferred_restart.py#L65) |
| function | `_run_is_alive` | `(run_id)` | True hvis runnet lever. Kan kilden ikke laeses, svarer vi True (vent). | [src](../../../scripts/deferred_restart.py#L88) |
| function | `_andre_lever` | `(egen_run_id)` | Run-id for et ANDET levende run — "" hvis ingen, "?" hvis vi ikke ved det. | [src](../../../scripts/deferred_restart.py#L106) |
| function | `wait_for_idle` | `(run_id, *, margin_s=…)` | Vent til MIT run er doedt OG ingen andre koersler lever. | [src](../../../scripts/deferred_restart.py#L153) |
| function | `_ryd_op_og_sig` | `(*, run_id, kilde_id, beskrivelse)` | Ryd op efter en genstart der IKKE blev gennemfoert, og sig det hoejt. | [src](../../../scripts/deferred_restart.py#L199) |
| function | `_afbryd` | `(waited, grund, run_id)` | Genstarten blev UDSKUDT — der koerer stadig nogen. Ryd op og sig det. | [src](../../../scripts/deferred_restart.py#L240) |
| function | `_fejlet` | `(waited, grund, run_id)` | Genstarten blev FORSOEGT og fejlede — `sudo` naegtet, systemd nede, timeout. | [src](../../../scripts/deferred_restart.py#L254) |
| function | `main` | `(argv)` | — | [src](../../../scripts/deferred_restart.py#L274) |

## `scripts/discord_dm_ingestion_preflight.py`
_Inventory one owner-stamped DM; this command never authorizes activation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/discord_dm_ingestion_preflight.py#L12) |

## `scripts/dispatcher_adoption.py`
_Bliver `call_loaded_tool` faktisk brugt? — tallet der afgør om fletten kan skæres._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rækker` | `(con, kind, siden)` | — | [src](../../../scripts/dispatcher_adoption.py#L70) |
| function | `main` | `()` | — | [src](../../../scripts/dispatcher_adoption.py#L83) |

## `scripts/docs_audit.py`
_SP1 docs auditor — classify docs/*.md against git+runtime truth. Regenerable, static_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `find_docs` | `(root=…)` | Return all *.md files under root (recursive, sorted), excluding _archive dirs and | [src](../../../scripts/docs_audit.py#L59) |
| function | `extract_references` | `(text)` | Pull code references out of markdown text: repo paths (any prefix, see _PATH_RE) and | [src](../../../scripts/docs_audit.py#L67) |
| function | `_ref_kind` | `(p, repo_root=…)` | Classify a reference: "runtime" (~/.jarvis-v2/…), "repo" (lives in the tree) or | [src](../../../scripts/docs_audit.py#L77) |
| function | `_tail` | `(p)` | Strip leading `/`, `./` and `../` — the part we can match on without knowing which | [src](../../../scripts/docs_audit.py#L87) |
| function | `_tree_index` | `(repo_root=…)` | basename → [repo-relative paths]. `git ls-files` when available (respects .gitignore, | [src](../../../scripts/docs_audit.py#L96) |
| function | `_resolves` | `(p, doc_rel, repo_root, index, runtime_root)` | Does the reference point at something that exists? Tries, in order: the runtime home, | [src](../../../scripts/docs_audit.py#L119) |
| function | `liveness` | `(refs, repo_root=…, doc_rel=…, runtime_root=…, index=…)` | Check how many of refs["paths"] still resolve. Absolute paths outside the tree are left | [src](../../../scripts/docs_audit.py#L143) |
| function | `dead_paths` | `(refs, repo_root=…, doc_rel=…, runtime_root=…, index=…)` | The references that point at nothing we can find. Absolute paths outside the tree are | [src](../../../scripts/docs_audit.py#L158) |
| function | `git_last_touch` | `(path, repo_root=…)` | Return (days_since_last_commit, iso_commit_date) for path via `git log -1`. | [src](../../../scripts/docs_audit.py#L166) |
| function | `title_and_headings` | `(text)` | Parse markdown headings from text. Returns (title, headings): title is the first `#` heading | [src](../../../scripts/docs_audit.py#L181) |
| function | `detect_superseded` | `(docs)` | docs: [{path,title,headings,days}]. Older doc is superseded by a NEWER doc that shares the | [src](../../../scripts/docs_audit.py#L196) |
| function | `feature_shipped` | `(refs, repo_root=…)` | A superpowers spec/plan 'shipped' if any referenced path exists, or a key symbol is in the tree. | [src](../../../scripts/docs_audit.py#L214) |
| function | `classify_heuristic` | `(*, path, refs, live, days, superseded_by, is_superpowers, shipped)` | Classify a doc from its signals into a category. Returns (category, confidence, basis): | [src](../../../scripts/docs_audit.py#L229) |
| function | `_yaml_val` | `(v)` | — | [src](../../../scripts/docs_audit.py#L256) |
| function | `stamp_frontmatter` | `(text, fields)` | Idempotent, surgical YAML frontmatter merge: replaces only the given keys, preserves the rest | [src](../../../scripts/docs_audit.py#L261) |
| function | `render_manifest_md` | `(entries)` | Render the audit entries as a DOCS_MANIFEST markdown document: a generated-header line with | [src](../../../scripts/docs_audit.py#L275) |
| function | `build_gap_list` | `(entries)` | Coarse subsystem coverage: which _SUBSYSTEMS have NO færdig doc referencing them. | [src](../../../scripts/docs_audit.py#L287) |
| function | `audit` | `()` | Run the full docs audit: scan every doc under docs/ AND .claude/skills/, extract | [src](../../../scripts/docs_audit.py#L299) |
| function | `main` | `()` | CLI entry point: run audit(), write docs/docs_audit_raw.json, print a summary — category | [src](../../../scripts/docs_audit.py#L332) |

## `scripts/docs_drift_check.py`
_SP5 docs-drift checker — catch when docs/ diverges from git+runtime truth._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `find_docs` | `(root=…)` | List all *.md files under `root`, excluding historical-record trees (_SKIP_DOC_PARTS). | [src](../../../scripts/docs_drift_check.py#L44) |
| function | `_norm` | `(text)` | Neutralize volatile 'Generated <date>' stamps so regeneration diffs are content-only. | [src](../../../scripts/docs_drift_check.py#L49) |
| function | `broken_links` | `(docs_root=…)` | HARD check: scan markdown links in every doc and return {doc, kind, target} for each | [src](../../../scripts/docs_drift_check.py#L55) |
| function | `_load_script` | `(name)` | — | [src](../../../scripts/docs_drift_check.py#L73) |
| function | `_expected_api_docs` | `()` | — | [src](../../../scripts/docs_drift_check.py#L80) |
| function | `_expected_api_reference` | `()` | — | [src](../../../scripts/docs_drift_check.py#L90) |
| function | `_expected_capabilities` | `()` | — | [src](../../../scripts/docs_drift_check.py#L96) |
| function | `_staged_under` | `(source_dirs, staged, suffixes=…)` | Er en STAGET fil af en type generatoren læser, under en af dens kildemapper? | [src](../../../scripts/docs_drift_check.py#L118) |
| function | `stale_generated` | `(only_dirs=…, repo=…)` | HARD check: re-run each generator in-memory and compare its expected output to the | [src](../../../scripts/docs_drift_check.py#L128) |
| function | `prose_drift` | `(docs_root=…, repo=…)` | SOFT check: find bare code-path mentions (core/apps/scripts/...) in prose that don't | [src](../../../scripts/docs_drift_check.py#L153) |
| function | `requirements_drift` | `(repo=…)` | SOFT check: scan imported third-party modules (via requirements_gen) and return | [src](../../../scripts/docs_drift_check.py#L173) |
| function | `staged_paths` | `(repo=…)` | Return the list of staged file paths (git diff --cached --name-only); [] on any error. | [src](../../../scripts/docs_drift_check.py#L194) |
| function | `hard_drift` | `(staged=…, repo=…)` | Collect only the gate-blocking (HARD) drift: broken links plus stale generated docs | [src](../../../scripts/docs_drift_check.py#L204) |
| function | `run_check` | `(repo=…, staged=…)` | Run all checks and return a report dict with generated_at, hard/soft drift lists and | [src](../../../scripts/docs_drift_check.py#L211) |
| function | `main` | `()` | CLI entry point. `--check` = gate mode: report hard drift and exit 1 if any, else 0. | [src](../../../scripts/docs_drift_check.py#L225) |

## `scripts/drain_before_restart.py`
_Vent til ingen tur er levende, så en genstart ikke kapper en._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `levende` | `(db=…)` | Er der et levende run lige nu? `None` = kunne ikke afgøres. | [src](../../../scripts/drain_before_restart.py#L48) |
| function | `vent` | `(loft=…, db=…)` | 0 = frit, kan genstarte. 1 = loftet nået mens noget stadig kørte. | [src](../../../scripts/drain_before_restart.py#L75) |

## `scripts/dump_composed_prompt.py`
_Byg den faktisk komponerede visible-prompt for et scope og skriv den ud._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/dump_composed_prompt.py#L18) |

## `scripts/e2e_indbakke.py`
_E2E: holder indbakke-kæden usmocket, i produktionen?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Led` | `` | Ét led i kæden. Samler sit eget udfald, så ingen kan forsvinde. | [src](../../../scripts/e2e_indbakke.py#L53) |
| method | `Led.__init__` | `(self)` | — | [src](../../../scripts/e2e_indbakke.py#L56) |
| method | `Led.__call__` | `(self, nr, navn, status, detalje=…)` | — | [src](../../../scripts/e2e_indbakke.py#L59) |
| method | `Led.bestod` | `(self)` | — | [src](../../../scripts/e2e_indbakke.py#L64) |
| function | `_trin_1_units` | `(led)` | Kører BEGGE units den kode du tror? | [src](../../../scripts/e2e_indbakke.py#L68) |
| function | `_trin_2_kilde_skriver` | `(led, bruger)` | En ÆGTE kilde skriver en post — gennem `registrer_kilde`, ikke SQL. | [src](../../../scripts/e2e_indbakke.py#L105) |
| function | `_trin_3_visningen` | `(led, bruger, kid)` | Står posten i visningen? Kørt med den rigtige interpreter. | [src](../../../scripts/e2e_indbakke.py#L140) |
| function | `_trin_4_prompten` | `(led, bruger, kid, session_id)` | Det afgørende led: BÆRER PROMPTEN DEN? | [src](../../../scripts/e2e_indbakke.py#L164) |
| function | `_trin_5_gaten` | `(led, bruger)` | Nægter gaten en ægte mutation — og NAVNGIVER den posten? | [src](../../../scripts/e2e_indbakke.py#L200) |
| function | `_trin_6_genstart` | `(led, bruger)` | Overlever tælleren en procesgenstart? | [src](../../../scripts/e2e_indbakke.py#L231) |
| function | `_trin_7_done` | `(led, bruger, kid)` | `inbox_done` lukker den, visningen falder, og posten kan STADIG findes. | [src](../../../scripts/e2e_indbakke.py#L258) |
| function | `_trin_8_intet_i_chatten` | `(led, session_id, foer)` | Er noget sivet ind i chatten som en assistant-besked? | [src](../../../scripts/e2e_indbakke.py#L287) |
| function | `_trin_9_tavse_fejlformer` | `(led, bruger)` | De tre tal huset kender som tavse fejlformer. | [src](../../../scripts/e2e_indbakke.py#L305) |
| function | `_chat_antal` | `(session_id)` | — | [src](../../../scripts/e2e_indbakke.py#L385) |
| function | `_ryd` | `(bruger, kid)` | Luk en testpost. Kaster aldrig — oprydning må ikke vælte rapporten. | [src](../../../scripts/e2e_indbakke.py#L396) |
| function | `main` | `()` | — | [src](../../../scripts/e2e_indbakke.py#L408) |

## `scripts/enforce_commit_hygiene.py`
_Pre-commit hook: catch kitchen-sink commits._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_generated_reference` | `(path)` | Generated docs-drift outputs are build artifacts, not an independent scope domain. | [src](../../../scripts/enforce_commit_hygiene.py#L81) |
| function | `_staged_files` | `()` | — | [src](../../../scripts/enforce_commit_hygiene.py#L87) |
| function | `_classify` | `(path)` | — | [src](../../../scripts/enforce_commit_hygiene.py#L97) |
| function | `_merge_in_progress` | `()` | A merge commit combines commits that already passed this gate one by | [src](../../../scripts/enforce_commit_hygiene.py#L102) |
| function | `main` | `()` | — | [src](../../../scripts/enforce_commit_hygiene.py#L114) |

## `scripts/enforce_test_coverage.py`
_Pre-commit hook: enforces test coverage for core/ code changes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_is_covered` | `(path)` | Check if a file path falls under a directory we enforce tests for. | [src](../../../scripts/enforce_test_coverage.py#L244) |
| function | `_expected_test_path` | `(staged_path, repo_root=…)` | Given a staged file path like 'core/services/foo.py', | [src](../../../scripts/enforce_test_coverage.py#L249) |
| function | `main` | `(argv=…)` | Entry point.  Accept optional --repo-root to override REPO_ROOT. | [src](../../../scripts/enforce_test_coverage.py#L275) |

## `scripts/eval_contextual_resolution.py`
_Isoleret evaluering af Contextual Resolution mod det frosne corpus (P5, L4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_account_home` | `()` | — | [src](../../../scripts/eval_contextual_resolution.py#L75) |
| function | `production_db_path` | `()` | — | [src](../../../scripts/eval_contextual_resolution.py#L86) |
| function | `resolve_db_path` | `(explicit=…)` | — | [src](../../../scripts/eval_contextual_resolution.py#L90) |
| function | `_load_corpus` | `()` | — | [src](../../../scripts/eval_contextual_resolution.py#L106) |
| function | `_thread_titles` | `(corpus)` | — | [src](../../../scripts/eval_contextual_resolution.py#L110) |
| function | `_expected_threads` | `(msg)` | — | [src](../../../scripts/eval_contextual_resolution.py#L118) |
| function | `_selected_refs` | `(res)` | — | [src](../../../scripts/eval_contextual_resolution.py#L122) |
| function | `_seed_sources` | `(corpus)` | Indlæs corpus som kildernes input i throwaway-DB'en. | [src](../../../scripts/eval_contextual_resolution.py#L126) |
| function | `_is_obligation` | `(msg)` | Er beskeden et uindfriet paalaeg (en aaben loekke) — eller blot samtale? | [src](../../../scripts/eval_contextual_resolution.py#L238) |
| function | `_matches_thread` | `(ref, thread_id, ref_to_thread)` | En kandidat rammer en tråd hvis dens ref hører til tråden i corpus. | [src](../../../scripts/eval_contextual_resolution.py#L255) |
| function | `evaluate` | `(corpus, *, session_id=…)` | Kør resolveren over corpus og sammenlign med expected. | [src](../../../scripts/eval_contextual_resolution.py#L260) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/eval_contextual_resolution.py#L331) |

