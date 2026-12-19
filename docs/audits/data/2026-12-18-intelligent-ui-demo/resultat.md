# Intelligent UI — demovideo af SYNTETISK fixture (2026-12-18)

**Kandidat:** `integrat/intelligent-ui-kandidat` @ `b70ad75956e7a43853b8823e03b8695d818b7dca`
(`git ls-remote origin` gav samme hash før start). Worktree-grenen `agent/asg-b2dc03602fde48d6` blev nulstillet til denne SHA; intet er committet.

## ÆRLIG MÆRKNING
Videoen viser **den syntetiske browser-fixture**, ikke en kørende model. Bag UI'et ligger en HTTP-stub (`provider.py`)
der sender den faste tekst "Fixture answer." og ét `jarvis-ui`-stats-kort ("Fixture total: 42"). Der er ingen rigtig model,
ingen produktions-DB (syntetisk DB i `/sandbox/home`), intet netværk (`unshare --net` + bwrap). Hver frame har en rød
banner nederst: "SYNTETISK FIXTURE bag HTTP-stub — INGEN rigtig model, ingen produktions-DB" + aktuel scene.
Det er derfor **ikke** "den kørende kandidat" i produktion — kun kandidatens Desk web-bundle + API-kode mod en stub.
Ingen mockup, ingen animation, ingen klipning; kun to rå Playwright-optagelser sat efter hinanden (ffmpeg concat, VP9 re-encode).

## Video
- `docs/audits/data/2026-12-18-intelligent-ui-demo/intelligent-ui-fixture-demo.webm` — VP9, 1100x900, **118,8 s**, 1,3 MB
- Råoptagelser: `dele/chat.webm` (48,6 s), `dele/code.webm` (70,2 s), scene-logs `dele/*-scenes.json`, `dele/browser-result.json`, SSE-wire `dele/*-stream.txt`, stills.
- `publish_file` er ikke blandt mine værktøjer; filen ligger i worktree'en (absolut sti: `<worktree>/docs/audits/data/2026-12-18-intelligent-ui-demo/intelligent-ui-fixture-demo.webm`).
  Rå køremappe (ikke vedvarende): `/tmp/iu-demo-runs/normal`.

## Scener (tidsstempel i den samlede video; ±~0,5 s, målt fra sidens oprettelse)
| Tid | Scene |
|---|---|
| 0:05 | CHAT MODE — UI indlæst (Desk web-dist fra kandidaten) |
| 0:09 | bruger skriver "Vis den syntetiske chat-fixture." |
| 0:12 | Send → stub streamer svar → flade frigives |
| 0:26 | flade (stats-kort) synlig efter stream |
| 0:31 | RELOAD |
| 0:44 | efter reload: indhold bevaret fra historik (svar + kort) |
| 0:57 | CODE MODE — UI indlæst (Code-session "Synthetic Code", ekstra Code-værktøjslinje) |
| 1:03 | bruger sender |
| 1:06 | stream → flade |
| 1:20 | flade synlig |
| 1:29 | RELOAD |
| 1:54 | efter reload: indhold bevaret (slut 1:59) |

Bemærk: de rå tidsstempler i `*-scenes.json` for code skal lægges til 48,6 s for at få tiden i den samlede video.
Streamingvinduet er kun ca. 0,6 s i stubben; videoen viser ventetid + resultat, ikke en lang token-for-token-strøm.

## Kørt
Kommando (rc=0, begge modes, alle harness-assertions bestod):
`python3 scripts/run_intelligent_ui_browser_fixture.py --record-video --output /tmp/iu-demo-runs/normal`
→ `browser-result.json`: chat + code `terminal_count=1, reload=true, provider=synthetic, online=stubbed`.

Forsøgt, men **fejlede** (rc=1) — også UDEN `--record-video`, altså ikke forårsaget af optagelsen:
- `--render-ack` → `AssertionError: no accepted render ack: [404]` (POST /chat/render-ack gav 404 i stedet for 204)
- `--render-ack --render-failure` → `AssertionError: active recovery notice missing from stream`
- `--projection --pause-approval` → browser-processen ramte harnessets 160 s-timeout (ingen assertion-tekst i loggen)
Haler af loggene: `fejlede-forloeb/`. Jeg har ikke undersøgt årsagen (kandidat-regression, miljø, eller harness-drift er uafklaret).
Ingen video af disse forløb er medtaget — de findes ikke i brugbar form.

## Hvad videoen viser
Chat Mode og Code Mode; sendt besked → stub-stream → stats-kort (flade) vist; reload med bevaret indhold; synlig fixture-banner.

## Hvad videoen IKKE viser
- Rigtig model/LLM; produktionsdata; deploy.
- Fladefrigivelse (render-ack) bekræftet af serveren — ack-forløbet fejlede (404), se ovenfor.
- Fejl/fallback-forløb (`--render-failure`) — fejlede, ikke optaget.
- Handling der når modellen/server (`--pause-approval`, tool-kald) — timeout, ikke optaget.
- Lokal sortering uden modelkald og "interaktivt kort": fixturet har hverken sorterbar liste/tabel eller interaktiv flade; kun ét statisk stats-kort med én værdi. Ikke vist, kan ikke vises i dette harness.
- Streaming token-for-token over længere tid (stubben leverer få blokke på ca. 0,6 s).

## Ændringer i worktree (ikke committet)
- `tests/fixtures/intelligent_ui_browser/browser.py`: valgfri `FIXTURE_RECORD_VIDEO=1` → `record_video_dir`, overlay-banner, scene-labels + pauser (kun pacing; ingen assertions ændret/fjernet), gem `<mode>.webm` + `<mode>-scenes.json`.
- `scripts/run_intelligent_ui_browser_fixture.py`: `--record-video`; binder Playwrights `ffmpeg-1011` ind (`/pw`, `PLAYWRIGHT_BROWSERS_PATH`).
  Tilføjet også ro-bind af `/home/bs/miniconda3`, fordi `/opt/conda/envs/ai` er et symlink dertil og harnesset uden den fejlede med `execvp /opt/conda/envs/ai/bin/python: No such file` (gælder også uden video).
- Build: `npm run build:web` fejler i `tsc -b` med 10 TS-fejl i 6 testfiler (`blokId.d3.test.ts` ×5, `streamRobusthed.d3.test.ts`, `reducedMotion.daekning.test.ts`, `NativeRichBlock.*.test.tsx` ×2, `WidgetBlock.live.test.tsx`).
  Jeg kørte derfor `npx vite build --mode web && node scripts/build-service-worker.mjs` direkte (samme som build:web uden typecheck). `dist-web` er gitignoreret; `node_modules` er en symlink til `/media/projects/jarvis-v2/apps/jarvis-desk/node_modules` (også ignoreret).
