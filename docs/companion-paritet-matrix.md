# Jarvis Companion — paritet-matrix (første milepæl)

Reference: `jarvis-companion-v1.html`, 27.281 bytes,
SHA256 `e901cc1266ec19a8426d174c747134c656b740103a5fe5078b0b17611723ca86`
(Bjørns upload 27/12-2026, valgt 1:1). Base: main `ab943e5b0`.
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
