"""Reviewet, idempotent migrering af indbakkeraekker fra ejerens legacy-id til det kanoniske bruger-id (rev. 2).

Rev. 2 retter fire blokerende review-fund. Princippet: **planen er kontrakten, og ``anvend`` udfører den og intet andet.**

## Hvad planens digest binder

For HVER berørt kildeidentitet ``(kildetype, kilde_id)`` binder digesten (a) ejer og verificerede aliaser, (b) hvert medlems
``id`` og en hash over HELE rækken (alle kolonner: status, afgjort_*, binding, session, levering, frister, …) og (c) den valgte
løsning for kollisioner. Ændres en række efter dry-run — i en hvilken som helst kolonne — er digesten en anden.

## Ingen automatisk afgørelse af kollisioner

En kollision er to eller flere rækker for samme kildeidentitet (under flere aliaser OG/ELLER det kanoniske id). Rev. 1 valgte
survivor efter «længst i livscyklussen»; det er semantisk utilstrækkeligt (en droppet række kan bære en uopfyldt forpligtelse,
og en afsluttet kan bære leveringsevidens den anden mangler). Nu gælder:

* en kollision er ``uafklaret`` indtil planen indeholder en eksplicit ``losning`` (hvilket medlems-id der beholdes);
* kasseres en ÅBEN række til fordel for en ikke-åben, kræver løsningen en tekstlig ``bekraeftelse`` af at forpligtelsen er
  dækket — ellers afvises planen;
* en ukendt status vinder aldrig; der findes ingen rangordning af statusser;
* ``anvend`` afviser hele kørslen hvis noget er uafklaret, medmindre ``uafklarede='spring_over'`` (så migreres kun de
  ukolliderende rækker og kollisioner røres ikke).

## Udførelse = den godkendte handling under validerede præbetingelser

``anvend`` genberegner planen og kræver samme digest, og **inden hver gruppe** læses medlemmerne igen og sammenlignes med
planens hashes og medlemsmængde. Afviger noget (ny kanonisk partner, ændret status/binding/kildeidentitet, væk række) STOPPER
migreringen med ``MigreringAfbrudt`` (status ``afbrudt_drift``); den vælger aldrig en ny survivor, og rapporten viser hvad der
allerede er committet. Identiteten genvalideres frisk ved starten af hver portion og lige før den committes
(``afbrudt_identitet``; portionen rulles tilbage).

## Genoptagelse efter delvis migrering

Hver portion er én transaktion. En ny kørsel laver en NY plan over det der er tilbage med en ny digest. **Den gamle digest
godkender aldrig restplanen** — reviewet gentages. ``forelder_digest`` gemmes i loggen som lineage, ikke som godkendelse.

## Samtidighed

Højst én migrering ad gangen (``flock``, ``LOCK_NB``); en anden afvises med ``MigreringAfvist``.

## Loggen (``inbox_owner_migration_log``)

Dataminimering: ved en almindelig omskrivning (``omskriv``/``saml-overlever``) gemmes KUN revisionsmetadata og ``raekke_hash``
(rækken bliver jo stående i ``inbox_items``); den fulde række (JSON) gemmes kun for en kasseret kollisionsrække
(``saml-kasseret``), hvis indhold ellers ville forsvinde. Hashen er lineage: sæt ``old_bruger_id`` på den nuværende række og hash
den igen. Loggen har samme følsomhed som ``inbox_items`` selv, i samme database og med samme filrettigheder; ingen separat kryptering (``beskrivelse`` er klartekst i kilden). Adgang: kun
``laes_log(owner)`` og kun for den autentificerede, kanoniske ejer. Retention: ingen automatisk sletning (loggen ER lineage);
sletning af en bruger sker i erasure-kæden: ``user_erasure_jobs.cleanup_explicit_owner_rows`` sletter ``owner = <kanonisk id>`` i
samme `BEGIN IMMEDIATE`-transaktion og savepoint som de øvrige eksplicit-ejede lagre (nøglen ``inbox_owner_migration_log`` i
resultatet, kun når tabellen findes); migreringen nægter selv at starte/commit'e for en tombstonet ejer. ``slet_log_for`` er
den manuelle vej. ``survivor_row_id`` gør at en
reference på række-id kan afstemmes til overleveren.

## Dry-run

``planlaeg`` åbner sin EGEN ``mode=ro``-forbindelse med ``PRAGMA query_only`` — ingen skema-initialisering, ingen poolet
skriveforbindelse, ingen sideeffekter.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

from core.services import inbox_identity

logger = logging.getLogger(__name__)

LOG_TABEL = "inbox_owner_migration_log"
STATUS_AABEN = "aaben"

#: Test-kroge. Produktion lader dem være tomme.
_efter_plankontrol: Callable[[], None] = lambda: None
_efter_raekke: Callable[[int], None] = lambda _i: None
_efter_laesning: Callable[[], None] = lambda: None


class MigreringAfvist(RuntimeError):
    """Migreringen må ikke starte (ukendt ejer, ændret plan, uafklaret kollision, …). INTET er skrevet."""


class MigreringAfbrudt(RuntimeError):
    """Migreringen blev stoppet efter at være begyndt. ``rapport`` viser præcis hvad der allerede er committet."""

    def __init__(self, status: str, besked: str, rapport: dict[str, Any]) -> None:
        super().__init__(f"{status}: {besked}")
        self.status = status
        self.rapport = rapport


def _db_sti(db_path: str | Path | None) -> Path:
    if db_path:
        return Path(db_path)
    from core.runtime import db_core
    return Path(db_core.DB_PATH)


def _laas_sti() -> Path:
    """Låsidentiteten er DATABASEFILEN (opløst sti) — ikke en proces-, HOME- eller cache-mappe-afhængig sti. Alle processer og
    entrypoints der skriver til samme database (CLI, jarvis-api, jarvis-runtime) deler dermed den samme lås, uanset deres
    miljø. Låsen udelukker kun samtidige MIGRERINGER; mod almindelige producenter beskytter ``BEGIN IMMEDIATE`` (se ``anvend``)."""
    from core.runtime import db_core
    db = Path(db_core.DB_PATH).resolve()
    return db.with_name(db.name + ".inbox-owner-migration.lock")


def raekke_hash(row: dict[str, Any]) -> str:
    """Hash over ALLE kolonner. Enhver ændring — også i en kolonne vi ikke tænker på — giver en anden hash."""
    return hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _aaben(row: dict[str, Any]) -> bool:
    return str(row.get("status") or "") == STATUS_AABEN


def _ro_forbindelse(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    return conn


def _grupper(conn: Any, kanonisk: str, legacy: list[str]) -> tuple[dict[tuple[str, str], list[dict[str, Any]]], dict[str, int]]:
    """Alle kandidater pr. KILDEIDENTITET: rækker under hvert verificeret legacy-alias OG det kanoniske id."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inbox_items'").fetchone():
        return {}, {}
    ejere = [kanonisk, *legacy]
    marks = ",".join("?" for _ in ejere)
    rows = [dict(r) for r in conn.execute(f"SELECT * FROM inbox_items WHERE bruger_id IN ({marks}) ORDER BY id", ejere)]
    grupper: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        grupper.setdefault((r["kildetype"], r["kilde_id"]), []).append(r)
    andre = {r[0]: r[1] for r in conn.execute(
        f"SELECT bruger_id, COUNT(*) FROM inbox_items WHERE bruger_id NOT IN ({marks}) GROUP BY 1", ejere)}
    return grupper, andre


def _noegle(kt: str, kilde: str) -> str:
    return f"{kt}:{kilde}"


def planlaeg(owner: str, *, db_path: str | Path | None = None, losninger: dict[str, dict[str, Any]] | None = None,
             forelder_digest: str = "") -> dict[str, Any]:
    """Skrivebeskyttet plan over en EGEN read-only forbindelse. ``owner`` SKAL være et kanonisk id.

    ``losninger``: ``{"<kildetype>:<kilde_id>": {"behold": <række-id>, "bekraeftelse": "<tekst>"}}``.
    """
    kanonisk = inbox_identity.kanonisk_ejer(owner)
    if not kanonisk or kanonisk != str(owner).strip():
        raise MigreringAfvist("ejeren er ikke et aktivt, kanonisk bruger-id (ukendt, slettet, tvetydigt eller et alias)")
    legacy = [a for a in inbox_identity.verificerede_aliaser(kanonisk) if a != kanonisk]
    losninger = dict(losninger or {})

    sti = _db_sti(db_path)
    if not sti.exists():
        grupper, andre = {}, {}
    else:
        conn = _ro_forbindelse(sti)
        try:
            grupper, andre = _grupper(conn, kanonisk, legacy)
        finally:
            conn.close()

    handlinger: list[dict[str, Any]] = []
    afvist_losning: list[str] = []
    for (kt, kilde), medlemmer in sorted(grupper.items()):
        if not any(m["bruger_id"] in legacy for m in medlemmer):
            continue                                   # kun kanonisk: intet at gøre
        noegle = _noegle(kt, kilde)
        h: dict[str, Any] = {
            "noegle": noegle, "kildetype": kt, "kilde_id": kilde,
            "medlemmer": [{"id": m["id"], "bruger_id": m["bruger_id"], "status": m["status"], "hash": raekke_hash(m)}
                          for m in medlemmer],
        }
        if len(medlemmer) == 1:
            h.update(handling="omskriv", behold=medlemmer[0]["id"], bekraeftelse="")
        else:
            los = losninger.get(noegle)
            if los is not None:
                behold = next((m for m in medlemmer if m["id"] == los.get("behold")), None)
                if behold is None:
                    afvist_losning.append(f"{noegle}: 'behold' er ikke et medlem af gruppen")
                    los = None
                elif (any(_aaben(m) for m in medlemmer if m["id"] != behold["id"]) and not _aaben(behold)
                      and not str(los.get("bekraeftelse") or "").strip()):
                    afvist_losning.append(
                        f"{noegle}: løsningen kasserer en ÅBEN række til fordel for en ikke-åben uden bekræftelse "
                        "af at forpligtelsen er dækket")
                    los = None
            if los is None:
                h.update(handling="kollision_uafklaret", behold=None, bekraeftelse="")
            else:
                h.update(handling="kollision_loest", behold=los["behold"], bekraeftelse=str(los.get("bekraeftelse") or ""))
        handlinger.append(h)
    if afvist_losning:
        raise MigreringAfvist("ugyldig løsning: " + "; ".join(afvist_losning))

    skelet = [[h["noegle"], h["handling"], h.get("behold"), h.get("bekraeftelse", ""),
               [(m["id"], m["hash"]) for m in h["medlemmer"]]] for h in handlinger]
    digest = hashlib.sha256(json.dumps([kanonisk, sorted(legacy), skelet], sort_keys=True).encode()).hexdigest()
    return {
        "owner": kanonisk, "legacy_aliaser": legacy, "i_alt": sum(len(h["medlemmer"]) for h in handlinger),
        "regnskab": _regnskab(handlinger, kanonisk),
        "omskriv": sum(1 for h in handlinger if h["handling"] == "omskriv"),
        "kollisioner": sum(1 for h in handlinger if h["handling"].startswith("kollision")),
        "uafklarede": sum(1 for h in handlinger if h["handling"] == "kollision_uafklaret"),
        "loeste": sum(1 for h in handlinger if h["handling"] == "kollision_loest"),
        "aabne": sum(1 for h in handlinger for m in h["medlemmer"] if m["bruger_id"] in legacy and m["status"] == STATUS_AABEN),
        "uberoert": dict(sorted(andre.items(), key=lambda x: -x[1])),
        "forelder_digest": forelder_digest, "handlinger": handlinger, "digest": digest,
    }


def _regnskab(handlinger: list[dict[str, Any]], kanonisk: str) -> dict[str, int]:
    """Afstemning: ``i_alt`` tæller ALLE medlemmer i berørte grupper, altså legacy-rækker PLUS kanoniske kollisionspartnere.
    Mutationerne er det der faktisk skrives hvis planen udføres som den står (uafklarede kollisioner skrives aldrig)."""
    medlemmer = [(h, m) for h in handlinger for m in h["medlemmer"]]
    legacy_n = sum(1 for _, m in medlemmer if m["bruger_id"] != kanonisk)
    partnere = sum(1 for _, m in medlemmer if m["bruger_id"] == kanonisk)
    omskrivninger = sletninger = 0
    for h in handlinger:
        if h["handling"] == "omskriv":
            omskrivninger += 1
        elif h["handling"] == "kollision_loest":
            sletninger += len(h["medlemmer"]) - 1
            if next(m for m in h["medlemmer"] if m["id"] == h["behold"])["bruger_id"] != kanonisk:
                omskrivninger += 1
    return {
        "legacy_raekker": legacy_n, "kanoniske_kollisionspartnere": partnere, "medlemmer_i_alt": legacy_n + partnere,
        "grupper": len(handlinger), "grupper_uden_kollision": sum(1 for h in handlinger if h["handling"] == "omskriv"),
        "kollisionsgrupper": sum(1 for h in handlinger if h["handling"].startswith("kollision")),
        "forventede_omskrivninger": omskrivninger, "forventede_sletninger": sletninger,
    }


def _ensure_log(conn: Any) -> None:
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {LOG_TABEL} ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, migrering TEXT NOT NULL, plan_digest TEXT NOT NULL, forelder_digest TEXT NOT NULL, "
        "portion INTEGER NOT NULL, ts TEXT NOT NULL, owner TEXT NOT NULL, handling TEXT NOT NULL, row_id INTEGER NOT NULL, "
        "old_bruger_id TEXT NOT NULL, kildetype TEXT NOT NULL, kilde_id TEXT NOT NULL, survivor_row_id INTEGER NOT NULL, "
        "bekraeftelse TEXT NOT NULL DEFAULT '', raekke_hash TEXT NOT NULL DEFAULT '', row_json TEXT NOT NULL)")


#: Handlinger hvor rækken FJERNES: kun her gemmes hele rækken (ellers ville dens indhold forsvinde). Ved en almindelig omskrivning
#: bliver rækken stående i ``inbox_items`` med kun ``bruger_id`` ændret, så loggen bærer kun revisionsmetadata + en hash.
_FULD_RAEKKE = frozenset({"saml-kasseret"})


def _log(conn: Any, plan: dict[str, Any], portion: int, handling: str, row: dict[str, Any], survivor: int,
         bekraeftelse: str = "") -> None:
    """Dataminimering: ``raekke_hash`` (sha256 over HELE den uændrede række før handlingen) er den verificérbare lineage. For en
    omskrivning kan hashen efterprøves ved at sætte ``old_bruger_id`` tilbage på den nuværende række og hashe den igen."""
    fuld = json.dumps(row, ensure_ascii=False, default=str) if handling in _FULD_RAEKKE else ""
    conn.execute(
        f"INSERT INTO {LOG_TABEL} (migrering, plan_digest, forelder_digest, portion, ts, owner, handling, row_id, "
        "old_bruger_id, kildetype, kilde_id, survivor_row_id, bekraeftelse, raekke_hash, row_json) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (f"mig_{plan['digest'][:12]}", plan["digest"], plan.get("forelder_digest") or "", portion,
         datetime.now(UTC).isoformat(), plan["owner"], handling, row["id"], row["bruger_id"], row["kildetype"],
         row["kilde_id"], survivor, bekraeftelse, raekke_hash(row), fuld))


def _sletning_afventer(owner: str) -> bool:
    """Ejeren er tombstonet eller har et erasure-job: migreringen må hverken starte eller commit'e (fail-closed)."""
    try:
        from core.services.user_erasure_jobs import account_blocked
        return bool(account_blocked(owner))
    except Exception:  # kan erasure-tilstanden ikke læses, kan vi ikke vise at ejeren er aktiv
        logger.warning("inbox_owner_migration: erasure-tilstand kunne ikke læses — stopper", exc_info=True)
        return True


def _frisk_identitet_ok(plan: dict[str, Any]) -> bool:
    """Identiteten genvalideres FRISKT: samme kanoniske ejer og PRÆCIS de aliaser planen blev godkendt med."""
    if _sletning_afventer(plan["owner"]):
        return False
    k = inbox_identity.kanonisk_ejer(plan["owner"])
    return k == plan["owner"] and sorted(a for a in inbox_identity.verificerede_aliaser(k) if a != k) == sorted(plan["legacy_aliaser"])


def _afbryd(status: str, besked: str, ud: dict[str, Any]) -> MigreringAfbrudt:
    return MigreringAfbrudt(status, besked, {**ud, "status": status})


def _portion(vaerdi: object) -> int:
    """Portionsstørrelsen: et helt tal >= 1. Nul, negativ, bool, flydende og ugyldig afvises (aldrig stiltiende rettet)."""
    if isinstance(vaerdi, bool) or not isinstance(vaerdi, int) or vaerdi < 1:
        raise MigreringAfvist(f"portion skal være et helt tal >= 1 (fik {vaerdi!r})")
    return vaerdi


def anvend(owner: str, *, forventet_digest: str, losninger: dict[str, dict[str, Any]] | None = None, portion: int = 200,
           uafklarede: str = "afvis", forelder_digest: str = "") -> dict[str, Any]:
    """Udfør PRÆCIS den plan der har ``forventet_digest``. Se modulets docstring for kontrakten."""
    from core.runtime import db_inbox
    from core.runtime.db import connect

    if uafklarede not in ("afvis", "spring_over"):
        raise MigreringAfvist("uafklarede skal være 'afvis' eller 'spring_over'")
    portion = _portion(portion)                           # valideres ÉN gang; den normaliserede værdi bruges overalt
    sti = _laas_sti()
    sti.parent.mkdir(parents=True, exist_ok=True)
    laas = open(sti, "a")
    try:
        try:
            fcntl.flock(laas, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise MigreringAfvist("en anden indbakke-migrering kører allerede") from exc

        plan = planlaeg(owner, losninger=losninger, forelder_digest=forelder_digest)
        if plan["digest"] != str(forventet_digest or ""):
            raise MigreringAfvist("planen er ændret siden dry-run (digest afviger) — kør dry-run igen og gennemgå den; "
                                  "en gammel digest godkender aldrig en ny (rest)plan")
        if _sletning_afventer(plan["owner"]):
            raise MigreringAfvist("ejeren har en afventende/gennemført sletning — migreringen nægtes")
        if plan["uafklarede"] and uafklarede == "afvis":
            raise MigreringAfvist(f"{plan['uafklarede']} kollision(er) er uafklaret — angiv en eksplicit løsning pr. kollision")
        _efter_plankontrol()

        kanonisk, legacy = plan["owner"], plan["legacy_aliaser"]
        todo = [h for h in plan["handlinger"] if h["handling"] in ("omskriv", "kollision_loest")]
        ud: dict[str, Any] = {
            "owner": kanonisk, "migrering": f"mig_{plan['digest'][:12]}", "omskrevet": 0, "slettet": 0,
            "uafklaret_sprunget_over": plan["uafklarede"], "committede_portioner": 0, "committede_grupper": 0,
            "status": "faerdig"}
        marks = ",".join("?" for _ in [kanonisk, *legacy])
        n = 0
        for p_nr, start in enumerate(range(0, len(todo), portion), start=1):
            if not _frisk_identitet_ok(plan):
                raise _afbryd("afbrudt_identitet", "ejerens identitet/aliaser er ændret siden planen blev godkendt", ud)
            gruppe = todo[start:start + portion]
            omskrevet = slettet = 0
            with connect() as conn:                       # EN transaktion pr. portion; en exception ruller den tilbage
                db_inbox._ensure_skema(conn)
                _ensure_log(conn)
                if conn.in_transaction:
                    raise MigreringAfvist("forbindelsen er allerede i en transaktion — nægter at committe en andens arbejde")
                # Skrivelåsen tages FØR læsningen: Pythons sqlite3 åbner ellers først en transaktion ved første DML, og en
                # producent kunne committe mellem drift-kontrollen og skrivningen. Med BEGIN IMMEDIATE er læsning, kontrol og
                # skrivning ÉT atomart trin i forhold til alle andre skrivere.
                conn.execute("BEGIN IMMEDIATE")
                for h in gruppe:
                    n += 1
                    nu = {int(r["id"]): dict(r) for r in conn.execute(
                        f"SELECT * FROM inbox_items WHERE kildetype = ? AND kilde_id = ? AND bruger_id IN ({marks})",
                        (h["kildetype"], h["kilde_id"], kanonisk, *legacy))}
                    _efter_laesning()
                    planlagt = {m["id"]: m["hash"] for m in h["medlemmer"]}
                    drift = sorted(set(nu) ^ set(planlagt)) + [i for i in planlagt if i in nu and raekke_hash(nu[i]) != planlagt[i]]
                    if drift:
                        raise _afbryd("afbrudt_drift", f"{h['noegle']}: medlemmer/rækker er ændret efter planen (id'er {drift}) "
                                      "— kræver en ny plan", ud)
                    behold = nu[h["behold"]]
                    for medlem in sorted(nu.values(), key=lambda r: r["id"]):
                        if medlem["id"] == behold["id"]:
                            continue
                        _log(conn, plan, p_nr, "saml-kasseret", medlem, behold["id"], h.get("bekraeftelse", ""))
                        conn.execute("DELETE FROM inbox_items WHERE id = ?", (medlem["id"],))
                        slettet += 1
                    if behold["bruger_id"] != kanonisk:
                        _log(conn, plan, p_nr, "omskriv" if h["handling"] == "omskriv" else "saml-overlever", behold, behold["id"])
                        conn.execute("UPDATE inbox_items SET bruger_id = ? WHERE id = ? AND bruger_id = ?",
                                     (kanonisk, behold["id"], behold["bruger_id"]))
                        omskrevet += 1
                    _efter_raekke(n)
                if not _frisk_identitet_ok(plan):         # genvalidér lige FØR commit; en exception ruller portionen tilbage
                    raise _afbryd("afbrudt_identitet", "identiteten ændredes midt i en portion — portionen er rullet tilbage", ud)
            ud["omskrevet"] += omskrevet                      # kun efter commit: rapporten viser aldrig det der blev rullet tilbage
            ud["slettet"] += slettet
            ud["committede_portioner"] += 1
            ud["committede_grupper"] += len(gruppe)
        return ud
    finally:
        laas.close()


def rest(owner: str, *, db_path: str | Path | None = None) -> int:
    """Antal rækker der stadig ligger under et verificeret legacy-alias (0 = ingen rest)."""
    return planlaeg(owner, db_path=db_path)["i_alt"]


#: Kanaler der er eksterne agenter/transport og ALDRIG må læse loggen, selv med en owner-token (MCP-agenter kører med ejerens
#: identitet men er ikke ejeren). Samme kanoniske identitet er ikke samme authority.
_EKSTERNE_KANALER = frozenset({"mcp", "external", "agent"})


def _laeseret_afvist(owner: str) -> str:
    """Tom streng = tilladt; ellers grunden. Kræver: eksplicit owner-rolle, ikke en ekstern agentkanal, samme KANONISKE identitet
    (friskt), og ingen afventende sletning."""
    from core.identity.workspace_context import current_channel, current_role, current_user_id

    if current_role() != "owner":
        return "kræver eksplicit owner-rolle"
    kanal = current_channel()
    if kanal in _EKSTERNE_KANALER or kanal.startswith("external"):
        return "ekstern agentkontekst har ikke ejerens authority over migrationsloggen"
    kanonisk = inbox_identity.kanonisk_ejer(owner)
    afsender = inbox_identity.kanonisk_ejer(current_user_id())
    if not kanonisk or not afsender or kanonisk != afsender:
        return "afsenderen er ikke ejeren"
    if _sletning_afventer(kanonisk):
        return "ejeren har en afventende sletning"
    return ""


def laes_log(owner: str, *, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Loggen for ``owner`` — KUN for den autentificerede ejer med eksplicit owner-authority. Alt andet afvises."""
    grund = _laeseret_afvist(owner)
    if grund:
        raise PermissionError(f"migrationsloggen kan ikke læses: {grund}")
    kanonisk = inbox_identity.kanonisk_ejer(owner)
    sti = _db_sti(db_path)
    if not sti.exists():
        return []
    conn = _ro_forbindelse(sti)
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (LOG_TABEL,)).fetchone():
            return []
        return [dict(r) for r in conn.execute(f"SELECT * FROM {LOG_TABEL} WHERE owner = ? ORDER BY id", (kanonisk,))]
    finally:
        conn.close()


def slet_log_for(owner: str) -> int:
    """Slet en ejers logposter (kaldes af erasure-vejen). Kræver et kanonisk id; returnerer antal slettede."""
    kanonisk = inbox_identity.kanonisk_ejer(owner)
    if not kanonisk or kanonisk != str(owner).strip():
        raise MigreringAfvist("slet_log_for kræver et aktivt, kanonisk bruger-id")
    from core.runtime.db import connect
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (LOG_TABEL,)).fetchone():
            return 0
        return conn.execute(f"DELETE FROM {LOG_TABEL} WHERE owner = ?", (kanonisk,)).rowcount
