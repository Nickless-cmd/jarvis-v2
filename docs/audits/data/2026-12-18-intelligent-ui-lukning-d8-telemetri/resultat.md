# Lukning d8 — telemetri og operatørprojektion (76, 78, 80)

Base aff26138c. Målt 2026-12-18. Intet committet; ingen live-DB; kun målrettede tests.

## Ændring i produktionskode
`core/services/flade_stream_gate.py:841-846` (`_release_block`): en fail-closed afvisning, hvor guarden ikke selv havde degraderet (og dermed talt) blokken, blev degraderet uden tælling (kun `_noter_fejl`/fejlsink). Nu kalder grenen `_noter_gate_fejl()` (fast kategori `degraderet`/`gate-fejl`, ingen fejltekst/run-id). Bevist reelt hul: ny test fejler uden rettelsen (0 poster), består med (1 post).

## Tests (alle grønne: 56 passed i målrettet kørsel)
`tests/test_flade_lukning_d8_telemetri.py` (nye), plus c4/projektion/server_taeller/telemetry_privacy/stream_gate/fail_closed.

## Domme

| # | Dom | Evidens |
|---|-----|---------|
| 76 | **Delvis** | Operatør-/headless-vejen køres nu gennem produktionen: `tests/test_flade_lukning_d8_telemetri.py:80` (`test_76_80_operatorprojektion_…`) lader den rigtige gate skrive tællerloggen og adoptionsloggen, kører CLI'en `scripts/flade_projektion.py:main` og verificerer `taelling.i_alt==1` + `ack_observation.status=="not_projected"` (`core/services/flade_projektion.py:21-33`). Mangler: specen definerer ikke «projektion», og der er ingen HTTP-/operatørroute (operatørautorisation uafklaret) — kun CLI; ack-observation projiceres bevidst ikke. |
| 78 | **Delvis** | Tidlige gates tælles nu og er bevist: html-authority gennem fail-closed-gate (`test_flade_lukning_d8_telemetri.py:36`), pakke-/surface-fail-closed (`:43`, ingen fejltekst i loggen), fail-closed-afvisning uden guardtælling tælles præcis én gang (`:61`, fix `flade_stream_gate.py:841-846`), gyldig blok tælles ikke (`:74`). Mangler: (1) ack-authority-afvisninger (`core/services/flade_ack_authority.py:23-47` `record_scoped` → `'rejected'`) kalder ikke `noter`; `noter()` har lukket vokabular (`flade_server_taeller.py:132`) og en afvist ack er ikke en fladedegradering — kræver beslutning om nyt udfald. (2) `legacy_html_egress` (`:8`, `_FALLBACK`) tæller ikke; bevidst, fordi den kører ved hver historik-læsning og ville dobbelttælle. |
| 80 | **Bestået** (med uændret forbehold) | Produktionsbinding målt: `test_flade_lukning_d8_telemetri.py:80` kører gate→guard→`noter_fra_guard`/`noter` og `flade_adoption.noter_svar`, og asserterer at hverken CLI-output, serverlog eller adoptionslog indeholder run-id, HTML-indhold, titel/værdier eller pakke-fejltekst; `:43` samme for fejltekst. Forbehold fra a1 gælder stadig: ældre logfiler kan indeholde run-id/fejltekst (aggregatet redigerer, filerne er ikke renset) — ingen oprydning udført. Guard-incident-databasen er ikke målt her (ingen DB-rørt). |

## Åbent
- 78: beslut om ack-authority-afvisning skal have eget udfald i `noter`.
- 76: operatørroute kræver autorisationsafklaring.
- 80: rensning af historiske logfiler.
