# Rundeidentitet: kæden fra server til præsentation (maaling, 1/12-2026)

`wire.py` koerer serverens egen `translate_to_v2` paa en syntetisk legacy-stroem (4 scenarier) og skriver SSE-frames til `wire.json`
(kør fra repo-roden med conda-miljoeet ai: `python wire.py wire.json`). `rundemodel.proto.mts` koerer frames gennem klientens `streamReducer`
og tester en kandidatregel for rundetilhoer ved ankomst (kun maaling, ingen implementering): `npx vite-node rundemodel.proto.mts` fra apps/jarvis-desk.

`persist.py` koerer `WorkContentProjection` (den gemte form) paa samme forloeb som scenarie A. Resultat:
`[thinking, text(commentary), tool_use c0, tool_result c0, thinking, tool_use c1, tool_use c2, tool_result c1, tool_result c2, thinking, text(commentary)]`.
Reglen «en ny runde begynder ved foerste blok efter en raekke tool_result» giver R1=[tænk,tekst,c0,res], R2=[tænk,c1,c2,res,res], R3=[tænk,tekst] — samme opdeling som live-reglen.
Forbehold: den gemte slutlevering staar som `commentary` (ingen `delivery`), saa slutsvarets klassificering for gemte beskeder maa komme fra andre felter (`code_answer_start`/terminal), ikke fra denne projektion.
