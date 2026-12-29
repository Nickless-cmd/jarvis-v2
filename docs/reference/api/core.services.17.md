# `core.services.17` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/flade_negativ_kontrol.py`
_Negativ kontrol og holdout for flade-valget (acceptscenarie 82, 18/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Prompt` | `` | — | [src](../../../core/services/flade_negativ_kontrol.py#L27) |
| function | `_p` | `(id_, klasse, tekst, opgave, antal, akser, ja)` | — | [src](../../../core/services/flade_negativ_kontrol.py#L37) |
| function | `produktions_valg` | `(p)` | Samme beslutningsvej som ``vaelg_flade``: kommer der en flade/et værktøj? | [src](../../../core/services/flade_negativ_kontrol.py#L117) |
| function | `evaluer` | `(valg=…, holdout=…)` | Mål selektionspræcision og unødvendige visuelle svar. Ingen adoptionstal. | [src](../../../core/services/flade_negativ_kontrol.py#L131) |

## `core/services/flade_projektion.py`
_Read-only operatør-/headless-projektion af flade-telemetrien._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_sikkert` | `(navn, fn, *args)` | — | [src](../../../core/services/flade_projektion.py#L14) |
| function | `projektion` | `(dage=…)` | — | [src](../../../core/services/flade_projektion.py#L21) |

## `core/services/flade_release_trace.py`
_Første brudte invariant i release-kæden — målt LIVE pr. delta og pr. run (24/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_selvsikker` | `(fallback)` | Måling i streamens varme sti må aldrig kunne vælte et svar: enhver undtagelse bliver ``fallback``. | [src](../../../core/services/flade_release_trace.py#L36) |
| function | `kandidat` | `(kilde, payload)` | Er dette delta en mulig flade-leverance? (fence-markør eller gate-metadata). | [src](../../../core/services/flade_release_trace.py#L51) |
| function | `foerste_brudte` | `(*, flag, kilde, payload, marker_clean, emitted, bind_grund, mapped)` | Navnet på den første brudte invariant i kæden for ét kandidat-delta (se modulets docstring). Ren funktion; kaster aldrig. | [src](../../../core/services/flade_release_trace.py#L57) |
| function | `noter_kandidat` | `(*, run, producer_run=…, stadie, delta, **detalje)` | Journal + Centralen (samme observe-kanal som `flade_ack_stream._note_render_ack`). Self-safe. | [src](../../../core/services/flade_release_trace.py#L80) |
| function | `taell_delta` | `(run)` | Delta-indeks pr. run (1-baseret). Kaldes for HVERT tekst-delta, så indekset kan sammenholdes med kandidat-deltaer. | [src](../../../core/services/flade_release_trace.py#L97) |
| function | `afslut` | `(run)` | Opsummering ved run-slut: kandidater, om en release blev udsendt, og den første brudte invariant. Kun for runs med kandidater. | [src](../../../core/services/flade_release_trace.py#L105) |
| function | `_observe` | `(run, event, grund, **detalje)` | — | [src](../../../core/services/flade_release_trace.py#L117) |
| function | `noter_gate_ud` | `(run, text, surfaces, degradations)` | Hvad gaten FAKTISK afgav for et tekststykke (kun når stykket bærer markøren eller gaten afgav noget): ``surfaces``/``degradations`` pr. kald. | [src](../../../core/services/flade_release_trace.py#L129) |
| function | `noter_fjernet` | `(run, sted, *, pending_foer, pending_efter, dele, uaendret, detalje=…)` | Et nedstrøms lag fjernede ``flade_release`` fra et delta (proveniens kan ikke bevares). ``sted`` = lifecycle | wire. | [src](../../../core/services/flade_release_trace.py#L139) |

## `core/services/flade_render_ack_state.py`
_Bounded, process-local state for the default-off client render pilot._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_read_flag` | `()` | — | [src](../../../core/services/flade_render_ack_state.py#L22) |
| function | `enabled` | `()` | Offer ACK only when login can issue the generation claim ACK requires. | [src](../../../core/services/flade_render_ack_state.py#L31) |
| function | `_identifier` | `(value)` | — | [src](../../../core/services/flade_render_ack_state.py#L45) |
| function | `canonical_principal` | `(raw)` | Kanonisk ``users.user_id`` for et eksternt identitetstoken (fx Discord-id). | [src](../../../core/services/flade_render_ack_state.py#L51) |
| class | `RunScope` | `` | — | [src](../../../core/services/flade_render_ack_state.py#L72) |
| method | `RunScope.__post_init__` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L78) |
| class | `Ticket` | `` | — | [src](../../../core/services/flade_render_ack_state.py#L84) |
| class | `CapacityExceeded` | `` | A per-run memory bound would be exceeded. | [src](../../../core/services/flade_render_ack_state.py#L90) |
| class | `RenderAckRun` | `` | Run-owned evidence; closing a run permanently rejects further reports. | [src](../../../core/services/flade_render_ack_state.py#L94) |
| method | `RenderAckRun.__init__` | `(self, scope, *, enabled, clock=…, max_surfaces=…, max_connections=…)` | — | [src](../../../core/services/flade_render_ack_state.py#L101) |
| method | `RenderAckRun.create_surface` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L116) |
| method | `RenderAckRun.bind_surface` | `(self, surface_id, revision)` | Bind a server-verified release, never an id from a client report. | [src](../../../core/services/flade_render_ack_state.py#L126) |
| method | `RenderAckRun.revise` | `(self, surface_id)` | — | [src](../../../core/services/flade_render_ack_state.py#L144) |
| method | `RenderAckRun.offer` | `(self, surface_id, connection_id, *, deadline_seconds)` | — | [src](../../../core/services/flade_render_ack_state.py#L153) |
| method | `RenderAckRun._find` | `(self, scope, connection_id, ticket)` | — | [src](../../../core/services/flade_render_ack_state.py#L176) |
| method | `RenderAckRun.record` | `(self, scope, connection_id, ticket, outcome, *, defer_failure=…, before_publish=…)` | — | [src](../../../core/services/flade_render_ack_state.py#L191) |
| method | `RenderAckRun.status` | `(self, scope, connection_id, ticket)` | Return closed for an authenticated ticket once terminal; no reopening. | [src](../../../core/services/flade_render_ack_state.py#L218) |
| method | `RenderAckRun.failed_offer` | `(self, scope, connection_id, surface_ids)` | Read explicit failure evidence WITHOUT consuming it. | [src](../../../core/services/flade_render_ack_state.py#L230) |
| method | `RenderAckRun.confirmed_offer` | `(self, scope, connection_id, surface_ids)` | Read explicit positive render evidence WITHOUT consuming anything. | [src](../../../core/services/flade_render_ack_state.py#L252) |
| method | `RenderAckRun.observed_outcomes` | `(self, scope, connection_id, surface_ids)` | Per-flade udfald uden at forbruge noget. Kun eksplicit klient-evidens. | [src](../../../core/services/flade_render_ack_state.py#L272) |
| method | `RenderAckRun.failed_surface` | `(self, scope, connection_id, surface_ids)` | Evidence only for a live connection and producer-owned identities. | [src](../../../core/services/flade_render_ack_state.py#L288) |
| method | `RenderAckRun.close` | `(self)` | — | [src](../../../core/services/flade_render_ack_state.py#L293) |
| method | `RenderAckRun.disconnect` | `(self, connection_id)` | Revoke a known connection without allowing its identity to be reused. | [src](../../../core/services/flade_render_ack_state.py#L297) |

## `core/services/flade_render_login.py`
_Opt one account generation into render ACK on its next verified Google login._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `selection` | `()` | Read fresh, strict selection. Missing or invalid data disables the pilot. | [src](../../../core/services/flade_render_login.py#L17) |
| function | `same_account` | `(uid, external)` | An external workspace identity needs both directions, without a cache. | [src](../../../core/services/flade_render_login.py#L45) |
| function | `google_subject` | `(email, linked, role)` | Only the verified Google callback can request a new generation claim. | [src](../../../core/services/flade_render_login.py#L52) |
| function | `verified_render_account` | `(claims)` | Revalidate a reserved, render-only claim after normal bearer verification. | [src](../../../core/services/flade_render_login.py#L76) |
| function | `render_generation` | `(claims, principal)` | Only for ACK handlers. All ordinary token consumers keep the original sub. | [src](../../../core/services/flade_render_login.py#L111) |
| function | `request_matches` | `(request, uid, bound_user)` | Keep the original request/workspace equality and reject legacy offers. | [src](../../../core/services/flade_render_login.py#L119) |

## `core/services/flade_repair.py`
_Bounded flade-repair for Chat Mode (side-41673c3b7e)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_tabel_flade` | `(text)` | — | [src](../../../core/services/flade_repair.py#L34) |
| function | `_stats_flade` | `(text)` | — | [src](../../../core/services/flade_repair.py#L60) |
| function | `reparer_flade` | `(text, *, scope=…)` | Returnér ``text`` + højst én flade-blok, ellers ``text`` uændret. | [src](../../../core/services/flade_repair.py#L75) |

## `core/services/flade_revision.py`
_G5 lag 1: durable flade-revisioner._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `RevisionFejl` | `` | Ugyldig revision — afvises før den når disken. | [src](../../../core/services/flade_revision.py#L72) |
| class | `RevisionKonflikt` | `` | Klientens forventede grundlag er ikke længere det nyeste. | [src](../../../core/services/flade_revision.py#L76) |
| class | `RevisionUtilgaengelig` | `` | The authoritative history could not be safely read or written. | [src](../../../core/services/flade_revision.py#L85) |
| class | `FladeRevision` | `` | Én nummereret tilstand af en flade, med sin oprindelse. | [src](../../../core/services/flade_revision.py#L90) |
| method | `FladeRevision.til_json` | `(self)` | — | [src](../../../core/services/flade_revision.py#L107) |
| method | `FladeRevision.fra_json` | `(cls, flade_id, typ, raa)` | — | [src](../../../core/services/flade_revision.py#L122) |
| function | `flade_identitet` | `(typ, binds, *, session_id, besked_id, instans=…)` | Stabil, host-genereret identitet for én konkret flade-instans. | [src](../../../core/services/flade_revision.py#L140) |
| function | `_valider_state` | `(state)` | — | [src](../../../core/services/flade_revision.py#L192) |
| function | `_valider_spec` | `(spec)` | Et helt flade-snapshot, eller ``None`` når formen ikke er ændret. | [src](../../../core/services/flade_revision.py#L226) |
| function | `_historik` | `(post)` | Reject damaged nested history rather than silently deleting or hiding it. | [src](../../../core/services/flade_revision.py#L265) |
| function | `_alle` | `(flade_id, *, owner, workspace)` | — | [src](../../../core/services/flade_revision.py#L287) |
| function | `gem_revision` | `(typ, state, *, owner, workspace, mandate, session_id, besked_id, instans=…, expected_base_revision=…, spec=…)` | Gem en ny revision af fladens state. Returnerer den gemte revision. | [src](../../../core/services/flade_revision.py#L309) |
| function | `hent_seneste` | `(flade_id, *, owner, workspace)` | Nyeste revision for denne ejer/workspace, eller ``None``. | [src](../../../core/services/flade_revision.py#L410) |
| function | `hent_revision` | `(flade_id, revision, *, owner, workspace)` | En bestemt revision — historikken kan læses tilbage, ikke kun seneste. | [src](../../../core/services/flade_revision.py#L418) |
| function | `liste_revisioner` | `(flade_id, *, owner, workspace, limit=…)` | Revisioner nyeste først, højst ``limit``. | [src](../../../core/services/flade_revision.py#L428) |

## `core/services/flade_revision_authority.py`
_Revision scope pilot: verify the current principal and assistant source._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `enabled` | `()` | — | [src](../../../core/services/flade_revision_authority.py#L12) |
| function | `require_source` | `(session_id, message_id, workspace, owner)` | Require current verified principal, stamped session and assistant message. | [src](../../../core/services/flade_revision_authority.py#L28) |

## `core/services/flade_revision_db.py`
_Pilot revisions tied to a persisted assistant surface and live DB authority._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_unavailable` | `()` | — | [src](../../../core/services/flade_revision_db.py#L20) |
| function | `_source` | `(conn, session_id, message_id, owner, workspace)` | — | [src](../../../core/services/flade_revision_db.py#L26) |
| function | `_surface` | `(source, session_id, typ, instans)` | — | [src](../../../core/services/flade_revision_db.py#L39) |
| function | `_schema` | `(conn)` | — | [src](../../../core/services/flade_revision_db.py#L80) |
| function | `_authorized` | `(owner, workspace, session_id, message_id, typ, instans)` | — | [src](../../../core/services/flade_revision_db.py#L96) |
| function | `_history` | `(conn, scope, digest, key, typ)` | — | [src](../../../core/services/flade_revision_db.py#L132) |
| function | `read` | `(typ, flade_id, *, owner, workspace, session_id, message_id, instans)` | — | [src](../../../core/services/flade_revision_db.py#L162) |
| function | `save` | `(typ, flade_id, state, *, owner, workspace, session_id, message_id, instans, expected_base_revision, spec)` | — | [src](../../../core/services/flade_revision_db.py#L172) |

## `core/services/flade_runde_repair.py`
_Ét afgrænset reparationskald for flader degraderet i den agentiske gren._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_vaelg` | `(poster)` | De poster der har en hel blok og kan være i ét kald uden at blive klippet. | [src](../../../core/services/flade_runde_repair.py#L32) |
| function | `_flade_data` | `(blok)` | Parse one fenced surface without normalising or inventing values. | [src](../../../core/services/flade_runde_repair.py#L46) |
| function | `_bevarer_data` | `(original, rettet)` | Accept only structural repair; every original path and value stays put. | [src](../../../core/services/flade_runde_repair.py#L59) |
| function | `_deterministisk_reparation` | `(blok, run_id)` | Add only an unambiguous missing discriminator; never synthesize data. | [src](../../../core/services/flade_runde_repair.py#L82) |
| function | `_certificér` | `(tekst, originaler, run_id)` | Fresh fail-closed validation plus exact source-data conservation. | [src](../../../core/services/flade_runde_repair.py#L103) |
| function | `_indsaet` | `(tekst, bindinger, erstatninger, blok_id=…)` | Sæt hver reparation ind på den markør dens ``surface_id`` er bundet til. | [src](../../../core/services/flade_runde_repair.py#L118) |
| function | `_bundne` | `(bindinger)` | — | [src](../../../core/services/flade_runde_repair.py#L153) |
| function | `reparer_degraderede` | `(run, *, turn, controller, base_messages, provider, model)` | Reparér turens degraderede flader på stedet. Yielder SSE-frames; fail-open. | [src](../../../core/services/flade_runde_repair.py#L157) |

## `core/services/flade_semantic_fallback.py`
_Conservative, bounded textual projection of selected native surfaces._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_unique_object` | `(pairs)` | — | [src](../../../core/services/flade_semantic_fallback.py#L13) |
| function | `_text` | `(value, *, optional=…, limit=…)` | — | [src](../../../core/services/flade_semantic_fallback.py#L22) |
| function | `semantic_fallback` | `(fence, *, _depth=…)` | Return exact facts from a small recognized surface, else an empty string. | [src](../../../core/services/flade_semantic_fallback.py#L35) |
| function | `fence_meta` | `(fence)` | Fladens type og (hvis sikker) titel til metadata — aldrig til visning af indhold. Tom dict ved enhver tvivl (samme parser som ``semantic_fallback``). | [src](../../../core/services/flade_semantic_fallback.py#L325) |

## `core/services/flade_sene_kvitteringer.py`
_Sene klient-kvitteringer som kontekst for EFTERFØLGENDE ture (Q, 24/12-2026)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `notice` | `(scope, *, aktuelt_run=…)` | Kompakt tekst, eller '' når der intet er. | [src](../../../core/services/flade_sene_kvitteringer.py#L24) |
| function | `opdater_hale` | `(tur_hale, run)` | Læg/fjern noten på turens hale (én vedvarende blok der opdateres, aldrig ophobes). | [src](../../../core/services/flade_sene_kvitteringer.py#L53) |

## `core/services/flade_server_taeller.py`
_Server-side tæller for degraderede ``jarvis-ui``-flader._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_i_dag` | `()` | — | [src](../../../core/services/flade_server_taeller.py#L66) |
| function | `_tael_i_dag` | `()` | Tæl dagens linjer bagfra — filen er kronologisk, så de ligger i halen. | [src](../../../core/services/flade_server_taeller.py#L70) |
| function | `_rotér_hvis_stor` | `()` | Rotér en fyldt fil væk — kun hvis dens sidste linje er fra i går. | [src](../../../core/services/flade_server_taeller.py#L106) |
| function | `noter` | `(udfald, *, fejl=…, run_id=…, blok=…)` | Gem kun kategorier; indhold, fejltekst og id kan indeholde private data. | [src](../../../core/services/flade_server_taeller.py#L124) |
| function | `noter_fra_guard` | `(*, foer, efter, aendringer, run_id=…)` | Omsæt guardens ændringsliste til tællerlinjer. | [src](../../../core/services/flade_server_taeller.py#L149) |
| function | `taelling` | `(dage=…)` | Aggregér de seneste ``dage`` dage: pr. dag og pr. udfald, plus top-fejl. | [src](../../../core/services/flade_server_taeller.py#L184) |
| function | `daekning` | `(dage=…)` | Andelen af Jarvis' svar der bærer en ``jarvis-ui``-flade. | [src](../../../core/services/flade_server_taeller.py#L239) |

## `core/services/flade_shared.py`
_Optional composition bindings, validated by the authoritative UI guard._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_finite` | `(value)` | — | [src](../../../core/services/flade_shared.py#L11) |
| function | `_name` | `(value)` | — | [src](../../../core/services/flade_shared.py#L15) |
| function | `_number` | `(expr, values)` | — | [src](../../../core/services/flade_shared.py#L19) |
| function | `shared_error` | `(data)` | — | [src](../../../core/services/flade_shared.py#L30) |
| function | `_validate` | `(data)` | — | [src](../../../core/services/flade_shared.py#L40) |

## `core/services/flade_stream_gate.py`
_Flade-frigivelsesgate — én autoritativ præsentationskontrakt på udgangen._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `FladeFejl` | `` | Én udsendt markør: den rå blok og validatorens fejl. Kun i hukommelsen. | [src](../../../core/services/flade_stream_gate.py#L60) |
| class | `SurfaceOccurrence` | `` | Identity and Python-character span in one released text result. | [src](../../../core/services/flade_stream_gate.py#L76) |
| class | `GateResult` | `` | — | [src](../../../core/services/flade_stream_gate.py#L86) |
| class | `_Fragments` | `` | List with the length of emitted text maintained in constant time. | [src](../../../core/services/flade_stream_gate.py#L93) |
| method | `_Fragments.__init__` | `(self)` | — | [src](../../../core/services/flade_stream_gate.py#L96) |
| method | `_Fragments.append` | `(self, text)` | — | [src](../../../core/services/flade_stream_gate.py#L100) |
| function | `_uafsluttet_markor` | `(tekst)` | Længden af den længste hale der er et ufuldstændigt fence-prefix. | [src](../../../core/services/flade_stream_gate.py#L105) |
| function | `_scan_fence_end` | `(text, pos, in_string, escaped, marker=…)` | Find a fence outside JSON strings, retaining at most two pending ticks. | [src](../../../core/services/flade_stream_gate.py#L119) |
| function | `_uafsluttet_kodehegn` | `(tekst, *, linjestart)` | Hold an unfinished fence line until its complete delimiter is known. | [src](../../../core/services/flade_stream_gate.py#L141) |
| function | `_uafsluttet_bar_markor` | `(tekst, *, linjestart, i_andet_hegn)` | Længden af en hale ved linjestart der kan blive en bar ``jarvis-ui``-blok. | [src](../../../core/services/flade_stream_gate.py#L163) |
| function | `_kan_blive_json_fortsaettelse` | `(del_linje)` | True hvis en ufærdig linje stadig kan udvikle sig til JSON-fortsættelse. | [src](../../../core/services/flade_stream_gate.py#L193) |
| function | `_find_bar_blok_slut_i_hold` | `(hold)` | Returnér slut-indeks (ekskl. afsluttende ``\n``) hvis bar blok er færdig. | [src](../../../core/services/flade_stream_gate.py#L203) |
| class | `FladeReleaseGate` | `` | Holder uafsluttede ``jarvis-ui``-blokke tilbage og validerer dem ved luk. | [src](../../../core/services/flade_stream_gate.py#L246) |
| method | `FladeReleaseGate.__init__` | `(self, *, run_id=…, maks_hold=…, identity_enabled=…, fail_closed=…, fejlsink=…)` | — | [src](../../../core/services/flade_stream_gate.py#L254) |
| method | `FladeReleaseGate.degraderet` | `(self)` | Antal blokke denne gate har degraderet. Til telemetri og tests. | [src](../../../core/services/flade_stream_gate.py#L291) |
| method | `FladeReleaseGate.holder` | `(self)` | True når der lige nu ligger en uafsluttet flade tilbage. | [src](../../../core/services/flade_stream_gate.py#L296) |
| method | `FladeReleaseGate.pending` | `(self)` | Whether text is buffered or being discarded across a boundary. | [src](../../../core/services/flade_stream_gate.py#L301) |
| method | `FladeReleaseGate._discard_overflow` | `(self)` | Discard without buffering until a provable close; preserve following prose. | [src](../../../core/services/flade_stream_gate.py#L305) |
| method | `FladeReleaseGate._avancer_tilstand` | `(self, tekst)` | Opdatér linjestart og evt. omgivende ikke-jarvis-ui kodehegn. | [src](../../../core/services/flade_stream_gate.py#L361) |
| method | `FladeReleaseGate._find_foerste_bar_start` | `(self, tekst)` | Find indeks for første bare ``jarvis-ui``-blok i ``tekst``. | [src](../../../core/services/flade_stream_gate.py#L431) |
| method | `FladeReleaseGate._find_alternative_surface` | `(self, text)` | Find a complete top-level Markdown header, skipping outer code. | [src](../../../core/services/flade_stream_gate.py#L493) |
| method | `FladeReleaseGate.feed` | `(self, text)` | Tilføj tekst og returnér den del der må frigives nu. | [src](../../../core/services/flade_stream_gate.py#L523) |
| method | `FladeReleaseGate.feed_structured` | `(self, text)` | Return released text and optional identities relative to that text. | [src](../../../core/services/flade_stream_gate.py#L527) |
| method | `FladeReleaseGate._feed` | `(self, text, *, structured)` | — | [src](../../../core/services/flade_stream_gate.py#L531) |
| method | `FladeReleaseGate._feed_piece` | `(self, piece, *, structured)` | — | [src](../../../core/services/flade_stream_gate.py#L560) |
| method | `FladeReleaseGate._append_surface` | `(self, ud, surfaces, degradations, blok)` | — | [src](../../../core/services/flade_stream_gate.py#L744) |
| method | `FladeReleaseGate._identity` | `(self, start, end)` | — | [src](../../../core/services/flade_stream_gate.py#L767) |
| method | `FladeReleaseGate.flush` | `(self)` | Frigiv det sidste. En uafsluttet fence degraderes; en bar blok valideres. | [src](../../../core/services/flade_stream_gate.py#L774) |
| method | `FladeReleaseGate.flush_structured` | `(self)` | Flush with identities for complete bare blocks, if enabled. | [src](../../../core/services/flade_stream_gate.py#L778) |
| method | `FladeReleaseGate._flush` | `(self, *, structured)` | — | [src](../../../core/services/flade_stream_gate.py#L782) |
| method | `FladeReleaseGate._kan_repareres` | `(self)` | En degraderet blok skal have identitet når den kan repareres, også uden pilot. | [src](../../../core/services/flade_stream_gate.py#L816) |
| method | `FladeReleaseGate._frigiv` | `(self, blok)` | Validér en komplet blok med den autoritative kontrakt. | [src](../../../core/services/flade_stream_gate.py#L820) |
| method | `FladeReleaseGate._release_block` | `(self, blok, *, certify)` | — | [src](../../../core/services/flade_stream_gate.py#L835) |
| method | `FladeReleaseGate._noter_fejl` | `(self, blok)` | — | [src](../../../core/services/flade_stream_gate.py#L850) |
| method | `FladeReleaseGate._frigiv_certified` | `(self, blok)` | Preserve legacy output while failing closed on uncertain validation. | [src](../../../core/services/flade_stream_gate.py#L863) |
| method | `FladeReleaseGate._noter_gate_fejl` | `(self)` | Tæl en gate-fejl (guarden kastede) uden at røre fejlsinken eller leveringen. | [src](../../../core/services/flade_stream_gate.py#L896) |
| method | `FladeReleaseGate._degrader` | `(self, *, rapportér=…)` | — | [src](../../../core/services/flade_stream_gate.py#L904) |

## `core/services/flade_surface_provenance.py`
_Bounded process-local proof from producer gate to exact public v2 release._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SurfaceProvenance` | `` | — | [src](../../../core/services/flade_surface_provenance.py#L18) |
| method | `SurfaceProvenance.__init__` | `(self, *, clock=…, capacity=…, ttl=…)` | — | [src](../../../core/services/flade_surface_provenance.py#L19) |
| method | `SurfaceProvenance._prune` | `(self)` | — | [src](../../../core/services/flade_surface_provenance.py#L29) |
| method | `SurfaceProvenance.remember` | `(self, run, surface, text)` | — | [src](../../../core/services/flade_surface_provenance.py#L39) |
| method | `SurfaceProvenance.bind` | `(self, producer_run, wire_run, source, raw, mapped)` | — | [src](../../../core/services/flade_surface_provenance.py#L58) |
| method | `SurfaceProvenance.verify` | `(self, wire_run, surfaces)` | — | [src](../../../core/services/flade_surface_provenance.py#L97) |
| method | `SurfaceProvenance.verified_digest` | `(self, wire_run, surface, *, producer_run=…)` | Return the digest for exact coordinates and, if supplied, producer. | [src](../../../core/services/flade_surface_provenance.py#L117) |
| method | `SurfaceProvenance.locate` | `(self, wire_run, surface_id, revision)` | Resolve one already-bound identity to its exact public coordinates. | [src](../../../core/services/flade_surface_provenance.py#L136) |
| method | `SurfaceProvenance.public_identities` | `(self, wire_run)` | Return only previously bound identities for an authorized run. | [src](../../../core/services/flade_surface_provenance.py#L150) |
| method | `SurfaceProvenance.verify_stream` | `(self, wire_run, surfaces, capability)` | — | [src](../../../core/services/flade_surface_provenance.py#L160) |

## `core/services/flade_surface_release_binding.py`
_One authority for binding producer surface identity to public wire placement._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `remember_release` | `(producer_run, source, raw, *, registry=…)` | Remember exact producer spans before any projection can bind them. | [src](../../../core/services/flade_surface_release_binding.py#L8) |
| function | `bind_release` | `(producer_run, wire_run, source, raw, *, block_index, start, text, registry=…)` | Map and bind a gate-issued identity; return nothing on uncertain proof. | [src](../../../core/services/flade_surface_release_binding.py#L25) |
| function | `bind_release_med_aarsag` | `(producer_run, wire_run, source, raw, *, block_index, start, text, registry=…)` | Som ``bind_release``, men siger HVILKET trin der afviste: ``''`` (ok), ``mapping_tom`` eller ``provenance_bind_afvist``. | [src](../../../core/services/flade_surface_release_binding.py#L41) |
| function | `correction_target` | `(wire_run, surface_id, revision, *, registry=…)` | Resolve correction placement only through the provenance registry. | [src](../../../core/services/flade_surface_release_binding.py#L65) |

## `core/services/flade_surface_remap.py`
_Conservative mapping of one gate release through order-preserving transforms._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_utf16_length` | `(text)` | — | [src](../../../core/services/flade_surface_remap.py#L15) |
| class | `TextPart` | `` | — | [src](../../../core/services/flade_surface_remap.py#L20) |
| class | `MappedSurface` | `` | — | [src](../../../core/services/flade_surface_remap.py#L27) |
| function | `remap_surfaces` | `(result, parts)` | Map only proven, unchanged releases in linear time; otherwise return (). | [src](../../../core/services/flade_surface_remap.py#L41) |

## `core/services/flade_surface_wire.py`
_Translate a verified terminal release into conservative v2 surface offsets._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `map_terminal_release` | `(source, raw, block_index, start, text)` | — | [src](../../../core/services/flade_surface_wire.py#L12) |

## `core/services/flade_terminal_provenance.py`
_Private object-identity evidence for an authoritative terminal frame._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Origin` | `` | — | [src](../../../core/services/flade_terminal_provenance.py#L15) |
| class | `_ProducerTerminal` | `` | — | [src](../../../core/services/flade_terminal_provenance.py#L22) |
| class | `_DeliveredTerminal` | `` | — | [src](../../../core/services/flade_terminal_provenance.py#L26) |
| function | `_put` | `(registry, key, value, now)` | — | [src](../../../core/services/flade_terminal_provenance.py#L37) |
| function | `origin` | `(run, session, capability, *, producer_run=…)` | — | [src](../../../core/services/flade_terminal_provenance.py#L43) |
| function | `register_detached` | `(source)` | — | [src](../../../core/services/flade_terminal_provenance.py#L51) |
| function | `detached_origin` | `(run, session)` | Resolve only the verified producer alias belonging to this live log. | [src](../../../core/services/flade_terminal_provenance.py#L59) |
| function | `producer_terminal` | `(frame, source, *, outcome)` | — | [src](../../../core/services/flade_terminal_provenance.py#L73) |
| function | `transfer` | `(frame, source, producer_capability, subscriber_capability, *, destination_run=…)` | Transfer only the intact producer object to one subscriber capability. | [src](../../../core/services/flade_terminal_provenance.py#L84) |
| function | `delivered` | `(frame, run, session, subscriber_capability)` | — | [src](../../../core/services/flade_terminal_provenance.py#L102) |

## `core/services/flade_ui_kill_switch.py`
_Samlet master kill-switch for Intelligent UI-feature-piloter (acceptrække 85)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `parse_value` | `(value, *, strict=…)` | Fortolk en dekodet kill-switch-værdi. | [src](../../../core/services/flade_ui_kill_switch.py#L39) |
| function | `parse_row` | `(row, *, strict=…)` | Fortolk en rå SQL-række ``(value_json,)`` fra ``runtime_state_kv``. | [src](../../../core/services/flade_ui_kill_switch.py#L70) |
| function | `_read_row` | `(conn=…)` | — | [src](../../../core/services/flade_ui_kill_switch.py#L83) |
| function | `is_active` | `(conn=…)` | Returnér True når master kill-switchen er aktiv (eller ulæselig/ugyldig). | [src](../../../core/services/flade_ui_kill_switch.py#L98) |
| function | `is_active_strict` | `(conn=…)` | Som ``is_active``, men kaster ved korrupt værdi eller læsefejl. | [src](../../../core/services/flade_ui_kill_switch.py#L110) |

## `core/services/flow_state_detection.py`
_Flow State Detection — when everything clicks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `update_flow_detection` | `(*, recent_outcomes, correction_count=…, sustained_minutes=…)` | — | [src](../../../core/services/flow_state_detection.py#L11) |
| function | `get_flow_state` | `()` | — | [src](../../../core/services/flow_state_detection.py#L33) |
| function | `build_flow_state_surface` | `()` | — | [src](../../../core/services/flow_state_detection.py#L37) |

## `core/services/followup_observer.py`
_Followup-cluster — gør den agentiske followup-loop synlig i Den Intelligente Central._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_observe` | `(nerve, run_id, **data)` | — | [src](../../../core/services/followup_observer.py#L24) |
| function | `note_round` | `(run_id, round_num, provider=…, model=…, *, exchanges=…)` | En agentisk followup-runde startede. Metadata-only. | [src](../../../core/services/followup_observer.py#L33) |
| function | `note_round_failed` | `(run_id, round_num, provider=…, error=…, **data)` | En followup-runde fejlede (provider-fejl) → synlig. Det er her copilot-400 / | [src](../../../core/services/followup_observer.py#L41) |
| function | `note_round_retry` | `(run_id, round_num, attempt, reason=…, *, outcome=…, **data)` | RUND-NIVEAU RETRY (spec §4.1/S7): en forbigående runde-fejl blev retry'et | [src](../../../core/services/followup_observer.py#L49) |
| function | `note_lean_prompt` | `(run_id, round_num, *, provider=…, model=…, before_chars=…, after_chars=…, saved_tokens=…, applied=…)` | LEAN AGENTIC-PROMPT (spec §4.7/I7): på runde ≥2 trimmede vi den tunge per-turn- | [src](../../../core/services/followup_observer.py#L67) |
| function | `note_loop_complete` | `(run_id, *, rounds=…, exit_reason=…, provider=…, model=…)` | Followup-loopet sluttede → observe runder kørt + exit-grund (completed/ | [src](../../../core/services/followup_observer.py#L81) |
| function | `note_empty_completion` | `(run_id, *, provider=…, model=…, rounds=…, tools_executed=…, session_id=…, path=…)` | TAVS CUT-OFF: loopet sluttede 'completed' men producerede INTET synligt svar. | [src](../../../core/services/followup_observer.py#L90) |
| function | `note_truncation` | `(run_id, *, provider=…, model=…, text_len=…, round_num=…)` | AFKORTET SVAR (finish_reason='length'): provideren lukkede streamen tidligt, | [src](../../../core/services/followup_observer.py#L129) |
| function | `note_hollow_promise` | `(run_id, *, provider=…, model=…, round_index=…, session_id=…, resolved=…)` | TOM LØFTE (4. jul): modellen lovede imminent handling men kaldte NUL værktøj hele | [src](../../../core/services/followup_observer.py#L163) |
| function | `note_resend` | `(run_id, *, provider=…, model=…, recovered=…)` | RESEND-PÅ-TOM (Bjørn option 1): runtimen fangede en transient tom completion | [src](../../../core/services/followup_observer.py#L206) |
| function | `note_leak` | `(run_id, *, provider=…, model=…, chars=…, reason=…)` | LEAK/DUMP: modellen echoede et råt (kæmpe) tool-result som prosa-svar i stedet | [src](../../../core/services/followup_observer.py#L215) |
| function | `note_degeneration` | `(run_id, *, provider=…, model=…, reason=…, chars=…)` | MODEL-LOOP: streaming-laget fangede en runaway-repetition og dræbte den ved | [src](../../../core/services/followup_observer.py#L234) |
| function | `followup_summary` | `(*, window=…)` | Read-only: nylig followup-loop-aktivitet (til MC). Self-safe. | [src](../../../core/services/followup_observer.py#L253) |

## `core/services/followup_output_budget.py`
_Output-token budget for agentic follow-up rounds + the "reasoning ate the_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `followup_max_tokens` | `(provider, model=…)` | Output budget for one follow-up round on ``provider``. | [src](../../../core/services/followup_output_budget.py#L35) |
| function | `reasoning_exhausted` | `(*, finish_reason, text, tool_calls)` | True when the provider stopped for length and nothing usable came out: | [src](../../../core/services/followup_output_budget.py#L43) |
| function | `supports_nonthinking_retry` | `(provider, model)` | Only DeepSeek thinking models can be re-run with thinking disabled. | [src](../../../core/services/followup_output_budget.py#L53) |
| function | `nonthinking_retry_body` | `()` | Extra request fields that disable DeepSeek thinking for the retry round. | [src](../../../core/services/followup_output_budget.py#L61) |

## `core/services/forced_tool_choice_probe.py`
_Måling: honorerer providerne `tool_choice="required"`?_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `note_forced_round` | `(*, run_id, provider, model, round_index, finish_reason, tool_calls, text_chars, reasoning_chars, tools_advertised, thinking_disabled)` | Registrér udfaldet af én runde kørt med ``tool_choice="required"``. | [src](../../../core/services/forced_tool_choice_probe.py#L50) |

## `core/services/forgetting_curve.py`
_Forgetting Curve — det jeg bliver ved at se, bliver. Resten falmer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `emne_for` | `(source)` | Emne-noeglen er KILDEN, ikke teksten. | [src](../../../core/services/forgetting_curve.py#L81) |
| function | `_ts` | `(iso)` | ISO-tidsstempel -> epoch-sekunder. None naar det ikke kan laeses. | [src](../../../core/services/forgetting_curve.py#L99) |
| function | `_emne_poster_indenfor` | `(reg, emne, nu_ts)` | (tidsstempel, noegle) for poster med SAMME emne inden for vinduet. | [src](../../../core/services/forgetting_curve.py#L110) |
| function | `_load` | `()` | — | [src](../../../core/services/forgetting_curve.py#L131) |
| function | `_save` | `(reg)` | — | [src](../../../core/services/forgetting_curve.py#L141) |
| function | `noegle_for` | `(focus, summary)` | Stabil identitet for et erindrings-udtraek. Udtraek baerer intet id. | [src](../../../core/services/forgetting_curve.py#L149) |
| function | `_normaliser` | `(preview)` | Sammenligningsform: smaa bogstaver, ingen tegnsaetning, eet mellemrum. | [src](../../../core/services/forgetting_curve.py#L173) |
| function | `_uden_praefiks` | `(preview)` | Fjern `focus`-praefikset («tankestroem: …») fra en `content_preview`. | [src](../../../core/services/forgetting_curve.py#L186) |
| function | `_find_dublet` | `(reg, tekst)` | Noeglen paa en post med SAMME normaliserede indhold, hvis nogen. | [src](../../../core/services/forgetting_curve.py#L199) |
| function | `register_memory` | `(*, memory_key, content_preview=…, initial_decay=…, source=…)` | Register a memory for decay tracking. | [src](../../../core/services/forgetting_curve.py#L247) |
| function | `reinforce_memory` | `(memory_key)` | Reinforce a memory — reset decay, increment reinforcement count. | [src](../../../core/services/forgetting_curve.py#L303) |
| function | `apply_decay_tick` | `(decay_increment=…)` | Apply one decay tick to all registered memories. | [src](../../../core/services/forgetting_curve.py#L315) |
| function | `get_active_memories` | `()` | Return memories with decay < 0.9 (still active). | [src](../../../core/services/forgetting_curve.py#L355) |
| function | `get_faded_memories` | `()` | Return memories with decay >= 0.9 (faded but archived). | [src](../../../core/services/forgetting_curve.py#L364) |
| function | `_is_carried` | `(payload)` | Baerer denne post indhold om mig/relationen — eller er den telemetri? | [src](../../../core/services/forgetting_curve.py#L400) |
| function | `carried_integrity` | `()` | Hvor meget af det baarne er stadig intakt — laest af laengslen. | [src](../../../core/services/forgetting_curve.py#L406) |
| function | `build_forgetting_curve_surface` | `()` | — | [src](../../../core/services/forgetting_curve.py#L470) |
| function | `tick` | `(_seconds=…)` | Hjerteslags-krog: se hvad der ER i sind nu, og lad resten falme. | [src](../../../core/services/forgetting_curve.py#L492) |

## `core/services/forgetting_engine.py`
_Forgetting engine — Lag 11 deletion logic._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_fredet_path` | `(path)` | — | [src](../../../core/services/forgetting_engine.py#L64) |
| function | `is_fredet_table` | `(table)` | — | [src](../../../core/services/forgetting_engine.py#L68) |
| function | `compute_period_label` | `(released_at, now)` | Render an aged period as a human label. | [src](../../../core/services/forgetting_engine.py#L76) |
| function | `_id_column_for` | `(table)` | Return the primary-key column name for a fade-eligible table. | [src](../../../core/services/forgetting_engine.py#L105) |
| function | `_scan_table_for_candidates` | `(*, table, workspace_id, decay_threshold, min_age_days, limit)` | Find IDs of rows that should fade. | [src](../../../core/services/forgetting_engine.py#L112) |
| function | `_soft_delete_row` | `(table, row_id)` | Mark row as soft-deleted. Returns True if updated. | [src](../../../core/services/forgetting_engine.py#L158) |
| function | `_hard_delete_expired_rows` | `(table, grace_days)` | Hard-delete rows whose grace window has expired. | [src](../../../core/services/forgetting_engine.py#L171) |
| function | `run_auto_cycle` | `(*, workspace_id)` | One auto-track cycle: scan, soft-delete, grace-sweep. | [src](../../../core/services/forgetting_engine.py#L185) |
| function | `release_memory` | `(*, memory_kind, memory_id, workspace_id=…, why=…)` | Self-track release: hard-delete + marker. Irrevocable. | [src](../../../core/services/forgetting_engine.py#L261) |
| function | `_is_anniversary` | `(released_at, now)` | True if the age of released_at is within 1 day of a round-number bucket. | [src](../../../core/services/forgetting_engine.py#L361) |
| function | `_is_proximity` | `(released_at, now)` | True if released_at is in the active 14–90 day window. | [src](../../../core/services/forgetting_engine.py#L368) |
| function | `format_forgetting_section_for_heartbeat` | `(*, workspace_id=…)` | Compact prompt-injection lines for the heartbeat awareness section. | [src](../../../core/services/forgetting_engine.py#L378) |

## `core/services/forgetting_runtime.py`
_Daemon for the forgetting (Lag 11) auto-track._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_get_workspace_lock` | `(workspace_id)` | Lazy per-workspace lock. | [src](../../../core/services/forgetting_runtime.py#L24) |
| function | `_run_one_cycle` | `(workspace_id)` | Acquire workspace lock, run engine, release. Never raises. | [src](../../../core/services/forgetting_runtime.py#L34) |
| function | `_list_active_workspaces` | `()` | Phase 1: only the default workspace. | [src](../../../core/services/forgetting_runtime.py#L63) |
| function | `_resolve_interval_seconds` | `()` | Read cadence from settings each loop entry — picks up edits. | [src](../../../core/services/forgetting_runtime.py#L68) |
| function | `_loop` | `()` | — | [src](../../../core/services/forgetting_runtime.py#L78) |
| function | `start_forgetting_runtime` | `()` | Start the periodic forgetting daemon. Idempotent. | [src](../../../core/services/forgetting_runtime.py#L98) |
| function | `stop_forgetting_runtime` | `()` | Signal the loop to exit. | [src](../../../core/services/forgetting_runtime.py#L111) |

## `core/services/gate_adapters.py`
_Gate-adaptere (unified-gate A.5) — wrapper EKSISTERENDE gates som Verdict-returnerende._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `claim_scanner_adapter` | `(ctx)` | claim_scanner.scan_response: repareret tekst ≠ input → claims fanget (YELLOW). | [src](../../../core/services/gate_adapters.py#L20) |
| function | `fabricated_claim_adapter` | `(ctx)` | detect_fabricated_work_claims: work-claim uden tool-evidens → YELLOW. | [src](../../../core/services/gate_adapters.py#L35) |
| function | `fact_gate_adapter` | `(ctx)` | fact_gate_enforce: uverificerede tal-/status-påstande → YELLOW (warn/fodnote). | [src](../../../core/services/gate_adapters.py#L82) |
| function | `_publish_diagnosis_event` | `(kind, result, session_id, run_id)` | Publicér det signal mood-regulatoren abonnerer på. | [src](../../../core/services/gate_adapters.py#L124) |
| function | `diagnosis_adapter` | `(ctx)` | Uverificeret completion-claim ELLER diagnose → YELLOW 'warn'. | [src](../../../core/services/gate_adapters.py#L141) |
| function | `register_truthgate_adapters` | `(k)` | Registrér TruthGate-cluster-adapterne i kernen (post_output, kognitiv). | [src](../../../core/services/gate_adapters.py#L183) |
| function | `register_truthgate_adapters_once` | `(k)` | Idempotent — registrér KUN hvis ikke allerede registreret (kaldes pr. run i | [src](../../../core/services/gate_adapters.py#L190) |

## `core/services/gate_auth.py`
_Auth-cluster gate 🔒 — tool-access (rolle-håndhævelse), SECURITY fail-CLOSED._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `auth_gate` | `(ctx)` | ctx: {role, scope, name}. Returnér ét SECURITY-Verdict for tool-access. | [src](../../../core/services/gate_auth.py#L25) |

## `core/services/gate_commit.py`
_Commit-cluster gate (beslutnings-disciplin)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `commit_gate` | `(ctx)` | Kør Commit-clusterens decision-conflict-check og returnér ét GRADERET Verdict. | [src](../../../core/services/gate_commit.py#L18) |
| function | `veto_gate` | `(ctx)` | Commit-cluster: affektiv bruger-pushback gater tool-eksekvering. | [src](../../../core/services/gate_commit.py#L44) |

## `core/services/gate_enforcement.py`
_Governed per-gate enforce-kill-switch for PRE-eksekverings-gates._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `is_enforced` | `(nerve, klass)` | True hvis gatens håndhævelse er aktiv. | [src](../../../core/services/gate_enforcement.py#L32) |
| function | `note_suppressed_block` | `(nerve, cluster, reason, *, detected_text=…, trigger_pattern=…, source_file=…, source_line=…, session_id=…, run_id=…)` | En gate ville have blokeret, men håndhævelsen er governed-OFF → registrér det som | [src](../../../core/services/gate_enforcement.py#L47) |

## `core/services/gate_eval.py`
_Gate-eval & paritets-harness (unified-gate Task 0.2)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_as_verdict` | `(name, raw)` | Normalisér en gate-returværdi til Verdict (genbruger kernens parser). | [src](../../../core/services/gate_eval.py#L35) |
| function | `_replay_marked` | `(turns, gate_fn, *, name=…)` | Kør gate_fn over hver turns `ctx`. Returnér verdicts + ét fejl-flag pr. turn. | [src](../../../core/services/gate_eval.py#L40) |
| function | `replay` | `(turns, gate_fn, *, name=…)` | Kør gate_fn over hver turns `ctx` og returnér normaliserede verdicts. | [src](../../../core/services/gate_eval.py#L60) |
| function | `parity` | `(turns, old_fn, new_fn)` | Sammenlign to gate-implementeringer pr. turn. Grøn paritet = nul mismatches | [src](../../../core/services/gate_eval.py#L65) |
| function | `score` | `(turns, gate_fn, *, label_key=…)` | Mål en gates beslutning mod ground-truth-labels pr. turn. | [src](../../../core/services/gate_eval.py#L88) |
| function | `load_fixtures` | `(path)` | Læs et jsonl-fixturset (én turn pr. linje). Tomme/kommenterede linjer ignoreres. | [src](../../../core/services/gate_eval.py#L120) |

## `core/services/gate_execution.py`
_Execution-cluster gate 🔒 — én graderet SECURITY-gate for ALLE tool-eksekverings-_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_red` | `(nerve, reason, classification)` | — | [src](../../../core/services/gate_execution.py#L46) |
| function | `_yellow` | `(nerve, classification)` | — | [src](../../../core/services/gate_execution.py#L51) |
| function | `_green` | `(nerve, classification)` | — | [src](../../../core/services/gate_execution.py#L56) |
| function | `_rapporter_fail_open` | `(nerve, hvad, exc)` | En SECURITY-gate der fejler ÅBENT må aldrig gøre det tavst. | [src](../../../core/services/gate_execution.py#L62) |
| function | `_spor_run_id` | `()` | Hvilken koersel fyrede gaten. Self-safe: et manglende spor maa aldrig | [src](../../../core/services/gate_execution.py#L95) |
| function | `_spor_session_id` | `()` | — | [src](../../../core/services/gate_execution.py#L102) |
| function | `execution_gate` | `(ctx)` | Én SECURITY-gate, dispatch på ctx['action']. Returnér ét graderet Verdict. | [src](../../../core/services/gate_execution.py#L108) |
| class | `ExecCheck` | `` | — | [src](../../../core/services/gate_execution.py#L229) |
| function | `_to_check` | `(v)` | — | [src](../../../core/services/gate_execution.py#L236) |
| function | `_decide` | `(nerve, ctx)` | Route gennem Den Intelligente Central (SECURITY). Defense-in-depth: hvis central- | [src](../../../core/services/gate_execution.py#L252) |
| function | `check_command` | `(command, session_id=…, *, blocked_only=…)` | — | [src](../../../core/services/gate_execution.py#L298) |
| function | `check_file` | `(path, session_id=…, *, kind=…, blocked_only=…, require_read_on_approval=…)` | — | [src](../../../core/services/gate_execution.py#L305) |
| function | `check_workspace_trust` | `(tool_name)` | — | [src](../../../core/services/gate_execution.py#L314) |
| function | `check_operator` | `(path, session_id=…, *, file_exists=…)` | — | [src](../../../core/services/gate_execution.py#L319) |
| function | `check_upload` | `(path, *, block_on_unavailable=…)` | Malware-scan en uploadet fil GENNEM Centralen (SECURITY). .allowed=False ⇔ infected/ | [src](../../../core/services/gate_execution.py#L326) |
| function | `_gate_repeat_key` | `(gate, subject)` | — | [src](../../../core/services/gate_execution.py#L360) |
| function | `gate_observation` | `(check, *, gate, subject, remedy=…, status=…)` | Byg et IN-LOOP tool-resultat ud af en gate-dom — brugbart nok til selvkorrektion. | [src](../../../core/services/gate_execution.py#L366) |
| function | `reset_gate_repeat_counts` | `()` | Nulstil gentagelses-tællere (tests + sessionsskift). | [src](../../../core/services/gate_execution.py#L443) |

## `core/services/gate_kernel.py`
_GateKernel — central orchestrator for alle gates (spec 2026-06-21)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Decision` | `` | — | [src](../../../core/services/gate_kernel.py#L24) |
| class | `GateClass` | `` | — | [src](../../../core/services/gate_kernel.py#L31) |
| class | `Verdict` | `` | — | [src](../../../core/services/gate_kernel.py#L40) |
| method | `Verdict.is_blocking` | `(self)` | — | [src](../../../core/services/gate_kernel.py#L59) |
| function | `worst` | `(verdicts)` | Aggregeret beslutning efter præcedens RED>YELLOW>GREEN>SKIP. | [src](../../../core/services/gate_kernel.py#L63) |
| class | `_Gate` | `` | — | [src](../../../core/services/gate_kernel.py#L71) |
| function | `_source_loc` | `(fn)` | Gatens egen registrerings-placering (fil + firstlineno) via inspect. Self-safe: | [src](../../../core/services/gate_kernel.py#L82) |
| class | `GateKernel` | `` | — | [src](../../../core/services/gate_kernel.py#L103) |
| method | `GateKernel.__init__` | `(self, *, flag_reader=…, emit=…)` | — | [src](../../../core/services/gate_kernel.py#L104) |
| method | `GateKernel.register` | `(self, name, phase, fn, *, klass=…, timeout_ms=…, flag_key=…)` | — | [src](../../../core/services/gate_kernel.py#L112) |
| method | `GateKernel.gates_for` | `(self, phase)` | — | [src](../../../core/services/gate_kernel.py#L120) |
| method | `GateKernel._fail_verdict` | `(self, g, reason)` | — | [src](../../../core/services/gate_kernel.py#L124) |
| method | `GateKernel._run_one` | `(self, g, ctx)` | — | [src](../../../core/services/gate_kernel.py#L130) |
| method | `GateKernel.run_phase` | `(self, phase, ctx)` | Kør alle gates i en fase isoleret; emit ÉT event; returnér verdicts. | [src](../../../core/services/gate_kernel.py#L173) |
| function | `_normalize` | `(g, raw)` | Tillad gates at returnere en færdig Verdict, et dict, eller None (=GREEN). | [src](../../../core/services/gate_kernel.py#L204) |
| function | `_default_flag_reader` | `(flag_key)` | Returnér True/False hvis flag'et er EKSPLICIT sat i shared_cache, ellers None | [src](../../../core/services/gate_kernel.py#L223) |
| function | `_default_emit` | `(kind, payload)` | — | [src](../../../core/services/gate_kernel.py#L238) |
| function | `kernel` | `()` | — | [src](../../../core/services/gate_kernel.py#L250) |

## `core/services/gate_loop.py`
_Loop-cluster gate — agentisk loop-kontrol, GRADERET._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `loop_gate` | `(ctx)` | ctx: {round, max_rounds, consecutive_empty, max_empty, consecutive_tool_only, | [src](../../../core/services/gate_loop.py#L25) |

## `core/services/gate_memory.py`
_Memory-cluster gate — promotion til identitets-filer, GRADERET._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_candidate_text` | `(candidate)` | — | [src](../../../core/services/gate_memory.py#L25) |
| function | `memory_promotion_gate` | `(ctx)` | ctx: {candidate, kind: 'user_md'|'memory_md'}. Returnér ét GRADERET Verdict. | [src](../../../core/services/gate_memory.py#L32) |

## `core/services/gate_mutation.py`
_Mutation-cluster gate 🔒 — én graderet SECURITY-gate + ÉN kanonisk kilde for de_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_hits` | `(target, blocklist)` | — | [src](../../../core/services/gate_mutation.py#L60) |
| function | `mutation_gate` | `(ctx)` | Én SECURITY-gate, dispatch på ctx['kind']: 'module' | 'prompt' | 'record'. | [src](../../../core/services/gate_mutation.py#L66) |
| class | `MutCheck` | `` | — | [src](../../../core/services/gate_mutation.py#L128) |
| function | `_decide` | `(nerve, ctx)` | Route gennem Den Intelligente Central (SECURITY, fail-CLOSED). Defense-in-depth: | [src](../../../core/services/gate_mutation.py#L133) |
| function | `check_module` | `(target)` | auto_improvement_proposer._is_safe_target — True ⇔ sikkert at foreslå. | [src](../../../core/services/gate_mutation.py#L147) |
| function | `check_prompt_target` | `(name)` | prompt_mutation_loop._check_target — allowed + besked (kald-stedet raiser). | [src](../../../core/services/gate_mutation.py#L152) |
| function | `check_record` | `(target_path)` | identity_mutation_log.record_mutation — allowed + blok-grund. | [src](../../../core/services/gate_mutation.py#L158) |

## `core/services/gate_override.py`
_Per-kald gate-override — Jarvis' eksplicitte, loggede tilsidesættelse af en gate._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `_Armed` | `` | Én armeret one-shot. Forbruges ved første kald der matcher nøglen. | [src](../../../core/services/gate_override.py#L69) |
| function | `_expire_locked` | `(now)` | Fjern udløbne armeringer. Kaldes KUN med ``_LOCK`` taget. Returnerer antal fjernet. | [src](../../../core/services/gate_override.py#L80) |
| function | `_note_key_miss` | `(tool_name, feeling, armed_keys)` | En armering findes for samme værktøj men en ANDEN feeling. | [src](../../../core/services/gate_override.py#L88) |
| function | `arm_override` | `(event_id, reason, *, nerve=…, ttl_seconds=…)` | Armér ÉN one-shot for den hændelse ``event_id`` peger på. | [src](../../../core/services/gate_override.py#L107) |
| function | `consume_override` | `(tool_name, feeling)` | Forbrug en armeret one-shot for (tool_name, feeling). | [src](../../../core/services/gate_override.py#L202) |
| function | `_notify_owner` | `(tool_name, feeling, reason, event_id)` | Fortæl Bjørn at en gate blev overstyret. Kører i en daemon-tråd — en HTTP-request | [src](../../../core/services/gate_override.py#L260) |
| function | `override_state` | `()` | Observabilitet: hvad er armeret lige nu, og hvad er udløbet? Read-only, kaster aldrig. | [src](../../../core/services/gate_override.py#L281) |
| function | `_reset_for_tests` | `()` | Ryd al armeret tilstand. Kun til tests — den rigtige reset er en genstart. | [src](../../../core/services/gate_override.py#L308) |

## `core/services/gate_pattern_learning.py`
_Gate-mønster-læring — vane-bryder oven på gate-substratet (2026-07-13)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ensure_hydrated` | `()` | Genindlæs den durable snapshot ÉN gang ved første brug (ikke ved import → tests offline-rene). | [src](../../../core/services/gate_pattern_learning.py#L40) |
| function | `_normalize_detected` | `(text)` | Normalisér den detekterede substring til en vane-FORM: lowercase, whitespace-kollaps, | [src](../../../core/services/gate_pattern_learning.py#L56) |
| function | `record_gate_pattern` | `(pattern, detected_text, *, session_id=…, now=…)` | Registrér én gate-fyring for (pattern, detected_text). Self-safe — kaster ALDRIG. | [src](../../../core/services/gate_pattern_learning.py#L67) |
| function | `repeated_patterns` | `(threshold=…, now=…)` | Overflade vane-kandidaterne: mønstre med count ≥ threshold indenfor alders-vinduet. | [src](../../../core/services/gate_pattern_learning.py#L121) |
| function | `_evict_oldest_locked` | `()` | Drop den ældste (mindst nyligt sete) nøgle. Kaldes under _LOCK. | [src](../../../core/services/gate_pattern_learning.py#L140) |
| function | `_emit_repeat_nudge` | `(pattern, sample, count, *, n_sessions)` | Nudge-substratet: fortæl Centralen at et gate-mønster er blevet en VANE. Self-safe. | [src](../../../core/services/gate_pattern_learning.py#L149) |
| function | `_persist_best_effort` | `(force=…)` | Bedste-indsats durabel snapshot til runtime_state (overlever genstart). Fire-and-forget, | [src](../../../core/services/gate_pattern_learning.py#L167) |
| function | `hydrate` | `()` | Genindlæs durabel snapshot fra runtime_state ind i in-memory-store. Kaldes eksplicit | [src](../../../core/services/gate_pattern_learning.py#L195) |
| function | `_reset` | `()` | Test-hook: ryd in-memory-store + durabel snapshot + hydrate-flag (ren slate, så | [src](../../../core/services/gate_pattern_learning.py#L227) |

