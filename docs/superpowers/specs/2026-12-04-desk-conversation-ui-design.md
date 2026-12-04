# Desk Conversation UI Design System — kortlægning og delspor-plan

**Dato:** 2026-12-04  
**Kortlagt HEAD:** `572d57c181e1367e8ad8f1be0ecbde1cfd635347`  
**Henvisningsrevision:** `0f0e63c0d82109b331f4e62fc1e999ac95f383db`

## Formål og evidensgrænse

Dette dokument revaliderer den eksisterende Desk-implementering og afgrænser fire delspor uden at ændre produktkode:

- A — local-first paste-store;
- B — Conversation UI Design System og paste-komponent;
- C — ikonografi, Code Mode-header og Saved Rail;
- D — upload-performance og ClamAV.

Kortlægningen bygger på den aktuelle worktree, `rg`, `git diff 0f0e63c0d821..HEAD` og målrettede runtime-målinger. Den fulde `side-cd9ed91ae7`-post lå ifølge mandatet i runtime-filen `~/.jarvis-v2/state/side_tasks.json`, men runtime-grænsen for denne opgave tillader kun læsning inden for worktree-roden, og der findes ingen `side_tasks.json` i worktree'en. Derfor er pixelværdier eller navne, som kun måtte stå i det eksterne prompt-felt, ikke opfundet her. De fire delspor og leverancekravene ovenfor er fuldt kortlagt.

## 1. Revalidering mod aktuel HEAD

Henvisningsrevisionen findes stadig som commit. Filstierne nedenfor er målt, ikke udledt fra gamle linjenumre.

| Henvisning/område | Aktuel status | Konsekvens |
|---|---|---|
| `apps/jarvis-desk/src/components/shell/Composer.tsx` | Findes og er byte-logisk uændret siden referencecommitten | Funktionerne omkring pending pastes og upload kan stadig findes, men filen er nu 1.078 linjer; integration bør være lille og målrettet. |
| `apps/jarvis-desk/src/lib/pasteStore.ts` | Findes og er uændret | Tærskler, feature-flag samt `savePaste()`/`getPaste()` holder. Kommentaren siger både “default OFF” og “Default ON”; koden er default **ON** (`!== '0'`). |
| `apps/jarvis-desk/src/lib/pasteSegments.ts` | Findes og er uændret | Referenceparseren er fortsat den aktive renderer-kontrakt. |
| `apps/jarvis-desk/src/components/rich/PasteReferenceChip.tsx` | Findes og er uændret | Lazy server-GET-komponenten findes allerede; “byg paste-komponenten” kan derfor ikke behandles som greenfield. |
| `apps/jarvis-desk/src/components/rich/MessageRow.tsx` | Findes og er uændret | Brugerbeskeder opdeles allerede med `splitPasteSegments()` og renderer `PasteReferenceChip`. |
| `apps/jarvis-desk/src/components/chat/MessageRail.tsx` og `src/styles/message-rail.css` | Findes og er uændrede | Saved Rail-komponenten og dens isolerede stylesheet holder stadig. |
| `apps/jarvis-desk/src/lib/railAnkre.ts` og `src/lib/useRailAnkre.ts` | Findes; fælles kontrakt for Chat og Code | Railen viser korte sessioners ture, lange sessioners kapitler, komprimeringer og pins. Det er eksisterende adfærd, ikke et nyt designkrav. |
| `apps/jarvis-desk/src/views/ChatView.tsx` | Findes, men er ændret væsentligt siden referencecommitten | Gamle linjenumre og layoutantagelser er forældede. Den aktuelle fil er 1.522 linjer og bruger nu `DeskDock`, fem/panel-menu-indgange og fælles rail-hook. |
| `apps/jarvis-desk/src/views/CodeView.tsx` | Findes, men er ændret væsentligt siden referencecommitten | Gamle headerbeskrivelser er forældede. Den aktuelle fil er 1.591 linjer; headeren viser Miljø → Terminal → Ændringer → Browser → Filer og lægger resten i `HeaderMere`. |
| `apps/jarvis-desk/src/styles/app.css` | Findes, men er ændret med 161 linjer siden referencecommitten | Gamle linjenumre er forældede. Filen er nu 6.164 linjer og må ikke modtage Conversation UI-regler; nye regler skal ligge i fokuserede stylesheets. |
| `apps/api/jarvis_api/routes/attachments.py` | Findes og er ændret siden referencecommitten | Scan-call-sitet holder, men linjenumre er flyttet. Ændringen siden referencen vedrører billedloft/diskoptælling, ikke asynkron scanning. |
| `core/services/malware_scan.py` og `core/services/upload_sandbox.py` | Findes og er uændrede | Den synkrone `subprocess.run()` og den synkrone `scan_tree()` holder præcis som ved referencen. |

Særligt for delspor C er referencebilledet derfor gammelt: siden `0f0e63c0d821` er blandt andet `DeskDock.tsx`, `FilesPanel.tsx`, `TerminalPanel.tsx`, `ShareDialog.tsx` og `VisningVaelger.tsx` kommet til, og både `HeaderMere.tsx`, `ChatView.tsx` og `CodeView.tsx` er ændret. En plan, der placerer nye top-headerknapper ud fra den gamle revision, vil kollidere med den nuværende fem-knapsregel.

## 2. Delspor A — local-first paste-store

### Det findes allerede

**Backend**

- `core/services/paste_store.py`
  - `save_paste()` laver hash-baseret, idempotent lagring;
  - `get_paste()` håndhæver bruger-scope og dekrypterer member-data;
  - `build_paste_reference()` og `parse_paste_reference()` ejer formatet `[paste:<id> +N linjer]`;
  - `expand_paste_references()`/`project_paste_for_model()` giver modellen fuld tekst;
  - `cleanup_old_pastes()` har en 30-dages best-effort retentionsti.
- `apps/api/jarvis_api/routes/paste.py`
  - `POST /paste` gemmer teksten;
  - `GET /paste/{paste_id}` lazy-resolver den.
- `apps/api/jarvis_api/routes/chat.py` og `chat_stream_v2.py` ekspanderer referencen til modelinput.

**Desk**

- `apps/jarvis-desk/src/lib/pasteStore.ts` ejer tærsklerne (>20 linjer eller >2.000 tegn), referenceformatet og server-API-kaldene.
- `Composer.tsx::onInputPaste()` holder store pastes i React-state som `pendingPastes`.
- `Composer.tsx::doSend()` POSTer alle pending pastes og falder tilbage til fuld tekst, hvis et POST fejler.
- `pasteSegments.ts`, `MessageRow.tsx` og `PasteReferenceChip.tsx` renderer og lazy-henter serverreferencer.
- Dækkende udgangspunkter findes i `tests/test_paste_store.py`, `tests/api/test_paste_routes.py`, `src/lib/pasteStore.test.ts` og `src/lib/pasteSegments.test.ts`.

### Det mangler

Der findes ingen `indexedDB`, `IDBDatabase`, Dexie eller anden lokal blob-store i Desk. “Local-first” er derfor ikke landet: før send findes en stor paste kun i komponentens RAM, og efter send kræver udfoldning `GET /paste/{id}`. Reload/crash før POST mister den pending paste; offline send kan kun falde tilbage til at lægge hele teksten i beskeden.

Der mangler også en eksplicit livscyklus for `local → syncing → synced → failed`, oprydning af lokale blobs efter kvitteret serverlagring og en lokal resolver, som prøves før netværket. Feature-flag-kommentaren skal rettes, fordi koden er default ON.

### Afgrænset design

Opret et rent lagerlag i nye filer, før Composer røres:

- `apps/jarvis-desk/src/lib/localPasteStore.ts` — IndexedDB-adapter med `putLocalPaste`, `getLocalPaste`, `markPasteSynced`, `deleteLocalPaste` og bounded cleanup;
- `apps/jarvis-desk/src/lib/localPasteStore.test.ts` — idempotens, reload, isolation, quota-/IDB-fejl og cleanup;
- `apps/jarvis-desk/src/lib/pasteResolution.ts` — én resolver: lokal tekst først, derefter `GET /paste/{id}`;
- `apps/jarvis-desk/src/lib/pasteResolution.test.ts` — local-hit, server-fallback og begge-fejler.

Først derefter integreres den i `Composer.tsx`, `pasteStore.ts` og den nye paste-komponent fra delspor B. Referencen på serveren skal forblive den kanoniske beskedværdi; den lokale post er cache/durability før og under synkronisering, ikke en ny sandhed om chat-historikken.

## 3. Delspor B — Conversation UI Design System og paste-komponent

### Det findes allerede

- Tema-tokens ligger i `apps/jarvis-desk/src/styles/tokens.css` og valideres i `tokens.test.ts`.
- Samtaleelementer er spredt mellem `components/rich/MessageRow.tsx`, `components/shell/Composer.tsx`, `components/rich/PasteReferenceChip.tsx`, `components/rich/AttachmentBlock.tsx`, `styles/app.css`, `styles/raekkevisning.css` og `styles/message-rail.css`.
- Paste-komponenten har allerede loading, error, collapse/expand og lazy server-resolve, men den er kun en lille chip + `<pre>` og ejer ikke local-first-tilstand.
- Composerens pending paste genbruger den generiske `.attach-chip`, så paste og attachment har samme visuelle form uden en eksplicit fælles komponentkontrakt.

### Det mangler

Der findes intet navngivet Conversation UI-lag, ingen fælles `IconButton`/surface-kontrakt og ingen fokuseret conversation-stylesheet. `rg` finder 107 TSX-filer med direkte `lucide-react`-imports. Paste-regler ligger fortsat i den 6.164 linjer store `app.css`, selv om Message Rail allerede er splittet ud.

Paste-visningen mangler en samlet state-kontrakt for pending, syncing, synced, expandable, unavailable og removable. Den mangler keyboard-/ARIA-kontrakt for den udfoldelige region, og den kan ikke vise lokalt indhold uden netværk.

### Afgrænset design

Tilføj et lille, samtalespecifikt lag — ikke et app-wide redesign:

- `apps/jarvis-desk/src/components/conversation/ConversationIcon.tsx` — semantiske navne og faste størrelser, implementeret med Lucide;
- `apps/jarvis-desk/src/components/conversation/ConversationIconButton.tsx` — label, pressed/disabled/loading og fokuskontrakt;
- `apps/jarvis-desk/src/components/conversation/PasteCard.tsx` — én komponent for pending og persisterede pastes;
- `apps/jarvis-desk/src/components/conversation/PasteCard.test.tsx` — alle tilstande samt keyboard/ARIA;
- `apps/jarvis-desk/src/styles/conversation-ui.css` — kun conversation-primitives; paste-regler flyttes hertil fra `app.css` i samme ændring.

`PasteReferenceChip.tsx` kan midlertidigt blive en kompatibilitets-wrapper/re-export af `PasteCard`, så `MessageRow.tsx` ikke skal omlægges samtidigt. `Composer.tsx` skal til sidst bruge samme komponent med `variant="pending"`; det er integrationspunktet med delspor A.

Ikke-mål: ny transcript-arkitektur, nye globale farvetokens eller ændring af Chat/Code-layout.

## 4. Delspor C — ikonografi, Code Mode-header og Saved Rail

### Det findes allerede

- Ikoner kommer primært fra Lucide, men importeres direkte i hver komponent.
- Den aktuelle Code-header i `CodeView.tsx` har fem synlige panelknapper i fast rækkefølge: Miljø, Terminal, Ændringer, Browser, Filer. `HeaderMere.tsx` ejer Tasks, Baggrundsjob, Desktop, figur, Agenter, Usages, Preview og Share.
- Headerens aktive tilstande er allerede tilgængelige via `aria-label`, `title` og `.active`.
- Saved Rail er allerede delt af Chat og Code via `useRailAnkre()` og `MessageRail`.
- `railAnkre.ts` har en klar informationsregel: korte sessioner viser ture; lange viser serverkapitler; komprimeringer og bruger-pins bevares.
- `MessageRail.test.tsx`, `MessageRail.anchors.test.tsx`, `railAnkre.test.ts`/relaterede lib-tests og `tokens.test.ts` dækker store dele af kontrakten.

### Det mangler

Der er ingen central semantisk ikonmappe, så samme betydning kan få forskellige Lucide-ikoner/størrelser. Headerknapperne bruger rå `<button className="panel-toggle">`, mens menuen har en separat ikonbeholder. Det gør størrelse, stroke, hover, pressed og fokus til lokale CSS-aftaler.

Saved Rail har en god datamodel, men det visuelle ikon- og interaktionssprog er ikke bundet til header/composer-systemet. Bookmark/Pin bruges kun i hoverkortet; rækkerne kommunikerer ellers type via stregbredde/farve. Ændringer må bevare den eksisterende regel om ingen rød rail og ord-baseret fejltekst.

### Afgrænset design

- Brug Conversation-komponenterne fra delspor B som fundament, men hold C's produktfiler adskilt.
- Tilpas `HeaderMere.tsx` og headerblokken i `CodeView.tsx` til semantiske icon-buttons uden at ændre de fem synlige funktioner eller deres rækkefølge.
- Tilpas `MessageRail.tsx` og `message-rail.css` til samme ikon-/fokusmål, men bevar `RailAnchor`, `bygRailAnkre()` og scrolladfærden.
- Ændr kun `ChatView.tsx`, hvis railens props ændres; ellers skal den forblive urørt.
- Målrettede tests: `HeaderMere.test.tsx`, `CodeView.test.tsx`, `MessageRail.test.tsx`, `MessageRail.anchors.test.tsx` og relevante assertions i `tokens.test.ts`.

Den aktuelle header er den autoritative baseline. Et visuelt krav fra referencecommitten skal først oversættes til den nuværende `DeskDock`/fem-knapsstruktur; det må ikke genindføre den gamle brede række.

## 5. Delspor D — upload-performance og ClamAV

### Det findes allerede

- `apps/jarvis-desk/src/lib/api.ts::uploadAttachment()` bruger `fetch` + `FormData`, men har ingen progress-callback eller abort-signal.
- `Composer.tsx` har per-fil `uploading/error`, preview samt “vent-og-send”, så beskeden ikke sendes før uploaden er færdig.
- `attachments.py::upload_attachment()`:
  - læser hele filen med `await file.read()` op til 200 MB;
  - skriver den med synkron `Path.write_bytes()`;
  - kalder synkront `check_upload()`;
  - udpakker og genscanner arkiver synkront;
  - bruger fail-closed for arkiv/eksekverbart og synlig fail-open for øvrige filer.
- `malware_scan.py::scan_file()` kalder `subprocess.run(..., timeout=30)`.
- Målrettede tests findes i `ComposerUpload.test.tsx`, `tests/test_attachments_api.py`, `tests/test_attachments_scan_fail_open.py`, `tests/test_malware_scan.py` og `tests/test_upload_sandbox.py`.

### Målt observation: scanningen blokerer event-loopet

På denne worktree/maskine er `/usr/bin/clamscan` version `1.5.4/28163`. En harmløs 26-byte fil blev scannet ved at kalde den rigtige `core.services.malware_scan.scan_file()` inde i et asyncio-loop, samtidig med en ticker der sov 10 ms ad gangen:

```text
status=clean scan_elapsed=8.5066s max_event_loop_gap=8.5168s ticks=6
```

En kontrolmåling gennem `upload_attachment()` med en 250 ms instrumenteret `check_upload()` gav `route_elapsed=0.2505s` og `max_event_loop_gap=0.2557s`; uden forsinkelsen var maksimum 0.0086s. Det er derfor ikke kun en langsom ekstern proces: den kaldes synkront fra den async route og stopper event-loopet, mens den kører. Den konkrete 8,5 s latenstid er maskin-/signaturdatabaseafhængig; blokeringen er strukturel.

### Afgrænset design

Første performanceændring bør være server-side og bevare sikkerhedspolitikken:

- kør `check_upload()` via `await asyncio.to_thread(...)` i `upload_attachment()`;
- kør arkivets `safe_extract()`/`scan_tree()` uden for event-loopet eller split dem i eksplicitte worker-funktioner;
- stream uploaden til disk i bounded chunks i stedet for `await file.read()` + én 200 MB byte-streng;
- flyt store synkrone filoperationer væk fra loopet;
- bevar scanning før success-response og samme fail-open/fail-closed-verdict.

Klient-progress er et separat trin: udvid `uploadAttachment()` med progress + `AbortSignal` (XHR eller en dokumenteret upload-adapter) og lad `Composer.tsx` vise procent/annullering. Den må ikke blandes sammen med sikkerhedsændringen i samme review.

Acceptance for servertrinnet: to samtidige requests skal fortsat kunne betjene en 10 ms ticker/health-request, mens scannerstubben blokerer sin workertråd; infected, unavailable, timeout og arkivscan skal beholde nuværende HTTP-politik.

## 6. Parallelisering og serialisering

### Sikker første parallelbølge

Disse enheder kan udvikles parallelt, hvis fil-ejerskabet holdes præcist:

1. **A-lagerkerne** — kun nye `localPasteStore.ts/.test.ts` og `pasteResolution.ts/.test.ts`.
2. **C-header/rail-kortlægning og implementation** — `CodeView.tsx`, `HeaderMere.tsx`, deres tests, `MessageRail.tsx`, `message-rail.css` og rail-tests. Ingen Composer/MessageRow/paste-filer.
3. **D-server-sikkerhed/performance** — `attachments.py`, eventuelt et nyt fokuseret upload-worker-modul, samt de målrettede Python-tests. Ingen Desk-filer i første trin.

De tre grupper rører ingen fælles produktfil.

### Skal serialiseres

1. **B-fundament før C's ikon-migrering.** `ConversationIcon` og `ConversationIconButton` skal have stabil API/test først; derefter må C importere dem. C kan forberede tests parallelt, men ikke opfinde et andet ikon-API.
2. **A-lagerkerne før B/A-integration.** `Composer.tsx` og paste-komponenten er fælles integrationspunkter. Kun én delgren må ændre `Composer.tsx`, `pasteStore.ts`, `PasteReferenceChip.tsx`/`PasteCard.tsx` og `MessageRow.tsx` ad gangen.
3. **D-server før D-klient-progress.** Først fjernes event-loop-blokeringen og politikken regressionstestes; derefter ændres `api.ts::uploadAttachment()` og `Composer.tsx`. Ellers overlapper D-klienten med A/B i `Composer.tsx`.
4. **`app.css`-udtræk er én ejet ændring.** Filen er over Boy Scout-grænsen. Paste-reglerne skal først flyttes til `conversation-ui.css`; der må ikke samtidig landes andre globale stilændringer. C skal fortsat eje `message-rail.css` og ikke bruge `app.css`.
5. **ChatView/CodeView-layoutændringer må ikke blandes.** C må ændre Code-headeren; Saved Rail bør ændres i komponenten uden at røre begge views. Hvis props tvinger view-ændringer, land Code først, kør målrettede tests, og portér derefter den identiske kontrakt til Chat.

### Anbefalet rækkefølge

1. Land B's rene Conversation-primitives og CSS-udtræk uden adfærdsændring.
2. Parallelt: A's lokale lagerkerne, C's header/rail-migrering og D's server-side event-loop-fix.
3. Land A+B paste-integrationen i Composer/MessageRow.
4. Land D's klient-progress efter Composer-integrationen, så upload- og paste-state ikke flettes samtidigt.
5. Visuel verifikation af Chat og Code ved de eksisterende Desk-harnesses; kun de berørte Vitest/Pytest-filer, aldrig fuld suite.

## 7. Berørte verifikationer (senere implementation)

Kør kun målrettet:

```bash
cd apps/jarvis-desk
npx vitest run \
  src/lib/localPasteStore.test.ts \
  src/lib/pasteResolution.test.ts \
  src/lib/pasteStore.test.ts \
  src/lib/pasteSegments.test.ts \
  src/components/conversation/PasteCard.test.tsx \
  src/components/shell/ComposerUpload.test.tsx \
  src/components/shell/HeaderMere.test.tsx \
  src/components/chat/MessageRail.test.tsx \
  src/components/chat/MessageRail.anchors.test.tsx \
  src/views/CodeView.test.tsx
```

```bash
pytest -q \
  tests/test_paste_store.py \
  tests/api/test_paste_routes.py \
  tests/test_malware_scan.py \
  tests/test_attachments_api.py \
  tests/test_attachments_scan_fail_open.py \
  tests/test_upload_sandbox.py
```

Filnavne for nye tests er designmål; de eksisterende teststier ovenfor er verificeret i HEAD.

## Konklusion

De forældede henvisninger er primært linje-/layoutantagelser i `ChatView.tsx`, `CodeView.tsx`, `app.css` og `attachments.py`; filerne findes, men er ændret siden `0f0e63c0d821`. Paste-store, paste-rendering, Saved Rail og ClamAV-wrapperen findes fortsat på de angivne stier og er uændrede. A's rene lagerkerne, C's header/rail og D's serverdel kan køre parallelt med eksklusivt filejerskab; Composer-båret A/B-integration og D's klient-progress skal serialiseres. ClamAV blev målt til at blokere event-loopet i 8,5168 s under en faktisk 8,5066 s scan på denne maskine.
