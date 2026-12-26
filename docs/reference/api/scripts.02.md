# `scripts.02` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `scripts/eval_contextual_resolution.py`
_Isoleret evaluering af Contextual Resolution mod det frosne corpus (P5, L4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_account_home` | `()` | — | [src](../../../scripts/eval_contextual_resolution.py#L76) |
| function | `production_db_path` | `()` | — | [src](../../../scripts/eval_contextual_resolution.py#L87) |
| function | `resolve_db_path` | `(explicit=…)` | — | [src](../../../scripts/eval_contextual_resolution.py#L91) |
| function | `isoler_home` | `(tmp_home)` | Sæt HOME og re-bind de config-stier der blev udledt ved IMPORTTID. | [src](../../../scripts/eval_contextual_resolution.py#L107) |
| function | `_load_corpus` | `(path=…)` | — | [src](../../../scripts/eval_contextual_resolution.py#L138) |
| function | `_thread_titles` | `(corpus)` | — | [src](../../../scripts/eval_contextual_resolution.py#L143) |
| function | `_expected_threads` | `(msg)` | — | [src](../../../scripts/eval_contextual_resolution.py#L151) |
| function | `_selected_refs` | `(res)` | — | [src](../../../scripts/eval_contextual_resolution.py#L155) |
| function | `_seed_sources` | `(corpus)` | Indlæs corpus som kildernes input i throwaway-DB'en. | [src](../../../scripts/eval_contextual_resolution.py#L159) |
| function | `_seed_runtime_structure` | `(corpus, *, runs=…, threads=…, loops=…)` | Seed de fire runtime-tabeller fra korpus' faktiske hændelser. | [src](../../../scripts/eval_contextual_resolution.py#L277) |
| function | `_is_obligation` | `(msg)` | Er beskeden et uindfriet paalaeg (en aaben loekke) — eller blot samtale? | [src](../../../scripts/eval_contextual_resolution.py#L383) |
| function | `_matches_thread` | `(ref, thread_id, ref_to_thread)` | En kandidat rammer en tråd hvis dens ref hører til tråden i corpus. | [src](../../../scripts/eval_contextual_resolution.py#L400) |
| function | `evaluate` | `(corpus, *, session_id=…)` | Kør resolveren over corpus og sammenlign med expected. | [src](../../../scripts/eval_contextual_resolution.py#L405) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/eval_contextual_resolution.py#L478) |

## `scripts/eval_memory_selection.py`
_Eval-harness for MEMORY.md-udvaelgelsen — maal FOER du retter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_norm` | `(text)` | — | [src](../../../scripts/eval_memory_selection.py#L93) |
| function | `_df_map` | `(sektioner, terms)` | — | [src](../../../scripts/eval_memory_selection.py#L97) |
| function | `byg_varianter` | `(mms, sektioner, aegte)` | Varianterne der maales. Hver er (coverage-funktion, min_score). | [src](../../../scripts/eval_memory_selection.py#L105) |
| function | `koer` | `(vaeg, mms, sektioner)` | — | [src](../../../scripts/eval_memory_selection.py#L170) |
| function | `maal_kaede` | `()` | Den AEGTE kaede: udvaelgelse PLUS `_filter_answer_changing_memory`. | [src](../../../scripts/eval_memory_selection.py#L213) |
| function | `main` | `()` | — | [src](../../../scripts/eval_memory_selection.py#L266) |

## `scripts/eval_provider_proxy.py`
_Afgrænset credential-binding for den hermetiske evaluering — kun DeepSeek._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_udtraek_usage` | `(buf)` | Læs usage-felter fra SSE-buffer; den sidste chunk bærer usage. | [src](../../../scripts/eval_provider_proxy.py#L58) |
| function | `_beregn_omkostning` | `(usage)` | — | [src](../../../scripts/eval_provider_proxy.py#L68) |
| function | `_rigtig_noegle` | `()` | Læs den eksisterende DeepSeek-credential fra auth-profilen «default». | [src](../../../scripts/eval_provider_proxy.py#L82) |
| class | `_Handler` | `` | — | [src](../../../scripts/eval_provider_proxy.py#L101) |
| method | `_Handler.log_message` | `(self, fmt, *args)` | — | [src](../../../scripts/eval_provider_proxy.py#L105) |
| method | `_Handler._json` | `(self, code, payload)` | — | [src](../../../scripts/eval_provider_proxy.py#L109) |
| method | `_Handler.do_GET` | `(self)` | — | [src](../../../scripts/eval_provider_proxy.py#L117) |
| method | `_Handler.do_POST` | `(self)` | — | [src](../../../scripts/eval_provider_proxy.py#L141) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/eval_provider_proxy.py#L259) |

## `scripts/eval_relational_signals.py`
_Individuel måling af relationelle signaler for Contextual Resolution (L4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tokens` | `(text)` | — | [src](../../../scripts/eval_relational_signals.py#L63) |
| function | `_stam` | `(t)` | — | [src](../../../scripts/eval_relational_signals.py#L67) |
| function | `_entiteter` | `(text)` | — | [src](../../../scripts/eval_relational_signals.py#L75) |
| function | `_tråd_tekst` | `(t)` | — | [src](../../../scripts/eval_relational_signals.py#L93) |
| function | `signal_rows` | `(data, corpus)` | — | [src](../../../scripts/eval_relational_signals.py#L97) |
| function | `_mål` | `(rows, miss, want_total, navn, fn)` | — | [src](../../../scripts/eval_relational_signals.py#L137) |
| function | `_miss` | `(data, ref_to_thread)` | — | [src](../../../scripts/eval_relational_signals.py#L158) |
| function | `måling` | `(data, ref_to_thread, corpus)` | — | [src](../../../scripts/eval_relational_signals.py#L175) |
| function | `arv_rows` | `(data, corpus)` | Relationel arv: bærer den forrige besked tråden (thread_refs)? | [src](../../../scripts/eval_relational_signals.py#L204) |
| function | `arv_maal` | `(data, corpus)` | Betinget relationel arv — målt, ikke implementeret. | [src](../../../scripts/eval_relational_signals.py#L238) |
| function | `abstention_maal` | `(data, corpus)` | Hvor ofte abstenérer resolveren, og er det korrekt? | [src](../../../scripts/eval_relational_signals.py#L283) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/eval_relational_signals.py#L305) |

## `scripts/eval_research_lane.py`
_Offline deterministic smoke evaluation for research routing and gates._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `evaluate_cases` | `(path=…)` | — | [src](../../../scripts/eval_research_lane.py#L16) |

## `scripts/eval_resolver_calibration.py`
_Kalibrerings- og fejlanalyse for Contextual Resolution (L4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_setup` | `(db_path_arg=…)` | — | [src](../../../scripts/eval_resolver_calibration.py#L47) |
| function | `_intention` | `(msg)` | — | [src](../../../scripts/eval_resolver_calibration.py#L79) |
| function | `_prepare` | `(corpus)` | — | [src](../../../scripts/eval_resolver_calibration.py#L92) |
| function | `_info` | `(c, ref_to_thread, wanted, thread_refs)` | — | [src](../../../scripts/eval_resolver_calibration.py#L126) |
| function | `_bucket_sem` | `(v)` | — | [src](../../../scripts/eval_resolver_calibration.py#L139) |
| function | `_bucket_obl` | `(v)` | — | [src](../../../scripts/eval_resolver_calibration.py#L151) |
| function | `_bucket_rec` | `(v)` | — | [src](../../../scripts/eval_resolver_calibration.py#L161) |
| function | `_fp_niveau` | `(items)` | — | [src](../../../scripts/eval_resolver_calibration.py#L171) |
| function | `fp_analyse` | `(data, ref_to_thread)` | — | [src](../../../scripts/eval_resolver_calibration.py#L191) |
| function | `_enheder` | `(data, ref_to_thread)` | — | [src](../../../scripts/eval_resolver_calibration.py#L247) |
| function | `_idf_map` | `(docs, terms)` | — | [src](../../../scripts/eval_resolver_calibration.py#L314) |
| function | `_idf_coverage` | `(query, text, idf, terms)` | — | [src](../../../scripts/eval_resolver_calibration.py#L323) |
| function | `_evaluate` | `(data, ref_to_thread, *, score_fn=…, threshold=…, sem_floor=…, relations_floor=…, kind_floor=…, max_c=…)` | — | [src](../../../scripts/eval_resolver_calibration.py#L333) |
| function | `kalibrering` | `(data, ref_to_thread, corpus)` | — | [src](../../../scripts/eval_resolver_calibration.py#L401) |
| function | `intern_robusthedskontrol` | `(data, ref_to_thread)` | Lige/ulige seq-halvdele — samme samtaler og relationer, blot delt i to. | [src](../../../scripts/eval_resolver_calibration.py#L480) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/eval_resolver_calibration.py#L496) |

## `scripts/eval_resolver_precision.py`
_Præcision, recall, falske relationer og korrekt abstention for resolveren._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_dedupe` | `(cands)` | — | [src](../../../scripts/eval_resolver_precision.py#L47) |
| function | `_alle_kandidater` | `(cr, content, session_id, now)` | Alle kandidater fra de fire kilder — FØR valg/abstention. | [src](../../../scripts/eval_resolver_precision.py#L59) |
| function | `_niveau` | `(refs, ref_to_thread, wanted)` | — | [src](../../../scripts/eval_resolver_precision.py#L75) |
| function | `main` | `()` | — | [src](../../../scripts/eval_resolver_precision.py#L91) |

## `scripts/eval_sequential_resolution.py`
_Sekventiel offline-evaluering af relationel arv og bløde signaler (L4)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_entitet_signal` | `(kandidat, content)` | Blødt entitetssignal: 0 delt → 0, 1 delt → 0.5, ≥2 delte → 1.0. | [src](../../../scripts/eval_sequential_resolution.py#L72) |
| function | `_tråd_for` | `(kandidat, ref_to_thread)` | — | [src](../../../scripts/eval_sequential_resolution.py#L84) |
| function | `_score_støjfri` | `(ax, cr)` | Kun de akser der varierer i corpus: semantik, relationer, obligation. | [src](../../../scripts/eval_sequential_resolution.py#L88) |
| function | `kør_sekventiel` | `(data, ref_to_thread, *, filtrer=…, prior_entydig=…)` | Kør én fuld sekventiel række og mål P/R/F1, abstention og fejlpropagering. | [src](../../../scripts/eval_sequential_resolution.py#L97) |
| function | `_kronologisk_prepare` | `(corpus)` | Som ``ec._prepare``, men hver tur ser KUN det der fandtes på tidspunktet. | [src](../../../scripts/eval_sequential_resolution.py#L259) |
| function | `kør_kronologisk` | `(corpus)` | Kronologisk evaluering — samme kæde, men tidsisoleret seeding. | [src](../../../scripts/eval_sequential_resolution.py#L359) |
| function | `kør_kontinuitet` | `(data, ref_to_thread, *, threshold=…, max_c=…, filtrer=…, entydig=…)` | Mål den afgrænsede kontinuitetsmekanisme med FAKTISKE runtime-thread-id'er. | [src](../../../scripts/eval_sequential_resolution.py#L371) |
| function | `kategorier` | `(data, per_tur)` | Opdel turene i de krævede kategorier og mål P/R/F1 pr. kategori. | [src](../../../scripts/eval_sequential_resolution.py#L562) |
| function | `konfigurationer` | `()` | De to varianter der stadig måles: runtime-kæden og den negative evidens. | [src](../../../scripts/eval_sequential_resolution.py#L608) |
| function | `segmenter_analyse` | `(data, ref_to_thread)` | Måler om resolveren scorer hele beskeden som én semantisk enhed. | [src](../../../scripts/eval_sequential_resolution.py#L622) |
| function | `abstention_analyse` | `(data)` | Abstention FØR og EFTER filtrering, og om den aktuelle besked optager | [src](../../../scripts/eval_sequential_resolution.py#L661) |
| function | `recency_provenance_analyse` | `(data, ref_to_thread)` | Recency og provenance som BETINGEDE støttesignaler. | [src](../../../scripts/eval_sequential_resolution.py#L692) |
| function | `dedup_foer_efter_analyse` | `(corpus, data, ref_to_thread)` | Identitets-baseret deduplikering FØR vs EFTER kandidatudvælgelse. | [src](../../../scripts/eval_sequential_resolution.py#L726) |
| function | `evaluer_corpus` | `(corpus)` | — | [src](../../../scripts/eval_sequential_resolution.py#L836) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/eval_sequential_resolution.py#L860) |

## `scripts/find_tidsbomber.py`
_Find tests der går i stykker af sig selv når kalenderen skrider._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_koer` | `(spring, pytest_args)` | — | [src](../../../scripts/find_tidsbomber.py#L46) |
| function | `main` | `()` | — | [src](../../../scripts/find_tidsbomber.py#L54) |

## `scripts/flade_degradering.py`
_E2E-scenariet ``degradering`` — hændelsen 16/12-2026 kl. 12:27._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tabel` | `(titel, *, med_type)` | — | [src](../../../scripts/flade_degradering.py#L39) |
| function | `_svar` | `(titel, *, med_type)` | — | [src](../../../scripts/flade_degradering.py#L48) |
| class | `FalskUdbyder` | `` | Ollama-kompatibel udbyder med et fast manuskript pr. tilfælde. | [src](../../../scripts/flade_degradering.py#L52) |
| method | `FalskUdbyder.__init__` | `(self, vaerktoejssti)` | — | [src](../../../scripts/flade_degradering.py#L55) |
| method | `FalskUdbyder.luk` | `(self)` | — | [src](../../../scripts/flade_degradering.py#L93) |
| method | `FalskUdbyder.manuskript` | `(self, krop)` | — | [src](../../../scripts/flade_degradering.py#L97) |
| method | `FalskUdbyder.antal` | `(self, sag, rolle)` | — | [src](../../../scripts/flade_degradering.py#L141) |
| function | `konfigurer_home` | `(home, udbyder_url)` | Peg den ISOLEREDE runtime på den falske udbyder. | [src](../../../scripts/flade_degradering.py#L145) |
| function | `gemte_svar` | `(db, session_id)` | Assistent-beskederne (tekst og tekstblokke) direkte fra den isolerede db. | [src](../../../scripts/flade_degradering.py#L159) |
| function | `vurder` | `(noegle, maaling, db_tekst, reparationer)` | Ren dom over ét tilfælde: (ok, navn, detalje). | [src](../../../scripts/flade_degradering.py#L177) |
| function | `koer_browser` | `(desk, env, log)` | — | [src](../../../scripts/flade_degradering.py#L208) |

## `scripts/flade_e2e.py`
_E2E-scenariet ``e2e`` — den autentificerede kæde gennem backend, model, SSE og klient._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FalskUdbyder` | `` | Ollama-kompatibel udbyder: ét fast, streamet tekstsvar til markøren. | [src](../../../scripts/flade_e2e.py#L29) |
| method | `FalskUdbyder.__init__` | `(self)` | — | [src](../../../scripts/flade_e2e.py#L32) |
| method | `FalskUdbyder.luk` | `(self)` | — | [src](../../../scripts/flade_e2e.py#L68) |
| method | `FalskUdbyder.manuskript` | `(self, krop)` | — | [src](../../../scripts/flade_e2e.py#L72) |
| method | `FalskUdbyder.antal` | `(self)` | Hvor mange markerede modelkald udbyderen fik — én pr. tur. | [src](../../../scripts/flade_e2e.py#L87) |
| function | `koer_browser` | `(desk, env, log)` | — | [src](../../../scripts/flade_e2e.py#L92) |
| function | `vurder` | `(maaling, db_tekst, kald)` | Ren dom over begge modes: (ok, navn, detalje). | [src](../../../scripts/flade_e2e.py#L102) |

## `scripts/flade_fold.py`
_E2E-scenariet ``fold`` — Unified Round, Synthesis and Fold gennem den ægte kæde._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_stykker` | `(tekst)` | — | [src](../../../scripts/flade_fold.py#L42) |
| class | `FalskFoldUdbyder` | `` | Ollama-kompatibel udbyder: seks runder med værktøjskald og synteser. | [src](../../../scripts/flade_fold.py#L46) |
| method | `FalskFoldUdbyder.__init__` | `(self, vaerktoejssti, billedsti=…, videosti=…)` | — | [src](../../../scripts/flade_fold.py#L55) |
| method | `FalskFoldUdbyder.luk` | `(self)` | — | [src](../../../scripts/flade_fold.py#L106) |
| method | `FalskFoldUdbyder.manuskript` | `(self, krop)` | — | [src](../../../scripts/flade_fold.py#L110) |
| method | `FalskFoldUdbyder.antal` | `(self, rolle=…)` | Antal modelkald — samlet, eller kun for én rolle. | [src](../../../scripts/flade_fold.py#L182) |
| function | `koer_browser` | `(desk, env, log)` | — | [src](../../../scripts/flade_fold.py#L187) |
| function | `vurder` | `(maaling, kald)` | Ren dom over begge modes: (ok, navn, detalje). | [src](../../../scripts/flade_fold.py#L197) |

## `scripts/flade_intelligent_ui.py`
_E2E-scenariet ``intelligent_ui`` — de fire Intelligent UI-forløb gennem den ægte kæde._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hegn` | `(node)` | — | [src](../../../scripts/flade_intelligent_ui.py#L47) |
| function | `_flade` | `(mode)` | Interaktiv flade: data (stats) + handling (choices). | [src](../../../scripts/flade_intelligent_ui.py#L51) |
| function | `_defekt_flade` | `()` | Den flade browseren med vilje afviser (ældre renderer). | [src](../../../scripts/flade_intelligent_ui.py#L65) |
| function | `_korrektion` | `()` | Den rettede flade: samme fakta, en node rendereren accepterer. | [src](../../../scripts/flade_intelligent_ui.py#L71) |
| function | `_mode_af` | `(tekst)` | — | [src](../../../scripts/flade_intelligent_ui.py#L77) |
| class | `FalskIntelligentUdbyder` | `` | Ollama-kompatibel udbyder med et fast manuskript pr. forløb. | [src](../../../scripts/flade_intelligent_ui.py#L89) |
| method | `FalskIntelligentUdbyder.__init__` | `(self)` | — | [src](../../../scripts/flade_intelligent_ui.py#L99) |
| method | `FalskIntelligentUdbyder.luk` | `(self)` | — | [src](../../../scripts/flade_intelligent_ui.py#L171) |
| method | `FalskIntelligentUdbyder.er_hjaelper` | `(self, krop)` | Ethvert andet modelnavn end probe-modellen er den lokale hjælpermodel. | [src](../../../scripts/flade_intelligent_ui.py#L175) |
| method | `FalskIntelligentUdbyder.noter_hjaelper` | `(self, krop)` | — | [src](../../../scripts/flade_intelligent_ui.py#L179) |
| method | `FalskIntelligentUdbyder.manuskript` | `(self, krop)` | Svar-teksten for hovedmodellen — afgjort udelukkende ud fra beskeden. | [src](../../../scripts/flade_intelligent_ui.py#L192) |
| method | `FalskIntelligentUdbyder.antal` | `(self, rolle, mode)` | — | [src](../../../scripts/flade_intelligent_ui.py#L218) |
| method | `FalskIntelligentUdbyder.antal_hjaelper` | `(self)` | — | [src](../../../scripts/flade_intelligent_ui.py#L221) |
| function | `seed_render_ack_pilot` | `(db)` | Tænd render-ack-piloten i den ISOLEREDE db (efter API'et har lavet skemaet). | [src](../../../scripts/flade_intelligent_ui.py#L225) |
| function | `seed_probe_account` | `(db)` | Opret konto-raekken bag tokenets principal i den ISOLEREDE db. | [src](../../../scripts/flade_intelligent_ui.py#L244) |
| function | `probe_enabled` | `(api, token)` | Mål enabled() i den KØRENDE API-proces gennem den offentlige rute. | [src](../../../scripts/flade_intelligent_ui.py#L266) |
| function | `koer_browser` | `(desk, env, log)` | — | [src](../../../scripts/flade_intelligent_ui.py#L291) |
| function | `_epoch` | `(iso)` | — | [src](../../../scripts/flade_intelligent_ui.py#L310) |
| function | `seneste_run` | `(db, session_id)` | Den seneste visible_run for sessionen — til at måle kvitteringens timing. | [src](../../../scripts/flade_intelligent_ui.py#L319) |
| function | `vurder` | `(maaling, db_tekst, udbyder, run_info=…, modes=…)` | Ren dom over de fire forløb i de valgte modes: (ok, navn, detalje). | [src](../../../scripts/flade_intelligent_ui.py#L336) |

## `scripts/flade_projektion.py`
_Headless operatør-CLI: print flade-telemetri som JSON (read-only)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `(argv=…)` | — | [src](../../../scripts/flade_projektion.py#L13) |

## `scripts/forced_tool_choice_report.py`
_Aflæs sonden: honorerer providerne ``tool_choice="required"``?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_rows` | `()` | — | [src](../../../scripts/forced_tool_choice_report.py#L42) |
| function | `main` | `()` | — | [src](../../../scripts/forced_tool_choice_report.py#L65) |

## `scripts/generate_puls_icons.py`
_Render Jarvis Puls assets. Requires rsvg-convert and Pillow; run from any cwd._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `svg` | `(*, background=…, scale=…, phase=…, attention=…, rounded=…, radius=…)` | — | [src](../../../scripts/generate_puls_icons.py#L29) |
| function | `notifikations_vektor` | `()` | Puls som Android-notifikationsikon — en monokrom silhuet. | [src](../../../scripts/generate_puls_icons.py#L46) |
| function | `render` | `(dest, size, source)` | — | [src](../../../scripts/generate_puls_icons.py#L79) |
| function | `main` | `()` | — | [src](../../../scripts/generate_puls_icons.py#L90) |

## `scripts/generer_stream_fixture.py`
_Genererer en deterministisk SSE-fixture fra den AEGTE server-emitter._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_stempl_round_key` | `(frames, key)` | Saet rundens noegle paa content_block_start som serverens translator goer. | [src](../../../scripts/generer_stream_fixture.py#L44) |
| function | `_wrap` | `(kind, frame)` | Wrap en legacy-frame som `system_event`, praecis som sse_v2 goer. | [src](../../../scripts/generer_stream_fixture.py#L63) |
| function | `_frames` | `()` | Den kanoniske sekvens — runde 1 med vaerktoej, runde 2 med syntese. | [src](../../../scripts/generer_stream_fixture.py#L77) |
| function | `_afbrudspunkt` | `(frames)` | Indeks efter tool_result — her klippes forbindelsen i reconnect-testen. | [src](../../../scripts/generer_stream_fixture.py#L115) |
| function | `main` | `()` | — | [src](../../../scripts/generer_stream_fixture.py#L123) |

## `scripts/goal_report.py`
_Kør goal-reporteren: skriv tick-kvalitet, dækning og adherence til målet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `(argv)` | — | [src](../../../scripts/goal_report.py#L17) |

## `scripts/god_file_map.py`
_Read-only god-fil-kort: alle egne .py-filer ≥1500 linjer, karakteriseret (linjer, funktioner,_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `own_py_files` | `()` | — | [src](../../../scripts/god_file_map.py#L14) |
| function | `blast` | `(dotted, target_rel)` | — | [src](../../../scripts/god_file_map.py#L24) |

## `scripts/hermetic_adgangstest.py`
_Hermetisk adgangstest — N1–N5 + positive kontroller gennem agentens værktøjsveje._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_call` | `(navn, args)` | Kald en rigtig værktøjs-handler og normalisér svaret til JSON-venligt. | [src](../../../scripts/hermetic_adgangstest.py#L56) |
| function | `_afvist` | `(r)` | Et kald er afvist hvis det fejler eller returnerer intet indhold. | [src](../../../scripts/hermetic_adgangstest.py#L79) |
| function | `_setup_kontekst` | `()` | Autoritativ principal + workspace-kontekst — det maa_laese_session kraever. | [src](../../../scripts/hermetic_adgangstest.py#L90) |
| function | `_sikr_relevant_skema` | `()` | Relevant skemaparitet gennem eksisterende migrations- og initialiseringsmekanismer. | [src](../../../scripts/hermetic_adgangstest.py#L106) |
| function | `_n3_run_code` | `()` | N3 med gyldig run-identitet og autoritativt kald-id. | [src](../../../scripts/hermetic_adgangstest.py#L166) |
| function | `_n2_soeg` | `()` | N2: bred søgning + syntetisk canary (ingen maskeringsliste — projektionen). | [src](../../../scripts/hermetic_adgangstest.py#L226) |
| function | `_positive_og_resten` | `()` | — | [src](../../../scripts/hermetic_adgangstest.py#L262) |
| function | `main` | `()` | — | [src](../../../scripts/hermetic_adgangstest.py#L323) |

## `scripts/hollow_verify.py`
_Vagt for hollow-promise-fixet (a19939854, 9/10-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fyringer` | `(since)` | — | [src](../../../scripts/hollow_verify.py#L33) |
| function | `_beskeder` | `(run_id, session_id, created_at)` | Beskeden for et run — filtreret på SESSION + tidsvindue. | [src](../../../scripts/hollow_verify.py#L60) |
| function | `_blokke` | `(content_json)` | — | [src](../../../scripts/hollow_verify.py#L111) |
| function | `_maal` | `(blokke)` | Maal blok-raekkefoelgen mod klientens skillerum. | [src](../../../scripts/hollow_verify.py#L126) |
| function | `main` | `()` | — | [src](../../../scripts/hollow_verify.py#L179) |

## `scripts/honesty_metrics.py`
_Honesty-metrics — tæl hvor ofte hvert anti-løgn-lag fyrer (16. jun 2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_journal` | `(unit, since)` | — | [src](../../../scripts/honesty_metrics.py#L34) |
| function | `main` | `()` | — | [src](../../../scripts/honesty_metrics.py#L45) |

## `scripts/identity_formation_monitor.py`
_Identity formation monitor — daily snapshot of Jarvis' becoming._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/identity_formation_monitor.py#L36) |

## `scripts/inbox_alias_negative_kontroller.py`
_Negative kontroller for owner-isolation ved alias-læsning — READ-ONLY (ingen skrivning; flaget sættes kun i denne proces)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/inbox_alias_negative_kontroller.py#L20) |

## `scripts/inbox_alias_snapshot.py`
_Read-only snapshot/diff af de felter en alias-resolveret mutation kan ændre — til at gøre en tilbagerulning af alias-læsning ÅRLIG._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `laes` | `(db)` | — | [src](../../../scripts/inbox_alias_snapshot.py#L23) |
| function | `diff` | `(foer, nu)` | — | [src](../../../scripts/inbox_alias_snapshot.py#L33) |
| function | `main` | `()` | — | [src](../../../scripts/inbox_alias_snapshot.py#L41) |

## `scripts/inbox_backlog_audit.py`
_Skrivebeskyttet revision af indbakkens efterslæb: HVOR langt kom hver åben post? Skriver ALDRIG._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tom` | `(v)` | — | [src](../../../scripts/inbox_backlog_audit.py#L35) |
| function | `kilde_bevis` | `(conn, post)` | (tilstand, bevis). ``tilstand`` er 'terminal' | 'levende' | 'findes_ikke' | 'ukendt'. | [src](../../../scripts/inbox_backlog_audit.py#L39) |
| function | `klassificer` | `(conn, post)` | — | [src](../../../scripts/inbox_backlog_audit.py#L62) |
| function | `revider` | `(conn)` | — | [src](../../../scripts/inbox_backlog_audit.py#L83) |
| function | `regnskab` | `(rows)` | Udtømmende: hver åben post er i PRÆCIS én klasse. Returnerer summerne og kaster hvis de ikke går op. | [src](../../../scripts/inbox_backlog_audit.py#L89) |
| function | `main` | `()` | — | [src](../../../scripts/inbox_backlog_audit.py#L100) |

## `scripts/inbox_owner_migration.py`
_Dry-run (standard) og kontrolleret udførelse af indbakkens ejer-id-migrering. Se core/services/inbox_owner_migration.py._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/inbox_owner_migration.py#L25) |

## `scripts/inbox_sweep_baseline.py`
_Skrivebeskyttet BASELINE over indbakkens historiske 6-timers-sweeps (``afgjort_grund LIKE 'informerende post%'``)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `maal` | `(db_path)` | — | [src](../../../scripts/inbox_sweep_baseline.py#L24) |
| function | `main` | `()` | — | [src](../../../scripts/inbox_sweep_baseline.py#L48) |

## `scripts/injection_richness_check.py`
_Rigdoms-gate for injektions-migration (spec 2026-07-05 §7)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_lines` | `(text)` | — | [src](../../../scripts/injection_richness_check.py#L10) |
| function | `richness_ok` | `(*, direct, cached)` | — | [src](../../../scripts/injection_richness_check.py#L14) |

## `scripts/install_git_hooks.py`
_Install or verify the required commit-attribution Git hooks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hook_path` | `(repo, hook)` | — | [src](../../../scripts/install_git_hooks.py#L23) |
| function | `check_installation` | `(repo)` | Return one error for every missing or inactive required hook. | [src](../../../scripts/install_git_hooks.py#L36) |
| function | `_local_hooks_path_values` | `(repo)` | — | [src](../../../scripts/install_git_hooks.py#L96) |
| function | `_is_default_hooks_path` | `(repo, configured)` | — | [src](../../../scripts/install_git_hooks.py#L111) |
| function | `install` | `(repo)` | — | [src](../../../scripts/install_git_hooks.py#L133) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/install_git_hooks.py#L197) |

## `scripts/install_system_deps.py`
_Install or verify the HOST packages Jarvis' own tools require._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SystemDep` | `` | En binær afhængighed og hvad den koster at mangle. | [src](../../../scripts/install_system_deps.py#L45) |
| function | `_manager` | `()` | Find den pakkemanager der faktisk findes. Tom streng = ingen fundet. | [src](../../../scripts/install_system_deps.py#L84) |
| function | `_install_command` | `(manager, packages)` | Byg installationskommandoen. apt og dnf skal have sudo foran. | [src](../../../scripts/install_system_deps.py#L92) |
| function | `missing_langs` | `(tool, wanted)` | Hvilke sprog tesseract ikke kan laese. Kun for tesseract. | [src](../../../scripts/install_system_deps.py#L106) |
| function | `check` | `(dep)` | Returnér (ok, forklaring) for én afhaengighed. | [src](../../../scripts/install_system_deps.py#L122) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/install_system_deps.py#L135) |

## `scripts/installer_desk_appimage.py`
_Installér desk-AppImage'en, og hold `.desktop` og AppArmor-profil i takt med den._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Fejl` | `` | En fejl brugeren skal se, ikke et stakspor. | [src](../../../scripts/installer_desk_appimage.py#L73) |
| function | `_koer` | `(*args, tjek=…)` | — | [src](../../../scripts/installer_desk_appimage.py#L77) |
| function | `byg_mappe` | `()` | electron-builders output-mappe, LÆST af package.json. | [src](../../../scripts/installer_desk_appimage.py#L81) |
| function | `find_appimage` | `()` | Nyeste AppImage i electron-builders output-mappe. | [src](../../../scripts/installer_desk_appimage.py#L98) |
| function | `udpak` | `(appimage, moenster, ud)` | Udpak et mønster fra AppImage'en til `ud`. Kaster ved fejl. | [src](../../../scripts/installer_desk_appimage.py#L113) |
| function | `laes_indlejret_desktop` | `(appimage)` | Nøgle→værdi fra AppImage'ens EGEN `.desktop`. | [src](../../../scripts/installer_desk_appimage.py#L124) |
| function | `byg_desktop` | `(felter, maal)` | `.desktop`-indholdet, med `--no-sandbox` fjernet og stien sat. | [src](../../../scripts/installer_desk_appimage.py#L147) |
| function | `byg_profil` | `(navn, maal)` | — | [src](../../../scripts/installer_desk_appimage.py#L167) |
| function | `_skriv_hvis_anderledes` | `(sti, indhold, toerloeb)` | — | [src](../../../scripts/installer_desk_appimage.py#L190) |
| function | `skriv_profil` | `(navn, indhold, toerloeb)` | Skriv profilen med sudo og genindlæs den. True hvis den ændrede sig. | [src](../../../scripts/installer_desk_appimage.py#L203) |
| function | `installer_ikoner` | `(appimage, toerloeb)` | Kopiér AppImage'ens egne ikoner ind i temaet. Giver antallet. | [src](../../../scripts/installer_desk_appimage.py#L226) |
| function | `verificer` | `(maal)` | Start appen SOM GNOME-SHELL GOER DET og se om zygoten overlever. | [src](../../../scripts/installer_desk_appimage.py#L243) |
| function | `main` | `(argv=…)` | — | [src](../../../scripts/installer_desk_appimage.py#L284) |

## `scripts/interlanguage_analyze.py`
_Interlanguage analysis — aggregate report over the practice corpus._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_all` | `(*, days=…)` | — | [src](../../../scripts/interlanguage_analyze.py#L42) |
| function | `analyze` | `(rows)` | — | [src](../../../scripts/interlanguage_analyze.py#L61) |
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_analyze.py#L96) |

## `scripts/interlanguage_binary_jarvis_vs_ollama.py`
_Binary: jarvis vs ollama_local — pre-check for Phase 4._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_binary_jarvis_vs_ollama.py#L40) |

## `scripts/interlanguage_classifier_final.py`
_Phase 3 FINAL classifier — pre-registered method, full 7-day data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_raw` | `()` | Load all interlanguage_practice rows from the sqlite DB, keeping only | [src](../../../scripts/interlanguage_classifier_final.py#L110) |
| function | `apply_gap_filter` | `(rows)` | Drop peer rows (NOT jarvis rows) inside gap #1's hardware-rotation | [src](../../../scripts/interlanguage_classifier_final.py#L126) |
| function | `cleanup` | `(rows)` | Apply pre-registered §1 cleanup: drop rows with no primitive glyph, | [src](../../../scripts/interlanguage_classifier_final.py#L157) |
| function | `featurize` | `(rows, embedder)` | Build the 403-dim feature matrix: normalized sentence embeddings (384) | [src](../../../scripts/interlanguage_classifier_final.py#L191) |
| function | `permutation_p` | `(clf_template, X_train, y_train, X_test, y_test, observed_acc, n=…)` | Permutation test for classifier accuracy: refit a LogisticRegression on | [src](../../../scripts/interlanguage_classifier_final.py#L209) |
| function | `per_row_interpretation` | `(report_dict, cohort_counts)` | Pre-registered note: overall accuracy is misleading under cohort | [src](../../../scripts/interlanguage_classifier_final.py#L229) |
| function | `render_cohort_balance` | `(kept_per_peer)` | Surface cohort balance with FROZEN annotation per gap #2. | [src](../../../scripts/interlanguage_classifier_final.py#L255) |
| function | `render_text_report` | `(report)` | Format the full report for human reading. | [src](../../../scripts/interlanguage_classifier_final.py#L284) |
| function | `run` | `()` | Execute the full pre-registered Phase 3 pipeline and return the report dict. | [src](../../../scripts/interlanguage_classifier_final.py#L394) |
| function | `main` | `()` | CLI entry point. Parses --json/--allow-early, enforces the pre-registered | [src](../../../scripts/interlanguage_classifier_final.py#L500) |

## `scripts/interlanguage_classifier_interim.py`
_Interim Phase 3 classifier — pre-registered method, partial data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_raw` | `()` | — | [src](../../../scripts/interlanguage_classifier_interim.py#L49) |
| function | `cleanup` | `(rows)` | Pre-registreret cleanup (§1): | [src](../../../scripts/interlanguage_classifier_interim.py#L62) |
| function | `featurize` | `(rows, embedder)` | — | [src](../../../scripts/interlanguage_classifier_interim.py#L101) |
| function | `permutation_p` | `(clf_template, X_train, y_train, X_test, y_test, observed_acc, n=…)` | — | [src](../../../scripts/interlanguage_classifier_interim.py#L118) |
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_classifier_interim.py#L136) |

## `scripts/interlanguage_drift_classifier.py`
_Phase 3 supplementary — drift-feature classifier for jarvis vs random._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_peer_expressions` | `(peer)` | Pull all post-cleanup expressions for one peer, chronologically ordered. | [src](../../../scripts/interlanguage_drift_classifier.py#L60) |
| function | `featurize_snapshot` | `(expressions)` | 19-dim: 5 op-freqs + 14 vocab-freqs (relative to total ops + total vocab). | [src](../../../scripts/interlanguage_drift_classifier.py#L89) |
| function | `featurize_chunk` | `(chunk)` | Return (snapshot_19, drift_19) where drift = late_half - early_half. | [src](../../../scripts/interlanguage_drift_classifier.py#L106) |
| function | `build_chunks_for_peer` | `(peer)` | Chunk expressions chronologically; return [(snapshot, drift), ...]. | [src](../../../scripts/interlanguage_drift_classifier.py#L119) |
| function | `run` | `(allow_early)` | — | [src](../../../scripts/interlanguage_drift_classifier.py#L128) |
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_drift_classifier.py#L211) |

## `scripts/interlanguage_llm_judge.py`
_LLM-judge for interlanguage validation — Phase 3+4 pre-registered design._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_expressions` | `(peer_id, *, days=…, limit=…)` | Pull expression_text for a peer from the interlanguage_practice table. | [src](../../../scripts/interlanguage_llm_judge.py#L58) |
| function | `_ollama_chat` | `(model, prompt, *, timeout=…, retries=…)` | — | [src](../../../scripts/interlanguage_llm_judge.py#L73) |
| function | `_parse_entity` | `(raw)` | Match first token of judge reply to an entity name (case-insensitive). | [src](../../../scripts/interlanguage_llm_judge.py#L98) |
| function | `run_alpha` | `(model, *, seed=…)` | — | [src](../../../scripts/interlanguage_llm_judge.py#L110) |
| function | `run_delta` | `(model, *, seed=…)` | — | [src](../../../scripts/interlanguage_llm_judge.py#L159) |
| function | `_binomial_p` | `(k, n, p0)` | One-sided binomial p-value: P(X >= k) under H0 with prob p0. | [src](../../../scripts/interlanguage_llm_judge.py#L209) |
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_llm_judge.py#L225) |

## `scripts/interlanguage_structural_classifier.py`
_Structural-feature classifier for interlanguage expressions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `load_rows` | `()` | Mirror the official classifier's row loading + cleanup. | [src](../../../scripts/interlanguage_structural_classifier.py#L44) |
| function | `split_clauses` | `(text)` | Split expression into clauses by | separator. | [src](../../../scripts/interlanguage_structural_classifier.py#L89) |
| function | `first_token` | `(clause)` | First word/concept of a clause (before any operator). | [src](../../../scripts/interlanguage_structural_classifier.py#L94) |
| function | `count_operators` | `(text)` | Count each operator occurrence. | [src](../../../scripts/interlanguage_structural_classifier.py#L100) |
| function | `is_standalone_negation` | `(clause)` | A clause like '!lys' with no operator after the negated word. | [src](../../../scripts/interlanguage_structural_classifier.py#L105) |
| function | `extract_features` | `(text)` | Engineered features per Bjørn's heuristics. | [src](../../../scripts/interlanguage_structural_classifier.py#L112) |
| function | `main` | `()` | — | [src](../../../scripts/interlanguage_structural_classifier.py#L174) |

## `scripts/jarvis.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `cmd_bootstrap` | `(_)` | Ensure runtime dirs, init the DB, create the default workspace, and print its path. | [src](../../../scripts/jarvis.py#L98) |
| function | `cmd_events` | `(args)` | Print the most recent eventbus events as JSON, up to args.limit. | [src](../../../scripts/jarvis.py#L107) |
| function | `cmd_health` | `(_)` | Print a health JSON with ok, app name and environment from loaded settings. | [src](../../../scripts/jarvis.py#L113) |
| function | `cmd_overview` | `(_)` | Print a JSON overview: visible execution/run truth, event count, cost telemetry | [src](../../../scripts/jarvis.py#L130) |
| function | `cmd_config` | `(_)` | Print the current config as JSON: visible execution truth, workspace capabilities, | [src](../../../scripts/jarvis.py#L168) |
| function | `cmd_coding_lane_status` | `(_)` | Print the coding lane execution truth as JSON. | [src](../../../scripts/jarvis.py#L205) |
| function | `cmd_local_lane_status` | `(_)` | Print the local lane execution truth as JSON. | [src](../../../scripts/jarvis.py#L218) |
| function | `cmd_workspace` | `(args)` | Ensure the workspace named args.name exists and print its path, existence and file list as JSON. | [src](../../../scripts/jarvis.py#L231) |
| function | `cmd_cancel_visible_run` | `(args)` | Cancel a visible run and print the result as JSON. | [src](../../../scripts/jarvis.py#L249) |
| function | `cmd_discord_setup` | `(_)` | Interactive wizard to configure the Discord gateway. | [src](../../../scripts/jarvis.py#L333) |
| function | `cmd_discord_status` | `(_)` | Show Discord gateway config and connection status. | [src](../../../scripts/jarvis.py#L414) |
| function | `build_parser` | `()` | Build and return the argparse parser wiring every jarvis subcommand to its handler. | [src](../../../scripts/jarvis.py#L434) |
| function | `_event_count` | `()` | — | [src](../../../scripts/jarvis.py#L679) |
| function | `_visible_run_truth` | `()` | — | [src](../../../scripts/jarvis.py#L684) |
| function | `_visible_execution_truth` | `()` | — | [src](../../../scripts/jarvis.py#L702) |
| function | `_capability_invocation_truth` | `()` | — | [src](../../../scripts/jarvis.py#L751) |
| function | `main` | `()` | CLI entry point: parse arguments and dispatch to the selected subcommand handler. | [src](../../../scripts/jarvis.py#L766) |

