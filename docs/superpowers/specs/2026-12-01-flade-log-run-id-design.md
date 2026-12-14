# Flade-log run-id design

## Intent

Gør flade-loggen præcist målbar pr. visible run fra både desk og mobil, uden at målingen påvirker rendering eller brugeradfærd.

## Design

- Serverens snapshot-kontrakt får `run_id` med tom streng som bagudkompatibel standard, og den eksisterende JSONL-skrivning persisterer feltet via `model_dump()`.
- Begge klienter bruger en lille sender-fabrik, som beriger hvert render-snapshot med den aktuelt kendte run-id umiddelbart før POST til `/flade-log`.
- Desk beholder sit eksisterende målepunkt. Mobil kobler samme best-effort-mønster på den eksisterende `NativeRichBlock`-beslutning og måler native/parse/fallback-resultater uden at gøre loggen til en guard.
- `besked_id` forbliver tomt; denne ændring forsøger ikke at udlede et besked-id.

## Alternativer

- At føre `run_id` gennem alle renderkomponenter blev fravalgt, fordi transporten allerede er abstraheret som en global sender og fordi det ville udvide ændringens brugerrettede overflade.
- At bruge `besked_id` blev fravalgt som besluttet i opgaven: det findes ikke ved renderbeslutningen.

## Verifikation

En serverintegrationstest læser den faktisk skrevne JSONL-linje. Klienttests beviser, at sender-fabrikkerne bygger transportpayloaden med `run_id`; fjernes berigelsen, fejler testen. Begge TypeScript-typechecks og de berørte test-suiter køres.
