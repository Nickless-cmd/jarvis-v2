# Klientens renderingsomkostning (2/12-2026, Bjørn: «den virker tung at loade»)

**Isoleret aktiv rundelinje** (`render-last.maal.mjs`, Chromium headless med softwareraster, mobilviewport 412 px, 6 s): `idle-aktiv-linje.md`. Tallene er RELATIVE; to kørsler gav 15,5 og 18,8 ms/s som bygget.
- Uden nogen animationer: 0,1 ms/s hovedtråd, 0 paints. Med de animationer en aktiv linje har: 15-19 ms/s og ca. 110 paint-hændelser/s.
- Shimmer (`background-position`, kan ikke køre på compositoren): 3-6 ms/s og ca. 85 af de 110 paints/s. De øvrige animationer (ikon-glimt via `mask-position`, ring, ur) udgør resten (ca. 12 ms/s).
- Et working-step-skift hvert 900 ms (sidelæns glid): ca. +1-4 ms/s, inden for støjen.

**Den kørende Desk-klient på CheifOne** (ps/top/nvidia-smi, uden belastning): renderer ca. 7 % CPU (hovedtråd 3,6 %, trådpulje 2 %, compositor 1,2 %), GPU-proces ca. 1 % CPU, GPU `sm` 0 %, GPU-proces 208 MB. Over hele sessionen (3 t 36 m): renderer 38 % af én kerne, GPU-processen 11,5 % — tungt under brug, roligt i hvile.

**Ikke målt:** renderingsomkostningen under STREAMING af en rigtig tur. Et forsøg i kontinuitetsharnessen gav identiske tal for alle pacing-former (harnessens egen driver dominerer), så det er kasseret. Til det kræves profilering af den rigtige app med fjernfejlfinding under en tur.
