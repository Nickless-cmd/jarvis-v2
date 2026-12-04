# `core.services.20` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/services/narrative_summary_daemon.py`
_Narrative summary daemon — Phase 2.5 of causal graph._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_fetch_recent_anchor` | `()` | — | [src](../../../core/services/narrative_summary_daemon.py#L54) |
| function | `_already_summarised` | `(anchor_event_id)` | True if we have a recent narrative.summary for this anchor. | [src](../../../core/services/narrative_summary_daemon.py#L78) |
| function | `_build_chain` | `(anchor_id)` | — | [src](../../../core/services/narrative_summary_daemon.py#L92) |
| function | `_build_prompt` | `(anchor, chain)` | Return (system_prompt, user_message) for the LLM call. | [src](../../../core/services/narrative_summary_daemon.py#L103) |
| function | `_persist_summary` | `(*, anchor_id, anchor_kind, summary, model)` | Insert narrative.summary event with caused_by = anchor_id. | [src](../../../core/services/narrative_summary_daemon.py#L129) |
| function | `run_summary_cycle` | `()` | One cycle: find anchor, build chain, call LLM, persist event. | [src](../../../core/services/narrative_summary_daemon.py#L149) |
| function | `tick_narrative_summary_daemon` | `()` | Daemon-manager entry: run one cycle if cadence elapsed. | [src](../../../core/services/narrative_summary_daemon.py#L227) |
| function | `build_narrative_summary_surface` | `()` | Mission Control surface for the latest narrative summary. | [src](../../../core/services/narrative_summary_daemon.py#L246) |

## `core/services/negotiation_engine.py`
_Negotiation Engine — internal trade offers between subsystems._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `propose_trade` | `(*, proposer, counterparty, requested_decision, confidence, rationale, evidence=…)` | Propose an internal trade between subsystems. | [src](../../../core/services/negotiation_engine.py#L22) |
| function | `build_negotiation_surface` | `()` | — | [src](../../../core/services/negotiation_engine.py#L57) |

## `core/services/negotiation_pipeline.py`
_Negotiation Pipeline — interne trade-offs mellem sub-persporaer._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/negotiation_pipeline.py#L41) |
| class | `TradeOffer` | `` | — | [src](../../../core/services/negotiation_pipeline.py#L46) |
| method | `TradeOffer.as_dict` | `(self)` | — | [src](../../../core/services/negotiation_pipeline.py#L58) |
| function | `_ensure_table` | `()` | — | [src](../../../core/services/negotiation_pipeline.py#L64) |
| function | `_count_topics` | `(signals)` | — | [src](../../../core/services/negotiation_pipeline.py#L90) |
| function | `propose_trade` | `(*, run_id=…, trace_id=…, action=…, intent_confidence=…, signals=…)` | Generate a TradeOffer from signal-mix. Returns None if no signals. | [src](../../../core/services/negotiation_pipeline.py#L101) |
| function | `resolve_trade_offer` | `(*, offer, intent_confidence)` | Decide whether to accept the offer based on intent_confidence. | [src](../../../core/services/negotiation_pipeline.py#L149) |
| function | `record_trade_outcome` | `(*, offer, resolution, run_status=…, decision_reason=…)` | — | [src](../../../core/services/negotiation_pipeline.py#L172) |
| function | `list_recent_trade_outcomes` | `(*, limit=…)` | — | [src](../../../core/services/negotiation_pipeline.py#L222) |
| function | `build_negotiation_surface` | `()` | — | [src](../../../core/services/negotiation_pipeline.py#L233) |

## `core/services/nerve_registry.py`
_Selv-registrerende nerve-arkitektur — Fase B + Fase C (spec 2026-07-13)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ContractVariant` | `` | TRE kontrakt-typer — én pr. komponent-slags (spec §"TRE kontrakt-typer"). | [src](../../../core/services/nerve_registry.py#L52) |
| class | `IdentityTier` | `` | Rolle-baseret strenghed (spec §"Rolle-baseret strenghed" + Fase C §1). | [src](../../../core/services/nerve_registry.py#L62) |
| class | `Capability` | `` | HVAD et modul MÅ — håndhæves (spec invariant #6 + Fase C §3). | [src](../../../core/services/nerve_registry.py#L70) |
| class | `Mode` | `` | — | [src](../../../core/services/nerve_registry.py#L78) |
| class | `PluginStatus` | `` | Governed plugin-livscyklus (Fase C). Default: PENDING — intet auto-on. | [src](../../../core/services/nerve_registry.py#L84) |
| class | `NerveManifest` | `` | Et modul der DEKLARERER sig selv mod kontrakten. | [src](../../../core/services/nerve_registry.py#L102) |
| method | `NerveManifest.to_dict` | `(self)` | — | [src](../../../core/services/nerve_registry.py#L139) |
| method | `NerveManifest.from_dict` | `(cls, d)` | Rekonstruér fra durabel form. Self-safe — ukendte felter ignoreres. | [src](../../../core/services/nerve_registry.py#L143) |
| function | `validate_manifest` | `(manifest)` | Validér et manifest mod den ubrydelige kontrakt. Returnerer en LISTE af præcise | [src](../../../core/services/nerve_registry.py#L161) |
| function | `is_compliant` | `(manifest)` | True hvis manifestet består HELE kontrakten (ingen fejl). | [src](../../../core/services/nerve_registry.py#L238) |
| function | `_load_kv` | `(key)` | Læs en durabel KV-dict. Self-safe → {} ved enhver fejl/offline. | [src](../../../core/services/nerve_registry.py#L246) |
| function | `_save_kv` | `(key, value)` | Skriv en durabel KV-dict. Self-safe → False ved fejl (aldrig raise). | [src](../../../core/services/nerve_registry.py#L256) |
| function | `register` | `(manifest, *, now=…)` | Registrér en komponent i det durable registry — men KUN hvis den består HELE | [src](../../../core/services/nerve_registry.py#L266) |
| function | `unregister` | `(name)` | Fjern en komponent fra registry. Self-safe. | [src](../../../core/services/nerve_registry.py#L291) |
| function | `get_manifest` | `(name)` | Hent ét registreret manifest. Self-safe → None. | [src](../../../core/services/nerve_registry.py#L304) |
| function | `is_registered` | `(name)` | — | [src](../../../core/services/nerve_registry.py#L313) |
| function | `all_manifests` | `()` | Alle registrerede manifester. Self-safe → []. | [src](../../../core/services/nerve_registry.py#L320) |
| function | `registered_names` | `()` | Navne på alt der er registreret (til connectivity-audittens compliant-markering). | [src](../../../core/services/nerve_registry.py#L332) |
| function | `compliant_names` | `()` | Navne på registrerede komponenter der STADIG består kontrakten (selv-audit-basis). | [src](../../../core/services/nerve_registry.py#L340) |
| function | `to_manifest` | `(descriptor, *, name=…, cluster=…, kind=…, contract_variant=…, klass=…, identity_tier=…, capabilities=…, mode=…, description=…, module_path=…, entrypoint=…, interface=…, kill_switch_key=…, identity_signature=…)` | Adapter: bring en EKSISTERENDE nerve/gate/daemon under kontrakten uden at rewrite | [src](../../../core/services/nerve_registry.py#L357) |
| function | `_identity_secret` | `(tier)` | Læs den per-identitet signing-hemmelighed fra runtime.json (aldrig committet). | [src](../../../core/services/nerve_registry.py#L427) |
| function | `_canonical_identity_payload` | `(manifest)` | Kanonisk, stabil streng der SIGNERES — binder identiteten til modulets kerne-form. | [src](../../../core/services/nerve_registry.py#L442) |
| function | `sign_manifest` | `(manifest, *, tier=…)` | Producér en identitets-signatur for et manifest (lokal tooling — kræver hemmeligheden | [src](../../../core/services/nerve_registry.py#L453) |
| function | `verify_identity` | `(manifest)` | Verificér manifestets identitets-signatur mod den lokale runtime.json-hemmelighed. | [src](../../../core/services/nerve_registry.py#L467) |
| class | `GovernedPluginLoader` | `` | Den HØJEST-privilegerede dør. Et plugin aktiveres ALDRIG uden: | [src](../../../core/services/nerve_registry.py#L496) |
| method | `GovernedPluginLoader.__init__` | `(self, *, approval_key=…)` | — | [src](../../../core/services/nerve_registry.py#L507) |
| method | `GovernedPluginLoader._load` | `(self)` | — | [src](../../../core/services/nerve_registry.py#L511) |
| method | `GovernedPluginLoader._save` | `(self, data)` | — | [src](../../../core/services/nerve_registry.py#L514) |
| method | `GovernedPluginLoader._record` | `(self, name)` | — | [src](../../../core/services/nerve_registry.py#L517) |
| method | `GovernedPluginLoader._write_record` | `(self, name, rec)` | — | [src](../../../core/services/nerve_registry.py#L521) |
| method | `GovernedPluginLoader.submit` | `(self, manifest, *, now=…)` | Indlever et plugin til governed load. Verificerer identitet + kontrakt og lander | [src](../../../core/services/nerve_registry.py#L528) |
| method | `GovernedPluginLoader.approve` | `(self, name, *, approver_tier, now=…)` | Eksplicit owner/claude sign-off. KUN owner/claude kan godkende (approver_tier). | [src](../../../core/services/nerve_registry.py#L570) |
| method | `GovernedPluginLoader.reject` | `(self, name, *, reason=…)` | Eksplicit afvisning (owner-veto). Self-safe. | [src](../../../core/services/nerve_registry.py#L596) |
| method | `GovernedPluginLoader.activate` | `(self, name, *, loader_fn=…, now=…)` | Aktivér et GODKENDT plugin. Umuligt uden forudgående ``approve`` (spec-invariant: | [src](../../../core/services/nerve_registry.py#L611) |
| method | `GovernedPluginLoader.status` | `(self, name)` | — | [src](../../../core/services/nerve_registry.py#L669) |
| method | `GovernedPluginLoader.pending` | `(self)` | — | [src](../../../core/services/nerve_registry.py#L673) |
| method | `GovernedPluginLoader.is_active` | `(self, name)` | — | [src](../../../core/services/nerve_registry.py#L680) |
| method | `GovernedPluginLoader._audit` | `(self, event, name, tier, *, approver=…, errors=…)` | Bedste-indsats audit til Centralen. Self-safe — audit må aldrig vælte loaderen. | [src](../../../core/services/nerve_registry.py#L684) |
| function | `loader` | `()` | — | [src](../../../core/services/nerve_registry.py#L704) |
| function | `seed_known_nerves` | `(*, now=…)` | Registrér de par EKSISTERENDE nerver ovenfor mod kontrakten — proof-of-adapter. | [src](../../../core/services/nerve_registry.py#L755) |

## `core/services/network_health.py`
_core/services/network_health.py_

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `measure_api_latency` | `(url=…, timeout=…)` | (ok, latency_ms) for den lokale API. TCP+HTTP round-trip mod /health. Self-safe. | [src](../../../core/services/network_health.py#L63) |
| function | `_latest` | `(cluster, nerve)` | Seneste tidsserie-værdi for en nerve (samme proces). None hvis tom. | [src](../../../core/services/network_health.py#L79) |
| function | `_hosts_down` | `()` | Hosts hvis seneste reachability-sample er 'nede' (infra_sense skriver -1.0 ved nede). | [src](../../../core/services/network_health.py#L88) |
| function | `run_network_health_tick` | `(*, trigger=…, last_visible_at=…)` | Cadence-producer: fuse netværks-telemetri → ét signal. Bulletproof — kaster ALDRIG. | [src](../../../core/services/network_health.py#L126) |
| function | `_reset_for_tests` | `()` | Testhjælper — nulstil debounce-state. Ikke til produktionsbrug. | [src](../../../core/services/network_health.py#L202) |
| function | `register_network_health_producer` | `()` | Registrér netværks-helbred som cadence-producer (~hvert 2 min). Read-only, self-safe. | [src](../../../core/services/network_health.py#L210) |

## `core/services/nexus_attention.py`
_Broen mellem en indgående Nexus-besked og Jarvis' opmærksomhed._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `importance_for` | `(priority)` | Indbakkens `importance` for en Nexus-prioritet — den gamle kontrakt. | [src](../../../core/services/nexus_attention.py#L110) |
| function | `er_opmaerksomhedskraevende` | `(record)` | Fortjener denne besked at vække et run når intet kører? | [src](../../../core/services/nexus_attention.py#L129) |
| function | `beskrivelse_for` | `(record, *, maks=…)` | Én linje der bærer afsender, type, prioritet og samtalerelation. | [src](../../../core/services/nexus_attention.py#L153) |
| function | `maa_vaekke` | `(kilde_id)` | Skal en nexus-inbox-post med dette `kilde_id` kunne vække? | [src](../../../core/services/nexus_attention.py#L187) |
| function | `noter_laest` | `(kilde_id)` | Skriv læsekvittering for en nexus-besked — uden om mandat-laget. | [src](../../../core/services/nexus_attention.py#L210) |
| function | `noter_behandlet` | `(kilde_id, *, bevis=…)` | Sæt den TERMINALE behandlings-tilstand for en nexus-besked. | [src](../../../core/services/nexus_attention.py#L278) |
| function | `_saet_behandlet` | `(record, bevis)` | Sæt de tre felter der udgør den terminale tilstand. Mutér, gem ikke. | [src](../../../core/services/nexus_attention.py#L321) |
| function | `_publicer_behandlet` | `(kid, bevis)` | Udgiv kvitteringen. En fejlet udgivelse må ikke vælte bogføringen. | [src](../../../core/services/nexus_attention.py#L331) |
| function | `_forpligtelsesfrie_kandidater` | `(data)` | De poster der er min, venter, og hvis type ikke åbner noget. | [src](../../../core/services/nexus_attention.py#L347) |
| function | `_haandterede_kandidater` | `(data, haandterede)` | Poster et run har BEVIST at have behandlet: mine, `pending`, bevis ikke tomt. | [src](../../../core/services/nexus_attention.py#L368) |
| function | `afslut_forpligtelsesfrie` | `(*, torr_koersel=…, haandterede=…)` | Luk de nexus-poster der per definition ikke kræver handling. | [src](../../../core/services/nexus_attention.py#L385) |

## `core/services/nexus_central_gateway.py`
_Small, fail-closed Nexus gateway to existing Central projections._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Area` | `` | — | [src](../../../core/services/nexus_central_gateway.py#L27) |
| function | `_call` | `(module, function, *, kwargs=…, wrap=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L32) |
| function | `_mcp_json` | `(function)` | — | [src](../../../core/services/nexus_central_gateway.py#L38) |
| class | `UnsafeProjection` | `` | — | [src](../../../core/services/nexus_central_gateway.py#L181) |
| function | `_safe_key` | `(key)` | — | [src](../../../core/services/nexus_central_gateway.py#L185) |
| function | `_reduce` | `(value, *, depth=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L194) |
| function | `_audit_denial` | `(code, area=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L218) |
| function | `_denied` | `(code, error, *, area=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L228) |
| function | `_require` | `(mandate, capability)` | — | [src](../../../core/services/nexus_central_gateway.py#L233) |
| function | `discover` | `(mandate)` | — | [src](../../../core/services/nexus_central_gateway.py#L240) |
| function | `read` | `(mandate, area)` | — | [src](../../../core/services/nexus_central_gateway.py#L249) |
| function | `message` | `(mandate, *, contribution_kind, summary, idempotency_key, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, correlation_id=…)` | — | [src](../../../core/services/nexus_central_gateway.py#L273) |

## `core/services/nexus_collaboration.py`
_Nexus — the first bounded collaboration interface for an external principal._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_principal` | `(principal_id)` | The effective Nexus mandate for ANY principal — internal first, then external. | [src](../../../core/services/nexus_collaboration.py#L326) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L380) |
| function | `payload_hash` | `(payload)` | Stable hash of a proposal payload — the thing an approval binds to. | [src](../../../core/services/nexus_collaboration.py#L384) |
| function | `_indhold` | `(forslag)` | The canonical content an approval binds to. | [src](../../../core/services/nexus_collaboration.py#L394) |
| function | `_laas` | `()` | Serialise read-modify-write on the proposal store. | [src](../../../core/services/nexus_collaboration.py#L421) |
| function | `resolve_external` | `(principal_id)` | The effective mandate for an external principal — or ``None``. | [src](../../../core/services/nexus_collaboration.py#L455) |
| function | `may_address` | `(mandate, recipient_principal)` | May this principal address ``recipient_principal`` under its communication mandate? | [src](../../../core/services/nexus_collaboration.py#L535) |
| function | `may` | `(mandate, capability)` | Does this external mandate hold that capability? | [src](../../../core/services/nexus_collaboration.py#L583) |
| function | `er_verificeret_ejer` | `(role, principal_id)` | Owner = the role «owner» in a verified token AND a real identity. | [src](../../../core/services/nexus_collaboration.py#L603) |
| function | `_revocation_sti` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L614) |
| function | `_revocations` | `()` | Identities revoked at runtime — or ``None`` when the state is UNKNOWN. | [src](../../../core/services/nexus_collaboration.py#L620) |
| function | `_revocation_laas` | `()` | Serialise read-modify-write on the revocation list. | [src](../../../core/services/nexus_collaboration.py#L667) |
| function | `_skriv_tilbagekaldelser` | `(revoked, *, reason=…)` | Atomic write: a crash mid-write must not leave a half-written list. | [src](../../../core/services/nexus_collaboration.py#L685) |
| function | `revoke_principal` | `(principal_id, *, reason=…)` | Revoke an external identity's access — effective on the next request. | [src](../../../core/services/nexus_collaboration.py#L702) |
| function | `restore_principal` | `(principal_id)` | Lift a runtime revocation. The register entry still governs the mandate. | [src](../../../core/services/nexus_collaboration.py#L724) |
| function | `er_ekstern_principal` | `(principal_id)` | Is this identity judged by the EXTERNAL contract? | [src](../../../core/services/nexus_collaboration.py#L741) |
| function | `_er_beviselig_ejer` | `(uid)` | Is this uid the house's owner — provable without the revocation list? | [src](../../../core/services/nexus_collaboration.py#L764) |
| function | `eksterne_kapabiliteter` | `(principal_id)` | The capabilities an external identity holds RIGHT NOW — possibly none. | [src](../../../core/services/nexus_collaboration.py#L781) |
| function | `_lager` | `()` | The proposal store — a JSON file under the runtime home. | [src](../../../core/services/nexus_collaboration.py#L809) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_collaboration.py#L821) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_collaboration.py#L835) |
| function | `submit_proposal` | `(mandate, *, title, prompt, rationale=…, kind=…, priority=…, room_id=…)` | An external principal files a proposal. It has NO operational effect. | [src](../../../core/services/nexus_collaboration.py#L844) |
| function | `_auto_intake` | `(proposal_id, *, priority=…)` | Register a verified proposal as a side task. NEVER authorizes, activates or wakes. | [src](../../../core/services/nexus_collaboration.py#L922) |
| function | `edit_proposal` | `(mandate, proposal_id, *, title=…, prompt=…)` | Edit an own proposal. An approved proposal is invalidated by an edit. | [src](../../../core/services/nexus_collaboration.py#L985) |
| function | `approve_proposal` | `(proposal_id, *, approver, expected_hash=…)` | Owner approval of ONE exact version. | [src](../../../core/services/nexus_collaboration.py#L1031) |
| function | `hand_over` | `(proposal_id, *, actor)` | Turn an approved proposal into a real side task — the house's own register. | [src](../../../core/services/nexus_collaboration.py#L1080) |
| function | `read_proposal` | `(mandate, proposal_id, *, ejer=…)` | Read one proposal — OWN only, unless the verified principal is the owner. | [src](../../../core/services/nexus_collaboration.py#L1188) |
| function | `list_proposals` | `(mandate, *, limit=…, ejer=…)` | List proposals — the principal's own, or all of them for the owner. | [src](../../../core/services/nexus_collaboration.py#L1222) |
| function | `task_status` | `(mandate, proposal_id, *, ejer=…)` | Status, result and evidence for the task an OWN proposal became. | [src](../../../core/services/nexus_collaboration.py#L1239) |
| function | `_publish` | `(kind, forslag)` | Publish the step to the event bus — attribution comes from the actor context. | [src](../../../core/services/nexus_collaboration.py#L1356) |

## `core/services/nexus_inbox.py`
_Nexus inbox: an external principal (ChatGPT) posts a message into Jarvis' existing inbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `InboxError` | `` | A refusal with a stable ``code``. Never carries the message body. | [src](../../../core/services/nexus_inbox.py#L85) |
| method | `InboxError.__init__` | `(self, code, message)` | — | [src](../../../core/services/nexus_inbox.py#L88) |
| method | `InboxError.as_dict` | `(self)` | — | [src](../../../core/services/nexus_inbox.py#L92) |
| function | `_root` | `()` | Body-filerne. ``JARVIS_NEXUS_DIR`` flytter hele nexus-roden — samme grund | [src](../../../core/services/nexus_inbox.py#L96) |
| function | `_load` | `()` | — | [src](../../../core/services/nexus_inbox.py#L105) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_inbox.py#L110) |
| function | `is_principal_id` | `(uid)` | True only for a Nexus principal form: ``jarvis`` or ``external:<name>``. | [src](../../../core/services/nexus_inbox.py#L114) |
| function | `_require` | `(mandate, capability)` | — | [src](../../../core/services/nexus_inbox.py#L138) |
| function | `_clean` | `(name, value, limit, *, required=…)` | — | [src](../../../core/services/nexus_inbox.py#L150) |
| function | `_validate` | `(*, message_type, summary, body, priority, thread_id, reply_to, task_id, run_id, assignment_id, evidence_refs, idempotency_key, correlation_id, allow_system_type=…)` | — | [src](../../../core/services/nexus_inbox.py#L164) |
| function | `_content_hash` | `(fields)` | — | [src](../../../core/services/nexus_inbox.py#L188) |
| function | `_description` | `(principal, fields)` | — | [src](../../../core/services/nexus_inbox.py#L193) |
| function | `_register_in_inbox` | `(record, fields)` | — | [src](../../../core/services/nexus_inbox.py#L200) |
| function | `_write_body` | `(message_id, principal, fields, *, recipient=…, room_id=…, automatic=…)` | Create the private body file (0600 from the first byte). Idempotent: a retry after a crash replaces an old copy. | [src](../../../core/services/nexus_inbox.py#L221) |
| function | `_publish` | `(kind, payload)` | — | [src](../../../core/services/nexus_inbox.py#L256) |
| function | `post_to_jarvis` | `(mandate, *, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, now=…)` | Post one message from the authenticated external principal into Jarvis' inbox. | [src](../../../core/services/nexus_inbox.py#L265) |
| function | `_default_delivery_status` | `(record)` | — | [src](../../../core/services/nexus_inbox.py#L380) |
| function | `post_to_principal` | `(*, recipient, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, now=…)` | Post one message FROM Jarvis INTO an external principal's inbox. | [src](../../../core/services/nexus_inbox.py#L388) |
| function | `status` | `(mandate, message_id)` | What became of one of the caller's OWN messages. A foreign id answers exactly like an unknown one. | [src](../../../core/services/nexus_inbox.py#L487) |
| function | `list_for` | `(principal, *, message_type=…)` | Return inbox index rows sent by ``principal``, optionally filtered by ``message_type``. | [src](../../../core/services/nexus_inbox.py#L507) |

## `core/services/nexus_inbox_routine.py`
_Owner-only Nexus inbox routine with idle wakeup (side-7b1253fb8d)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_config` | `()` | Configuration; unreadable/odd values fall back to the defaults. | [src](../../../core/services/nexus_inbox_routine.py#L60) |
| function | `_state` | `()` | — | [src](../../../core/services/nexus_inbox_routine.py#L85) |
| function | `_save_state` | `(state)` | — | [src](../../../core/services/nexus_inbox_routine.py#L96) |
| function | `_dag` | `(nu)` | — | [src](../../../core/services/nexus_inbox_routine.py#L102) |
| function | `_trace` | `(kind, payload)` | Full traceability in Mission Control (eventbus family `nexus`). Self-safe. | [src](../../../core/services/nexus_inbox_routine.py#L106) |
| function | `_ejer_bruger` | `()` | The owner's inbox user. Empty = unknown ownership (fails closed). | [src](../../../core/services/nexus_inbox_routine.py#L119) |
| function | `_ejer_session` | `()` | An EXISTING session positively proven to be the owner's app session. | [src](../../../core/services/nexus_inbox_routine.py#L130) |
| function | `_inaktiv_i` | `(minutter)` | Has the owner been silent for at least `minutter`? Unknown -> False. | [src](../../../core/services/nexus_inbox_routine.py#L152) |
| function | `registrer_ventende` | `(bruger_id, *, alle)` | Waiting nexus messages. Pure reads — activates nothing. | [src](../../../core/services/nexus_inbox_routine.py#L167) |
| function | `_direktiv` | `(poster)` | ONE combined directive. Descriptions only (already labelled DATA). | [src](../../../core/services/nexus_inbox_routine.py#L206) |
| function | `_afregn_faktory` | `(bruger_id, poster, kilde)` | — | [src](../../../core/services/nexus_inbox_routine.py#L228) |
| function | `behandl_ventende` | `(*, bruger_id, kilde=…, alle=…, start=…)` | Process waiting nexus messages in ONE run — or leave them queued. | [src](../../../core/services/nexus_inbox_routine.py#L267) |
| function | `_behandl` | `(*, bruger_id, kilde, alle, start)` | — | [src](../../../core/services/nexus_inbox_routine.py#L282) |
| function | `_aktuel_slot` | `(nu)` | The most recent slot that has passed today ("YYYY-MM-DD@HH:MM"), or "". | [src](../../../core/services/nexus_inbox_routine.py#L373) |
| function | `periodisk_kontrol` | `(*, nu=…, bruger_id=…, start=…)` | Four-a-day fallback. Registers waiting messages (no model), then — only if | [src](../../../core/services/nexus_inbox_routine.py#L382) |

## `core/services/nexus_jit.py`
_Kortlivede JIT-tokens til Jarvis' EGEN vej ind i Nexus — serverside._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `mint` | `(principal_id=…, *, ttl_seconds=…)` | Mint et kortlivet Nexus-JIT-token for en INTERN principal. | [src](../../../core/services/nexus_jit.py#L46) |
| function | `is_jit_claims` | `(claims)` | Baerer de verificerede claims JIT-markoeret? | [src](../../../core/services/nexus_jit.py#L87) |

## `core/services/nexus_observability.py`
_Read-only Nexus observability projection across existing durable stores._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SourceResult` | `` | Outcome of reading one existing authoritative store without side effects. | [src](../../../core/services/nexus_observability.py#L54) |
| method | `SourceResult.ok` | `(self)` | — | [src](../../../core/services/nexus_observability.py#L62) |
| function | `_iso_utc` | `(ts=…)` | — | [src](../../../core/services/nexus_observability.py#L69) |
| function | `_parse_iso_ts` | `(value)` | — | [src](../../../core/services/nexus_observability.py#L74) |
| function | `_callback_host` | `(url)` | Hostname only; never exposes callback path, query or credentials. | [src](../../../core/services/nexus_observability.py#L86) |
| function | `_sanitize_text` | `(value, *, limit=…)` | Strip secrets, bearer tokens and URL paths from any diagnostic string. | [src](../../../core/services/nexus_observability.py#L94) |
| function | `_safe_float` | `(value)` | — | [src](../../../core/services/nexus_observability.py#L107) |
| function | `_lag` | `(later, earlier)` | — | [src](../../../core/services/nexus_observability.py#L116) |
| function | `_latency_stats` | `(values)` | — | [src](../../../core/services/nexus_observability.py#L120) |
| function | `_stage` | `(reached, basis, at, source, meaning, **extra)` | — | [src](../../../core/services/nexus_observability.py#L129) |
| function | `_read_json_file` | `(path, *, expected_type, absent_default=…)` | Read one JSON file strictly read-only. Never creates dirs, locks or chmods. | [src](../../../core/services/nexus_observability.py#L136) |
| function | `_read_revocations` | `()` | — | [src](../../../core/services/nexus_observability.py#L157) |
| function | `_read_lifecycle` | `()` | — | [src](../../../core/services/nexus_observability.py#L178) |
| function | `_open_ro_sqlite` | `(path)` | — | [src](../../../core/services/nexus_observability.py#L188) |
| function | `_read_eventbus` | `(db_path, *, limit=…)` | — | [src](../../../core/services/nexus_observability.py#L195) |
| function | `_read_inbox_items` | `(db_path, *, limit=…)` | — | [src](../../../core/services/nexus_observability.py#L239) |
| function | `_read_reviews` | `(db_path, *, limit=…)` | Rows of ``nexus_review_store`` (table nexus_reviews), strictly read-only. | [src](../../../core/services/nexus_observability.py#L277) |
| function | `_load_all_sources` | `(*, db_path=…)` | — | [src](../../../core/services/nexus_observability.py#L309) |
| function | `_row_correlation_id` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L330) |
| function | `_row_log` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L339) |
| function | `_row_http_statuses` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L344) |
| function | `_row_has_2xx` | `(row)` | — | [src](../../../core/services/nexus_observability.py#L352) |
| function | `_sanitize_outbox_row` | `(row)` | Projection of one outbox row. Never includes body text, signing keys or callback URLs. | [src](../../../core/services/nexus_observability.py#L362) |
| function | `_sanitize_inbox_msg` | `(msg, inbox_items)` | — | [src](../../../core/services/nexus_observability.py#L382) |
| function | `_build_correlation_trace` | `(correlation_id, sources, *, now)` | — | [src](../../../core/services/nexus_observability.py#L400) |
| function | `trace_correlation` | `(correlation_id, *, now=…, db_path=…)` | Trace one correlation_id across all 7 explicit stages, strictly read-only. | [src](../../../core/services/nexus_observability.py#L571) |
| function | `_effective_mandate_state` | `(principal_id, sources)` | — | [src](../../../core/services/nexus_observability.py#L583) |
| function | `_build_subscriptions_view` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L595) |
| function | `_collect_all_principals` | `(sources, principal_filter)` | — | [src](../../../core/services/nexus_observability.py#L640) |
| function | `_is_nexus_denial` | `(ev, known_principals)` | — | [src](../../../core/services/nexus_observability.py#L653) |
| function | `_build_mandate_denials` | `(sources, known_principals, *, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L672) |
| function | `_build_events_and_errors` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L690) |
| function | `_build_correlations_summary` | `(sources, *, now, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L829) |
| function | `_build_participants_and_activity` | `(sources, principal_ids, *, now, known_principals)` | — | [src](../../../core/services/nexus_observability.py#L886) |
| function | `_review_bucket` | `(rows)` | — | [src](../../../core/services/nexus_observability.py#L1015) |
| function | `_build_reviews_view` | `(sources, *, principal_filter, limit)` | — | [src](../../../core/services/nexus_observability.py#L1033) |
| function | `_build_quota_view` | `(*, include)` | Plan quota per external AI backend, reusing ``dispatch_quota.quota_advisory``. | [src](../../../core/services/nexus_observability.py#L1049) |
| function | `snapshot` | `(*, correlation_id=…, principal_id=…, limit=…, now=…, db_path=…, include_quota=…)` | Build the complete read-only Nexus observability projection from existing stores. | [src](../../../core/services/nexus_observability.py#L1097) |

## `core/services/nexus_operation_contract.py`
_The Nexus operation contract — one type, no registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `Operation` | `` | One explicitly allowlisted operation behind the Nexus gateway. | [src](../../../core/services/nexus_operation_contract.py#L20) |
| method | `Operation.public` | `(self)` | The contract as an external principal may see it — never the handler. | [src](../../../core/services/nexus_operation_contract.py#L41) |

## `core/services/nexus_operations.py`
_The authoritative Nexus operation registry._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_central_operations` | `()` | One operation per named Central area, built from the gateway's own catalog. | [src](../../../core/services/nexus_operations.py#L52) |
| function | `_implemented_operations` | `()` | Operations whose authoritative service already exists today. | [src](../../../core/services/nexus_operations.py#L82) |
| function | `_declared` | `(operation_id, domain, summary, capability, *, mutation=…, approval=…, boundary, service, evidence, params=…)` | A registered-but-not-yet-built operation. The functional scope stays visible. | [src](../../../core/services/nexus_operations.py#L157) |
| function | `_declared_operations` | `()` | The rest of the agreed functional scope, declared with contracts. | [src](../../../core/services/nexus_operations.py#L171) |
| function | `_repo_operations` | `()` | The repository/git/runtime operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L209) |
| function | `_inbox_operations` | `()` | The inbox/thread/task operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L226) |
| function | `_artifact_operations` | `()` | The agent-pool and artifact reads, built by their own module. | [src](../../../core/services/nexus_operations.py#L238) |
| function | `_test_operations` | `()` | The §13 test-execution operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L250) |
| function | `_read_operations` | `()` | The detail read operations (evidence, workforce, decisions, outbox). | [src](../../../core/services/nexus_operations.py#L262) |
| function | `_workspace_operations` | `()` | The §14 isolated-workspace operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L274) |
| function | `_context_operations` | `()` | The collaboration-context and workforce reads, built by their own module. | [src](../../../core/services/nexus_operations.py#L287) |
| function | `_evidence_review_operations` | `()` | The evidence, review and proposal operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L300) |
| function | `_review_operations` | `()` | The external review operations, built by their own module. | [src](../../../core/services/nexus_operations.py#L312) |
| function | `_task_shared_operations` | `()` | The shared-queue read and the task comment, built by their own module. | [src](../../../core/services/nexus_operations.py#L326) |
| function | `_peer_operations` | `()` | Direct principal-to-principal messaging and shared rooms (Phase 1). | [src](../../../core/services/nexus_operations.py#L340) |
| function | `_agent_pool_operations` | `()` | External Agent Pool fase 1, built by its own module. | [src](../../../core/services/nexus_operations.py#L350) |
| function | `_build` | `()` | — | [src](../../../core/services/nexus_operations.py#L362) |
| function | `_audit` | `(code, operation_id=…)` | — | [src](../../../core/services/nexus_operations.py#L382) |
| function | `_denied` | `(code, error, *, operation_id=…)` | — | [src](../../../core/services/nexus_operations.py#L392) |
| function | `_capabilities_for` | `(mandate)` | — | [src](../../../core/services/nexus_operations.py#L397) |
| function | `_holds` | `(capabilities, capability)` | Does the principal hold this capability? | [src](../../../core/services/nexus_operations.py#L403) |
| function | `_visible` | `(operation_id, capabilities)` | An operation is visible only if the principal holds its capability. | [src](../../../core/services/nexus_operations.py#L415) |
| function | `domains` | `(capabilities)` | Domain overview — counts of what THIS principal can actually reach. | [src](../../../core/services/nexus_operations.py#L424) |
| function | `search` | `(query, capabilities)` | Free-text match on id, summary and domain — filtered by capability. | [src](../../../core/services/nexus_operations.py#L439) |
| function | `describe` | `(operation_id, capabilities)` | The full contract for one operation the principal may reach. | [src](../../../core/services/nexus_operations.py#L454) |
| function | `catalogue` | `(capabilities)` | Every operation this principal may reach, contract included. | [src](../../../core/services/nexus_operations.py#L463) |
| function | `_execute` | `(op, mandate, params)` | — | [src](../../../core/services/nexus_operations.py#L472) |
| function | `read` | `(mandate, role, principal_uid, operation_id, params=…)` | Authorised read through the closed operation table. | [src](../../../core/services/nexus_operations.py#L497) |
| function | `act` | `(mandate, role, principal_uid, operation_id, params=…)` | Authorised mutation through the closed operation table. | [src](../../../core/services/nexus_operations.py#L518) |
| function | `self_view` | `(mandate)` | Principal, mandate, capabilities and what the gateway can reach for them. | [src](../../../core/services/nexus_operations.py#L542) |

## `core/services/nexus_ops_agent_pool.py`
_External Agent Pool fase 1 as Nexus operations — a door, not a second engine._

_(no top-level classes or functions)_

## `core/services/nexus_ops_artifacts.py`
_Agent-pool and artifact reads for Nexus — §7 and §12 of the contract._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_run_dirs` | `()` | Every (agent_id, run_id, path) under the artifact root, newest first. | [src](../../../core/services/nexus_ops_artifacts.py#L54) |
| function | `_read_result` | `(run_dir)` | The safe subset of `result.json`, or a stated reason there is none. | [src](../../../core/services/nexus_ops_artifacts.py#L73) |
| function | `_assignment_list` | `(mandate, params)` | Assignments across the pool, newest first, with their terminal state. | [src](../../../core/services/nexus_ops_artifacts.py#L90) |
| function | `_assignment_read` | `(mandate, params)` | One run's metadata plus the names of the artifacts it left behind. | [src](../../../core/services/nexus_ops_artifacts.py#L101) |
| function | `_artifact_list` | `(mandate, params)` | Artifact inventory, optionally narrowed to one run. | [src](../../../core/services/nexus_ops_artifacts.py#L127) |

## `core/services/nexus_ops_context.py`
_Collaboration-context and workforce reads for Nexus — §7 of the contract._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `NotAuthorized` | `` | The principal's mandate does not hold the capability. | [src](../../../core/services/nexus_ops_context.py#L44) |
| function | `_require` | `(mandate, capability)` | Fail closed. Returns the authenticated principal id. | [src](../../../core/services/nexus_ops_context.py#L48) |
| function | `_own_proposals` | `(mandate, principal, limit)` | — | [src](../../../core/services/nexus_ops_context.py#L59) |
| function | `_own_messages` | `(principal)` | — | [src](../../../core/services/nexus_ops_context.py#L65) |
| function | `_proposal_view` | `(p)` | — | [src](../../../core/services/nexus_ops_context.py#L71) |
| function | `_message_view` | `(m)` | — | [src](../../../core/services/nexus_ops_context.py#L77) |
| function | `_context_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_context.py#L84) |
| function | `_parse_ts` | `(value)` | ISO-8601 or epoch seconds -> epoch, or None if unparseable. | [src](../../../core/services/nexus_ops_context.py#L97) |
| function | `_changes_since` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_context.py#L121) |
| function | `_workforce_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_context.py#L150) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_context.py#L172) |

## `core/services/nexus_ops_evidence_review.py`
_Evidence and proposal handlers for Nexus — §7 evidence/proposal domains._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller refused by the contract; ``code`` becomes the structured error code. | [src](../../../core/services/nexus_ops_evidence_review.py#L46) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_evidence_review.py#L49) |
| function | `_require` | `(mandate, capability)` | Fail closed: active mandate, verified principal and the exact capability. | [src](../../../core/services/nexus_ops_evidence_review.py#L54) |
| function | `_evidence_list` | `(mandate, params)` | The caller's OWN submitted evidence, optionally for one correlation id. | [src](../../../core/services/nexus_ops_evidence_review.py#L69) |
| function | `_evidence_submit` | `(mandate, params)` | Submit evidence as external data via the inbox (which re-checks its own gate). | [src](../../../core/services/nexus_ops_evidence_review.py#L90) |
| function | `_proposal_submit` | `(mandate, params)` | File a proposal. No operational effect; hand-over needs owner approval. | [src](../../../core/services/nexus_ops_evidence_review.py#L103) |
| function | `_build_operations` | `()` | Contracts copied verbatim from `nexus_operations._declared_operations`. | [src](../../../core/services/nexus_ops_evidence_review.py#L112) |

## `core/services/nexus_ops_inbox.py`
_Nexus gateway operations for inbox, outbox, threads and side tasks._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require` | `(mandate, capability)` | Verify mandate identity, active state and required capability fail-closed. | [src](../../../core/services/nexus_ops_inbox.py#L56) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_inbox.py#L71) |
| function | `_parse_limit` | `(params, *, default=…)` | — | [src](../../../core/services/nexus_ops_inbox.py#L79) |
| function | `_parse_id` | `(params, key)` | — | [src](../../../core/services/nexus_ops_inbox.py#L90) |
| function | `_parse_optional_str` | `(params, key, *, max_len=…)` | — | [src](../../../core/services/nexus_ops_inbox.py#L102) |
| function | `_format_cursor` | `(key)` | — | [src](../../../core/services/nexus_ops_inbox.py#L116) |
| function | `_parse_cursor` | `(raw)` | Cursor = ``<created_at>|<message_id>``. ``0|`` starts from the beginning. Opaque to callers. | [src](../../../core/services/nexus_ops_inbox.py#L120) |
| function | `_is_own_message` | `(record, principal)` | True only if the calling principal is sender or recipient of this message. | [src](../../../core/services/nexus_ops_inbox.py#L132) |
| function | `_message_summary_row` | `(record)` | Safe metadata projection of a nexus_messages row — never exposes paths or idempotency keys. | [src](../../../core/services/nexus_ops_inbox.py#L145) |
| function | `_read_message_body` | `(message_id)` | Read a message body strictly from ``nexus_inbox._root()`` — never from caller input. | [src](../../../core/services/nexus_ops_inbox.py#L187) |
| function | `_publish_event` | `(kind, payload)` | — | [src](../../../core/services/nexus_ops_inbox.py#L208) |
| function | `_outbox_correlation_id` | `(row)` | — | [src](../../../core/services/nexus_ops_inbox.py#L219) |
| function | `_outbox_row_projection` | `(row)` | Safe projection of a durable outbox row with its per-attempt log. | [src](../../../core/services/nexus_ops_inbox.py#L235) |
| function | `list_messages` | `(mandate, params)` | List the calling principal's own messages (metadata only, no bodies). | [src](../../../core/services/nexus_ops_inbox.py#L270) |
| function | `read_message` | `(mandate, params)` | Read one of the calling principal's own messages together with its body. | [src](../../../core/services/nexus_ops_inbox.py#L327) |
| function | `acknowledge` | `(mandate, params)` | Record an idempotent acknowledgement on the calling principal's own message. | [src](../../../core/services/nexus_ops_inbox.py#L352) |
| function | `list_outbox` | `(mandate, params)` | List the calling principal's own durable outbox rows with per-attempt delivery logs. | [src](../../../core/services/nexus_ops_inbox.py#L406) |
| function | `list_threads` | `(mandate, params)` | List collaboration threads the calling principal participates in. | [src](../../../core/services/nexus_ops_inbox.py#L442) |
| function | `read_thread` | `(mandate, params)` | Read one collaboration thread's ordered messages belonging to the calling principal. | [src](../../../core/services/nexus_ops_inbox.py#L485) |
| function | `_own_proposals_by_task` | `(principal)` | Map ``side_task_id -> proposal`` for handed-over proposals filed by ``principal``. | [src](../../../core/services/nexus_ops_inbox.py#L527) |
| function | `_is_authorised_task` | `(record, principal, own_proposals)` | True only if ``principal`` owns the task or filed the handed-over proposal behind it. | [src](../../../core/services/nexus_ops_inbox.py#L542) |
| function | `_task_row_projection` | `(record, proposal)` | Safe list-row projection of one side task — never exposes local storage paths. | [src](../../../core/services/nexus_ops_inbox.py#L555) |
| function | `_load_authorised_task` | `(principal, side_task_id)` | Verify and load one authorised side task, distinguishing unreadable store from not_found. | [src](../../../core/services/nexus_ops_inbox.py#L571) |
| function | `search_tasks` | `(mandate, params)` | Search side tasks authorised for the calling principal. | [src](../../../core/services/nexus_ops_inbox.py#L598) |
| function | `read_task` | `(mandate, params)` | Read one authorised side task with its full mandate (never exposing local paths). | [src](../../../core/services/nexus_ops_inbox.py#L656) |
| function | `task_history` | `(mandate, params)` | Read the lifecycle journal, edits and evidence for one authorised side task. | [src](../../../core/services/nexus_ops_inbox.py#L707) |
| function | `_lift_task_relations` | `()` | — | [src](../../../core/services/nexus_ops_inbox.py#L1063) |

## `core/services/nexus_ops_peer.py`
_Nexus gateway operations for direct principal-to-principal messaging and shared rooms (Phase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_op_peer_discover` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L20) |
| function | `_op_peer_send` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L27) |
| function | `_op_peer_status` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L54) |
| function | `_op_peer_mark_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L66) |
| function | `_op_room_create` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L78) |
| function | `_op_room_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L91) |
| function | `_op_room_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L103) |
| function | `_op_room_post` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_peer.py#L122) |

## `core/services/nexus_ops_reads.py`
_Nexus read operations for evidence, workforce, decisions and outbox._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_principal` | `(mandate, capability)` | Verify principal identity, active mandate state and capability fail-closed. | [src](../../../core/services/nexus_ops_reads.py#L59) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_reads.py#L80) |
| function | `_require_id` | `(params, key)` | — | [src](../../../core/services/nexus_ops_reads.py#L88) |
| function | `_optional_id` | `(params, key)` | — | [src](../../../core/services/nexus_ops_reads.py#L100) |
| function | `_parse_int` | `(params, key, *, default, minimum, maximum)` | — | [src](../../../core/services/nexus_ops_reads.py#L106) |
| function | `_safe_text` | `(value, *, max_chars=…)` | Redact credentials, URLs, emails, IPs and host paths from one text field. | [src](../../../core/services/nexus_ops_reads.py#L119) |
| function | `_is_own_message` | `(record, principal)` | — | [src](../../../core/services/nexus_ops_reads.py#L126) |
| function | `_read_evidence_body` | `(message_id)` | Read an evidence body strictly inside ``nexus_inbox._root()`` and redact it. | [src](../../../core/services/nexus_ops_reads.py#L134) |
| function | `_evidence_read` | `(mandate, params)` | Read one evidence record owned by or addressed to the calling principal. | [src](../../../core/services/nexus_ops_reads.py#L155) |
| function | `_project_run` | `(run)` | — | [src](../../../core/services/nexus_ops_reads.py#L197) |
| function | `_project_schedule` | `(schedule)` | — | [src](../../../core/services/nexus_ops_reads.py#L216) |
| function | `_workforce_read` | `(mandate, params)` | Read one agent's reduced workforce detail without prompts, messages or paths. | [src](../../../core/services/nexus_ops_reads.py#L226) |
| function | `_project_review` | `(review)` | — | [src](../../../core/services/nexus_ops_reads.py#L287) |
| function | `_project_decision` | `(record, *, include_reviews)` | — | [src](../../../core/services/nexus_ops_reads.py#L298) |
| function | `_decisions_read` | `(mandate, params)` | Read one behavioral decision with reviews, or list decisions via ``behavioral_decisions``. | [src](../../../core/services/nexus_ops_reads.py#L333) |
| function | `_outbox_body_fields` | `(raw)` | Extract correlation_id and reduced payload from an outbox body string. | [src](../../../core/services/nexus_ops_reads.py#L381) |
| function | `_project_outbox_row` | `(row)` | — | [src](../../../core/services/nexus_ops_reads.py#L401) |
| function | `_outbox_read` | `(mandate, params)` | Read one durable outbox event's delivery rows and attempt logs for the calling principal. | [src](../../../core/services/nexus_ops_reads.py#L436) |
| function | `_op` | `(operation_id, domain, summary, capability, *, boundary, service, evidence, params, required=…, limits=…, load)` | — | [src](../../../core/services/nexus_ops_reads.py#L462) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_reads.py#L502) |
| function | `build_operations` | `()` | — | [src](../../../core/services/nexus_ops_reads.py#L567) |

## `core/services/nexus_ops_repo.py`
_Credential-aware Nexus operations for repository, Git and runtime reads._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | The caller asked for something the contract does not allow. | [src](../../../core/services/nexus_ops_repo.py#L25) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_repo.py#L32) |
| function | `_is_refused` | `(relative)` | Return whether a repo-relative path is credential or runtime material. | [src](../../../core/services/nexus_ops_repo.py#L48) |
| function | `_authorised_path` | `(raw_path, *, file_required=…)` | Resolve one caller path inside the single explicit repository allowlist. | [src](../../../core/services/nexus_ops_repo.py#L57) |
| function | `_redact_text` | `(text, *, max_chars)` | Reduce text line-by-line, including env assignments and key blocks. | [src](../../../core/services/nexus_ops_repo.py#L75) |
| function | `_relative` | `(path)` | — | [src](../../../core/services/nexus_ops_repo.py#L104) |
| function | `_repo_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L108) |
| function | `_walk_entries` | `(base, depth)` | — | [src](../../../core/services/nexus_ops_repo.py#L132) |
| function | `_repo_tree` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L161) |
| function | `_stream_command` | `(arguments, *, max_chars=…, allowed_returncodes=…, error_label=…)` | Run one fixed local executable and bound its captured stdout. | [src](../../../core/services/nexus_ops_repo.py#L175) |
| function | `_repo_search` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L217) |
| function | `_git_log` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L237) |
| function | `_git_diff` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_repo.py#L246) |
| function | `_area_loader` | `(area_name)` | — | [src](../../../core/services/nexus_ops_repo.py#L260) |
| function | `_contracts` | `()` | The §6 contracts, owned here. | [src](../../../core/services/nexus_ops_repo.py#L280) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_repo.py#L345) |
| function | `build_operations` | `()` | Build the table on demand. | [src](../../../core/services/nexus_ops_repo.py#L370) |

## `core/services/nexus_ops_review.py`
_Review handlers for Nexus: review.list, review.read, review.submit._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `resolve_delivery` | `(row)` | The concrete delivery a review points at, with its actual outcome. | [src](../../../core/services/nexus_ops_review.py#L28) |
| function | `_review_list` | `(mandate, params)` | Reviews addressed to the caller, newest first; optional status filter. | [src](../../../core/services/nexus_ops_review.py#L73) |
| function | `_review_read` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_review.py#L86) |
| function | `_review_submit` | `(mandate, params)` | Decide one of the caller's own reviews. Verdict + rationale are required. | [src](../../../core/services/nexus_ops_review.py#L98) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_review.py#L113) |

## `core/services/nexus_ops_task_relations.py`
_`task.relations` for Nexus — parent and children of one side task._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller refused by the contract; ``code`` becomes the structured error code. | [src](../../../core/services/nexus_ops_task_relations.py#L29) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_task_relations.py#L32) |
| function | `_require` | `(mandate, capability)` | Fail closed: active mandate, verified principal and the exact capability. | [src](../../../core/services/nexus_ops_task_relations.py#L37) |
| function | `_task_relations` | `(mandate, params)` | Parent + children of one side task the principal is authorised for. | [src](../../../core/services/nexus_ops_task_relations.py#L52) |
| function | `_task_relations_checked` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_task_relations.py#L66) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_task_relations.py#L98) |

## `core/services/nexus_ops_task_shared.py`
_Shared side-task reads and comments for Nexus — the shared work queue._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_visible_task` | `(principal, side_task_id)` | Load a task the principal may SEE — owned by it, or open and not hidden. | [src](../../../core/services/nexus_ops_task_shared.py#L67) |
| function | `_shared_row` | `(record, principal, own_proposals)` | One row of the shared queue — metadata only, never another principal's content. | [src](../../../core/services/nexus_ops_task_shared.py#L90) |
| function | `list_shared_tasks` | `(mandate, params)` | List the shared queue of open side tasks (metadata only). | [src](../../../core/services/nexus_ops_task_shared.py#L104) |
| function | `submit_comment` | `(mandate, params)` | Attach one durable comment to an existing side task. | [src](../../../core/services/nexus_ops_task_shared.py#L151) |
| function | `_comment_projection` | `(row)` | One comment as the shared discussion shows it — never a task field. | [src](../../../core/services/nexus_ops_task_shared.py#L225) |
| function | `read_comments` | `(mandate, params)` | Read the comment thread on a task the caller may SEE. | [src](../../../core/services/nexus_ops_task_shared.py#L239) |
| function | `_schema` | `(props, required=…)` | — | [src](../../../core/services/nexus_ops_task_shared.py#L299) |

## `core/services/nexus_ops_tests.py`
_Nexus §13 Test Execution — asynchronous, allowlisted pytest jobs._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_principal` | `(mandate, capability)` | Verified principal, and defence in depth on the capability. | [src](../../../core/services/nexus_ops_tests.py#L94) |
| function | `_authorised_target` | `(raw)` | Return (repo-relative file, optional ::node selector) or refuse. | [src](../../../core/services/nexus_ops_tests.py#L110) |
| function | `_job_dir` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L135) |
| function | `_read_meta` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L141) |
| function | `_write_meta` | `(job_id, meta)` | — | [src](../../../core/services/nexus_ops_tests.py#L149) |
| function | `_own_job` | `(mandate, capability, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L156) |
| function | `_pid_alive` | `(pid)` | — | [src](../../../core/services/nexus_ops_tests.py#L166) |
| function | `_refresh` | `(job_id, meta)` | A 'running' job whose process is gone and never recorded an exit is 'lost'. | [src](../../../core/services/nexus_ops_tests.py#L176) |
| function | `_public` | `(meta)` | — | [src](../../../core/services/nexus_ops_tests.py#L186) |
| function | `_git` | `(*args)` | — | [src](../../../core/services/nexus_ops_tests.py#L193) |
| function | `_revision` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L199) |
| function | `_argv` | `(target, node, junit)` | — | [src](../../../core/services/nexus_ops_tests.py#L209) |
| function | `_spawn` | `(argv, job_dir, out, err)` | Start jobbet i bwrap-sandboxen (genbrug af ``agent_sandbox``, samme moenster som ``workspace.run``). | [src](../../../core/services/nexus_ops_tests.py#L220) |
| function | `_watch` | `(job_id, proc, timeout_s)` | — | [src](../../../core/services/nexus_ops_tests.py#L240) |
| function | `_kill_group` | `(proc)` | — | [src](../../../core/services/nexus_ops_tests.py#L258) |
| function | `_test_list` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L268) |
| function | `_test_run` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L281) |
| function | `_safe_principal` | `(job_id)` | — | [src](../../../core/services/nexus_ops_tests.py#L318) |
| function | `_test_status` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L325) |
| function | `_tail` | `(path)` | — | [src](../../../core/services/nexus_ops_tests.py#L330) |
| function | `_test_output` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L340) |
| function | `_test_artifact` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L348) |
| function | `_test_history` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L361) |
| function | `_test_cancel` | `(mandate, params)` | — | [src](../../../core/services/nexus_ops_tests.py#L381) |
| function | `_op` | `(operation_id, summary, capability, mutation, *, boundary, service, evidence, params, load)` | — | [src](../../../core/services/nexus_ops_tests.py#L403) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L417) |
| function | `build_operations` | `()` | — | [src](../../../core/services/nexus_ops_tests.py#L454) |

## `core/services/nexus_ops_workspace.py`
_Isolated Nexus workspace operations (§14 Isoleret ChatGPT Workspace)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `OperationRefused` | `` | Caller request refused by the workspace contract. | [src](../../../core/services/nexus_ops_workspace.py#L90) |
| method | `OperationRefused.__init__` | `(self, message, code=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L98) |
| function | `_now_iso` | `()` | — | [src](../../../core/services/nexus_ops_workspace.py#L155) |
| function | `_is_secret_key` | `(name)` | — | [src](../../../core/services/nexus_ops_workspace.py#L159) |
| function | `_redact_secrets` | `(text, *, max_chars)` | Redact credential patterns and private-key blocks without corrupting normal code. | [src](../../../core/services/nexus_ops_workspace.py#L168) |
| function | `_canonical_hash` | `(payload)` | — | [src](../../../core/services/nexus_ops_workspace.py#L191) |
| function | `_require` | `(mandate, capability)` | Verify active mandate, principal identity and exact capability fail-closed. | [src](../../../core/services/nexus_ops_workspace.py#L197) |
| function | `_ensure_params` | `(params)` | — | [src](../../../core/services/nexus_ops_workspace.py#L212) |
| function | `_parse_workspace_id` | `(params, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L220) |
| function | `_parse_artifact_id` | `(raw, *, field, prefix)` | — | [src](../../../core/services/nexus_ops_workspace.py#L234) |
| function | `_parse_optional_text` | `(params, key, *, max_len)` | — | [src](../../../core/services/nexus_ops_workspace.py#L245) |
| function | `_parse_revision` | `(params, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L259) |
| function | `_parse_int` | `(params, key, *, default, minimum, maximum)` | — | [src](../../../core/services/nexus_ops_workspace.py#L273) |
| function | `_principal_dirname` | `(principal)` | Collision-free directory name for one verified principal. | [src](../../../core/services/nexus_ops_workspace.py#L285) |
| function | `_workspaces_base_root` | `()` | Return resolved WORKSPACES_ROOT after verifying it never overlaps REPOSITORY_ROOT. | [src](../../../core/services/nexus_ops_workspace.py#L292) |
| function | `_principal_root` | `(principal, *, create=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L301) |
| function | `_workspace_dir` | `(principal, workspace_id, *, must_exist=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L315) |
| function | `_is_refused_filename` | `(name)` | Refuse credential-style filenames inside the workspace. | [src](../../../core/services/nexus_ops_workspace.py#L332) |
| function | `_resolve_workspace_path` | `(ws_root, raw_path, *, must_exist=…, allow_root=…, allow_dir=…, refuse_metadata=…)` | Resolve one caller-supplied relative path strictly inside ``ws_root``. | [src](../../../core/services/nexus_ops_workspace.py#L338) |
| function | `_workspace_stats` | `(ws_root, *, include_snapshots=…)` | Return ``(file_count, total_bytes)`` inside ``ws_root`` without following symlinks. | [src](../../../core/services/nexus_ops_workspace.py#L434) |
| function | `_ensure_parent_dirs` | `(ws_root, target)` | Create missing parent directories inside ``ws_root`` mode 0700 without traversing symlinks. | [src](../../../core/services/nexus_ops_workspace.py#L464) |
| function | `_open_nofollow` | `(target, flags, mode=…)` | Open a file descriptor with ``O_NOFOLLOW``, turning ``ELOOP`` into ``OperationRefused``. | [src](../../../core/services/nexus_ops_workspace.py#L480) |
| function | `_write_file_secure` | `(ws_root, target, data, *, overwrite=…, enforce_quota=…)` | Write ``data`` to ``target`` mode 0600 with ``O_NOFOLLOW`` and read-back verification. | [src](../../../core/services/nexus_ops_workspace.py#L490) |
| function | `_read_metadata` | `(ws_root)` | — | [src](../../../core/services/nexus_ops_workspace.py#L555) |
| function | `workspace_create` | `(mandate, params)` | Create a dedicated, isolated workspace directory for the verified principal. | [src](../../../core/services/nexus_ops_workspace.py#L569) |
| function | `workspace_list` | `(mandate, params)` | List the principal's own workspaces, or the entries inside one workspace. | [src](../../../core/services/nexus_ops_workspace.py#L620) |
| function | `workspace_read` | `(mandate, params)` | Read one regular file (or line range) from the principal's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L710) |
| function | `workspace_write` | `(mandate, params)` | Create or edit a working file strictly inside the principal's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L757) |
| function | `workspace_delete` | `(mandate, params)` | Delete ONE regular file owned by the calling principal inside its own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L778) |
| function | `workspace_remove` | `(mandate, params)` | Remove a directory tree inside the principal's OWN workspace, with a receipt. | [src](../../../core/services/nexus_ops_workspace.py#L796) |
| function | `workspace_run` | `(mandate, params)` | Run authorised test code in an isolated bubblewrap sandbox (fail-closed). | [src](../../../core/services/nexus_ops_workspace.py#L860) |
| function | `workspace_report` | `(mandate, params)` | Produce and preserve a structured report artifact inside the principal's workspace. | [src](../../../core/services/nexus_ops_workspace.py#L971) |
| function | `workspace_patch_proposal` | `(mandate, params)` | Produce a version-bound patch proposal artifact inside the principal's workspace. | [src](../../../core/services/nexus_ops_workspace.py#L1037) |
| function | `_is_snapshot_refused_path` | `(rel_posix)` | Credential-bearing filenames never enter a snapshot, whatever their content. | [src](../../../core/services/nexus_ops_workspace.py#L1134) |
| function | `_snapshot_member_path` | `(name)` | Validate one ``git archive`` member name; refuse anything that could escape the root. | [src](../../../core/services/nexus_ops_workspace.py#L1143) |
| function | `_resolve_repository_commit` | `(revision)` | Resolve ``revision`` to a full commit SHA in the authoritative repo (read-only). | [src](../../../core/services/nexus_ops_workspace.py#L1163) |
| function | `_export_snapshot_into` | `(ws_root, staging_root, *, commit)` | Stream ``git archive`` for ``commit`` into ``staging_root``, filtered and redacted. | [src](../../../core/services/nexus_ops_workspace.py#L1186) |
| function | `_publish_snapshot` | `(staging_root, snap_root)` | Move a fully written snapshot into place; restore the previous one if the move fails. | [src](../../../core/services/nexus_ops_workspace.py#L1288) |
| function | `_export_snapshot` | `(ws_root, *, commit)` | Export ``commit`` into a staging directory and publish it atomically. | [src](../../../core/services/nexus_ops_workspace.py#L1304) |
| function | `workspace_snapshot` | `(mandate, params)` | Attach a redacted, version-bound repository snapshot to the caller's own workspace. | [src](../../../core/services/nexus_ops_workspace.py#L1338) |
| function | `_schema` | `(props, *, required=…)` | — | [src](../../../core/services/nexus_ops_workspace.py#L1369) |
| function | `_op` | `(operation_id, summary, capability, *, mutation, approval=…, boundary, service, evidence, input_schema, limits, status, load)` | — | [src](../../../core/services/nexus_ops_workspace.py#L1376) |
| function | `_build_operations` | `()` | — | [src](../../../core/services/nexus_ops_workspace.py#L1388) |
| function | `build_operations` | `()` | Build the workspace operation table on demand. | [src](../../../core/services/nexus_ops_workspace.py#L1503) |

## `core/services/nexus_peer_messaging.py`
_Direct principal-to-principal messaging and shared discussion rooms for Nexus (Phase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_mandate` | `(mandate, capability)` | Fail-closed mandate and capability check. | [src](../../../core/services/nexus_peer_messaging.py#L68) |
| function | `_iso_utc` | `(ts)` | — | [src](../../../core/services/nexus_peer_messaging.py#L89) |
| function | `_recipients_of` | `(record)` | — | [src](../../../core/services/nexus_peer_messaging.py#L93) |
| function | `_is_participant` | `(record, principal)` | — | [src](../../../core/services/nexus_peer_messaging.py#L103) |
| function | `_is_recipient` | `(record, principal)` | — | [src](../../../core/services/nexus_peer_messaging.py#L120) |
| function | `_reconcile_status` | `(record, outbox_rows=…)` | Compute honest three-field status without ever conflating delivery with read or model activation. | [src](../../../core/services/nexus_peer_messaging.py#L128) |
| function | `_peer_info` | `(principal_id)` | — | [src](../../../core/services/nexus_peer_messaging.py#L173) |
| function | `discover_peers` | `(mandate)` | List the active principals this caller's individual mandate allows it to address. | [src](../../../core/services/nexus_peer_messaging.py#L194) |
| function | `_check_reply_loop` | `(data, sender, thread_id, parent, *, auto_reply, now)` | Enforce reply-loop protection. Returns ``(reply_depth, auto_reply_hops, error_dict)``. | [src](../../../core/services/nexus_peer_messaging.py#L227) |
| function | `_emit_notifications` | `(record, recipients, *, auto_reply, now)` | Emit ``nexus.message.created`` for non-Jarvis recipients unless suppressed by loop guard. | [src](../../../core/services/nexus_peer_messaging.py#L366) |
| function | `_deliver_message` | `(mandate, *, recipient_label, recipients, room_id, default_thread_id, message_type, summary, body, priority, thread_id, reply_to, task_id, run_id, assignment_id, evidence_refs, idempotency_key, correlation_id, auto_reply, now, automatic=…, suppress_notifications=…, _origin_token=…)` | — | [src](../../../core/services/nexus_peer_messaging.py#L412) |
| function | `post_system_message` | `(*, recipient_principal, summary, body, idempotency_key, room_id=…, thread_id=…, task_id=…, correlation_id=…, evidence_refs=…, now=…)` | Internal-only system notification authored by Centralen (``system:central``). | [src](../../../core/services/nexus_peer_messaging.py#L732) |
| function | `send_message` | `(mandate, *, recipient_principal, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, auto_reply=…, now=…)` | Send a direct message from the verified calling principal to another allowed principal. | [src](../../../core/services/nexus_peer_messaging.py#L796) |
| function | `message_status` | `(mandate, message_id)` | Return separate delivery, read, and model-activation status for a message the caller participates in. | [src](../../../core/services/nexus_peer_messaging.py#L852) |
| function | `mark_read` | `(mandate, message_id, *, now=…)` | Record an explicit read receipt by a recipient. Never changes delivery or model activation status. | [src](../../../core/services/nexus_peer_messaging.py#L894) |

## `core/services/nexus_peer_rooms.py`
_Shared discussion rooms with explicit membership for Nexus (Phase 1)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load_rooms` | `()` | — | [src](../../../core/services/nexus_peer_rooms.py#L33) |
| function | `_save_rooms` | `(data)` | — | [src](../../../core/services/nexus_peer_rooms.py#L38) |
| function | `_clean_text` | `(name, value, limit, *, required=…)` | — | [src](../../../core/services/nexus_peer_rooms.py#L42) |
| function | `create_room` | `(mandate, *, title, members, topic=…, now=…)` | Create a shared discussion room with explicit membership bounded by the creator's mandate. | [src](../../../core/services/nexus_peer_rooms.py#L56) |
| function | `add_room_member` | `(mandate, *, room_id, member_principal)` | Explicitly add a member to a room (creator or owner only; bounded by caller's mandate). | [src](../../../core/services/nexus_peer_rooms.py#L135) |
| function | `remove_room_member` | `(mandate, *, room_id, member_principal)` | Explicitly remove a member from a room (creator, owner, or the member leaving voluntarily). | [src](../../../core/services/nexus_peer_rooms.py#L178) |
| function | `list_rooms` | `(mandate, *, limit=…)` | List shared discussion rooms the calling principal is an explicit member of. | [src](../../../core/services/nexus_peer_rooms.py#L212) |
| function | `read_room` | `(mandate, *, room_id, limit=…, include_bodies=…)` | Read a shared discussion room and its ordered messages. Non-members get ``not_found``. | [src](../../../core/services/nexus_peer_rooms.py#L259) |
| function | `post_to_room` | `(mandate, *, room_id, message_type, summary, body=…, priority=…, thread_id=…, reply_to=…, task_id=…, run_id=…, assignment_id=…, evidence_refs=…, idempotency_key=…, correlation_id=…, auto_reply=…, now=…)` | Post a message into a shared room. Caller must be a member and authorised to address all other members. | [src](../../../core/services/nexus_peer_rooms.py#L319) |

## `core/services/nexus_response_gate.py`
_Nexus External Response Completion Gate._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_load` | `()` | — | [src](../../../core/services/nexus_response_gate.py#L77) |
| function | `_save` | `(data)` | — | [src](../../../core/services/nexus_response_gate.py#L82) |
| function | `_ts` | `(now)` | — | [src](../../../core/services/nexus_response_gate.py#L86) |
| function | `_audit` | `(rec, event, now, **detail)` | — | [src](../../../core/services/nexus_response_gate.py#L90) |
| function | `_message` | `(message_id)` | — | [src](../../../core/services/nexus_response_gate.py#L94) |
| function | `classify_inbound` | `(record)` | ``task_request`` | ``relevant_finding`` | ``ordinary``. Pure: reads only the message's own fields (plus a | [src](../../../core/services/nexus_response_gate.py#L103) |
| function | `_is_our_reply` | `(message_id)` | — | [src](../../../core/services/nexus_response_gate.py#L127) |
| function | `intake` | `(message_id, *, now=…)` | Called after a message is stored in the inbox. Idempotent: the same message is one gate item. | [src](../../../core/services/nexus_response_gate.py#L134) |
| function | `_parse_iso` | `(value)` | — | [src](../../../core/services/nexus_response_gate.py#L167) |
| function | `_owner_activity` | `()` | Per proven owner app session: when the OWNER last wrote a message himself (default: real chat tables). | [src](../../../core/services/nexus_response_gate.py#L177) |
| function | `resolve_owner_session` | `(*, now=…, window_s=…, activity=…)` | The ONE session where the owner was last active himself, or ``valid=False`` (fail closed). | [src](../../../core/services/nexus_response_gate.py#L209) |
| function | `_default_task_creator` | `(rec)` | — | [src](../../../core/services/nexus_response_gate.py#L236) |
| function | `_default_notifier` | `(rec, notice)` | Orient the owner through his existing inbox (kind ``nexus_owner_notice``): informs, never asks. | [src](../../../core/services/nexus_response_gate.py#L249) |
| function | `_notify_owner` | `(rec, decision, now, notifier)` | — | [src](../../../core/services/nexus_response_gate.py#L263) |
| function | `decide` | `(message_id, decision, *, reason, consequences=…, acting_session=…, priority=…, delegate_to=…, assignment_id=…, now=…, activity=…, task_creator=…, notifier=…, sender=…)` | Jarvis' own decision on a gated request. No approval is requested for any of them. | [src](../../../core/services/nexus_response_gate.py#L275) |
| function | `_compose` | `(outcome, *, summary, evidence, reason, next_step, condition)` | — | [src](../../../core/services/nexus_response_gate.py#L350) |
| function | `_queue_reply` | `(rec, outcome, ts, *, summary=…, evidence=…, reason=…, next_step=…, condition=…)` | — | [src](../../../core/services/nexus_response_gate.py#L361) |
| function | `_send_pending` | `(rec, ts, sender)` | Send the queued reply. Touches ONLY the communication fields — never ``work_status``. | [src](../../../core/services/nexus_response_gate.py#L372) |
| function | `report_outcome` | `(message_id, outcome, *, summary=…, evidence=…, reason=…, next_step=…, condition=…, actor=…, now=…, sender=…)` | Record the WORK outcome and send the matching reply. Idempotent; works for a delegate too (the | [src](../../../core/services/nexus_response_gate.py#L405) |
| function | `_last_transition_reason` | `(task, target_status)` | — | [src](../../../core/services/nexus_response_gate.py#L453) |
| function | `_last_failure_reason` | `(task)` | — | [src](../../../core/services/nexus_response_gate.py#L460) |
| function | `_last_blocked_reason` | `(task)` | — | [src](../../../core/services/nexus_response_gate.py#L464) |
| function | `_compose_accept_notice` | `(proposal)` | — | [src](../../../core/services/nexus_response_gate.py#L468) |
| function | `_compose_outcome_notice` | `(proposal, task)` | — | [src](../../../core/services/nexus_response_gate.py#L484) |
| function | `dispatch_proposal_notifications` | `(*, proposal_id=…, side_task_id=…, now=…, sender=…)` | Deliver pending accept and terminal-outcome system notices for handed-over Nexus proposals. | [src](../../../core/services/nexus_response_gate.py#L508) |
| function | `reconcile` | `(*, now=…, sender=…, notifier=…, activity=…)` | Retry unsent replies and owner notices, confirm reads, promote queued items. Never re-runs work. | [src](../../../core/services/nexus_response_gate.py#L594) |
| function | `_phases` | `(rec)` | — | [src](../../../core/services/nexus_response_gate.py#L639) |
| function | `mission_control_surface` | `()` | — | [src](../../../core/services/nexus_response_gate.py#L666) |

## `core/services/nexus_review_store.py`
_Authoritative review store for Nexus (table `nexus_reviews` in jarvis.db)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `ReviewStoreError` | `` | Invalid input or illegal lifecycle transition. | [src](../../../core/services/nexus_review_store.py#L35) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_review_store.py#L39) |
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/nexus_review_store.py#L43) |
| function | `_row` | `(row)` | — | [src](../../../core/services/nexus_review_store.py#L62) |
| function | `create_review` | `(*, principal_id, requested_by, target_kind, target_ref, base_commit=…)` | — | [src](../../../core/services/nexus_review_store.py#L66) |
| function | `list_reviews` | `(principal_id, status=…, limit=…)` | — | [src](../../../core/services/nexus_review_store.py#L85) |
| function | `get_review` | `(principal_id, review_id)` | — | [src](../../../core/services/nexus_review_store.py#L100) |
| function | `claim_review` | `(principal_id, review_id)` | requested -> claimed. Unknown/foreign -> ReviewStoreError('not found'). | [src](../../../core/services/nexus_review_store.py#L111) |
| function | `decide_review` | `(principal_id, review_id, decision, rationale)` | requested|claimed -> decided (a requested review is claimed implicitly). | [src](../../../core/services/nexus_review_store.py#L127) |

## `core/services/nexus_sender_proof.py`
_Afsender-bevis: en signatur der binder en besked til den principal der skrev den._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_master_key` | `()` | Husets master-secret. Samme vej som recall-ownership bruger. | [src](../../../core/services/nexus_sender_proof.py#L53) |
| function | `_signing_key` | `(principal_id)` | Én nøgle pr. principal, afledt — aldrig delt mellem principaler. | [src](../../../core/services/nexus_sender_proof.py#L63) |
| function | `key_id` | `(principal_id)` | Et offentligt, ikke-hemmeligt id for nøglen, så en post kan siges at | [src](../../../core/services/nexus_sender_proof.py#L69) |
| function | `_canonical` | `(record)` | — | [src](../../../core/services/nexus_sender_proof.py#L75) |
| function | `sign_record` | `(record)` | Tilføj `sender_signature` og `sender_key_id` til en post. Muterer og returnerer den. | [src](../../../core/services/nexus_sender_proof.py#L80) |
| function | `verify_record` | `(record)` | Genberegn signaturen og sig hvad posten faktisk er. | [src](../../../core/services/nexus_sender_proof.py#L98) |

## `core/services/nexus_task_comment_store.py`
_Persistent comment store for Nexus side tasks (table `nexus_task_comments`)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `CommentStoreError` | `` | Invalid input. Raised before anything is written. | [src](../../../core/services/nexus_task_comment_store.py#L55) |
| function | `_now` | `()` | — | [src](../../../core/services/nexus_task_comment_store.py#L59) |
| function | `_ensure` | `(conn)` | — | [src](../../../core/services/nexus_task_comment_store.py#L63) |
| function | `_row` | `(row)` | — | [src](../../../core/services/nexus_task_comment_store.py#L85) |
| function | `_clean_evidence` | `(refs)` | — | [src](../../../core/services/nexus_task_comment_store.py#L94) |
| function | `add_comment` | `(*, side_task_id, principal_id, body, kind=…, evidence_refs=…, reply_to=…, idempotency_key=…)` | Write one comment. Returns the row, with ``deduplicated`` on a retry. | [src](../../../core/services/nexus_task_comment_store.py#L114) |
| function | `get_comment` | `(principal_id, comment_id)` | One comment, only if it belongs to ``principal_id``. Foreign = unknown. | [src](../../../core/services/nexus_task_comment_store.py#L183) |
| function | `list_comments` | `(side_task_id, *, limit=…)` | Every comment on one task, oldest first. | [src](../../../core/services/nexus_task_comment_store.py#L197) |
| function | `count_comments` | `(side_task_id)` | How many comments a task carries — used for the list projection. | [src](../../../core/services/nexus_task_comment_store.py#L217) |

## `core/services/non_visible_fallback.py`
_Non-visible (autonomous) LLM fallback chain._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_ubrugeligt_svar` | `(result)` | True hvis poolen svarede med noget der ikke er et svar. | [src](../../../core/services/non_visible_fallback.py#L25) |
| function | `_fallback_enabled` | `()` | Læs feature-flag; default False. Monkeypatchbar i tests. | [src](../../../core/services/non_visible_fallback.py#L38) |
| function | `_rate_cap_enabled` | `()` | Læs rate-cap feature-flag; default False. Monkeypatchbar i tests. | [src](../../../core/services/non_visible_fallback.py#L43) |
| function | `_observe_central` | `(payload)` | Task 15: let observabilitet på ON-stien → Centralens system/cheap_pool. | [src](../../../core/services/non_visible_fallback.py#L48) |
| function | `run_non_visible_with_fallback` | `(*, message, primary_call, run_is_autonomous, task_kind=…)` | Prøv primary_call() (ollama). Ved fejl: fald til den gratis cheap-lane | [src](../../../core/services/non_visible_fallback.py#L58) |

## `core/services/non_visible_lane_execution.py`

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `cheap_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L36) |
| function | `execute_cheap_lane` | `(*, message, task_kind=…)` | Run a message through the cheap lane. | [src](../../../core/services/non_visible_lane_execution.py#L56) |
| function | `_prompt_fra_messages` | `(messages)` | Fald tilbage til samtalen når kalderen kun gav `messages`. | [src](../../../core/services/non_visible_lane_execution.py#L75) |
| function | `_observeret_navn` | `(svar, bedt_om_provider)` | Hvem svarede — med udbyder foran hvis det ikke var den vi spurgte. | [src](../../../core/services/non_visible_lane_execution.py#L102) |
| function | `execute_with_role_or_fallback` | `(*, message=…, provider=…, model=…, requires_tools=…, messages=…, tools=…, lane=…, owner_user_id=…)` | Run the message on the role's preferred provider/model first, fall | [src](../../../core/services/non_visible_lane_execution.py#L112) |
| function | `local_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L398) |
| function | `coding_lane_execution_truth` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L419) |
| function | `execute_coding_lane` | `(*, message)` | — | [src](../../../core/services/non_visible_lane_execution.py#L450) |
| function | `_lane_status` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L454) |
| function | `_coding_lane_readiness` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L468) |
| function | `_local_lane_readiness` | `(target)` | — | [src](../../../core/services/non_visible_lane_execution.py#L676) |
| function | `_coding_auth_path` | `(*, provider, auth_mode)` | — | [src](../../../core/services/non_visible_lane_execution.py#L737) |
| function | `_local_auth_path` | `(*, provider, auth_mode)` | — | [src](../../../core/services/non_visible_lane_execution.py#L753) |
| function | `_github_copilot_auth_state` | `(*, oauth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L761) |
| function | `_github_copilot_status` | `(*, auth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L785) |
| function | `_github_copilot_auth_status` | `(*, auth_state, exchange_readiness)` | — | [src](../../../core/services/non_visible_lane_execution.py#L809) |
| function | `_github_copilot_provider_status` | `(*, auth_state)` | — | [src](../../../core/services/non_visible_lane_execution.py#L841) |
| function | `_coding_lane_probe` | `(*, provider, model, auth_profile, credentials_ready, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L865) |
| function | `_probe_codex_cli_target` | `(*, model)` | — | [src](../../../core/services/non_visible_lane_execution.py#L907) |
| function | `_probe_ollama_local_target` | `(*, model, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L947) |
| function | `_probe_openai_coding_target` | `(*, provider, model, auth_profile, base_url)` | — | [src](../../../core/services/non_visible_lane_execution.py#L988) |
| function | `_execute_lane` | `(*, message, truth)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1031) |
| function | `_execute_codex_cli` | `(*, message, model)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1131) |
| function | `_resolve_codex_cli_executable` | `()` | — | [src](../../../core/services/non_visible_lane_execution.py#L1174) |
| function | `_load_provider_api_key` | `(*, provider, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1189) |
| function | `_post_openai_responses` | `(*, base_url, payload, api_key)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1208) |
| function | `_post_openrouter_chat_completion` | `(*, base_url, payload, api_key)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1223) |
| function | `_extract_output_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1240) |
| function | `_extract_openrouter_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1260) |
| function | `_load_github_copilot_token` | `(*, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1272) |
| function | `_github_copilot_request_headers` | `(session_token, *, accept=…)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1289) |
| function | `_post_github_copilot_chat_completion` | `(*, payload, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1304) |
| function | `_extract_github_copilot_text` | `(data)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1322) |
| function | `fetch_github_copilot_models` | `(*, profile)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1334) |
| function | `_estimate_tokens` | `(text)` | — | [src](../../../core/services/non_visible_lane_execution.py#L1361) |

## `core/services/non_visible_rate_cap.py`
_Global leaky-bucket rate cap FORAN den non-visible cheap-lane pool._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now` | `()` | Wall-clock i sekunder. Monkeypatchbar i tests. | [src](../../../core/services/non_visible_rate_cap.py#L34) |
| function | `reset` | `()` | Nulstil alle buckets (til tests + boot). | [src](../../../core/services/non_visible_rate_cap.py#L39) |
| function | `allow` | `(tokens=…)` | Forbrug 1 request + `tokens` tokens hvis begge buckets har plads; ellers | [src](../../../core/services/non_visible_rate_cap.py#L49) |

## `core/services/notes_connector.py`
_Huskesedler-connector (lokal) — simple per-bruger notater._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_store` | `()` | — | [src](../../../core/services/notes_connector.py#L68) |
| function | `_bucket` | `(user_id)` | — | [src](../../../core/services/notes_connector.py#L73) |
| function | `_save` | `(user_id, notes)` | — | [src](../../../core/services/notes_connector.py#L78) |
| function | `add_note` | `(user_id, text, *, now=…)` | — | [src](../../../core/services/notes_connector.py#L84) |
| function | `list_notes` | `(user_id, *, limit=…)` | — | [src](../../../core/services/notes_connector.py#L96) |
| function | `search_notes` | `(user_id, query)` | — | [src](../../../core/services/notes_connector.py#L105) |
| function | `delete_note` | `(user_id, note_id)` | — | [src](../../../core/services/notes_connector.py#L114) |

## `core/services/notification_bridge.py`
_Notification bridge — lets Jarvis push messages to the active session._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `pin_session` | `(session_id)` | Record which session the user is currently viewing. Call on every user message. | [src](../../../core/services/notification_bridge.py#L30) |
| function | `get_pinned_session_id` | `()` | Return the currently pinned session ID, or empty string if none. | [src](../../../core/services/notification_bridge.py#L44) |
| function | `_push_proactive` | `(session_id, text)` | Spejl en proaktiv session-notifikation som mobil-push til sessionens ejer. | [src](../../../core/services/notification_bridge.py#L74) |
| function | `delivery_succeeded` | `(result)` | True når notifikationen er ANTAGET til levering. | [src](../../../core/services/notification_bridge.py#L94) |
| function | `_koe_afsender` | `(user_id, workspace_name)` | Kun de afsender-felter der faktisk er sat — se begrundelsen ved | [src](../../../core/services/notification_bridge.py#L107) |
| function | `send_session_notification` | `(content, *, source=…, urgent=…, session_id=…, user_id=…, workspace_name=…, push=…, importance=…, dedupe_key=…)` | Append a proactive message to the most recently active chat session. | [src](../../../core/services/notification_bridge.py#L119) |
| function | `_boredom_listener_loop` | `()` | Background thread that listens for boredom_productive events. | [src](../../../core/services/notification_bridge.py#L336) |
| function | `_reset_boredom_level_listener_loop` | `()` | Background thread that resets the boredom notification guard when level drops. | [src](../../../core/services/notification_bridge.py#L384) |
| function | `start_notification_bridge` | `()` | Start the boredom notification listener threads. | [src](../../../core/services/notification_bridge.py#L410) |
| function | `stop_notification_bridge` | `()` | Stop the boredom notification listener. | [src](../../../core/services/notification_bridge.py#L422) |

## `core/services/notification_router.py`
_Unified proactive notification routing (spec docs/specs/2026-06-20-...)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_now_iso` | `()` | — | [src](../../../core/services/notification_router.py#L41) |
| function | `get_preferences` | `(user_id)` | Returnér brugerens præferencer (defaults hvis ingen række). | [src](../../../core/services/notification_router.py#L46) |
| function | `set_preferences` | `(user_id, **kwargs)` | Upsert. Kun kendte nøgler ('global' + per-type + quiet_start/end). Validerer | [src](../../../core/services/notification_router.py#L62) |
| function | `resolve_channel` | `(prefs, notification_type)` | Prioritet: type-specifik override → global → 'auto'. | [src](../../../core/services/notification_router.py#L90) |
| function | `is_quiet_hours` | `(prefs, now_hm=…)` | Er vi i quiet hours? now_hm = 'HH:MM' (server-lokal hvis None). Håndterer | [src](../../../core/services/notification_router.py#L98) |
| function | `_next_delivery_iso` | `(deliver_after_hm, *, now=…)` | Næste lokale forekomst af ``HH:MM`` som fuldt UTC-tidsstempel. | [src](../../../core/services/notification_router.py#L112) |
| function | `_enqueue_delayed` | `(user_id, ntype, payload, importance, deliver_after_hm)` | Gem en notifikation til næste forekomst af quiet_end. | [src](../../../core/services/notification_router.py#L127) |
| function | `_alder_timer` | `(created_at, nu)` | Timer siden rækken blev lagt i kø. None hvis tidspunktet er ulæseligt — | [src](../../../core/services/notification_router.py#L156) |
| function | `_effective_now` | `(now_hm)` | — | [src](../../../core/services/notification_router.py#L169) |
| function | `_delivery_due` | `(deliver_after, *, now_local)` | — | [src](../../../core/services/notification_router.py#L180) |
| function | `_digest_line` | `(ntype, payload)` | — | [src](../../../core/services/notification_router.py#L195) |
| function | `_quiet_digest` | `(rows)` | — | [src](../../../core/services/notification_router.py#L209) |
| function | `_mark_delivered` | `(ids, delivered_at)` | — | [src](../../../core/services/notification_router.py#L229) |
| function | `fire_due_delayed` | `(now_hm=…, *, max_per_run=…)` | Lever forfaldne udskudte notifikationer (kaldes af heartbeat-poll'en). | [src](../../../core/services/notification_router.py#L237) |
| function | `_deliver_ntfy` | `(payload)` | — | [src](../../../core/services/notification_router.py#L306) |
| function | `_deliver_to_channel` | `(uid, channel, payload, ntype)` | Lever til én konkret kanal. Returnerer True ved succes. | [src](../../../core/services/notification_router.py#L316) |
| function | `_feed_titel_og_tekst` | `(notification_type, payload)` | Payloads er ikke ens — nogle sender title+body, andre title+preview+body, | [src](../../../core/services/notification_router.py#L396) |
| function | `_foed_feed_raekke` | `(user_id, notification_type, payload)` | Læg én åben række i notifikations-feeden for en router-drevet slags. | [src](../../../core/services/notification_router.py#L410) |
| function | `route_proactive_notification` | `(user_id, notification_type, payload, importance=…, *, _skip_quiet=…, feed=…)` | Samlet routing for alle proaktive notifikationer — B-batch 2: leverings-udfald | [src](../../../core/services/notification_router.py#L426) |
| function | `_route_proactive_notification_impl` | `(user_id, notification_type, payload, importance=…, *, _skip_quiet=…)` | Samlet routing for alle proaktive notifikationer. | [src](../../../core/services/notification_router.py#L484) |
| function | `reset_delivery` | `()` | — | [src](../../../core/services/notification_router.py#L543) |
| function | `_new_id` | `()` | — | [src](../../../core/services/notification_router.py#L552) |
| function | `_send_fcm` | `(user_id, device_key, data)` | — | [src](../../../core/services/notification_router.py#L556) |
| function | `_send_desktop` | `(user_id, item)` | — | [src](../../../core/services/notification_router.py#L561) |
| function | `_fallback_blast` | `(user_id, data)` | — | [src](../../../core/services/notification_router.py#L566) |
| function | `_deliver` | `(user_id, target, notif_id, payload)` | — | [src](../../../core/services/notification_router.py#L571) |
| function | `_arm_timer` | `(notif_id)` | — | [src](../../../core/services/notification_router.py#L593) |
| function | `_ordn_efter_flade` | `(ranked, surface)` | Saet enhederne paa DEN flade turen blev skrevet fra forrest. | [src](../../../core/services/notification_router.py#L607) |
| function | `route_device_aware` | `(user_id, payload, kind)` | Lever en notifikation til brugerens bedste enhed + arm eskalering. | [src](../../../core/services/notification_router.py#L632) |
| function | `_escalate` | `(notif_id)` | — | [src](../../../core/services/notification_router.py#L658) |
| function | `ack` | `(notif_id)` | Annullér eskalering for en leveret notifikation (kaldt af /notifications/ack). | [src](../../../core/services/notification_router.py#L670) |
| function | `_discord_connected` | `()` | — | [src](../../../core/services/notification_router.py#L683) |
| function | `_app_device_live` | `(uid)` | Er en app-enhed AKTIVT online (frisk ping), ikke bare en registreret token? | [src](../../../core/services/notification_router.py#L691) |
| function | `_deliver_content` | `(uid, channel, text)` | — | [src](../../../core/services/notification_router.py#L708) |
| function | `deliver_message` | `(user_id, text, ntype=…, importance=…)` | Lever proaktivt INDHOLD efter brugerens kanal-præference. | [src](../../../core/services/notification_router.py#L743) |

## `core/services/notifikationer.py`
_Notifikations-feedens lager (spec docs/superpowers/specs/2026-09-21-...)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_udsend` | `(slags_haendelse, nid, user_id, slags)` | Live-vejen til klokken. Fejler den, skal FEEDEN stadig virke — men den | [src](../../../core/services/notifikationer.py#L27) |
| function | `_nu` | `()` | — | [src](../../../core/services/notifikationer.py#L44) |
| function | `opret` | `(*, user_id, slags, kilde, titel, tekst=…, ref=…, session_id=…, data=…)` | Laeg en notifikation. Returnerer id. | [src](../../../core/services/notifikationer.py#L48) |
| function | `aabne` | `(user_id, *, er_owner)` | Aabne raekker for denne bruger. RAA — se hydreringen for den rigtige feed. | [src](../../../core/services/notifikationer.py#L100) |
| function | `afsluttede` | `(user_id, *, dage=…)` | KLAREDE raekker for denne bruger — de sidste `dage`. RAA. | [src](../../../core/services/notifikationer.py#L123) |
| function | `_med_data` | `(raekke)` | — | [src](../../../core/services/notifikationer.py#L150) |
| function | `opdater` | `(slags, ref, *, titel, tekst=…, data=…)` | Opdater den samme feed-post, fx mens et release gaar gennem CI. | [src](../../../core/services/notifikationer.py#L159) |
| function | `luk` | `(notif_id, udfald)` | Klaret — vaek fra fladen. Raekken bliver liggende til `ryd_gamle`. | [src](../../../core/services/notifikationer.py#L178) |
| function | `genaabn` | `(slags, ref)` | Genaabn en LUKKET raekke for (slags, ref). Returnerer True hvis en | [src](../../../core/services/notifikationer.py#L196) |
| function | `luk_foraeldede` | `(dage=…, *, slags=…)` | Luk AABNE raekker der er blevet foraeldede. Returnerer antal lukkede. | [src](../../../core/services/notifikationer.py#L243) |
| function | `ryd_gamle` | `(dage=…)` | Fjern KLAREDE raekker aeldre end `dage`. Returnerer antal fjernede. | [src](../../../core/services/notifikationer.py#L290) |

