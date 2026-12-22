"""Reviewet, idempotent migrering af indbakkeraekker fra ejerens legacy-id til det kanoniske bruger-id.

Se ``inbox_identity`` for hvorfor. Reglerne er dem der gør den sikker at gentage og at gennemgå:

* **Kun verificerede aliaser.** Rækker flyttes kun fra et id der slår TILBAGE til samme aktive kanoniske bruger. Workspace-navne
  («bjorn»), andre brugeres id'er og alt ukendt røres aldrig; de rapporteres som ``uberoert``.
* **Dry-run er standard og skriver intet** (ikke engang log-tabellen). Planen har en ``digest``; ``anvend`` udfører præcis den
  plan der blev gennemgået og afbryder hvis den er ændret.
* **Transaktionel i portioner.** Hver portion er én transaktion; en fejl midt i en portion ruller den tilbage, og en ny
  kørsel fortsætter (idempotent: planen læses frisk, og kun rækker der stadig ligger under et legacy-id berøres).
* **Ingen datatab, lineage bevaret.** Rækkens ``id``, ``kilde_id``, ``kildetype``, ``created_at``, binding og alle andre felter er
  uændrede; kun ``bruger_id`` skifter. Referencer (``scheduled_tasks.inbox_kilde_id``) nøgles på ``kilde_id`` og berøres ikke.
* **Kollisioner uden tab.** Findes samme ``(kildetype, kilde_id)`` allerede under det kanoniske id, overlever den række der er
  *længst i sin livscyklus* (en afsluttet slår en åben — en afgørelse genåbnes aldrig af en migrering); ved lighed overlever den
  kanoniske. Den anden skrives i sin helhed (JSON) til ``inbox_owner_migration_log`` i SAMME transaktion, før den fjernes.
* **Ingen masseafslutning:** ingen status, grund eller frist ændres på nogen række.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from typing import Any, Callable

from core.services import inbox_identity

logger = logging.getLogger(__name__)

LOG_TABEL = "inbox_owner_migration_log"
STATUS_AABEN = "aaben"

#: Test-krog: kaldes efter hver behandlet række i en portion. Produktion lader den være tom.
_efter_raekke: Callable[[int], None] = lambda _i: None


class MigreringAfvist(RuntimeError):
    """Migreringen maa ikke koere (ukendt ejer, ændret plan, …). Intet er skrevet."""


def _rang(status: str) -> int:
    """Hvor langt posten er i sin livscyklus. En åben post er 0; alt afgjort/afsluttet er 1."""
    return 0 if str(status or "") == STATUS_AABEN else 1


def _ens_graense(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return _rang(a["status"]) == _rang(b["status"])


def planlaeg(owner: str, *, conn: Any = None) -> dict[str, Any]:
    """Skrivebeskyttet plan. ``owner`` SKAL være et kanonisk id; ellers afvises den."""
    kanonisk = inbox_identity.kanonisk_ejer(owner, frisk=True)
    if not kanonisk or kanonisk != str(owner).strip():
        raise MigreringAfvist("ejeren er ikke et aktivt, kanonisk bruger-id (ukendt, slettet, tvetydigt eller et alias)")
    aliaser = inbox_identity.verificerede_aliaser(kanonisk)
    legacy = [a for a in aliaser if a != kanonisk]

    from core.runtime.db import connect

    def _laes(c: Any) -> dict[str, Any]:
        # Dry-run skriver ALDRIG: ingen _ensure_skema (som kan oprette tabel/kolonner) — mangler tabellen, er planen tom.
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inbox_items'").fetchone():
            return {"rows": [], "canon": {}, "andre": {}}
        rows = []
        if legacy:
            marks = ",".join("?" for _ in legacy)
            rows = [dict(r) for r in c.execute(
                f"SELECT * FROM inbox_items WHERE bruger_id IN ({marks}) ORDER BY id", legacy)]
        canon = {(r["kildetype"], r["kilde_id"]): dict(r) for r in c.execute(
            "SELECT * FROM inbox_items WHERE bruger_id = ?", (kanonisk,))}
        andre = {r[0]: r[1] for r in c.execute(
            "SELECT bruger_id, COUNT(*) FROM inbox_items WHERE bruger_id != ? "
            f"{'AND bruger_id NOT IN (' + ','.join('?' for _ in legacy) + ')' if legacy else ''} GROUP BY 1",
            [kanonisk, *legacy])}
        return {"rows": rows, "canon": canon, "andre": andre}

    if conn is not None:
        data = _laes(conn)
    else:
        with connect() as c:
            data = _laes(c)

    handlinger = []
    for r in data["rows"]:
        eksisterende = data["canon"].get((r["kildetype"], r["kilde_id"]))
        if eksisterende is None:
            h = {"handling": "omskriv", "survivor": r["id"], "taber": None}
        elif _rang(r["status"]) > _rang(eksisterende["status"]):
            h = {"handling": "saml", "survivor": r["id"], "taber": eksisterende["id"]}   # legacy er længst
        else:
            h = {"handling": "saml", "survivor": eksisterende["id"], "taber": r["id"]}   # kanonisk (eller lighed)
        handlinger.append({"id": r["id"], "bruger_id": r["bruger_id"], "kildetype": r["kildetype"],
                           "kilde_id": r["kilde_id"], "status": r["status"], **h})
    skelet = [(h["id"], h["handling"], h["survivor"], h["taber"]) for h in handlinger]
    digest = hashlib.sha256(json.dumps([kanonisk, sorted(legacy), skelet], sort_keys=True).encode()).hexdigest()
    return {
        "owner": kanonisk, "legacy_aliaser": legacy, "i_alt": len(handlinger),
        "omskriv": sum(1 for h in handlinger if h["handling"] == "omskriv"),
        "saml": sum(1 for h in handlinger if h["handling"] == "saml"),
        "aabne": sum(1 for h in handlinger if h["status"] == STATUS_AABEN),
        "uberoert": dict(sorted(data["andre"].items(), key=lambda x: -x[1])),   # workspace-navne, andre brugere, ukendt
        "handlinger": handlinger, "digest": digest,
    }


def _ensure_log(conn: Any) -> None:
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {LOG_TABEL} ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, migrering TEXT NOT NULL, ts TEXT NOT NULL, owner TEXT NOT NULL, "
        "handling TEXT NOT NULL, row_id INTEGER NOT NULL, old_bruger_id TEXT NOT NULL, kildetype TEXT NOT NULL, "
        "kilde_id TEXT NOT NULL, survivor_row_id INTEGER NOT NULL, row_json TEXT NOT NULL)")


def _log(conn: Any, migrering: str, owner: str, handling: str, row: dict[str, Any], survivor: int) -> None:
    conn.execute(
        f"INSERT INTO {LOG_TABEL} (migrering, ts, owner, handling, row_id, old_bruger_id, kildetype, kilde_id, "
        "survivor_row_id, row_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (migrering, datetime.now(UTC).isoformat(), owner, handling, row["id"], row["bruger_id"], row["kildetype"],
         row["kilde_id"], survivor, json.dumps(row, ensure_ascii=False, default=str)))


def anvend(owner: str, *, forventet_digest: str, portion: int = 200) -> dict[str, Any]:
    """Udfør PRÆCIS den plan der har ``forventet_digest``. Afbryder uden at skrive hvis planen er ændret."""
    from core.runtime.db import connect
    from core.runtime import db_inbox

    plan = planlaeg(owner)
    if plan["digest"] != str(forventet_digest or ""):
        raise MigreringAfvist("planen er ændret siden dry-run (digest afviger) — kør dry-run igen og gennemgå den")
    kanonisk, legacy = plan["owner"], plan["legacy_aliaser"]
    migrering = f"mig_{plan['digest'][:12]}"
    ud = {"owner": kanonisk, "migrering": migrering, "omskrevet": 0, "samlet": 0, "sprunget_over": 0, "portioner": 0}
    todo = plan["handlinger"]
    n = 0
    for start in range(0, len(todo), max(1, int(portion))):
        with connect() as conn:                      # EN transaktion pr. portion; en exception ruller den tilbage
            db_inbox._ensure_skema(conn)
            _ensure_log(conn)
            for h in todo[start:start + portion]:
                n += 1
                row = conn.execute("SELECT * FROM inbox_items WHERE id = ?", (h["id"],)).fetchone()
                if row is None or row["bruger_id"] not in legacy:
                    ud["sprunget_over"] += 1         # allerede flyttet af en tidligere/samtidig kørsel
                    _efter_raekke(n)
                    continue
                row = dict(row)
                eks = conn.execute(
                    "SELECT * FROM inbox_items WHERE bruger_id = ? AND kildetype = ? AND kilde_id = ?",
                    (kanonisk, row["kildetype"], row["kilde_id"])).fetchone()
                if eks is None:
                    _log(conn, migrering, kanonisk, "omskriv", row, row["id"])
                    conn.execute("UPDATE inbox_items SET bruger_id = ? WHERE id = ? AND bruger_id = ?",
                                 (kanonisk, row["id"], row["bruger_id"]))
                    ud["omskrevet"] += 1
                else:
                    eks = dict(eks)
                    legacy_vinder = _rang(row["status"]) > _rang(eks["status"])
                    taber, vinder = (eks, row) if legacy_vinder else (row, eks)
                    _log(conn, migrering, kanonisk, "saml-taber", taber, vinder["id"])   # hele rækken gemmes FØR den fjernes
                    conn.execute("DELETE FROM inbox_items WHERE id = ?", (taber["id"],))
                    if legacy_vinder:
                        conn.execute("UPDATE inbox_items SET bruger_id = ? WHERE id = ? AND bruger_id = ?",
                                     (kanonisk, vinder["id"], vinder["bruger_id"]))
                    ud["samlet"] += 1
                _efter_raekke(n)
        ud["portioner"] += 1
    return ud


def rest(owner: str) -> int:
    """Hvor mange rækker ligger stadig under et verificeret legacy-alias (0 = migreringen er færdig)."""
    return planlaeg(owner)["i_alt"]
