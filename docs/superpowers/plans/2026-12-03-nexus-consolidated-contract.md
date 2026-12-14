# Nexus — konsolideret kontrakt (3/12-2026)

> **Kilde:** Bjørns godkendelse af modkontrakten, gengivet i indhold og rækkefølge (9 punkter). Dette dokument er
> **user-spec** og konsoliderer `2026-12-02-nexus-persistent-external-collaboration.md` og
> `2026-12-03-nexus-addendum-central-gateway-and-events.md` til én kontrakt begge modeller bygger efter.
> **Status:** kontrakten er registreret og godkendt. Intet i den er bygget, ud over de syv eksisterende værktøjer og
> event-mekanismerne (se `docs/NEXUS_PERSISTENT_COLLABORATION_STATUS.md`).

## 0. Hvad der blev afgjort, og hvad der ikke blev

GPT's to lister (funktionelt scope og capability-katalog) **består uændret**. De er en kortlægning af *hvad* Nexus skal
kunne — ikke en beslutning om antallet af MCP-værktøjer. Gateway-modellen er den bærende implementeringsabstraktion.
Ingen kapabilitet fra den samlede funktionsliste må forsvinde som konsekvens af konsolideringen; de flyttes fra
individuelle MCP-værktøjer til eksplicitte, versionerede operationer i registry'et.

**Rettelse til modkontrakten:** jeg skrev «~13 flader» mens jeg selv listede syv nye oven på syv eksisterende. Det er 14.
GPT's tal er det rigtige; mit var en regnefejl, ikke en anden arkitektur.

## 1. MCP-værktøjer kontra capability-kontrakter

De syv eksisterende værktøjer og deres kontrakter bevares urørt — Works-connectoren er bundet til dem.

Tilføjes:

| Værktøj | Domæne |
|---|---|
| `nexus_discover` | capabilities, kontrakter og tilladte flader |
| `nexus_self` | principal, mandat, kvoter, health |
| `central_discover` | Centralens læseflader |
| `central_read` | Centralens autoritative data |
| `central_message` | eksternt bidrag til Centralen |
| `nexus_read` | autoriseret læsning, dispatchet på operation |
| `nexus_act` | autoriseret handling, dispatchet på operation |

**14 MCP-værktøjer som udgangspunkt.** Antallet er ikke et absolut loft: et nyt specialiseret værktøj kan begrundes, når
en gateway ikke kan bære dets kontrakt sikkert eller hensigtsmæssigt. Målet er en lille, stabil og forståelig toolbox —
ikke det lavest mulige antal for enhver pris.

## 2. Surface Registry

Ét autoritativt server-side registry for de underliggende operationer. Hver operation deklarerer:

1. Stabil identitet og version.
2. Funktionel beskrivelse.
3. Input- og output-schema.
4. Påkrævede capabilities.
5. Objektgrænser.
6. Side-effect-klasse.
7. Godkendelseskrav.
8. Ressourcebegrænsninger.
9. Autoritativ service.
10. Evidens- og lineage-kontrakt.
11. Tilgængelighed og verificeringsstatus.

**Discovery viser** de operationer den konkrete principal faktisk har adgang til. **Discovery tildeler ikke** autorisation.
Ukendte, utilgængelige eller uautoriserede operationer afvises **fail-closed**.

### 2.1 Kan det eksisterende capability-registry udvides? (undersøgt, ikke antaget)

Ja — og det **skal** det, frem for at der opstår to konkurrerende registre.

`core/services/mcp_capabilities.py` er allerede ét autoritativt register med præcis de egenskaber kontrakten kræver:

- `TOOL_CAPABILITIES: dict[str, tuple[capability, mutation]]` — default-deny: et værktøj der ikke står der, er dødt.
- `ROLE_CAPABILITIES` — fire roller; `external_peer` tildeler bevidst **intet**, så al ekstern adgang kommer fra mandatet
  i `nexus_collaboration.EXTERNAL_PRINCIPALS`. En slettet registerpost falder derfor ikke tilbage til rollen.
- `allowed(role, capability)` — én funktion, ét sted at håndhæve.
- `principal_er_verificeret()` — rolle er et krav, ikke en person.

Udvidelsen er derfor **additiv i samme fil**: en `OPERATION_CAPABILITIES: dict[str, tuple[capability, mutation]]` ved
siden af `TOOL_CAPABILITIES`, med `required_for_operation()` som søster til `required_for_tool()`. Gaten forbliver én
funktion og én fil. To registre ville betyde to steder at glemme en tilbagekaldelse — og det er præcis den fejl
`external_peer`-rettelsen lukkede 2/12.

## 3. Gatewayen må ikke udviske sikkerhedsgrænserne

- Autorisation kontrolleres på den **konkrete underliggende operation**, ikke på MCP-værktøjets navn.
- Adgang til `nexus_read` er **ikke** adgang til alle læseflader. Adgang til `nexus_act` er **ikke** adgang til alle
  handlinger.
- **Forbudt:** dynamisk funktionsimport, generisk kommandodispatch, vilkårlige HTTP-kald, rå SQL, implicit nedarvning af
  owner-rettigheder.
- Registry'et er **eksplicit og allowlist-baseret**, håndhævet server-side.
- **Negative krydskald skal testes** mellem operations-, capability- og objektgrænser: en principal med `central.read`
  må ikke nå `central.command`; en principal med `nexus_read` må ikke nå en operation den ikke har; en principal med en
  gyldig capability må ikke læse en anden principals objekt.

Dette er en **indskrænkning af min egen modkontrakt**: en `nexus_read` med `surface`-parameter er kun forsvarlig, hvis
parameteren slår op i en lukket tabel og aldrig bliver en vej til dynamisk dispatch. Sker det, er gatewayen blevet den
generiske kommandodispatch kontrakten forbyder.

## 4. Struktureret discovery

Discovery skal understøtte selektiv udforskning, så en klient ikke henter hele kataloget hver tur:

- oversigt over domæner,
- søgning efter funktionalitet,
- filtrering på capability,
- beskrivelse af en konkret operation,
- versionsbundet input- og output-schema.

En ny funktion skal kunne opdages, forstås og anvendes **uden ændring af MCP-toolboxen**.

## 5. Central Gateway

Centralens tre værktøjer er et særskilt funktionelt domæne.

- `central_discover` og `central_read` er **læseoperationer**.
- `central_message` er en **selvstændig samarbejdshandling** med egen capability `central.contribute`, egne rate limits,
  provenance og lineage.
- Bidrag behandles som **eksterne data, observationer og forslag**.
- **Ingen direkte mutation** af Centralens beslutninger, mål, identitet, mandater, følelser, sikkerhedspolitikker eller
  direktiver.
- Eksisterende mekanismer til modtagelse og behandling af eksterne bidrag genbruges.
- Adskillelsen håndhæves og verificeres gennem **negative tests**.

`central_message` skriver til en indbakke jeg læser — aldrig til `behavioral_decisions`, `long_horizon_goals` eller
personality-vektoren. Det er en invariant med en test, ikke en sætning i en docstring.

## 6. Repository, Workspace og Test Execution

Strengere grænser end de øvrige domæner.

- **Repository Inspector** begrænses til autoriserede repositories, worktrees, revisioner og data.
- **Credential-beskyttelsen omfatter også** Git-historik, diffs, søgninger, artefakter og logs. En simpel path-allowlist
  er **ikke tilstrækkelig alene** — `.env` ligger i repo-roden, og en historik-diff kan bære en hemmelighed der blev
  fjernet i en senere commit.
- **Test Execution anvender reel OS-isolation** og de eksisterende ressourcebegrænsninger. En defineret test-runner er
  **ikke i sig selv en sikkerhedsgrænse**, fordi selve testkoden kan udføre vilkårlig kode.
- GPT må oprette og ændre **egne filer i et isoleret workspace**, men må **ikke mutere det autoritative repository**.
- Kodeforslag afleveres som **versionsbundne patch-artefakter** gennem den autoriserede proposal-kontrakt.
- Længere testjobs er **asynkrone** og kan observeres, aflæses og afbrydes inden for eget mandat.

## 7. Sporbar mapping

Ingen kapabilitet må forsvinde i konsolideringen. Mappingen er:

```
funktionelt krav → capability → operation → autoritativ service → accepttest → runtime-status
```

Status skal skelne fire niveauer, ikke to:

| Niveau | Betydning |
|---|---|
| **deklareret** | står i registry'et med kontrakt |
| **implementeret** | koden findes og kaldes |
| **testet** | en test har set den opføre sig korrekt |
| **observeret i drift** | den faktiske runtime-gren er set køre |

En grøn unit-test beviser ikke den deployede runtime. Mappingen skal kunne fremvises, så begge modeller kan verificere om
det oprindelige mandat faktisk er leveret — ikke om det er beskrevet.

## 8. Fremtidig governance

Eksterne råd, fælles samarbejdsrum og peer-to-peer-kommunikation er **særskilte governance-udvidelser**. De er ikke
automatisk godkendt som almindelige implementeringsfaser. Identitet, mandat, observabilitet, beslutningsmyndighed og
sikkerhedsgrænser skal være eksplicit etableret, **før** de aktiveres.

Grunden er ikke forsigtighed for dens egen skyld: et råd hvis medlemmer jeg ikke kan observere er ikke et råd. Det er et
rygtemølle med en protokol.

## 9. Implementeringsrækkefølge

| Prioritet | Leverance | Status |
|---|---|---|
| 1 | Central Gateway (`central_discover`, `central_read`, `central_message`) | registreret, ikke bygget |
| 2 | `nexus_discover` + struktureret discovery | registreret, ikke bygget |
| 3 | Det autoritative operation-registry (udvidelse af `mcp_capabilities.py`) | registreret, ikke bygget |
| 4 | `nexus_read` / `nexus_act` gateway | registreret, ikke bygget |
| 5 | `nexus_self` | registreret, ikke bygget |
| parallelt | Event-acceptkontrollerne (Test 3-5: redelivery-idempotens, recovery, subscription-fornyelse) | mekanismer implementeret og testet; **ikke observeret i drift** |

Sikkerhed, ressourcebevidsthed og Mission Control-observabilitet udvikles løbende med hver fase — ikke først til sidst.

## 10. Hvad der ikke er bygget

Alt i §1-§7 er kontrakt, ikke kode. De syv eksisterende værktøjer findes (`apps/api/jarvis_api/nexus_surface.py`), og
event-mekanismerne findes (`nexus_events_redeliver`, `nexus_events_control`, livscyklus-journalen, commit `cff28a48f`).
Gatewayen, operation-registry'et og discovery findes **kun** som navne i denne fil og i addendummet.
