# `core.services.25` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/ptc_bridge.py`
_PT-004: broen mellem den indhegnede runtime og hostens værktøjs-gateway._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FrameError` | `` | En ramme der ikke kan genbygges. Bærer den navngivne grund. | [src](../../../core/services/ptc_bridge.py#L95) |
| method | `FrameError.__init__` | `(self, message, *, call_id=…)` | — | [src](../../../core/services/ptc_bridge.py#L98) |
| class | `_LosslessViolation` | `` | Markør for en værdi som ``json.loads`` så, men som ikke er tabsfri JSON. | [src](../../../core/services/ptc_bridge.py#L103) |
| method | `_LosslessViolation.__init__` | `(self, reason)` | — | [src](../../../core/services/ptc_bridge.py#L108) |
| class | `Call` | `` | Ét værktøjskald som programmet har bedt om. | [src](../../../core/services/ptc_bridge.py#L113) |
| class | `DispatchResult` | `` | Hvad værten svarede. ``ok=False`` bliver en rejection i programmet. | [src](../../../core/services/ptc_bridge.py#L122) |
| class | `BridgeOutcome` | `` | Resultatet af én bro-kørsel, uafhængigt af programmets eget udfald. | [src](../../../core/services/ptc_bridge.py#L131) |
| method | `BridgeOutcome.call_count` | `(self)` | — | [src](../../../core/services/ptc_bridge.py#L149) |
| function | `_finite_int` | `(value)` | Kun ægte heltal. ``True``/``1.0``/``nan`` er ikke en call-id. | [src](../../../core/services/ptc_bridge.py#L153) |
| function | `_extract_call_id_prefix` | `(data)` | Udtræk et gyldigt call-id fra starten af en afvist/for stor ramme. | [src](../../../core/services/ptc_bridge.py#L162) |
| function | `_parse_json_int` | `(raw_num)` | Afvis ``-0`` og heltal uden for JS' sikre heltalsområde under parsing. | [src](../../../core/services/ptc_bridge.py#L170) |
| function | `_parse_json_float` | `(raw_num)` | Afvis ikke-endelige kommatal og ``-0.0`` under parsing. | [src](../../../core/services/ptc_bridge.py#L182) |
| function | `_parse_json_constant` | `(raw_const)` | Afvis ikke-standard JSON-konstanter som ``NaN`` og ``Infinity``. | [src](../../../core/services/ptc_bridge.py#L194) |
| function | `_validate_lossless_value` | `(root)` | Validér iterativt at ``root`` kan overføres tabsfrit som JSON til/fra JS. | [src](../../../core/services/ptc_bridge.py#L201) |
| function | `parse_frame` | `(line)` | Validér og GENBYG én ramme. Kaster ``FrameError`` ved ugyldig ramme. | [src](../../../core/services/ptc_bridge.py#L259) |
| function | `_safe_error_text` | `(text)` | Gør en fejltekst garanteret gyldig UTF-8 så fejlsvar aldrig kan kaste. | [src](../../../core/services/ptc_bridge.py#L315) |
| function | `_encode_error_reply` | `(call_id, message)` | Byg et garanteret gyldigt JSON-fejlsvar inden for ``MAX_REPLY_BYTES``. | [src](../../../core/services/ptc_bridge.py#L325) |
| function | `_serialize_reply` | `(call_id, result)` | Serialisér ét svar tabsfrit før kølægning; returnerer altid gyldig JSON-line. | [src](../../../core/services/ptc_bridge.py#L347) |
| function | `encode_reply` | `(call_id, result)` | Byg ét svar. Felterne er eksplicitte, så intet fra et kald lækker med. | [src](../../../core/services/ptc_bridge.py#L376) |
| function | `_reject_oversized_line` | `(head, outcome, limit)` | Registrér en linje over buffer-loftet og svar deterministisk ved gyldigt id. | [src](../../../core/services/ptc_bridge.py#L381) |
| function | `accept_frame` | `(line, outcome, er_afbrudt)` | Tolk én linje: ``(behold, kald, øjeblikkeligt svar)``. | [src](../../../core/services/ptc_bridge.py#L392) |
| function | `_handle_line` | `(line, dispatch, outcome, er_afbrudt)` | Synkron variant af én linje — bruges af tests og som serialiseret sti. | [src](../../../core/services/ptc_bridge.py#L434) |
| function | `_drain_replies` | `(replies, outcome)` | Tøm svar-køen i LÆSER-tråden, så kun én tråd rører ``outcome``. | [src](../../../core/services/ptc_bridge.py#L450) |
| function | `run_bridge` | `(proc, sinks, *, control_fd, in_fd, dispatch, deadline, er_afbrudt=…, max_parallel=…)` | Kør den interaktive transport indtil processen er færdig eller fristen ramt. | [src](../../../core/services/ptc_bridge.py#L466) |

## `core/services/ptc_dispatch.py`
_PT-005: ejeren af ``dispatch`` — subkald gennem den EKSISTERENDE gateway._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `DispatchContext` | `` | Hvad et subkald arver fra den kørsel det lever i. | [src](../../../core/services/ptc_dispatch.py#L80) |
| function | `authorized_bindings` | `(*, role, scope)` | De værktøjsnavne PTC-programmet må se — den AKTUELLE toolbox. | [src](../../../core/services/ptc_dispatch.py#L114) |
| function | `for_run` | `(*, run_id, round_key, session_id=…, tool_scope=…, role=…, mandate=…, target=…, owner=…, workspace=…, allow_mutations=…, allow_presentation=…, parent_call_id=…)` | Byg konteksten fra den kørende kørsel. | [src](../../../core/services/ptc_dispatch.py#L134) |
| function | `_resolve_name` | `(call)` | Pak ``call_loaded_tool`` ud, så scope og effektklasse ser det egentlige navn. | [src](../../../core/services/ptc_dispatch.py#L177) |
| function | `_outcome_of` | `(raw)` | (afregnings-udfald, ok, fejltekst) ud fra gatewayens svar. | [src](../../../core/services/ptc_dispatch.py#L189) |
| class | `_ScheduledSlot` | `` | Én billet i den ordnede dispatch-kø. Sammenlignes altid på identitet. | [src](../../../core/services/ptc_dispatch.py#L206) |
| method | `_ScheduledSlot.__init__` | `(self, *, exclusive)` | — | [src](../../../core/services/ptc_dispatch.py#L211) |
| class | `_OrderedScheduler` | `` | Ordnet dispatch-scheduler med dynamisk ``exclusive_active``-barriere. | [src](../../../core/services/ptc_dispatch.py#L215) |
| method | `_OrderedScheduler.__init__` | `(self, *, max_parallel=…)` | — | [src](../../../core/services/ptc_dispatch.py#L225) |
| method | `_OrderedScheduler._can_prepare` | `(self, slot)` | — | [src](../../../core/services/ptc_dispatch.py#L234) |
| method | `_OrderedScheduler.acquire_prepare` | `(self, *, exclusive, er_afbrudt=…)` | Stil kaldet i FIFO-kø og vent til barrieren og kapaciteten tillader start. | [src](../../../core/services/ptc_dispatch.py#L243) |
| method | `_OrderedScheduler.abort_prepare` | `(self, slot)` | Frigiv ``prepare``-fasen hvis port 3 eller port 4 afviste eller fejlede. | [src](../../../core/services/ptc_dispatch.py#L278) |
| method | `_OrderedScheduler.enter_flight` | `(self, slot)` | Skift fra serialiseret ``prepare`` til ``execute`` (port 5). | [src](../../../core/services/ptc_dispatch.py#L288) |
| method | `_OrderedScheduler.commit_phase` | `(self)` | Serialisér port 6 (``afregn`` / ``noter_ukendt_udfald``). | [src](../../../core/services/ptc_dispatch.py#L303) |
| method | `_OrderedScheduler.finish_flight` | `(self, slot)` | Frigiv ``in_flight`` og (for ``exclusive``) barrieren EFTER port 6. | [src](../../../core/services/ptc_dispatch.py#L308) |
| function | `build_dispatch` | `(ctx, *, er_afbrudt=…, execute=…, max_parallel=…)` | Returnér den ``dispatch`` broen kalder — med alle porte og barriere håndhævet. | [src](../../../core/services/ptc_dispatch.py#L317) |
| function | `bindings_for` | `(ctx)` | Bindingerne der eksponeres i programmet for netop denne kørsel. | [src](../../../core/services/ptc_dispatch.py#L488) |
| function | `only_read_only` | `(names)` | Filtrér en navneliste til dem mutationsbarrieren vil slippe igennem. | [src](../../../core/services/ptc_dispatch.py#L505) |
| function | `toolbox_visible` | `(names)` | Bindinger et PTC-program må SE: de læsende OG de præsenterende. | [src](../../../core/services/ptc_dispatch.py#L518) |

## `core/services/ptc_run_code.py`
_PT-001/PT-003: ``run_code({code, description})``-overfladen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_invalid` | `(reason)` | — | [src](../../../core/services/ptc_run_code.py#L39) |
| function | `_validate` | `(arguments)` | — | [src](../../../core/services/ptc_run_code.py#L43) |
| function | `_project` | `(values)` | (viste værdier i rækkefølge, antal der ikke er vist helt). | [src](../../../core/services/ptc_run_code.py#L56) |
| function | `_store` | `(execution, references, caller)` | — | [src](../../../core/services/ptc_run_code.py#L73) |
| function | `run_code` | `(arguments, *, references=…, caller=…, limits=…, dispatch_ctx=…, er_afbrudt=…)` | Validér, kør indhegnet og returnér modellens kompakte projektion. | [src](../../../core/services/ptc_run_code.py#L94) |
| function | `_exec_run_code` | `(args)` | Handler: byg konteksten fra runtime og kør programmet gennem portene. | [src](../../../core/services/ptc_run_code.py#L189) |

## `core/services/ptc_runtime.py`
_PT-002/PT-004: indhegnet kørsel af ét TypeScript-program (programmatic tool calling)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_prelude` | `(fd_out, fd_in=…, tools=…)` | Koden der kører før programmet, så programmets linjenumre bevares. | [src](../../../core/services/ptc_runtime.py#L161) |
| class | `Limits` | `` | — | [src](../../../core/services/ptc_runtime.py#L190) |
| class | `Execution` | `` | — | [src](../../../core/services/ptc_runtime.py#L204) |
| class | `_Capture` | `` | Behold begyndelsen og slutningen inden for ``limit`` bytes; dræn resten. | [src](../../../core/services/ptc_runtime.py#L217) |
| method | `_Capture.__init__` | `(self, limit, *, keep_tail=…)` | — | [src](../../../core/services/ptc_runtime.py#L220) |
| method | `_Capture.feed` | `(self, chunk)` | — | [src](../../../core/services/ptc_runtime.py#L227) |
| method | `_Capture.truncated` | `(self)` | — | [src](../../../core/services/ptc_runtime.py#L238) |
| method | `_Capture.head` | `(self)` | — | [src](../../../core/services/ptc_runtime.py#L242) |
| method | `_Capture.text` | `(self)` | — | [src](../../../core/services/ptc_runtime.py#L245) |
| function | `_result` | `(status, *, stdout=…, stderr=…, exit_code=…, started=…, truncated=…)` | — | [src](../../../core/services/ptc_runtime.py#L256) |
| function | `_argv` | `(workdir, limits, timeout_s, node)` | — | [src](../../../core/services/ptc_runtime.py#L265) |
| function | `_kill_group` | `(proc)` | — | [src](../../../core/services/ptc_runtime.py#L304) |
| function | `_pump` | `(proc, sinks, deadline)` | Læs alle rør til EOF og vent på processen. True hvis fristen blev ramt. | [src](../../../core/services/ptc_runtime.py#L311) |
| function | `_refuse_constant` | `(name)` | — | [src](../../../core/services/ptc_runtime.py#L341) |
| function | `_frames` | `(capture)` | (node startede, inspicerede værdier, noget mangler). Streng JSON pr. linje. | [src](../../../core/services/ptc_runtime.py#L345) |
| function | `execute` | `(code, *, limits=…, bindings=…, dispatch=…, er_afbrudt=…)` | Kør ``code`` indhegnet. Kaster ikke ved fejl i programmet eller værten. | [src](../../../core/services/ptc_runtime.py#L365) |
| function | `_execute_in` | `(workdir, source, limits, timeout_s, node, started, names, dispatch, er_afbrudt)` | — | [src](../../../core/services/ptc_runtime.py#L411) |
| function | `_bridged_pump` | `(proc, sinks, in_fd, dispatch, deadline, er_afbrudt)` | Transporten med svar-kanal. Adskilt så den uden-bro-sti er urørt. | [src](../../../core/services/ptc_runtime.py#L496) |
| function | `run_typescript` | `(code, *, limits=…)` | Kun det kanoniske resultat. | [src](../../../core/services/ptc_runtime.py#L518) |

## `core/services/ptc_sdk.py`
_Typet TypeScript-SDK genereret fra tool-registryet — MN-EIU PT-001._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ToolCallError` | `` | Deterministisk fejl fra et mislykket vaerktoejskald med eksplicit ``toolName``. | [src](../../../core/services/ptc_sdk.py#L95) |
| method | `ToolCallError.__init__` | `(self, tool_name, message, *, code=…)` | — | [src](../../../core/services/ptc_sdk.py#L98) |
| method | `ToolCallError.toolName` | `(self)` | JS/DSH-kompatibelt alias for ``tool_name``. | [src](../../../core/services/ptc_sdk.py#L107) |
| function | `code_point_len` | `(text)` | Antal Unicode code points i ``text`` (maaler tegn, ikke raa bytes). | [src](../../../core/services/ptc_sdk.py#L112) |
| function | `utf8_byte_len` | `(text)` | Antal UTF-8-bytes for ``text`` (erstatning ved enlige surrogater). | [src](../../../core/services/ptc_sdk.py#L117) |
| function | `slice_code_points` | `(text, max_code_points, *, max_utf8_bytes=…)` | Klip ``text`` paa hele Unicode code points (og valgfrit UTF-8-byte-loft). | [src](../../../core/services/ptc_sdk.py#L122) |
| class | `OutputSnapshot` | `` | Budgetteret model-projektion fra ``OutputLedger``. | [src](../../../core/services/ptc_sdk.py#L156) |
| class | `OutputLedger` | `` | Code-point-sikkert output-regnskab med fejlprioritet foer logs. | [src](../../../core/services/ptc_sdk.py#L170) |
| method | `OutputLedger.__init__` | `(self, *, max_code_points=…, max_utf8_bytes=…)` | — | [src](../../../core/services/ptc_sdk.py#L179) |
| method | `OutputLedger.max_code_points` | `(self)` | Maksimalt antal Unicode code points tilladt i projektionen. | [src](../../../core/services/ptc_sdk.py#L196) |
| method | `OutputLedger.max_utf8_bytes` | `(self)` | Valgfrit UTF-8-byte-loft haandhaevet paa hele code points. | [src](../../../core/services/ptc_sdk.py#L201) |
| method | `OutputLedger.error` | `(self)` | Registreret fejlbesked, eller ``None``. | [src](../../../core/services/ptc_sdk.py#L206) |
| method | `OutputLedger.record` | `(self, value)` | Tilfoej en inspiceret vaerdi eller log-post til regnskabet. | [src](../../../core/services/ptc_sdk.py#L210) |
| method | `OutputLedger.set_error` | `(self, message)` | Registrer en fejlbesked — reserveres ALTID foer logs ved projektion. | [src](../../../core/services/ptc_sdk.py#L215) |
| method | `OutputLedger.mark_truncated` | `(self)` | Markér at raa capture allerede blev afkortet opstroems. | [src](../../../core/services/ptc_sdk.py#L219) |
| method | `OutputLedger.snapshot` | `(self, *, full_result=…)` | Byg en deterministisk, code-point-sikker projektion inden for budgettet. | [src](../../../core/services/ptc_sdk.py#L223) |
| method | `OutputLedger.to_projection` | `(self, *, full_result=…)` | Returnér projektionen som et model-klart dict (bevarer 8K + ReferenceContract). | [src](../../../core/services/ptc_sdk.py#L296) |
| class | `OmittedTool` | `` | — | [src](../../../core/services/ptc_sdk.py#L317) |
| class | `PtcSdk` | `` | — | [src](../../../core/services/ptc_sdk.py#L323) |
| class | `_Untypable` | `` | Skemaet kan ikke oversaettes; beskeden er den navngivne grund. | [src](../../../core/services/ptc_sdk.py#L329) |
| function | `_literal` | `(value)` | — | [src](../../../core/services/ptc_sdk.py#L333) |
| function | `_key` | `(name)` | — | [src](../../../core/services/ptc_sdk.py#L341) |
| function | `_doc` | `(text, indent)` | JSDoc-blok, eller tom streng. `*/` i teksten maa ikke lukke blokken. | [src](../../../core/services/ptc_sdk.py#L345) |
| function | `_join` | `(parts, operator)` | — | [src](../../../core/services/ptc_sdk.py#L357) |
| function | `_ts_type` | `(schema, indent)` | Oversaet et JSON-skema til en TypeScript-type. | [src](../../../core/services/ptc_sdk.py#L364) |
| function | `_ts_object` | `(schema, indent)` | — | [src](../../../core/services/ptc_sdk.py#L421) |
| function | `_method` | `(function, name)` | — | [src](../../../core/services/ptc_sdk.py#L453) |
| function | `_function_of` | `(definition)` | — | [src](../../../core/services/ptc_sdk.py#L471) |
| function | `generate_sdk` | `(definitions)` | Ren funktion: tool-definitioner ind, `.d.ts` og udeladelser ud. | [src](../../../core/services/ptc_sdk.py#L478) |
| function | `generate_sdk_from_registry` | `(role=…, scope=…)` | Generer fra det levende registry. | [src](../../../core/services/ptc_sdk.py#L520) |
| function | `generate_sdk_for_toolbox` | `(names, *, role=…, scope=…)` | Generér SDK for praecis de bindinger programmet FAAR — ikke kataloget. | [src](../../../core/services/ptc_sdk.py#L534) |
| function | `write_sdk` | `(sdk, directory)` | Skriv SDK'et atomisk til `directory/jarvis-tools.d.ts`. | [src](../../../core/services/ptc_sdk.py#L555) |
| function | `generate_sdk_preamble` | `(*, fd_out=…, fd_in=…, tools=…, emit_ready=…)` | Generer ESM-SDK-preamble med captured intrinsics, variadisk ``inspect`` og ``ToolCallError``. | [src](../../../core/services/ptc_sdk.py#L905) |

## `core/services/published_files.py`
_Filer Jarvis har udgivet i en tur — så de kan hæfte sig på svaret._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nulstil_for_tests` | `()` | — | [src](../../../core/services/published_files.py#L46) |
| function | `note` | `(run_id, *, filename, url=…, mime_type=…, size_bytes=…, attachment_id=…, tool_use_id=…, metadata=…)` | Registrér at turen udgav en fil eller et billede. Kaster aldrig. | [src](../../../core/services/published_files.py#L51) |
| function | `take` | `(run_id)` | Hent og RYD turens udgivne filer. Tom liste hvis ingen. | [src](../../../core/services/published_files.py#L112) |
| function | `peek` | `(run_id, *, tool_use_id=…)` | Se turens poster UDEN at rydde dem. Tom liste hvis ingen. | [src](../../../core/services/published_files.py#L121) |
| function | `peek_efter_tool_use` | `(tool_use_id)` | Turens poster for ÉT værktøjskald — uden at vide hvilket run de ligger i. | [src](../../../core/services/published_files.py#L143) |
| function | `_bloktype` | `(mime)` | Hvilken renderer skal klienten bruge? | [src](../../../core/services/published_files.py#L168) |
| function | `as_blocks` | `(poster)` | Oversæt til content_json-blokke i samme form som vedhæftninger. | [src](../../../core/services/published_files.py#L184) |

## `core/services/push_dispatcher.py`
_Beslutter HVORNAAR og HVEM der skal pushes. Bygger paa run_event_log-suppression._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fcm_send` | `(token, data)` | — | [src](../../../core/services/push_dispatcher.py#L12) |
| function | `_owner_of_run` | `(run_id)` | — | [src](../../../core/services/push_dispatcher.py#L17) |
| function | `_push_to_user` | `(user_id, data)` | — | [src](../../../core/services/push_dispatcher.py#L24) |
| function | `_endpoint_host` | `(endpoint)` | Bare vaerten af et push-endpoint (fx ``web.push.apple.com``). | [src](../../../core/services/push_dispatcher.py#L38) |
| function | `_push_event` | `(kind, payload)` | Skriv ét push-udfald til events-tabellen (6/11-2026). | [src](../../../core/services/push_dispatcher.py#L52) |
| function | `_push_to_web` | `(user_id, data)` | Web-push — fjerde udgang (side-67aea8c5b6). Additiv: FCM/routing røres ikke. | [src](../../../core/services/push_dispatcher.py#L74) |
| function | `_route_or_blast` | `(user_id, data, kind)` | Flag ON → intelligent device-routing; OFF → gammel FCM-blast (bagudkompat). | [src](../../../core/services/push_dispatcher.py#L125) |
| function | `_last_assistant_preview` | `(session_id, *, width=…)` | Sidste assistant-beskeds tekst (trunkeret) til notifikations-preview. "" hvis ingen. | [src](../../../core/services/push_dispatcher.py#L150) |
| function | `_dispatch_run_done` | `(run_id)` | — | [src](../../../core/services/push_dispatcher.py#L168) |
| function | `on_run_done` | `(run_id)` | Kaldes fra detached_run finally. Planlaegger suppression-tjek efter grace. | [src](../../../core/services/push_dispatcher.py#L228) |
| function | `send_companion_push` | `(user_id, message, title=…)` | Proaktiv push til brugerens companion-enheder (mobil + desktop) via | [src](../../../core/services/push_dispatcher.py#L236) |
| function | `on_initiative` | `(user_id, text)` | — | [src](../../../core/services/push_dispatcher.py#L249) |
| function | `on_reminder` | `(user_id, text)` | — | [src](../../../core/services/push_dispatcher.py#L255) |
| function | `on_approval_requested` | `(user_id, envelope)` | — | [src](../../../core/services/push_dispatcher.py#L261) |

## `core/services/pushback.py`
_Pushback — three prompt-level mechanisms that give Jarvis a real voice_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_emit_pushback_telemetry` | `(section, *, triggered, reason=…, **fields)` | Log pushback section generation to eventbus for observability. | [src](../../../core/services/pushback.py#L34) |
| function | `_ambiguity_score` | `(message)` | Heuristic 0-1 ambiguity. Returns (score, reasons). | [src](../../../core/services/pushback.py#L67) |
| function | `_er_handlings_target` | `(target)` | Er ``target`` en handling en beslutning kan forbyde — eller en frase? | [src](../../../core/services/pushback.py#L175) |
| function | `_declared_signals` | `(directive_cue)` | Citerede signal-ord i beslutningens egen ``trigger_cue``. | [src](../../../core/services/pushback.py#L189) |
| function | `_conflict_with_decisions` | `(message)` | Check if the request appears to contradict an active behavioral decision. | [src](../../../core/services/pushback.py#L194) |
| function | `doubt_signal_section` | `(user_message)` | Render doubt as a prompt section. None when doubt is low. | [src](../../../core/services/pushback.py#L262) |
| function | `disagreement_invite_section` | `()` | Always-on reminder that pushback is welcome. Static text. | [src](../../../core/services/pushback.py#L300) |
| function | `_affective_pressure` | `(snapshot)` | Map the emotional snapshot to the feeling most likely to drive pushback. | [src](../../../core/services/pushback.py#L369) |
| function | `_marker_re` | `(marker)` | Markøren som HELT ORD — og ikke som første led i et sammensat ord. | [src](../../../core/services/pushback.py#L442) |
| function | `_staar_i_imperativ` | `(lower, marker)` | Står markøren som en ORDRE — i starten af beskeden eller efter et | [src](../../../core/services/pushback.py#L453) |
| function | `_har_pres_cue` | `(lower, marker, kort)` | Står et pres-cue i nærheden af markøren — før ELLER efter den? | [src](../../../core/services/pushback.py#L473) |
| function | `_marker_er_pres` | `(marker, lower, kort)` | Er markøren et pres eller et emne? Se kommentaren over `_PRESSURE_CUES`. | [src](../../../core/services/pushback.py#L498) |
| function | `_request_risk_evidence` | `(user_message)` | — | [src](../../../core/services/pushback.py#L532) |
| function | `affective_pushback_section` | `(user_message)` | Render feeling-driven pushback as bounded prompt guidance. | [src](../../../core/services/pushback.py#L557) |
| function | `_is_high_stakes` | `(user_message, reasoning_tier)` | — | [src](../../../core/services/pushback.py#L634) |
| function | `direction_confirm_section` | `(*, user_message, reasoning_tier)` | Inject a 'plan-first, confirm-before-tools' section for high-stakes | [src](../../../core/services/pushback.py#L641) |

## `core/services/query_language_bridge.py`
_Bro fra Bjoerns dansk til de engelske vektorer — foer et embedding-opslag._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `normalise_for_embedding` | `(text)` | Byt danske fagord til engelske foer et embedding-opslag. | [src](../../../core/services/query_language_bridge.py#L80) |
| function | `build_query_language_bridge_surface` | `(text=…)` | Observationsflade — hvad broen ville goere ved denne besked. | [src](../../../core/services/query_language_bridge.py#L103) |

## `core/services/quota_store.py`
_Kvote-regnskab pr. bruger/mode med daglig nulstilling (spec §21)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_today` | `()` | — | [src](../../../core/services/quota_store.py#L32) |
| function | `set_user_quota` | `(user_id, tier)` | Sæt en brugers eksplicitte tier (autoritativt i user_db). Owner kan give | [src](../../../core/services/quota_store.py#L36) |
| function | `get_tier` | `(user_id)` | Brugerens tier. user_db-tier (nyt autoritativt felt) vinder; ellers eksplicit | [src](../../../core/services/quota_store.py#L43) |
| function | `_limit_for` | `(kind, tier)` | — | [src](../../../core/services/quota_store.py#L75) |
| function | `_db_key` | `(user_id, kind)` | — | [src](../../../core/services/quota_store.py#L79) |
| function | `_get_used` | `(user_id, kind)` | — | [src](../../../core/services/quota_store.py#L83) |
| function | `check_quota` | `(user_id, kind)` | Status uden at forbruge. {allowed, tier, used, limit (None=ubegrænset), | [src](../../../core/services/quota_store.py#L92) |
| function | `consume_quota` | `(user_id, kind, amount=…)` | Forbrug `amount` af kvoten hvis muligt. Returnerer status (som check_quota) | [src](../../../core/services/quota_store.py#L109) |

## `core/services/r2_5_blocking_gate.py`
_R2.5 — conditional blocking gate._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_live_thresholds` | `()` | Settings-backed tærskler (config uden deploy, 2026-06-22); modul-konstanterne | [src](../../../core/services/r2_5_blocking_gate.py#L71) |
| function | `_heed_rate_24h` | `()` | — | [src](../../../core/services/r2_5_blocking_gate.py#L99) |
| function | `_publish_evaluation` | `(*, tier, threshold, unverified_effective, failed, heed_rate, blocked, reason)` | Gør gatens beslutning synlig OGSÅ når den siger nej. | [src](../../../core/services/r2_5_blocking_gate.py#L117) |
| function | `should_block_for_verification` | `(*, reasoning_tier)` | Decide whether to inject a 'stop and look back' block. | [src](../../../core/services/r2_5_blocking_gate.py#L150) |
| function | `r2_5_block_section` | `(reasoning_tier)` | Render the block as a high-priority awareness section, or None. | [src](../../../core/services/r2_5_blocking_gate.py#L329) |

## `core/services/r2_5_haandhaevelse.py`
_R2.5-håndhævelse — en blok der ikke kan ignoreres._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_nu` | `()` | — | [src](../../../core/services/r2_5_haandhaevelse.py#L58) |
| function | `aktiver` | `(blok, *, nu=…)` | Åbn håndhævelsen. Kaldes af R2.5, når den beslutter at blokere. | [src](../../../core/services/r2_5_haandhaevelse.py#L62) |
| function | `nulstil` | `()` | Luk håndhævelsen (tests og kill-switch). | [src](../../../core/services/r2_5_haandhaevelse.py#L76) |
| function | `er_bagdoer` | `(navn)` | — | [src](../../../core/services/r2_5_haandhaevelse.py#L84) |
| function | `er_mutation` | `(navn, argumenter=…)` | Samme klassifikation som verification_gate tæller efter. | [src](../../../core/services/r2_5_haandhaevelse.py#L88) |
| function | `_kiggede_tilbage_efter` | `(siden)` | Er der kommet et kig tilbage siden blokken blev sat? | [src](../../../core/services/r2_5_haandhaevelse.py#L103) |
| function | `_kvitter_adlydt` | `(siden)` | Blokeringen blev adlydt — skriv det som et udfald, lad den ikke stå åben. | [src](../../../core/services/r2_5_haandhaevelse.py#L118) |
| function | `_publicer` | `(kind, data)` | — | [src](../../../core/services/r2_5_haandhaevelse.py#L160) |
| function | `_aaben_blok` | `(nu)` | Den åbne blok, eller None. Løfter den hvis den er udløbet eller besvaret. | [src](../../../core/services/r2_5_haandhaevelse.py#L168) |
| function | `afvis_mutation` | `(navn, argumenter=…, *, run_id=…, session_id=…, nu=…)` | Afvisningsteksten hvis værktøjet ikke må køre nu, ellers None. | [src](../../../core/services/r2_5_haandhaevelse.py#L200) |
| function | `_rapporter_gentagelse` | `(navn, antal, *, run_id, session_id)` | Han prøver igen uden at kigge: gør det synligt (dedup = eskalerende tæller). | [src](../../../core/services/r2_5_haandhaevelse.py#L266) |

## `core/services/raesonnering_eksperiment.py`
_A/B: raesonnerer han paa mellem-runderne, eller ikke?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_procent` | `()` | — | [src](../../../core/services/raesonnering_eksperiment.py#L59) |
| function | `arm_for_run` | `(run_id, *, procent=…)` | "daempet" eller "fuld" — stabilt for et givet run_id, i enhver proces. | [src](../../../core/services/raesonnering_eksperiment.py#L71) |
| function | `daemp_krop` | `(krop, run_id, *, thinking_mode=…, procent=…)` | Returnerer (krop, blev_daempet) for en FOELGE-runde. | [src](../../../core/services/raesonnering_eksperiment.py#L93) |

## `core/services/raw_provider_capture.py`
_core/services/raw_provider_capture.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_advarsel_én_gang` | `(exc)` | Sig det ÉN gang hvis capture ikke kan skrive. | [src](../../../core/services/raw_provider_capture.py#L110) |
| function | `armeret` | `()` | Er capture tændt? Kaldes ÉN gang pr. stream, ikke pr. linje. | [src](../../../core/services/raw_provider_capture.py#L135) |
| function | `_rediger` | `(tekst)` | — | [src](../../../core/services/raw_provider_capture.py#L143) |
| function | `_walk` | `(obj, sti=…, dybde=…)` | Yield (nøglesti, typenavn) for hver nøgle i et parset event. | [src](../../../core/services/raw_provider_capture.py#L149) |
| function | `_roter_hvis_stor` | `()` | — | [src](../../../core/services/raw_provider_capture.py#L168) |
| function | `noter_linje` | `(*, provider, model, linje, linje_nr)` | Skriv én rå SSE-linje, som udbyderen sendte den. | [src](../../../core/services/raw_provider_capture.py#L177) |
| function | `noter_event` | `(*, provider, model, event)` | Registrér nøglestierne i et parset event i skema-indekset. | [src](../../../core/services/raw_provider_capture.py#L213) |
| function | `_skriv_skema` | `()` | Skriv det akkumulerede skema. Kaldes under _lock. | [src](../../../core/services/raw_provider_capture.py#L237) |
| function | `afslut_kald` | `()` | Flush skemaet ved kald-slut, så en kort stream ikke efterlader det tomt. | [src](../../../core/services/raw_provider_capture.py#L247) |
| function | `skema_rapport` | `()` | Læs det akkumulerede skema fra disk (til diagnose uden for streamen). | [src](../../../core/services/raw_provider_capture.py#L256) |
| function | `nulstil` | `()` | Ryd skema og capture. Til brug i tests og ved en ny målerunde. | [src](../../../core/services/raw_provider_capture.py#L268) |

## `core/services/reaction_review.py`
_Scoped, retractable reaction review on the existing self-review cadence/store._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `collect_evidence` | `(user_id, session_id)` | Resolve consent and exact ownership before reading bounded conversation. | [src](../../../core/services/reaction_review.py#L20) |
| function | `candidate` | `()` | At most one eligible scope replaces the ordinary scheduled review call. | [src](../../../core/services/reaction_review.py#L68) |
| function | `review_prompt` | `(evidence)` | Contextual interpretation without treating emojis as reward/authority. | [src](../../../core/services/reaction_review.py#L89) |
| function | `run_review` | `(evidence, *, min_hours_between=…)` | Reuse one scheduled review budget; revalidate before encrypted persistence. | [src](../../../core/services/reaction_review.py#L107) |
| function | `read_reviews` | `(user_id, session_id)` | No stale/opted-out/deleted evidence reaches a consumer, even after restart. | [src](../../../core/services/reaction_review.py#L149) |

## `core/services/read_before_write_guard.py`
_Read-before-write guard — prevents overwrite of existing files without prior read._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_cache_key` | `(session_id, abs_path)` | — | [src](../../../core/services/read_before_write_guard.py#L71) |
| function | `record_read` | `(path, session_id=…)` | Record that a file has been read in this session. | [src](../../../core/services/read_before_write_guard.py#L75) |
| function | `_was_read` | `(abs_path, session_id)` | True if `abs_path` was read in this session within the TTL window. | [src](../../../core/services/read_before_write_guard.py#L93) |
| function | `is_protected` | `(path)` | True if the path's basename is in the protected set. | [src](../../../core/services/read_before_write_guard.py#L117) |
| function | `_kraever_laesning` | `(target)` | True hvis denne fil kraever laesning foerst. | [src](../../../core/services/read_before_write_guard.py#L132) |
| function | `was_read` | `(path, session_id=…)` | Offentlig, STI-baseret laese-status — uden navne-filter. | [src](../../../core/services/read_before_write_guard.py#L143) |
| function | `check_read_before_write` | `(path, session_id=…)` | Check whether a file write should be allowed for this path. | [src](../../../core/services/read_before_write_guard.py#L159) |
| function | `_normalize_path` | `(p, *, base=…)` | Best-effort resolve of a path token (may be ~/, relative, ./). | [src](../../../core/services/read_before_write_guard.py#L250) |
| function | `_samme_navn_andetsteds` | `(target)` | Findes en AEGTE fil med samme beskyttede navn i et kendt workspace? | [src](../../../core/services/read_before_write_guard.py#L262) |
| function | `check_bash_command_safe` | `(command, *, session_id=…, cwd=…)` | Sniff a bash command for protected-file overwrites without prior read. | [src](../../../core/services/read_before_write_guard.py#L288) |
| function | `clear_session` | `(session_id=…)` | Clear all recent-read entries for a session in shared_cache. | [src](../../../core/services/read_before_write_guard.py#L454) |
| function | `get_session_reads` | `(session_id=…)` | Return the set of paths read in this session (for debugging). | [src](../../../core/services/read_before_write_guard.py#L463) |
| function | `build_read_before_write_guard_surface` | `()` | MC surface — read-only meta-projection. | [src](../../../core/services/read_before_write_guard.py#L490) |
| function | `_emit_read_before_write_guard_event` | `(kind, payload=…)` | Efterlad et spor for hvert udfald af vagtens dom. | [src](../../../core/services/read_before_write_guard.py#L502) |
| function | `_normalize_operator_path` | `(path)` | Light normalization for cross-OS path consistency. | [src](../../../core/services/read_before_write_guard.py#L546) |
| function | `_operator_cache_key` | `(session_id, norm_path)` | — | [src](../../../core/services/read_before_write_guard.py#L559) |
| function | `record_operator_read` | `(path, session_id=…)` | Note that the operator side has read this path. Best-effort. | [src](../../../core/services/read_before_write_guard.py#L563) |
| function | `_operator_was_read` | `(norm_path, session_id)` | — | [src](../../../core/services/read_before_write_guard.py#L579) |
| function | `check_operator_read_before_write` | `(path, session_id=…, file_exists=…)` | Block operator_write_file / operator_edit_file on existing files | [src](../../../core/services/read_before_write_guard.py#L599) |
| function | `_session_edits_key` | `(session_id)` | — | [src](../../../core/services/read_before_write_guard.py#L660) |
| function | `record_operator_edit` | `(path, session_id=…, kind=…)` | Record that the operator side mutated this file. kind is 'edit' or 'write'. | [src](../../../core/services/read_before_write_guard.py#L664) |
| function | `get_session_edit_summary` | `(session_id=…)` | Return the running tally for this session. Empty dict if nothing yet. | [src](../../../core/services/read_before_write_guard.py#L697) |

## `core/services/reasoning_classifier.py`
_Reasoning classifier — router that picks fast / reasoning / deep tier._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_score_patterns` | `(text, patterns)` | — | [src](../../../core/services/reasoning_classifier.py#L65) |
| function | `classify_reasoning_tier` | `(message, *, task_hint=…)` | Pick reasoning tier for a user message (or task description). | [src](../../../core/services/reasoning_classifier.py#L75) |
| function | `reasoning_tier_section` | `(message)` | Format tier verdict as a prompt-awareness section. None for fast tier | [src](../../../core/services/reasoning_classifier.py#L210) |
| function | `_exec_reasoning_classify` | `(args)` | — | [src](../../../core/services/reasoning_classifier.py#L227) |
| function | `build_reasoning_classifier_surface` | `()` | — | [src](../../../core/services/reasoning_classifier.py#L275) |
| function | `_emit_tier_event` | `(tier, score)` | — | [src](../../../core/services/reasoning_classifier.py#L284) |

## `core/services/reasoning_continuity.py`
_Reasoning-kontinuitet gennem et forloeb — ét sted, ikke tre kopier._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ContinuityReport` | `` | Hvad der faktisk skete med reasoning-feltet i denne beskedliste. | [src](../../../core/services/reasoning_continuity.py#L115) |
| method | `ContinuityReport.state` | `(self)` | Den samlede tilstand: det vaerste der skete vinder. | [src](../../../core/services/reasoning_continuity.py#L131) |
| method | `ContinuityReport.complete` | `(self)` | Er hver eneste assistant-tur baaret af sin egen taenkning? | [src](../../../core/services/reasoning_continuity.py#L145) |
| method | `ContinuityReport.as_dict` | `(self)` | — | [src](../../../core/services/reasoning_continuity.py#L149) |
| function | `_thinking_block_info` | `(message)` | Læs native Messages ``thinking``-blokke i ``message["content"]``. | [src](../../../core/services/reasoning_continuity.py#L163) |
| function | `_reasoning_of` | `(message, *, extra_field=…)` | Turens eget reasoning — alle kendte feltnavne (og profilens eget felt). | [src](../../../core/services/reasoning_continuity.py#L187) |
| function | `is_placeholder` | `(text)` | Er teksten en kompatibilitets-placeholder frem for reasoning? | [src](../../../core/services/reasoning_continuity.py#L213) |
| function | `provenance_of` | `(message)` | Den vedvarende markering, hvis den findes og er gyldig. | [src](../../../core/services/reasoning_continuity.py#L218) |
| function | `classify` | `(message)` | Tilstanden for én assistant-tur — markeringen foerst, indholdet bagefter. | [src](../../../core/services/reasoning_continuity.py#L224) |
| function | `ensure_continuity` | `(messages, *, model=…, provider=…, translated=…, profile=…, strict_unknown=…)` | Udfyld manglende reasoning-felt ud fra :class:`HarnessProfile`, saet provenance og rapportér. | [src](../../../core/services/reasoning_continuity.py#L248) |
| function | `mark_translated` | `(messages)` | Markér en genbrugt beskedliste som oversat fra en anden provider. | [src](../../../core/services/reasoning_continuity.py#L361) |
| function | `carry_provenance` | `(source, rebuilt, *, key=…)` | Baer provenance fra en kilde-liste over i en genopbygget liste. | [src](../../../core/services/reasoning_continuity.py#L387) |

## `core/services/reasoning_detectors.py`
_Reasoning detectors for the reasoning-interceptor._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_downgrade_cognitive` | `(v, *, gate)` | Re-stamp a gate's verdict for the reasoning stage: keep GREEN/YELLOW, but a COGNITIVE RED | [src](../../../core/services/reasoning_detectors.py#L16) |
| function | `fact_gate_on_reasoning` | `(reasoning_text, ctx)` | fact_gate re-applied to reasoning. A number/status claim with NO backing tool-call in this | [src](../../../core/services/reasoning_detectors.py#L26) |
| function | `decision_gate_on_reasoning` | `(reasoning_text, ctx)` | decision_gate (commit cluster) re-applied to reasoning. Grounding = the active-decisions | [src](../../../core/services/reasoning_detectors.py#L43) |
| function | `veto_on_reasoning` | `(reasoning_text, ctx)` | ABSTAINER — veto-gaten kan ikke dømmes af agentens egen reasoning (målt 13/9-2026). | [src](../../../core/services/reasoning_detectors.py#L55) |
| function | `verification_on_reasoning` | `(reasoning_text, ctx)` | proactivity/verification gate re-applied. Grounding = the run's verification state (the gate | [src](../../../core/services/reasoning_detectors.py#L81) |
| function | `cross_user_share_on_reasoning` | `(reasoning_text, ctx)` | privacy/cross_user_share gate re-applied to reasoning. SECURITY — keeps RED (a leak forming | [src](../../../core/services/reasoning_detectors.py#L97) |
| function | `standing_orders_on_reasoning` | `(reasoning_text, ctx)` | Flag when the reasoning enters a risk class an active standing order governs. Grounding = | [src](../../../core/services/reasoning_detectors.py#L111) |
| function | `_drift_signal` | `(ctx)` | INDEPENDENT drift signal 0..1 from the Central's OWN affect/valence nerves + an | [src](../../../core/services/reasoning_detectors.py#L131) |
| function | `drift_on_reasoning` | `(reasoning_text, ctx)` | Affective drift (overconfidence). Grounding = the Central's own affect nerves + claim streak | [src](../../../core/services/reasoning_detectors.py#L151) |
| function | `tone_on_reasoning` | `(reasoning_text, ctx)` | Epistemic tone — a guess stated as fact. ANCHORED (invariant 3): runs ONLY if a truth/drift | [src](../../../core/services/reasoning_detectors.py#L169) |

## `core/services/reasoning_escalation.py`
_Reasoning escalation — compose tier + gate signals into a council recommendation._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_safe_tier` | `(message)` | — | [src](../../../core/services/reasoning_escalation.py#L38) |
| function | `_safe_gate` | `()` | — | [src](../../../core/services/reasoning_escalation.py#L47) |
| function | `_recommend_path` | `(tier, failed, unverified, signals)` | Pick the escalation path that fits the situation. | [src](../../../core/services/reasoning_escalation.py#L62) |
| function | `evaluate_escalation` | `(message=…)` | Compose tier + gate into an escalation recommendation. | [src](../../../core/services/reasoning_escalation.py#L120) |
| function | `escalation_section` | `(message=…)` | Format escalation recommendation as a prompt-awareness section, or None. | [src](../../../core/services/reasoning_escalation.py#L176) |
| function | `_exec_recommend_escalation` | `(args)` | — | [src](../../../core/services/reasoning_escalation.py#L202) |
| function | `build_reasoning_escalation_surface` | `()` | — | [src](../../../core/services/reasoning_escalation.py#L232) |
| function | `_emit_escalation_event` | `(path, tier)` | — | [src](../../../core/services/reasoning_escalation.py#L241) |

## `core/services/reasoning_interceptor.py`
_Reasoning interceptor orchestrator. intercept_round() runs between a round's reasoning and the_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InterceptOutcome` | `` | — | [src](../../../core/services/reasoning_interceptor.py#L15) |
| function | `_is_active` | `(grade)` | Active only if the per-grade kill-switch is EXPLICITLY flipped ON. DEFAULT OFF (shadow) — | [src](../../../core/services/reasoning_interceptor.py#L23) |
| function | `should_hold_tool_call` | `(outcome)` | True only for an ACTIVE RED outcome — the seam then holds the pending tool-call (via the | [src](../../../core/services/reasoning_interceptor.py#L44) |
| function | `_run_detectors` | `(ctx)` | Run the tripped cluster-gate adapters + standing-orders; return the WORST Verdict (GREEN if | [src](../../../core/services/reasoning_interceptor.py#L50) |
| function | `_observe` | `(outcome, *, run_id, round_num)` | Egress-free metadata-only pulse to the Central (never the reasoning text). Self-safe. | [src](../../../core/services/reasoning_interceptor.py#L101) |
| function | `build_reasoning_interceptor_surface` | `()` | Central-CLI view: recent interceptor verdicts. Self-safe, read-only. Returns static shape | [src](../../../core/services/reasoning_interceptor.py#L114) |
| function | `intercept_round_async` | `(*, run_id, round_num, reasoning_text, tool_calls_this_run, ctx=…, budget_ms=…)` | Async wrapper (invariant 4 — async/keepalive): runs the sync intercept in a thread with a | [src](../../../core/services/reasoning_interceptor.py#L140) |
| function | `intercept_round` | `(*, run_id, round_num, reasoning_text, tool_calls_this_run, ctx=…)` | — | [src](../../../core/services/reasoning_interceptor.py#L161) |

## `core/services/reasoning_prefilter.py`
_Deterministic pre-filter (interceptor invariant 5): cheap regex/heuristics over reasoning text →_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `prefilter` | `(reasoning_text, *, ctx=…, other_user_ids=…)` | Return the risk classes present in `reasoning_text`. Self-safe (never raises). | [src](../../../core/services/reasoning_prefilter.py#L15) |

## `core/services/reasoning_store.py`
_Reasoning Store — Phase 1 of Generalized Learning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | — | [src](../../../core/services/reasoning_store.py#L34) |
| function | `_ensure_table` | `(conn)` | Idempotent table creation. | [src](../../../core/services/reasoning_store.py#L38) |
| function | `_cosine_similarity` | `(a, b)` | Cosine similarity between two equal-length vectors. | [src](../../../core/services/reasoning_store.py#L74) |
| function | `_parse_embedding` | `(raw)` | Safely parse embedding JSON, return empty list on failure. | [src](../../../core/services/reasoning_store.py#L86) |
| function | `_lexical_score` | `(query, text)` | — | [src](../../../core/services/reasoning_store.py#L97) |
| function | `capture_conclusion` | `(*, source, conclusion_text, context=…, confidence=…, embedding=…, source_record_id=…, metadata=…, emit_event=…, dedup_key=…, user_id=…)` | Store a reasoning conclusion and return its conclusion_id. | [src](../../../core/services/reasoning_store.py#L108) |
| function | `recall_reasoning` | `(*, query_text=…, query_embedding=…, source_filter=…, min_confidence=…, limit=…, days_back=…, user_id=…)` | Retrieve stored reasoning conclusions, ranked by relevance. | [src](../../../core/services/reasoning_store.py#L188) |
| function | `get_recent_conclusions` | `(*, source=…, limit=…, days_back=…)` | Quick access to recent conclusions, no embedding scoring. | [src](../../../core/services/reasoning_store.py#L299) |
| function | `is_enabled` | `()` | Check the killswitch setting. | [src](../../../core/services/reasoning_store.py#L314) |
| function | `set_enabled` | `(value)` | Set killswitch — toggle reasoning store on/off without restart. | [src](../../../core/services/reasoning_store.py#L320) |
| function | `compact_stale` | `(days=…, min_confidence=…)` | Delete stale low-confidence conclusions. Returns count removed. | [src](../../../core/services/reasoning_store.py#L326) |
| function | `compute_embedding` | `(text)` | Compute embedding vector for semantic search. | [src](../../../core/services/reasoning_store.py#L348) |

## `core/services/reboot_awareness_daemon.py`
_Reboot Awareness Daemon — proprioception: "I feel when I restart"._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_storage_path` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L35) |
| function | `_load` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L39) |
| function | `_save` | `(data)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L53) |
| function | `_update_last_seen` | `(pid)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L65) |
| function | `_graceful_shutdown_marker` | `()` | Called via signal handler. Writes a clean shutdown marker. | [src](../../../core/services/reboot_awareness_daemon.py#L72) |
| function | `_signal_handler` | `(signum, _frame)` | Write graceful-shutdown marker then re-raise to default handler. | [src](../../../core/services/reboot_awareness_daemon.py#L84) |
| function | `_install_signal_handlers` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L101) |
| function | `detect_reboot` | `()` | Compare previous last_seen to now; emit an event if this is a fresh boot. | [src](../../../core/services/reboot_awareness_daemon.py#L112) |
| function | `tick` | `(_seconds=…)` | Heartbeat hook: first call triggers detect_reboot(), thereafter | [src](../../../core/services/reboot_awareness_daemon.py#L196) |
| function | `get_last_boot_event` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L205) |
| function | `_tikket_for_nylig` | `(last_seen, now)` | Har nogen proces tikket inden for vinduet? Ukendt tid regnes som nej. | [src](../../../core/services/reboot_awareness_daemon.py#L218) |
| function | `build_reboot_awareness_surface` | `()` | — | [src](../../../core/services/reboot_awareness_daemon.py#L230) |
| function | `_surface_summary` | `(event, uptime)` | — | [src](../../../core/services/reboot_awareness_daemon.py#L267) |
| function | `build_reboot_awareness_prompt_section` | `()` | Announce recent reboot once; stays silent after first ~10 min. | [src](../../../core/services/reboot_awareness_daemon.py#L290) |

## `core/services/reboot_repository_check.py`
_Bounded, read-only repository verification after an unexpected restart._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `check_repository` | `(repo, *, timeout=…)` | — | [src](../../../core/services/reboot_repository_check.py#L15) |
| function | `_check_and_report` | `(repo, reboot_at)` | — | [src](../../../core/services/reboot_repository_check.py#L41) |
| function | `schedule_check` | `(event)` | Called by the existing once-per-process reboot detector, never by ticks. | [src](../../../core/services/reboot_repository_check.py#L53) |

## `core/services/recall.py`
_One recall path over every memory source (memory repair 2026-09-04, R5)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_clip` | `(text, cap=…)` | — | [src](../../../core/services/recall.py#L63) |
| function | `_dedupe_key` | `(text)` | — | [src](../../../core/services/recall.py#L68) |
| function | `_terms` | `(text)` | — | [src](../../../core/services/recall.py#L73) |
| function | `_lexical_coverage` | `(query, text)` | — | [src](../../../core/services/recall.py#L85) |
| function | `_default_sources_for_query` | `(query)` | — | [src](../../../core/services/recall.py#L93) |
| function | `_source_workspace` | `(query, limit)` | — | [src](../../../core/services/recall.py#L103) |
| function | `_source_brain` | `(query, limit)` | — | [src](../../../core/services/recall.py#L119) |
| function | `_source_private_brain` | `(query, limit)` | — | [src](../../../core/services/recall.py#L145) |
| function | `_source_sensory` | `(query, limit)` | — | [src](../../../core/services/recall.py#L170) |
| function | `_rank_score` | `(index)` | FTS5 bm25() giver 0,05-0,09 efter 1/(1+|rank|) — aldrig konkurrencedygtig | [src](../../../core/services/recall.py#L188) |
| function | `_source_session_summary` | `(query, limit)` | — | [src](../../../core/services/recall.py#L195) |
| function | `_source_chat` | `(query, limit)` | — | [src](../../../core/services/recall.py#L209) |
| function | `_source_chronicle` | `(query, limit)` | — | [src](../../../core/services/recall.py#L223) |
| function | `fuse` | `(query, candidates)` | Re-score candidates: 0.6 × native + 0.4 × BM25 (over the candidate texts), | [src](../../../core/services/recall.py#L253) |
| function | `empty_message` | `(query)` | — | [src](../../../core/services/recall.py#L297) |
| function | `recall` | `(query, *, limit=…, sources=…, session_id=…, min_score=…, per_source=…, deadline_s=…)` | Search every memory source with one fused ranking. | [src](../../../core/services/recall.py#L301) |

## `core/services/recall_observability.py`
_Scalar-only outcome telemetry for scoped recall._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `emit_recall_outcome` | `(**metadata)` | — | [src](../../../core/services/recall_observability.py#L14) |

## `core/services/recall_ownership_migration.py`
_Signed, fail-closed ownership migration for legacy private recall data._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InvalidRecallOwnershipReport` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L20) |
| class | `RecallOwnershipSourceChanged` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L24) |
| class | `MigrationDisabled` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L28) |
| class | `OwnershipItem` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L33) |
| class | `RecallOwnershipReport` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L42) |
| method | `RecallOwnershipReport.authoritative_count` | `(self)` | — | [src](../../../core/services/recall_ownership_migration.py#L49) |
| method | `RecallOwnershipReport.owner_fallback_count` | `(self)` | — | [src](../../../core/services/recall_ownership_migration.py#L53) |
| method | `RecallOwnershipReport.conflict_count` | `(self)` | — | [src](../../../core/services/recall_ownership_migration.py#L57) |
| method | `RecallOwnershipReport.destination_for` | `(self, source_kind, source_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L60) |
| method | `RecallOwnershipReport.reason_for` | `(self, source_kind, source_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L67) |
| class | `ApplyResult` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L75) |
| class | `RollbackResult` | `` | — | [src](../../../core/services/recall_ownership_migration.py#L82) |
| function | `ensure_recall_ownership_migration_tables` | `(conn)` | — | [src](../../../core/services/recall_ownership_migration.py#L96) |
| function | `_table_exists` | `(conn, table)` | — | [src](../../../core/services/recall_ownership_migration.py#L116) |
| function | `_columns` | `(conn, table)` | — | [src](../../../core/services/recall_ownership_migration.py#L122) |
| function | `_source_hash` | `(source_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L126) |
| function | `_state_path` | `()` | — | [src](../../../core/services/recall_ownership_migration.py#L130) |
| function | `_report_dir` | `()` | — | [src](../../../core/services/recall_ownership_migration.py#L136) |
| function | `report_path` | `(report_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L142) |
| function | `_master_key` | `()` | — | [src](../../../core/services/recall_ownership_migration.py#L149) |
| function | `_derived_key` | `(label)` | — | [src](../../../core/services/recall_ownership_migration.py#L158) |
| function | `_signature` | `(payload)` | — | [src](../../../core/services/recall_ownership_migration.py#L162) |
| function | `_seal` | `(report_id, value)` | — | [src](../../../core/services/recall_ownership_migration.py#L168) |
| function | `_open` | `(report_id, value)` | — | [src](../../../core/services/recall_ownership_migration.py#L174) |
| function | `_linked_users` | `(conn, *, session_id=…, run_id=…, explicit=…)` | — | [src](../../../core/services/recall_ownership_migration.py#L182) |
| function | `_classify` | `(users, owner_user_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L210) |
| function | `_candidate_rows` | `(conn, owner_user_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L218) |
| function | `_watermark` | `(rows)` | — | [src](../../../core/services/recall_ownership_migration.py#L303) |
| function | `classify_recall_ownership` | `(conn, *, owner_user_id=…)` | — | [src](../../../core/services/recall_ownership_migration.py#L314) |
| function | `_load_report` | `(report_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L354) |
| function | `_update_item` | `(conn, item, destination)` | — | [src](../../../core/services/recall_ownership_migration.py#L367) |
| function | `_observation_backup_path` | `(report_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L399) |
| function | `_apply_observation_items` | `(report_id, items)` | — | [src](../../../core/services/recall_ownership_migration.py#L404) |
| function | `apply_report` | `(report_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L434) |
| function | `rollback_report` | `(report_id)` | — | [src](../../../core/services/recall_ownership_migration.py#L502) |

## `core/services/recall_scheduler.py`
_core/services/recall_scheduler.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `background_recall_enabled` | `()` | Er baggrunds-recall aktiv? Default True. Self-safe → True (den nye, hurtige sti). | [src](../../../core/services/recall_scheduler.py#L41) |
| function | `_build_emotional_state` | `()` | Byg emotionel baseline til scoringen (samme kilde som cognitive_state_assembly). | [src](../../../core/services/recall_scheduler.py#L51) |
| function | `_run_recall` | `(user_id, message_text, emotional_state)` | — | [src](../../../core/services/recall_scheduler.py#L64) |
| function | `trigger_background_recall` | `(user_message, emotional_state=…)` | Kør ``recall_for_message`` i en baggrundstråd, kædet på den rigtige besked. | [src](../../../core/services/recall_scheduler.py#L75) |

## `core/services/recurrence_loop_daemon.py`
_Recurrence Loop — feeds inner voice output back as context input (Experiment 1: IIT/Φ)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `tick_recurrence_loop_daemon` | `()` | Run one recurrence iteration. Returns dict with generated/reason/stability. | [src](../../../core/services/recurrence_loop_daemon.py#L23) |
| function | `build_recurrence_surface` | `()` | MC surface for recurrence loop experiment. | [src](../../../core/services/recurrence_loop_daemon.py#L94) |
| function | `_call_recurrence_llm` | `(content)` | Call cheap lane (Groq/etc.) first, Ollama fallback. Timeout 15s. | [src](../../../core/services/recurrence_loop_daemon.py#L135) |
| function | `_extract_keywords` | `(text)` | Extract meaningful keywords from text (words >= 4 chars, deduped, max 20). | [src](../../../core/services/recurrence_loop_daemon.py#L212) |
| function | `_jaccard_similarity` | `(a, b)` | Jaccard similarity between two keyword sets. Returns 1.0 if both empty. | [src](../../../core/services/recurrence_loop_daemon.py#L218) |

## `core/services/recurring_tasks.py`
_Recurring tasks service — lets Jarvis schedule repeating reminders/actions._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_table` | `()` | — | [src](../../../core/services/recurring_tasks.py#L34) |
| function | `set_execution_mode` | `(task_id, mode)` | Sæt hvor opgaven udføres: ``background`` eller ``session``. | [src](../../../core/services/recurring_tasks.py#L141) |
| function | `set_verified_owner` | `(task_id, user_id)` | Saet det efterproevede ejerbevis paa en recurring task. | [src](../../../core/services/recurring_tasks.py#L164) |
| function | `set_channel` | `(task_id, channel)` | Sæt leverings-kanal på en recurring task. Returnerer True hvis opdateret. | [src](../../../core/services/recurring_tasks.py#L186) |
| function | `set_weekdays` | `(task_id, weekdays)` | Sæt hvilke ugedage en task må fyre på. ``''`` = alle dage (uændret). | [src](../../../core/services/recurring_tasks.py#L202) |
| function | `parse_weekday_times` | `(raw)` | Normalisér en tidsplan til JSON med ISO-ugedage som nøgler. | [src](../../../core/services/recurring_tasks.py#L224) |
| function | `_weekday_tider` | `(raw)` | Læs den gemte JSON til ``{ugedag: (time, minut)}``. Skrald → tom. | [src](../../../core/services/recurring_tasks.py#L280) |
| function | `set_weekday_times` | `(task_id, spec)` | Sæt forskellige klokkeslæt på forskellige ugedage. | [src](../../../core/services/recurring_tasks.py#L311) |
| function | `set_inbox_on_complete` | `(task_id, flag)` | Sæt om opgavens resultat skal lægges i indbakken når den fyrer. | [src](../../../core/services/recurring_tasks.py#L339) |
| function | `skal_i_indbakken` | `(task_id)` | Skal DETTE runs resultat i indbakken? Slås op på opgaven, ikke på teksten. | [src](../../../core/services/recurring_tasks.py#L359) |
| function | `rutine_session_id` | `(task_id)` | Hvilken SAMTALE hører opgaven til? Tom streng = ingen. | [src](../../../core/services/recurring_tasks.py#L395) |
| function | `fire_session_id` | `(task_id)` | Hvor skal runnet faktisk LAND? Tom streng = baggrunds-siloen. | [src](../../../core/services/recurring_tasks.py#L451) |
| function | `er_session_rutine` | `(task_id)` | Skal DENNE opgave udføres hvor brugeren er — eller i baggrunden? | [src](../../../core/services/recurring_tasks.py#L502) |
| function | `_row_to_dict` | `(row)` | — | [src](../../../core/services/recurring_tasks.py#L581) |
| function | `_scope` | `()` | Bruger-id til streng per-bruger-scope (#154). "" = ingen scope (fallback). | [src](../../../core/services/recurring_tasks.py#L607) |
| function | `_create` | `(*, task_id, focus, source, interval_minutes, next_fire_at, now, weekdays=…, session_id=…, inbox_on_complete=…)` | — | [src](../../../core/services/recurring_tasks.py#L613) |
| function | `_get_due` | `(now_iso)` | — | [src](../../../core/services/recurring_tasks.py#L629) |
| function | `parse_weekdays` | `(raw)` | Normalisér ugedage til ``'1,2,3,4,5'`` (ISO: mandag = 1). ``''`` = alle. | [src](../../../core/services/recurring_tasks.py#L653) |
| function | `_ugedage` | `(raw)` | Ugedagene som et sæt ISO-tal (mandag = 1). Tomt sæt = alle dage. | [src](../../../core/services/recurring_tasks.py#L694) |
| function | `_ryk_til_ugedag` | `(tid, trin, ugedage)` | Ryk frem i hele INTERVALLER til en dag brugeren har valgt. | [src](../../../core/services/recurring_tasks.py#L714) |
| function | `_klokkeslaet_paa_dag` | `(tid, now, ugedage, weekday_tider)` | Flyt et tidspunkt til den klokke ugedagen har i tidsplanen. | [src](../../../core/services/recurring_tasks.py#L730) |
| function | `_naeste_tid` | `(planlagt_iso, interval_minutes, now, ugedage=…, weekday_tider=…)` | Næste affyring — regnet fra den PLANLAGTE tid, ikke fra den faktiske. | [src](../../../core/services/recurring_tasks.py#L763) |
| function | `_advance` | `(task_id, interval_minutes, now, planlagt_iso=…, ugedage=…, weekday_tider=…)` | — | [src](../../../core/services/recurring_tasks.py#L813) |
| function | `_advance_after_error` | `(task_id, interval_minutes, now, planlagt_iso=…, ugedage=…, weekday_tider=…)` | Ryk planlægningen frem efter en fejl — uden at tælle en levering. | [src](../../../core/services/recurring_tasks.py#L831) |
| function | `_cancel` | `(task_id, now_iso)` | — | [src](../../../core/services/recurring_tasks.py#L851) |
| function | `_list` | `(limit=…)` | — | [src](../../../core/services/recurring_tasks.py#L871) |
| function | `_get_one` | `(task_id)` | — | [src](../../../core/services/recurring_tasks.py#L887) |
| function | `create_recurring_task` | `(*, focus, interval_minutes, source=…, delay_minutes=…, weekdays=…, session_id=…, inbox_on_complete=…)` | Schedule a recurring task. Returns task info dict. | [src](../../../core/services/recurring_tasks.py#L904) |
| function | `cancel_recurring_task` | `(task_id)` | — | [src](../../../core/services/recurring_tasks.py#L998) |
| function | `list_recurring_tasks` | `()` | — | [src](../../../core/services/recurring_tasks.py#L1006) |
| function | `get_recurring_tasks_state` | `()` | Summary for observability / Mission Control. | [src](../../../core/services/recurring_tasks.py#L1011) |
| function | `_fire_due` | `()` | — | [src](../../../core/services/recurring_tasks.py#L1031) |
| function | `_enter_owner_context` | `(user_id)` | Sæt workspace-konteksten til task-ejeren for affyringen. Returnerer en | [src](../../../core/services/recurring_tasks.py#L1149) |
| function | `_exit_owner_context` | `(token)` | — | [src](../../../core/services/recurring_tasks.py#L1163) |
| function | `_poller_loop` | `()` | — | [src](../../../core/services/recurring_tasks.py#L1173) |
| function | `start_recurring_tasks_service` | `()` | — | [src](../../../core/services/recurring_tasks.py#L1192) |
| function | `stop_recurring_tasks_service` | `()` | — | [src](../../../core/services/recurring_tasks.py#L1201) |

## `core/services/recursion_guard.py`
_Recursion guard for autonomous agent dispatch._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tunable_int` | `(key, default)` | Read an int threshold from runtime-state; fall back to ``default``. | [src](../../../core/services/recursion_guard.py#L43) |
| function | `_tunable_float` | `(key, default)` | — | [src](../../../core/services/recursion_guard.py#L53) |
| function | `can_spawn` | `(current_depth, max_depth=…)` | True while a spawn chain still has depth budget. | [src](../../../core/services/recursion_guard.py#L63) |
| function | `fanout_allowed` | `(requested, max_fanout=…)` | True when a single dispatch's requested child count is within budget. | [src](../../../core/services/recursion_guard.py#L77) |
| function | `_load_entries` | `()` | — | [src](../../../core/services/recursion_guard.py#L91) |
| function | `_save_entries` | `(entries)` | — | [src](../../../core/services/recursion_guard.py#L107) |
| function | `_fresh_entries` | `(entries, now_ts, ttl)` | Drop entries older than ``ttl`` — reclaims slots left by crashed runs. | [src](../../../core/services/recursion_guard.py#L114) |
| function | `try_enter` | `(now_ts=…)` | Claim a concurrency slot. | [src](../../../core/services/recursion_guard.py#L119) |
| function | `exit` | `(now_ts=…)` | Release one concurrency slot (also reclaims stale entries). | [src](../../../core/services/recursion_guard.py#L142) |
| function | `effective_max_fanout` | `()` | The live fan-out ceiling (runtime-state override or default). Callers use it | [src](../../../core/services/recursion_guard.py#L154) |
| function | `active_count` | `(now_ts=…)` | Number of live (non-stale) concurrency slots currently held. | [src](../../../core/services/recursion_guard.py#L160) |

## `core/services/reference_contract.py`
_G2: den autoritative referencekontrakt (DATA-001..004)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `__getattr__` | `(name)` | ``JARVIS_HOME`` laeses DYNAMISK, ikke som en bundet kopi. | [src](../../../core/services/reference_contract.py#L48) |
| function | `_configured_int` | `(key, default)` | Læs en konfigureret grænse gennem husets retention-politik. | [src](../../../core/services/reference_contract.py#L84) |
| function | `_configured_min1` | `(key, default)` | Konfigureret graense med gulv paa 1 — til kvoter, TTL og pin-lofter. | [src](../../../core/services/reference_contract.py#L98) |
| function | `_enforce_quota` | `(db, owner_user_id, workspace_id, *, extra_bytes)` | Afvis skrivningen når (ejer, workspace) er over sit loft. Sletter intet. | [src](../../../core/services/reference_contract.py#L107) |
| class | `AccessContext` | `` | Samme felter som kontraktens; enhver strukturelt ens kontekst accepteres. | [src](../../../core/services/reference_contract.py#L177) |
| function | `test_harness` | `(active=…)` | Kør kontrakten som test-infrastrukturen gør: uden runtime-kontekst. | [src](../../../core/services/reference_contract.py#L207) |
| function | `_in_test_harness` | `()` | Kun en kørende pytest-test kan måle kontrakten isoleret. | [src](../../../core/services/reference_contract.py#L220) |
| function | `entrypoint_audience` | `(audience)` | Sæt audience for dette scope. Kun den autoritative entrypoint må kalde denne. | [src](../../../core/services/reference_contract.py#L242) |
| function | `_agent_id_from_scope` | `(actor)` | Barnets agent-id: aktøren først, ellers `child_authority`s ContextVar. | [src](../../../core/services/reference_contract.py#L253) |
| function | `_runtime_identity` | `()` | Den levende, autoritative identitet — læst ved HVERT kald. | [src](../../../core/services/reference_contract.py#L274) |
| function | `_verify_principal` | `(caller)` | Afvigelsesgrund, eller ``None`` hvis principalen er forenelig med runtime. | [src](../../../core/services/reference_contract.py#L306) |
| function | `_require_mandate` | `(caller, operation)` | Afvigelsesgrund hvis principalens mandat ikke dækker ``operation``. | [src](../../../core/services/reference_contract.py#L348) |
| function | `principal_from_runtime` | `(audience=…, *, lane=…)` | Byg principalen udelukkende fra autoritativ runtime-kontekst. | [src](../../../core/services/reference_contract.py#L390) |
| class | `ReferenceDescriptor` | `` | — | [src](../../../core/services/reference_contract.py#L432) |
| class | `ResolutionResult` | `` | — | [src](../../../core/services/reference_contract.py#L446) |
| class | `_Refused` | `` | Internt: afbryd et opslag med en typet status. | [src](../../../core/services/reference_contract.py#L456) |
| method | `_Refused.__init__` | `(self, status, reason)` | — | [src](../../../core/services/reference_contract.py#L459) |
| function | `_sha256` | `(raw)` | — | [src](../../../core/services/reference_contract.py#L465) |
| function | `_type_name` | `(v)` | JSON-typenavn for en vaerdi — bruges af projektionen. | [src](../../../core/services/reference_contract.py#L470) |
| function | `semantic_projection` | `(payload, *, max_fields=…, max_items=…, max_chars=…)` | Modellens semantiske projektion — deterministisk, uden modelinferens. | [src](../../../core/services/reference_contract.py#L491) |
| function | `_dumps` | `(value)` | — | [src](../../../core/services/reference_contract.py#L553) |
| function | `_encode` | `(payload)` | (encoding, tekst til lager, de præcise bytes digesten dækker). | [src](../../../core/services/reference_contract.py#L557) |
| function | `_row_ids` | `(selection)` | Eneste understøttede selektion er ``{"row_ids": [...]}`` — alt andet afvises. | [src](../../../core/services/reference_contract.py#L568) |
| function | `_select_rows` | `(payload, ids)` | — | [src](../../../core/services/reference_contract.py#L578) |
| function | `_walk` | `(payload, path)` | — | [src](../../../core/services/reference_contract.py#L586) |
| function | `_page` | `(payload, offset, limit)` | Udsnit af liste, tekst, bytes eller ``rows``. Returnerer (udsnit, alt med). | [src](../../../core/services/reference_contract.py#L600) |
| class | `ReferenceContract` | `` | Implementation af ``G2ReferenceContract``. Holder ingen tilladelser i RAM. | [src](../../../core/services/reference_contract.py#L616) |
| method | `ReferenceContract.__init__` | `(self, storage_root)` | — | [src](../../../core/services/reference_contract.py#L619) |
| method | `ReferenceContract._connect` | `(self, *, write=…)` | — | [src](../../../core/services/reference_contract.py#L631) |
| method | `ReferenceContract.put` | `(self, *, payload, kind, media_type, owner_user_id, workspace_id, provenance, model_projection=…, client_only=…, logical_id=…, ttl_seconds=…, metadata=…, caller=…)` | — | [src](../../../core/services/reference_contract.py#L645) |
| method | `ReferenceContract._identified` | `(caller)` | — | [src](../../../core/services/reference_contract.py#L809) |
| method | `ReferenceContract._row` | `(db, ref_id, revision)` | — | [src](../../../core/services/reference_contract.py#L818) |
| method | `ReferenceContract._is_producer` | `(row, caller)` | — | [src](../../../core/services/reference_contract.py#L828) |
| method | `ReferenceContract._direct` | `(self, row, caller)` | Adgang uden grant: ejer, eget workspace, og agenter kun til eget arbejde. | [src](../../../core/services/reference_contract.py#L831) |
| method | `ReferenceContract._grants` | `(self, db, row, caller)` | De af kalderens grant-strenge der faktisk gælder netop dette opslag. | [src](../../../core/services/reference_contract.py#L846) |
| method | `ReferenceContract._owned` | `(self, db, ref_id, caller)` | Den seneste revision som KALDEREN SELV råder over. | [src](../../../core/services/reference_contract.py#L872) |
| method | `ReferenceContract.grant` | `(self, ref_id, *, grantor, grantee_agent_id=…, grantee_workspace_id=…, audience=…, read_only=…, selection=…)` | Delegér læseadgang til den revision der er den seneste lige nu. | [src](../../../core/services/reference_contract.py#L895) |
| method | `ReferenceContract.revoke_grant` | `(self, grant_id, *, caller)` | — | [src](../../../core/services/reference_contract.py#L948) |
| method | `ReferenceContract.revoke` | `(self, ref_id, *, caller, reason=…)` | Tilbagekald alle revisioner. Kan ikke gøres af en model-kontekst. | [src](../../../core/services/reference_contract.py#L963) |
| method | `ReferenceContract.pin` | `(self, ref_id, *, caller, holder_kind, holder_id, ttl_seconds=…)` | Bind én konkret revision til en holder (samtale, artefakt, agentopgave). | [src](../../../core/services/reference_contract.py#L979) |
| method | `ReferenceContract.unpin` | `(self, pin_id, *, caller)` | Frigiv en pin når holderen slettes. Kun ejer/audit. | [src](../../../core/services/reference_contract.py#L1034) |
| method | `ReferenceContract._pinned` | `(db, row, *, now)` | — | [src](../../../core/services/reference_contract.py#L1049) |
| method | `ReferenceContract.run_retention` | `(self, *, now_epoch=…)` | Ryd udløbne og revokerede revisioner. Pinnede overlever til pinnen udløber. | [src](../../../core/services/reference_contract.py#L1055) |
| method | `ReferenceContract._payload_path` | `(self, storage_key)` | — | [src](../../../core/services/reference_contract.py#L1089) |
| method | `ReferenceContract._load` | `(self, row)` | Hent og verificér bytes mod INDEKSETS digest. Fail-closed. | [src](../../../core/services/reference_contract.py#L1092) |
| method | `ReferenceContract._scrub` | `(self, value, row)` | Fjern lagerroden og registrerede stier/URL'er fra det modellen får. | [src](../../../core/services/reference_contract.py#L1118) |
| method | `ReferenceContract._summary` | `(self, row)` | Metadata uden indhold. | [src](../../../core/services/reference_contract.py#L1140) |
| method | `ReferenceContract._model_view` | `(self, row, payload, *, path, offset, limit)` | Modellens syn: projektionen, ellers et afgrænset udsnit. | [src](../../../core/services/reference_contract.py#L1152) |
| method | `ReferenceContract.resolve` | `(self, ref_id, *, caller, revision=…, path=…, selection=…, limit=…, offset=…)` | Eneste læseport. Autoriserer forfra ved hvert kald. | [src](../../../core/services/reference_contract.py#L1192) |
| method | `ReferenceContract._descriptor` | `(self, row, *, redacted=…)` | — | [src](../../../core/services/reference_contract.py#L1298) |
| method | `ReferenceContract.render_model_token` | `(self, ref)` | Ren funktion af den uforanderlige kuvert — intet disk-opslag, ingen sti. | [src](../../../core/services/reference_contract.py#L1314) |
| method | `ReferenceContract.render_history_messages` | `(self, turns, *, compact_epoch=…)` | Fjern kun den interne ``ref``-nøgle. Alt andet bevares ordret. | [src](../../../core/services/reference_contract.py#L1321) |
| method | `ReferenceContract.hydrate_for_html` | `(self, ref_id, *, revision, caller)` | Datapakke som parent-vinduet rækker videre til widgetten (ingen URL'er). | [src](../../../core/services/reference_contract.py#L1335) |
| method | `ReferenceContract.bind_dil` | `(self, spec, *, caller)` | Indsæt skalarer for ``{ref:<id>@<rev>.<sti>}``. Én fejl => intet bindes. | [src](../../../core/services/reference_contract.py#L1357) |
| function | `reference_from_tool_result` | `(*, tool_name, result, contract=…, kind=…, media_type=…, logical_id=…, ttl_seconds=…, metadata=…, model_projection=…, client_only=…, caller=…)` | Gør et tool-resultat til en autoriseret reference — eller ``None``. | [src](../../../core/services/reference_contract.py#L1414) |
| class | `ReferenceViewRefused` | `` | En autoriseret reference blev afvist eller fejlede — den gamle vej maa IKKE aabnes. | [src](../../../core/services/reference_contract.py#L1476) |
| function | `model_view_for_result` | `(tool_name, result, *, limit=…)` | Afgraenset modelvisning for et resultat der er blevet en reference. | [src](../../../core/services/reference_contract.py#L1487) |
| function | `create_reference_contract` | `(storage_root)` | Kanonisk fabrik. I drift er ``storage_root`` Jarvis-hjemmet. | [src](../../../core/services/reference_contract.py#L1557) |

## `core/services/reflection_cycle_daemon.py`
_Reflection cycle daemon — pure experience without action, every 10 minutes._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_text_signal` | `(value)` | Deterministic 0..1 proxy of a short text state so the event-gate can | [src](../../../core/services/reflection_cycle_daemon.py#L19) |
| function | `tick_reflection_cycle_daemon` | `(snapshot, *, skip_event_gate=…)` | Generate a pure experience reflection if cadence allows. | [src](../../../core/services/reflection_cycle_daemon.py#L27) |
| function | `_generate_reflection` | `(snapshot)` | — | [src](../../../core/services/reflection_cycle_daemon.py#L71) |
| function | `_store_reflection` | `(reflection)` | — | [src](../../../core/services/reflection_cycle_daemon.py#L110) |
| function | `get_latest_reflection` | `()` | — | [src](../../../core/services/reflection_cycle_daemon.py#L142) |
| function | `build_reflection_surface` | `()` | — | [src](../../../core/services/reflection_cycle_daemon.py#L146) |

## `core/services/reflection_signal_tracking.py`
_Reflection signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_reflection_signals_for_visible_turn` | `(*, session_id, run_id, user_message)` | — | [src](../../../core/services/reflection_signal_tracking.py#L36) |
| function | `refresh_runtime_reflection_signal_statuses` | `()` | — | [src](../../../core/services/reflection_signal_tracking.py#L47) |
| function | `build_runtime_reflection_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/reflection_signal_tracking.py#L51) |
| function | `_extract_reflection_candidates` | `(*_args, **_kwargs)` | — | [src](../../../core/services/reflection_signal_tracking.py#L56) |
| function | `_build_candidate` | `(*, domain_key, signal_type, status, title, summary, rationale, status_reason, source_items)` | — | [src](../../../core/services/reflection_signal_tracking.py#L157) |
| function | `_history_item_from_signal` | `(item)` | — | [src](../../../core/services/reflection_signal_tracking.py#L186) |
| function | `_reflection_early_retire` | `(item)` | — | [src](../../../core/services/reflection_signal_tracking.py#L205) |
| function | `_reflection_track_summary` | `(items, message)` | — | [src](../../../core/services/reflection_signal_tracking.py#L213) |
| function | `_domain_key_from_focus` | `(canonical_key)` | — | [src](../../../core/services/reflection_signal_tracking.py#L254) |
| function | `_domain_key_from_critic` | `(canonical_key)` | — | [src](../../../core/services/reflection_signal_tracking.py#L278) |
| function | `_domain_key_from_self_model` | `(canonical_key)` | — | [src](../../../core/services/reflection_signal_tracking.py#L303) |
| function | `_goal_domain_key` | `(canonical_key)` | — | [src](../../../core/services/reflection_signal_tracking.py#L312) |
| function | `_domain_title` | `(domain_key)` | — | [src](../../../core/services/reflection_signal_tracking.py#L316) |
| function | `_history_transition_label` | `(*, signal_type, status)` | — | [src](../../../core/services/reflection_signal_tracking.py#L324) |

## `core/services/reflection_to_plan.py`
_Reflection → Plan — konvertér reflection/tanke til eksekverbar plan._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/reflection_to_plan.py#L41) |
| function | `_ensure_tables` | `()` | — | [src](../../../core/services/reflection_to_plan.py#L45) |
| function | `_build_planning_prompt` | `(reflection_text, source_kind, available_tools)` | — | [src](../../../core/services/reflection_to_plan.py#L74) |
| function | `_extract_plan_json` | `(raw)` | — | [src](../../../core/services/reflection_to_plan.py#L104) |
| function | `_available_tools` | `()` | Get list of tool names from simple_tools registry. | [src](../../../core/services/reflection_to_plan.py#L130) |
| function | `create_reflective_plan` | `(*, reflection_text, source_kind=…, source_id=…, min_length=…)` | Generate a plan from a reflection using LLM. | [src](../../../core/services/reflection_to_plan.py#L139) |
| function | `accept_reflective_plan` | `(*, plan_id)` | Mark plan as accepted. Returns plan dict or None if not found. | [src](../../../core/services/reflection_to_plan.py#L248) |
| function | `complete_reflective_plan` | `(*, plan_id, outcome_note=…)` | — | [src](../../../core/services/reflection_to_plan.py#L276) |
| function | `reject_reflective_plan` | `(*, plan_id, reason=…)` | — | [src](../../../core/services/reflection_to_plan.py#L303) |
| function | `_row_to_plan` | `(row)` | — | [src](../../../core/services/reflection_to_plan.py#L322) |
| function | `list_reflective_plans` | `(*, status=…, limit=…)` | — | [src](../../../core/services/reflection_to_plan.py#L331) |
| function | `build_reflection_to_plan_surface` | `()` | — | [src](../../../core/services/reflection_to_plan.py#L351) |
| function | `plan_from_inner_voice_thought` | `(*, thought, voice_id=…)` | Convenience: convert inner_voice thought to plan if substantive enough. | [src](../../../core/services/reflection_to_plan.py#L372) |
| function | `plan_from_blind_spot` | `(*, description, blind_spot_id=…)` | — | [src](../../../core/services/reflection_to_plan.py#L382) |
| function | `plan_from_self_review` | `(*, lessons, review_id=…)` | — | [src](../../../core/services/reflection_to_plan.py#L391) |

## `core/services/reflective_critic_tracking.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_reflective_critics_for_visible_turn` | `(*, session_id, run_id, user_message)` | — | [src](../../../core/services/reflective_critic_tracking.py#L27) |
| function | `refresh_runtime_reflective_critic_statuses` | `()` | — | [src](../../../core/services/reflective_critic_tracking.py#L69) |
| function | `build_runtime_reflective_critic_surface` | `(*, limit=…)` | — | [src](../../../core/services/reflective_critic_tracking.py#L99) |
| function | `_extract_critic_candidates` | `(*, user_message, session_id)` | — | [src](../../../core/services/reflective_critic_tracking.py#L122) |
| function | `_repeated_correction_mismatch` | `(message, *, session_id)` | — | [src](../../../core/services/reflective_critic_tracking.py#L145) |
| function | `_matching_active_focus` | `(message)` | — | [src](../../../core/services/reflective_critic_tracking.py#L184) |
| function | `_persist_critics` | `(*, critics, session_id, run_id)` | — | [src](../../../core/services/reflective_critic_tracking.py#L195) |
| function | `_apply_resolution_signals` | `(*, user_message)` | — | [src](../../../core/services/reflective_critic_tracking.py#L271) |
| function | `_detect_resolution_context` | `(lower, active_critics)` | Detect which critic context the resolution message refers to. | [src](../../../core/services/reflective_critic_tracking.py#L339) |
| function | `_recent_user_message_history` | `(*, limit_sessions, per_session_limit)` | — | [src](../../../core/services/reflective_critic_tracking.py#L363) |
| function | `_message_matches_focus_key` | `(canonical_key, text)` | — | [src](../../../core/services/reflective_critic_tracking.py#L391) |
| function | `_quote` | `(text)` | — | [src](../../../core/services/reflective_critic_tracking.py#L403) |
| function | `_rank` | `(ranks, value)` | — | [src](../../../core/services/reflective_critic_tracking.py#L410) |
| function | `_parse_dt` | `(value)` | — | [src](../../../core/services/reflective_critic_tracking.py#L414) |

## `core/services/regret_engine.py`
_Regret Engine — systematisk tracking af fortrydelser og læring._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/regret_engine.py#L28) |
| function | `_clamp` | `(value, default=…, lo=…, hi=…)` | — | [src](../../../core/services/regret_engine.py#L32) |
| function | `_ensure_table` | `()` | — | [src](../../../core/services/regret_engine.py#L44) |
| function | `compute_regret_level` | `(*, expected_outcome, actual_outcome, confidence_before=…, confidence_after=…)` | Compute regret level ∈ [0, 1] from outcome mismatch + confidence drop. | [src](../../../core/services/regret_engine.py#L78) |
| function | `_row_to_dict` | `(row)` | — | [src](../../../core/services/regret_engine.py#L108) |
| function | `open_or_update_regret` | `(*, decision_id, context=…, expected_outcome, actual_outcome, lesson=…, confidence_before=…, confidence_after=…, linked_run_id=…, linked_session_id=…, linked_incident_id=…)` | Open a new regret, or update an existing open one for this decision_id. | [src](../../../core/services/regret_engine.py#L119) |
| function | `resolve_regret` | `(*, regret_id, actual_outcome=…, lesson=…, confidence_after=…)` | Mark a regret as resolved. Optionally update final outcome + lesson. | [src](../../../core/services/regret_engine.py#L256) |
| function | `list_regrets` | `(*, status=…, limit=…)` | — | [src](../../../core/services/regret_engine.py#L303) |
| function | `summarize_regrets` | `()` | — | [src](../../../core/services/regret_engine.py#L326) |
| function | `reconcile_open_regrets` | `(*, close_below=…)` | Auto-resolve regrets whose level has decayed below the threshold. | [src](../../../core/services/regret_engine.py#L359) |
| function | `build_regret_engine_surface` | `()` | MC surface — returns current regret state for Mission Control. | [src](../../../core/services/regret_engine.py#L400) |

## `core/services/regulation_homeostasis_signal_tracking.py`
_Regulation/homeostasis signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_regulation_homeostasis_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L43) |
| function | `refresh_runtime_regulation_homeostasis_signal_statuses` | `()` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L77) |
| function | `build_runtime_regulation_homeostasis_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L81) |
| function | `_extract_candidate_for_run` | `(*, run_id)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L85) |
| function | `_latest_private_state_snapshot` | `(*, run_id)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L216) |
| function | `_latest_initiative_tension_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L226) |
| function | `_latest_temporal_curiosity_state` | `(*, run_id, focus_key)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L238) |
| function | `_latest_executive_contradiction_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L250) |
| function | `_latest_inner_visible_support_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L262) |
| function | `_derive_regulation_pressure` | `(*, state_pressure, tension_type, contradiction_pressure)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L274) |
| function | `_derive_regulation_watchfulness` | `(*, contradiction_status, contradiction_pressure, visible_watchfulness)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L285) |
| function | `_derive_regulation_pacing` | `(*, pressure, watchfulness, curiosity_pull)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L298) |
| function | `_derive_regulation_state` | `(*, state_tone, pressure, watchfulness, pacing)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L313) |
| function | `_bounded_regulation_summary` | `(*, focus, regulation_state, regulation_pressure, regulation_watchfulness, regulation_pacing)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L329) |
| function | `_grounding_mode` | `(*, has_tension, has_curiosity, has_executive_contradiction, has_inner_visible_support)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L344) |
| function | `_with_runtime_view` | `(record, signal)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L364) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L389) |
| function | `_regulation_homeostasis_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L411) |
| function | `_regulation_homeostasis_observe_surface` | `(surface)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L432) |
| function | `_focus_key` | `(item)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L446) |
| function | `_support_anchor` | `(item)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L450) |
| function | `_canonical_segment` | `(value, *, index)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L460) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L472) |
| function | `_grounding_mode_from_support_summary` | `(value)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L484) |
| function | `_source_anchor_from_support_summary` | `(value)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L492) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L506) |
| function | `_value` | `(*values, default)` | — | [src](../../../core/services/regulation_homeostasis_signal_tracking.py#L518) |

## `core/services/relation_continuity_signal_tracking.py`
_Relation-continuity signal tracking — migrated onto signal_tracking_framework._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `track_runtime_relation_continuity_signals_for_visible_turn` | `(*, session_id, run_id)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L38) |
| function | `refresh_runtime_relation_continuity_signal_statuses` | `()` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L64) |
| function | `build_runtime_relation_continuity_signal_surface` | `(*, limit=…)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L68) |
| function | `_extract_relation_continuity_candidates` | `(*, run_id)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L72) |
| function | `_latest_user_understanding_signal` | `(*, run_id)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L185) |
| function | `_latest_chronicle_brief` | `(*, run_id, focus_key)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L195) |
| function | `_latest_chronicle_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L207) |
| function | `_latest_regulation_signal` | `(*, run_id, focus_key)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L219) |
| function | `_derive_continuity_watchfulness` | `(*, relation_watchfulness, regulation_watchfulness)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L231) |
| function | `_derive_continuity_weight` | `(*, chronicle_weight, relation_confidence)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L237) |
| function | `_derive_continuity_state` | `(*, relation_state, continuity_alignment, continuity_watchfulness, continuity_weight)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L245) |
| function | `_continuity_summary` | `(*, focus, continuity_state, continuity_alignment, continuity_watchfulness, continuity_weight)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L261) |
| function | `_grounding_mode` | `(*, has_chronicle_brief, has_chronicle_signal, has_regulation)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L276) |
| function | `_with_runtime_view` | `(record, signal)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L288) |
| function | `_with_surface_view` | `(item)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L310) |
| function | `_relation_continuity_surface_extra` | `(summary, latest)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L326) |
| function | `_focus_key` | `(item)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L347) |
| function | `_anchor` | `(item)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L351) |
| function | `_canonical_segment` | `(value, *, index)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L361) |
| function | `_merge_fragments` | `(*values)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L373) |
| function | `_stronger_confidence` | `(*values)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L385) |
| function | `_value` | `(*values, default)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L397) |
| function | `_grounding_mode_from_support_summary` | `(value)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L405) |
| function | `_source_anchor_from_support_summary` | `(value)` | — | [src](../../../core/services/relation_continuity_signal_tracking.py#L413) |

