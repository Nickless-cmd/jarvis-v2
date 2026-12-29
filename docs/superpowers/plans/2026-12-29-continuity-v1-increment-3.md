# Continuity-v1 inkrement 3 · Lokal formulering — implementeringsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Jarvis kan svare lokalt, på dansk og med kildehenvisninger, på «hvad er status», «hvad er ændret», «hvad lover jeg stadig» og «hvad ved jeg ikke» — uden en sprogmodel — og ejeren kan bede om et ord eller en vending og fortryde det.

**Architecture:** En lukket skabelon-motor (`continuity_voice.py`) former sætninger KUN af en autoriseret visning (inkrement 2). Hver sætning er guarded af de fakta den kræver og bærer sine evidens-id'er. Et ejer-bundet ordforråd (`continuity_vocabulary.py`) kan udskifte et VISNINGSNAVN for ét bekræftet emne; det kan aldrig ændre et tal, en tid, en negation eller en status. Opt-in-notifikationer (`continuity_notices.py`) er uafhængige kontakter, standard fra.

**Tech Stack:** Python 3.11 stdlib, pytest. Ingen modelkald, intet netværk.

## Global Constraints

Ordret fra spec'en (§6):

- «Start with closed, deterministic responses in Danish. The local path must work with every language model disabled…»
- «Wording must preserve negation, numbers, uncertainty, time, source attribution and task status. A phrase preference cannot change a factual conclusion, mute a mandatory alarm or authorize an action. Do not treat silence or repeated self-generated text as approval.»
- «Store the change, source, applicable language and audience, prior version and undo action. Replay a fixed set of facts before accepting a new rule.»
- «An explicit correction such as “kald den værkstedet” can add an owner-bound alias for one confirmed subject. A rejected phrase can be demoted.»
- «Default to passive availability. Reserve interruption for already authorized notifications.»
- Guards (spec §6 tabel): Status «A recent runtime signal and current provider evidence»; Change «Matched loss and recovery for the same subject with reliable timestamps»; Obligation «A live watch with a valid mandate and recent source coverage»; Uncertainty «An explicit coverage gap»; Unknown «Offer only actions actually available to this user».
- R9: «Approved alias, rejected wording, attempted instruction in sensor text and undo → Facts stay unchanged, no action is triggered and the previous wording is recoverable.»
- Projekt: ingen fil over 1.500 linjer; commit kun via `commit_with_attribution.py --message-file`.

## Filer

| Fil | Ansvar |
|---|---|
| `core/services/continuity_voice.py` | Lukkede danske sætninger af en autoriseret visning, med evidens og guards. |
| `core/services/continuity_vocabulary.py` | Ejer-bundne aliasser: foreslå, godkend, afvis, fortryd; regression før accept. |
| `core/services/continuity_notices.py` | Opt-in-kontakter pr. ejer og kategori, nedkøling, aldrig-mutebare alarmer. |
| `tests/test_continuity_voice.py`, `…_vocabulary.py`, `…_notices.py`, `…_r9.py` | Tests pr. modul og R9 samlet. |

## Opgaver (test først, mutation pr. opgave)

1. **Voice-sætninger og guards.** Fem sætningstyper; hver kræver sit guard og returnerer ingenting (ikke en gæt-sætning) når guardet ikke holder. Hver sætning bærer `evidence_ids` og `facts`. Tal og tider er præcise (UTC → Europe/Copenhagen, `09.12`). Ingen rå sensortekst nogensinde i en sætning.
2. **Ordforråd.** `propose_alias(owner, subject, alias)` → `proposed`; kun `approve_alias(..., approved_by="owner")` gør den aktiv; tavshed godkender aldrig. Alias skal være 1–40 bogstaver/mellemrum/bindestreg, uden tal, negation eller kommando-lignende ord, og emnet skal findes i ejerens egen visning. Før accept afspilles et fast sæt fakta, og tallene, tiderne, negationerne og statusordene skal være uændrede. Versioner med `prior_version`; `undo_alias` gendanner den forrige ordlyd. Afvist ordlyd nedprioriteres.
3. **Notifikationer.** `NoticeSettings`: standard fra, uafhængige kategorier, nedkøling for valgfrie meddelelser, alarmer (`mandatory`) kan ikke mutes af nogen ordforrådsændring eller kategori-kontakt.
4. **Læsende forespørgsler og R9 samlet.** `LocalVoice.answer(audience, kind, now, provider_status, available_actions)` er skrivebeskyttet (lageret er byte-identisk før/efter). R9-testen kører alle fire R9-led i ét forløb.

## Self-review mod spec §6

Dækker: lukkede sætninger (T1), progression til ejer-ordforråd (T2), proaktiv tale kun opt-in (T3), R9 (T4). **Ikke** dækket og bevidst udeladt: «learn which approved phrases, level of detail and notification times suit this owner» (tredje trin af progressionen kræver brugsdata og er ikke et lokalt, afgrænset trin), og «Queue it only when requested» for spørgsmål der kræver en model (kræver en leveringssti, inkrement 4).
