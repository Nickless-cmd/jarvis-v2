# Profil af den rigtige Desk-app under en tur (2/12-2026)

**Opsætning:** Desk startet fra worktree (`npx vite build --minify false --sourcemap`, `npm run build:electron`, `electron . --remote-debugging-port=9333`), bruger den eksisterende profil `~/.config/jarvis-desk` (logget ind). Besked sendt af Bjørn i det vindue; `profil.mjs` ventede på en aktiv tur og optog 46,5 s (CDP `Profiler` + `Tracing`, `Performance.getMetrics`). `ab.mjs` er A/B med injiceret CSS i den kørende app; `anim.mjs` lister `document.getAnimations()`; `sample.py` er trådsamplingen af den pakkede app (ps/proc, uden debug). Rå optagelsen (175 MB) er ikke gemt. Skærmene kører 144 og 165 Hz.

**Målt (46,5 s, hovedtråd):** 65 % optaget (RunTask 30 s). Layout 9,9 s (7169 layouts, median 1,36 ms, 45 af 2256 objekter beskidte, 0 % partielle), UpdateLayoutTree 2,8 s, Paint 2,4 s, PrePaint 2,2 s, Layerize 1,3 s, FunctionCall (JS) 4,9 s, GC 1,5 s (8263 hændelser). Rendering-pipelinen er ca. 40 % af tiden, JS ca. 10 %. CPU-profilen: 53 % `(program)` (native, ikke JS), 35 % idle; appens egne funktioner er hver under 1,5 % (MessageRowImpl, CodeView, GlobalAst, RaekkeTranskriptImpl, maalteRedigeringer, formatRelativeTime). DOM: ca. 67-100.000 noder, 330 `.rv-arbejdsrunde` i DOM'en, JS-heap 145 MB.

**A/B i den kørende app (6 s pr. betingelse):**
| betingelse | layouts/s | hovedtråd |
|---|---|---|
| som den er | 95-170 | 76-97 % |
| alle CSS-animationer slået fra | 1 | 8 % |
| kun transitions slået fra | 172 | 62 % |
| kun animationer slået fra (transitions beholdt) | 0 | 7 % |
| kun shimmer + glimt slået fra | 161 | 57 % |
| den aktive rundelinje / hele den levende besked skjult | 160 / 152 | 53 / 62 % |
| `svg rect { animation: none }` (jarvis-puls) | 25 (fra 95) | 57 % (fra 97 %) |

**Årsag:** `jarvis-puls` (`components/shell/JarvisPulse.css`): `transform: scaleY` på SVG-`<rect>`-elementer (`transform-box: view-box`), 9 stk. (tre mærker × tre bjælker: sidebarens live-ikon, hovedet, rundelinjens ring). Transform-animationer på SVG-børn ligger ikke på compositoren, så hver frame (144-165 Hz) giver stil + layout + paint på hovedtråden. Ikke shimmer, ikke den aktive linje, ikke transitions (scrollbar-color-transitions på 57 sidebar-rækker er kortvarige, 120 ms). Resten af layouten (ca. 25/s uden puls) er ikke isoleret (kørslen sluttede før `klokke-glow`/`klokke-ring`/glimt-bakkerne kunne afprøves).

**Ikke målt / forbehold:** ingen kodeændring er prøvet i appen; et isoleret forsøg på at sammenligne SVG-rect mod HTML-bjælker i headless gav 0 for alle varianter (animationerne ticker ikke uden en synlig side) og er kasseret. Layout-tællingen er per frame og følger skærmens opdateringsfrekvens.
