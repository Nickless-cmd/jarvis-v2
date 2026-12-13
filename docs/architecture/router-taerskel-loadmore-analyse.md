# Router-tærsklen koblet til load-more-raten — hvad målingen siger

**Status: analyse, IKKE implementeret.** Målt 13/12-2026 mod den levende base
(4.545 router-beslutninger og 613 `load_more`-hændelser over 14 døgn).

Spørgsmålet var: skal `tool_router_threshold` beregnes dynamisk ud fra
load-more-raten i stedet for at stå fast på 0,380?

Målingen siger nej, af tre uafhængige grunde. Den tredje er afgørende.

---

## 1. Hvad koden gør i dag

| Sted | Hvad den gør |
|---|---|
| `core/runtime/settings.py:685` | `tool_router_threshold: float = 0.380` — statisk |
| `core/services/tool_router.py:515` | `if confidence < threshold:` → kun kerne-værktøjer |
| `core/services/tool_router.py:142` | `_CONFIDENCE_CEILING = 0.60` — konstant siden 14/11-2026 |
| `core/services/tool_router_runtime.py:19` | `_adjust_threshold()` — **findes allerede** og er dynamisk |
| `core/services/tool_router_runtime.py:47` | `run_once()` skriver `threshold_proposed` i et summary-event |

`_adjust_threshold` er altså ikke fraværende — den er **død kode i praksis**.
`run_once()` beregner et forslag og publicerer det, men skriver det aldrig til
settings. `build_tool_router_runtime_surface()` rapporterer det selv:
`"threshold_applied_by_daemon": False`.

Reglen den foreslår:

```
rate > 0.15  →  tærskel + 0.05
rate < 0.05  →  tærskel − 0.03
ellers       →  uændret
klemt til [0.30, 0.85]
```

Kørselskadence: hvert 6. time (`_INTERVAL_S`).

---

## 2. Gaten er levende — tærsklen styrer noget

`fallback_used` er **ikke** udtrykket for kerne-only: grenen på linje 515 sætter
den til `False` og skriver i stedet `fallback_reason`. Den korrekte måling er
`fallback_reason`:

| `fallback_reason` | Antal (14 d) |
|---|---|
| (tom — fuldt sæt) | 4.389 |
| `confidence-below-threshold-core-only` | 156 |

3,4 % af beslutningerne fik kun kerne-værktøjer. Tærsklen virker.

Confidence-fordelingen samme vindue: **min 0,228 · median 0,569 · max 0,588.**
Loftet på 0,60 er nået — fordelingen topper lige under det.

---

## 3. Raten dynamikken reagerer på

| Vindue | Beslutninger | `load_more` | Rate |
|---|---|---|---|
| 7 døgn | 2.126 | 346 | **0,1627** |
| 14 døgn | 4.545 | 613 | 0,1349 |

7-døgnsraten ligger **over** 0,15-grænsen. Med den nuværende regel ville
daemonen derfor foreslå `0,38 + 0,05 = 0,43` ved næste kørsel.

Dagsraterne svinger 0,072–0,325. Kun én af fjorten dage lå under 0,05.

---

## 4. Den antagede årsagskæde findes ikke i data

Justeringen hviler på: *høj load-more-rate betyder at routeren gav for få
værktøjer, altså skal tærsklen …* — men retningen er **opad**, og opad giver
færre værktøjer. Kæden forudsætter desuden at kerne-only fører til mere
`load_more`. Det gør den ikke:

| Beslutningstype | n | Andel runs med `load_more` |
|---|---|---|
| Kun kerne (under tærsklen) | 156 | **7,1 %** |
| Fuldt sæt (over tærsklen) | 4.389 | **10,4 %** |

Kerne-only-runs har **lavere** load-more-frekvens end fuldt-sæt-runs. Så
korrelationen peger den modsatte vej af den slags feedback, reglen er bygget
på. (Det er ikke et bevis for at kerne-only er harmløst — kerne-only-ture er
typisk korte, og de har færre behov. Det er et bevis for at reglen ikke kan
begrundes med dette signal.)

---

## 5. Reglen ratchet'er forbi det, der kan passere

Simuleret med de faktiske 7-døgnsrater ved 6-timers kadence fra 0,38:

| Tidspunkt | Tærskel |
|---|---|
| start | 0,38 |
| efter 14 dage | **0,68** |
| antal justeringer | 6 |

Fordi 12 af 14 dage lå over 0,05, er der ingen vej tilbage: nedjusteringen
kræver rate < 0,05, og det skete ikke én gang i perioden.

Hvad tærsklen betyder for udfaldet, målt på de samme 4.545 beslutninger:

| Tærskel | Fuldt sæt | Kun kerne |
|---|---|---|
| 0,38 (nu) | 96,6 % | 3,4 % |
| 0,43 (daemonens næste forslag) | 91,0 % | 9,0 % |
| 0,58 | 43,7 % | 56,3 % |
| 0,78 | 0,0 % | 100,0 % |

**Max confidence i data er 0,588.** Enhver tærskel over 0,59 giver 100 %
kerne-only — routeren kan ikke længere åbne, uanset beskeden.

Det er præcis samme fejlklasse som loftet, der blev fjernet 14/11-2026
(`_CONFIDENCE_CEILING`): en multiplikator koblet til routerens eget
fejlsignal, med omvendt fortegn, der lukker sig selv. Dengang faldt loftet
0,534 → 0,396 og 47 % af turene fik kun kernen. Nu ville tærsklen stige til
0,68 og gøre det samme — blot langsommere og sværere at se, fordi den flytter
0,05 ad gangen.

---

## 6. Hvad der skulle være sandt for at gøre den dynamisk

En kobling til load-more-raten kan først forsvares når alle tre er målt:

1. **Retningen er målt, ikke antaget.** Kerne-only skal føre til *mere*
   `load_more` i samme eller næste run. I dag: 7,1 % mod 10,4 % — modsat.
2. **Tærsklen har et loft under den opnåelige confidence.** 0,85 er over
   0,588, altså over «intet kan passere».
3. **Der findes en vej tilbage.** Med 6-timers kadence og ±0,05 skal
   ratchet'et dæmpes eller gøres afhængigt af afstanden til loftet — ellers
   er nedjusteringen (kræver rate < 0,05) i praksis uopnåelig.

Indtil da står tærsklen fast på 0,380, og daemonen bliver ved med at
**foreslå** uden at anvende. `tests/services/test_tool_router_runtime.py`
låser at den ikke anvender.

---

## Se også

- `core/services/tool_router.py` — `_CONFIDENCE_CEILING` med målingen bag
- `docs/architecture/OVERVIEW.md`
