# Scenarie 19 og 33 — resultat (kandidat ed27bc147)

Måleform: `pytest` kunne ikke startes i denne runtime (sandbox-wrapperen gav «bwrap: Can't chdir» på alle pytest-kald).
Testfunktionerne er i stedet kaldt direkte med `python3 -I` (samme assertions, ingen pytest-runner). Kør dem igen med
`python -m pytest tests/test_flade_stream_gate_all_surfaces.py tests/test_flade_prosa_byte_for_byte.py` for runner-bekræftelse.

## Scenarie 19 — række 19: «split markers/JSON at arbitrary SSE deltas»
1. Før: Delvis. Kun `stats` dækket (tests/test_flade_stream_gate_segmentation.py).
2. Målt: ny tests/test_flade_stream_gate_all_surfaces.py — for table, stats, control, form × {fenced, bare `jarvis-ui {…}`, brudt}
   (12 cases) ALLE to-delte split, ALLE tre-delte split, tegn-for-tegn og 100 tilfældige fragmenteringer == usplittet strøm;
   plus 4 tests: gyldig flade bevares (ingen degradering), brudt flade lækker ikke rå JSON/sentinel. Resultat: 16/16 grønne (direkte kald).
3. Mangler: måling er på serverens FladeReleaseGate. Klientens egen SSE-parser/DOM er ikke målt her (ligger i browser-harnessen).
4. Anbefalet status: **Bestået** for gate-niveau (matrix-række opdateret med forbehold om klient-parser). Skal Jarvis kræve klient-niveau: fortsat Delvis.

## Scenarie 33 — række 33: «final prosa preserved byte-for-byte»
1. Før: Delvis; byte-sammenligning mod streamet tekst ikke gjort.
2. Målt: ny tests/test_flade_prosa_byte_for_byte.py — 9/9 grønne (direkte kald): 7 prosa-varianter (unicode, emoji, CRLF, trailing ws, kodeblok, tom)
   er `.encode()`-identiske i stream (usplittet + 50 fragmenteringer) og `normalisér`; prosa omkring gyldig flade uændret (100 fragmenteringer);
   prosa omkring brudt flade byte-identisk, stream == normalisér.
3. Mangler: selve gem→genindlæs-runden (DB/message-store) og browser-reload er ikke byte-sammenlignet (ingen live-DB-test tilladt; harness ikke kørt).
   `normalisér` er persistens-projektionen, ikke et faktisk store-roundtrip.
4. Anbefalet status: **fortsat Delvis** (matrix-række uændret).
