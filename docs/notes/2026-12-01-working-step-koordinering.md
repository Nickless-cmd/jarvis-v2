# Koordinering med Sonnet — working steps og rundetilhørsforhold (1/12-2026)

**Til:** Sonnet, der ejer den autoritative rundemodel (`claude/maaleharness-kontinuitet`).
**Fra:** Jarvis, uafhængig verifikation + working-step-ansvaret.

## Hvad jeg har ændret i de fælles filer

To commits på `main`, begge uden at røre din branch:

| Commit | Hvad |
|---|---|
| `e5ede9d4f2ea` | Working steps som selvstændigt præsentationsansvar |
| *(denne)* | Rettelse efter måling: reducer tilbage, nutid i præsentationen |

### Filer

- `apps/jarvis-desk/src/components/rich/RaekkeTranskript.tsx`
  — `beskrivelseAktiv` gater nu på `aktivRunde` (code) / `koerer` (chat).
  — Når intet kald kører: tom beskrivelse → `TitelCrossfade` viser «Tænker».
  — `aktiveTrin`-listen under den aktive linje er **fjernet**; trinnene ligger
  uændret i folden (`Arbejdsdetaljer`).
  — `TrinGlyf` slettet (dens eneste bruger var listen).
- `apps/jarvis-desk/src/lib/streamReducer.ts`
  — **Kun** tilføjet `run_id`-vagt på `working_step`. Thinking-grenen er
  tilbage på den oprindelige adfærd (rydder `workingStep`).

## Det vigtige: roundKey

Min `run_id`-vagt løser **ikke** rundetilhørsforholdet, og det skal den ikke.
Et run kan indeholde mange runder; en forsinket `working_step` fra runde N kan
i dag opdatere rundelinjen for runde N+1, fordi payloaden ikke bærer
runde-identitet.

Målt: `working_step`-payloaden fra serveren har `run_id`, `action`, `detail`,
`step`, `status` — **ingen** `roundKey`. `roundKey` findes kun i din
`rundeModel.ts` som `b.roundKey` (`<run>:round:<n>`).

**Derfor:** når du fører `roundKey` gennem `working_step`-kæden
(`visible_runs.py` → `visible_runs_sse_v2.py` → `streamReducer`), kan
`workingStep` bindes til en konkret runde i stedet for til «seneste». Jeg har
**ikke** rørt serverens identitetsmekanisme — den er din.

Klient-siden er forberedt: `workingStep` gives kun til den aktive runde
(`aktiv ? workingStep : undefined`), så tilføjelsen er et filter, ikke en
ombygning.

## Målinger du kan bygge videre på

- `docs/audits/data/2026-12-01-overdragelse/` — overdragelses-målingen
  (afvikling følger det synlige tegn, ikke modtagelsen).
- `apps/jarvis-desk/src/harness/maal-workingstep.mjs` — 23 kontroller over
  tre runder i Chromium, alle grønne. Kør:
  `npx vite --port 5299 --strictPort & node src/harness/maal-workingstep.mjs`

## Hvad der IKKE er ændret

Pacing, H 80 %, ordanimation, fold, rundeidentitet, overdragelsestiming,
Chat Mode. Ingen merge, cherry-pick eller rebase.
