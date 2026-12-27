# Jarvis Companion — paritet-matrix (første milepæl)

Reference: `jarvis-companion-v1.html`, 27.281 bytes,
SHA256 `e901cc1266ec19a8426d174c747134c656b740103a5fe5078b0b17611723ca86`
(Bjørns upload 27/12-2026, valgt 1:1). Base: main `ab943e5b0`.
Ingen merge/deploy/flag i denne PR.

| Funktion | Mobil APK | Desk | PWA | Status |
|---|---|---|---|---|
| Composer-overlap (aktiv runde-linje synlig ved udfoldning) | Rettet: målt composer-højde → `bottomInset` (`composerClearance.ts` + test) | Ikke relevant (fast composer) | Ikke relevant | ✅ denne PR |
| Companion-hilsen (venstrestillet, mint #84ecd0, presence) | `GreetingHero` restylet efter demo | Egen `GreetingHero`, centreret | Deler Desk-view | ⚠️ Desk/PWA-alignment næste trin |
| Chat/Code adskilt, kladder | Findes; draft pr. session mangler | Draft pr. session findes | Som Desk | ⚠️ kendt hul |
| Render-ACK | Kun `fladeLog`, ingen ACK | `RenderAckCoordinator` | Uverificeret | ⚠️ kendt hul |
| Mermaid | Ingen gren, rå CodeBlock | `MermaidBlock` | Som Desk | ⚠️ kendt hul |
| Delt browser | Ingen | Ægte delt browser (WebContentsView) | CDP-screencast, owner-only | ⚠️ mobil mangler kontrakt |
| Tanker/initiativ | `offer_thought` uden produktions-kalder; push går udenom grænser | — | — | ⚠️ kobles via Inbox, ikke replay af tilbageholdte tanker |
| Mail-vigtighed | Motor server-side (`inbox_importance`), ingen mobil-overflade | Inbox under opbygning | Som Desk | ⚠️ mandat + overflade mangler |
| Sansernes Arkiv / hukommelse | Findes, auth-gated husstand | — | — | ✅ mobil foran |
| Push med handlinger | FCM + Notifee, Direct Reply, godkend/afvis | — | Web-push | ✅ mobil foran |

Åbne forskelle meldes her, ikke skjules. Næste trin efter Bjørns review:
Desk/PWA-hilsen alignment, draft pr. session, mobil render-ACK.
