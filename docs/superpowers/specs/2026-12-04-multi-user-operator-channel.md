# Multi-user Operator Channel & Native Tool Unification — audit og arkitekturdesign

**Dato:** 2026-12-04
**Side-opgave:** `side-45efd10fc9`
**Status:** Kun audit og design. Intet er implementeret, og dokumentet giver ikke mandat til implementering.
**Målt mod:** `3c36a1f7388a785cfce12889f37c1e6a8268de94` (branch `main`)
**Metode:** Statisk læsning. Ingen tests, ingen kørsel, ingen live-verifikation. «Fund» betyder «sådan læser koden», ikke «udnyttet i drift».

## 0. Blokering: opgaveteksten er ufuldstændig

Mandatet i `~/.jarvis-v2/state/side_tasks.json` er præcis 12.000 tegn og stopper midt i afsnit G:

> «Kontrollér autorisation ved faktisk dispatch, ikke kun ved annoncering a»

- Posten har selv `prompt_chars = 12000`, så halen gik tabt ved skrivning. `core/services/side_tasks.py:1137-1175` beskriver netop dette tilfælde for poster fra før 2/12-2026-rettelsen. Hvorfor denne post (oprettet `2026-12-04T18:44`) er ramt, har jeg ikke undersøgt.
- Jeg har søgt efter en længere kopi i `state/*.db`, agent-artefakter, transcripts, `nexus_proposals.json` og run-checkpoints. De fundne kopier i `jarvis.db` er klippet samme sted. Søgningen var ikke udtømmende (fx ikke logfiler eller klient-maskiner).
- Resten af afsnit G og eventuelle senere afsnit (H og frem) er **ukendte**. De er ikke gættet. Delspor-planen i afsnit 6 bygger kun på A–G.

**Før implementering:** den, der har originalen, skal levere halen, og dette dokument skal holdes op mod den.

Der ligger desuden et dokument med samme filnavn i en agent-worktree (`state/agent-worktrees/agent-fe280fc96bfc4169b76368193f279d66/…`) fra en fejlet kørsel. Det er ikke læst eller genbrugt her.

---

## 1. Revalidering af kodehenvisninger

`git diff --stat 0f0e63c0d82109b331f4e62fc1e999ac95f383db HEAD` over de nævnte filer (samt `simple_tools.py`, `file_tools_exec.py`, `operator_tools.py`) er **tom**. HEAD ligger 25 commits foran, men ingen af filerne er flyttet eller ændret. Afvigelserne nedenfor er derfor unøjagtigheder eller udeladelser i opgaveteksten, ikke drift.

| Henvisning | Findes | Område | Sand mod HEAD? |
|---|---|---|---|
| `core/services/operator_channel.py` | Ja | hele | **Ja**, med forbehold (1.1) |
| `core/tools/simple_tools_web.py:335-397` | Ja | `_exec_bash` fra ca. l. 337 | **Ja** |
| `apps/api/jarvis_api/routes/workbench.py:20-76` | Ja | l. 20-76 | **Ja**, med skærpelse (1.2) |
| `core/services/jarvisx_bridge.py` (+216-278) | Ja | `send_invoke` l. 216-283 | **Ja**, med skærpelse (1.3) |
| `core/services/agent_bridge_dispatch.py` | Ja | `dispatch_pinned` l. 55 | **Delvist** (1.4) |
| `core/services/agent_bridge.py` | Ja | hele | **Ja** |
| `apps/jarvis-desk/electron/bridge.ts` (121, 2460-2518, 2547ff, 2580ff) | Ja | se 1.5 | **Ja** |
| `core/tools/simple_tools_operator.py:54-104` | Ja | `_operator_user_id_impl` l. 54-102 | **Ja** |
| `core/tools/tool_scoping.py` (+704ff) | Ja | `OWNER_ONLY_TOOLS` l. 59, `_local_exec_var` l. 704-724 | **Ja** |
| `core/services/visible_runs.py` (623, 6938ff) | Ja | l. 623 felt, l. 6938ff re-eksport | **Delvist** (1.6) |
| `core/services/bro_broker.py` | Ja | 111 linjer | **Delvist** (1.7) |
| `apps/api/jarvis_api/routes/jarvisx_bridge.py:154-267` | Ja | WS-rute l. 162-262 | **Ja** |
| `core/tools/simple_tools.py:1165ff` | Ja | `execute_tool` l. 1165 | **Ja** |
| `core/tools/file_tools_exec.py` | Ja | read l. 253, write l. 422, edit l. 545 | **Ja** |
| `core/tools/operator_tools.py` | Ja | `_bridge_call` l. 34 | **Ja** |

### 1.1 `operator_channel.py`

Bekræftet: sessionsnøglet tilstand i `runtime_state_kv` (l. 36, 49-64), TTL 4 t (l. 39), genoprettelsesvindue 24 t (l. 44), atomisk `BEGIN IMMEDIATE` (l. 67-106), manuel lukning bevares som `open: False`, `maybe_reroute_bash` (l. 330-371), agent-værn `er_agent_koersel` (l. 218-256).

Forbehold, som opgaveteksten ikke nævner:

- `current_is_owner()` (l. 203-215) returnerer `True` for **tom** rolle. Docstringen siger «fail-CLOSED», men en ubundet kontekst tæller som owner.
- `er_agent_koersel()` returnerer `False`, hvis tjekket kaster (l. 254-256). Værnet fejler altså åbent.
- `current_session_id()` falder til `"_default"` (l. 200).
- `_koer_over_broen` (l. 280-293) kalder `execute_tool("operator_bash", {command, cwd})` **uden** `_runtime_session_id`, `_runtime_user_id`, `_runtime_tool_use_id` eller `timeout_s`. Brugeridentiteten opløses derfor via fallback-kæden (config-owner/hardcodet owner), og output kan ikke knyttes til tool-kaldet. Det er acceptabelt, så længe kanalen kun er ownerens, men er en **hård blokering for multi-user**.
- `_naaede_frem` (l. 311-321) afgør «broen virker» på, om fejlteksten indeholder `"bridge"`.

### 1.2 `workbench.py`

Open/close kræver owner via `_kraev_owner` (l. 33-36). Status (l. 59-64) har ingen owner-gate og **intet session-ejerskabstjek**.

Skærpelse: `_kraev_owner` bruger `_current_role(user_id)` fra `routes/account.py:311-319`, som returnerer `"owner"` for **tomt** user_id. Middlewaren (`middleware/jarvisx_user_routing.py`) kræver bearer-token, når `auth_required()` er sand, og fejler lukket, hvis spørgsmålet ikke kan afgøres. Er auth slået fra, bindes ingen identitet, og open/close accepteres. Uden `auth_required()` falder identiteten desuden tilbage til klientens `X-JarvisX-User`-header.

Der findes et genbrugeligt hjælpeled, `core/identity/session_access.py:114` `maa_tilgaa_session` (bruges i `chat_stream_v2.py:257-259`). Det returnerer selv `True` for tomt session-id og tom bruger, så det kan ikke bruges uændret i den nye vej.

### 1.3 `jarvisx_bridge.py`

Bekræftet: `user_id → client_id → BridgeConnection`, capabilities, correlation IDs, pending calls, output-streaming, cross-process forwarding, presence, disconnect-oprydning. `get_bridge` vælger efter capability, stabil platform og `reg_seq`. `dispatch` skifter til en anden klient ved **enhver** send-exception (ikke kun lukket socket). Kaldet er rekursivt, så antallet af forsøg er begrænset af antal klienter, ikke «kun ét ekstra», som kommentaren siger.

Mode-logikken (l. 230-281): historisk chat→code-løft for `LOCAL_EXECUTION_TOOLS` minus computer-use, og `mode = ""` ved fejl.

**Skærpelse (vigtigt):** mode kommer fra en `ContextVar` i den **afsendende** proces. `_forward_cross_process` sender kun `user_id, tool, args, timeout_s, stream_output`, og `agent_bridge_dispatch._forward` sender heller ikke mode. Det interne endpoint sætter intet scope. Efter kodelæsningen ankommer ethvert cross-process-forwardet kald derfor til Desk med tom mode, som Desk tillader. Chat-spærringen i klienten gælder dermed ikke for den vej. Ikke verificeret ved kørsel.

### 1.4 `agent_bridge_dispatch.py`

Bekræftet: ingen klient-failover, forward kun til den proces, der ifølge presence holder klienten, og forward-fejl giver `sent=None`.

Opgaveteksten har ret i bekymringen om fejlklassifikation, og den kan konkretiseres:

- L. 75-82: **enhver** exception fra `send_invoke` giver `sent=False` («intet forlod serveren»). Det omfatter `bridge_send_timeout` (`send_raw` annullerer `send_json` efter 10 s), hvor data kan være delvist eller helt afsendt. `agent_bridge._drive` (l. 302-310) genforsøger så, også for skrivende kald. Klientens ledger begrænser skaden, fordi invocation ID er det samme.
- Ingen output-streaming (`on_output` videregives ikke).
- Ingen capability-validering i selve dispatchen. Den ligger i `agent_bridge.check_client_target`.
- Beslægtet fund i `routes/jarvisx_bridge.py:105`: den interne `_on_output` tager ikke `truncated`, men `deliver_output` sender det ved afkortning. Fejlen fanges og logges på debug, så den delta går tabt.

### 1.5 Desk (`bridge.ts`)

- L. 121-124: `_LOCAL_EXECUTION_MODES = {'code', ''}`. Sand.
- Registreringen (`ws.on('open')`, ca. l. 2465-2478) sender `user_id, client: 'jarvisx-electron', version, platform, os, capabilities`. **Intet `client_id`**. Serveren falder tilbage til `client` (route l. 242). To Desk-installationer for samme bruger får samme nøgle og erstatter hinanden, med `bridge_replaced` på pending calls.
- Mode-gate ca. l. 2540-2560, `InvocationLedger` ca. l. 2575-2600, implementeret i `electron/invocationLedger.ts`.
- Ledgeren skrives synkront før handleren, køres kun når `agent_invocation.invocation_id` findes, holder højst 1.000 poster, rydder afsluttede efter 7 dage, og afkorter resultater ved 65.536 tegn. Den ligger i `~/.config/jarvisx/agent-invocations.json`.
- En ulæselig ledger giver en sentinel-post `__ulaeselig__`, men `begin()` slår kun det konkrete id op. Et tidligere set id vil derfor læses som nyt, og `status()` svarer `not_started`. Det modsiger kommentaren i `load()` og skal rettes, før ledgeren generaliseres.

Websocket-ruten (route l. 192-233): uden `auth_required()` accepteres registrering uden claims, og `user_id` tages fra beskeden. Selv med claims er `client_id` rent selvdeklareret.

### 1.6 `visible_runs.py` og Path B

L. 623 er feltet `local_tool_exec`. L. 6938ff er **ikke** selve executoren, men en re-eksport. Implementeringen ligger i:

- `core/services/simple_tool_executor.py:586ff` `_execute_local_tool_calls`
- `core/services/visible_tool_exec.py` `run_tool_batch` (annoncering og registrering)
- `core/services/local_tool_broker.py` (ventning, 300 s, proces-lokal dict)
- `apps/api/jarvis_api/routes/chat_stream_v2.py:131-139` `POST /chat/tool_results`, aktivering l. 448 (kun code-scope)

Klienten er jarvis-code, ikke Desk. Jeg fandt ingen henvisning til `local_tool_exec` eller `/chat/tool_results` i Desk-kilden. jarvis-code-repoet er ikke verificeret.

### 1.7 `bro_broker.py`

Indholdet er `switch()` (owner-skift under TOTP-override) og `summarize_tool_result_for_server()`. Jeg fandt **ingen produktionskaldere** af nogen af dem, kun `tests/test_bro_broker.py`, og ingen lytter på `bro_broker.switch_requested` ud over event-registrering. Kommentaren i `tool_scoping.py:655-658` om, at råt resultat bliver på maskinen og kun summary krydser, er derfor ikke håndhævet via dette modul. Behandl det som uforbundet, ikke som et eksisterende privatlivsværn.

---

## 2. Audit af de fire execution-veje

| | Operator-kanal | Generisk `operator_*` → `dispatch` | `dispatch_pinned` (agent) | Path B | Native server |
|---|---|---|---|---|---|
| Mål vælges af | session-flag | capability + «bedste klient» | assignment i DB | den klient, der POSTer | processen selv |
| Identitet | fallback-kæde (1.1) | fallback-kæde | DB, ingen fallback | `call_id` | ContextVar |
| Klient-erstatning | mulig | **ja** | nej | enhver med `call_id` | — |
| Invocation-record | nej | kun write/edit (`invocation_record`) | persistent + klientledger | nej | `recorded` |
| Overlever genstart | kanaltilstand | nej | ja | nej | — |
| Streaming | tabt `tool_use_id` | ja | nej | nej | ja |

Operator-kanalen er ikke en selvstændig transport. Den er en omdirigering oven på den generiske vej. Den generiske vej er derfor den, tabellen «fire veje» reelt dækker i anden kolonne.

### 2.1 Genbrug

- `dispatch_pinned` som den eneste klient-transport for bundne kørsler.
- `agent_bridge`-mønstrene: identitet fra DB, `invocation_id` før afsendelse, read/write-klasse (ukendt = write), `outcome_unknown`, reconnect-status.
- `InvocationLedger` (efter rettelsen i 1.5).
- `operator_channel`s atomiske persistens og skellet mellem lukket og udløbet.
- Native filkontrakter i `file_tools_exec.py` som reference.
- Fem-nøgle-resultatformen og `_prepare_call`/`_finalize_call`.
- `simple_tool_executor.py:145-157`: fjernelse af modelleverede `_runtime_*`.

### 2.2 Konkurrerende

- `dispatch` (failover) og `dispatch_pinned` (ingen failover).
- Operator-kanalens omdirigering og eksplicitte `operator_bash`.
- Path B og bridge-vejen: to måder at køre lokalt på.
- `_resolve_*` i `simple_tools_explore.py:55-82` med `auto`-target, der falder tilbage til `runtime`. Det er et femte targetvalg for sub-agenter.
- `operator_session_*` (`operator_bash_session.py`) ved siden af native `bash_session_*`.

### 2.3 Reelle sikkerhedshuller og svagheder

Ordnet efter, hvor hårdt de blokerer multi-user. Alle er kodefund.

**Legacy fail-open**

1. Tom rolle = owner: `tool_scoping.is_tool_allowed` (l. 1023-1038), `operator_channel.current_is_owner`, `account._current_role("")`.
2. `simple_tools.py` ca. l. 1205-1260: kast i rolleopslag giver `("", "")` = betroet. Kast i den centrale auth-sti giver `_auth_denied = False` (incident logges).
3. Trusted-folder-tjek: kast = betroet (ca. l. 1341-1352).
4. Operator-skrivning: `_exec_operator_write_file` har `except Exception: pass` om read-guarden. Edit og multi-edit rapporterer, men fortsætter.
5. `_apply_computer_use_policy` er bevidst fail-open.

**Identitetsfallback**

6. `_operator_user_id_impl`: argumenter → seneste `message_user_attribution` i sessionen → config-owner → hardcodet id.
7. `simple_tool_executor` fjerner kun `_runtime_*`. `_user_id`, `_session_id` og `_operator_workspace_root` fjernes ikke der. Sættes `_runtime_user_id` ikke (tom `current_user_id()`), vil et modelleveret `_user_id` blive læst som identitet. Skema-skyggen (`tool_execution_gateway.py`) afviser kun, når håndhævelse er slået til, og force-vejen kører den ikke. Om skemaet i praksis afviser disse nøgler, er **ikke verificeret**.
8. `maa_tilgaa_session` tillader tom bruger.

**Mode-fallback**

9. Tom mode tillades af Desk. Serveren sender tom mode ved fejl og (1.3) ved cross-process forwarding.

**Klient-erstatning**

10. `dispatch` skifter klient ved send-fejl, også for skrivende kald.
11. `get_bridge` vælger «bedste» klient pr. kald. `operator_edit_file_async` (l. 127-179) læser og skriver i to separate dispatches, der kan ramme to maskiner. Den skriver hele filen uden compare-and-swap.
12. Manglende `client_id` (1.5).

**Workspace-grænsen**

13. `_workspace_root` sendes kun for read, glob, grep og list_dir. `operator_write_file`/`operator_edit_file` på både server- og klientsiden (`bridgeFileHandlers.ts`) bruger **ingen** workspace-grænse. `operator_bash` løser `cwd` uden root (`bridge.ts:637`) og kan under alle omstændigheder nå hele brugerens konto.
14. `operatorPathPolicy.ts:19-32`: `realpath` bruges kun, hvis kandidaten findes. En ny fil under et symlinket bibliotek inde i workspace passerer. Gælder i dag kun kald med root; relevant så snart write får root.

**Path B**

15. `POST /chat/tool_results` kalder `local_tool_broker.resolve(call_id, …)` uden at tjekke session-ejerskab; `session_id` i body bruges ikke til opslaget. Global bearer-auth gælder, men en anden autentificeret bruger, der kender et `call_id`, kan levere resultatet. Hvor gætbart `call_id` er, er ikke vurderet.

**Read-before-write**

16. Operator-læsninger har egen nøgle-prefix (`read_before_write_guard.py:546-597`), så en serverlæsning åbner ikke direkte for klientskrivning. Men nøglen er `session + sti` uden enhed, og der falles tilbage til session `"default"`. En læsning på computer A tillader skrivning på computer B.

**Samtykke**

17. `_exec_operator_bash` sender altid `skip_approval=True`. Kommentaren siger, at godkendelse håndteres højere oppe; jeg har **ikke** verificeret hvor, eller om det gælder members. Members har i dag `operator_bash` i `permission_engine.py` (l. 220ff), så dette skal afklares før D.
18. `_runtime_trust_all` sættes også for autonome kørsler (`force=True`). `_sti_gate_operator` accepterer det flag, hvor native fil-tools bevidst kræver `_runtime_trust_mode` eller ejer-godkendelse (`file_tools_exec.py:381-419`). Operator-skrivning er dermed svagere gated end native.

---

## 3. Execution context-model (afsnit C)

Foreslået placering: ny fil `core/services/execution_context.py`.

```python
from dataclasses import dataclass
from enum import Enum
from typing import Literal


class TargetKind(str, Enum):
    RUNTIME = "runtime-container"
    CLIENT = "client"


@dataclass(frozen=True)
class ExecutionTarget:
    kind: TargetKind
    client_id: str = ""      # krævet hvis CLIENT, tom hvis RUNTIME

    # Wire-form: "runtime-container" | "client:<stable-client-id>"
    # Parser: genbrug agent_bridge.parse_target, men UDEN tom-streng -> container.


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    subject: str                         # verificeret JWT `sub`
    auth_method: Literal["bearer", "internal-service", "system"]
    role: Literal["owner", "member", "partner", "guest"]   # "" er ugyldig
    override_grant_id: str = ""          # TOTP-elevering, eksplicit og tidsbegrænset


@dataclass(frozen=True)
class WorkspaceIdentity:
    workspace_id: str
    kind: str                            # chat_sessions.workspace_kind
    root: str                            # kanonisk sti PÅ target-maskinen
    owner_user_id: str


@dataclass(frozen=True)
class PermissionScope:
    mode: Literal["chat", "code", "cowork"]          # "" er ugyldig
    approval: Literal["ask", "session-trust"]
    channel_grant_id: str = ""           # reference til åben operator-kanal
    plan_mode: bool = False


@dataclass(frozen=True)
class ExecutionContext:
    schema_version: int                  # 1
    principal: AuthenticatedPrincipal
    user_id: str                         # kanonisk brugeridentitet
    session_id: str                      # "" og "_default" er ugyldige
    run_id: str
    workspace: WorkspaceIdentity | None
    target: ExecutionTarget
    device_id: str                       # == target.client_id ved CLIENT
    capabilities: frozenset[str]         # annonceret ∩ tilladt
    permission: PermissionScope
    assignment_id: str = ""
    invocation_id: str = ""              # sættes pr. tool-kald via replace()
    bound_at: str = ""                   # ISO-8601

    def validate(self) -> None: ...      # kaster; ingen defaults, ingen fallback
```

### 3.1 Invarianter

1. Bygges ét sted, serverside, ved run-start. Aldrig fra værktøjsargumenter.
2. Persisteres pr. `run_id` og genindlæses ved fortsættelse, recovery og approval-genoptagelse. `visible_run_journal.py` og `visible_run_recovery_dispatcher.py` bærer allerede `local_tool_exec` og er de naturlige integrationspunkter.
3. Uforanderlig for hele turen. UI-sessionsskift ændrer intet.
4. `CLIENT` kræver: enhed registreret til `user_id`, ikke tilbagekaldt, workspace ejet af samme bruger.
5. Ethvert manglende felt giver afvisning med typet fejlkode.
6. Krydser den en procesgrænse, sendes en reference (`run_id`), som modtageren slår op. `mode` og target udledes aldrig af modtagerens ContextVars.
7. Owner-nødadgang og interne daemons får en eksplicit `auth_method="system"`-kontekst. De må ikke fortsætte med at være «tom rolle» i den nye vej.

---

## 4. Afgrænset design

### 4.1 D — multi-user operator-kanal

**Model.** Kanalen bliver en *grant*, ikke en omdirigeringsregel:

```
grant = (grant_id, user_id, session_id, device_id, workspace_id,
         opened_at, expires_at, closed_at)
```

- Nøgle: `(user_id, session_id)`. Persistens, TTL (4 t) og lukket/udløbet-skel genbruges.
- **Open** kræver: autentificeret principal, session-ejerskab (stemplet `chat_sessions.owner_user_id`, `chat_sessions.get_session_owner`), enhed ejet af brugeren, workspace-binding og eksplicit consent. Ustemplede legacy-sessioner afvises.
- **Close/status** kræver samme ejerskab. Status får gate.
- Genoprettelse efter TTL kun til **samme** `device_id`.
- Agent-kørsler arver aldrig grant. Kan det ikke afgøres, afvises kaldet i den nye vej.
- `bash` routes ud fra `ExecutionContext.target`, ikke ud fra `maybe_reroute_bash`. For et eksplicit klientbundet workspace findes ingen servergren: offline = fejl.
- Ownerens nuværende kanaladfærd (inkl. container-kørsel efter lukning og `kanal_note`) bevares for ikke-klientbundne sessioner.
- Kanalen sætter ikke `trust_all`. Destructive approval gælder uændret og skal vurderes på serveren før dispatch.

**Uden for D:** adgang til andres enheder (kræver separat delegeringsmodel), ændring af TOTP-override.

### 4.2 E — stabil enhedsidentitet

- Desk genererer ved første start et tilfældigt `device_id` og et nøglepar, gemt i app-data med OS-nøglering hvor muligt (Electron `safeStorage`). Ingen hardware-fingeraftryk.
- **Enrolment:** autentificeret kald registrerer `(user_id, device_id, public_key)` i DB. Den eksisterende QR-pairing og token-claimet `enhed` (`middleware`, `set_context(enhed=…)`) skal undersøges for genbrug først. `core/services/device_presence.py` nævner, at geninstallation giver nyt `device_id`; modulet er ikke auditeret her.
- **WS-registrering:** challenge-signatur. `client_id` uden bevis afvises for klientbundne kørsler.
- **Registry-nøgle:** `device_id`. To computere lever side om side.
- **Revocation:** DB-flag, tjekkes ved registrering **og** ved dispatch; åbne forbindelser lukkes, grants lukkes.
- **Kompatibilitet:** gamle klienter beholder nuværende adfærd på legacy-vejen, men kan ikke være target for en `ExecutionContext`.
- **Overlevelse:** reconnect, genstart og sleep bevarer id. Servergenstart bevarer registreringen i DB. Geninstallation giver ny enhed med ny consent.
- Presence skal være pr. enhed med procesrolle. I dag publiceres `process` pr. bruger, så to klienter i hver sin proces kan ikke skelnes sikkert. Det skal verificeres i `bridge_presence`, som ikke er læst i denne audit.

### 4.3 F — native tool unification

**Faktiske navne og skemaer** (`simple_tools_definitions.py`). Tabellen i opgaven holder ikke fuldt: der findes **ingen** native `grep`, `glob` eller `list_dir`, og ingen native `multi_edit`.

| Native | Argumenter | Klient | Argumenter | Paritetsgab |
|---|---|---|---|---|
| `bash` | `command` (+ påkrævet `description`) | `operator_bash` | `command, cwd, timeout_s` | persistent shell, sandkasse, egress-observation, fuld output-lagring |
| `read_file` | `path, start_line, end_line` | `operator_read_file` | `path` | linjeinterval, størrelsesgrænse, `total_lines`, store filer |
| `write_file` | `path, content` | `operator_write_file` | `path, content` | read-back, linjetal, workspace-grænse, gate-styrke (2.3 #18) |
| `edit_file` | `path, old_text, new_text, replace_all, expected_replacements` | `operator_edit_file` | `path, old_string, new_string, replace_all` | **andre argumentnavne**, `expected_replacements`, atomicitet |
| `search` | `pattern, path, glob, multiline, ignore_case` | `operator_grep` | `pattern, path, glob, case_insensitive, max_results` | `multiline`, navne, resultatform |
| `find_files` | `pattern, path` | `operator_glob` | `pattern, cwd, max_results` | navne |
| — | — | `operator_list_dir` | `path` | ingen native modpart |
| — | — | `operator_multi_edit` | `path, edits, …` | ingen native modpart fundet |

**Design.**

- De native navne og skemaer er modelkontrakten. En router vælger handler ud fra `ExecutionContext.target`. Operator-handlers bliver interne og får oversat argumenterne.
- Ny, additiv klienthandler pr. manglende egenskab (linjeinterval, atomisk edit med forventet hash, read-back). Capability-versioneret; mangler capability, afvises kaldet frem for at miste semantik.
- Read-guard, snapshots og checkpoints nøgles på `(user_id, device_id, workspace_id, kanonisk sti)`. Ingen `"default"`-fallback.
- `list_dir`: indfør som nyt native værktøj eller behold som specialværktøj. Beslutning udestår.

**Øvrige områder.**

| Område | Vurdering |
|---|---|
| Bash-sessions | `bash_session_*` (container) og `operator_session_*`/`operator_bash_session_*` (emuleret persistens) er ikke ækvivalente. Eget delspor. |
| Baggrundsprocesser | `operator_run_in_background`, `operator_bash_output`, `operator_process_*`. Shell-id skal bindes til `device_id`. |
| Checkpoints/undo | `edit_checkpoint.py` kører git på serveren, og `_exec_checkpoint` bruger `current_session_id()` i stedet for `_runtime_session_id`. Klienten har `operator_file_snapshot`/`operator_remove_file` til message-undo. Kræver eget design. |
| Git | `git_*` er server-/husets kodebase og owner-only. Forbliver serverdomæne; klient-git går gennem `bash`. |
| Dokumentværktøjer | `pdf_read`, `publish_file` m.fl. forbliver servervendte. Klientfiler kræver eksplicit upload. Ikke auditeret i dybden. |
| Forbliver serverside | hukommelse, web, Centralen, modelstyring, administration (jf. `SERVER_SIDE_I_CODE_SCOPE`) |
| Forbliver specialiserede | mus, tastatur, screenshot, vinduer, udklipsholder, browser |

**Udfasning.** Et `operator_*`-værktøj fjernes først fra modellens katalog, når paritetstests for netop det er grønne. Handlers og `execute_tool`-navne bevares for agentsystemet, force-handlers (`force_handlers.py`) og API-forbrugere. Agent-vejen kræver `operator_`-prefix (`agent_bridge.py:230`) og må ikke ændres implicit.

**Path B.** Der bygges ikke en ny vej. Anbefaling: behold Path B som jarvis-code-transport for samme `ExecutionContext` (target = den klient, der startede runnet), og læg ejerskabsbinding på `/chat/tool_results`. Sammenlægning med bridge-transporten vurderes senere.

### 4.4 G — adgangskontrol

Autorisation = funktion af `(principal, operation, target, workspace, mode, approval)`, ikke af værktøjsnavnet.

| Principal | Target | `bash`/skrivning |
|---|---|---|
| owner | runtime-container | som i dag |
| owner | egen klient | tilladt efter policy og approval |
| member/partner | runtime-container | **afvist** |
| member/partner | egen klient | tilladt efter enrolment, consent, mode og approval |
| enhver | fremmed klient | afvist (undtagen eksisterende TOTP-vej, uændret) |
| agent | kun assignmentets target | uændret kontrakt |

- `OWNER_ONLY_TOOLS` kan **ikke** blot slækkes for `bash`/`write_file`/`edit_file`. Gaten skal først kende target. Rækkefølgen er afgørende: router og target-gate før katalogændring.
- Tjek to steder: ved annoncering (kosmetisk) og ved faktisk dispatch (autoritativt), inklusive approval-genoptagelse og force-vej.
- Chat Mode B+ (`CHAT_MODE_FORBIDDEN_TOOLS`, `chat_scope_gate`) bevares. Native navne i Chat får ingen ny adgang. Bemærk, at force-vejen ikke kører `chat_scope_afvisning` (`tool_execution_gateway.py:84ff`).
- Den nye vej fejler lukket. Legacy-stierne for interne daemons ændres ikke i samme leverance.
- Stier: workspace-grænsen håndhæves på klienten med `realpath` af nærmeste eksisterende forælder, også for skrivning. For `bash` kan en cwd-grænse ikke begrænse adgangen; consent-teksten skal sige, at shell giver adgang til hele OS-brugerens konto, medmindre en sandkasse indføres.
- `skip_approval` til klienten kun, når et konkret samtykke for netop dette kald eller sessionens trust-niveau kan påvises.

Afsnit G er afbrudt (afsnit 0). Der kan være krav, som mangler her.

---

## 5. Acceptkriterier (udledt af A–G, skal holdes op mod originalen)

- Member får aldrig serverkommando, uanset navn, fejl eller reconnect.
- Manglende identitet, mode, scope eller enhed giver afvisning.
- To computere for samme bruger er online samtidigt.
- En kørsel bundet til A når aldrig B.
- Uvist udfald af skrivning genudføres ikke blindt.
- Læsning på server eller enhed A giver ikke skriveret på enhed B.
- Owner-, agent-, Chat- og autonomi-adfærd er uændret.

Hvert kriterium skal have en test, der fejler, når værnet slås fra.

---

## 6. Delspor-plan

«Mandat» betyder udtrykkelig menneskelig godkendelse før påbegyndelse. Opgaven kræver selv dækkende mandat for alt ud over audit og design, så **ingen** spor må startes på grundlag af dette dokument alene. Kolonnen angiver, hvor der kræves en *selvstændig* beslutning ud over et generelt implementeringsmandat.

| # | Delspor | Afhænger af | Kan leveres alene | Selvstændigt mandat |
|---|---|---|---|---|
| 0 | Hent opgavetekstens hale; genvurdér dokumentet | — | ja | ejeren skal levere/bekræfte |
| 1 | Lukning af konkrete fund: mode over procesgrænse (9), ejerskab på `tool_results` (15), `sent`-klassifikation (1.4), `truncated`-signatur, ledger-sentinel (1.5) | — | ja, hver for sig | nej, men mode-rettelsen **ja**: den kan afbryde autonome kald, der i dag lykkes netop pga. tom mode |
| 2 | Workspace-grænse for write/edit og `realpath`-rettelse (13, 14) | — | ja | **ja**: ændrer ownerens nuværende rækkevidde, hvis root pålægges |
| 3 | Enhedsidentitet (E): `client_id`, enrolment, revocation | — | ja | **ja**: ny auth-flade og Desk-release |
| 4 | `ExecutionContext` i skygge (bygges, logges, håndhæves ikke) | 3 for klientfelter | ja | nej |
| 5 | Pinned transport for interaktive kørsler: streaming, invocation-record, ledger | 3, 4 | ja | nej, så længe agentkontrakten er urørt |
| 6 | Håndhævelse fail-closed på den nye vej (G) | 4, 5 | nej | **ja** |
| 7 | Multi-user kanal (D) | 3, 5, 6 | nej | **ja**: giver andre brugere stående shell-adgang; consent- og approval-politik skal besluttes |
| 8 | Funktionel paritet: read → search/find → write/edit → bash (F) | 5 | pr. værktøj | nej for klienthandlers; **ja** for ændret katalog/scope |
| 9 | Fjern `operator_*`-dubletter fra katalog | 6, 8 | pr. værktøj | **ja** |
| 10 | Sessions, baggrundsprocesser, checkpoints/undo | 5, 8 | ja | nej |
| 11 | Path B-konsolidering | 4 | ja | **ja** (arkitekturvalg) |

**Anbefalet rækkefølge:** 0 → 1 → 3 → 4 → 5 → 2 → 8 (kun læsning) → 6 → 7 → 8 (skrivning) → 9 → 10 → 11.

**Boy Scout-reglen:** `visible_runs.py`, `simple_tools.py` og `simple_tools_web.py` er over 2.000 linjer. Spor, der ændrer logik dér, skal først udskille en enhed.

### 6.1 Beslutninger, der udestår hos ejeren

1. Må members have `bash` på egen computer, og med hvilken approval-politik?
2. Skal shell sandkasses på klienten, eller accepteres fuld brugeradgang med tydeligt samtykke?
3. Skal ownerens eksisterende kanal beholde container-fallback efter lukning/udløb for ikke-klientbundne sessioner? (Designet antager ja.)
4. Native `list_dir`/`multi_edit`: indføres eller ej?
5. Hvad sker der med `bro_broker.summarize_tool_result_for_server`: skal klientresultater faktisk filtreres, eller skal påstanden i `tool_scoping.py` fjernes?

### 6.2 Ikke verificeret

- Opgavetekstens hale (afsnit 0).
- Al runtime-adfærd; ingen tests eller kald er kørt.
- `bridge_presence`, `device_presence`, `chat_scope_gate`, `computer_use_samtykke`, `force_handlers` ud over bash/operator, dokumentværktøjer og jarvis-code-klienten.
- Hvor approval for `operator_bash` håndhæves (2.3 #17).
- Om skema-validering stopper modelleverede `_user_id` (2.3 #7).
