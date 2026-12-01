# Rundeidentitet: kæden fra server til præsentation (maaling, 1/12-2026)

`wire.py` koerer serverens egen `translate_to_v2` paa en syntetisk legacy-stroem (4 scenarier) og skriver SSE-frames til `wire.json`
(kør fra repo-roden med conda-miljoeet ai: `python wire.py wire.json`). `rundemodel.proto.mts` koerer frames gennem klientens `streamReducer`
og tester en kandidatregel for rundetilhoer ved ankomst (kun maaling, ingen implementering): `npx vite-node rundemodel.proto.mts` fra apps/jarvis-desk.
