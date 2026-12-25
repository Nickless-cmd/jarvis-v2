# Owner-identitet: Discord-id (L) → kanonisk bruger (K) — kortlægning, migrations- og rollback-plan (25/12-2026)

**Status:** analyse og plan. Intet er aktiveret eller migreret; `canonical_token_generation_pilot` er uændret SLUKKET i produktion.
**Forkortelser:** L = `1246415163603816499` (Discord-id, legacy), K = `cec46ec0…0002` (`users.user_id`, `users.id`=15, owner, workspace `bjorn`).

## 1. Hvad overgangen faktisk er

Overgangen er ikke en dataflytning, men et skifte i hvilken streng `claims['sub']` bærer. Det afgør alt andet:

* **Middlewaren bevarer L som rå kontekst-id for en K-token** (`jarvisx_user_routing.py`, `find_user_by_discord_id(sub)` → ingen → `user_db.get_user(sub)` → `discord_id` → `find_user_by_discord_id`; `bound_user_id = user.discord_id`). Verificeret på CT105: `get_user(K).discord_id == L`, `find_user_by_discord_id(L).workspace == 'bjorn'`, `resolve_canonical_identity(L) == K == resolve(K)`.
  Alt der læser `current_user_id()` / kontekst-id'et ser derfor L både før og efter. De fem øvrige konti (lotte, rune, michelle, mikkel, jannie) kører allerede på K-tokens (`users.id` 1,2,16,17,18) gennem samme middleware.
* **Kun kode der læser `claims['sub']` DIREKTE** ser en ny værdi. Det er 31 steder i 24 filer (liste nedenfor).
* Krypteringsnøgler til sessionstekst bygger på det RÅ id (`create_chat_session`: «RÅ id: krypteringsnøglen … bygger på det»). Enhver sti der binder K som kontekst-id i stedet for L ville kryptere/dekryptere med en anden nøgle. Middlewarens L-binding er derfor en bærende invariant, ikke en detalje.

## 2. Datakort (CT105, skrivebeskyttet optælling pr. identitetskolonne, 25/12 08:30)

| Område | Tabel.kolonne | L | K | Læsning |
|---|---|---|---|---|
| Samtalehistorik | `chat_messages.user_id` | 230.211 | 17.188 | rå L dominerer; sessionens ejer er K |
| Sessioner | `chat_sessions.owner_user_id` | 1 | 613 | **kanonisk** (P1-migrering + `session_owner`) |
| Hukommelse/retrieval | `private_brain_records.user_id` | 374.673 | 0 | rå L |
| Hukommelse | `sensory_memories.user_id` | 5.083 | 518 | blandet |
| Hukommelse | `cognitive_experiential_memories`, `reasoning_conclusions`, `recall_*` | 0 | 1.465 / 1.549 / 52.217 | kanonisk K (allerede migreret) |
| Kørsler/omkostning | `visible_runs.user_id`, `costs.user_id`, `api_request_log` | 10.344 / 71.154 / 105.288 | 70 / 621 / 0 | rå L |
| Inbox | `inbox_items.bruger_id` | 4.272 | 290 | alias-læsning TIL (L+K), skrivning FRA |
| Agenter/mandater | `agent_*.owner_user_id`, `agent_assignment_mandates.issuer_principal` | ~99 % | ~0,4 % | rå L (696 L / 7 K på `issuer_principal`) |
| Rutiner/opgaver | `routines`, `routine_runs`, `routine_deliveries`, `scheduled_tasks` | 0 | alle | kanonisk K |
| Enheder/notifikation | `enheder`, `device_tokens`, `web_push_subscriptions`, `notifikationer`, `notifikations_valg` | alle/de fleste | få | rå L |
| Fladeevidens | `flade_late_tickets.principal` | 0 | alle | kanonisk K (`canonical_principal`) |

Konklusion: **data forbliver nøglet på L**, og de allerede kanoniske områder (sessioner, rutiner, opgaver, fladeevidens, nyere hukommelse) er K. En token-overgang flytter ingen række; migration af de rå L-nøgler er et separat, ikke-godkendt spor.

## 3. De 31 direkte `claims['sub']`-forbrugere, klassificeret

**A. Allerede bygget til K (sammenligner `sub` med kanonisk principal) — en legacy owner-token FEJLER i dag, en K-token virker:** `widget_live_authority`, `flade_action_manifest` (kræver owner), `chat_run_streams:300` (account_generation), `protected_attachment_stream`, `flade_deferred_turn`, `routine_pause_transaction`, `flade_ack_authority`, `flade_late_followup`, `flade_late_positive`, `jarvisx_processes.operator_wakeup_fired` (`get_user_row(sub)`: L → 403, K → ok). Overgangen **åbner** altså owner-funktioner.

**B. Rå L-nøglede registre og lister — overgangen BRYDER dem uden alias-opslag:**
1. **Desk-broen (`jarvisx_bridge`)**: klienten registrerer `user_id` fra `whoami` (= `claims['sub']`, `jarvisx_authtokens:126`); serveren kræver `sub == registreret user_id` (1008) og dispatcher med KONTEKST-id'et (L). Registry og dispatch er rå (ingen `canonical`/`alias` i filerne). Med K: registrering under K, dispatch under L → `operator_bash`, computer-use og browser-værktøjer finder ingen bro. **Højeste risiko; skal rettes før enhver aktivering.**
2. **`desktop_stream._bruger_id`** (`sub`) og **`voice_live`** (`bruger = sub`): sessioner/billetter bundet til K i stedet for L → delt historik (messages K vs L) og krypteringsnøgle-afvigelse. Skal bindes via middlewarens principal, ikke rå `sub`.
3. **Enhedspairing/enhedsliste (`auth_enheder:140`, `auth.py:203`, `device_pairing`)**: eksisterende enheder (`enheder` 9 L, `device_tokens` 3 L, push 2 L) er L-nøglede; nye vil blive K → to rækker pr. enhed uden alias-læsning. Opaque refresh-tokens for legacy afvises når piloten er TIL.
4. **MCP**: principal = `jarvis_user_id` (= sub); `principal_mandate.resolve(uid)` og `_MCP_SESSION_IDS[uid]` er nøglet på den; mandater er 696 L / 7 K. **Uverificeret** om opslaget er alias-bevidst — skal testes.
5. **Nexus**: `nexus_request_metadata.principal = sub`, `nexus_surface` JIT-sammenligning `sub == uid` (ikke-scopet Nexus-JIT fejler synligt med piloten TIL). `nexus_task_comments.principal_id` har 1 L-række. **Uverificeret.**
6. `attachment_authorization`, `users.py` (audit-actor), `security_headers:152`: returnerer `sub` til sammenligning/revisionsspor — skal afstemmes mod K/L-former i logs og ejerskab.

**C. Proceslokale registre/caches/aktive kørsler:** broforbindelser (rå, i hukommelsen, droppes ved re-login), `_MCP_SESSION_IDS`, `inbox_identity`-cache (60 s, frisk læsning til autorisation), aktive kørsler (kontekst bundet ved start til L → upåvirkede), vagt/telemetri (nøgler uændrede).

## 4. Læse- og skrivestier (opsummering)

| Sti | Læsning | Skrivning |
|---|---|---|
| Hukommelse/retrieval | L (kontekst) — uændret | L — uændret |
| Chat-historik | via session (K) + `chat_messages.user_id` L — uændret | L (kontekst) — uændret |
| Inbox | alias-bevidst (L+K) — uændret | producenter L, skrivning FRA — uændret |
| Rutiner/opgaver | K via `resolve_canonical_identity` — uændret | K |
| Sessioner | K | K (invarianten; `ejer=` kun intern) |
| Flader/ACK | K via `canonical_principal` | K (tickets) |
| Bro/desktop_stream/voice/enheder/MCP/Nexus | **rå `sub`** → ÆNDRES | **rå `sub`** → ÆNDRES |

## 5. Plan (ingen trin aktiverer noget i produktion før eksplicit mandat)

**Trin 0 — allerede gjort (denne session):** server-ACK-kæden demonstreret end-to-end i et isoleret miljø med piloten tændt kun i test-DB'en, med token fra den autoritative login-rute (`tests/test_flade_ack_kaede_isoleret.py`, 6 tests); `test_old_reader_…` bruger nu en fast historisk commit.

**Trin 1 — kanonisk opslag i de rå registre (kode, bag ingen flag; identitetsbevarende fordi L og K opløses til samme K):**
1.1 Bro: registrér og dispatch via ÉN opløsning (`inbox_identity.kanonisk_ejer`/`canonical_principal`), og tillad `sub`-tjekket når begge opløses til samme K. Accept: test hvor klient registrerer K og server dispatcher L (og omvendt) finder forbindelsen; fremmed bruger finder den ikke; 0 ændringer i opførsel for L-klienter.
1.2 `desktop_stream`/`voice_live`: bind kontekst-id fra middlewarens principal (L), ikke rå `sub`. Accept: samme krypteringsnøgle og samme `chat_messages.user_id` for L- og K-token (parret test).
1.3 Enheder/pairing/refresh: alias-bevidste opslag (L+K); nye rækker skrives i den form eksisterende rækker har indtil en separat migrering. Accept: eksisterende enhed findes under begge id'er; ingen dublet.
1.4 MCP-mandat og Nexus-principal: afklar og test alias-bevidsthed. Accept: owner har samme mandater med L- og K-token.
1.5 **Statisk vagt**: en test der fejler hvis ny kode læser `claims['sub']` uden for en godkendt liste (AST, som session-ejer-vagten).

**Trin 2 — tør prøvekørsel (isoleret server + isoleret DB, piloten tændt DER):** smoke-matrix over alle rutefamilier i §3 med en K-owner-token fra login. Accept: 0 uventede 401/403/404 mod en L-token-baseline; ACK-kæden (inkl. sen positiv og feedback i næste tur) grøn; bro-dispatch virker.

**Trin 3 — produktionsvindue (KRÆVER separat mandat):** (a) før-måling: antal `claims`-afvisninger, bro-forbindelser, aktive enheder, vagtens status; (b) flag TIL i stille vindue (ingen aktive kørsler); (c) owner logger ind med email på Desk, PWA, mobil og MCP/enheder paires igen; (d) accept: bro forbundet under kanonisk id og `operator_bash` virker, chat sender/streamer, første ACK `rendered` accepteret og `interactive_ready` registreret, inbox-alias-målingerne uændrede (vagt grøn), 0 `account generation unavailable` for aktive klienter efter re-login, ingen række ændret i `chat_messages`/`private_brain_records`-fordelingen (L/K-tal identiske ±nye rækker).

**Rollback (flag FRA):** reader-first: stemplede tokens forbliver gyldige og fornyes med samme generation; legacy-tokens accepteres igen. **Tilbagekaldelse overlever rollback:** `jti`-blokeringslisten er uafhængig af flaget (test `test_rollback_af_piloten_genaktiverer_ikke_et_tilbagekaldt_token`). **Restrisiko:** legacy-tokens UDEN `jti` (Bjørns gamle owner-tokens) kan ikke tilbagekaldes enkeltvis; de bliver gyldige igen ved rollback. Beslutning før trin 3: enten (i) roter signeringshemmeligheden ved rollback (alle logger ind igen), eller (ii) accepter at gamle jti-løse tokens genaktiveres, eller (iii) registrér og blokér kendte jti-løse tokens via kontolevetid/`iat`-grænse (kræver kodeændring i `verify_token`). Accept for rollback: efter flag FRA er tokens, der var tilbagekaldt før eller under vinduet, stadig afvist; bro, chat og ACK fungerer for både stemplede og (efter beslutningen) legacy-tokens.

## 6. Hvad der IKKE er undersøgt og skal måles før trin 3
MCP-mandatopslagets alias-bevidsthed, Nexus-principalens form, mobil/PWA-tokenlagring og -fornyelse, `attachment_authorization`/`security_headers` som revisionsspor, og om nogen planlagte job kører med et token (ikke kontekst) som identitet.

## 7. Vedvarende `iat`-grænse mod genaktivering af gamle legacy-tokens ved rollback (IMPLEMENTERET 25/12-2026 på main, ikke deployet, ingen grænse sat)

**Problemet.** Med piloten TIL afvises legacy-tokens (uden `canonical_generation`) af `verify_token`; slås piloten FRA igen, accepteres de igen. Tilbagekaldte tokens (på `jti`-listen) forbliver afvist, men legacy-tokens UDEN `jti` — bl.a. ejerens gamle tokens — kan ikke tilbagekaldes enkeltvis og genaktiveres derfor ved rollback.

**Idé.** En monoton, vedvarende nedre grænse `legacy_token_min_iat` (`runtime_state_kv`): et token UDEN `canonical_generation` og med `iat < grænsen` afvises uanset pilotens tilstand. Alle tokens bærer allerede `iat` (kravet er påtvunget i `verify_token`: `options={"require": ["sub","exp","iat"]}`).

**Hvad den vil gøre.** Sættes ved flaget TIL (grænse = tidspunktet). Efter rollback er gamle legacy-tokens stadig døde; nye legacy-tokens udstedt EFTER grænsen (piloten FRA) er gyldige; stemplede tokens påvirkes ikke. Ejeren skal logge ind igen efter en rollback — det er prisen og tilsigtet.

**Steder den SKAL håndhæves (ellers er den omgåelig):** `verify_token` (primær), `token_renewal.renew` (accepterer udløbne tokens — en fornyelse må ikke genoplive et token under grænsen), opaque refresh (`refresh_tokens`: poster uden `canonical_generation` bærer udstedelsestidspunkt), device-pairing-tokens, API-nøgler uden `jti`. WebSocket/bro og MCP bruger `verify_token` og arver den.

**Risici og afgrænsninger.**
* Blandet kodeversion: en gammel læser kender hverken grænsen eller generationen (samme forbehold som i dag, jf. `test_old_reader_ignores_generation…`).
* Urskævhed: grænsen sammenlignes mod serverens eget `iat`-stempel (samme vært), ikke klientens ur; kun tokens udstedt af SAMME udsteder.
* Monotonicitet: grænsen må kun hæves; en sænkning er en eksplicit, auditeret handling (ellers genåbnes problemet).
* Atomicitet: grænsen skal skrives i samme skridt som flaget (eller før), så der ikke findes et vindue hvor piloten er FRA og grænsen ikke er sat efter en rollback.
* Omfang: en grænse dræber ALLE ældre legacy-tokens, også dem der ikke er mistænkelige (mobil, MCP, enheder) — skal indgå i vinduets kommunikation.

**Acceptkriterier hvis den bygges:** (1) legacy-token med `iat` før grænsen afvises med piloten både TIL og FRA; (2) stemplet token med samme `iat` accepteres; (3) legacy-token udstedt efter grænsen accepteres når piloten er FRA; (4) `renew` og opaque refresh kan ikke omgå grænsen; (5) grænsen kan ikke sænkes uden et auditeret kald; (6) manglende/ulæselig grænse = ingen grænse (fail-open på selve grænsen, men fail-closed på resten); (7) ingen ændring af opførsel når grænsen ikke er sat.

**Implementeret** i `core/services/legacy_token_floor.py` (nøgle `legacy_token_iat_floor` + revisionsliste `legacy_token_iat_floor_audit` i `runtime_state_kv`), håndhævet i `verify_token`, `token_renewal.renew` og opaque refresh (`refresh_tokens` får `issued_at`; poster uden `issued_at` afvises når en grænse er sat). Pairing-/API-nøgle-tokens er JWT'er og går gennem `verify_token`. Serviceprincipal-tokens og stemplede tokens er undtaget. Afvigelse fra kriterium 6: ingen nøgle = ingen grænse (uændret adfærd), men en nøgle der ER sat og er ulæselig/ugyldig afviser legacy-tokens (fail-closed). Ulæselig grænse repareres kun af det eksplicitte, reviderede `lower_floor`. `raise_floor` er atomisk (`BEGIN IMMEDIATE`), kan ikke sænke, ikke ligge i fremtiden, og kræver årsag + aktør; en sænkning er et separat kald. Læsning er frisk mod DB (ingen proces-cache). Verificeret: ingen grænse, grænse med pilot TIL/FRA, rollback, manglende/ugyldige/fremtidige `iat`, ugyldige grænseværdier, ny proces, 40 samtidige hævninger (ubrudt revisionskæde), fornyelse, refresh, HTTP 401 med årsag; seks mutationer fanget. **Grænsen er IKKE sat i produktion** — sættes af `raise_floor` ved pilotens aktivering efter særskilt mandat.


## 8. Status trin 1.2 (25/12-2026) — `desktop_stream` og `voice_live`

* **`desktop_stream` er FIKSET:** ruten er en remote-desktop (X-session pr. `(privilege, bruger)` + display afledt af nøglen), ikke chat-historik. Jarvis' egne desktop-værktøjer nøgler på kontekst-id'et (L); streamen nøglede på rå `sub`. En K-token ville få en anden X-session og et andet display end det Jarvis arbejder på (og et medlem har i dag en nøgle der aldrig matcher hendes værktøjer). `_bruger_id` bruger nu `kontekst_id(sub)` (spejler middlewaren). Konsekvens for medlemmer: deres stream-nøgle skifter fra K til deres eksterne id, så den matcher værktøjerne; en eventuel eksisterende, kørende medlems-X-session under den gamle nøgle forældreløses (display-registret bevarer posten).
* **`voice_live` er IKKE en data-nøgle-fejl:** agent-billetten SKAL bære kalderens egen `sub` og generation (ingen omskrivning/hævning) og kaldes bagefter gennem `/chat/stream/v2`, hvor middlewaren binder kontekst-id'et. Rå `sub` bevares derfor bevidst; LiveKit-etiketten (`bruger-…`) er nu kanonisk, så L og K ikke giver to identiteter. Klassificeret som PROTOKOL i vagten med begrundelse.
* **Vagten:** udestående rå nøgle-forbrugere er nu to: `nexus_request_metadata.verified_token_metadata` og `attachment_authorization.current_verified_principal`.

## 9. Status trin 1.3 (25/12-2026) — enheder og pairing

**Måling:** enheds-rækkerne (`enheder`, `enheds_anmodninger`, `device_tokens`, `web_push_subscriptions`) nøgles på det KONTEKST-id middlewaren binder (L), og alle HTTP-ruter (`/api/auth/enheder`, `/push/*`, browser-anmodninger) læser det via `current_user_id()` — de er allerede identiske for en L- og en K-token og kræver ingen ændring (pinnet af test). To steder læste tokenets rå `sub` og sammenlignede den med kontekst-id'et:

* **Parring af telefon** (`auth.pair_create`): `sub != kontekst-id` → 401 for enhver token der bærer det kanoniske id. Det gælder allerede i dag de fem medlemmer (deres tokens er kanoniske), og ville gælde owner efter piloten. Desuden krævede `create_pairing` at generationen hørte til KONTEKST-id'et i stedet for til tokenets principal.
* **Registrering af computer / app_id-token** (`auth_enheder._token_med_app_id`): samme `sub != uid` → intet token med `app_id` (enheden tilføjet men «usynlig for kontrollen»); og tokenet blev udstedt for kontekst-id'et, ikke principalen (generation passede ikke), og `_husk_jti` bogførte på det forkerte id.

**Rettet:** `samme_identitet(sub, kontekst-id)` i stedet for streng lighed; `create_pairing(..., principal=)` adskiller ENHEDS-ejeren (kontekst-id, uændret nøgle) fra den PRINCIPAL telefonens token udstedes for (tokenets egen `sub` + dens generation); `redeem` registrerer telefonen under kontekst-id'et og udsteder for principalen; app_id-tokenet udstedes for kalderens egen `sub`. Opaque refresh: owner-rollen findes nu via `kontekst_id` (før: en kanonisk principal blev «member»), og `revoke_all` rammer alle id-former (rå/kanonisk/kontekst) i indekset. Ingen ny enheds-række oprettes under K: hver telefon/computer har præcis én række, under kontekst-id'et.

**Test:** `tests/test_enheder_pairing_identitet.py` (rigtig login, middleware og routes i isoleret DB): K-token med generation parrer (telefon-token bærer K + generation, række under L, `maa_bruge_kode` sand, ingen K-række); legacy-owner-token uændret; K-token uden generation (pilot FRA) kan nu også parre og begge former ser samme enhedsliste; generation der ikke hører til principalen afvises; slettet principal giver ingen telefon; computer-registrering udsteder token for K med generation + app_id; refresh/revoke på tværs af former. Mutationstestet (sub-tjek tilbage til streng lighed, `registrer_telefon` på principal, rolleopslag uden `kontekst_id`).

**Ikke gennemgået og stadig åbent:** afsendersiden af push/telefon-vækning (`push_dispatcher`, `phone_wake`, `device_presence`, `user_activity`) læser rækker for det id kalderen sender; for owner er det L (uændret), men målet for notifikationer til medlemmer er ikke verificeret.

## 10. Status trin 1.4 (25/12-2026) — MCP-mandater og Nexus-principal

**Målt (kode + tests, intet produktionsflag):**

1. **`principal_mandate.PRINCIPAL_MANDATES` er nøglet på rå Discord-id'er.** En kanonisk token bærer `users.user_id` som principal, så opslaget missede mandatet og faldt tilbage på rollens BREDERE standard. Konkret, i dag: **Mikkel** (member, mandat `delegation=none`) får rollens `read-only`, fordi hans token er kanonisk. For owner er rollens standard og mandatet ens (`trust`/`any`), så der er ingen forskel — men filen er en indsnævringskontrakt, og den virkede ikke for medlemmer. Rettet: `_explicit_mandat` finder posten under begge id-former (`samme_identitet`), bruger den SMALLESTE pr. akse hvis flere poster rammer samme ejer, og en akse en post ikke nævner indsnævrer ikke. Mandater kan stadig kun indsnævre.
2. **Nexus `resolve_registered_owner` sammenlignede `owner.discord_id == uid`:** en K-principal for ejeren fik intet Nexus-mandat (faldt til den eksterne kontrakt). Rettet med `samme_identitet`; den returnerede principal er det PRÆCISE id der blev præsenteret, og fremmede, workspace-navne, rolle-navne og tvetydige id'er får intet.
3. **Tilbagekaldelse (`_revocations`) sammenlignede rå id:** en tilbagekaldelse af ejerens Discord-id kunne omgås med den kanoniske token (og omvendt). Rettet (`_er_tilbagekaldt`): rå lighed som før + `bro_noegle` for brugerkonti; `external:`-principaler og interne navne (`jarvis`) opløses aldrig. En ulæselig liste er stadig fail-closed; ejer-beviset i den gren (`_er_beviselig_ejer`) gælder nu begge id-former.
4. **MCP-sessionen** nøgledes på rå principal og bandt rå principal som kontekst-id: en K-principal ville skrive under K (anden krypteringsnøgle/`user_id` end resten af systemet) og få en SEPARAT samtale fra sin L-form. Rettet: registeret nøgles kanonisk (samme ejer = samme samtale, to forskellige principaler aldrig), konteksten og `force_user_id` er kontekst-id'et (som middlewaren). `maa_laese_session` brugte allerede den autoritative ejerskabskontrakt og kræver ingen ændring.

**Test:** `tests/test_trin14_mcp_nexus_identitet.py` (13 tests); alle fire rettelser er mutationstestet. Eksisterende `test_principal_mandate`, `test_nexus_*`, `test_mcp_server` er uændret grønne.

**LØST 25/12-2026 (kode på main, ikke deployet): Nexus-JIT og piloten.** Jarvis' interne principal har ingen `users`-række og dermed ingen generation. Løsningen er en snævrere TOKENFORM i den eksisterende arkitektur (`core/services/service_principal_token.py`), ikke en undtagelse: claimet `service_principal` (= `sub`) erstatter `canonical_generation`, og registret (`INTERNAL_PRINCIPALS` + `resolve_principal`: aktiv, intern, ikke tilbagekaldt) er autoriteten ved HVER verifikation. Rollen tages fra registret, ikke fra claimet; tokenet er ≤ 900 s, har altid `jti`, kan ikke bære generation, er bundet til `nexus_surface=internal`, og middlewaret afviser det på alle stier uden for `/nexus` (en indstramning også med piloten FRA). `nexus_jit.is_jit_claims` kræver serviceformen, så `nexus_jit` smuglet ind via `extra_claims` intet er værd. Ingen ejer-imitation: `sub` er `jarvis`, aldrig ejerens L/K-id. Verificeret mod den rigtige app (pilot TIL/FRA/rollback, HTTP 200 på `/nexus/`, 401 på andre stier, tilbagekaldelse via `revoke_principal` og via jti, forfalskede former, mutationer: stisperre, registeropslag, levetid). Rest: deploy kræver særskilt mandat.

**Åbent:** `nexus_task_comments.principal_id` har 1 L-række; nye kommentarer fra ejeren bærer det præsenterede id (K for en kanonisk token). Forfatter-visningen sammenligner ikke id'er i dag, men historikken blandes (kosmetisk). Resterende rå nøgle-forbruger i AST-vagten: `attachment_authorization.current_verified_principal`.

## 11. Trin 2 — tør prøvekørsel (25/12-2026)

**Opsætning:** den RIGTIGE app (779 ruter, al middleware) i et isoleret miljø (test-DB; generation-piloten kun tændt DER; ejer-konto med eksternt Discord-id og en users.json-post som i produktion). Faser: (A1) legacy owner-token (`sub`=L, piloten FRA) → (B) K-token fra den autoritative login-rute (piloten TIL, `canonical_generation`) → (A2) legacy igen. A2 er den VARME baseline: A1→A2 viser rækkefølge-effekter (lazy tabeller/arbejdsrum) som ikke har med identitet at gøre. Ingen særskilt tokenudstedelse, ingen produktionsflag.

**Resultat (`tests/test_trin2_taer_proevekoersel.py`):**
* **Bred GET-matrix, 403 af 430 GET-ruter uden path-parametre** (27 udeladt: streams/WebSocket/lyd/billede/eksport/lange poll — se `UDELAD`): **0 identitetsafhængige afvigelser** mellem K-token og varm legacy-baseline (372×200, 4×403, 3×400, 22×422, 1×404, 1×500 i begge). Den eneste forskel A1→A2 er `/central/self-state` 500→200 (lazy initialisering).
* **Tilstandsfulde flows** (rigtig login, middleware og routes): oprettelse/hentning/liste/omdøbning af session (ejerstempel = K i begge former), telefon-parring og indløsning (telefon-token gyldig), computer-registrering med `app_id`-token, enhedsrækker (2 nye pr. fase, ingen K-række), og bro-WebSocket med rigtig token-verifikation, registreret under BÅDE L og K og fundet under begge. Udfaldene er ens; kun tokenets form (generation) er forskellig, som tilsigtet.
* **Regressionsfølsomhed:** at sætte sub-tjekket i pair-create tilbage til streng lighed, eller bro-nøglen tilbage til rå id, gør flow-testen rød (bekræftet).
* **Blokerende fund bekræftet empirisk:** `nexus_jit.mint('jarvis')` giver et token med piloten FRA og intet med piloten TIL.

**Hvad prøvekørslen IKKE dækker (skal måles før produktion):** POST/PUT/DELETE-ruter bortset fra de nævnte flows; streams, `/ws/desktop` og voice (kræver X/LiveKit); chat-afsendelse (kræver modeludbyder); MCP-HTTP-appen og Nexus-HTTP-overfladen (dækket af enhedstests, ikke af en HTTP-kørsel); rigtig browser/Desk/PWA/mobil (separat acceptkriterium); hvorvidt produktionens rigtige data (11 GB DB, 4.272 L-rækker osv.) opfører sig som testens syntetiske ejer; samtidige aktive kørsler ved et flag-skift.

**Bred kørsel:** `JARVIS_TRIN2_BRED=1 pytest tests/test_trin2_taer_proevekoersel.py -q -s` (cirka 5,5 min; print af tal og afvigelser). Den kuraterede del og flow-testen kører altid.
