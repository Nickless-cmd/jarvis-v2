# Verifikation af autoritativ rundeidentitet (1/12-2026)

`real_data.py` (virkelige serverdata, lokal jarvis.db, skrivebeskyttet, kun optælling) → `real_data.txt`.
`replay.proto.mts` (negativ kontrol: optælling af round_complete mod replay, manglende round_complete og afbrydelse) → `replay.txt`; bruger `wire.json` (serverens translate_to_v2, se `../2026-12-01-runde-kaede/`).
