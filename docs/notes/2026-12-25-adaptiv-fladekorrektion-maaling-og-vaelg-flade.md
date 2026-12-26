# Adaptiv fladekorrektion og `vaelg_flade`: målinger med en rigtig model (25/12-2026)

Status: **måling + forslag. Ingen produktionsændring, intet deployet.** Rigtig model: `deepseek-v4.1-flash:cloud` via lokal ollama; isoleret hjem/DB; syntetiske, neutrale prompts (ingen komponent foreskrevet). En optagende proxy (`scripts/flade_optager.py`) står foran udbyderen og gemmer hvert modelkald. Klientfejlen simuleres ved at harnessen sender `render_failed` for det modtagne tilbud (uafhængigt af fladetype). Små stikprøver (≤ 8 kørsler) — mønstre, ikke statistik.

## 1. Tidslinje for en endelig flade (kørsel `ad6`, klientforsinkelse 0 ms)
| t (s, relativt) | hændelse |
|---|---|
| 0,00 | tur starter (modelrequest 1: `vaelg_flade`-kald) |
| 2,30 | modelrequest 2 (endeligt svar) starter |
| **3,63** | `gate-ud` → `release_udsendt` (`fase=final_answer`) → **tilbud udstedt** (klienten modtager det 3,64) |
| **3,81** | **runtime-terminal** (`finished_at`): kun 0,18 s efter frigivelsen |
| 4,05 | `record_scoped` afvist (`broker_record`): turen er terminal → den aktive vej kan ikke bruges |
| **4,08** | sen fejl persisteret: serverens tekstnotits skrives som **assistentbesked** (ticketens `followup_id` sættes) |
| 4,21 | `render_failed` besvaret 204 (klienten sendte den 0,58 s efter tilbuddet, 0,4 s efter terminal) |
| 29,5 | næste tur: modelrequest 3 |

Konklusion: en flade i det **endelige svar** frigives i det øjeblik svaret er færdigt — frigivelse og terminal ligger < 0,2 s fra hinanden. Selv en klient der svarer på 0,6 s når aldrig turens aktive vindue. In-tur-korrektion (`flade_active_recovery`: én begrænset runde) kan kun virke for flader frigivet i en **tidligere runde** (`fase=commentary`, `terminal=False`) — det er sådan den scriptede model i stub-testene får den. Det er et designvalg (terminal delivery bevares), ikke en fejl i målingen.

## 2. Hvad modellen faktisk får i næste request
Næste requests beskeder (kørsel `ad6`): `system(42,7k)`, `user(945 tegn, inkl. første tur + værktøjsresultat)`, **`assistant(1311 tegn)`**, `system(20,9k, dynamisk hale)`, `user("Vis fladen igen.")`.
* Markørerne `kunne ikke tegnes`, `Data fra fladen`, `gengivet som tekst`, `tilsluttede klient` står i **assistentbeskeden** — serverens fallback-notits er slået sammen med modellens egen besked og er derfor præsenteret som noget modellen selv sagde.
* **Ingen** `render_failed`, `render_feedback`, fladeidentitet, revision, fladetype eller instruktion i nogen systembesked (0 af 4 kørsler). Ticketens observation er `unknown`; fejlen er kun synlig via `followup_id`.
* `flade_sene_kvitteringer` (som kun bærer *positive* sene kvitteringer) lægger sin note på turens **hale**, og halen påhæftes kun i **agentiske opfølgningsrunder** (`visible_runs.py` ~2887, efter `_tur_hale.ny_runde()`). En næste tur uden værktøjsrunde — som her — får aldrig noten, uanset indhold. (Produktionens flag `flade_delivery_projection_v1` er tændt; harnessen seedede det også.)

## 3. Manglende feedback eller manglende adhærens?
* **Eksplicit gentagelsesønske** («Vis fladen igen»): 4/4 baseline-kørsler gentager samme fladetype (`comparison`). Det er adhærens til brugerens instruktion med en svag, fejlplaceret fejlindikator — ikke bevis for at feedback ignoreres.
* **Neutral opfølgning** («Kan du sammenligne dem en gang til…»): baseline 3 kørsler: 1 skiftede til `table`, 2 blev ved `comparison`. N er for lille til en slutning.
* Mit forsøg på at levere en struktureret rådgivning (udvidelse af `flade_sene_kvitteringer` med `render_failed` + «vælg anden fladetype/prosa medmindre brugeren udtrykkeligt beder om netop den») blev **trukket tilbage uden commit**: den virker kun i opfølgningsrunder (se §2), så den kunne ikke afgøre spørgsmålet, og kørslerne «ny» er derfor identiske med baseline. Enhedstesten og koden er ikke i repoet.
* **Derfor:** (a) feedbackindholdet er objektivt utilstrækkeligt og fejlattribueret (målt); (b) om en bedre feedback ville ændre modellens valg er IKKE målt — det kræver at rådgivningen når første request.

## 4. Forslag (kræver særskilt godkendelse; ingen ventetid, ingen ekstra modelrunder, terminal delivery uændret)
1. Skriv den sene fejl som **evidens i ticketen** (`observation = 'render_failed'`) — ikke kun som `followup_id`.
2. Giv næste tur en kompakt, ikke-bindende rådgivning i den **dynamiske hale for første request** (ikke kun opfølgningsrunder): hvilken flade (id, type, rev) klienten ikke kunne tegne, at brugeren fik en tekstgengivelse, og at modellen frit må vælge anden fladetype/prosa — medmindre brugeren udtrykkeligt beder om netop den. Levetid = ticketens (120 s); «ukendt er ikke fejl». `prompt_contract.py` og `visible_runs.py` er > 2000 linjer (Boy Scout-reglen): den nærmeste sammenhængende enhed udskilles først.
3. Mærk fallback-notitsen som **systemfremstillet** i historikken (ikke assistentindhold), så modellen ikke tolker den som egen tekst.
4. Genkør A/B (≥ 10 kørsler pr. arm) med neutrale prompts før nogen konklusion om adaptivitet.

## 5. `vaelg_flade`: hvorfor anbefalingen «ikke blev fulgt»
Observationen var forkert fortolket. **Anbefalingen blev fulgt i alle neutrale kørsler** (sammenligning → flade; «prosa» → prosa). De tidligere afvigelser skyldtes at min prompt foreskrev komponenten (brugerens ordre vinder over et rådgivende værktøj). Til gengæld er der et reelt værktøjsproblem:
* Politikteksten beder modellen kalde `vaelg_flade` «med læseopgaven». Værktøjet forventer et **lukket engelsk token** (`compare`, `sequence`, `scan_numbers`, `choose`, `locate`, `warn`, `adjust`; ellers `none`/html/tools). Alt andet — danske ord (`sammenligning`, `nøgletal`), friløbende beskrivelser — falder igennem til **«Valg: prosa. læseopgaven udløser ingen flade»**, også når modellen samtidig giver `fladetype: "stats"`, `antal: 4` og et fyldt `indhold.items`.
* Målt direkte: `opgave="sammenligning", antal=2, delte_akser=2` → prosa; `"nøgletal", antal=4` → prosa; `"compare", antal=4, delte_akser=2` → sammenligning. I kørslen `regioner` kaldte modellen værktøjet med en fuld dansk beskrivelse + `stats` + 4 elementer og fik prosa; den adlød og skrev en punktliste.
* Årsagen står ikke i svaret: «udløser ingen flade» er identisk med et legitimt nej. Det er præcis den stive klassificering der ikke skal ligge i vejen for et intelligent valg.

**Forslag (ikke bygget, kræver godkendelse):** (1) ukendt `opgave` er `uafklaret`, ikke `prosa`: svaret nævner at ordet ikke genkendtes og viser det lille ordforråd; (2) når modellen selv leverer `fladetype`/`indhold`/`antal`, afledes læseopgaven derfra (tærsklerne bliver rådgivende med begrundelse, ikke et skjult nej); (3) svaret beholder `reason`/`next` så modellen kan rette sin vurdering, og må tilsidesætte en tærskel med en kort begrundelse (logges, tælles som signal i `flade_adoption`). Ingen ny klassifikator — færre skjulte afvisninger.
