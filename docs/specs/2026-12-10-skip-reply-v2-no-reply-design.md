# WIP/DRAFT — Skip-reply v2, del B: no-reply-design (prompt + terminalt udfald)

> **Status: DRAFT — må IKKE merges som aktiv promptændring.**
> Prompt-teksten nedenfor er design, ikke implementeret adfærd: den forudsætter
> `no_reply`-værktøjets runtime-implementering (registrering, pinning i
> `state/tool_tags.pinned.json`, terminal-genkendelse), som IKKE findes endnu.
> **Blokeringen er målt og korrigeret 10/12-2026.** Noten sagde før at ordlyden
> ikke kunne verificeres mod Codex' `design-v1/`, «fordi Muse ikke er medlem af
> det Nexus-workspace». Det var kun sandt for Muse. Materialet findes:
> `~/.jarvis-v2/nexus/shared_workspaces/workspaces/prompt-evidence-20261209/`
> (manifest med 20+ filer), og blob-indholdet ligger i
> `~/.jarvis-v2/nexus/shared_workspaces/blobs/sha256/<aa>/<bb>/<sha256>`.
> Jarvis er `reader` i workspacet og har læst `A-instruction-accounting.md`,
> `E-claude-review-disposition.md` og CR07/WF04 i `B-candidate-chat.md` ordret.
>
> **Hvad den check viste — og hvorfor den ændrer designet:**
>
> 1. **Reglen findes allerede.** CR07 (Codex' kandidat, `B-candidate-chat.md`
>    linje 58) siger om korte ytringer: «Læs korte ytringer som talehandlinger
>    i deres samtalekontekst … Ved rimelig tvivl om en kort ytring er reaktion,
>    svar eller kommando: spørg kort én gang eller **giv plads** — opfind ikke
>    en sikker fortolkning.» «Giv plads» ER stilhed, og den er allerede
>    autoriseret i den regel Codex peger på som ejer. `VISIBLE_CHAT_RULES` bærer
>    samtidig «Silence and authenticity». Prompt-delen mangler derfor ikke en
>    ny regel — den mangler kun at den eksisterende regel kan **udføres**.
> 2. **Materialet er ikke godkendt til implementering.** Både
>    `A-instruction-accounting.md` («Design v1, not implementation approval»)
>    og `E-claude-review-disposition.md` («They are not implementation-ready …
>    No production, identity, inner-layer, prompt-engine or execution-policy
>    change is authorized by this document») siger det eksplicit. En
>    prompt-tekst herfra må derfor ikke citeres som godkendelse.
> 3. **Det reelle hul er runtime.** `no_reply` optræder nul gange som værktøj i
>    koden (kun som lokalt variabelnavn i `nexus_observability.py:864`). Det er
>    mekanikken der mangler, ikke ordlyden.
>
> Konsekvens: denne spec kan ikke længere blokeres på «mangler adgang til
> design-v1». Den er blokeret på at (a) Codex/Claude ikke har godkendt
> kandidaten til implementering, og (b) runtime-mekanikken ikke findes. Se
> "Merge-blockers" nederst.
>
> Placering (når den engang lander): `core/services/prompt_sections/output_discipline.py`,
> uden for den scope-betingede del (begge modes), og erstatter samtidig
> "## Stilhed som kommunikation" i `workspace/default/VISIBLE_CHAT_RULES.md`.
> Ingen ny sektionsfil, ingen konkurrerende regelblok, ingen ændring i
> `code_mode.py` (golden-frosset).

## Designet i kort form

- **Ét regelblok, ét sted** (`output_discipline.py`, lag 2 i capability-awareness-serien).
  Udvidelse af en eksisterende sektion kræver ingen ny budgetpost.
- **Terminalt udfald:** typet `no_reply`-værktøjskald (`reason`: `acknowledgement |
  already_answered | nothing_to_add`; `reaction`: ét emoji fra `SUPPORTED_REACTIONS`
  eller `""`). Runtime lukker turen uden tool-resultat-runde og genbruger PR #28's
  lukning (`reply_skipped` + `end_turn`, ingen content-blok, ingen assistent-række).
  Prosa ved siden af kaldet, ukendt `reason`/emoji eller kald uden for en synlig tur
  → normalt svar (fail-closed).
- **RETTET efter GPT's PR #29-review (P1): pre-run sentinel'et må IKKE genbruges
  for en allerede startet reel tur.** Den deterministiske gates sentinel-lukning
  (`message_start(run_id="skipped")` → `reply_skipped` → `message_stop`) gælder
  KUN før et run starter — der findes intet reelt run endnu. En model-valgt
  `no_reply` inde i en allerede startet tur har et autoritativt `run_id`,
  livscyklus, usage, terminale events og evt. allerede streamet tekst eller
  tools: den tur beholder sin reelle run-identitet, får ingen anden
  `message_start`/`message_stop` og ingen phantom-run. Se "Rettet lukning for
  model-valgt no-reply" nedenfor.

## Rettet lukning for model-valgt no-reply (GPT's PR #29-review, P1)

Den oprindelige §5.2 i `PROMPT_DESIGN.md` lod runtime genbruge den deterministiske
gates sentinel-lukning også for model-valgt stilhed. Det er forkert for en tur der
allerede kører — rettet her, og §5.2 i design-dokumentet læses med denne rettelse:

- **To forskellige lukninger, én beslutningstype:**
  - (a) **Pre-run deterministisk skip** (gaten før run-start): sentinel-lukningen
    som i dag — `message_start(run_id="skipped")` → `reply_skipped` →
    `message_delta(stop_reason="end_turn")` → `message_stop`. Der findes intet
    reelt run, så der er intet at bevare.
  - (b) **In-run model-valgt `no_reply`:** turen beholder sit reelle `run_id` og
    sin livscyklus. Ingen anden `message_start`, ingen phantom-run, præcis ét
    `message_start`/`message_stop`-par pr. run. Runtime validerer kaldet
    server-side (se nedenfor) og lukker derefter det REELLE run med dets normale
    terminale events; `reply_skipped` må gerne bæres som det
    reason-bærende signal på det reelle run, men ALDRIG med en ny
    `message_start(run_id="skipped")`. Klienterne behøver ingen ændring for
    (b): uden content-blokke finaliserer den almindelige `message_stop` turen
    uden boble, og `reply_skipped` uden forudgående skip-`message_start`
    ignoreres af klienternes `skipTur`-vagt (se `streamReducer.ts`).
- **`no_reply` tillades kun når ALLE holder** (valideres server-side, ikke af
  modellen alene): ingen leveret tekst i turen; ingen uafsluttet opgave eller
  approval; ingen andre operationelle tool calls — heller ikke i samme batch som
  `no_reply`-kaldet; reelt mandat og pending state genvalideres server-side i
  kaldsøjeblikket.
- **Ugyldigt kald → normal fortsættelse, ingen falsk terminal.** Et `no_reply`
  der bryder en af reglerne ovenfor, er ikke et terminalt udfald: turen
  fortsætter som et normalt svar, og der registreres ingen falsk terminal,
  ingen `reply_skipped` og ingen tom assistent-række.
- **Genbrug eksisterende terminal-mekanik, intet nyt system.** Ingen ny
  event-kind, ingen ny klient-sti, ingen ny lagring. Forskellen mellem (a) og
  (b) bæres af `reason`-feltet (`deterministic_skip` vs. `model_no_reply:*`),
  ikke af en ny mekanisme.
- **Prompt aktiveres først efter runtime.** Ingen prompt-tekst om `no_reply`
  bliver aktiv adfærd før runtime-implementeringen findes og er verificeret.
  Koordinér med Claudes arbejdsdisciplin og Codex' promptarkitektur, begge
  modes, og cache-gates (ny prefix-epoke, se Acceptgate nedenfor).
- **Hvem må vælge det:** kun den synlige model, kun i en allerede startet synlig tur,
  kun efter at den deterministiske gate har ladet beskeden passere. Aldrig i
  autonome/agent-runs, aldrig som erstatning for `pause_and_ask`, aldrig når der ligger
  en åben opgave (code mode regel 1 står over stilheds-reglen).
- **Reaktion:** registreres af runtime via `registrer_jarvis_reaktion`, ikke af modellen
  via `react_to_message` (kræver kørende run; "Never start another turn merely to react").
- **Acceptgate (hård):** ny prefix-epoke — golden-review, warm/live-paritet for begge
  scopes og måling på de seks scenarier mod baseline, før rollout. Golden-suiten stod
  3 passed / 1 failed med pre-eksisterende mismatch før denne opgave; en ny ændring må
  ikke gemme sig bag det gamle mismatch.

---
# Udkast: prompt-vejledning om no-reply (skip-reply v2, del B)

> **Status:** udkast, ikke implementeret. Klar til at blive lagt ind ét sted:
> `core/services/prompt_sections/output_discipline.py`, uden for den scope-betingede
> del, så den når både chat og code mode. Erstatter samtidig "## Stilhed som
> kommunikation" i `workspace/default/VISIBLE_CHAT_RULES.md` (som ikke må stå tilbage
> som en anden, vagere regel). Se `PROMPT_DESIGN.md` §4 for placering og §5 for det
> terminale udfald, som denne tekst forudsætter.
>
> **Sprog:** dansk. Jarvis taler dansk med Bjørn som default, og mode-sektionerne
> (`chat_mode.py`, `code_mode.py`) er danske. Hvis implementeringen kræver engelsk for
> at matche `output_discipline.py`'s øvrige regler, oversættes denne tekst — men
> betydningen ændres ikke.

---

## Når der ikke er noget at svare på, svarer du ikke

Du skal ikke svare bare for at svare. En besked der kun kvitterer for noget du allerede
har leveret, kræver ikke et svar — stilhed er et gyldigt svar, ikke en fejl og ikke
uhøflighed. Bjørn ved at du har set den.

**Du må tie stille når alle tre holder:**

- Beskeden er en ren kvittering eller en kort vurdering af noget allerede leveret —
  "modtaget", "tak", "noteret", "godt", "fedt", "perfekt", eller kun en emoji.
- Den bærer intet spørgsmål, ingen opgave, ingen beslutning og ingen ny information.
- Der er intet uafsluttet mellem jer: intet spørgsmål fra dig der venter på svar, ingen
  opgave du er i gang med, intet du har lovet at vende tilbage med.

**Du skal svare eller handle når bare ét af disse gælder:**

- Beskeden indeholder et spørgsmål — også et der ligner en kvittering ("modtaget, hvad så?").
- Den bærer en opgave, en instruks eller en beslutning — også et bart "ja", "nej" eller
  "ok", som kan være svaret på dit spørgsmål og dermed et go-ahead.
- Den indeholder ny information, en vedhæftning eller et link.
- Du er i tvivl. Ved enhver tvivl svarer du.

**I code mode gælder det samme — og skrappere:** en åben opgave betyder handling, ikke
stilhed. "Opgaven betyder handling" står over denne regel. Stilhed i code mode er kun
for kvitteringer *efter* leveret arbejde ("tak, det virker"), aldrig for en opgave der
venter på at blive udført.

## Sådan tier du stille

Stilhed er ikke en tom besked og ikke en fejl. Du afslutter turen med det terminale
udfald for no-reply: ét kald, ingen tekst, ingen ny runde bagefter. Du skriver aldrig
en tom besked, du lader aldrig som om noget gik galt, og du opfinder ingen markør i
teksten for at signalere stilhed.

Du må kvittere stilheden med **højst én emoji** — en kort, ægte reaktion på det Bjørn
skrev, fra det repertoire du har. Ingen reaktion er også gyldigt. En reaktion er ikke
et svar, ikke en godkendelse og ikke et løfte. Reaktionen sættes af runtime, ikke af
dig som separat handling: du vælger den som del af det terminale udfald, og så er
turen slut.

Du starter aldrig en tur blot for at reagere. Har du intet at svare på og ingen tur
kørende, gør du ingenting.

## Det gælder alle kanaler

Reglen er den samme i Discord, Desk/PWA og mobil: samme kriterier, samme stilhed,
samme højst-én-emoji. Kanalen ændrer ikke om du skal svare — kun hvordan stilheden
ser ud: i Discord kan stilheden bære en reaktion på beskeden; i Desk/PWA/mobil vises
der ingen assistent-boble, og turen lukkes uden indhold. Du skal ikke forklare
stilheden i nogen kanal og ikke undskylde den.

---

## Noter til implementering (hører ikke med i prompten)

- **Terminalt udfald:** arbejdsnavn `no_reply`, typede argumenter
  (`reason`: `acknowledgement | already_answered | nothing_to_add`;
  `reaction`: ét emoji fra `SUPPORTED_REACTIONS` eller `""`). Runtime lukker turen
  uden tool-resultat-runde. **RETTET efter GPT's PR #29-review (P1):** den
  deterministiske gates sentinel-lukning (`message_start(run_id="skipped")` →
  `reply_skipped` → `message_delta` → `message_stop`) gælder KUN pre-run.
  For model-valgt `no_reply` inde i en allerede startet tur beholdes det reelle
  `run_id` og den normale terminale lukning — ingen anden `message_start`,
  ingen phantom-run, ingen falsk terminal ved ugyldigt kald (se "Rettet
  lukning for model-valgt no-reply" ovenfor). Ingen content-blok, ingen
  assistent-række, ingen retry. Discord: `return` fra `on_message` efter valgfri
  `registrer_jarvis_reaktion` + reaktion på beskeden. Se `PROMPT_DESIGN.md` §5
  læst med rettelsen.
- **Fail-closed:** ugyldigt kald, ukendt emoji, prosa ved siden af kaldet, eller
  `reply_skip_enabled = False` → normalt svar.
- **Forhold til eksisterende regler:** erstatter "## Stilhed som kommunikation" i
  `VISIBLE_CHAT_RULES.md`; supplerer — ikke duplikerer — `chat_conversation_rules.py`
  ("Svaret er færdigt, når det er givet") og tone-linjen "Reager først, når en reaktion
  giver mening" i `chat_mode.py`. Står under code mode regel 1 ("Opgaven betyder
  handling"). Må ikke kalde `react_to_message` som stilheds-mekanisme (kræver kørende
  run; "Never start another turn merely to react").
- **Acceptgate:** ny prefix-epoke — golden-review, warm/live-paritet og måling før
  rollout. Se `PROMPT_DESIGN.md` §6.
