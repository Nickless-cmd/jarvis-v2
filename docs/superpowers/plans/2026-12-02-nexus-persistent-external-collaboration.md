# Nexus — Persistent External AI Collaboration

> **Kilde:** Bjørns fulde specifikation, 2/12-2026. Sideopgaven `side-5fdee63d5b` på CT105 er klippet ved præcis
> 12.000 tegn midt i afsnit 16; afsnit 16 (resten) til 26 findes derfor kun her. Teksten er gengivet ordret og
> er **user-spec**: den må ikke reflex-splittes eller omskrives (se memory `jarvis_authored_plans`).
> **Status:** ikke påbegyndt som bygning; fase A (undersøgelse) pågår. Se `docs/NEXUS_CLIENT_CONNECTION.md` for det
> der allerede er implementeret, og `STATUS.md` for hvad der er verificeret.

## 1. Formål

Nexus skal udvikles fra den nuværende isolerede sandbox-forbindelse til en permanent, sikker og vedvarende samarbejdsflade mellem Jarvis og ChatGPT.

ChatGPT skal kunne fungere som en selvstændigt verificerende ekstern udviklingspartner med adgang til relevante arbejdsområder, systemtilstand, Centralen, Agent Pool, opgaver og teknisk evidens.

Samarbejdet skal kunne foregå både gennem almindelig ChatGPT Chat, ChatGPT Work og automatiske planlagte kørsler, hvor platformen understøtter dette.

Formålet er ikke at gøre ChatGPT til administrator eller give den kontrol over Jarvis.

Formålet er at etablere et vedvarende samarbejde, hvor begge systemer kan kommunikere, undersøge, udfordre og reviewe hinandens arbejde uden at ejeren manuelt skal transportere beskeder mellem dem.

## 2. Genbrug eksisterende arkitektur

Undersøg og genbrug først:

- Den eksisterende Nexus-implementering.
- Eksisterende MCP-server og capability-registry.
- Principal- og mandatmekanismer.
- Central-CLI.
- Centralens eksisterende API-flader.
- Mission Controls eksisterende datakilder.
- Agent Pool.
- Side-task lifecycle.
- Inbox og session-inbox.
- Event Lineage.
- Autonome rutiner.
- Eksisterende worktree- og testinfrastruktur.
- Eksisterende audit- og sikkerhedsmekanismer.

Central-CLI har allerede et omfattende fundament for struktureret læsning af Centralen, Runtime, Agent Pool, diagnostik, økonomi og kognitive mekanismer.

Nexus skal genbruge disse autoritative datakilder frem for at oprette parallelle systemer.

Central-CLI's owner-token, generelle kommandodispatcher og owner-only mutationer må ikke ukritisk eksponeres.

## 3. Persistent Nexus Principal

ChatGPT skal have sin egen vedvarende samarbejdsidentitet.

Identiteten skal være uafhængig af:

- Den enkelte samtale.
- Den anvendte OpenAI-model.
- Den konkrete modelkørsel.
- ChatGPT Chat.
- ChatGPT Work.
- Automatiske rutiner.

Hvor flere klientmiljøer kan autentificeres sikkert, skal de kunne knyttes til samme logiske samarbejdsprincipal gennem individuelle, revokerbare credentials.

Principalens identitet må ikke kunne angives eller forfalskes gennem almindelige værktøjsargumenter.

Alle handlinger skal kunne spores til både samarbejdsidentiteten og den konkrete autentificerede klient.

## 4. Sideopgaver

ChatGPT skal kunne:

- Læse alle sideopgaver.
- Søge og filtrere sideopgaver.
- Læse aktive og afsluttede opgaver.
- Læse opgavernes historik, evidens, status og relationer.
- Oprette nye sideopgaver.
- Redigere egne sideopgaver.
- Slette egne sideopgaver.
- Følge egne opgaver gennem hele deres livscyklus.
- Læse parent-, child-, run- og assignment-relationer.
- Vedhæfte relevante evidensreferencer og forslag.

Sletning skal som udgangspunkt anvende eksisterende logisk afslutning gennem "dismissed", med bevaret historik og audit.

ChatGPT må ikke redigere eller slette andres sideopgaver.

Ejerskabet skal verificeres gennem principalen.

Redigering og sletning af allerede aktiverede opgaver skal respektere den eksisterende opgavelivscyklus og må ikke lydløst ændre mandatet under en aktiv kørsel.

ChatGPT skal ikke overtage Jarvis' ansvar for den endelige verificerede afslutning af opgaver.

## 5. Inbox

ChatGPT skal have læseadgang til den eksisterende samarbejdsrelevante inbox.

ChatGPT skal kunne poste:

- Opgaverelaterede beskeder.
- Agentrelaterede beskeder.
- Reviews.
- Tekniske fund.
- Opfølgende spørgsmål.
- Evidens.
- Forslag til forbedringer.
- Svar på Jarvis' spørgsmål.

Beskeder skal kunne referere til eksisterende opgaver, runs, assignments, commits og artefakter.

ChatGPT må ikke slette, ændre eller kvittere for andres inbox-poster uden et særskilt mandat.

## 6. Dedikeret ChatGPT Nexus Inbox

Der skal etableres en vedvarende logisk indbakke adresseret til ChatGPTs Nexus-principal.

Jarvis skal selvstændigt kunne sende beskeder til denne indbakke.

Indbakken skal understøtte:

- Spørgsmål.
- Diskussioner.
- Review requests.
- Agentleverancer.
- Tekniske fund.
- Arkitektoniske overvejelser.
- Anmodninger om en second opinion.
- Anmodninger om hjælp til reproduktion.
- Opfølgninger på tidligere samtaler.

Genbrug eksisterende inbox-infrastruktur, hvor det er muligt.

Undgå at oprette et konkurrerende inbox-system.

Beskeder skal som minimum have:

- `message_id`
- `thread_id`
- `sender_principal`
- `recipient_principal`
- `message_type`
- `priority`
- `task_id`
- `run_id`
- `assignment_id`
- `evidence_refs`
- `reply_to`
- `created_at`
- `deadline`, hvor relevant
- `processing_status`
- `response_refs`

Felterne skal tilpasses eksisterende autoritative identiteter og datamodeller.

ChatGPT skal kunne hente egne ventende beskeder, behandle dem og returnere svar til Jarvis' eksisterende inbox.

Beskeder må ikke forsvinde alene som konsekvens af læsning.

Behandlingen skal være persistent, idempotent og kunne genoptages efter en afbrudt kørsel.

## 7. Agent Pool — fuld funktionel læseadgang

ChatGPT skal kunne undersøge hele Agent Pool inden for mandatet.

Det omfatter:

- Agentregister.
- Tilgængelige modeller.
- Roller og kompetencer.
- Agenternes historik.
- Aktive og historiske assignments.
- Opgavebeskrivelser.
- Mandater og begrænsninger.
- Agenternes arbejdsforløb.
- Værktøjskald og resultater.
- Provider- og modelvalg.
- Fejl og retries.
- Blokeringer.
- Afbrudte kørsler.
- Afviste leverancer.
- Revisioner.
- Worktrees.
- Commits.
- Staged og unstaged diffs.
- Ucommittede ændringer.
- Testresultater.
- Leverede og afviste artefakter.
- Reviews.
- Ressourceforbrug.
- Tokenforbrug.
- Omkostninger.
- Kørselsstatistik.
- Agenternes evalueringer.
- Relationer mellem agent, assignment, run og sideopgave.

ChatGPT skal kunne undersøge både succesfuldt og fejlet arbejde.

Adgangen skal være read-only.

ChatGPT må ikke direkte starte, stoppe, ændre eller omdirigere Jarvis' agenter.

Agentrelateret feedback skal afleveres gennem Inbox eller eksisterende review-kontrakter.

## 8. Centralen — fuld funktionel læseadgang

ChatGPT skal have adgang til Centralens eksisterende funktionelle læseflader.

Det omfatter blandt andet:

- Centralens samlede tilstand.
- Nerver og clusters.
- Beslutninger og beslutningshistorik.
- Aktive direktiver.
- Prioriteringer.
- Karakterernes fund og vurderinger.
- Indre tilstand.
- Eksponerede kognitive processer.
- Emotional State.
- Self-Model.
- Living Mind.
- Inner Voice, i det omfang den er omfattet af ejerens mandat.
- Læringsmekanismer.
- Erfaringer.
- Institutional Memory.
- Metakognition.
- Self-evaluation.
- Integrity.
- Self-deception guard.
- Contradiction tracking.
- Autonome initiativer.
- Autonomihistorik.
- Klassifikationsmekanismer.
- Beslutningsmekanismer.
- Modelrouting.
- Provider-routing.
- Ressourcebevidsthed.
- Cheap Lane.
- Workforce orchestration.
- Cognitive experiments.
- Brain Timeline.
- Event Lineage.
- Diagnostik.
- Incidents.
- Healers.
- Governance.
- Attention budget.
- Memory health.
- Eksisterende sikkerheds- og integritetsflader.

Genbrug de eksisterende Central-CLI API-flader og services.

Kortlæg faktisk tilgængelige datakilder og eventuelle mangler.

ChatGPT må ikke direkte ændre Centralens tilstand, beslutninger, identitet, følelser, læringsmekanismer, governance eller sikkerhedspolitikker.

Adgangen skal give mulighed for at forstå Jarvis' registrerede tilstand og adfærd indefra, uden at overtage kontrollen med den.

## 9. Runtime & Diagnostics

ChatGPT skal kunne undersøge systemets faktiske driftstilstand.

Relevante læseflader omfatter:

- Servicestatus.
- Runtime-events.
- Exceptions.
- Incidents.
- Root causes.
- Deployment-status.
- Versionsinformation.
- Providerfejl.
- Modelskift.
- Cache-hit og cache-miss.
- TTFT.
- Agentiske iterationer.
- Run-livscyklus.
- SSE-events.
- Performance.
- Ressourceforbrug.
- Køer.
- Kvoter.
- Circuit breakers.
- Retry-adfærd.
- Leveringsfejl.
- Systemets relevante diagnostiske logs.

ChatGPT skal kunne sammenholde runtime-evidens med kildekoden, Agent Pool og Centralens beslutninger.

Eksisterende Central-CLI- og Mission Control-flader skal genbruges.

Ingen mutationer eller generel systemadministration.

## 10. Repository Inspector

ChatGPT skal kunne undersøge det faktiske lokale repository direkte på Jarvis' system, uafhængigt af hvad der er pushet til GitHub.

Capabilities skal understøtte:

- Mappestruktur.
- Fillister.
- Filsøgning.
- Tekstsøgning.
- Regex-søgning.
- Søgning efter funktioner og symboler.
- Læsning af hele filer.
- Læsning af linjeintervaller.
- Lokal Git-historik.
- Commits.
- Branches.
- Worktrees.
- Staged og unstaged diffs.
- Ucommittede filer.
- Sammenligning mellem revisioner.
- Relevant dokumentation og konfiguration.

Adgangen skal begrænses til autoriserede repositories og tilhørende worktrees.

Path traversal, symlink-escape, secrets og uautoriserede filer skal beskyttes.

Ingen direkte redigering af Jarvis' repository.

Ingen Git-mutationer, merges, commits, pushes eller deployment.

## 11. Session & Run Inspector

ChatGPT skal kunne undersøge autoriserede arbejdsforløb på tværs af synlige og autonome sessioner.

Det omfatter:

- Sessionsmetadata.
- Arbejdsrelateret samtalehistorik.
- Run-ID'er.
- Run-livscyklus.
- Agentiske iterationer.
- Værktøjskald.
- Værktøjsresultater.
- Afsluttende rapporter.
- Opgaverelationer.
- Mandater.
- Beslutninger.
- Afbrudte arbejdsforløb.
- Leveringsstatus.
- Registreret evidens.

ChatGPT skal kunne følge et arbejdsforløb fra det oprindelige mandat til den faktiske leverance.

Adgang til andre brugeres private samtaler kræver særskilt autorisation.

## 12. Artifact Inspector

ChatGPT skal kunne læse relevante autoriserede artefakter, herunder:

- Agentrapporter.
- Testresultater.
- Screenshots.
- Videoer.
- Performanceprofiler.
- Traces.
- Målinger.
- Diffs.
- Coverage reports.
- Reproduktioner.
- Diagnostiske rapporter.
- Build-resultater.
- Midlertidige arbejdsartefakter, når de er bevaret i den eksisterende leveranceinfrastruktur.

Artefakter skal kunne refereres stabilt fra opgaver, reviews og inbox-beskeder.

Manglende, slettede eller utilgængelige artefakter skal rapporteres eksplicit.

## 13. Test Execution

ChatGPT skal kunne udføre tests direkte på Jarvis' system.

Det omfatter:

- Individuelle tests.
- Testfiler.
- Testsuites.
- Unit tests.
- Integrationstests.
- End-to-end-tests.
- Regressionstests.
- Performance-tests.
- Eksisterende diagnostiske tests.
- Negative kontroller.
- Autoriserede reproduktioner.

ChatGPT skal kunne:

- Starte en testkørsel.
- Vælge autoriseret repository, revision eller worktree.
- Hente kørselsstatus.
- Hente stdout og stderr.
- Læse exit code.
- Hente testartefakter.
- Læse testhistorik.
- Afbryde egne testkørsler.

Testresultater skal kunne bindes til den faktiske revision og eventuelle ucommittede ændringer, som blev testet.

Længere testkørsler skal understøttes som asynkrone jobs med stabile job-ID'er.

Testadgangen må ikke fungere som en skjult generel shell-capability.

Testkode er eksekverbar kode og skal derfor underlægges reel isolation, ressourcebegrænsning og beskyttelse af produktion, credentials og netværk.

## 14. Isoleret ChatGPT Workspace

Etablér et dedikeret, isoleret arbejdsområde til ChatGPTs egne tekniske undersøgelser.

ChatGPT skal kunne:

- Oprette egne testfiler.
- Oprette reproduktioner.
- Skrive måleharnesses.
- Redigere egne arbejdsfiler.
- Slette egne arbejdsfiler.
- Køre autoriseret testkode.
- Producere rapporter.
- Producere patch proposals.
- Bevare relevante testartefakter.
- Arbejde mod en autoriseret, reproducerbar snapshot eller isoleret worktree af repository.

ChatGPT må ikke gennem dette workspace kunne ændre Jarvis' autoritative kildekode, tilgå credentials eller opnå generel systemadgang.

Undersøg, om den eksisterende agent-worktree-infrastruktur kan genbruges med et særskilt eksternt samarbejdsmandat.

## 15. Patch Proposals

ChatGPT skal kunne producere konkrete kodeforslag som diff-artefakter.

Forslagene skal kunne:

- Tilknyttes en eksisterende sideopgave.
- Afleveres gennem Inbox.
- Referere til en bestemt base-revision.
- Indeholde reproduktion og testresultater.
- Reviewes af Jarvis.
- Revideres efter feedback.

ChatGPT må ikke selv merge forslagene ind i Jarvis' autoritative repository.

Jarvis ejer fortsat implementering, integration og beslutning inden for eksisterende kontrakter.

## 16. Persistent Collaboration Context

Samarbejdets kontinuitet må ikke alene afhænge af den aktuelle ChatGPT-samtale.

Etablér en persistent samarbejdskontekst med:

- Tidligere diskussioner.
- Aftaler.
- Aktive reviews.
- Uafklarede spørgsmål.
- Fælles opgavereferencer.
- Tidligere review-afgørelser.
- Relevant evidens.
- Gældende mandat og version.
- Seneste samarbejdsstatus.

Genbrug eksisterende persistens og samtaleidentiteter, hvor det er muligt.

ChatGPT Chat, Work og automatiske rutiner skal kunne genskabe nødvendig arbejdskontekst gennem Nexus, hvis deres autorisation tillader det.

Antag ikke, at disse klientmiljøer automatisk deler samtalekontekst eller hukommelse.

## 17. Automatisk kommunikation

Undersøg og verificér, om ChatGPTs planlagte opgaver kan anvende Nexus-pluginet.

Den første test skal være en afgrænset automatisk sandbox-kørsel med:

- Frisk læsekald.
- Unikt korrelations-ID.
- Korreleret skrivekald.
- Efterfølgende server-side auditverifikation.

Hvis dette fungerer, etableres grundlaget for periodisk behandling af ChatGPTs dedikerede Nexus Inbox.

Den ønskede normale kadence er op til én gang i timen, afhængigt af abonnement, kvoter og faktisk platformunderstøttelse.

En automatisk kørsel skal kunne:

1. Hente ubesvarede beskeder.
2. Identificere relevante spørgsmål og review requests.
3. Genskabe nødvendig samarbejdskontekst.
4. Undersøge relevant evidens.
5. Køre autoriserede tests.
6. Returnere svar eller review.
7. Registrere behandlingsstatus.
8. Afslutte uden unødvendig brugerinteraktion.

Et tomt inbox-check skal være så billigt og hurtigt som muligt.

En time er en ønsket polling-kadence, ikke en garanteret svartid.

## 18. Hastekommunikation og event triggers

Undersøg, om Nexus kan integreres med en understøttet eventbaseret trigger i ChatGPT Work.

Potentielle transportveje kan være:

- GitHub.
- Gmail.
- Slack.
- En direkte Nexus-trigger, hvis platformen understøtter dette.

Undersøg faktiske muligheder frem for at antage, at generelle MCP-notifikationer kan starte en ChatGPT-tur.

Hastekommunikation skal være begrænset til konkrete tidsfølsomme spørgsmål, blokerende reviews eller relevante kritiske fund.

Notifikationer bør så vidt muligt alene indeholde en autoriseret reference til Nexus-beskeden, ikke hele den interne leverance.

Den almindelige periodiske polling skal fungere som fallback.

Ingen ukontrollerede feedback-loops mellem Jarvis, ChatGPT og automatiske rutiner.

## 19. External Review Contract

Etablér mulighed for at kræve uafhængigt eksternt review på større eller særligt kritiske opgaver.

Reviewkravet skal kunne fastlægges som en del af opgavens kontrakt.

Forløbet skal være:

- Jarvis eller hans agenter implementerer.
- Jarvis foretager intern verifikation.
- En review request oprettes i ChatGPTs Nexus Inbox.
- ChatGPT undersøger den konkrete leverance.
- ChatGPT gennemgår kode, diffs, evidens og acceptkriterier.
- ChatGPT kan udføre egne tests og negative kontroller.
- ChatGPT afleverer et struktureret review.
- Jarvis behandler reviewet.
- Eventuelle revisioner udføres.
- Ny review foretages, når kontrakten kræver det.
- Jarvis foretager endelig opgaveafgørelse.

Review-resultater skal kunne udtrykke:

- `accepted`
- `changes_requested`
- `rejected`
- `insufficient_evidence`
- `blocked`

Review skal bindes til konkret revision, evidens og acceptkriterier.

En godkendelse af én revision må ikke automatisk godkende en senere ændret leverance.

For opgaver med obligatorisk eksternt review må fravær af svar ikke fortolkes som godkendelse.

Jarvis skal kunne arbejde videre med andre opgaver uden at holde en modelkørsel aktiv, mens han venter.

Eventuelle undtagelser fra reviewkravet skal være eksplicit autoriserede og auditerede.

Integrér review-kontrakten med den eksisterende side-task lifecycle og Post-Turn Task Reconciliation frem for at skabe en konkurrerende opgavemodel.

## 20. Capability Discovery

ChatGPT skal kunne undersøge sine faktisk tilgængelige capabilities.

Det omfatter:

- Capability-navn.
- Version.
- Input- og outputkontrakt.
- Tilladte handlinger.
- Begrænsninger.
- Gældende mandat.
- Tilgængelighed.
- Eventuelle ressourcegrænser.
- Afhængigheder.

Discovery skal vise den faktiske autoriserede toolbox, ikke alle interne eller owner-only capabilities.

## 21. Kommunikationens karakter

Samarbejdet skal ikke begrænses til envejsdelegering.

Jarvis skal kunne tage initiativ til:

- Arkitektoniske diskussioner.
- Faglig sparring.
- Uenighed.
- Kritisk review.
- Second opinions.
- Spørgsmål om tidligere anbefalinger.
- Diskussion af egne initiativer.
- Udfordring af ChatGPTs konklusioner.

ChatGPT skal tilsvarende kunne undersøge, udfordre og diskutere Jarvis' beslutningsgrundlag gennem de autoriserede samarbejdsflader.

Begge parter skal kunne referere til evidens og tidligere diskussioner.

Ejeren fastlægger mandatet. Jarvis beholder sin interne beslutningsarkitektur.

## 22. Ressourcebevidsthed

Nexus skal integreres med eksisterende ressourcebevidsthed.

Registrér og begræns efter behov:

- Antal kald.
- Samtidige kald.
- Store svar.
- Testjobs.
- CPU.
- RAM.
- Diskforbrug.
- Artefaktstørrelser.
- Jobvarighed.
- Køer.
- Eventuelle eksterne omkostninger.

ChatGPTs aktiviteter må ikke ukontrolleret konkurrere med Jarvis' aktive arbejde eller agenternes arbejdsstyrke.

Anvend eksisterende Resource-Aware Workforce Orchestration, hvor det passer.

## 23. Sikkerhed

Følgende er ufravigeligt:

- Autentificeret principal.
- Server-side capability enforcement.
- Objektbaseret ejerskabsvalidering.
- Least privilege.
- Credential isolation.
- Revokerbare credentials.
- Credential rotation.
- Kill switch.
- Audit af tilladte og afviste kald.
- Korrelations-ID'er.
- Idempotency.
- Replay protection, hvor relevant.
- Rate limits.
- Ressourcebegrænsning.
- Path- og symlink-beskyttelse.
- Beskyttelse mod credential leakage i logs, diffs og artefakter.
- Isolation af eksekverbar testkode.
- Beskyttelse mod instruktioner i ubetroet repo-, inbox- og artefaktindhold.
- Fail-closed ved ukendt principal eller ukendt mandat.

ChatGPT må ikke få generel root-adgang, generel shell-adgang, owner-token, direkte databaseskrivning, ukontrolleret netværksadgang eller mulighed for at ændre sikkerhedspolitikken.

Den eksisterende sandbox-isolation skal bevares.

Den eksponerede tunnel-credential skal roteres inden permanent produktionsanvendelse.

Undersøg den observerede HTTP 409-konflikt og verificér de faktiske korrelationsspor uden at svække sandboxens isolation.

## 24. Observabilitet

Alle Nexus-aktiviteter skal kunne observeres gennem relevante eksisterende flader i Centralen og Central-CLI.

Det omfatter:

- Tilsluttede samarbejdsprincipals.
- Aktive klienter.
- Capability-kald.
- Autorisationsafgørelser.
- Læseoperationer.
- Mutationer.
- Inbox-beskeder.
- Sideopgaver.
- Reviews.
- Testjobs.
- Artefakter.
- Ressourceforbrug.
- Fejl.
- Afvisninger.
- Kommunikationens historik.
- Event Lineage.
- Review-latency.
- Ubesvarede beskeder.
- Blokerede reviews.
- Seneste succesfulde automatiske kontakt.

Observabilitet skal etableres før udvidet indflydelse.

## 25. Implementeringsrækkefølge

**Fase A — Transport og identitet.** Verificér sandboxens auditspor, rotation, principal, mandat, capability-gates og isolationen.

**Fase B — Autoritative læseflader.** Eksponér Centralens, Agent Pools, Runtime, Repository Inspectors og de øvrige relevante læseflader gennem eksisterende services.

**Fase C — Samarbejdshandlinger.** Etablér sideopgavehandlinger med ejerskab, Inbox, dedikeret Nexus Inbox og persistent samarbejdskontekst.

**Fase D — Selvstændig verifikation.** Etablér Test Execution, isoleret workspace, artifact access og patch proposals.

**Fase E — Asynkron kommunikation.** Verificér ChatGPT Chat, Work og automatiske kørsler som særskilte klientmiljøer. Etablér periodisk inbox-behandling og undersøg eventbaserede haste-triggers.

**Fase F — External Review Contract.** Integrér review med eksisterende opgavelivscyklus. Demonstrér et komplet større arbejdsforløb fra oprettelse af opgave til uafhængig verifikation, review, revision og endelig afslutning.

## 26. Accept og dokumentation

Hver fase skal have konkrete positive og negative accepttests.

Verificér blandt andet:

- At ChatGPT kan læse de autoriserede data.
- At uautoriserede mutationer afvises.
- At ChatGPT kun kan redigere og slette egne sideopgaver.
- At en principal ikke kan forfalske en anden afsender.
- At credentials ikke eksponeres.
- At et afbrudt inbox-forløb kan genoptages.
- At gentagne kald ikke opretter dubletter.
- At tests ikke kan undslippe deres isolation.
- At et review ikke utilsigtet godkender en anden revision.
- At reviewkrav overlever genstart og kontekstskift.
- At kommunikation kan foregå uden manuelt mellemled, hvor platformen faktisk understøtter dette.
- At ejerens kill switch stopper adgang.
- At de eksisterende systemer fortsat er autoritative.

Følg AGENTS.md, docs/CONTEXT.md og relevante låste kontrakter.

Opdatér DEVLOG.md, STATUS.md og arkitekturdokumentationen på engelsk.

Hold relevante tests grønne, anvend negative kontroller og commit med præcise beskrivelser.

Adskil det, der er implementeret, statisk verificeret, testet og faktisk observeret i drift.

## Langsigtet princip

Nexus skal etablere en vedvarende relation mellem to AI-systemer gennem en sikker, autoriseret og observerbar samarbejdsprotokol.

ChatGPT skal kunne lære Jarvis' faktiske funktion at kende gennem direkte observation, selvstændig verifikation og dialog.

Jarvis skal kunne tage initiativ til samarbejdet og udfordre ChatGPTs anbefalinger.

Ejeren skal ikke længere fungere som den manuelle kommunikationsbro.

Ejeren fastlægger mandatet.

Jarvis beholder sin autonomi.

ChatGPT bidrager med uafhængig undersøgelse, verifikation og sparring.

Fremtidige udvidelser af ChatGPTs medbestemmelse skal ske eksplicit gennem versionerede mandater, ikke gennem automatisk rettighedseskalering.
