# `apps.api.jarvis_api.routes.04` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `apps/api/jarvis_api/routes/visning.py`
_Visning — serverer et lokalt billede til desk' rækkevisning._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_gammelt_analysebillede` | `(sti, besked_id, tool_use_id)` | Allow one old temp image only when the stored tool call names that path. | [src](../../../apps/api/jarvis_api/routes/visning.py#L66) |
| function | `vis_billede` | `(sti, besked_id=…, tool_use_id=…)` | — | [src](../../../apps/api/jarvis_api/routes/visning.py#L104) |

## `apps/api/jarvis_api/routes/voice_live.py`
_POST /voice/samtale — åbn en ægte stemme-samtale med Jarvis (LiveKit/WebRTC)._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `SamtaleRequest` | `` | — | [src](../../../apps/api/jarvis_api/routes/voice_live.py#L44) |
| function | `_livekit_noegler` | `()` | — | [src](../../../apps/api/jarvis_api/routes/voice_live.py#L48) |
| function | `livekit_billet` | `(api_key, api_secret, *, identitet, rum, navn=…, admin=…, ttl=…)` | LiveKit-adgangsbillet (JWT HS256, LiveKits eget format). | [src](../../../apps/api/jarvis_api/routes/voice_live.py#L56) |
| function | `_send_agent` | `(api_key, api_secret, rum, metadata)` | Bed LiveKit sende voice-agenten ind i rummet med sin hemmelige metadata. | [src](../../../apps/api/jarvis_api/routes/voice_live.py#L70) |
| function | `aabn_samtale` | `(body, request)` | — | [src](../../../apps/api/jarvis_api/routes/voice_live.py#L86) |

## `apps/api/jarvis_api/routes/widgets_live.py`
_Levende ressource-bro for flader: klienten ejer forbindelsen, fladen ser intet._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_require_owner` | `()` | — | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L42) |
| function | `_system_snapshot` | `()` | Én laesning af systemets tilstand. | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L54) |
| function | `_visible_runs_snapshot` | `()` | Seneste synlige runs fra runtime-DB'en, inklusive igangvaerende. | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L111) |
| function | `_heartbeat_snapshot` | `()` | Den persistente heartbeat-tilstand uden at udloese et tick. | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L121) |
| function | `_revision_for` | `(kilde, snapshot)` | — | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L161) |
| function | `widgets_live` | `(kilde, interval_s=…, instans=…, epoch=…, siden_revision=…)` | SSE: strukturerede opdateringer fra en autoriseret kilde. Owner-only. | [src](../../../apps/api/jarvis_api/routes/widgets_live.py#L173) |

## `apps/api/jarvis_api/routes/workbench.py`
_Ruter til de værktøjer der blev bygget 6/9 men aldrig kunne nås fra en app._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_kraev_owner` | `(hvad)` | — | [src](../../../apps/api/jarvis_api/routes/workbench.py#L26) |
| function | `_session_id` | `(payload=…, *, kraev=…)` | — | [src](../../../apps/api/jarvis_api/routes/workbench.py#L32) |
| function | `operator_channel_status` | `(session_id=…)` | Er kanalen åben, og hvor længe endnu? Læse-kun, ingen owner-gate. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L52) |
| function | `operator_channel_open` | `(payload=…)` | Owner-only: åbn kanalen. Herefter kører bash på Bjørns maskine. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L60) |
| function | `operator_channel_close` | `(payload=…)` | — | [src](../../../apps/api/jarvis_api/routes/workbench.py#L69) |
| function | `checkpoints_list` | `(session_id=…)` | Hvad kan fortrydes? Nyeste først. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L79) |
| function | `checkpoints_rollback` | `(payload=…)` | Owner-only: rul den seneste redigeringsrunde tilbage som helhed. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L96) |
| function | `undo_message_edits` | `(message_id, payload=…)` | Owner-only: restore only this message's recorded file writes. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L108) |
| function | `switches_status` | `()` | Tilstand for de to kontakter der styrer runtime-adfærd fra UI'et. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L121) |
| function | `switch_set` | `(navn, payload=…)` | Owner-only: tænd/sluk `bash_sandbox` eller `env_block`. Body: {enabled: bool}. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L135) |
| function | `context_summary` | `(session_id=…)` | Hvad gik der ind i sidste tur? Filer, kilder, størrelse. | [src](../../../apps/api/jarvis_api/routes/workbench.py#L160) |

