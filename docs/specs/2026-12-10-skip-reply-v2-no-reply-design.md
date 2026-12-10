# WIP/DRAFT — Skip-reply v2, del B: no-reply-design (prompt + terminalt udfald)

> **Status: DRAFT — må IKKE merges som aktiv promptændring.**
> Prompt-teksten nedenfor er design, ikke implementeret adfærd: den forudsætter
> `no_reply`-værktøjets runtime-implementering (registrering, pinning i
> `state/tool_tags.pinned.json`, terminal-genkendelse), som IKKE findes endnu.
> Dertil er ordlyden **ikke verificeret mod Codex' promptdesign A–D**
> (`prompt-evidence-20261209/design-v1/`), fordi Muse ikke er medlem af det
> Nexus-workspace. Før merge skal Jarvis/Codex enten give adgang eller selv
> checke ordlyden mod `design-v1/` (især CR07, WF04, Task-scope i Chat og de
> ni æstetiske dimensioner). Se "Merge-blockers" nederst.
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
  uden tool-resultat-runde og genbruger PR #28's lukning: `message_start(run_id="skipped")`
  → `system_event(kind="reply_skipped", payload={reason: "model_no_reply:<grund>", reaction})`
  → `message_delta(stop_reason="end_turn")` → `message_stop`. Ingen content-blok, ingen
  assistent-række, ingen retry. Discord: `return` fra `on_message` efter valgfri
  `registrer_jarvis_reaktion` + reaktion på beskeden. Se `PROMPT_DESIGN.md` §5.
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
