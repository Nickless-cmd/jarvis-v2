# Native Android-accept udskudt — ikke længere blokerende for MN-EIU

Status: beslutning, dokumenteret 2026-12-09.
Besluttet af: Bjørn, 2026-12-09.
Erstatter: den tidligere antagelse at fuld native Android-accept var et
blokerende acceptkrav for Intelligent UI/MN-EIU.

## Beslutningen

Native Android-app udgår af acceptkravet for MN-EIU. Appen kræver en større
selvstændig gennemgang og skal ikke blokere resten af systemet. Indtil den
gennemgang er lavet, er **PWA'en mobilvejen** for alle brugere.

MN-EIU lukkes derfor på Desk + PWA. Klient-paritet (spec'ens J14) er opfyldt for
de to flader der faktisk leveres; den native klient er ikke en del af kravet før
en ny, afgrænset accept er aftalt.

## Hvad der faktisk blev målt på den native klient

- APK 0.2.212 / versionCode 313 installeret på SM_S921B (adb `RFCX211W6CR`).
- Kold opstart grøn: logcat viser `Running "main"` og `bro: registreret`, og
  ingen `Cannot find native module 'ExpoCrypto'` efter force-stop og frisk start.
- Den tidligere opstartsfejl havde en anden rodårsag end først antaget:
  `expo-crypto` stod i `package.json` men lå ikke i `node_modules`, så Metro
  ikke kunne resolve den. Påstanden om at `libexpo-crypto.so` manglede var
  forkert — modulet er Kotlin-baseret og har intet `.so`. Modulet er til stede i
  APK'ens dex.
- `nativePasteDisk` fejler nu lukket: modulerne resolves ved brug, proben laver
  ét rigtigt digest-kald, og en utilgængelig kryptofunktion giver en synlig
  status i stedet for at dræbe appen. Ingen ukrypteret fallback.

## Hvad der IKKE blev målt på den native klient

Følgende er ikke gennemløbet og må ikke beskrives som accepteret:

- login på telefonen
- krypteret paste-persistens ende-til-ende
- streaming
- reconnect
- replay
- Intelligent UI i den native klient

## Hvad der erstatter det

Flade-accepten (`scripts/run_flade_acceptance.py`) kører isoleret og dækker
Desk og PWA, inklusive mobilvisning i PWA. Målt 2026-12-09: **37 af 37 checks
bestået** i én kørsel med alle fire scenarier (flade, mobil, streaming, replay),
30,9 s.

Mobilscenariet måler viewport 390×210 — telefonbredde, ikke en nedskaleret
desktop-rendering — og dækker lokal interaktion, ét POST pr. træk, serverkvittering
200, isolation mellem flader, offline-drift og hentning af gemt revision efter
reload.

## Konsekvens for accepten

MN-EIU kan lukkes når Desk-release har verificerede installérbare assets, og når
den resterende Intelligent UI-accept på Desk og PWA er gennemført. Native
Android er ikke en forudsætning for den lukning, og en senere native accept skal
bestilles som en selvstændig opgave med eget acceptgrundlag.
