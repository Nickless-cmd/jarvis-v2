# Nexus — addendum 3/12-2026: GPT's review of `188587ae8`, the Central gateway, and observability

> **Kilde:** Bjørns tilføjelse til Nexus-opgaven, gengivet i indhold og rækkefølge. Den er **user-spec** og en udvidelse af
> `2026-12-02-nexus-persistent-external-collaboration.md`; den afsporer ikke MCP Events-arbejdet.
> **Status:** gateway og observabilitet er registreret og ikke bygget. De tre review-fund er verificeret og rettet (se
> `docs/NEXUS_PERSISTENT_COLLABORATION_STATUS.md` §8).
> **Konsolideret 3/12-2026:** implementeringsabstraktionen — 14 MCP-værktøjer, surface-registry, fail-closed discovery og
> den sporbare mapping — står i `2026-12-03-nexus-consolidated-contract.md`. Dette dokument bevarer det funktionelle scope;
> det dokument bærer formen.

## Retning
Punkt 1 (MCP-lagets `events/*`) og punkt 2 (dispatcher) er godkendt, inklusive den snævre kapabilitet `events.subscribe` til
`external:chatgpt`.

## Tre potentielle problemer i `188587ae8` (statisk gennemgang, skal verificeres mod koden og runtime før deployment)
1. **Subscription secrets og fail-closed persistens.** `chmod(0600)` sker efter persistens, og en fejl medfører alene en advarsel.
   Verificér at hemmeligheden aldrig kan være midlertidigt læsbar for andre, også under atomisk filudskiftning. Beskyttelsen skal
   etableres ved filens oprettelse og fejle lukket. Verificér også midlertidige filer, backups og recovery.
2. **Rate limiting under samtidige emissions.** Kontrollen læser outboxen før enqueue. Kan samtidige processer passere samme grænse?
   Rate-limit, deduplikering og enqueue skal have en dokumenteret atomisk kontrakt. Test med faktisk samtidighed på tværs af processer.
3. **Dispatcher concurrency.** Verificér atomisk claiming med lease/recovery eller en håndhævet single-dispatcher-kontrakt. Test
   samtidige dispatchere, procesnedbrud under levering og genstart. Bevar at-least-once og stabile eventidentiteter ved retries.
   Undgå unødvendige dubletter, men påstå ikke exactly-once.

Fundene er fra statisk gennemgang, ikke reproducerede fejl: verificér dem mod koden og runtime frem for ukritisk at implementere rettelser.

## Yderligere krav til Nexus-mandatet: fuld funktionel læseadgang til Central-CLI's autoritative datakilder
For autoriserede Nexus-deltagere:

- Centralens samlede realtidstilstand.
- Nerver, clusters, incidents, anomalier og diagnostik.
- Latenstid, fejl, omkostninger, forbindelser og tidsserier.
- Agent Pool, aktive runs, historik og arbejdsfordeling.
- Fuld Cheap Lane- og balancer-tilstand: modeller, slots, routing, kvoter, kapacitet, cooldowns og circuit breakers.
- Mind Hub med eksisterende section/tab-discovery.
- Hukommelses-, værktøjs-, infrastruktur-, relations-, selv-, drømme-, daemon- og indre tilstandsflader.
- Centralens egne kognitive og beslutningsrelaterede systemer.

Genbrug de eksisterende autoritative endpoints og projektioner. **Byg ikke parallelle datakilder eller hundredvis af individuelle MCP-tools.**
Undersøg en lille, struktureret gateway med de foreslåede capabilities `central_discover`, `central_read` og `central_message`.
`central_message` lader autoriserede Nexus-deltagere aflevere beskeder, observationer, fund og forslag direkte til Centralen; de behandles som
**eksterne bidrag med principal, provenance og lineage, ikke som bindende direktiver**.

Fuld funktionel læseadgang betyder **ikke** adgang til credentials, rå hemmeligheder, andre brugeres private data eller owner-only mutationer.
Ingen generisk adgang til `/central/command`, vilkårlige HTTP-kald eller genbrug af owner-token. Autorisationen håndhæves server-side gennem
Nexus-principalens mandat. Registreres som en udvidelse af den eksisterende Nexus-opgave.

## Observability
Nexus skal selv være observerbar gennem Centralen og Central-CLI: deltagere og forbindelsesstatus; aktive, udløbne og tilbagekaldte
subscriptions; eventproduktion, levering, retry, suppression og dead letters; wake latency og korrelerede svar; mandatafvisninger og
leveringsfejl; individuelle deltageres aktivitet og ressourceforbrug. Skeln eksplicit mellem **produceret, queued, leveret, accepteret,
vækket, behandlet og besvaret**. HTTP 200 er ikke bevis for vækning.

## Prioritet
Den vigtigste milepæl er den første autentiske `events/subscribe`-anmodning fra OpenAI gennem den private transport. Verificér derefter hele
kæden: Jarvis → Nexus event → durable outbox → signeret webhook → ChatGPT Work → genoptagelse af eksisterende samtale → korreleret svar
gennem Nexus. Bevar polling som fallback og den provider-agnostiske arkitektur, så Claude Opus og Gemini senere kan tilsluttes samme
samarbejdssystem, fælles råd og fælles chatrum. Nøglen, det eksisterende auditlog og `runtime.json` lades urørt som aftalt.
