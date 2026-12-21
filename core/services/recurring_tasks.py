"""Recurring tasks service — lets Jarvis schedule repeating reminders/actions.

A background poller (60s interval) checks for due recurring tasks, fires them
via session notification + initiative queue (same delivery as scheduled_tasks),
then advances next_fire_at by the task's interval_minutes.
"""
from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from core.runtime import db as runtime_db
from core.services.session_binding import bind_session

logger = logging.getLogger(__name__)

_POLL_INTERVAL_SECONDS = 60
_poller_thread: threading.Thread | None = None
_poller_stop = threading.Event()

#: Hvor lang en `focus` maa vaere. Den er ikke en titel — den bliver
#: BRUGERBESKEDEN til det autonome run (`start_autonomous_run(message=focus)`),
#: altsaa selve instruktionen. Graensen stod paa 300 fra 23/4-2026 og klippede
#: STILLE: maalt 15/10-2026 var natrutinens instruktion praecis 300 tegn og
#: sluttede midt i "4. **recall" — source-linjen laa efter graensen og blev
#: aldrig laest, saa visual/audio landede som 'ukendt' i Sansernes Arkiv.
_FOCUS_MAX = 4000


# ── DB helpers (self-contained, no db.py modification needed) ────────────────

def _ensure_table() -> None:
    with runtime_db.connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS recurring_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL UNIQUE,
                focus TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'jarvis-tool',
                status TEXT NOT NULL DEFAULT 'active',
                interval_minutes INTEGER NOT NULL,
                next_fire_at TEXT NOT NULL,
                last_fired_at TEXT NOT NULL DEFAULT '',
                fire_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                user_id TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_recurring_tasks_status_next
            ON recurring_tasks(status, next_fire_at)
            """
        )
        # Notif-routing spec §3.5: leverings-kanal pr. task (auto|mobile|desktop|
        # push|discord|telegram). Idempotent ALTER — CREATE IF NOT EXISTS rører
        # ikke eksisterende tabeller.
        cols = {r[1] for r in conn.execute("PRAGMA table_info(recurring_tasks)").fetchall()}
        if "channel" not in cols:
            conn.execute("ALTER TABLE recurring_tasks ADD COLUMN channel TEXT NOT NULL DEFAULT 'auto'")
        # Ugedage (Bjoern 28/9-2026: «begraens medicin-paamindelserne til
        # hverdage»). '' = alle dage, praecis som foer — ALLE eksisterende
        # raekker er derfor uaendrede, og kun de opgaver der eksplicit saettes
        # rammes. Idempotent ALTER, samme moenster som channel ovenfor.
        if "weekdays" not in cols:
            conn.execute("ALTER TABLE recurring_tasks ADD COLUMN weekdays TEXT NOT NULL DEFAULT ''")
        # SESSION-BINDING (14/10-2026). Bjørn: «tingene skal vække den aktive
        # session de er bestilt i». Uden kolonnen kunne `_fire_due` ikke vide
        # hvor opgaven hørte til, og hvert run landede i `auto-recurring` —
        # 367 svar i en session ingen læser. '' = ukendt (rækker fra før
        # kolonnen fandtes); de falder tilbage til den gamle adfærd.
        if "session_id" not in cols:
            conn.execute("ALTER TABLE recurring_tasks ADD COLUMN session_id TEXT NOT NULL DEFAULT ''")
        # INDBOKS-FLAG (15/10-2026). Bjoern: «er der andre autonome sessioner
        # der burde lande i inbak?» — maalt: en recurring-opgave skriver sit
        # resultat i en `auto-recurring`-silo som ingen laeser. Flaget hoerer
        # paa OPGAVEN, ikke i en tekst-match i gaten: den der opretter opgaven
        # ved om svaret skyldes nogen, og reglen overlever at fokus-teksten
        # aendres. 0 = uaendret adfaerd for alle raekker fra foer kolonnen.
        if "inbox_on_complete" not in cols:
            conn.execute(
                "ALTER TABLE recurring_tasks ADD COLUMN inbox_on_complete INTEGER NOT NULL DEFAULT 0"
            )
        # EJERBEVIS (19/10-2026). `routine_migration._classify` kraever et
        # STRUKTURERET ejerbevis for at flytte en opgave til Routine-motoren —
        # `user_id` alene taelles ikke, fordi den ogsaa kan vaere den der
        # BESTILTE opgaven paa vegne af en anden. recurring_tasks havde ingen
        # saadan kolonne, saa alle 13 levende opgaver faldt i karantaene med
        # `missing_structured_owner` (maalt 19/10-2026).
        #
        # '' = intet bevis. Det er med vilje default: en raekke uden bevis
        # forbliver i legacy-vejen og kan ikke flyttes ved et uheld. Kun de
        # opgaver hvor ejeren er efterproevet saettes eksplicit.
        if "verified_owner_user_id" not in cols:
            conn.execute(
                "ALTER TABLE recurring_tasks ADD COLUMN verified_owner_user_id TEXT NOT NULL DEFAULT ''"
            )
        # UDFOERSELSVALG (19/10-2026). Bjørn: «når en rutine oprettes skal man
        # vælge om den skal udføre i baggrunden og rapportere til inbox eller om
        # rutines udføres af dig hvor brugeren sidst var aktiv».
        #
        # Kolonnen er VALGET — ikke en afledning af `session_id`. Forskellen er
        # ikke akademisk: en medicin-påmindelse hører til hvor Bjørn ER, og en
        # låst session ville pege på den samtale der var aktiv den dag opgaven
        # blev skrevet. `session` + tom `session_id` betyder derfor «brugerens
        # aktive samtale, slået op når den fyrer».
        #
        # 'background' er default: alle rækker fra før kolonnen beholder deres
        # adfærd, og en opgave uden valg maa ikke begynde at vække nogen.
        if "execution_mode" not in cols:
            conn.execute(
                "ALTER TABLE recurring_tasks ADD COLUMN execution_mode TEXT NOT NULL DEFAULT 'background'"
            )
        # KLOKKESLAET PR. UGEDAG (1/11-2026). Bjørn: «slå morgen medicin sammen
        # med min morgen brief ... 06:15 i hverdage og 07:30 i weekender».
        #
        # Skemaet kunne kun ÉT klokkeslaet: `interval_minutes` bevarer tiden paa
        # dagen, og `weekdays` filtrerer kun hvilke dage der maa fyre. Uden
        # denne kolonne var den eneste vej to opgaver med duplikeret fokus-tekst
        # — og to kopier driver fra hinanden, saa den ene dag mangler medicinen.
        #
        # JSON: {"1": "06:15", ..., "6": "07:30", "7": "07:30"} med ISO-ugedage
        # (mandag = 1). Klokkeslaettet er DANSK tid, ikke UTC: gemte man UTC,
        # ville 06:15 blive 05:15 ved sommertidsskiftet. Konverteringen sker i
        # `_klokkeslaet_paa_dag`, som regner i DK_ZONE.
        #
        # '' = ingen tidsplan — ALLE raekker fra foer kolonnen fandtes bevarer
        # deres adfaerd praecis som `weekdays` og `channel` gjorde det.
        if "weekday_times" not in cols:
            conn.execute(
                "ALTER TABLE recurring_tasks ADD COLUMN weekday_times TEXT NOT NULL DEFAULT ''"
            )
        conn.commit()


def set_execution_mode(task_id: str, mode: str) -> bool:
    """Sæt hvor opgaven udføres: ``background`` eller ``session``.

    ``background`` — isoleret run, resultatet lægges i indbakken og venter.
    ``session``    — udføres hvor brugeren sidst var aktiv, og må vække der.

    En ukendt værdi afvises frem for at blive en stille ``background``: et
    valg nogen traf skal ikke forsvinde i en tastefejl.
    """
    vaerdi = str(mode or "").strip().lower()
    if vaerdi not in {"background", "session"}:
        raise ValueError("execution_mode skal vaere 'background' eller 'session'")
    _ensure_table()
    with runtime_db.connect() as conn:
        cur = conn.execute(
            "UPDATE recurring_tasks SET execution_mode = ?, updated_at = ? "
            "WHERE task_id = ?",
            (vaerdi, datetime.now(UTC).isoformat(), str(task_id)),
        )
        conn.commit()
        return cur.rowcount > 0


def set_verified_owner(task_id: str, user_id: str) -> bool:
    """Saet det efterproevede ejerbevis paa en recurring task.

    Vaerdien skal vaere en KANONISK ``user_id`` (den der staar i ``users``),
    ikke et eksternt id som Discord-id'et: ``_classify`` resolver ganske vist
    eksterne id'er, men et bevis der allerede er kanonisk kan ikke fejlsluttes
    til en anden bruger. Returnerer True hvis raekken blev opdateret.
    """
    token = (user_id or "").strip()
    if not token:
        raise ValueError("verified_owner_user_id maa ikke vaere tom")
    _ensure_table()
    with runtime_db.connect() as conn:
        cur = conn.execute(
            "UPDATE recurring_tasks SET verified_owner_user_id = ?, updated_at = ? "
            "WHERE task_id = ?",
            (token, datetime.now(UTC).isoformat(), str(task_id)),
        )
        conn.commit()
        return cur.rowcount > 0


def set_channel(task_id: str, channel: str) -> bool:
    """Sæt leverings-kanal på en recurring task. Returnerer True hvis opdateret."""
    from core.services.notification_router import VALID_CHANNELS
    ch = (channel or "").strip().lower()
    if ch not in VALID_CHANNELS:
        raise ValueError(f"ugyldig kanal '{ch}' (skal være {sorted(VALID_CHANNELS)})")
    _ensure_table()
    with runtime_db.connect() as conn:
        cur = conn.execute(
            "UPDATE recurring_tasks SET channel = ?, updated_at = ? WHERE task_id = ?",
            (ch, datetime.now(UTC).isoformat(), str(task_id)),
        )
        conn.commit()
        return cur.rowcount > 0


def set_weekdays(task_id: str, weekdays: str) -> bool:
    """Sæt hvilke ugedage en task må fyre på. ``''`` = alle dage (uændret).

    Rammer kun affyringer FREMAD: den planlagte tid står hvor den står, og næste
    gang ``_advance`` regner, springer den udenom de dage der ikke er valgt.
    Derfor røres ``next_fire_at`` ikke her — at flytte den ville rykke
    klokkeslættet, og det er ikke det man beder om.

    Kaster på ukendt ugedag (se ``parse_weekdays``) i stedet for at falde
    tilbage til «alle dage».
    """
    _ensure_table()
    ud = parse_weekdays(weekdays)
    with runtime_db.connect() as conn:
        cur = conn.execute(
            "UPDATE recurring_tasks SET weekdays = ?, updated_at = ? WHERE task_id = ?",
            (ud, datetime.now(UTC).isoformat(), str(task_id)),
        )
        conn.commit()
        return cur.rowcount > 0


def parse_weekday_times(raw: object) -> str:
    """Normalisér en tidsplan til JSON med ISO-ugedage som nøgler.

    Tager imod det man naturligt skriver::

        {"hverdage": "06:15", "weekend": "07:30"}
        {"man-fre": "06:15", "6,7": "07:30"}
        {"1": "06:15"}                      # kun mandag

    Returnerer ``'{"1": "06:15", "2": "06:15", ..., "6": "07:30"}'`` — altså
    ÉN nøgle pr. ugedag, så opslaget i ``_klokkeslaet_paa_dag`` er et rent
    ``dict.get(ugedag)``. ``{}`` eller ``None`` giver ``''`` = ingen tidsplan.

    KASTER på et ugyldigt klokkeslæt. En tastefejl må ikke tavst blive til
    «ingen tid»: så fyrer opgaven på det gamle klokkeslæt, og fejlen er
    usynlig indtil nogen mangler en påmindelse.
    """
    if raw in (None, "", {}):
        return ""
    if isinstance(raw, str):
        import json

        try:
            raw = json.loads(raw)
        except ValueError as exc:
            raise ValueError(f"ugyldig tidsplan {raw!r} — forventede JSON") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"ugyldig tidsplan {raw!r} — forventede et objekt")

    ud: dict[str, str] = {}
    for noegle, klok in raw.items():
        dage = _ugedage(parse_weekdays(noegle))
        if not dage:
            # '' / 'alle' er et gyldigt svar i parse_weekdays, men som NØGLE i
            # en tidsplan er det tvetydigt: «alle dage kl. 06:15» hører i
            # `next_fire_at`, ikke her. Vi afviser frem for at gætte.
            raise ValueError(
                f"ugyldig tidsplan-nøgle {noegle!r} — brug fx 'man-fre' eller 'weekend'"
            )
        tekst = str(klok or "").strip()
        try:
            t, m = tekst.split(":")
            time_t, min_t = int(t), int(m)
        except (ValueError, AttributeError) as exc:
            raise ValueError(f"ugyldigt klokkeslæt {klok!r} — forventede 'HH:MM'") from exc
        if not (0 <= time_t <= 23 and 0 <= min_t <= 59):
            raise ValueError(f"ugyldigt klokkeslæt {klok!r} — uden for 00:00-23:59")
        for d in dage:
            ud[str(d)] = f"{time_t:02d}:{min_t:02d}"
    if not ud:
        return ""
    import json

    return json.dumps({k: ud[k] for k in sorted(ud, key=int)}, ensure_ascii=False)


def _weekday_tider(raw: object) -> dict[int, tuple[int, int]]:
    """Læs den gemte JSON til ``{ugedag: (time, minut)}``. Skrald → tom.

    Fail-soft med vilje: en række fra før kolonnen fandtes er ``''``, og en
    håndredigeret værdi må ikke kunne vælte hele polleren. En TOM plan betyder
    «ét klokkeslæt for alle dage», altså den gamle adfærd.
    """
    s = str(raw or "").strip()
    if not s:
        return {}
    import json

    try:
        data = json.loads(s)
    except ValueError:  # skrald i den gemte kolonne — se docstring
        return {}
    if not isinstance(data, dict):
        return {}
    ud: dict[int, tuple[int, int]] = {}
    for noegle, klok in data.items():
        try:
            dag = int(noegle)
            t, m = str(klok).split(":")
            time_t, min_t = int(t), int(m)
        except (ValueError, TypeError):  # én dårlig nøgle i den gemte plan springes over, så resten af ugen stadig kan læses — alternativet er at kaste og gøre HELE planen ubrugelig på grund af ét skævt felt
            continue
        if 1 <= dag <= 7 and 0 <= time_t <= 23 and 0 <= min_t <= 59:
            ud[dag] = (time_t, min_t)
    return ud


def set_weekday_times(task_id: str, spec: object) -> bool:
    """Sæt forskellige klokkeslæt på forskellige ugedage.

    Bjørn 1/11-2026: «slå morgen medicin sammen med min morgen brief ... 06:15
    i hverdage og 07:30 i weekender». Uden denne kolonne krævede det to opgaver
    med duplikeret tekst — og to kopier driver fra hinanden.

    ``spec`` tages imod som ``{"hverdage": "06:15", "weekend": "07:30"}`` (se
    ``parse_weekday_times``). ``{}`` nulstiller til ét klokkeslæt for alle dage.

    Klokkeslættet er DANSK tid. ``next_fire_at`` regnes IKKE her — den rykkes
    ved næste affyring, så en kørende opgave ikke springer over. Sætter man
    tiden for en opgave der allerede har en forfalden tid, retter næste
    ``_advance`` den ind efter planen.

    Returnerer ``True`` hvis rækken findes. Kaster på en ugyldig plan.
    """
    _ensure_table()
    gemt = parse_weekday_times(spec)
    with runtime_db.connect() as conn:
        cur = conn.execute(
            "UPDATE recurring_tasks SET weekday_times = ?, updated_at = ? WHERE task_id = ?",
            (gemt, datetime.now(UTC).isoformat(), str(task_id)),
        )
        conn.commit()
        return cur.rowcount > 0


def set_inbox_on_complete(task_id: str, flag: bool) -> bool:
    """Sæt om opgavens resultat skal lægges i indbakken når den fyrer.

    ``True`` = runnets svar efterlader en DURABEL post i ``inbox_items``, så
    arbejdet kan læses efter det er kørt — ikke kun i en ``auto-recurring``-silo
    ingen åbner. Posten har kildetypen ``recurring``, der står i
    ``IKKE_GATENDE_KILDETYPER``: den er SYNLIG men kan aldrig nægte en mutation.

    Rammer kun affyringer FREMAD — et run der kører nu er upåvirket.
    """
    _ensure_table()
    with runtime_db.connect() as conn:
        cur = conn.execute(
            "UPDATE recurring_tasks SET inbox_on_complete = ?, updated_at = ? WHERE task_id = ?",
            (1 if flag else 0, datetime.now(UTC).isoformat(), str(task_id)),
        )
        conn.commit()
        return cur.rowcount > 0


def skal_i_indbakken(task_id: str) -> bool:
    """Skal DETTE runs resultat i indbakken? Slås op på opgaven, ikke på teksten.

    Kaldes fra ``run_closure_gate`` når et run med ``origin=recurring``
    afsluttes: runnet bærer kun ``task_id``, og flaget er sandheden i DB. Det gør
    reglen levende — sætter man flaget, ændrer adfærden sig uden genstart — og
    den overlever at fokus-teksten skrives om.

    Fail-soft: en ukendt eller slettet opgave svarer ``False`` (ingen post), så
    et manglende opslag aldrig kan blokere eller støje.
    """
    if not str(task_id or "").strip():
        return False
    try:
        with runtime_db.connect() as conn:
            row = conn.execute(
                "SELECT inbox_on_complete FROM recurring_tasks WHERE task_id = ?",
                (str(task_id),),
            ).fetchone()
        if bool(row and int(row[0] or 0)):
            return True
        # EN SESSION-RUTINE SKAL EFTERLADE EN POST (19/10-2026). Uden en post
        # findes der intet at vække PÅ: `inbox_idle_waker` løfter poster, ikke
        # runs. Målt i drift: alle tre medicin-opgaver stod med
        # `inbox_on_complete=0`, så runnets svar endte i `auto-recurring`-
        # siloen — præcis den silo Bjørn sagde at brugeren ikke har adgang til.
        #
        # Valget om at udføre i brugerens samtale ER et løfte om at svaret
        # kommer tilbage til ham; uden posten er løftet tomt. Kaldes EFTER
        # connect-blokken, så det ikke bliver et nested connect.
        return er_session_rutine(task_id)
    except Exception:  # noqa: BLE001 — self-safe: et opslag må ikke vælte gaten
        logger.debug("recurring_tasks: kunne ikke laese inbox-flag for %s", task_id, exc_info=True)
        return False


def rutine_session_id(task_id: str) -> str:
    """Hvilken SAMTALE hører opgaven til? Tom streng = ingen.

    Bruges når en recurring-post skrives i indbakken: runnets EGEN session er
    `auto-recurring-<dato>`-siloen, og det er netop den silo Bjørn bad os fjerne
    («de risikerer ikke at få deres indhold»). Posten skal bære den samtale
    opgaven blev bestilt i, ikke den autonome kørsel den tilfældigvis landede i.

    Rækkefølgen spejler `er_session_rutine`: den eksplicitte klassifikation
    først, derefter opgavens egen `session_id`. Fail-soft → tom streng.
    """
    task_id = str(task_id or "").strip()
    if not task_id:
        return ""
    try:
        # Link-tabellen er valgfri i friske/ældre databaser. Et manglende
        # migrationslag må ikke skygge for session_id på selve opgaven.
        try:
            with runtime_db.connect() as conn:
                link = conn.execute(
                    "SELECT routine_id FROM routine_legacy_links "
                    "WHERE source_kind = 'recurring' AND source_id = ?",
                    (task_id,),
                ).fetchone()
            if link:
                from core.runtime import db_routines

                rutine = db_routines.get_routine(str(link[0]))
                if rutine:
                    klass = dict(
                        dict(rutine.get("delivery_policy") or {}).get("classification") or {}
                    )
                    if str(klass.get("execution_mode") or "").strip().lower() == "session":
                        valg = str(klass.get("session_id") or "").strip()
                        if valg:
                            return valg
        except Exception:  # noqa: BLE001 — fallbacken nedenfor er autoritativ
            logger.debug("recurring_tasks: rutine-link kunne ikke laeses for %s",
                         task_id, exc_info=True)
        with runtime_db.connect() as conn:
            row = conn.execute(
                "SELECT session_id, execution_mode FROM recurring_tasks WHERE task_id = ?",
                (task_id,),
            ).fetchone()
        if not row:
            return ""
        # `session` uden en låst samtale betyder «slå den aktive op nu» — ikke
        # «ingen adresse». En tom streng her lader `_maal_session` falde til
        # ejerens app-samtale, som er præcis hvor Bjørn er.
        return str(row[0] or "").strip()
    except Exception:  # noqa: BLE001 — self-safe: et opslag må ikke vælte gaten
        logger.debug("recurring_tasks: kunne ikke laese session for %s",
                     task_id, exc_info=True)
        return ""


def fire_session_id(task_id: str) -> str:
    """Hvor skal runnet faktisk LAND? Tom streng = baggrunds-siloen.

    Forskellen fra ``rutine_session_id`` er ikke kosmetisk, og den blev målt
    19/10-2026 som et gab mellem to svar der så ens ud:

    - ``rutine_session_id`` svarer «hvilken samtale hører opgaven til». Den
      læser kun hvad der står på opgaven.
    - ``fire_session_id`` svarer «hvor skal kørslen lande». For en
      session-rutine uden en LÅST samtale er svaret brugerens aktive
      app-samtale, slået op i fyringsøjeblikket.

    Gabet: `_fire_due` sendte ``task["session_id"]`` direkte. Medicin-
    opgaverne er sat til ``session`` med en TOM ``session_id`` — det betyder
    «slå den aktive op nu», men den rå værdi blev læst som «ingen adresse».
    Runnet landede derfor i ``auto-recurring``-siloen, hvor
    ``is_system_session`` er sand og tilstedeværelse er falsk: rutinen vågnede
    UDEN de værktøjer opgaven kræver. Målt, ikke gættet.

    Fail-soft til ``""``: en manglende adresse sender kørslen til
    baggrunds-siloen, hvor den har MINDRE magt. Det er den rigtige retning at
    fejle i — en session-rutine der ikke kan finde sin samtale skal ikke gætte
    på en.
    """
    task_id = str(task_id or "").strip()
    if not task_id:
        return ""
    try:
        if not er_session_rutine(task_id):
            # Baggrunds-opgaven hører hjemme i siloen. Det er ikke en fejl.
            return ""
    except Exception:  # noqa: BLE001 — fail-closed: uden bevis ingen adresse
        logger.debug("recurring_tasks: kunne ikke afgoere rutinetype for %s",
                     task_id, exc_info=True)
        return ""
    laast = rutine_session_id(task_id)
    if laast:
        return laast
    # Ingen låst samtale: spørg hvor han er NU. Ikke hvor han var da opgaven
    # blev oprettet — en medicin-påmindelse skal ramme den samtale han sidder
    # i kl. 07, ikke den han brugte i går.
    try:
        from core.identity.owner_resolver import resolve_owner_app_session

        return str(resolve_owner_app_session() or "").strip()
    except Exception:  # noqa: BLE001 — self-safe: hellere siloen end et gæt
        logger.debug("recurring_tasks: kunne ikke finde aktiv app-samtale",
                     exc_info=True)
        return ""


def er_session_rutine(task_id: str) -> bool:
    """Skal DENNE opgave udføres hvor brugeren er — eller i baggrunden?

    Bjørn 19/10-2026: «når en rutine oprettes skal man vælge om den skal udføre
    i baggrunden og rapportere til inbox eller om rutines udføres af dig hvor
    brugeren sidst var aktiv».

    Forskellen er ikke kosmetisk. En BAGGRUNDS-opgave rapporterer til
    indbakken og venter til nogen kigger — den må ikke starte et run. En
    SESSION-opgave hører til en samtale og må vække der. Uden denne skelnen
    ville alle 13 levende opgaver begynde at vække runs, inkl. den 4×daglige
    runtime-inspektion, som ingen har bedt om at se midt i en samtale.

    Rækkefølgen er bevidst:

    1. Kolonnen ``execution_mode`` på opgaven — det EKSPLICITTE valg, og den
       nuværende sandhed. En opgave sat til ``session`` må vække, også selv om
       dens ``session_id`` er tom: adressen slås op når den fyrer.
    2. Den migrerede rutines klassifikation, hvis et link findes. Kun relevant
       når kolonnen siger ``background`` — en migreret opgave kan bære valget i
       ``delivery_policy`` uden at kolonnen er opdateret.
    3. ``session_id`` på opgaven — den ældre, men målte, indikation: en opgave
       der blev bestilt inde i en samtale hører til den samtale. Det er den
       samme afledning ``routine_migration._definition`` bruger.

    (19/10-2026: rækkefølgen var omvendt — linket blev slået op først, og en
    manglende tabel eller et manglende link skyggede for kolonne-valget. Målt
    med en frisk DB hvor ``routine_legacy_links`` ikke findes: opgaven svarede
    ``False`` selv om den var sat til ``session``.)

    Fail-closed: kan intet læses, svarer vi ``False`` (baggrund). En opgave der
    ikke kan bevises at høre til en samtale må ikke vække nogen — den venter i
    indbakken, hvor den stadig er synlig.
    """
    task_id = str(task_id or "").strip()
    if not task_id:
        return False
    try:
        with runtime_db.connect() as conn:
            row = conn.execute(
                "SELECT session_id, execution_mode FROM recurring_tasks WHERE task_id = ?",
                (task_id,),
            ).fetchone()
        if not row:
            return False
        # 1) Det EKSPLICITTE valg på opgaven vejer tungest.
        if str(row[1] or "").strip().lower() == "session":
            return True
        # 2) Migreret rutines klassifikation — i sit EGET værn, så en manglende
        #    tabel eller et manglende link ikke kan skygge for valget ovenfor.
        try:
            with runtime_db.connect() as conn:
                link = conn.execute(
                    "SELECT routine_id FROM routine_legacy_links "
                    "WHERE source_kind = 'recurring' AND source_id = ?",
                    (task_id,),
                ).fetchone()
            if link:
                from core.runtime import db_routines

                rutine = db_routines.get_routine(str(link[0]))
                if rutine:
                    klass = dict(
                        dict(rutine.get("delivery_policy") or {}).get("classification") or {}
                    )
                    valg = str(klass.get("execution_mode") or "").strip().lower()
                    if valg:
                        return valg == "session"
        except Exception:  # noqa: BLE001 — kun klasse 2; valget ovenfor står
            logger.debug("recurring_tasks: rutine-link kunne ikke laeses for %s",
                         task_id, exc_info=True)
        # 3) Den ældre indikation: en opgave bestilt inde i en samtale.
        return bool(str(row[0] or "").strip())
    except Exception:  # noqa: BLE001 — self-safe: et opslag må ikke vælte vækkeren
        logger.debug("recurring_tasks: kunne ikke afgoere session-mode for %s",
                     task_id, exc_info=True)
        return False


def _row_to_dict(row) -> dict:
    keys = row.keys() if hasattr(row, "keys") else []
    return {
        "task_id": row["task_id"],
        "focus": row["focus"],
        "source": row["source"],
        "status": row["status"],
        "interval_minutes": row["interval_minutes"],
        "next_fire_at": row["next_fire_at"],
        "last_fired_at": row["last_fired_at"],
        "fire_count": row["fire_count"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "user_id": (row["user_id"] if "user_id" in keys else None),
        # '' = alle dage — ogsaa for raekker skrevet foer kolonnen fandtes.
        "weekdays": (row["weekdays"] if "weekdays" in keys else ""),
        # '' = ingen binding (raekker fra foer 14/10-2026). Kalderen falder
        # tilbage til den gamle adfaerd for dem.
        "session_id": (row["session_id"] if "session_id" in keys else ""),
        # 0 = ingen indbakke-post (raekker fra foer 15/10-2026).
        "inbox_on_complete": (int(row["inbox_on_complete"]) if "inbox_on_complete" in keys else 0),
        # '' = ét klokkeslaet for alle dage (raekker fra foer 1/11-2026).
        "weekday_times": (row["weekday_times"] if "weekday_times" in keys else ""),
    }


def _scope() -> str:
    """Bruger-id til streng per-bruger-scope (#154). "" = ingen scope (fallback)."""
    from core.services.user_scope import scope_uid
    return scope_uid()


def _create(*, task_id: str, focus: str, source: str, interval_minutes: int,
            next_fire_at: str, now: str, weekdays: str = "",
            session_id: str = "", inbox_on_complete: int = 0) -> None:
    with runtime_db.connect() as conn:
        conn.execute(
            """
            INSERT INTO recurring_tasks
              (task_id, focus, source, status, interval_minutes, next_fire_at, created_at, updated_at, user_id, weekdays, session_id, inbox_on_complete)
            VALUES (?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (task_id, focus, source, interval_minutes, next_fire_at, now, now,
             _scope() or None, weekdays, session_id, int(inbox_on_complete)),
        )
        conn.commit()


def _get_due(now_iso: str) -> list[dict]:
    with runtime_db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM recurring_tasks WHERE status = 'active' AND next_fire_at <= ? ORDER BY next_fire_at ASC LIMIT 20",
            (now_iso,),
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


# ── Ugedage ──────────────────────────────────────────────────────────────────

# ISO-numre: mandag = 1 … soendag = 7. Baade tal og tre-bogstavs navne, dansk
# og engelsk, fordi det er saadan man skriver det naar man ikke taenker over det.
_UGEDAG_TAL = {
    "1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
    "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6, "sun": 7,
    "man": 1, "tir": 2, "ons": 3, "tor": 4, "fre": 5, "lor": 6, "son": 7,
}
_ALLE_DAGE = {"", "all", "alle", "every", "hver", "dagligt", "daily", "altid"}
_HVERDAGE = {"weekdays", "weekday", "hverdage", "hverdag", "ugedage",
             "man-fre", "mon-fri", "mandag-fredag"}
_WEEKEND = {"weekend", "weekenden", "weekends", "sat-sun", "lor-son"}


def parse_weekdays(raw: object) -> str:
    """Normalisér ugedage til ``'1,2,3,4,5'`` (ISO: mandag = 1). ``''`` = alle.

    Tager imod det man naturligt skriver: ``'man-fre'``, ``'1,2,3,4,5'``,
    ``'mon,wed,fri'``, ``'weekend'``, ``'alle'``.

    Ukendt input KASTER. En tastefejl maa ikke tavst blive til «alle dage» —
    saa fyrer paamindelsen i weekenden alligevel, og fejlen er usynlig.
    """
    s = str(raw or "").strip().lower()
    if s in _ALLE_DAGE:
        return ""
    if s in _HVERDAGE:
        return "1,2,3,4,5"
    if s in _WEEKEND:
        return "6,7"
    ud: set[int] = set()
    for del_ in s.replace(" ", "").split(","):
        if not del_:
            continue
        if "-" in del_:
            a, _, b = del_.partition("-")
            na, nb = _UGEDAG_TAL.get(a), _UGEDAG_TAL.get(b)
            if na and nb:
                i = na
                while True:
                    ud.add(i)
                    if i == nb:
                        break
                    i = i % 7 + 1
        else:
            n = _UGEDAG_TAL.get(del_)
            if n:
                ud.add(n)
    if not ud:
        raise ValueError(
            f"ukendt ugedag {raw!r} — brug fx 'man-fre', '1,2,3,4,5' eller 'weekend'"
        )
    return ",".join(str(n) for n in sorted(ud))


def _ugedage(raw: object) -> set[int]:
    """Ugedagene som et sæt ISO-tal (mandag = 1). Tomt sæt = alle dage.

    Læser den gemte form (``'1,2,3,4,5'``). Skrald ignoreres frem for at
    kaste: en raekke fra foer kolonnen fandtes er ``''`` og skal bare virke.
    """
    s = str(raw or "").strip()
    if not s:
        return set()
    ud: set[int] = set()
    for d in s.split(","):
        try:
            n = int(d)
        except ValueError:  # skrald i den gemte kolonne — se docstring; ignorer frem for at kaste
            continue
        if 1 <= n <= 7:
            ud.add(n)
    return ud


def _ryk_til_ugedag(tid: datetime, trin: timedelta, ugedage: set[int] | None) -> datetime:
    """Ryk frem i hele INTERVALLER til en dag brugeren har valgt.

    Loekken er afgraenset: uden ugedage returnerer den straks (alle eksisterende
    opgaver), og selv et ugentligt sæt rammes inden for faa trin. Graensen paa
    400 er der for at en fejlkonfigureret opgave ikke kan henge polleren.
    """
    if not ugedage:
        return tid
    for _ in range(400):
        if tid.isoweekday() in ugedage:
            return tid
        tid = tid + trin
    return tid


def _klokkeslaet_paa_dag(tid: datetime, now: datetime,
                         ugedage: set[int] | None,
                         weekday_tider: dict[int, tuple[int, int]] | None) -> datetime:
    """Flyt et tidspunkt til den klokke ugedagen har i tidsplanen.

    Regner i DANSK tid (``DK_ZONE``) og konverterer tilbage til UTC. Det er
    ikke kosmetik: gemte man klokken som UTC, ville 06:15 blive 05:15 ved
    sommertidsskiftet — og påmindelsen ville flytte sig en time uden at nogen
    havde rørt den.

    Løkken håndterer den farlige gren: 07:30 søndag → 06:15 mandag kan lande
    FØR ``now`` når opgaven plukkes sent. Uden det led ville tiden være
    forfalden i samme sekund den blev sat, og opgaven fyre en ekstra gang.
    """
    if not weekday_tider:
        return tid
    from core.util.timezone import DK_ZONE

    kandidat = tid
    for _ in range(400):
        lokal = kandidat.astimezone(DK_ZONE)
        hm = weekday_tider.get(lokal.isoweekday())
        if hm is None:
            # Ugedagen har ingen tid i planen — lad det gamle klokkeslæt stå.
            return kandidat
        sat = lokal.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
        kandidat = sat.astimezone(UTC)
        if kandidat > now and (not ugedage or sat.isoweekday() in ugedage):
            return kandidat
        kandidat = kandidat + timedelta(days=1)
    return kandidat


def _naeste_tid(planlagt_iso: str, interval_minutes: int, now: datetime,
                ugedage: set[int] | None = None,
                weekday_tider: dict[int, tuple[int, int]] | None = None) -> datetime:
    """Næste affyring — regnet fra den PLANLAGTE tid, ikke fra den faktiske.

    ## Hvorfor det ikke er det samme

    Før stod der ``now + interval``. `now` er det tidspunkt opgaven faktisk
    fyrede, og dermed blev enhver forsinkelse permanent: en opgave der skulle
    køre 05:40, men først blev plukket 07:40, fik 07:40 som sit nye
    tidspunkt — i morgen, og alle dage derefter.

    MÅLT 13/9-2026: Bjørns morgenbrief (`rec-2a7fcce8e0`, dagligt) var planlagt
    05:40, fyrede 07:40:54, og stod bagefter til 07:40 næste dag. Det samme for
    Mikkels morgenvejr. Driften kan kun gå én vej — senere — så et dagligt
    morgenbrev vandrer mod middag, én travl morgen ad gangen.

    ## Hvorfor den springer frem i hele intervaller

    Har maskinen været nede et døgn, er der ti forfaldne tidspunkter bagud. At
    sætte næste tid til det første af dem ville give en byge af affyringer der
    alle skulle indhentes. Vi springer derfor frem i hele intervaller til det
    første tidspunkt der ligger i fremtiden: tidspunktet PÅ DAGEN holdes, og
    der affyres én gang.

    ## ``weekday_tider`` (1/11-2026)

    Er den sat, overskrives klokkeslættet bagefter med den valgte ugedags tid —
    se ``_klokkeslaet_paa_dag``. Er den TOM, er beregningen nøjagtig som før,
    så alle opgaver fra før kolonnen fandtes er upåvirkede.
    """
    trin = timedelta(minutes=max(1, int(interval_minutes)))
    try:
        naeste = datetime.fromisoformat(str(planlagt_iso))
    except Exception:
        # Ukendt planlagt tid — så er det bedste vi kan gøre det gamle.
        kandidat = _ryk_til_ugedag(now + trin, trin, ugedage)
        return _klokkeslaet_paa_dag(kandidat, now, ugedage, weekday_tider)
    if naeste.tzinfo is None:
        naeste = naeste.replace(tzinfo=UTC)
    if naeste > now:
        # Fyrede før tid (eller uret gik baglæns): rør ikke ved planen.
        kandidat = _ryk_til_ugedag(naeste + trin, trin, ugedage)
    else:
        # Spring frem i hele intervaller — bevarer tidspunktet på dagen.
        spring = int((now - naeste) / trin) + 1
        kandidat = _ryk_til_ugedag(naeste + trin * spring, trin, ugedage)
    return _klokkeslaet_paa_dag(kandidat, now, ugedage, weekday_tider)


def _advance(task_id: str, interval_minutes: int, now: datetime,
             planlagt_iso: str = "", ugedage: set[int] | None = None,
             weekday_tider: dict[int, tuple[int, int]] | None = None) -> None:
    next_fire = _naeste_tid(planlagt_iso, interval_minutes, now, ugedage,
                            weekday_tider).isoformat()
    now_iso = now.isoformat()
    with runtime_db.connect() as conn:
        conn.execute(
            """
            UPDATE recurring_tasks
            SET next_fire_at = ?, last_fired_at = ?, fire_count = fire_count + 1, updated_at = ?
            WHERE task_id = ?
            """,
            (next_fire, now_iso, now_iso, task_id),
        )
        conn.commit()


def _advance_after_error(task_id: str, interval_minutes: int, now: datetime,
                         planlagt_iso: str = "", ugedage: set[int] | None = None,
                         weekday_tider: dict[int, tuple[int, int]] | None = None) -> None:
    """Ryk planlægningen frem efter en fejl — uden at tælle en levering.

    ``_advance`` opdaterer både ``next_fire_at`` OG ``fire_count``/
    ``last_fired_at``. En fejling er ikke en levering, så tællerne må ikke
    røres; men tiden SKAL flyttes. Ellers bliver rækken forfalden for evigt
    og fyrer ved hver poll — den fejlform der gav 1.440 loglinjer i døgnet.
    """
    next_fire = _naeste_tid(planlagt_iso, interval_minutes, now, ugedage,
                            weekday_tider).isoformat()
    with runtime_db.connect() as conn:
        conn.execute(
            "UPDATE recurring_tasks SET next_fire_at = ?, updated_at = ? WHERE task_id = ?",
            (next_fire, now.isoformat(), task_id),
        )
        conn.commit()


def _cancel(task_id: str, now_iso: str) -> bool:
    # Bruger-vendt: et medlem må ikke kunne annullere en andens task.
    uid = _scope()
    with runtime_db.connect() as conn:
        if uid:
            cur = conn.execute(
                "UPDATE recurring_tasks SET status = 'cancelled', updated_at = ? "
                "WHERE task_id = ? AND status != 'cancelled' AND user_id = ?",
                (now_iso, task_id, uid),
            )
        else:
            cur = conn.execute(
                "UPDATE recurring_tasks SET status = 'cancelled', updated_at = ? "
                "WHERE task_id = ? AND status != 'cancelled'",
                (now_iso, task_id),
            )
        conn.commit()
        return cur.rowcount > 0


def _list(limit: int = 50) -> list[dict]:
    # Bruger-vendt liste → kun egne tasks.
    uid = _scope()
    with runtime_db.connect() as conn:
        if uid:
            rows = conn.execute(
                "SELECT * FROM recurring_tasks WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (uid, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM recurring_tasks ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
    return [_row_to_dict(r) for r in rows]


def _get_one(task_id: str) -> dict | None:
    uid = _scope()
    with runtime_db.connect() as conn:
        if uid:
            row = conn.execute(
                "SELECT * FROM recurring_tasks WHERE task_id = ? AND user_id = ?",
                (task_id, uid),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM recurring_tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
    return _row_to_dict(row) if row else None


# ── Public service API ────────────────────────────────────────────────────────

def create_recurring_task(
    *,
    focus: str,
    interval_minutes: int,
    source: str = "jarvis-tool",
    delay_minutes: int = 0,
    weekdays: str = "",
    session_id: str = "",
    inbox_on_complete: bool = False,
) -> dict:
    """Schedule a recurring task. Returns task info dict.

    ``session_id`` (14/10-2026): den samtale opgaven blev bestilt i — se
    ``session_binding.bind_session``. Uden binding fyrede hvert gennemloeb et
    run i `auto-recurring`, hvor ingen laeser svaret (367 maalt samme dag).

    ``weekdays`` (Bjoern 28/9-2026: «begraens medicin-paamindelserne til
    hverdage»): hvilke ugedage opgaven maa fyre paa — ``'man-fre'``,
    ``'1,2,3,4,5'``, ``'weekend'``. Tom = alle dage, praecis som foer, saa alle
    eksisterende opgaver er uaendrede. Klokkeslaettet bevares: en hverdagsoppgave
    springer weekenden over frem for at flytte sig.

    ``inbox_on_complete`` (15/10-2026): opgavens resultat lægges i indbakken når
    den fyrer, i stedet for kun at ligge i en ``auto-recurring``-silo. Se
    ``set_inbox_on_complete``.

    Foerste affyring (fix 18/9-2026): en EKSPLICIT ``delay_minutes`` vinder over
    intervallet. Foer stod der ``max(delay_minutes, interval_minutes)``, saa et
    stort interval slugte en lille forsinkelse: en engangs-paamindelse med
    ``delay=13 dage`` + ``interval=365 dage`` fyrede foerst om ET AAR (maalt
    18/9-2026). ``delay_minutes=0`` betyder uaendret "foerste affyring efter ét
    interval" — alle eksisterende tasks har delay 0 og er derfor upaavirkede.

    Den absolute forsinkelse spiller sammen med ``_naeste_tid``: efter foerste
    affyring holdes tidspunktet PAA DAGEN, saa en daglig opgave med delay starter
    paa det valgte klokkeslaet og bliver der.
    """
    _ensure_table()
    now = datetime.now(UTC)
    if delay_minutes > 0:
        first_fire = now + timedelta(minutes=max(delay_minutes, 1))
    else:
        first_fire = now + timedelta(minutes=max(interval_minutes, 1))
    ud = parse_weekdays(weekdays)
    ugedage = _ugedage(ud)
    if ugedage:
        # Foerste affyring maa heller ikke lande paa en fridag. Vi rykker i hele
        # DAGE — ikke i hele intervaller — saa klokkeslaettet bevares: en
        # paamindelse sat loerdag morgen skal ramme mandag morgen, ikke mandag
        # kl. 00:30 fordi intervallet tilfaeldigt var en time.
        first_fire = _ryk_til_ugedag(first_fire, timedelta(days=1), ugedage)
    task_id = f"rec-{uuid4().hex[:10]}"
    # Et klip skal kunne ses. Den gamle linje (`focus[:300]`) klippede uden et
    # ord, og en afkortet instruktion ligner en komplet — indtil man laeser
    # halen. Vi klipper stadig, men siger det hoejt.
    if len(focus) > _FOCUS_MAX:
        logger.warning(
            "recurring_tasks: %s focus klippet fra %d til %d tegn",
            task_id, len(focus), _FOCUS_MAX,
        )
        focus = focus[:_FOCUS_MAX]
    focus = focus.strip() or "Recurring reminder"
    # SESSION-BINDING (14/10-2026): skriv NED hvilken samtale opgaven blev
    # bestilt i. `bind_session` læser den aktive kontekst og afviser en
    # auto-*-silo, så et autonomt run der opretter en opgave ikke binder den
    # til sin egen silo.
    sid = bind_session(session_id)
    _create(
        task_id=task_id,
        focus=focus,
        source=source,
        interval_minutes=interval_minutes,
        next_fire_at=first_fire.isoformat(),
        now=now.isoformat(),
        weekdays=ud,
        session_id=sid,
        inbox_on_complete=int(bool(inbox_on_complete)),
    )
    logger.info("recurring_tasks: created %s every %dm weekdays=%r session=%s focus=%r",
                task_id, interval_minutes, ud or "alle", sid or "-", focus[:60])
    return {
        "task_id": task_id,
        "focus": focus,
        "interval_minutes": interval_minutes,
        "next_fire_at": first_fire.isoformat(),
        "weekdays": ud,
        "session_id": sid,
        "status": "active",
        # Flaget rapporteres tilbage (15/10-2026), saa kalderen kan se om
        # opgaven blev oprettet med indbakke-levering.
        "inbox_on_complete": int(bool(inbox_on_complete)),
    }


def cancel_recurring_task(task_id: str) -> bool:
    _ensure_table()
    ok = _cancel(task_id, datetime.now(UTC).isoformat())
    if ok:
        logger.info("recurring_tasks: cancelled %s", task_id)
    return ok


def list_recurring_tasks() -> list[dict]:
    _ensure_table()
    return _list()


def get_recurring_tasks_state() -> dict:
    """Summary for observability / Mission Control."""
    _ensure_table()
    tasks = _list()
    active = [t for t in tasks if t["status"] == "active"]
    cancelled = [t for t in tasks if t["status"] == "cancelled"]
    # `completed` er en terminal tilstand ved siden af `cancelled`: opgaven nåede
    # sit mål og skal ikke fyre igen. Uden den her faldt den ud af begge lister,
    # mens `total` stadig talte den med (målt 12/10-2026).
    completed = [t for t in tasks if t["status"] == "completed"]
    return {
        "active": active,
        "cancelled_count": len(cancelled),
        "completed_count": len(completed),
        "total": len(tasks),
    }


# ── Poller ────────────────────────────────────────────────────────────────────

def _fire_due() -> None:
    _ensure_table()
    now = datetime.now(UTC)
    due = _get_due(now.isoformat())
    if not due:
        return

    # Recurring tasks should EXECUTE the focus (autonomously do the work)
    # rather than just send themselves as a reminder. Without this, a task
    # like "Send morgenbriefing til Bjørn kl 07:00 via Discord: vejr, nyheder,
    # noget inspirerende" would just deliver the focus text back to the user
    # as a notification — useless. Triggering an autonomous run lets Jarvis
    # use his tools (discord_channel.send, web_search etc.) to actually carry
    # out the task. The focus becomes the user-message of an autonomous run.
    for task in due:
        task_id = str(task["task_id"])
        focus = str(task["focus"])
        interval_minutes = int(task["interval_minutes"])
        ugedage = _ugedage(task.get("weekdays"))
        # Klokkeslæt pr. ugedag (1/11-2026). Tom plan = ét klokkeslæt for alle
        # dage, altså præcis den gamle adfærd for alle rækker fra før kolonnen.
        weekday_tider = _weekday_tider(task.get("weekday_times"))
        if ugedage and now.isoweekday() not in ugedage:
            # I dag er ikke en valgt ugedag. Ryk videre UDEN at fyre: en
            # paamindelse der fyrer loerdag fordi maskinen var nede fredag er
            # praecis den stoej brugeren bad os undgaa. Uden dette led ville
            # raekken desuden blive ved med at vaere forfalden og fylde koen.
            _advance(task_id, interval_minutes, now,
                     str(task.get('next_fire_at') or ''), ugedage, weekday_tider)
            logger.info("recurring_tasks: %s springer over — ugedag %s ikke i %r",
                        task_id, now.isoweekday(), task.get("weekdays"))
            continue
        # channel != 'auto' => brugeren har valgt en specifik leverings-kanal.
        # Run-completion-notifikationens kanal-routing deles med wakeup-deferral
        # (run-vs-notification-design, spec §3.5) — kanalen er gemt + settbar nu.
        # #154-followup: affyr i task-EJERENS kontekst (ikke som owner), så et
        # medlems gentagne task kører i medlemmets workspace + scopes til deres
        # egne data. Bruger den offentlige hybrid-resolver (legacy + SQLite).
        token = _enter_owner_context(str(task.get("user_id") or ""))
        try:
            from core.services.routine_trigger_adapters import dispatch_recurring

            def _legacy() -> bool:
                # SESSION-BINDING (14/10-2026): kør i den samtale opgaven blev
                # bestilt i. Er bindingen tom (raekke fra foer kolonnen fandtes),
                # falder vi tilbage til den gamle adfaerd — `None` → auto-silo.
                #
                # MEN (19/10-2026): den rå `session_id` er ikke svaret for en
                # opgave sat til `session`. Tom betyder «slå den aktive op nu»,
                # og blev læst som «ingen adresse» — så runnet landede i
                # `auto-recurring`-siloen uden tilstedeværelse og uden de
                # værktøjer opgaven kræver. `fire_session_id` svarer på hvor
                # kørslen skal LAND, ikke hvad der står på opgaven.
                #
                # RETURVÆRDIEN BÆRES NU MED (29/10-2026). Før blev den kastet
                # væk, og `_advance` kørte uanset udfaldet — så `fire_count` og
                # `last_fired_at` talte FORSØG, ikke leveringer. Målt: en
                # opgave stod med `fire_count: 134` og havde ikke født et run
                # siden 23/10. En scheduler der melder «fired» om noget der
                # aldrig blev født er værre end en der tier.
                # ÉN VÆKKER (11/11-2026). Kilden signalerer, indbakken vækker.
                from core.services.wake_gateway import anmod_om_vaekning

                _kv = anmod_om_vaekning(
                    kilde="recurring",
                    # EJEREN bæres med: `_fire_due` har sat ejerens kontekst,
                    # og uden `bruger_id` kasserer gatewayen den og gætter
                    # via workspace-navnet.
                    bruger_id=str(task.get("user_id") or ""),
                    # FOREKOMSTEN er dedup-nøglen — samme udtryk som
                    # `dispatch_recurring` nedenfor får som `occurrence_id`.
                    # `task_id` alene ville dedupes mod den første post for
                    # evigt, så en tilbagevendende opgave kun kunne vække én gang.
                    sag=f"recurring:{task_id}:{task.get('next_fire_at') or task_id}",
                    tekst=focus,
                    session_id=str(fire_session_id(task_id) or ""),
                    # task_id baeres med (15/10-2026), saa runnets afslutning
                    # kan slaa op paa OPGAVEN om svaret skylder nogen et svar —
                    # `inbox_on_complete`. Uden den vidste closure-gaten ikke
                    # hvilken opgave runnet hoerte til.
                    task_id=str(task_id or ""),
                    origin="recurring",
                    source_kind="recurring",
                    source_id=str(task_id or ""),
                    occurrence_id=str(task.get("next_fire_at") or task_id),
                )
                # RETURVÆRDIENS BETYDNING ER UÆNDRET (29/10-2026): `_advance` må
                # kun tælle LEVERINGER, ikke forsøg. `queued`/`deduped` = posten
                # ligger i indbakken og bliver vækket; `rejected` = den gør ikke.
                return str(_kv.get("status") or "") in ("queued", "deduped")

            _foedt = dispatch_recurring(
                task_id,
                occurrence_id=str(task.get("next_fire_at") or task_id),
                legacy=_legacy,
            )
            # `dispatch_recurring` svarer `None` naar legacy-vejen kørte (den
            # returnerer kun et TriggerResult for rutine-vejen). Så `None` er
            # ikke «afvist» — det er «legacy tog beslutningen», og den ligger
            # nu i `_legacy`s returværdi. Vi kan ikke se den herfra, så vi
            # avancerer som før og lader `_legacy` logge sin egen afvisning.
            _advance(task_id, interval_minutes, now,
                     str(task.get('next_fire_at') or ''), ugedage, weekday_tider)
            logger.info(
                "recurring_tasks: fired %s as autonomous run (every %dm) user=%s",
                task_id, interval_minutes, task.get("user_id") or "-",
            )
        except Exception as exc:
            # Fejlen flytter OGSÅ planlægningen. Uden det blev rækken
            # forfalden for evigt og blev samlet op ved HVER poll — målt
            # 17/11-2026: 1.440 fejl i døgnet for én permanent blokeret opgave
            # (`recurring source has no verified Routine migration link`).
            # `_advance` kan ikke bruges her: den tæller leveringer, og en
            # fejling er ingen levering.
            _advance_after_error(task_id, interval_minutes, now,
                                 str(task.get('next_fire_at') or ''), ugedage, weekday_tider)
            logger.error("recurring_tasks: error firing %s: %s", task_id, exc)
        finally:
            _exit_owner_context(token)


def _enter_owner_context(user_id: str):
    """Sæt workspace-konteksten til task-ejeren for affyringen. Returnerer en
    reset-token (eller None hvis ingen kontekst sættes). Fail-soft."""
    if not user_id:
        return None
    try:
        from core.identity.workspace_context import set_context
        from core.runtime.workspace_paths import workspace_dir
        ws = workspace_dir(user_id).name  # hybrid resolver (legacy + SQLite)
        return set_context(workspace_name=ws, user_id=user_id, user_display_name="")
    except Exception:
        return None


def _exit_owner_context(token) -> None:
    if token is None:
        return
    try:
        from core.identity.workspace_context import reset_context
        reset_context(token)
    except Exception:
        pass


def _poller_loop() -> None:
    while not _poller_stop.is_set():
        try:
            _fire_due()
        except Exception as exc:
            logger.error("recurring_tasks: poller error: %s", exc)
            # A loop that fails every tick still looks alive from outside; make
            # persistent failure visible to the Central drift-monitor. Self-safe:
            # observe errors never touch loop behaviour (still logs + spins on).
            try:
                from core.services.central_private_observe import (
                    observe_operational_liveness,
                )
                observe_operational_liveness("recurring_tasks", "error", None)
            except Exception:
                pass
        _poller_stop.wait(_POLL_INTERVAL_SECONDS)


def start_recurring_tasks_service() -> None:
    global _poller_thread
    _poller_stop.clear()
    t = threading.Thread(target=_poller_loop, daemon=True, name="recurring-tasks-poller")
    t.start()
    _poller_thread = t
    logger.info("recurring_tasks: service started (poll interval %ds)", _POLL_INTERVAL_SECONDS)


def stop_recurring_tasks_service() -> None:
    _poller_stop.set()
    logger.info("recurring_tasks: service stopped")
