# Jarvis' overdragelses-harness mod Sonnets HEAD (1/12-2026)

Jarvis' egne scripts og analyse (`../2026-12-01-overdragelse/`, kopieret ind i `src/harness/*.maale-udvidet.*`) genkørt mod `605208fca`, og sammenholdt med hans arkiverede målinger (`99b34006c`). Plus et nyt scenarie, `egen-tekst-efterslaeb`, som hans scenarier ikke dækker: rundens EGEN lange tekst ligger bag pacerens front mens kaldet afsluttes og efterfølgeren ankommer.

| scenarie | Jarvis' arkiv (`99b34006c`) | HEAD før rettelsen (`runtimeBlokke=blocks`, handover = efterfølgeren FINDES) | HEAD nu (handover = efterfølgeren SES) |
|---|---|---|---|
| aktiv-foer-syntese / code: afvikling START (Δ synligt) | 2156 (−15) | 2155 (0) | 2200 (+33) |
| aktiv-foer-syntese / h80 | 2162 (0) | 2164 (+17) | 2178 (+33) |
| efterslaeb-aktiv / code | 3173 (Δ synligt 2517) | 3167 (2500) | 3171 (2517) |
| efterslaeb-aktiv / h80 | ingen afvikling | ingen afvikling | ingen afvikling |
| mekanisk-foer-visuel / code | settled ×3 | settled ×3 | settled ×3 |
| tanke-mellem / code, sidste runde settling | 7448 | 7427 | 7608 (efterfølgerens første synlige tegn) |
| **egen-tekst-efterslaeb / h80**: R0 settling mod efterfølgerens første synlige tegn | — | **2213 mod 6663 (−4450 ms)** | 6661 mod 6661 (0) |
| egen-tekst-efterslaeb / code | — | 2210 mod 2332 (−122) | 2336 mod 2336 (0) |
| egen-tekst-efterslaeb / ingen pacing | — | 2219 mod 2219 | 2210 mod 2210 |

«Afvikling START» er første frame hvor ikon/ur har opacity < 0,9. Tilstandsskiftet (`data-round-state` til `settling`) sker i samme frame som efterfølgerens første pacede tegn; faden når 0,9 ca. 2 frames senere (easing), hvilket forklarer +33 ms. I Jarvis' arkiv og i HEAD før rettelsen skete tilstandsskiftet allerede ved modtagelsen (ca. 2106 mod første pacede tegn 2144); at START dér faldt sammen med det synlige tegn var et sammentræf af modtagelse→pacer-latens og easing. Hans tre scenarier kan derfor ikke skelne modtagelse fra synlighed; `egen-tekst-efterslaeb` kan, og viste at `efterfoelgerFindes` lod linjen forlade 4,4 s for tidligt i H 80 %.
Filer: `*-rk.json.gz` (Jarvis' scripts), `egen-tekst-efterslaeb-*.json.gz`. Reproducér: se `src/harness/rundeliv.kor.maale-udvidet.mjs`, `overdragelse.analyse.mjs` og `rundeliv.kor.mjs egen-tekst-efterslaeb <variant> <ud> rk`.
