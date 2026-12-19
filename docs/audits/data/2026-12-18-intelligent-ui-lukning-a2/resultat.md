# Lukning A2: acceptscenarie 56 og 61 (base 71d59456f)

Ingen produktionskode ændret. Ingen live-DB. Ingen commit.
Ny testfil: `tests/test_ui_acceptance_61_changed_payload.py`.

## Række 56: double click one mutation
- Kriterium (spec): «double click one mutation». Accept-rækken står som «Ikke verificeret».
- Kørt: `tests/test_flade_deferred_turn_standard.py -k 56`: 2 passed
  (`test_56_sequential_double_click_mutates_once`, `test_56_concurrent_double_click_mutates_once`).
  Server-siden er verificeret: to klik giver én mutation, sekventielt og samtidigt.
- Manglende kontrol: klientsiden (dblclick i UI sender kun ét kald / knappen deaktiveres).
  `node_modules` mangler i apps/ui, apps/jarvisx og apps/jarvis-desk, så vitest kan ikke køre.
  Ingen eksisterende klienttest dækker dblclick på en mutationsknap. Der er ikke skrevet en
  klienttest, fordi den ikke kunne køres og dermed ikke verificeres. Ingen browser-harness-måling med
  ægte dblclick er foretaget.
- **Anbefalet status: Delvis** (server grøn; klient/browser uverificeret).

## Række 61: changed payload invalidates approval
- Kriterium (spec): «changed payload invalidates approval».
- Kørt (alle grønne):
  - `tests/test_approval_expiry.py` + `tests/test_approval_runtime.py`: 39 passed. Heri bl.a.
    `test_AENDREDE_argumenter_ugyldiggoer_godkendelsen`, `test_et_aendret_VAERKTOEJ_ugyldiggoer_ogsaa`,
    `test_runtime_noegler_bryder_IKKE_digesten`, `test_digesten_daekker_det_FAKTISKE_kald`.
  - NY `tests/test_ui_acceptance_61_changed_payload.py`: 3 passed
    - `::test_61_aendrede_argumenter_i_delt_tilstand_afvises`: kort fra ægte `approval_runtime.build_request`,
      gemt, argumenter ændret, så `resolve_pending_approval` giver `error` / `rejected_before_execution`, og intet udføres.
    - `::test_61_uaendret_kort_fra_aegte_bygger_udfoeres`: kontrol, uændret kort udføres.
    - `::test_61_afvist_kort_kan_ikke_genbruges_efter_aendring`: gentaget svar afvises også.
- Kode (`core/services/visible_runs_approvals.py`, INTEGRITET-blokken ca. l. 359–380): sammenligner gemt
  `invocation_digest` med `_kald_digest(tool, arguments)` lige før udbydergrænsen.
- Manglende kontrol / forbehold:
  1. Kort uden `invocation_digest` (legacy) spærres ikke (bevidst valg, testet i `test_et_kort_UDEN_digest_spaerres_ikke`).
     Kriteriet «changed payload invalidates» er derfor ikke gældende for legacy-kort.
  2. Sti `routine_pause_transaction.decide` (rpa-id, projection) er ikke dækket af disse tests.
  3. Ingen UI-/browser-måling af at kortet vises som ugyldigt for brugeren.
  4. Resolve-endpointet tager kun `approval_id`. Ændret payload kan derfor kun opstå som ændring af
     gemt tilstand, ikke som parameter. Testen modellerer netop det.
- **Anbefalet status: Delvis.** Server-kæden kort→resolve er nu verificeret end-to-end, men punkt 1–3 hindrer
  fuld «Bestået» efter det uændrede kriterium. Hvis Jarvis vurderer at scenariet kun gælder server-kæden for
  nye kort, kan 61 løftes til Bestået. Det er en kriterievurdering, ikke en måling, så jeg har ikke gjort det.
