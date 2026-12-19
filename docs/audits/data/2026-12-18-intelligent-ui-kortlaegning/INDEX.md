# Intelligent UI vNext — kortlægning af de 61 uverificerede scenarier (2026-12-18)

Kun kortlægning: ingen produktionskode, ingen matrixændring, intet scenarie flyttet til Bestået.
Hver rapport er skrevet af én agent på målt commit `377e09e0b` (gren `codex/deploy-nexus-7630`).

## Dækning — målt ved parsing af de 11 tabeller

- **61/61** af matrixens «Ikke verificeret»-numre er dækket, unikke, uden overlap.
- Derudover dækkes 86, 87 og 88 (matrixens Delvis-rækker).
- I alt 64 unikke numre i kortlægningen.
- 34 og 88 er målt separat i `2026-12-17-intelligent-ui-agent-34-88/resultat.md`
  (67 passed, 1 failed; begge fortsat Delvis).

| Rapport | Rækker | Numre |
|---|---:|---|
| kortlaegning-01-06 | 6 | 01–06 |
| kortlaegning-07-13 | 6 | 07–09, 11–13 |
| kortlaegning-14-23 | 6 | 14–18, 23 |
| kortlaegning-27-32 | 6 | 27–32 |
| kortlaegning-38-44 | 6 | 38, 40–44 |
| kortlaegning-45-50 | 5 | 45, 47–50 |
| kortlaegning-51-57 | 5 | 51, 52, 54, 56, 57 |
| kortlaegning-58-62 | 5 | 58–62 |
| kortlaegning-64-70 | 5 | 64, 66, 68–70 |
| kortlaegning-76-81 | 5 | 76, 78–81 |
| kortlaegning-82-90 | 9 | 82–90 |

## Kategori-tælling — fra tabellernes kategori-kolonne, ikke resumeer

| Kategori | Antal |
|---|---:|
| A | 9 |
| B | 18 |
| C | 20 |
| D | 8 |
| **sum** | **55** |

82–90 har ingen kategori-kolonne (9 rækker) og indgår derfor ikke i tællingen.

Tre af A-rækkerne er kvalificerede og tæller ikke som fuld A:

- **56** — `A (server) / B (browser)`
- **61** — `A/B (A for receipt+digest; ikke verificeret end-to-end approval-kort→resolve)`
- **80** — `A (for flade-telemetri, kørt)`

## Evidensbinding

`evidenscommit`-kolonnen i hver rapport binder rækken til den målte commit:
`377e09e0b` (hovedparten), `c0efdb051` (4 rækker, WIP-commit med koden) og `ingen` (4 rækker).
Alle tre SHA'er er verificeret i repoet (`git cat-file -t` → commit).

## Ikke gjort

- Ingen række er flyttet til Bestået. Kortlagt ≠ verificeret.
- Ingen merge, ingen deploy, ingen produktionsændring.
