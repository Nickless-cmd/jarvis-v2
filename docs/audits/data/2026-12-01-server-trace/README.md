# Virkelig server-trace med isoleret sandbox (1/12-2026)

Ét afgrænset ægte modelkald (DeepSeek `deepseek-reasoner`) gennem den rigtige kode, med den NYE rundeidentitet.

- `trace_prepare.py`: frisk sandbox-`runtime.json` (egen `database_url`; kun én provider-nøgle kopieres, aldrig udskrevet) og auth-profil i sandboxen.
- `trace_run.sh`: kører `trace_preflight.py` og derefter modelkaldet i `bwrap` hvor HELE filsystemet er skrivebeskyttet undtagen sandboxen og uddata-mappen (tom `/tmp`); den levende `~/.jarvis-v2` kan ikke skrives.
- `preflight.txt`: isolationsbeviset (stier peger i sandboxen, skrivning til levende runtime og levende DB afvist) før modelkaldet.
- `run3/`: `start_visible_run` → legacy-events (`legacy.jsonl.gz`) → `translate_to_v2` (`sse_v2.jsonl`), ægte timing. Sekvensen tænkning → tekst → værktøjskald → `round_complete` → `round_start` → tekst. Turen endte `failed` fordi sandbox-databasen var uden de tabeller `app`-bootstrap normalt opretter (ikke en følge af rundeidentiteten).
- `run5/`: den RIGTIGE rute `POST /chat/stream/v2` (lifespan, session, persistens), `persisteret.json` er den gemte besked. `t` er ikke ægte timing (TestClient bufferer strømmen).
- `trace_compare.mts` + `*/compare.txt`: live (reducer) mod gemt (`foldToolResults`).

Leverandørens tilfældige værktøjskald-id er erstattet med `call_00_TRACE_A` i `sse_v2.jsonl`/`persisteret.json` (detect-secrets flagger dem som entropi); intet andet er ændret. `legacy.jsonl.gz` er uændret.
