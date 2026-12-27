# Jarvis Companion — paritet-matrix (første milepæl)

Reference: `jarvis-companion-v1.html`, 27.281 bytes,
SHA256 `e901cc1266ec19a8426d174c747134c656b740103a5fe5078b0b17611723ca86`
(Bjørns upload 27/12-2026). Base: main `ab943e5b0`.

**Ordlyd (Jarvis' bekymring 27/12-2026, Bjørns ja: «det er hans app»):**
paritet hvor det er relevant — ikke 1:1. Mobil og Desk er ikke samme
skærm; hver flade beholder det, den er bedst til (mobil: push, sanser,
lokation; Desk: delt browser, draft pr. flade). "1:1" bruges ikke som
krav eller løfte i denne PR.
Ingen merge/deploy/flag i denne PR.

| Funktion | Mobil APK | Desk | PWA | Status |
|---|---|---|---|---|
| Composer-overlap (aktiv runde-linje synlig ved udfoldning) | Rettet: målt composer-højde → `bottomInset` (`composerClearance.ts` + test) | Ikke relevant (fast composer) | Ikke relevant | ✅ denne PR |
| Companion-hilsen (venstrestillet, mint #84ecd0, presence) | `GreetingHero` restylet efter demo | Venstrestillet mint-streg, chips | Deler Desk-view | ✅ spor A; CI/visuel verifikation udestår |
| Chat/Code adskilt, kladder | Draft pr. session: ren tekst gemmes (debounced) i det krypterede lager, gendannes ved session-skift, ryddes ved send | Draft pr. flade | Som Desk | ✅ spor B; live på telefon umålt |
| Render-ACK | `RenderAckCoordinator`: tilbud via stream, span-attribution kun ved entydigt bevis (én tekstblok + entydig fence), ellers ingen kvittering | `RenderAckCoordinator` | Uverificeret | ✅ spor B; live ACK umålt |
| Mermaid | `MermaidBlock`: server-PNG via `POST /api/mermaid/render`, CodeBlock-fallback | `MermaidBlock` (klient-SVG) | Som Desk | ✅ spor C; gantt-kolonner renses begge steder |
| Delt browser | `BrowserPanel` mod `/ws/browser` (tryk=klik, træk=rul, faner/URL/tekst) | Ægte delt browser (WebContentsView) | CDP-screencast, owner-only | ✅ spor C; owner-only håndhæves server-side, ingen zoom/markering på mobil |
| Tanker/initiativ | `offer_thought` uden produktions-kalder; push går udenom grænser | — | — | ⚠️ kobles via Inbox, ikke replay af tilbageholdte tanker |
| Mail-vigtighed | Motor server-side (`inbox_importance`), ingen mobil-overflade | Inbox under opbygning | Som Desk | ⚠️ mandat + overflade mangler |
| Sansernes Arkiv / hukommelse | Findes, auth-gated husstand | — | — | ✅ mobil foran |
| Push med handlinger | FCM + Notifee, Direct Reply, godkend/afvis | — | Web-push | ✅ mobil foran |

Åbne forskelle meldes her, ikke skjules. Næste trin efter Bjørns review:
Spor B bygget lokalt efter Bjørns ja 27/12 18:20. Push/merge/deploy kræver nyt ja. Live-verifikation på telefon + CI udestår.

## Jarvis' bekymringer anvendt (27/12-2026)

1. **Ordet 1:1** — fjernet som krav; se ordlyd ovenfor.
2. **Intet målt live** — sandt. Kode + unit-tests + CI 8/8 er ikke
   live-bevis. Live-testplan nedenfor; intet kaldes færdigt før den.
3. **Delt browser er største nye flade** — telefon styrer browseren på
   CheifOne. Owner-only håndhæves server-side (`/ws/browser`), men vejen
   er ny og ikke live-prøvet. Testes sidst i planen, med stop-kriterium.
4. **Hilsen-random** — afklaret: deterministisk seed pr. dag +
   tidsbucket i begge GreetingHero. Samme hilsen ved genåbning samme
   aften; variation fra dag til dag. Ikke ny ved hvert mount.

## Live-testplan (før merge/deploy-beslutning tages som live)

Forudsætning: Bjørns ja til merge + deploy + ny APK. Hvert trin meldes
som målt/ikke-målt; fejl stopper næste trin, ikke hele planen.

1. **APK på Bjørns telefon** — installér, åbn tom chat: hilsen
   venstrestillet, mint, presence ærlig (unknown lyver ikke grønt).
   Luk/åbn igen samme aften: samme hilsen-linje.
2. **Composer** — fold ud mens aktiv runde kører: runde-linjen synlig,
   ikke bag composer. Tastatur op/ned.
3. **Draft** — skriv kladde, skift session, tilbage: kladde gendannet.
   Send: kladde ryddet. Paste-dokument overskrives ikke af ren tekst.
4. **Mermaid** — gantt med kolonner i titler på mobil + Desk: tegnes,
   ikke rå CodeBlock. Fejltilfælde falder tilbage til CodeBlock.
5. **Render-ACK** — flade i svar på telefon: server logger
   offer → rendered med klient/fladetype. Tvetydig span: ingen ACK.
6. **Desk/PWA-hilsen** — samme ordlyd/seed-regel; PWA deler Desk-view.
7. **Delt browser (sidst, størst flade)** — mobil åbner BrowserPanel,
   tryk=klik, træk=rul, fane/URL/tekst. Ikke-ejer afvises server-side.
   Stop-kriterium: enhver adgang uden owner-token = stop + rapport.
8. **Regression** — push med handlinger, Sansernes Arkiv-gate og
   lokation uændret efter APK-opdatering.

## Mermaid P1-grænse (27/12-2026, Bjørns ja)

Server-Mermaid holdes bag én facade for API + tool:

- HTML-scriptdata escapes (`<`, `>`, `&`), CSP med hash for data-script,
  titel afkodes præcis én gang, resultat/SVG/PNG valideres strengt.
- Begge Chromium-stadier kræver bwrap uden netværk, clearenv, frisk
  profil/tmpfs, read-only assets, Chromium-sandbox og systemd-scope
  (TasksMax=128, MemoryMax=768M, CPUQuota=200%, swap=0).
  Kan grænsen ikke etableres: `503 renderer_unavailable`, ingen
  `--no-sandbox`-fallback.
- Host-global admission: 2 jobs, 1 pr. principal, kø=0, `429` +
  `Retry-After`. Principal-scopet cache/singleflight deler også fejl.
- Én 20 s deadline + 2 s cleanup; body/kilde/SVG/stdout/stderr/PNG er
  bundne før/under produktion.
- Mobilcache er backend/konto/epoch-scopet, byte-bundet, aborterer ved
  reset og negative-cacher kun deterministisk 422 kort.

**Ikke live-bevis endnu:** ægte pinned Chromium+Mermaid i bwrap/cgroup,
egress/canary, foreignObject-labels og cleanup skal måles i isoleret
staging før merge/deploy/aktivering. Unit/CI-grønt er ikke den måling.

### Staging-plan for readiness/renderer (fund 4, Codex 28/12)

Readiness `true` er ikke bevis: proben kører kun `true`, og et simpelt
flowchart gav `renderer_unavailable` lokalt. Før merge/aktivering måles
i isoleret staging (ikke CT105-produktion, ingen rigtige tokens/data):

1. Pinned Chromium+Mermaid-assets med hashes som i readiness; syntetisk
   auth-principal, eget lock-dir og jobdir.
2. Begge stadier ægte: SVG-render + PNG-rasterisering af flowchart,
   gantt (HH:mm) og foreignObject-labels; PNG-signatur/dimensioner.
3. Sandbox-bevis: bwrap uden netværk (egress/canary fejler), clearenv,
   read-only assets, Chromium-sandbox uden `--no-sandbox`, cgroup-
   grænser (TasksMax/MemoryMax/CPUQuota/swap=0) observeret under job.
4. Fejlveje: ugyldig kilde=422, admission 429, timeout/cancel reaper
   børn og rydder jobdir, readiness=false når asset/hash mangler.
5. Oprydning: ingen orphan-processer/filer efter succes, fejl, timeout
   og disconnect; metadata-only events uden kildetekst.
6. Gate: alle punkter målt grønne på samme SHA som merge-kandidaten;
   ellers holdes serverintegration slukket (`503`, ingen fallback).
