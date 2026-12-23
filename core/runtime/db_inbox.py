"""Lageret bag indbakken: `inbox_items`.

Opgave 1 i `docs/superpowers/specs/2026-10-03-indbakke-som-kontrolflade-design.md`.

Hvorfor en EGEN tabel, og ikke `session_inbox`:
`session_inbox` er en **leveringskø**. `flush_session` sætter
`status='delivered'`, hvorefter `pending_for_session` ikke længere viser posten
— og «leveret» er ikke «afgjort». En post skal kunne stå åben efter levering,
efter en procesgenstart og uden en aktiv session, indtil nogen træffer en
afgørelse om den. Derfor en separat, idempotent kvittering.

Tre ting i skemaet er valgt mod målte fejl i huset:

* **Ensure-én-gang-per-proces.** `CREATE TABLE IF NOT EXISTS` tager eksklusiv
  lås. Målt 9/9-2026: en ensure-funktion kaldt pr. brugerbesked fra en
  daemon-tråd gav `sqlite3.OperationalError: database is locked` med ~50 %
  frekvens i suiten, fordi en samtidig `INSERT INTO chat_messages` ikke kunne
  få låsen inden `busy_timeout`. Rettelsen (ensure én gang pr. proces) stod som
  en separat opgave for den gamle tabel; den nye tabel får den fra starten frem
  for at arve fejlen.
* **Ingen payload.** Posten bærer sti OG størrelse, aldrig indhold. Et jobs
  output kan være 112 kB; lander det her, lander det i promptens hale, og så er
  kontrolfladen blevet den byrde den skulle lette.
* **Bruger er altid eksplicit.** Uden bruger-id spørges der `1 = 0` — ingen
  liste over alle brugere. Husstanden har flere brugere, og de andres
  workspaces er krypterede; en indbakke der blander dem er et databrud.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from core.runtime import db_inbox_alias as _alias
from core.runtime.db_core import connect

logger = logging.getLogger(__name__)

# Åben = kan stadig gate (hvis ejeren er verificeret). Alt andet er terminalt.
STATUS_AABEN: Final[str] = "aaben"
STATUS_DONE: Final[str] = "done"
STATUS_DROP: Final[str] = "drop"
#: Opgave 8: posten døde af sig selv. Terminal, ikke en sletning.
STATUS_UDLOEBET: Final[str] = "udloebet"
#: Opgave 9: kilden meldte sig færdig. En NEDGRADERING — beviset slettes ikke.
STATUS_AFSLUTTET_AF_KILDE: Final[str] = "afsluttet_af_kilde"
#: Kørslen posten vækkede endte med en fejl (12/11-2026). Egen værdi, ikke
#: `drop`: ingen har afvist posten, og den skal kunne ses som netop «forsøgt,
#: gik galt» frem for at ligne en beslutning nogen traf.
STATUS_FEJLET: Final[str] = "fejlet"

TERMINALE_STATUSSER: Final[frozenset[str]] = frozenset({
    STATUS_DONE, STATUS_DROP, STATUS_UDLOEBET, STATUS_AFSLUTTET_AF_KILDE,
    STATUS_FEJLET,
})

#: `jarvis` = verificeret som hans eget arbejde, må gate. `huset` = daemon,
#: heartbeat, recurring — må oprette, aldrig gate. `ukendt` = proveniensen kunne
#: ikke bevises; synlig, men aldrig blokerende.
EJER_JARVIS: Final[str] = "jarvis"
EJER_HUSET: Final[str] = "huset"
EJER_UKENDT: Final[str] = "ukendt"
#: `bruger` (4/10-2026): et MENNESKE har flagget posten. Egen værdi, ikke
#: `jarvis`, fordi de to har forskellig betydning i visningen og i gaten: en
#: Jarvis-post er noget HAN har lovet, en bruger-post er noget nogen har bedt
#: om. Og mærket skal kunne læses på linjen — `[dig]` mod `[bjørn]`.
EJER_BRUGER: Final[str] = "bruger"

_skema_klar = False
_skema_laas = threading.Lock()


def _nu() -> str:
    return datetime.now(UTC).isoformat()


def _ensure_skema(conn: sqlite3.Connection) -> None:
    """DDL ÉN gang pr. proces — se modulets docstring om den eksklusive lås."""
    global _skema_klar
    if _skema_klar:
        return
    with _skema_laas:
        if _skema_klar:  # en anden tråd kom først
            return
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS inbox_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bruger_id TEXT NOT NULL,
                kildetype TEXT NOT NULL,
                kilde_id TEXT NOT NULL,
                oprettende_run_id TEXT NOT NULL DEFAULT '',
                verificeret_ejer TEXT NOT NULL DEFAULT 'ukendt',
                kraever_handling INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'aaben',
                beskrivelse TEXT NOT NULL DEFAULT '',
                output_sti TEXT NOT NULL DEFAULT '',
                output_bytes INTEGER,
                paamindelser INTEGER NOT NULL DEFAULT 0,
                sidste_paamindelse_at TEXT NOT NULL DEFAULT '',
                sidste_paamindelse_tur TEXT NOT NULL DEFAULT '',
                sidste_vaekning_at TEXT NOT NULL DEFAULT '',
                sidste_vaekning_tur TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                afgjort_at TEXT NOT NULL DEFAULT '',
                afgjort_grund TEXT NOT NULL DEFAULT '',
                UNIQUE (bruger_id, kildetype, kilde_id)
            )
            """
        )
        _ensure_kolonner(conn)
        # Visningen spørger altid «åbne poster for DENNE bruger», og gaten
        # spørger det samme. Indekset bærer bruger først, fordi det er den
        # kolonne der ALDRIG er fri.
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_inbox_items_bruger_status
            ON inbox_items(bruger_id, status, id DESC)
            """
        )
        # Erasure-fencen (trigger + bagfyldte tombstone-id'er) følger tabellen: skemaoprettelse efter en sletning, en genoprettet database og
        # eksisterende tombstones sikres her, ikke kun ved selve sletningen. Intet sker hvis ingen sletning har fundet sted.
        try:
            from core.services.user_erasure_jobs import sikr_indbakke_fence
            sikr_indbakke_fence(conn)
        except Exception:  # fencen må aldrig vælte skemaoprettelsen
            logger.warning("db_inbox: erasure-fence kunne ikke sikres", exc_info=True)
        _skema_klar = True


#: Kolonner tilfoejet EFTER foerste udgave. Mønstret er husets:
#: `ALTER TABLE` i en idempotent ensure, ikke en migrations-fil.
#:
#: `expires_at` (Opgave 8): TOM streng = udløber ALDRIG, og det er et bevidst
#: valg frem for NULL. Tom streng sorterer FØR enhver ISO-dato, så en `<`-
#: sammenligning i SQL ville gøre hver post uden udløb til «udløbet» — derfor
#: har hver forespørgsel om udløb også et `expires_at != ''`.
#: `bloker` (4/10-2026, Opgave «bug-endpoint»): må DENNE post nægte en
#: mutation, selv om ejeren ikke er `jarvis`?
#:
#: Normalt kræver gating `verificeret_ejer == "jarvis"` — det du selv har
#: lovet kommer tilbage til dig. En post Bjørn flagger har HAM som ejer, så
#: den ville aldrig kunne gate under den regel.
#:
#: Bjørns valg 4/10: «synlig men gater ikke som standard». Så feltet er 0 som
#: default, og kun en eksplicit handling fra den autentificerede principal kan
#: sætte det. Det er den stærkeste proveniens der findes: huset kan informere,
#: Jarvis kan binde sig selv, og Bjørn kan kræve — men kun når han siger det.
_SENERE_KOLONNER: Final[tuple[tuple[str, str], ...]] = (
    ("expires_at", "TEXT NOT NULL DEFAULT ''"),
    ("bloker", "INTEGER NOT NULL DEFAULT 0"),
    # Vækkerens EGET spor (10/10-2026). Målt i drift: gaten og vækkeren delte
    # `sidste_paamindelse_tur`, og fordi gaten skriver sit run-id der når den
    # nægter en mutation, blev enhver post der havde fået bare én
    # gate-påmindelse permanent usynlig for vækkeren — netop de poster den
    # findes for. To skrivere med hver sin betydning må ikke dele ét felt.
    ("sidste_vaekning_at", "TEXT NOT NULL DEFAULT ''"),
    ("sidste_vaekning_tur", "TEXT NOT NULL DEFAULT ''"),
    # SAMTALEN posten hører til (14/10-2026). En afvist forpligtelse skal
    # kunne vække DEN samtale den blev bestilt i — ikke ejerens nyeste.
    # Uden kolonnen faldt `inbox_idle_waker._maal_session` til
    # `resolve_owner_app_session`, og præcisionen var kun så god som den
    # fallback. Bjørn: «tingene skal vække den aktive session de er bestilt i».
    ("session_id", "TEXT NOT NULL DEFAULT ''"),
    # ER POSTEN NOGENSINDE BLEVET VIST? (21/10-2026)
    #
    # Bjørn: «du kan sku da ikk bare feje dem uden og læse dem! de kunne have
    # været vigtige … tingene skal ik kunne hobe sig op men det betyder sq ikk
    # at de bare ubetinget skal ud uden de er læst.»
    #
    # Han havde ret, og fejeren jeg havde skrevet var forkert på præcis det
    # punkt: den målte ALDER, ikke om posten var set. Seks
    # runtime-inspektioner med rigtige fund («én ting der kræver dig», «tre
    # ting kræver opmærksomhed») blev fejet ulæste, fordi de var 6 timer
    # gamle — og prompten viser kun `_PROMPT_LOFT` (6) linjer per sektion, så
    # en post kunne stå i dagevis uden nogensinde at have været på skærmen.
    #
    # Tom streng = aldrig vist. Det er den tilstand fejeren IKKE må røre.
    ("vist_at", "TEXT NOT NULL DEFAULT ''"),
    # Leveringsprioritet og kvittering. ``vist_at`` beviser prompt-visning;
    # disse to beviser en aktiv-runde-levering uden at lukke selve posten.
    ("importance", "TEXT NOT NULL DEFAULT 'normal'"),
    ("leveret_til_run_id", "TEXT NOT NULL DEFAULT ''"),
    ("leveret_at", "TEXT NOT NULL DEFAULT ''"),
    # OPGAVENS ID (11/11-2026). En vækning skal kunne fortsætte den forpligtelse
    # den blev booket som, ikke bare starte et løsrevet run. `wakeup_dispatcher`
    # bar feltet videre til `start_autonomous_stream_run` indtil vækningerne
    # blev flyttet gennem indbakken; uden kolonnen taber den migrering båndet
    # mellem vækning og opgave — og tabet er usynligt, fordi runnet stadig
    # starter. Det er præcis den slags der først ses når nogen leder efter det.
    ("task_id", "TEXT NOT NULL DEFAULT ''"),
    # PERMISSIONS-KILDEN (målt 9/11-2026). `session_id` er hvor runnet LANDER,
    # og den kan være en `auto-*`-silo født `ask`. Adgangsniveauet skal læses
    # fra den samtale vækningen blev BOOKET i — det er der Bjørn satte «fuld
    # adgang». To felter, fordi de to spørgsmål har hver sit svar: hvor skal
    # det køre, og hvilken tilladelse gælder.
    ("permission_session", "TEXT NOT NULL DEFAULT ''"),
    # HERKOMSTEN (11/11-2026). `start_autonomous_run` mærker runnet med en
    # `origin` (dream, heartbeat, scheduled, recurring …). Den forsvandt da
    # vækningerne blev flyttet gennem indbakken: wakeren skrev ALTID "inbox",
    # så et drømme-run og en påmindelse blev umulige at skelne i telemetrien —
    # og «hvem vækkede mig?» er netop det spørgsmål en vækning skal kunne
    # svare på. Gatewayen falder tilbage til `kilde`, så feltet aldrig er tomt
    # for en kilde der navngav sig.
    ("origin", "TEXT NOT NULL DEFAULT ''"),
    # BUDGETTET (11/11-2026). `routine_dispatch` og side-opgave-vækkeren
    # sender begge `max_tool_calls`, `max_seconds` og `tool_scope` til
    # starteren. Flyttede man dem gennem indbakken uden at bære felterne,
    # forsvandt budget-styringen TAVST: runnet starter og ser rigtigt ud,
    # men kører uden loft. `max_tool_calls = 0` betyder «intet loft» og er
    # derfor en gyldig værdi, ikke en manglende.
    ("max_tool_calls", "INTEGER NOT NULL DEFAULT 0"),
    ("max_seconds", "REAL NOT NULL DEFAULT 0"),
    ("tool_scope", "TEXT NOT NULL DEFAULT ''"),
)

from core.runtime.db_inbox_admission import COLUMNS as _ADMISSION_COLUMNS
_SENERE_KOLONNER += _ADMISSION_COLUMNS


def _ensure_kolonner(conn: sqlite3.Connection) -> None:
    """Tilføj kolonner der kom senere. Idempotent; kaster ikke på en dublet."""
    kendte = {r[1] for r in conn.execute("PRAGMA table_info(inbox_items)")}
    for navn, type_ in _SENERE_KOLONNER:
        if navn in kendte:
            continue
        try:
            conn.execute(f"ALTER TABLE inbox_items ADD COLUMN {navn} {type_}")
        except sqlite3.OperationalError as exc:
            # En anden proces kan have tilfoejet den mellem PRAGMA og ALTER.
            # «duplicate column» er altsaa et NORMALT udfald her, ikke en fejl
            # — men alt ANDET skal ses.
            if "duplicate column" not in str(exc).lower():
                logger.warning("db_inbox: kunne ikke tilfoeje %s: %s", navn, exc)


def _post_fra_raekke(r: sqlite3.Row) -> dict[str, Any]:
    """Rækken som en typet post. `output_bytes` bevarer sin NULL.

    `None` og `0` betyder IKKE det samme: `0 B` er en ægte tom fil, mens `None`
    er «filen er væk, størrelsen kan ikke oplyses». Mappes de sammen, kan
    visningen ikke skelne dem — og så står «0 B» hvor der burde stå at
    artefaktet er forsvundet.
    """
    b = r["output_bytes"]
    post = {
        "id": str(r["kilde_id"]),
        "bruger_id": str(r["bruger_id"]),
        "kildetype": str(r["kildetype"]),
        "kilde_id": str(r["kilde_id"]),
        "oprettende_run_id": str(r["oprettende_run_id"] or ""),
        "verificeret_ejer": str(r["verificeret_ejer"] or EJER_UKENDT),
        "kraever_handling": bool(r["kraever_handling"]),
        "status": str(r["status"]),
        "beskrivelse": str(r["beskrivelse"] or ""),
        "output_sti": str(r["output_sti"] or ""),
        "output_bytes": None if b is None else int(b),
        "paamindelser": int(r["paamindelser"] or 0),
        "sidste_paamindelse_at": str(r["sidste_paamindelse_at"] or ""),
        "sidste_paamindelse_tur": str(r["sidste_paamindelse_tur"] or ""),
        "sidste_vaekning_at": _felt(r, "sidste_vaekning_at"),
        "sidste_vaekning_tur": _felt(r, "sidste_vaekning_tur"),
        "created_at": str(r["created_at"] or ""),
        "afgjort_at": str(r["afgjort_at"] or ""),
        "afgjort_grund": str(r["afgjort_grund"] or ""),
        "expires_at": _felt(r, "expires_at"),
        "bloker": _felt(r, "bloker") in ("1", "True", "true"),
        "session_id": _felt(r, "session_id"),
        "vist_at": _felt(r, "vist_at"),
        "importance": _felt(r, "importance") or "normal",
        "leveret_til_run_id": _felt(r, "leveret_til_run_id"),
        "leveret_at": _felt(r, "leveret_at"),
        "task_id": _felt(r, "task_id"),
        "permission_session": _felt(r, "permission_session"),
        "origin": _felt(r, "origin"),
        "max_tool_calls": int(_felt(r, "max_tool_calls") or 0),
        "max_seconds": float(_felt(r, "max_seconds") or 0.0),
        "tool_scope": _felt(r, "tool_scope"),
    }
    import json
    post.update({name: _felt(r, name) for name, _ in _ADMISSION_COLUMNS})
    post['binding_version'] = int(post['binding_version'] or 0)
    post['claim_epoch'] = int(post['claim_epoch'] or 0)
    post['source_accepted_ack'] = int(post['source_accepted_ack'] or 0)
    post['source_terminal_ack'] = int(post['source_terminal_ack'] or 0)
    try:
        post['binding'] = json.loads(post['binding_json'] or '{}')
    except (ValueError, TypeError):
        post['binding'] = {}
    # ── Opgave 8: udløb er en BEREGNET tilstand ─────────────────────────────
    #
    # Den sættes her, ved LÆSNINGEN — ikke kun i fejeren. Posten dør i det
    # øjeblik nogen læser den, uden at et job skal køre. Fejeren skriver
    # derefter den terminale tilstand, så en post INGEN læser også får den;
    # det er hele grunden til at Opgave 8 bygges som begge dele og ikke som
    # beregningen alene (se `fej_udloebne`).
    #
    # `kraever_handling` falder SAMME sted, og det er spec'ens egen
    # begrundelse: «en post ikke kan gate i det uendelige ved at ingen rører
    # den.» Uden det led ville en udløbet post blive ved med at nægte en
    # mutation — en død post der blokerer.
    #
    # MÅLT 5/10-2026: funktionen fandtes, men blev kaldt NUL steder i
    # produktionen, så enhver frist var virkningsløs. Samme fejlform som
    # `expire_stale` havde, før `approval_expiry_daemon` blev skrevet.
    post["udloebet"] = er_udloebet(post)
    if post["udloebet"]:
        post["kraever_handling"] = False
    return post


def _felt(r: sqlite3.Row, navn: str) -> str:
    """Læs en kolonne der måske ikke findes i DENNE række endnu.

    En proces der kører den gamle kode kan have læst rækken før `ALTER TABLE`
    nåede at køre. Fald mod tom streng — altså «udløber aldrig» — frem for at
    kaste: en manglende kolonne må ikke kunne vælte en visning.
    """
    try:
        v = r[navn]
    except (IndexError, KeyError):  # kolonnen findes ikke i DENNE raekke endnu
        return ""
    return "" if v is None else str(v)


#: Opgave 8: hvor længe en post der KAN nægte en mutation må leve.
#:
#: Tallet står ét sted og kan ændres uden at røre andet. 30 dage er valgt som
#: «længere end nogen forpligtelse i dette hus har levet målt, og kortere end
#: for evigt» — den eneste grænse der ikke kan være vilkårlig er den øvre.
_FRIST_DAGE: Final[int] = 30


def opret_eller_hent(
    *,
    bruger_id: str,
    kildetype: str,
    kilde_id: str,
    oprettende_run_id: str = "",
    verificeret_ejer: str = EJER_UKENDT,
    kraever_handling: bool = False,
    beskrivelse: str = "",
    output_sti: str = "",
    output_bytes: int | None = None,
    bloker: bool = False,
    expires_at: str = "",
    session_id: str = "",
    importance: str = "normal",
    task_id: str = "",
    permission_session: str = "",
    origin: str = "",
    max_tool_calls: int = 0,
    max_seconds: float = 0.0,
    tool_scope: str = "",
) -> dict[str, Any]:
    """Idempotent registrering. Findes posten, returneres DEN — urørt.

    Genlevering af samme notifikation må ikke nulstille påmindelsestælleren
    eller en truffet afgørelse. `INSERT OR IGNORE` plus et efterfølgende opslag
    gør begge dele i én runde uden at læse-skrive-kapløbe: taber vi kapløbet om
    indsættelsen, finder opslaget den andens række, hvilket er netop det
    idempotente svar.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    kildetype = str(kildetype or "").strip()
    if not bruger_id or not kilde_id or not kildetype:
        return {"status": "fejl", "error": "bruger_id, kildetype og kilde_id kraeves"}
    # ── Produsenten for `expires_at` (Opgave 8, målt 5/10-2026) ─────────────
    #
    # Feltet havde nul skrivere i drift: `saet_udloeb()` fandtes, men blev
    # kaldt NUL steder uden for tests, og ingen post havde nogensinde båret en
    # frist. Reglen lægges HER og ikke hos de fire kaldere, fordi både
    # `kraever_handling` og `bloker` er kendt netop her — tre kopier ville
    # være tre steder at holde enige.
    #
    # HVEM får en frist: kun en post der KAN nægte en mutation. Det er
    # spec'ens egen sætning — «kraever_handling falder ved udløb, så en post
    # ikke kan gate i det uendelige ved at ingen rører den». En informerende
    # post uden frist er harmløs; en blokerende post uden frist er en
    # permanent lås.
    #
    # HVEM får den IKKE: de kildetyper der ikke kan gate. En beslutnings-post
    # genregistreres af sin kilde hver runde, og en frist ville slås mod
    # `genaabn_af_kilde` — posten ville udløbe og blive genåbnet i ét væk.
    if not str(expires_at or "").strip() and (kraever_handling or bloker):
        expires_at = (datetime.now(UTC) + timedelta(days=_FRIST_DAGE)).isoformat()
    from core.services.inbox_importance import normalize_importance
    importance_n = normalize_importance(importance)
    with connect() as conn:
        _fremmed_tx = bool(conn.in_transaction)       # åben FØR vi gjorde noget: ikke vores at committe eller rulle tilbage
        _ensure_skema(conn)
        # ATOMICITET: UNIQUE(bruger_id, kildetype, kilde_id) beskytter IKKE på tværs af aliaser (Discord-id og kanonisk id er to
        # forskellige nøgler). Slå-op → vælg ejer → INSERT skal derfor være ÉT atomart trin: skrivelåsen tages FØR opslaget, så to
        # samtidige producenter (kanonisk + alias) for samme kildeidentitet serialiseres, og den anden ser den førstes række.
        # En FREMMED transaktion (conn.in_transaction) respekteres: vi begynder, committer og ruller aldrig noget der ikke er vores.
        if _alias.aktiv() and not _fremmed_tx:
            conn.execute("BEGIN IMMEDIATE")
        # Dedup alias-bevidst: findes (kildetype, kilde_id) allerede under et VERIFICERET alias, genbruges den række — ellers ville en
        # producent der skifter til kanonisk skrivning oprette en dublet af en eksisterende legacy-post. Flere match → ingen genbrug.
        _ejer = _alias.skrivende_ejer(conn, bruger_id, kilde_id, kildetype=kildetype)
        if _ejer is None:
            return {"status": "fejl", "error": "tvetydig_ejer: nøglen findes under flere aliaser for samme ejer"}
        bruger_id = _ejer
        if _fremmed_tx:
            conn.execute("SAVEPOINT inbox_opret")          # kun vores INSERT kan rulles tilbage; kalderens transaktion er urørt
        try:
            conn.execute(
                """
                INSERT OR IGNORE INTO inbox_items (
                    bruger_id, kildetype, kilde_id, oprettende_run_id,
                    verificeret_ejer, kraever_handling, status, beskrivelse,
                    output_sti, output_bytes, created_at, bloker, expires_at,
                    session_id, importance, task_id, permission_session, origin,
                    max_tool_calls, max_seconds, tool_scope
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (bruger_id, kildetype, kilde_id, str(oprettende_run_id or ""),
                 str(verificeret_ejer or EJER_UKENDT), 1 if kraever_handling else 0,
                 STATUS_AABEN, str(beskrivelse or ""), str(output_sti or ""),
                 output_bytes, _nu(), 1 if bloker else 0, str(expires_at or ""),
                 str(session_id or ""), importance_n, str(task_id or ""),
                 str(permission_session or ""), str(origin or ""),
                 int(max_tool_calls or 0), float(max_seconds or 0.0),
                 str(tool_scope or "")),
            )
        except sqlite3.IntegrityError as exc:
            if "account erasure pending" not in str(exc):
                raise
            # Fencen fra erasure: ingen indbakkedata for en slettet bruger kan genoprettes af en producent — heller ikke via et legacy-id.
            if _fremmed_tx:
                conn.execute("ROLLBACK TO inbox_opret")    # SAVEPOINT-kontrakten: aldrig conn.rollback() på en fremmed transaktion
                conn.execute("RELEASE inbox_opret")
            else:
                conn.rollback()
            _alias.tael["afvist_identitet"] += 1
            return {"status": "fejl", "error": "konto_under_sletning"}
        else:
            if _fremmed_tx:
                conn.execute("RELEASE inbox_opret")
        # A source may learn that an existing open finding is more important.
        # Never downgrade: critical/high must not be erased by a later default.
        conn.execute(
            "UPDATE inbox_items SET importance = ? WHERE bruger_id = ? "
            "AND kildetype = ? AND kilde_id = ? AND status = ? "
            "AND CASE importance WHEN 'critical' THEN 3 WHEN 'high' THEN 2 "
            "WHEN 'normal' THEN 1 ELSE 0 END < ?",
            (importance_n, bruger_id, kildetype, kilde_id, STATUS_AABEN,
             {"low": 0, "normal": 1, "high": 2, "critical": 3}[importance_n]),
        )
        r = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id = ? AND kildetype = ? "
            "AND kilde_id = ?",
            (bruger_id, kildetype, kilde_id),
        ).fetchone()
    if r is None:
        # Skrivningen fejlede uden at kaste. Det er husets hyppigste fejlform:
        # en fejl der bliver en vaerdi man ikke kan skelne fra et lovligt svar.
        # Her bliver den en TYPET fejl, og kalderen skal laese den.
        return {"status": "fejl", "error": "posten kunne ikke skrives eller laeses"}
    return {"status": "ok", "post": _post_fra_raekke(r)}


def hent(*, bruger_id: str, kilde_id: str) -> dict[str, Any] | None:
    """Én post for ÉN bruger. Ingen bruger ⇒ None, aldrig en anden brugers."""
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    if not bruger_id or not kilde_id:
        return None
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        r = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
            (bruger_id, kilde_id),
        ).fetchone()
    return None if r is None else _post_fra_raekke(r)


def nyeste_for_kilde(*, bruger_id: str, kilde_id: str) -> dict[str, Any] | None:
    """Nyeste post for en kilde — ogsaa naar den er gemt med generation-suffiks.

    Hvorfor den findes (12/11-2026)
    -------------------------------
    `hent` slår op på det PRAECISE id. Men en post der beskriver en GENTAGET
    hændelse gemmes som ``<id>-<generation>`` — `report_background_outcome` gør
    det for at en løst sag ikke skal sluge en ægte gentagelse. Det præcise
    opslag finder derfor kun den FØRSTE generation, og
    `report_background_recovered` svarede «ingen-post» om netop de advarsler
    der var gentagelser. Målt: post 262358 — en cadence-producer der overskred
    sin tidsgrænse for anden gang — kunne ikke lukke sig selv.

    Den NYESTE er den eneste der beskriver tilstanden lige nu: en ældre
    generation er en anden, allerede afsluttet hændelse.

    `_` og `%` escapes i prefixet. Kilde-id'er må indeholde `_` (fx
    `central_hypothesis_sampler`), og uescaped er `_` et LIKE-wildcard for ét
    vilkårligt tegn — så et opslag kunne ramme en ANDEN kildes post.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    if not bruger_id or not kilde_id:
        return None
    prefix = (
        kilde_id.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )
    with connect() as conn:
        _ensure_skema(conn)
        klausul, ejere = _alias.in_klausul(bruger_id)
        r = conn.execute(
            f"SELECT * FROM inbox_items WHERE {klausul} "
            "AND (kilde_id = ? OR kilde_id LIKE ? ESCAPE '\\') "
            "ORDER BY id DESC LIMIT 1",
            (*ejere, kilde_id, f"{prefix}-%"),
        ).fetchone()
    return None if r is None else _post_fra_raekke(r)


def liste(
    *,
    bruger_id: str,
    kun_aabne: bool = True,
    maks: int = 500,
) -> list[dict[str, Any]]:
    """Poster for ÉN bruger. Tom bruger ⇒ tom liste, ALDRIG alle brugeres.

    `list_pending_for_current_user()` læser alle ved tom kontekst, og
    `list_wakeups()` er global. Den slags implicit kontekst er grunden til at
    denne funktion kræver bruger-id som nøgleord uden standardværdi.
    """
    bruger_id = str(bruger_id or "").strip()
    if not bruger_id:
        return []
    klausul, ejere = _alias.in_klausul(bruger_id)
    sql = f"SELECT * FROM inbox_items WHERE {klausul}"
    p: list[Any] = [*ejere]
    if kun_aabne:
        sql += " AND status = ?"
        p.append(STATUS_AABEN)
    sql += " ORDER BY id ASC LIMIT ?"
    p.append(max(int(maks), 1))
    with connect() as conn:
        _ensure_skema(conn)
        rows = conn.execute(sql, tuple(p)).fetchall()
    return [_post_fra_raekke(r) for r in rows]


def afgoer(
    *,
    bruger_id: str,
    kilde_id: str,
    ny_status: str,
    grund: str = "",
) -> dict[str, Any]:
    """Sæt en terminal status. Idempotent: en allerede afgjort post ændres IKKE.

    Returnerer typet: `ok` (vi afgjorde den nu), `allerede` (den var afgjort —
    med den status den HAR, ikke den vi bad om), `ukendt` (ingen sådan post for
    denne bruger) eller `fejl`. Aldrig prosa, og `ukendt` må aldrig komme ud som
    en succes: et ukendt id der melder «ok» er præcis den fejlform huset rammer
    oftest.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    if ny_status not in TERMINALE_STATUSSER:
        return {"status": "fejl", "error": f"ikke en terminal status: {ny_status}"}
    if not bruger_id or not kilde_id:
        return {"status": "fejl", "error": "bruger_id og kilde_id kraeves"}
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        _skjult = _alias.aabne_kollision(conn, bruger_id, kilde_id)
        if _skjult:
            return {"status": "kollision", "id": kilde_id, "aabne_under_alias": _skjult}
        r = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
            (bruger_id, kilde_id),
        ).fetchone()
        if r is None:
            return {"status": "ukendt", "id": kilde_id}
        nuv = str(r["status"])
        if nuv in TERMINALE_STATUSSER:
            return {"status": "allerede", "id": kilde_id, "havde": nuv}
        # `status = 'aaben'` i WHERE gør skrivningen atomar mod en samtidig
        # afgørelse: taber vi kapløbet, rammer UPDATE nul rækker, og vi melder
        # `allerede` frem for at overskrive den andens afgørelse.
        cur = conn.execute(
            "UPDATE inbox_items SET status = ?, kraever_handling = 0, "
            "afgjort_at = ?, afgjort_grund = ? "
            "WHERE bruger_id = ? AND kilde_id = ? AND status = ?",
            (ny_status, _nu(), str(grund or ""), bruger_id, kilde_id, STATUS_AABEN),
        )
        if cur.rowcount == 0:
            r2 = conn.execute(
                "SELECT status FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
                (bruger_id, kilde_id),
            ).fetchone()
            return {"status": "allerede", "id": kilde_id,
                    "havde": str(r2["status"]) if r2 else "ukendt"}
    return {"status": "ok", "id": kilde_id, "ny_status": ny_status}


#: De to statusser der betyder UDSÆTTELSE, ikke afslutning. Kun de to må en
#: kilde genåbne: `done` er udført arbejde, og `afsluttet_af_kilde` betyder
#: kilden er væk — at genoplive nogen af dem ville genåbne noget afgjort.
GENAABNING_STATUSSER: Final[frozenset[str]] = frozenset({
    STATUS_DROP, STATUS_UDLOEBET,
})


def genaabn_af_kilde(*, bruger_id: str, kilde_id: str) -> dict[str, Any]:
    """Genåbn en post der blev UDSAT, når dens kilde stadig melder den aktuel.

    ## Hvorfor den findes (målt 5/10-2026)

    `registrer_i_indbakken`s docstring lovede at en droppet beslutnings-post
    «kommer tilbage ved næste registrering, fordi beslutningen stadig står under
    tærsklen». Det kunne den ikke — og ingen af de tre veje bar det:

    * `expires_at` blev aldrig sat (tom streng ⇒ udløber ALDRIG, se `er_udloebet`).
    * `saet_udloeb()` er den eneste skriver af feltet og havde NUL kaldere
      uden for tests.
    * `opret_eller_hent` er `INSERT OR IGNORE` + opslag og returnerer en
      EKSISTERENDE række urørt — så genregistrering var en no-op for en post der
      allerede fandtes.

    Målt i drift: 76 beslutnings-poster stod i `drop` og kom aldrig igen. Det er
    præcis den fejlform gatens egen begrundelse advarer mod: «et bånd der kan
    revoke, sletter systematisk de svære og beholder de lette — den modsatte af
    læring.»

    ## Grænsen, og hvorfor den er sikker

    Kun `drop` og `udloebet` kan genåbnes. Kalderen (`registrer_kilde`) gater
    desuden på KILDETYPEN: kun en post der ikke kan nægte en mutation må flyttes
    af sin kilde. Ellers kunne en daemon genåbne en blokerende post og dermed
    omgå skrive-kontrakten ad en ny vej.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    if not bruger_id or not kilde_id:
        return {"status": "fejl", "error": "bruger_id og kilde_id kraeves"}
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        _skjult = _alias.aabne_kollision(conn, bruger_id, kilde_id)
        if _skjult:
            return {"status": "kollision", "id": kilde_id, "aabne_under_alias": _skjult}
        # `status IN (…)` i WHERE gør skrivningen atomar mod en samtidig
        # afgørelse: rammer vi nul rækker, var posten ikke til at genåbne.
        cur = conn.execute(
            "UPDATE inbox_items SET status = ?, kraever_handling = 0, "
            "afgjort_at = '', afgjort_grund = '', paamindelser = 0, "
            "sidste_paamindelse_at = '', sidste_paamindelse_tur = '', "
            # Vækningens spor ryddes SAMME sted (10/10-2026): en genåbnet post
            # skal kunne vække igen. Uden dette arvede den vækkerens gamle spor
            # og stod permanent usynlig — samme blindhed som gatens spor gav.
            "sidste_vaekning_at = '', sidste_vaekning_tur = '', "
            # Fristen ryddes SAMMEN med genåbningen (5/10-2026). Ellers arvede
            # en genåbnet post den frist der netop fik den til at udløbe, og
            # den ville være død igen i samme sekund — `er_udloebet` er
            # beregnet ved læsning. Genåbningen sætter samtidig
            # `kraever_handling = 0`, så posten ikke længere kan gate og
            # derfor heller ikke har brug for en frist.
            "expires_at = '', "
            # `vist_at` ryddes SAMME sted (10/11-2026), af samme grund som
            # fristen: `luk_forældede_informerende` dropper en informerende post
            # hvis `vist_at` er ældre end 6 timer. Blev feltet ikke ryddet,
            # arvede en genåbnet post den visning der netop fik den til at blive
            # udsat — og blev dømt igen ved næste sweep. Målt i drift:
            # genstart-bekræftelsen blev genåbnet kl. 13:12:58 og droppet igen
            # kl. 13:15:26, så Bjørn aldrig så den.
            "vist_at = '' "
            "WHERE bruger_id = ? AND kilde_id = ? AND status IN (?, ?)",
            (STATUS_AABEN, bruger_id, kilde_id, STATUS_DROP, STATUS_UDLOEBET),
        )
        if cur.rowcount == 0:
            return {"status": "allerede", "id": kilde_id}
        r = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
            (bruger_id, kilde_id),
        ).fetchone()
    if r is None:
        return {"status": "fejl", "error": "posten kunne ikke genaabnes"}
    return {"status": "ok", "id": kilde_id, "post": _post_fra_raekke(r)}


def opdater_beskrivelse(
    *, bruger_id: str, kilde_id: str, beskrivelse: str,
) -> dict[str, Any]:
    """Lad kilden rette TEKSTEN på en post der ikke er afgjort.

    ## Hvorfor den findes (målt 5/10-2026)

    `opret_eller_hent` er `INSERT OR IGNORE` plus et opslag, så en posts
    beskrivelse blev skrevet ÉN gang og derefter FROSSET. For en beslutnings-post
    er teksten «[<bånd> <score>%] <direktiv>» — og scoren er LEVENDE: den ændrer
    sig hver gang et review dømmer beslutningen. Målt i drift:
    `dec_b596dcde9db7` stod med «[imperativ 33%]» i indbakken mens
    `decision_adherence_section()` viste «Adherence 50% (advisory band)». Den
    flade Bjørn læser løj om båndet.

    Det er samme fejlform som `expires_at` (samme dag): en regel der kun gælder
    ved INSERT dækker ikke de rækker der allerede står der.

    ## Snapshot eller visning?

    Beskrivelsen er en VISNING, ikke et snapshot. Et snapshot beskriver hvad der
    skete på et tidspunkt, og dér er en frossen tekst korrekt. Denne post peger
    på en AKTUEL forpligtelse, og båndet er en egenskab ved beslutningen NU — så
    teksten skal følge den. Derfor opdateres den, frem for at visningen
    genberegner båndet: tærsklerne (`_CRITICAL_THRESHOLD`, `_ADVISORY_THRESHOLD`)
    bor i gaten, og en kopi i visningen ville drive fra dem.

    ## Grænsen

    Kun en post der er `aaben`. `done` er udført arbejde og
    `afsluttet_af_kilde` betyder kilden er væk; ny tekst ind i dem ville ændre
    en afsluttet historik. En `drop`/`udloebet`-post får sin tekst i samme runde
    den genåbnes — `genaabn_af_kilde` sætter `aaben` først, og kalderen
    (`inbox_state.registrer_kilde`) retter teksten EFTER genåbningen.

    Returnerer typet, aldrig prosa: `ok` (retter nu), `uaendret` (teksten var
    identisk — nul rækker, ingen skrivning), `afgjort` (posten er ikke aaben),
    `ukendt` (ingen sådan post) eller `fejl`.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    ny = str(beskrivelse or "")
    if not bruger_id or not kilde_id:
        return {"status": "fejl", "error": "bruger_id og kilde_id kraeves"}
    if not ny:
        # En tom tekst er ikke en rettelse. Uden dette led ville en kilde der et
        # øjeblik ikke KENDER sin tekst kunne slette den eneste posten har.
        return {"status": "allerede", "id": kilde_id, "grund": "tom beskrivelse"}
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        # `beskrivelse != ?` gør skrivningen idempotent: uændret tekst rører nul
        # rækker, så en kilde der melder det samme hvert tick er gratis.
        cur = conn.execute(
            "UPDATE inbox_items SET beskrivelse = ? "
            "WHERE bruger_id = ? AND kilde_id = ? AND status = ? "
            "AND beskrivelse != ?",
            (ny, bruger_id, kilde_id, STATUS_AABEN, ny),
        )
        if cur.rowcount == 0:
            # Nul rækker betyder ÉN af tre ting, og de er ikke det samme. Vi
            # skelner, fordi en kalder der læser «uaendret» om en post der ikke
            # findes bygger på et fravær der ikke er der — og `ukendt` må aldrig
            # komme ud som en succes.
            r0 = conn.execute(
                "SELECT status FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
                (bruger_id, kilde_id),
            ).fetchone()
            if r0 is None:
                return {"status": "ukendt", "id": kilde_id}
            if str(r0["status"]) != STATUS_AABEN:
                return {"status": "afgjort", "id": kilde_id,
                        "status_fundet": str(r0["status"])}
            return {"status": "uaendret", "id": kilde_id}
        r = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
            (bruger_id, kilde_id),
        ).fetchone()
    if r is None:
        return {"status": "fejl", "error": "posten forsvandt under opdateringen"}
    return {"status": "ok", "id": kilde_id, "post": _post_fra_raekke(r)}


def noter_paamindelse(*, bruger_id: str, kilde_id: str, tur: str) -> dict[str, Any]:
    """Tæl ÉN leveret påmindelse. Samme tur to gange tæller ÉN gang.

    Tælleren skal være durabel og per post: en volatil tæller nulstillede sig
    ved en procesgenstart, og påmindelsen kom aldrig. Og `tur`-nøglen findes
    fordi trin 1 ikke må fyre i hver runde — uden den ville en enkelt tur kunne
    tælle sig op til tærsklen alene og springe hele den høflige anmodning over.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    tur = str(tur or "").strip()
    if not bruger_id or not kilde_id or not tur:
        return {"status": "fejl", "error": "bruger_id, kilde_id og tur kraeves"}
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        cur = conn.execute(
            "UPDATE inbox_items SET paamindelser = paamindelser + 1, "
            "sidste_paamindelse_at = ?, sidste_paamindelse_tur = ? "
            "WHERE bruger_id = ? AND kilde_id = ? AND status = ? "
            "AND sidste_paamindelse_tur != ?",
            (_nu(), tur, bruger_id, kilde_id, STATUS_AABEN, tur),
        )
        if cur.rowcount == 0:
            r = conn.execute(
                "SELECT * FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
                (bruger_id, kilde_id),
            ).fetchone()
            if r is None:
                return {"status": "ukendt", "id": kilde_id}
            if str(r["sidste_paamindelse_tur"]) == tur:
                return {"status": "samme_tur", "id": kilde_id,
                        "paamindelser": int(r["paamindelser"] or 0)}
            return {"status": "ikke_aaben", "id": kilde_id, "havde": str(r["status"])}
        r = conn.execute(
            "SELECT paamindelser FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
            (bruger_id, kilde_id),
        ).fetchone()
    return {"status": "ok", "id": kilde_id,
            "paamindelser": int(r["paamindelser"]) if r else 0}


def nulstil_paamindelse(*, bruger_id: str, kilde_id: str) -> dict[str, Any]:
    """Ryd påmindelses-sporet, så posten kan vækkes igen.

    Bruges af `inbox_idle_waker` når et run-start FEJLER efter sporet er sat:
    uden dette ville posten stå som «vækket» uden at nogen blev vækket, og
    næste runde ville springe den over. Tælleren `paamindelser` røres ikke —
    den er den durable historik over hvor mange gange posten ER påmindet om.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    if not bruger_id or not kilde_id:
        return {"status": "fejl", "error": "bruger_id og kilde_id kraeves"}
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        cur = conn.execute(
            "UPDATE inbox_items SET sidste_paamindelse_at = '', "
            "sidste_paamindelse_tur = '' "
            "WHERE bruger_id = ? AND kilde_id = ? AND status = ?",
            (bruger_id, kilde_id, STATUS_AABEN),
        )
        if cur.rowcount == 0:
            return {"status": "ikke_aaben", "id": kilde_id}
    return {"status": "ok", "id": kilde_id}


# ── vækningens EGET spor (10/10-2026) ───────────────────────────────────────
#
# Målt i drift: gaten og vækkeren delte `sidste_paamindelse_tur`. `inbox_gate`
# skriver sit run-id der når den nægter en mutation; vækkeren krævede feltet
# TOMT for at vække. Konsekvensen var skarp — enhver post der havde fået bare
# én gate-påmindelse kunne ALDRIG vække, og det er præcis de poster vækkeren
# findes for. Funktionen var derfor virkningsløs for sit eget formål.
#
# To skrivere med hver sin betydning må ikke dele ét felt. Parret her er
# bevidst en SPEJLING af påmindelses-parret: samme form, samme idempotens,
# men sit eget felt — så de to aldrig kan blinde hinanden igen.


def noter_vaekning(*, bruger_id: str, kilde_id: str, tur: str) -> dict[str, Any]:
    """Notér at vækkeren har fyret for posten. Samme tur to gange tæller ÉN gang.

    `tur` er vækkerens faste mærke (`inbox-idle-waker`), ikke et run-id: det er
    vækkeren der har handlet, og sporet skal kunne læses som netop det. Skrives
    FØR run'et startes — kaster starten, ruller `nulstil_vaekning` det tilbage.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    tur = str(tur or "").strip()
    if not bruger_id or not kilde_id or not tur:
        return {"status": "fejl", "error": "bruger_id, kilde_id og tur kraeves"}
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        cur = conn.execute(
            "UPDATE inbox_items SET sidste_vaekning_at = ?, "
            "sidste_vaekning_tur = ? "
            "WHERE bruger_id = ? AND kilde_id = ? AND status = ? "
            "AND binding_version = 0 AND sidste_vaekning_tur != ?",
            (_nu(), tur, bruger_id, kilde_id, STATUS_AABEN, tur),
        )
        if cur.rowcount == 0:
            r = conn.execute(
                "SELECT * FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
                (bruger_id, kilde_id),
            ).fetchone()
            if r is None:
                return {"status": "ukendt", "id": kilde_id}
            if str(r["sidste_vaekning_tur"]) == tur:
                return {"status": "samme_tur", "id": kilde_id}
            return {"status": "ikke_aaben", "id": kilde_id, "havde": str(r["status"])}
    return {"status": "ok", "id": kilde_id}


def nulstil_vaekning(*, bruger_id: str, kilde_id: str) -> dict[str, Any]:
    """Ryd vækningens spor, så posten kan vækkes igen.

    Spejling af `nulstil_paamindelse` — men på sit EGET felt. Rører hverken
    `paamindelser` eller påmindelses-sporet: de tilhører gaten, og en rollback
    af en vækning må ikke slette gatens historik.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    if not bruger_id or not kilde_id:
        return {"status": "fejl", "error": "bruger_id og kilde_id kraeves"}
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        cur = conn.execute(
            "UPDATE inbox_items SET sidste_vaekning_at = '', "
            "sidste_vaekning_tur = '' "
            "WHERE bruger_id = ? AND kilde_id = ? AND status = ? AND binding_version = 0",
            (bruger_id, kilde_id, STATUS_AABEN),
        )
        if cur.rowcount == 0:
            return {"status": "ikke_aaben", "id": kilde_id}
    return {"status": "ok", "id": kilde_id}


# ── Opgave 8: udløb ─────────────────────────────────────────────────────────
#
# BESLUTNINGEN (trin 1): udløb bygges, og det bygges som **beregnet tilstand
# PLUS en fejer** — ikke beregnet alene.
#
# Præcedensen er godkendelsernes, men den siger det modsatte af hvad dens form
# antyder. `db_governance` beregner `effective_approval_state` ved læsning,
# præcis som en «doven» løsning ville. Og `sweep_expired_intents` blev
# TILFØJET bagefter, med sin egen begrundelse:
#
#   «Udloebet er DOVENT: det sker naar den samme intention slaas op paa ny. En
#    intention ingen spoerger til igen bliver derfor staaende `pending` for
#    evigt. MAALT 10/9-2026: fire raekker med udloeb 23, 50, 115 og 115 dage
#    tilbage i tiden, alle stadig `pending`.»
#
# Fejeren findes altså fordi beregningen ikke var nok. Indbakken er mindre
# udsat, fordi visningen læser alle åbne poster hver tur — men «hver tur»
# gælder kun for en bruger hvis session faktisk kører. En post der tilhører en
# inaktiv bruger rammes af samme kurve, bare langsommere.
#
# Beregningen er det der DRÆBER posten (med det samme, uden at noget job skal
# køre). Fejeren er det der sikrer at en post ingen læser også får sin
# terminale tilstand SKREVET, så Opgave 7 kan tælle den.

#: ISO-grænsen SKAL dannes med `strftime('%Y-%m-%dT%H:%M:%S', …)`, ikke med
#: `datetime('now', …)`. `created_at` er ISO **med `T`**, og `T` sorterer EFTER
#: mellemrum — så `datetime('now')` som grænse slipper hele dagen igennem.
#: Den fælde er ramt FIRE gange i dette hus.
_ISO_NU = "strftime('%Y-%m-%dT%H:%M:%S','now')"


def er_udloebet(post: dict[str, Any], nu: datetime | None = None) -> bool:
    """Er posten udløbet? Beregnet, så den dør uden at et job skal køre.

    Fald-retningen er **BEVAR**, ikke udløb:

    * tom `expires_at` ⇒ udløber ALDRIG. Et bevidst valg: en post uden frist
      skal kunne stå til nogen afgør den.
    * uparsabel tekst ⇒ posten bevares, og det logges på WARNING. Godkendelsernes
      egen præcedens gør det modsatte (`except ValueError: expires_at = now`,
      altså «udløbet NU»), og det er forkert her: en skrivefejl i et
      tidsstempel må ikke kunne lukke en forpligtelse.
    * naivt tidsstempel ⇒ læses som UTC, samme som `db_governance` gør. Ellers
      sammenlignes æbler og pærer.
    * `expires_at == nu` ⇒ **udløbet**. Én side valgt og pinnet.
    """
    s = str(post.get("expires_at") or "").strip()
    if not s:
        return False
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        logger.warning("db_inbox: uparsabelt expires_at %r paa %r — posten BEVARES",
                       s[:40], str(post.get("kilde_id") or "")[:40])
        return False
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return d <= (nu or datetime.now(UTC))


def saet_udloeb(*, bruger_id: str, kilde_id: str, expires_at: str) -> dict[str, Any]:
    """Sæt (eller fjern, med tom streng) en posts frist."""
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    if not bruger_id or not kilde_id:
        return {"status": "fejl", "error": "bruger_id og kilde_id kraeves"}
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        cur = conn.execute(
            "UPDATE inbox_items SET expires_at = ? WHERE bruger_id = ? AND kilde_id = ?",
            (str(expires_at or ""), bruger_id, kilde_id))
    if cur.rowcount == 0:
        return {"status": "ukendt", "id": kilde_id}
    return {"status": "ok", "id": kilde_id, "expires_at": str(expires_at or "")}


def kraev_laesning(
    *, bruger_id: str, kilde_id: str, importance: str = "high",
) -> dict[str, Any]:
    """Gør en ÅBEN post gatende: «den skal LÆSES, ikke bare ligge».

    Bjørn 12/11-2026: «hvis du er aktiv lægge den markeret i inbox og forlange
    du læser den». Indtil nu fandtes kun to tilstande — start et run, eller
    vent. En post hvis run ikke KUNNE startes (samtalen var aktiv) stod derfor
    som `kraever_handling=0` og var hverken kørt eller krævet: usynligt
    arbejde der ventede for evigt.

    Virkningen er gatens egen, ikke en ny mekanisme: `kraever_handling` +
    `verificeret_ejer='jarvis'` er præcis den kandidat-regel
    `inbox_gate._gatende_poster` bruger. En FYRET vækning er ikke i
    `planlagte_vaekning_ids` (den læser kun `pending`), så den undtagelse
    rammer hende ikke.

    Kun ÅBNE poster opgraderes. En afgjort post er historie, og en fejlet
    hændelse må ikke genoplive den — derfor `status = 'aaben'` i WHERE.
    Fristen sættes hvis den mangler: samme regel som produsenten i
    `opret_eller_hent`, så en krævet post ikke kan låse i det uendelige.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    if not bruger_id or not kilde_id:
        return {"status": "fejl", "error": "bruger_id og kilde_id kraeves"}
    from core.services.inbox_importance import normalize_importance

    importance_n = normalize_importance(importance)
    frist = (datetime.now(UTC) + timedelta(days=_FRIST_DAGE)).isoformat()
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        cur = conn.execute(
            "UPDATE inbox_items SET kraever_handling = 1, "
            "importance = CASE WHEN CASE importance "
            "  WHEN 'critical' THEN 3 WHEN 'high' THEN 2 "
            "  WHEN 'normal' THEN 1 ELSE 0 END < ? "
            "THEN ? ELSE importance END, "
            "expires_at = CASE WHEN expires_at = '' THEN ? ELSE expires_at END "
            "WHERE bruger_id = ? AND kilde_id = ? AND status = ?",
            ({"low": 0, "normal": 1, "high": 2, "critical": 3}[importance_n],
             importance_n, frist, bruger_id, kilde_id, STATUS_AABEN),
        )
    if cur.rowcount == 0:
        return {"status": "ukendt", "id": kilde_id}
    return {"status": "ok", "id": kilde_id, "kraever_handling": True}


def fej_udloebne(*, maks: int = 500) -> dict[str, Any]:
    """Skriv den terminale tilstand for åbne poster hvis frist er passeret.

    Fejeren gør ikke posten død — beregningen har allerede gjort det. Den
    sikrer at en post INGEN slår op igen også får sin tilstand skrevet, så
    Opgave 7 kan skelne `udloebet` fra `released` uden årsag.

    Kørt to gange tæller den ikke samme post to gange: `status = 'aaben'` i
    WHERE gør skrivningen idempotent.
    """
    with connect() as conn:
        _ensure_skema(conn)
        # ── Bagudfyldning af fristen (målt 5/10-2026) ───────────────────────
        #
        # Produsenten i `opret_eller_hent` sætter kun en frist ved INDSÆTTELSE.
        # En post der blev oprettet FØR reglen fandtes — eller af en kodevej
        # der ikke går gennem den — stod derfor med tom frist, og tom betyder
        # «udløber ALDRIG». Målt i drift: `wake-467df5d319` (oprettet 04:57,
        # før fixet kl. 06:34) GATEDE med tom frist. Det er præcis den
        # permanente lås Opgave 8 findes for at forhindre: «en post må ikke
        # kunne gate i det uendelige ved at ingen rører den».
        #
        # Reglen er den SAMME som produsentens — kun en post der kan nægte en
        # mutation får en frist — og den lægges her fordi fejeren er den
        # eneste vej der ser ALLE åbne poster, uanset hvem der skrev dem.
        # `kraever_handling = 1` er den præcise betingelse: en informerende
        # post uden frist er harmløs.
        frist = (datetime.now(UTC) + timedelta(days=_FRIST_DAGE)).isoformat()
        bagud = conn.execute(
            "UPDATE inbox_items SET expires_at = ? "
            "WHERE status = ? AND kraever_handling = 1 AND expires_at = ''",
            (frist, STATUS_AABEN))
        bagudfyldt = bagud.rowcount
        cur = conn.execute(
            # `expires_at != ''` er ikke pynt: tom streng sorterer FØR enhver
            # ISO-dato, så uden den ville HVER post uden frist blive fejet.
            f"UPDATE inbox_items SET status = ?, kraever_handling = 0, "
            f"afgjort_at = ?, afgjort_grund = ? "
            f"WHERE status = ? AND expires_at != '' AND expires_at <= {_ISO_NU} "
            f"AND id IN (SELECT id FROM inbox_items WHERE status = ? "
            f"           AND expires_at != '' AND expires_at <= {_ISO_NU} LIMIT ?)",
            (STATUS_UDLOEBET, _nu(), "udloebet", STATUS_AABEN, STATUS_AABEN,
             max(int(maks), 1)))
        n = cur.rowcount
    if bagudfyldt:
        logger.info("db_inbox: gav %d gatende post(er) en frist (bagudfyldning)",
                    bagudfyldt)
    if n:
        logger.info("db_inbox: fejede %d udloebet post(er)", n)
    return {"status": "ok", "fejet": int(n or 0), "bagudfyldt": int(bagudfyldt or 0)}


# ── Oprydning af informerende poster (14/10-2026) ───────────────────────────
#
# BESLUTNINGEN: en informerende post får INGEN frist — det er et bevidst valg,
# og det står i `opret_eller_hent` med sin egen begrundelse («en post må ikke
# kunne gate i det uendelige»; fristen hænger sammen med gating). Men valget
# havde en konsekvens ingen havde målt: uden frist OG uden en fejer stod
# posten `aaben` for EVIGT. Målt 14/10-2026: `run_closure`-post 2869 sagde
# «run efterlod 4 ucommitteret fil(er)» kl. 05:01 — filerne blev committet
# 07:01, og intet kobler posten til den tilstand den beskriver. Den stod
# stadig åben, sandheden var væk, og tælleren «N åbne poster» voksede
# monotont med poster der ikke er opgaver.
#
# Løsningen rører IKKE frist-mekanismen (de tre tests der værner den er
# stadig sande): den giver informerende poster deres egen, langsommere vej ud.
# `drop` — ikke `done` — fordi `drop` er i `GENAABNING_STATUSSER`: en kilde
# der STADIG melder posten aktuel genåbner den ved næste registrering. Fejeren
# udsætter altså, den sletter ikke — samme semantik som resten af huset.

#: Hvor længe en VIST informerende post må stå åben før fejeren udsætter den.
#:
#: Målt 21/10-2026 (Bjørn: «det er et problem at de hober! Det burde bare
#: rulle»). De to produktive kilder lægger 26 poster i døgnet: 8 fra
#: `recurring` (én pr. kørsel, hver ~3. time) og 3-6 fra `dream`.
#:
#: ⚠️ RETTET SAMME DAG, efter Bjørn: «du kan sku da ikk bare feje dem uden og
#: læse dem! de kunne have været vigtige». Den første udgave af denne fejer
#: målte ALDER alene — og fejede seks runtime-inspektioner med rigtige fund
#: ulæste, fordi de var 6 timer gamle. Alder er ikke det samme som «set».
#: Fristen tælles derfor nu fra `vist_at`, og en post der ALDRIG har været
#: vist (`vist_at = ''`) rører fejeren ikke. Den kan hobe — men den kan ikke
#: forsvinde ulæst.
_OPRYDNING_TIMER: Final[int] = 6


def marker_vist(poster: list[str], *, bruger_id: str = "") -> int:
    """Stempl «denne post er nu vist til Jarvis». Idempotent.

    Kaldes af prompt-sektionen for præcis de poster den lagde i prompten —
    ikke for hele visningen. Det er forskellen mellem «findes i databasen» og
    «har været på skærmen», og det er hele grunden til at fejeren kan være
    sikker: den rører kun det der faktisk er læst.

    Første stempel vinder: en post der vises igen skal ikke nulstille sin
    egen frist, ellers kunne en post holdes i live for evigt ved at blive
    vist. `vist_at = ''` i WHERE gør det atomart.
    """
    ids = [str(p) for p in poster if str(p or "").strip()]
    if not ids:
        return 0
    nu = _nu()
    with connect() as conn:
        _ensure_skema(conn)
        n = 0
        for kilde_id in ids:
            if bruger_id:
                cur = conn.execute(
                    "UPDATE inbox_items SET vist_at = ? "
                    "WHERE kilde_id = ? AND bruger_id = ? AND vist_at = ''",
                    (nu, kilde_id, _alias.gemt_ejer(conn, bruger_id, kilde_id)))
            else:
                cur = conn.execute(
                    "UPDATE inbox_items SET vist_at = ? "
                    "WHERE kilde_id = ? AND vist_at = ''",
                    (nu, kilde_id))
            n += int(cur.rowcount or 0)
    return n


def noter_leveret_til_run(
    *, bruger_id: str, kilde_id: str, run_id: str, session_id: str = "",
) -> dict[str, Any]:
    """Bind posten til det run den startede — varigt, ikke kun i hukommelsen.

    `leveret_til_run_id` blev indtil 12/11-2026 KUN skrevet af
    `claim_high_for_run`, altså for poster der VISES til et run der allerede
    kører. For en vækning er posten selve årsagen til at runnet findes, og
    feltet var derfor tomt i alle 1.102 poster (målt 12/11-2026). Uden
    bindingen kan hverken udgiften (`costs.run_id`) eller samtalen findes
    tilbage fra posten — kun gættes ud fra tidsstempler, og et tidsvindue på
    120 s rammer også runs posten ikke startede.

    `session_id` skrives KUN når posten ikke har et. En vækning booket i en
    samtale bærer den allerede, og et run der blev startet senere må ikke
    flytte posten til en anden samtale.

    Skriver aldrig `status`: en binding er et spor, ikke en afgørelse.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    run_id = str(run_id or "").strip()
    session_id = str(session_id or "").strip()
    if not bruger_id or not kilde_id or not run_id:
        return {"status": "fejl", "error": "bruger_id, kilde_id og run_id kraeves"}
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        cur = conn.execute(
            "UPDATE inbox_items SET leveret_til_run_id = ?, leveret_at = ?, "
            "session_id = CASE WHEN session_id = '' THEN ? ELSE session_id END "
            "WHERE bruger_id = ? AND kilde_id = ?",
            (run_id, _nu(), session_id, bruger_id, kilde_id),
        )
        if cur.rowcount == 0:
            return {"status": "ukendt", "id": kilde_id}
    return {"status": "ok", "id": kilde_id, "run_id": run_id}


def vaeknings_forbrug_siden(*, bruger_id: str, siden_iso: str) -> dict[str, Any]:
    """Hvad vækningerne har kostet siden et tidspunkt — målt, ikke gættet.

    Summerer `costs.cost_usd` for de runs der blev startet AF en post, via
    `inbox_items.leveret_til_run_id`. Det er den eneste kobling der findes:
    `costs` har ingen session, og postens `created_at` er booking-tid, ikke
    kørselstid — derfor `leveret_at` når den findes.

    `usd_kendt=False` betyder at lageret ikke kunne læses. Kalderen skal
    behandle det som «intet målt», ALDRIG som «nul forbrug».
    """
    bruger_id = str(bruger_id or "").strip()
    siden = str(siden_iso or "").strip()
    if not bruger_id or not siden:
        return {"usd": 0.0, "runs": 0, "usd_kendt": False}
    try:
        with connect() as conn:
            _ensure_skema(conn)
            row = conn.execute(
                "SELECT COALESCE(SUM(c.cost_usd), 0.0) AS usd, "
                "       COUNT(DISTINCT c.run_id) AS runs "
                "FROM inbox_items i JOIN costs c "
                "  ON c.run_id = i.leveret_til_run_id "
                "WHERE i.bruger_id = ? AND i.leveret_til_run_id != '' "
                "  AND COALESCE(NULLIF(i.leveret_at, ''), i.created_at) >= ?",
                (bruger_id, siden),
            ).fetchone()
    except Exception as exc:  # noqa: BLE001 — se `usd_kendt` i docstringen
        logger.warning("db_inbox: kunne ikke laese vaeknings-forbrug: %s", exc)
        return {"usd": 0.0, "runs": 0, "usd_kendt": False, "error": str(exc)}
    return {
        "usd": float(row["usd"] or 0.0) if row is not None else 0.0,
        "runs": int(row["runs"] or 0) if row is not None else 0,
        "usd_kendt": True,
    }


def claim_high_for_run(
    *, bruger_id: str, session_id: str, run_id: str, maks: int = 8,
) -> list[dict[str, Any]]:
    """Atomically claim unseen high/critical items for one visible run.

    Claiming stamps both delivery and ``vist_at``: the model actually receives
    the rows in its next request, so this is a real view, not a projection.
    The item remains open until its owner or source resolves it.
    """
    bruger = str(bruger_id or "").strip()
    run = str(run_id or "").strip()
    session = str(session_id or "").strip()
    if not bruger or not run:
        return []
    with connect() as conn:
        _ensure_skema(conn)
        _klausul, _ejere = _alias.in_klausul(bruger)
        rows = conn.execute(
            f"SELECT * FROM inbox_items WHERE {_klausul} AND status = ? "
            "AND importance IN ('high','critical') AND vist_at = '' "
            "AND (session_id = '' OR session_id = ?) "
            "ORDER BY CASE importance WHEN 'critical' THEN 0 ELSE 1 END, id ASC "
            "LIMIT ?",
            (*_ejere, STATUS_AABEN, session, max(1, int(maks))),
        ).fetchall()
        claimed: list[dict[str, Any]] = []
        now = _nu()
        for row in rows:
            cur = conn.execute(
                "UPDATE inbox_items SET leveret_til_run_id = ?, leveret_at = ?, "
                "vist_at = ? WHERE id = ? AND status = ? AND vist_at = ''",
                (run, now, now, int(row["id"]), STATUS_AABEN),
            )
            if cur.rowcount:
                fresh = conn.execute(
                    "SELECT * FROM inbox_items WHERE id = ?", (int(row["id"]),)
                ).fetchone()
                if fresh is not None:
                    claimed.append(_post_fra_raekke(fresh))
    return claimed


def brugere_med_vaekkespor() -> list[str]:
    """Brugere der har mindst én åben post med et vækkespor.

    Sweepen i `inbox_state.afregn_doede_vaekninger` skal finde poster hvis run
    døde med processen, men `liste()` kræver et bruger-id — og en opstarts-
    reconciler kender ikke brugerne. Uden denne funktion ville sweepen enten
    skulle gætte en bruger eller springe alle andre over.

    Tom liste er et gyldigt svar: ingen har et vækkespor.
    """
    with connect() as conn:
        _ensure_skema(conn)
        rows = conn.execute(
            "SELECT DISTINCT bruger_id FROM inbox_items "
            "WHERE status = ? AND TRIM(COALESCE(sidste_vaekning_tur, '')) != ''",
            (STATUS_AABEN,),
        ).fetchall()
    return [str(r["bruger_id"]) for r in rows if str(r["bruger_id"] or "").strip()]


#: Kildetyper der bærer en behandlings- eller leveringsforpligtelse. Alder alene må ALDRIG afslutte dem — heller ikke efter
#: de er vist (spec `2026-12-22-indbakke-behandlingskontrakt.md` 3.4: «alder alene ophæver ingen leveringsforpligtelse»).
#: Fejeren herunder gjaldt før ALLE ikke-gatende poster; det var ufarligt kun så længe «vist» ikke blev stemplet (siden 21/12).
#: Typerne er afgjort efter hvad posten FORPLIGTER til, ikke efter navnet alene; en type der ikke er opført her bevarer den
#: tidligere adfærd, og en post kan i fremtiden mærkes pr. række.
FORPLIGTENDE_KILDETYPER: Final[frozenset[str]] = frozenset({
    "nexus", "nexus_owner_notice", "digest", "vaekning", "wakeup", "scheduled", "worktree_decision", "routine_event",
    "agent_result", "side_task", "task_continuation", "approval", "proposal", "ci_svar", "ci_alarm", "agent_smith",
})


def luk_forældede_informerende(
    *, timer: int | None = None, dage: int | None = None, maks: int = 500
) -> dict[str, Any]:
    """Udsæt informerende poster der har været VIST og er blevet forældede.

    «Informerende» = `kraever_handling = 0 AND bloker = 0`: en post der
    hverken kan nægte en mutation eller er flagget af et menneske.

    ⚠️ TO BETINGELSER, ikke én (21/10-2026). Den første udgave krævede kun
    alder og fejede derfor poster der aldrig havde været vist — seks
    runtime-inspektioner med rigtige fund forsvandt ulæste. Nu kræves BÅDE:

      1. `vist_at != ''` — posten har været i prompten, altså er den set
      2. `vist_at < graense` — den har været set for længe siden

    En post der aldrig er blevet vist bliver stående. Det er med vilje: hellere
    en hob der kan ses end en tavshed der ikke kan. Hoben løses ved at hæve
    `_PROMPT_LOFT` eller sænke produktionen — ikke ved at slette ulæst.

    `status = 'aaben'` i WHERE gør skrivningen idempotent: kørt to gange
    tæller den ikke samme post to gange.
    """
    timer_n = int(timer) if timer is not None else (
        int(dage) * 24 if dage is not None else _OPRYDNING_TIMER)
    graense = (datetime.now(UTC) - timedelta(hours=timer_n)).isoformat()
    forpligtende = ",".join("?" for _ in FORPLIGTENDE_KILDETYPER)
    with connect() as conn:
        _ensure_skema(conn)
        cur = conn.execute(
            "UPDATE inbox_items SET status = ?, kraever_handling = 0, "
            "afgjort_at = ?, afgjort_grund = ? "
            "WHERE status = ? AND kraever_handling = 0 AND bloker = 0 "
            f"AND kildetype NOT IN ({forpligtende}) "
            "AND vist_at != '' AND vist_at < ? "
            "AND id IN (SELECT id FROM inbox_items WHERE status = ? "
            "           AND kraever_handling = 0 AND bloker = 0 "
            f"           AND kildetype NOT IN ({forpligtende}) "
            "           AND vist_at != '' AND vist_at < ? LIMIT ?)",
            (STATUS_DROP, _nu(),
             f"informerende post — vist og udsat efter {timer_n} timer",
             STATUS_AABEN, *sorted(FORPLIGTENDE_KILDETYPER), graense, STATUS_AABEN,
             *sorted(FORPLIGTENDE_KILDETYPER), graense, max(int(maks), 1)))
        n = cur.rowcount
    if n:
        logger.info("db_inbox: udsatte %d vist informerende post(er)", n)
    return {"status": "ok", "opryddet": int(n or 0)}


# ── Opgave 9: kildens terminale tilstand ────────────────────────────────────
#
# BESLUTNINGEN (trin 1): mulighed **(b)** — en indholdsregel nedgraderer posten
# når kilden er terminal. Ikke (a), fordi kilderne er mange og nogle af dem
# (supervisor-jobs, scout-agenter) ikke har noget sted at skrive til. Ikke (c),
# fordi det ER den blokerede ligevægt: intet lukker et job der er exit 0 af sig
# selv, og så står posten og gater indtil nogen rører den i hånden.
#
# **Nedgradering, ikke sletning.** Posten bliver `afsluttet_af_kilde` og kan
# stadig ses og findes. Beviset slettes ikke.


def meld_kilde_faerdig(
    *, bruger_id: str, kilde_id: str, exit_kode: int | None,
) -> dict[str, Any]:
    """Kilden melder sig færdig. Nedgradér posten — hvis den gik GODT.

    Kanterne, hver for sig, fordi en nedgradering der rammer forkert er værre
    end ingen:

    * `exit_kode != 0` ⇒ posten lukkes **IKKE**. En fejlet opgave er netop en
      der kræver handling, og det er hele grunden til at panelet findes.
    * `exit_kode is None` ⇒ kilden er forsvundet, ikke færdig. Posten står
      åben; visningen giver den `status_ukendt`, som er sin egen klasse.
    * meldt to gange ⇒ idempotent, og tælleren i Opgave 7 må ikke tælle
      dobbelt. `status = 'aaben'` i WHERE sørger for begge.
    * allerede `done` af mig ⇒ kildens melding genåbner den ikke.
    * mens den gater ⇒ `kraever_handling = 0` i SAMME `UPDATE`, så nægtelsen
      forsvinder i samme greb. Ellers blokerer en død post.
    """
    bruger_id = str(bruger_id or "").strip()
    kilde_id = str(kilde_id or "").strip()
    if not bruger_id or not kilde_id:
        return {"status": "fejl", "error": "bruger_id og kilde_id kraeves"}
    if exit_kode is None:
        return {"status": "ikke_afgjort", "id": kilde_id, "grund": "kilden er forsvundet"}
    if int(exit_kode) != 0:
        return {"status": "ikke_afgjort", "id": kilde_id,
                "grund": f"exit {int(exit_kode)} — en fejlet opgave kraever handling"}
    with connect() as conn:
        _ensure_skema(conn)
        bruger_id = _alias.gemt_ejer(conn, bruger_id, kilde_id)   # alias-bevidst nøgle (flag; se db_inbox_alias)
        cur = conn.execute(
            "UPDATE inbox_items SET status = ?, kraever_handling = 0, "
            "afgjort_at = ?, afgjort_grund = ? "
            "WHERE bruger_id = ? AND kilde_id = ? AND status = ?",
            (STATUS_AFSLUTTET_AF_KILDE, _nu(), "kilden meldte exit 0",
             bruger_id, kilde_id, STATUS_AABEN))
        if cur.rowcount == 0:
            r = conn.execute(
                "SELECT status FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
                (bruger_id, kilde_id)).fetchone()
            if r is None:
                return {"status": "ukendt", "id": kilde_id}
            return {"status": "allerede", "id": kilde_id, "havde": str(r["status"])}
    return {"status": "ok", "id": kilde_id, "ny_status": STATUS_AFSLUTTET_AF_KILDE}


# ── Opgave 11: retention ────────────────────────────────────────────────────
#
# BESLUTNINGEN (trin 1): retention er en **LÆSE-REGEL**, ikke en sletning.
#
# En lukket post ældre end vinduet forsvinder fra den aktive visning, men kan
# stadig FINDES — «væk fra forsiden» er ikke «slettet». Sletning af et bevis
# kræver sin egen begrundelse, og den har vi ikke: `inbox_items` vokser med en
# række per kilde per bruger, altså i størrelsesordenen hundreder, ikke de 1.896
# kandidater der druknede den anden flade.
#
# Tredive dage: længe nok til at man kan se tilbage på en uge der gik skævt,
# kort nok til at den aktive visning ikke bærer en måneds historie.

_RETENTION_DAGE: Final[int] = 30


def liste_aktiv(*, bruger_id: str, maks: int = 500) -> list[dict[str, Any]]:
    """Den AKTIVE visning: åbne poster plus nyligt lukkede.

    Kanterne:

    * en post der stadig **gater** ⇒ altid med, uanset alder. Den er åben, og
      åbne poster har ingen aldersgrænse her.
    * en post **uden** lukke-tidspunkt ⇒ bevares. Mangler tidsstemplet, må den
      ikke falde ud af vinduet ved et uheld.
    * vinduets grænse ⇒ `afgjort_at == graense` er **inde**. Én side valgt.
    * `strftime`, ikke `datetime('now', …)`: tidsstemplerne er ISO med `T`, og
      `T` sorterer efter mellemrum, så den anden form slipper hele dagen
      igennem. Fjerde gang den fælde rammes i dette hus.
    """
    bruger_id = str(bruger_id or "").strip()
    if not bruger_id:
        return []
    with connect() as conn:
        _ensure_skema(conn)
        _klausul, _ejere = _alias.in_klausul(bruger_id)
        rows = conn.execute(
            f"SELECT * FROM inbox_items WHERE {_klausul} AND ("
            f"  status = ?"
            f"  OR afgjort_at = ''"
            f"  OR afgjort_at >= strftime('%Y-%m-%dT%H:%M:%S','now','-{_RETENTION_DAGE} days')"
            f")"
            # ÅBNE FØRST (25/10-2026). Uden dette led tog `ORDER BY id ASC`
            # de ÆLDSTE 500 — og med 600 rækker i tabellen faldt de NYESTE
            # åbne poster ud, mens gamle `done`/`drop` fyldte vinduet. Målt:
            # 5 åbne `genstart`-poster var usynlige for visningen, fordi 343
            # `done` + 157 `drop` kom før dem i id-rækkefølgen.
            #
            # Det er samme form som resten af dette spor: en læser der ikke
            # kan se det skriveren skrev. En åben post må aldrig forsvinde
            # fordi noget gammelt og AFGJORT kom først.
            f" ORDER BY (status = ?) DESC, id ASC LIMIT ?",
            (*_ejere, STATUS_AABEN, STATUS_AABEN, max(int(maks), 1))).fetchall()
    return [_post_fra_raekke(r) for r in rows]
