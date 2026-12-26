# Unified Inbox: væksten 236 → 403/416 åbne rækker og kriterium 8

Kun læsning på CT105 (`mode=ro`). Ingen grænseændring, ingen sletning, ingen flagændring, ingen migrering.

## Status nu (26/12, målt på CT105)

| status | rækker |
|---|---|
| aaben | 416 (403 ved rev4.1-installationen) |
| afgjort | 24 |
| afsluttet_af_kilde | 720 |
| done | 1.487 |
| drop | 1.988 |
| udloebet | 5 |

Åbne rækker fordelt på ejer og kildetype:

| ejer | kildetype | åbne | kræver handling | vist | leveret | ældste | nyeste |
|---|---|---|---|---|---|---|---|
| K | vaekning | 193 | 0 | 193 | 193 | 21/12 | 25/12 |
| K | digest | 2 | 0 | 2 | 2 | 24/12 | 24/12 |
| L | digest | 87 | 0 | 87 | 87 | 21/12 | 26/12 |
| L | nexus | 71 | 0 | 71 | 71 | 17/12 | 25/12 |
| L | worktree_decision | 20 | 0 | 20 | 20 | 24/12 | 24/12 |
| L | scheduled | 13 | 0 | 13 | 13 | 18/12 | 19/12 |
| L | routine_event | 7 | 0 | 7 | 7 | 20/12 | 24/12 |
| L | genstart | 4 | 0 | 4 | 4 | 14/12 | 23/12 |
| L | run_closure | 3 | 0 | 3 | 3 | 20/12 | 25/12 |
| L | vaekning | 2 | 0 | 2 | 2 | 18/12 | 20/12 |
| L | background_attention | 1 | 0 | 1 | 1 | 28/11 | 28/11 |
| ukendt id | vaekning/wakeup/genstart | 13 | 0 | 13 | 13 | 5/12 | 26/12 |

L = Discord-id, K = kanonisk id.

## Hvad der vokser, og hvorfor

* **K (195):** næsten udelukkende `vaekning`-rækker (193). De er skrevet af den nuværende producent direkte
  under det kanoniske id. De har været synlige og leveret, og ingen kræver handling. De er altså en
  *aldrig lukket* kø, ikke en kø af ubehandlede forpligtelser.
* **L (208):** mest digests (87, udløber 28/12–2/1, ingen udløbet endnu), `nexus` (71, gamle), og
  `worktree_decision` (20, én dag). Ingen kræver handling.
* **Dubletter:** ingen dubletter på `kilde_id` blandt åbne rækker.
* **Udløb:** 5 rækker er udløbet i alt. Ingen åbne rækker er forbi `expires_at`. Væksten skyldes ikke manglende udløb
  men at kun få kildetyper har udløb overhovedet.
* **Ubehandlede forpligtelser:** 0 af de 416 har `kraever_handling=1`.

## Forårsager slukket alias-læsning K-ophobning?

Nej, ikke på de data der kan måles:

* K-rækkerne er `vaekning`, og de ophobes både før pilotflaget (rækker fra 21/12), mens alias-læsning var tændt
  og efter det blev slukket (24/12 21:30). Oprettelsesraten ændrer sig ikke ved flaget; producenten skriver K
  uanset.
* Alias-læsning styrer hvad en **L-kalder** ser. K-rækker er synlige for en K-kaldende læser uafhængigt af flaget.
  193 af 193 K-vaekning-rækker har `vist_at` og `leveret_at`.
* Væksten på L-siden er worktree-beslutninger, daglige digests og nexus-rækker som ingen lukker. Det er
  producent-/forbrugerhygiejne (ingen afslutter dem), ikke flagvirkning.

**Begrænsning:** jeg har ikke en tæller for «hvor mange gange en L-kalder forsøgte at læse en K-række og fik
ingenting». Konklusionen bygger på rækkernes tilstand (vist/leveret/kræver handling), ikke på læsekaldene.

## `rollback_usikker()` uden `skriv_t0`

Vagtens regel: uden `skriv_t0` (kanonisk skrivning aldrig startet) er rollback «sikker», fordi der ikke findes
K-rækker efter t0 der kunne blive usynlige. Men producenterne skriver allerede K uafhængigt af
`inbox_kanonisk_skrivning`, så *K-rækker findes* uden at `skriv_t0` er sat.

Vurderet ud fra faktisk synlighedstab ved et rollback (alias-læsning forbliver slukket, ingen K-læser fjernes):

* K-rækker der kræver handling: **0**.
* K-rækker der ikke er vist eller leveret: **0** af 195.
* Dvs. det faktiske synlighedstab ved rollback er i dag 0, og vagtens «sikker» er korrekt, men *tilfældigt*:
  den er sand fordi alle K-rækker allerede er set, ikke fordi prædikatet ved det.

**Forslag (ikke implementeret, kræver mandat til vagtændring):** lad `rollback_usikker()` måle direkte:
antal åbne K-rækker med `kraever_handling=1` eller `vist_at IS NULL`, uden at kræve `skriv_t0`. Uden `skriv_t0`
skal `id>maxid`-antagelsen erstattes af «alle åbne K-rækker». Ellers kan et fremtidigt producent-K-skriv, der
ikke er set endnu, blive kaldt «sikker».

## Kriterium 8

Grænsen 400 er ikke hævet. 416 åbne rækker ligger over den; kriterium 8 er klassificeret som dataintegritet,
og tallet er nu mest et mål for ulukkede digests/vaekning, ikke for et fejlende kald. Beslutning om grænse eller om
en lukkeregel for `vaekning`/`digest`/`nexus` ligger hos Bjørn.

## Ikke undersøgt

* Om `agentring_wake`-producenten stadig kører på CT105 og hvor mange rækker/døgn den giver.
* Læsekald fra L-callers mod K-rækker (se begrænsning).
