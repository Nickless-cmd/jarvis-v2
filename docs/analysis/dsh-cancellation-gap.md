<!-- DSH-gap-analyse. Kilde: pinnet dsh-v0.2.3-alpha.4 (da0d9842537f4ce472691d53ad9467eaa5a0b0a8). Agent: agent-a9adae0b65874b439314287ca0e8f716 -->

**Summary** — DSH propagates cancellation cooperatively to each nested tool, then drains all started dispatches. It distinguishes “abort requested” from “settled” internally, but has no first-class state for “unknown outcome with possible side effects.” The requested Markdown file was not written because this runtime is explicitly read-only.

**Findings**

1. Cancellation chain:

| DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|
| Outer cancel: `exec.signal` becomes `callSignal`/`toolSignal` (`ptc.ts`); `onOuterAbort` aborts `runController` (415–420); every subcall installs `stopDispatch` (563–567); `AbortSignal.any([toolSignal, controller.signal])` is placed on the pipeline input (568–579); `executor.prepare/dispatch` receives it (647–650). The concrete tool must listen to that signal; no such listener exists in de fire scoped DSH-filer. Deadline: worker timer calls `evaluation.finish(timeout)` (`worker.ts`); retained execution invokes `revoke()` (171–175, 211–225), which marks the child evaluation revoked and rejects pending RPC calls (`process.ts`); when `runtime.run()` returns, `finally` aborts `runController` and drains dispatches (`ptc.ts`). | `core/services/ptc_bridge.py` og `core/services/ptc_dispatch.py` findes ikke i worktree eller `git ls-files`; derfor kan `run_bridge`, `_work`, stop-flag, `ABANDON_GRACE_S` og `abandoned_inflight` ikke verificeres. | Jarvis-kæden kan ikke sammenlignes uden de angivne kilder. | Ja: ét run-controller-signal, et særskilt controller-signal per subcall og et kombineret signal ved dispatch-grænsen. |

2. Kald allerede i værten:

| DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|
| DSH anmoder om abort, men dræber ikke værtskaldet. Startede kald bliver liggende i `inFlight`; driveren venter på `flight` og efterfølgende ordered commit. Kun queued/unstarted kald abandoneres (`ptc.ts`, 529–537, 791–795). Den præcise kontrakt siger: “Earlier mutations and tool effects are not rolled back” og “background work may still change state” (`execution.ts`). | Ikke verificerbar; kildefilerne mangler. | DSH har ingen host-side force-kill eller timeout omkring `drainDispatches`; et værktøj, der ignorerer signalet, kan holde turn-settlement åbent. | Ja, cooperative abort + drain. Tilføj dog en eksplicit grace-periode og tilstanden “ukendt udfald” efter grace-udløb. |

3. Tilstandsmodellen:

| DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|
| Internt kan DSH se “anmodet” (`signal.aborted`) og “settled” (`evaluation.settled`). Kommentaren siger eksplicit: “Only a validated run result confirms settlement” (`worker.ts`, 224–225). Men den eksponerede fejl er blot `kind: 'abort'`/`AbortError` (`worker.ts`, `ptc.ts`). Der findes ingen first-class “ukendt udfald med potentiel sideeffekt”. | Ikke verificerbar; kildefilerne mangler. | DSH har kontroltilstandene requested/settled, men ikke den ønskede trevejs, durable semantik. Sideeffektrisiko beskrives kun tekstligt. | Arv requested/settled-adskillelsen, men udvid med `outcome_unknown`/`side_effect_possible`. |

4. Jarvis’ tre trin:

| DSH | Jarvis | Forskel | Kan arves |
|---|---|---|---|
| Requested → cooperative signal; confirmed → validated settlement og drain; unknown side effect → kun advarsel/kontrakttekst, ikke en tilstand. | Kan ikke besvares præcist: begge krævede Jarvis-filer og alle navngivne symboler mangler i den udleverede revision. | Det kan derfor heller ikke verificeres, hvilken tilstand Jarvis aktuelt ikke kan udtrykke. | Afventer korrekt Jarvis-revision eller de manglende filer. |

**Recommendation** — Arv DSH’s hierarkiske `AbortController`-kæde, per-dispatch controller, `AbortSignal.any(...)`, afvisning af queued/unstarted kald og obligatorisk drain af started calls. Vær strammere end DSH ved at registrere tre durable tilstande: `cancellation_requested`, `cancellation_confirmed` og `outcome_unknown_side_effect_possible`; sæt den tredje efter en begrænset grace-periode, og blokér automatisk retry af sideeffektfulde kald uden idempotensnøgle eller eksplicit godkendelse.

**Confidence** — Høj for DSH-kæden, baseret på de pinnede filer og konkrete linjer. Ingen konklusion om Jarvis-implementeringen er mulig fra denne worktree.

**Blockers** — Runtime er read-only, så `/media/projects/jarvis-v2/docs/analysis/dsh-cancellation-gap.md` kunne ikke oprettes. Desuden mangler begge krævede Jarvis-kildefiler.

DÆKNING: 1,2,3