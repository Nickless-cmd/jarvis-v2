# Dokumenteret accept — Code Mode-prompten må ændres (9/12-2026)

**Beslutning:** `tests/golden/code_mode_request.json` må regenereres inden for sideopgave
`side-42c956ef7a`.

**Autorisation:** Bjørn, 9/12-2026, ordret:

> «Du har hermed eksplicit mandat til at ændre Code Mode-prompten og opdatere dens
> golden-reference inden for side-42c956ef7a. Golden-testen skal fortsat beskytte mod
> utilsigtede ændringer, men den må ikke blokere tilsigtede, autoriserede forbedringer.
> Bevar vagten og regenerér referencen efter dokumenteret accept.»

Golden-testens docstring krævede netop dette: *«opdatér IKKE golden uden at Bjørn har
accepteret at Code Mode må ændres.»* Accepten er hermed givet og dokumenteret, og dette
dokument er sporet i den commit der ændrer referencen.

## Hvad ændres

Præcis én ting i `core/services/prompt_sections/code_mode.py`, regel 14:

| Før | Efter |
|---|---|
| Reglen citerede «Målt 7/12: kun 43 % af mine værktøjsrunder havde mere end ét kald — over halvdelen sekventerede uden grund.» | Reglen siger: «Et enkelt kald er kun en fejl når det næste kald kunne være skrevet uden at kende resultatet.» |

Adfærden er uændret: standarden er stadig batch, sekventering skal stadig begrundes i én
sætning, og de tre kontrolspørgsmål før hver runde står urørt.

## Hvorfor

En permanent promptregel skal sige hvad der gælder nu, ikke hvad der blev målt engang.
Målingen fra 7/12 blev forældet (genmålt 9/12: 51,9 % enkeltrunder, men kun **3,3 %** af
dem blev fulgt af endnu et læsekald — resten var nødvendig sekvens eller mutation).
Tallet stod altså i prompten som om det beskrev en aktuel fejlrate, mens det beskrev en
historisk tilstand. Målingen bor nu i
`docs/analysis/2026-12-09-capability-awareness-fase-a-b.md` og i telemetrien.

## Hvad der IKKE ændres

- Golden-vagten bevares uændret: `system_sha256`, `tools_sha256`, `tool_names`,
  `sections` og kildevagten `code_path_source` består som gate.
- `code_routing_hint` og `code_path_source` bevares fra den eksisterende fil
  (`_BEVAREDE_NOEGLER`), så en genfangst ikke tavst sletter dem.
- Ingen sektionsliste, intet værktøjssæt og ingen andre regler røres.

## Regenerering

Kun gennem den officielle vej i `tests/code_mode_golden_capture.py`, som skriver
referencen med præcis den kode der måler den:

```
GOLDEN_REFANG=1 python -m pytest tests/test_code_mode_unchanged.py -q
```

En håndskrevet runner er ikke tilladt: den skrev engang 89.098 tegn i stedet for 28.954,
og så fryser vagten noget andet fast end det den vogter.
