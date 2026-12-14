"""Dedupliceret sektions-lager + per-runde manifest for synlige ture.

## Hvorfor (2/12-2026)

`agent_run_prompts` gemmer den EFFEKTIVE prompt for agent-kørsler, før første
modelkald. Synlige ture har intet tilsvarende: `visible_runs` har ingen
prompt-kolonne, og `visible_model.py` har nul målepunkter mellem komposition og
provider-request. Spørgsmålet «var beslutning X i min kontekst da jeg traf
denne konklusion?» kunne derfor ikke besvares fra evidens — kun udledes af
kodestien.

Målt før byggeriet (1.134 ture / 24.586 runder): median cache-miss i runde 2+
er 957 tokens, cache-hit 93,5–95,8 %. Prefixen skifter altså ikke mellem
runder — det er halen der vokser. Derfor:

* **Én sektionsversion pr. TUR** (`visible_prompt_turns`) — ikke pr. runde.
  Samme sektionstekst gemmes ÉN gang i `visible_prompt_sections`, uanset hvor
  mange ture der bruger den. Det gør fuld persistens (3–7 MB pr. tur)
  unødvendig: lageret bærer indholdet én gang, manifestet bærer rækkefølgen.
* **Manifest pr. RUNDE** (`visible_prompt_rounds`) — run_id, runde, provider,
  model, tegn. Det er den eneste ændring der sker mellem runder.

Rekonstruktion er deterministisk fordi indholdet findes i lageret: et hash
alene kan ikke genskabe noget, men hash → tekst kan.

## Sikkerhed

Teksten redigeres for hemmeligheder FØR den gemmes (`secret_redaction.redact`),
og skrivningen er self-safe: en fejlende observabilitet må aldrig vælte en
prompt-build. Det er samme afvejning som `flade_log`-ruten — men her er den
accepteret fordi et manglende manifest er synligt som en manglende række, ikke
som en falsk nul-måling.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from typing import Any

logger = logging.getLogger(__name__)

_ENSURED: set[str] = set()


def _sha(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def _redact(text: str) -> str:
    """Hemmeligheder må ikke ende i en bredt læst tabel."""
    try:
        from core.services.secret_redaction import redact
        return redact(str(text or ""))
    except Exception:
        logger.warning("kunne ikke redigere hemmeligheder i prompt-sektion", exc_info=True)
        return ""


def ensure_manifest_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS visible_prompt_sections (
            sha TEXT PRIMARY KEY,
            label TEXT NOT NULL DEFAULT '',
            chars INTEGER NOT NULL DEFAULT 0,
            text TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS visible_prompt_turns (
            run_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL DEFAULT '',
            provider TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            sections_json TEXT NOT NULL,
            total_chars INTEGER NOT NULL DEFAULT 0,
            est_tokens INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS visible_prompt_rounds (
            run_id TEXT NOT NULL,
            round_num INTEGER NOT NULL,
            provider TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            prompt_chars INTEGER NOT NULL DEFAULT 0,
            section_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            PRIMARY KEY (run_id, round_num)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_visible_prompt_rounds_run "
        "ON visible_prompt_rounds(run_id, round_num)"
    )


def _conn() -> sqlite3.Connection | None:
    """Ensure-én-gang-per-proces-og-DB. ``None`` hvis DB ikke kan åbnes."""
    try:
        from core.runtime.db import connect
        from core.runtime import db_core

        conn = connect()
        key = str(db_core.DB_PATH)
        if key not in _ENSURED:
            ensure_manifest_tables(conn)
            conn.commit()
            _ENSURED.add(key)
        return conn
    except Exception:
        logger.warning("prompt-manifest: DB ikke tilgængelig", exc_info=True)
        return None


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def gem_sektioner(sections: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Gem sektionerne dedupliceret. Returnerer manifestet: sha, label, chars i rækkefølge.

    Indhold-adresseret: samme tekst = samme række, uanset hvor mange ture den
    indgår i. Rækkefølgen bæres af manifestet, ikke af tabellen.
    """
    if not sections:
        return []
    try:
        from core.services.prompt_assembly_telemetri import label_of
    except Exception:
        def label_of(t: str) -> str:  # type: ignore[misc]
            return "(uden navn)"

    manifest: list[dict[str, Any]] = []
    rows: list[tuple[str, str, int, str, str]] = []
    for label, text in sections:
        text = str(text or "")
        if not text.strip():
            continue
        sha = _sha(text)
        clean = _redact(text)
        if not clean:
            # Redaktionen fejlede: gem ALDRIG den rå tekst som fallback.
            continue
        rows.append((sha, str(label or label_of(text)), len(clean), clean, _now_iso()))
        manifest.append({"sha": sha, "label": str(label or label_of(text)), "chars": len(clean)})

    conn = _conn()
    if conn is None:
        return manifest
    try:
        conn.executemany(
            "INSERT OR IGNORE INTO visible_prompt_sections (sha, label, chars, text, created_at) "
            "VALUES (?,?,?,?,?)",
            rows,
        )
        conn.commit()
    except Exception:
        logger.warning("prompt-manifest: sektioner kunne ikke gemmes", exc_info=True)
    return manifest


def gem_tur(
    *,
    run_id: str,
    session_id: str,
    provider: str,
    model: str,
    manifest: list[dict[str, Any]],
    total_chars: int,
) -> bool:
    """Én sektionsversion pr. tur: rækkefølgen + hashes + turens samlede størrelse."""
    rid = str(run_id or "").strip()
    if not rid or not manifest:
        return False
    conn = _conn()
    if conn is None:
        return False
    try:
        conn.execute(
            "INSERT OR REPLACE INTO visible_prompt_turns "
            "(run_id, session_id, provider, model, sections_json, total_chars, est_tokens, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (rid, str(session_id or ""), str(provider or ""), str(model or ""),
             json.dumps(manifest, ensure_ascii=False), int(total_chars),
             int(total_chars) // 4, _now_iso()),
        )
        conn.commit()
        return True
    except Exception:
        logger.warning("prompt-manifest: tur kunne ikke gemmes for %s", rid, exc_info=True)
        return False


def gem_runde(
    *,
    run_id: str,
    round_num: int,
    provider: str,
    model: str,
    prompt_chars: int,
    section_count: int,
) -> bool:
    """Manifest pr. runde — det er den eneste ændring der sker mellem runder."""
    rid = str(run_id or "").strip()
    if not rid:
        return False
    conn = _conn()
    if conn is None:
        return False
    try:
        conn.execute(
            "INSERT OR REPLACE INTO visible_prompt_rounds "
            "(run_id, round_num, provider, model, prompt_chars, section_count, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (rid, int(round_num), str(provider or ""), str(model or ""),
             int(prompt_chars), int(section_count), _now_iso()),
        )
        conn.commit()
        return True
    except Exception:
        logger.warning(
            "prompt-manifest: runde kunne ikke gemmes for %s runde %s", rid, round_num, exc_info=True)
        return False


def rekonstruer(run_id: str) -> str | None:
    """Den faktisk sammensatte tekst for en tur, genskabt fra lageret.

    ``None`` når turen ikke er registreret — ikke en tom streng, så
    «ikke registreret» og «registreret som tom» kan skelnes.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return None
    conn = _conn()
    if conn is None:
        return None
    try:
        row = conn.execute(
            "SELECT sections_json FROM visible_prompt_turns WHERE run_id=?", (rid,)
        ).fetchone()
        if not row:
            return None
        manifest = json.loads(row[0])
        shas = [m["sha"] for m in manifest]
        if not shas:
            return ""
        placeholders = ",".join("?" for _ in shas)
        rows = conn.execute(
            f"SELECT sha, text FROM visible_prompt_sections WHERE sha IN ({placeholders})",
            shas,
        ).fetchall()
        by_sha = {sha: text for sha, text in rows}
        # Manifestets rækkefølge er autoritativ — ikke tabellens.
        return "\n\n".join(by_sha[s] for s in shas if s in by_sha)
    except Exception:
        logger.warning("prompt-manifest: rekonstruktion fejlede for %s", rid, exc_info=True)
        return None


def status(*, run_id: str | None = None, limit: int = 20) -> dict[str, Any]:
    """Hvad lageret indeholder — til Mission Control, ikke en skjult mekanisme."""
    conn = _conn()
    if conn is None:
        return {"ok": False, "error": "db_unavailable"}
    try:
        out: dict[str, Any] = {"ok": True}
        _sec = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(chars),0) FROM visible_prompt_sections"
        ).fetchone()
        out["sektioner"] = {"antal": int(_sec[0] or 0), "tegn": int(_sec[1] or 0)}
        out["ture"] = conn.execute("SELECT COUNT(*) FROM visible_prompt_turns").fetchone()[0]
        out["runder"] = conn.execute("SELECT COUNT(*) FROM visible_prompt_rounds").fetchone()[0]
        if run_id:
            rid = str(run_id).strip()
            tur = conn.execute(
                "SELECT provider, model, total_chars, est_tokens, created_at "
                "FROM visible_prompt_turns WHERE run_id=?", (rid,)
            ).fetchone()
            runder = conn.execute(
                "SELECT round_num, prompt_chars, section_count FROM visible_prompt_rounds "
                "WHERE run_id=? ORDER BY round_num", (rid,)
            ).fetchall()
            out["run"] = {
                "run_id": rid,
                "tur": dict(zip(
                    ("provider", "model", "total_chars", "est_tokens", "created_at"), tur))
                if tur else None,
                "runder": [
                    {"round_num": r[0], "prompt_chars": r[1], "section_count": r[2]}
                    for r in runder
                ],
                "rekonstruerbar": tur is not None,
            }
        else:
            out["seneste"] = [
                {"run_id": r[0], "model": r[1], "total_chars": r[2], "created_at": r[3]}
                for r in conn.execute(
                    "SELECT run_id, model, total_chars, created_at FROM visible_prompt_turns "
                    "ORDER BY created_at DESC LIMIT ?", (int(limit),)
                ).fetchall()
            ]
        return out
    except Exception as exc:
        # status() er en læserute: en fejlende SELECT skal meldes som et svar,
        # ikke kaste ind i et poll-loop. Loggen bærer den tekniske årsag.
        logger.warning("prompt-manifest: status fejlede: %s", exc)
        return {"ok": False, "error": str(exc)}
