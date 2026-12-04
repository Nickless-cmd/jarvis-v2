"""Side-task flag — keep the main thread focused.

When working on task A, Jarvis often notices something tangential that
should be done — but derailing into it costs context and momentum. The
side-task flag lets him capture it without acting: "noted, flagged for
later", and the user (or a future session) can pick it up.

Mirrors my own ``mcp__ccd_session__spawn_task``: short title, longer
self-contained prompt, optional plain-English tldr. Surfaces in the
visible prompt as a small list so the user sees what's queued and can
dismiss anything that's not actually wanted.

Per-session for context, but visible across the workspace so a side
task flagged in Discord is visible in webchat too. Persisted via
state_store.

Status: alle ikke-terminale tilstande er ÅBNE — de står i inboxen og over
chatten i Desk til nogen afslutter dem. ``activated`` betyder claimet/starter;
først ``running`` betyder at et run faktisk er født.
``completed`` og ``dismissed`` er terminale og kan ikke genåbnes. Før fandtes
kun ``dismissed`` som slutpunkt, så en opgave der BLEV lavet, forsvandt som
om den var droppet — og en ``activated`` forsvandt fra prompten i samme
øjeblik den blev taget op.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from uuid import uuid4

from core.runtime.state_store import _path, load_json, med_laas, save_json
from core.services.side_task_lifecycle import (
    ACTIVE_STATUSES, OPEN_STATUSES, TERMINAL_STATUSES, VALID_STATUSES,
    apply_transition, validate_transition,
)

logger = logging.getLogger(__name__)

_STATE_KEY = "side_tasks"
_VALID_STATUSES = VALID_STATUSES
_AABNE = OPEN_STATUSES
_TERMINALE = TERMINAL_STATUSES
_MAX_SHOWN = 6
_AUTONOMY_MODES: Final[frozenset[str]] = frozenset({"none", "inspect", "local_write"})
_AUTONOMY_MAX_ATTEMPTS: Final[int] = 3

#: Et bevis skal sige HVAD der blev gjort — ikke blot at noget blev gjort.
#: Grænsen er lav (et par ord), men ikke nul: «ok» og «done» er påstande uden
#: indhold, og det er præcis dem der lod en sideopgave stå åben i MEMORY længe
#: efter at arbejdet var gjort. Formen er husets egen — `inbox_drop` har krævet
#: en grund siden 4/10 af samme årsag: «en afvisning uden grund kan ikke
#: efterprøves».
_MIN_BEVIS: Final[int] = 10


def _kort(tekst: str, maks: int) -> str:
    """Afkort ved en ORD-grænse, så en halv sætning ikke læses som en hel.

    Den gamle `tldr[:240]` skar midt i «send_session_notificati», og en
    afkortet instruks er værre end ingen: den ser ud som et fuldt svar.
    """
    t = " ".join(str(tekst or "").split())
    if len(t) <= maks:
        return t
    skaaret = t[:maks].rsplit(" ", 1)[0].rstrip(",.;:-—")
    return (skaaret or t[:maks]) + "…"


def _load_all() -> list[dict[str, Any]]:
    raw = load_json(_STATE_KEY, [])
    if not isinstance(raw, list):
        return []
    return [r for r in raw if isinstance(r, dict)]


def _publicer_aendring() -> None:
    """Fortæl Desk at listen er ændret — ét invaliderings-signal, ikke et delta.

    ## Hvorfor et signal og ikke deltaer (25/10-2026)

    Desk havde TRE uafhængige pollere af samme data: panelet hentede kun ved
    mount, listen hvert 8. sekund, kortet i chatten hvert 6. Målt: tre
    forbindelser for data der ændrer sig nogle få gange i timen, og et panel
    der slet ikke opdagede at Jarvis oprettede en opgave i baggrunden.

    Signaler sender ikke indholdet, kun «hent igen». Det kan ikke komme i
    utakt med lageret, fordi lageret forbliver eneste sandhed — og det virker
    på tværs af processer, fordi `event_bus` skriver til DB'en og relæet
    (`core/eventbus/krydsproces.py`) leverer den anden proces' events lokalt.
    Dispatcheren kører i runtime, ruterne i API; en process-lokal kanal ville
    kun se halvdelen.

    En manglende bus må ALDRIG vælte en gemt opgave: opgaven er allerede
    persisteret og verificeret ved read-back når vi når hertil.
    """
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish("runtime.side_tasks_changed", {})
    except Exception:  # noqa: BLE001 — se docstring: signalet er sekundært
        logger.debug("side_tasks: kunne ikke publicere ændringssignal", exc_info=True)


def _save_all(items: list[dict[str, Any]]) -> None:
    save_json(_STATE_KEY, items)
    # state_store.save_json is deliberately best-effort for optional daemons.
    # Side tasks are user-visible obligations: never return "ok" after a
    # swallowed write error. Mutations hold med_laas, so read-back is stable.
    if _load_all() != items:
        raise OSError("side tasks could not persist")
    # Efter den verificerede skrivning — aldrig før. Et signal om en ændring
    # der ikke blev gemt ville få Desk til at hente det gamle svar igen.
    _publicer_aendring()


def _age_label(created_at: Any) -> str | None:
    """Kort alders-tag, fx ``3 dage`` eller ``5t`` — eller None hvis ukendt.

    Uden det ser en opgave der har ligget åben i ti dage lige så frisk ud som
    en fra i morges. En glemt opgave er ikke en ventende opgave, og forskellen
    skal kunne ses på prompten — der er ingen automatik der lukker dem
    (målt 3/10-2026: ``resolve()`` kaldes kun eksplicit).
    """
    if not created_at:
        return None
    try:
        ts = datetime.fromisoformat(str(created_at))
    except (TypeError, ValueError):  # ugyldig dato er ikke en fejl — vi udelader bare alderen
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    seconds = (datetime.now(UTC) - ts).total_seconds()
    if seconds < 0:
        return None
    if seconds < 3600:
        return f"{int(seconds // 60)}min"
    if seconds < 86400:
        return f"{int(seconds // 3600)}t"
    dage = int(seconds // 86400)
    return "1 dag" if dage == 1 else f"{dage} dage"


# ── Timeren: `not_before` (16/10-2026) ─────────────────────────────────────
#
# Bjørn: «Mulighed for en timer funktionalitet, der lader en sætte en tid eller
# dato for opgaven som inboxs gate holder».
#
# Indbakken havde kun ÉN tidsretning: `expires_at` — en FRIST, hvor gaten giver
# OP. Der fandtes ingen `not_before`, hvor den HOLDER IGEN. En opgave kunne
# altså udløbe, men ikke udskydes.
#
# To ting er værd at vide om formen:
#
# 1. `not_before` er SANDHEDEN; vækningen er kun en måde at blive mindet på.
#    Fejeren rydder feltet når tiden er inde, så en vækning der aldrig fyrer
#    ikke efterlader opgaven sovende for evigt.
# 2. En sovende opgave GATER ikke. Det er allerede sandt for hele klassen —
#    `inbox_view` sætter `kraever_handling = False` på hver sideopgave — og den
#    regel bliver ikke kopieret her. En gate uden udgang er præcis den deadlock
#    `bloker` gav os.


def _fremtid(tidsstempel: Any) -> datetime | None:
    """Et ISO-tidsstempel som tz-bevidst datetime — ``None`` hvis ulaeseligt."""
    if not tidsstempel:
        return None
    try:
        ts = datetime.fromisoformat(str(tidsstempel).replace("Z", "+00:00"))
    except (TypeError, ValueError):  # ulaeseligt er «ved ikke», ikke «nu» —
        # fald-retningen ligger i `sovende`, hvor den betyder VAAGEN. Skal den
        # en dag betyde det modsatte, skal den rettes DER, ikke her.
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ts


def _vaek_loft_sekunder() -> float:
    """Vækningens eget loft — HENTET fra `self_wakeup`, ikke kopieret.

    `schedule_self_wakeup` klemmer delay til [60, 86400]. En udskydelse længere
    ude kan derfor ikke være ÉN vækning, og det skal ikke ties ihjel: fejeren
    booker i stedet når der er mindre tilbage. To tal for «hvor langt rækker en
    vækning» ville drive fra hinanden — og den ene ville stille booke en vækning
    der fyrede på det forkerte tidspunkt.
    """
    try:
        from core.services.self_wakeup import _MAX_DELAY_SECONDS
        return float(_MAX_DELAY_SECONDS)
    except Exception:  # noqa: BLE001
        logger.warning("side-opgaver: kunne ikke laese vaekningens loft — "
                       "falder tilbage til 86400")
        return 86400.0


def _kort_tid(tidsstempel: Any) -> str:
    """Kort LOKAL tid, fx ``17/10 09:00``. Tom streng hvis ulaeselig."""
    ts = _fremtid(tidsstempel)
    if ts is None:
        return ""
    return ts.astimezone().strftime("%d/%m %H:%M")


def sovende(record: dict[str, Any], *, nu: datetime | None = None) -> bool:
    """SOVER denne opgave — ligger dens `not_before` stadig i fremtiden?

    ÉN definition, brugt af prompt-afsnittet, indbakke-visningen og fejeren. To
    definitioner af «venter til senere» ville drive fra hinanden, og så ville én
    flade sige «sover» mens en anden begyndte at minde om den.

    Fald-retningen er VÆK fra «sover»: tomt eller ulaeseligt `not_before` betyder
    VÅGEN. Et i stykker tidsstempel må ikke kunne skjule en opgave for evigt.
    """
    ts = _fremtid(record.get("not_before"))
    if ts is None:
        return False
    return ts > (nu or datetime.now(UTC))


def sove_tekst(record: dict[str, Any], *, nu: datetime | None = None) -> str:
    """``sover til 17/10 09:00`` — eller ``""`` hvis opgaven ikke sover.

    ÉN formatering, delt af prompt-afsnittet og indbakke-visningen. To
    formateringer ville drive fra hinanden, og den ene ville stille vise et
    tidspunkt der ikke er det opgaven vågner på.
    """
    if not sovende(record, nu=nu):
        return ""
    hvornaar = _kort_tid(record.get("not_before"))
    return f"sover til {hvornaar}" if hvornaar else "sover"


def _annuller_vaekning_id(vaekning_id: str) -> bool:
    """Annullér én booket vækning. Kaster aldrig.

    En vækning der allerede har fyret kan ikke annulleres — det er ikke en fejl,
    der er bare intet at annullere.
    """
    vid = str(vaekning_id or "").strip()
    if not vid:
        return False
    try:
        from core.services.self_wakeup import cancel_wakeup
        return str(cancel_wakeup(vid).get("status") or "") == "ok"
    except Exception as exc:  # noqa: BLE001
        logger.warning("side-opgaver: kunne ikke annullere vaekning %s: %s", vid, exc)
        return False


def _annuller_vaekning(record: dict[str, Any]) -> bool:
    return _annuller_vaekning_id(str(record.get("vaekning_id") or ""))


def _book_vaekning(record: dict[str, Any], *, nu: datetime | None = None) -> str:
    """Book ÉN vækning til opgavens `not_before`. Id, eller ``""``.

    Kaster aldrig. En opgave der sover er stadig korrekt selv om vækningen ikke
    kunne bookes: `not_before` er sandheden, og fejeren prøver igen.

    Er tidspunktet uden for vækningens rækkevidde (over 24 t), bookes INTET her.
    Det er ikke et fejlet forsøg — fejeren booker når der er mindre tilbage.
    """
    ts = _fremtid(record.get("not_before"))
    if ts is None:
        return ""
    nu = nu or datetime.now(UTC)
    sekunder = (ts - nu).total_seconds()
    if sekunder <= 0 or sekunder > _vaek_loft_sekunder():
        return ""
    tid = str(record.get("side_task_id") or "")
    titel = _kort(str(record.get("title") or ""), 70)
    sid = str(record.get("arbejds_session") or record.get("session_id") or "").strip()
    # `_default` er IKKE en samtale — den er `flag`s pladsholder. Blev den
    # sendt med, pegede vækningen på en session der ikke findes.
    # Tom ⇒ `pick_wakeup_run_target` resolver ejerens app-samtale.
    maal_session = sid if sid and sid != "_default" else ""
    # GENNEM GATEWAYEN (12/11-2026, Bjørn: «lad os tage de 6 kilder med inden
    # deploy»). Kilden siger «opgaven sover ikke længere»; indbakken vurderer
    # om der kan vækkes nu. `task_id` følger med, så posten bærer den
    # forpligtelse vækningen fortsætter — uden den blev et migreret run et nyt
    # run i stedet for en fortsættelse.
    try:
        from core.services.wake_gateway import anmod_om_vaekning

        kv = anmod_om_vaekning(
            kilde="side_tasks",
            sag=f"side-opgave:{tid}",
            tekst=(
                f"Side-opgaven [{tid}] «{titel}» sover ikke laengere — dens tid er "
                "inde. Tag den op nu, eller udskyd den igen med "
                "`snooze_side_task`. Er den ikke laengere relevant, saa afvis den "
                f"med en grund: dismiss_side_task(side_task_id=\"{tid}\", "
                "decision=\"dismissed\", reason=\"...\")."),
            session_id=maal_session,
            task_id=tid,
        )
        if str(kv.get("status") or "") in {"queued", "deduped"}:
            # Gatewayen ejer posten, ikke en wakeup-række. Returværdien er
            # postens nøgle, så kalderen kan se HVILKEN vækning der blev
            # booket — samme kontrakt som før.
            return str(kv.get("kilde_id") or "")
        raise RuntimeError(f"wake_gateway afviste: {kv.get('grund') or 'ukendt'}")
    except Exception as exc:  # noqa: BLE001
        # INGEN FALLBACK TIL `schedule_self_wakeup` (26/11-2026). Den gamle
        # nødvej bookede en ægte wakeup med opgavens `task_id`, og så blev
        # posten ført ind gennem `wakeup_dispatcher` — en kilde der MÅ vække
        # samtalen. En side-opgave kunne dermed snige sig ind ad den vej
        # reglen ellers lukker, netop når gatewayen fejlede.
        #
        # Bjørn: «chat mode skal kun kunne vækkes af rutiner eller wakeups..
        # ikk side opgaver». En side-opgave ER ikke en wakeup, uanset hvilken
        # mekanisme der booker den. Fejler gatewayen, venter opgaven i køen
        # til næste runde — det er den samme retning som resten af filen:
        # hellere vente end at gætte.
        logger.warning(
            "side-opgaver: gateway fejlede for %s: %s — opgaven venter "
            "(ingen wakeup-fallback: chat må kun vækkes af rutiner og wakeups)",
            tid, exc,
        )
        return ""


def _ventende_vaekning_ids() -> set[str] | None:
    """Id'er på vækninger der stadig venter. ``None`` = kunne IKKE læses.

    `None` og `set()` må ikke mappes sammen — samme skel som `_gatende_poster` i
    `inbox_gate`. Kunne vi ikke læse, må vi ikke booke en ny: vi ville ikke
    kunne se at der allerede står én, og hver fejning ville lægge et led til.
    """
    try:
        from core.services.self_wakeup import list_wakeups
        return {str(r.get("wakeup_id") or "")
                for r in list_wakeups(status="pending", limit=200)}
    except Exception as exc:  # noqa: BLE001
        logger.warning("side-opgaver: kunne ikke laese ventende vaekninger: %s", exc)
        return None


def content_hash(title: str, prompt: str) -> str:
    import hashlib
    return hashlib.sha256(
        f"{str(title or '').strip()}\x00{str(prompt or '').strip()}".encode("utf-8")).hexdigest()


MANDATE_CAPABILITY = "side_task.run"


def dispatch_gate(record: dict[str, Any], *, now: float | None = None) -> tuple[bool, str]:
    """May this task start a run / agent / tool call / wake? Re-verified on EVERY call.

    Tasks without ``mandate_required`` keep the old contract. A task with it
    needs an authorization that (1) is bound to the CURRENT content hash —
    an edited payload inherits nothing — and (2) for ``mandate`` kind still
    verifies against the mandate store right now (revoked/expired/forged
    mandates fail). Registration, priority, claimant, earlier hand-over or a
    review are never an authorization.
    """
    if not record.get("mandate_required"):
        return True, ""
    auth = record.get("authorization")
    if not isinstance(auth, dict) or not auth:
        return False, "awaiting_mandate: ingen autorisation — kræver ejer-mandat eller owner-accept"
    if str(auth.get("content_hash") or "") != content_hash(record.get("title"), record.get("prompt")):
        return False, "payload ændret efter autorisation — revalidering kræves"
    kind = str(auth.get("kind") or "")
    if kind == "owner_accept":
        if not str(auth.get("accepted_by") or "").strip():
            return False, "owner-accept uden beslutningstager"
        return True, ""
    if kind == "mandate":
        from core.services import session_mandate

        ok, why = session_mandate.verify_coverage(
            str(auth.get("mandate_id") or ""), MANDATE_CAPABILITY,
            session_id=str(auth.get("session_id") or ""), now=now)
        return (True, "") if ok else (False, f"mandat ugyldigt: {why}")
    return False, f"ukendt autorisationstype {kind!r}"


def _authorize(side_task_id: str, auth: dict[str, Any]) -> dict[str, Any]:
    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
        if found is None:
            return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}
        if str(found.get("status") or "") in _TERMINALE:
            return {"status": "error", "error": "opgaven er allerede lukket"}
        if not found.get("mandate_required"):
            return {"status": "error", "error": "opgaven kræver ikke autorisation"}
        auth = {**auth, "content_hash": content_hash(found.get("title"), found.get("prompt")),
                "authorized_at": datetime.now(UTC).isoformat()}
        found["authorization"] = auth
        history = list(found.get("authorization_history") or [])
        history.append(auth)
        found["authorization_history"] = history[-20:]
        found["updated_at"] = auth["authorized_at"]
        _save_all(items)
    return {"status": "ok", "side_task_id": side_task_id, "authorization": auth}


def authorize_by_mandate(side_task_id: str, *, mandate_id: str, session_id: str = "",
                         actor: str = "jarvis") -> dict[str, Any]:
    """Jarvis plans within an existing covering mandate. Verified before it is written."""
    from core.services import session_mandate

    ok, why = session_mandate.verify_coverage(mandate_id, MANDATE_CAPABILITY, session_id=session_id)
    if not ok:
        return {"status": "error", "code": "MANDATE_INVALID", "error": why}
    return _authorize(side_task_id, {"kind": "mandate", "mandate_id": str(mandate_id),
                                     "session_id": str(session_id or ""), "decided_by": str(actor)})


def authorize_by_owner(side_task_id: str, *, accepted_by: str, role: str) -> dict[str, Any]:
    """Explicit owner accept of the concrete execution. Needs the verified owner role."""
    from core.services.nexus_collaboration import er_verificeret_ejer

    if not er_verificeret_ejer(role, accepted_by):
        return {"status": "error", "code": "NOT_OWNER", "error": "owner-accept kræver verificeret ejer"}
    return _authorize(side_task_id, {"kind": "owner_accept", "accepted_by": str(accepted_by),
                                     "decided_by": str(accepted_by)})


def accept_handover(side_task_id: str, *, accepted_by: str, approved_hash: str,
                    title: str, prompt: str, handover_key: str = "") -> dict[str, Any]:
    """The owner approved an exact proposal version and handed it over: that is an explicit
    owner accept for the intake task — but only if the task still carries exactly that content."""
    rec = get(side_task_id)
    if rec is None or not rec.get("mandate_required"):
        return {"status": "error", "error": "ingen intake-opgave"}
    if rec.get("content_hash") != content_hash(title, prompt):
        return {"status": "error", "error": "intake-opgaven har et andet indhold end den godkendte version"}
    if not str(accepted_by or "").strip():
        return {"status": "error", "error": "ingen godkender"}
    out = _authorize(side_task_id, {"kind": "owner_accept", "accepted_by": str(accepted_by),
                                    "decided_by": str(accepted_by), "approved_hash": str(approved_hash)})
    if out.get("status") == "ok":
        with med_laas(_STATE_KEY):
            items = _load_all()
            found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
            if found is not None:
                found["autonomy_mode"] = "inspect"  # same as the pre-existing hand-over contract
                if handover_key:
                    # proposal->task lineage of the approved version; `finding_key` stays the
                    # intake key so a replay of the same payload still deduplicates.
                    found["handover_key"] = str(handover_key)[:240]
                _save_all(items)
        out["side_task_id"] = side_task_id
    return out


def governance_state(record: dict[str, Any]) -> str:
    """received/registered/authorized/activated/executed — kept distinct (reviewed/integrated
    live on the agent assignment, not on the task)."""
    status = str(record.get("status") or "pending")
    if status in {"completed"}:
        return "executed"
    if status in {"activated", "running"}:
        return "activated"
    if status in _TERMINALE:
        return "closed"
    ok, _ = dispatch_gate(record)
    if record.get("mandate_required") and not ok:
        return "awaiting_mandate"
    return "authorized" if record.get("mandate_required") else "registered"


def flag(*, title: str, prompt: str, tldr: str = "", session_id: str | None = None,
         finding_key: str = "", source_run_id: str = "", evidence: str = "",
         not_before: str = "", autonomy_mode: str = "none",
         max_minutes: int = 20, max_tool_calls: int = 12,
         owner_user_id: str = "", origin_session_id: str | None = None,
         parent_run_id: str = "", parent_id: str = "",
         intake: dict[str, Any] | None = None) -> dict[str, Any]:
    """Rejs et flag. `not_before` (16/10-2026) gør det til en TIDSINDSTILLET
    opgave: den står åben og synlig, men må ikke tages op før tidspunktet."""
    title = (title or "").strip()
    prompt = (prompt or "").strip()
    if not title or not prompt:
        return {"status": "error", "error": "title and prompt are required"}
    origin_session = str(
        origin_session_id if origin_session_id is not None else (session_id or "")
    ).strip()
    owner = str(owner_user_id or "").strip()
    if not owner:
        try:
            from core.identity.workspace_context import current_user_id

            owner = str(current_user_id() or "").strip()
        except Exception:
            owner = ""
    parent_run = str(parent_run_id or source_run_id or "").strip()
    if not parent_run:
        try:
            from core.services.run_autonomy_context import current_run_id

            parent_run = str(current_run_id() or "").strip()
        except Exception:
            parent_run = ""
    autonomy = str(autonomy_mode or "none").strip().lower()
    if autonomy not in _AUTONOMY_MODES:
        return {"status": "error", "error": "unknown autonomy_mode"}
    try:
        minutes = max(5, min(int(max_minutes), 60))
        tool_calls = max(3, min(int(max_tool_calls), 40))
    except (TypeError, ValueError):  # invalid caller budgets are returned as validation errors
        return {"status": "error", "error": "invalid autonomous budget"}
    nb = ""
    if str(not_before or "").strip():
        ts = _fremtid(not_before)
        if ts is None:
            return {"status": "error",
                    "error": ("not_before skal vaere et ISO-tidsstempel, fx "
                              "2026-10-20T09:00:00+02:00")}
        # En tid der allerede er passeret udskyder ingenting. Vi gemmer den
        # ikke som en sovende opgave — det ville se ud som en indstilling der
        # virkede, uden at gøre noget.
        if ts > datetime.now(UTC):
            nb = ts.astimezone(UTC).isoformat()
    key = str(finding_key or "").strip()[:240]
    parent = str(parent_id or "").strip()
    with med_laas(_STATE_KEY):
        items = _load_all()
        if parent and not any(r.get("side_task_id") == parent for r in items):
            return {"status": "error", "error": f"unknown parent_id {parent}"}
        # (3/12-2026) De åbne titler følger med svaret. Målt 2/12 blev «tre
        # side-opgaver» navngivet hvor to af dem var samme projekt
        # («External Peer Interface» kl. 16:10 og «Nexus» kl. 22:05), fordi
        # antallet blev arvet fra det forrige svar i stedet for læst af
        # listen. Oprettelsen er det ENESTE tidspunkt hvor det nye mandat og
        # de gamle titler er i samme kontekst — derfor er det her dubletten
        # kan ses, og derfor skal listen stå i svaret her.
        aabne_foer = [str(r.get("title") or "")[:100]
                      for r in items if str(r.get("status") or "") in _AABNE]
        if key:
            existing = next((r for r in items if r.get("finding_key") == key), None)
            if existing:
                return {"status": "ok", "side_task_id": existing["side_task_id"],
                        "title": existing.get("title", ""), "deduplicated": True,
                        "aabne_foer": aabne_foer, "aabne_antal": len(aabne_foer),
                        "lager": lager_sti()}
        record = {
            "side_task_id": f"side-{uuid4().hex[:10]}",
            "title": title[:200],
            # (2/12-2026) HELE mandatet gemmes. Projektionen klipper ved
            # LÆSNING (`projektion`), aldrig ved skrivning. Målt 2/12: fem
            # poster stod præcis 12.000 tegn lange, og halen — sikkerhedskrav
            # og acceptkriterier — var væk uden varsel. En kontekstgrænse må
            # ikke blive den eneste tilbageværende kopi af virkeligheden.
            "prompt": prompt,
            "prompt_chars": len(prompt),
            "tldr": tldr[:600] if tldr else "",
            "status": "pending",
            # ``session_id`` bevares for gamle læsere. De eksplicitte felter
            # er lineage-kontrakten for nye dispatchere og observability.
            "session_id": origin_session or "_default",
            "origin_session_id": origin_session,
            "owner_user_id": owner,
            "parent_run_id": parent_run[:160],
            "created_at": datetime.now(UTC).isoformat(),
            # Default `none` preserves the old contract: a side task is a
            # reminder, never an implicit autonomous work order.  Only an
            # explicit mode makes it claimable by the idle dispatcher.
            "autonomy_mode": autonomy,
            "max_minutes": minutes,
            "max_tool_calls": tool_calls,
        }
        if parent:
            record["parent_id"] = parent
        if intake:
            # Intake is DATA, never mandate: the task is registered but may not
            # start until `dispatch_gate` sees a verified authorization.
            record["intake"] = dict(intake)
            record["mandate_required"] = True
            record["content_hash"] = content_hash(title, prompt)
            record["priority"] = str(intake.get("priority") or "normal")
            record["autonomy_mode"] = "none"
        if key:
            record["finding_key"] = key
        if source_run_id:
            record["source_run_id"] = str(source_run_id)[:120]
        if evidence:
            record["evidence"] = str(evidence)[:1000]
        if nb:
            record["not_before"] = nb
            record["snoozed_at"] = datetime.now(UTC).isoformat()
        items.append(record)
        _save_all(items)
    if nb:
        # Vækningen bookes EFTER låsen, med vilje: `schedule_self_wakeup`
        # skriver en anden fil og kalder videre i huset, og `med_laas` bruger
        # `flock`, som IKKE er genindtagelig i samme proces. Et book-kald inde
        # i låsen kunne hænge hele API-processen — og en lås der hænger er
        # værre end en lås der holdes kort.
        vid = _book_vaekning(record)
        if vid:
            with med_laas(_STATE_KEY):
                items = _load_all()
                f = next((x for x in items
                          if x.get("side_task_id") == record["side_task_id"]), None)
                if f is not None and str(f.get("not_before") or "") == nb:
                    f["vaekning_id"] = vid
                    _save_all(items)
    return {"status": "ok", "side_task_id": record["side_task_id"], "title": title,
            "aabne_foer": aabne_foer, "aabne_antal": len(aabne_foer),
            "lager": lager_sti()}


def snooze(side_task_id: str, *, until: str, reason: str = "") -> dict[str, Any]:
    """Udskyd en sideopgave: den må ikke tages op før `until`.

    Bjørn 16/10-2026: «en timer funktionalitet, der lader en sætte en tid eller
    dato for opgaven». Opgaven forbliver ÅBEN og synlig — den markeres som
    sovende, og der bookes en vækning til tidspunktet. Udskydelse er ikke en
    afvisning; `dismissed` er stadig den eneste vej ud af en opgave man ikke vil
    løse, og `completed` den eneste vej ud af en man HAR løst.

    En `activated` opgave afvises: en samtale ER i gang med den, og et
    `not_before` oveni ville være to svar om samme opgave. Sæt den i kø først.
    """
    ts = _fremtid(until)
    if ts is None:
        return {"status": "error",
                "error": ("until skal vaere et ISO-tidsstempel, fx "
                          "2026-10-20T09:00:00+02:00")}
    nu = datetime.now(UTC)
    if ts <= nu:
        return {"status": "error",
                "error": ("until skal ligge i FREMTIDEN — en passeret tid "
                          "udskyder ingenting")}
    iso = ts.astimezone(UTC).isoformat()

    # Læs og afvis FØR noget bookes. En opgave der ikke kan udskydes skal ikke
    # efterlade en vækning vi bagefter skal rydde op i.
    forud = get(side_task_id)
    if forud is None:
        return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}
    if str(forud.get("status") or "") in _TERMINALE:
        return {"status": "error",
                "error": (f"side task {side_task_id} is already {forud.get('status')} "
                          "and cannot be snoozed")}
    if str(forud.get("status") or "") in ACTIVE_STATUSES:
        return {"status": "error",
                "error": ("en igangvaerende opgave kan ikke udskydes — saet den i koe "
                          "foerst (activate_side_task status=queued)")}

    vid = _book_vaekning({**forud, "not_before": iso}, nu=nu)

    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
        old = str((found or {}).get("status") or "")
        fejl = ""
        if found is None:
            fejl = f"unknown side_task_id {side_task_id}"
        elif old in _TERMINALE or old in ACTIVE_STATUSES:
            fejl = f"side task {side_task_id} er nu {old} og kan ikke udskydes"
        if fejl:
            # Tilstanden naaede at skifte mellem laesningen og laasen. Den
            # netop bookede vækning skal ikke staa tilbage og ringe paa doeren
            # for en opgave der er lukket.
            gammel = vid
            vid = ""
        else:
            gammel = str(found.get("vaekning_id") or "")
            found["not_before"] = iso
            found["snoozed_at"] = nu.isoformat()
            found["snooze_reason"] = str(reason).strip()[:500]
            found["updated_at"] = nu.isoformat()
            if vid:
                found["vaekning_id"] = vid
            else:
                found.pop("vaekning_id", None)
            _save_all(items)
    # Annulleringen ligger UDEN for låsen — samme grund som bookingen ovenfor.
    if gammel and gammel != vid:
        _annuller_vaekning_id(gammel)
    if fejl:
        return {"status": "error", "error": fejl}
    return {"status": "ok", "side_task_id": side_task_id,
            "not_before": iso, "vaekning_id": vid}


def vaagn(side_task_id: str, *, reason: str = "") -> dict[str, Any]:
    """Væk en sovende opgave FØR tid: ryd `not_before`, annullér vækningen.

    Modstykket til `snooze`. Uden den ville en udskydelse være en envejsdør
    indtil tiden selv løb ud — og «jeg ombestemte mig» er en helt almindelig
    handling i et opgavesystem. Fejeren gør det samme, men først når tiden ER
    inde; denne gør det med det samme.
    """
    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
        if found is None:
            return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}
        if not sovende(found):
            return {"status": "error",
                    "error": f"side task {side_task_id} is not snoozed"}
        gammel = str(found.get("vaekning_id") or "")
        found.pop("not_before", None)
        found.pop("vaekning_id", None)
        found["vaagnet_at"] = datetime.now(UTC).isoformat()
        if reason:
            found["vaagnet_reason"] = str(reason)[:500]
        found["updated_at"] = datetime.now(UTC).isoformat()
        _save_all(items)
    annulleret = _annuller_vaekning_id(gammel) if gammel else False
    return {"status": "ok", "side_task_id": side_task_id,
            "vaekning_annulleret": annulleret}


def list_pending() -> list[dict[str, Any]]:
    return [r for r in _load_all() if r.get("status") == "pending"]


def list_open() -> list[dict[str, Any]]:
    """Alle åbne — ventende, køede og igangværende."""
    return [r for r in _load_all() if r.get("status") in _AABNE]


def list_open_synlige() -> list[dict[str, Any]]:
    """De åbne der IKKE er skjult i chatten — præcis dem kortet viser.

    Bjørn 8/10-2026: «sørg for X'et ikk sletter dem men bare fjerner dem fra
    chatview». Krydset lavede før en TERMINAL ``dismissed``: opgaven var væk
    for altid, og der fandtes ingen vej tilbage (``resolve`` nægter at
    genåbne). Det er for hårdt et tryk til et kryds i et hjørne.

    Skellet er med vilje: ``list_open()`` er sandheden om hvad der ER åbent og
    styrer Jarvis' prompt som huskeliste; denne funktion er hvad der skal VISES
    over samtalen. En skjult opgave er stadig et åbent løfte — den er bare
    ikke i vejen.
    """
    return [r for r in list_open() if not r.get("skjult_i_chat")]


def _iso(value: object) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    except (TypeError, ValueError):  # an unreadable lease timestamp is treated as absent
        return None


def claim_autonomous(*, worker_id: str, lease_minutes: int = 30,
                     now: datetime | None = None) -> dict[str, Any] | None:
    """Atomically lease one explicitly eligible side task.

    Ordinary side tasks have ``autonomy_mode='none'`` and can never enter this
    path.  A manually activated task is also untouched: only an activated task
    carrying an expired autonomous lease may be reclaimed.
    """
    worker = str(worker_id or "").strip()
    if not worker:
        return None
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    lease_for = max(5, min(int(lease_minutes), 120))
    with med_laas(_STATE_KEY):
        items = _load_all()
        candidates: list[dict[str, Any]] = []
        for item in items:
            mode = str(item.get("autonomy_mode") or "none").strip().lower()
            if mode not in {"inspect", "local_write"} or sovende(item, nu=moment):
                continue
            if int(item.get("autonomy_attempts") or 0) >= _AUTONOMY_MAX_ATTEMPTS:
                continue
            retry_at = _iso(item.get("autonomy_retry_after"))
            if retry_at is not None and retry_at > moment:
                continue
            if not dispatch_gate(item, now=moment.timestamp())[0]:
                continue
            status = str(item.get("status") or "")
            if status in {"pending", "queued"}:
                candidates.append(item)
                continue
            lease_until = _iso(item.get("autonomy_lease_until"))
            if (status == "activated" and item.get("autonomy_lease_owner")
                    and lease_until is not None and lease_until <= moment):
                candidates.append(item)
        if not candidates:
            return None
        candidates.sort(key=lambda row: str(row.get("created_at") or ""))
        found = candidates[0]
        found["autonomy_previous_status"] = str(found.get("status") or "pending")
        apply_transition(found, "activated", actor=worker, now=moment)
        found["autonomy_lease_owner"] = worker[:160]
        found["autonomy_lease_until"] = (moment + timedelta(minutes=lease_for)).isoformat()
        found["autonomy_attempts"] = int(found.get("autonomy_attempts") or 0) + 1
        found["updated_at"] = moment.isoformat()
        _save_all(items)
        return dict(found)


def attach_autonomous_session(side_task_id: str, *, worker_id: str,
                              session_id: str, run_id: str = "") -> bool:
    """Bind a born autonomous run and promote ``activated`` to ``running``."""
    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
        if (found is None
                or str(found.get("autonomy_lease_owner") or "") != str(worker_id or "")):
            return False
        found["arbejds_session"] = str(session_id or "")[:160]
        if run_id:
            found["arbejds_run_id"] = str(run_id)[:160]
        apply_transition(found, "running", actor=worker_id)
        found["autonomy_started_at"] = datetime.now(UTC).isoformat()
        _save_all(items)
        return True


def record_run_progress(run_id: str, *, current_step: str = "") -> bool:
    """Copy a run heartbeat onto its side task without changing task state."""
    rid = str(run_id or "").strip()
    if not rid:
        return False
    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if str(r.get("arbejds_run_id") or "") == rid), None)
        if found is None or str(found.get("status") or "") not in ACTIVE_STATUSES:
            return False
        found["last_progress_at"] = datetime.now(UTC).isoformat()
        if current_step:
            found["current_step"] = str(current_step)[:200]
        _save_all(items)
    return True


def reconcile_run(side_task_id: str, *, outcome: str, run_id: str = "",
                  error: str = "") -> bool:
    """Reconcile run exit without ever inferring task completion."""
    result = str(outcome or "").strip().lower()
    current = get(side_task_id)
    if current is None or str(current.get("status") or "") in _TERMINALE:
        return current is not None
    # A user/model transition made before the callback wins. Likewise, a late
    # callback from an older attempt may not settle a newer run.
    if str(current.get("status") or "") not in ACTIVE_STATUSES:
        return True
    linked_run = str(current.get("arbejds_run_id") or "")
    if linked_run and run_id and linked_run != str(run_id):
        return False
    if result == "failed":
        target = "failed"
        reason = f"Run {run_id or '(ukendt)'} fejlede"
        if error:
            reason += f": {str(error)[:500]}"
    elif result == "interrupted":
        target = "paused"
        reason = f"Run {run_id or '(ukendt)'} blev afbrudt"
        if error:
            reason += f": {str(error)[:500]}"
    else:
        target = "paused"
        reason = (f"Run {run_id or '(ukendt)'} sluttede uden at markere opgaven "
                  "completed eller dismissed")
    response = resolve(side_task_id, decision=target, reason=reason,
                       arbejds_run_id=run_id, lukket_af="runtime")
    return str(response.get("status") or "") == "ok"


def kobl_agent(side_task_id: str, *, agent_id: str, assignment_id: str,
               run_id: str = "") -> bool:
    """Bind an open side task to the agent assignment that works on it.

    ``running``, not ``activated``: activated means a conversation is on the
    task, running means work is actually in flight — same distinction
    ``attach_autonomous_session`` makes for born autonomous runs.

    ``assignment_id`` is the key that makes the terminal path able to find the
    task again. Without it the agent finishes and nothing connects the two
    (målt 27/11-2026: side-9ab9b39fb8 stod ``pending`` med ``agent_id: None``
    efter arbejdet var merget, fordi der ikke fandtes nogen kobling).
    """
    sid = str(side_task_id or "").strip()
    aid = str(assignment_id or "").strip()
    if not sid or not aid:
        return False
    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if r.get("side_task_id") == sid), None)
        if found is None or str(found.get("status") or "") in _TERMINALE:
            return False
        if str(found.get("status") or "") not in ACTIVE_STATUSES:
            apply_transition(found, "running", actor="agent")
        found["agent_id"] = str(agent_id or "")[:120]
        found["assignment_id"] = aid[:120]
        if run_id:
            found["arbejds_run_id"] = str(run_id)[:160]
        found["updated_at"] = datetime.now(UTC).isoformat()
        _save_all(items)
    return True


#: Assignment-udfald → side-task-status. ``completed`` bliver bevidst ``paused``:
#: agenten melder «færdig», og det er en påstand, ikke et bevis. Lukning kræver
#: et bevis og er Jarvis' beslutning — ikke barnets egen dom over sit arbejde.
_AGENT_OUTCOME_STATUS: dict[str, str] = {
    "completed": "paused",
    "cancelled": "paused",
    "failed": "failed",
    "timed_out": "failed",
    "declined": "failed",
}


def frigiv_for_assignment(assignment_id: str, *, outcome: str, error: str = "") -> bool:
    """Release the side task bound to a terminal assignment — without closing it.

    The task returns to the open pool so it resurfaces for a closure that
    carries proof. An agent that reports success is not evidence that the task
    is solved; treating its word as one is exactly the silent-success shape
    this system keeps paying for.
    """
    aid = str(assignment_id or "").strip()
    if not aid:
        return False
    current = next((r for r in _load_all()
                    if str(r.get("assignment_id") or "") == aid), None)
    if current is None:
        return False
    sid = str(current.get("side_task_id") or "")
    if not sid or str(current.get("status") or "") in _TERMINALE:
        return False
    if str(current.get("status") or "") not in ACTIVE_STATUSES:
        return False
    udfald = str(outcome or "").strip().lower()
    target = _AGENT_OUTCOME_STATUS.get(udfald, "paused")
    reason = (f"Agent-assignment {aid} sluttede som {udfald or 'ukendt'} — opgaven er "
              "ikke lukket; lukning kræver et bevis")
    if error:
        reason += f": {str(error)[:300]}"
    response = resolve(sid, decision=target, reason=reason,
                       arbejds_run_id=(str(current.get("arbejds_run_id") or "") or None),
                       lukket_af="runtime")
    return str(response.get("status") or "") == "ok"


def release_autonomous_claim(side_task_id: str, *, worker_id: str,
                             reason: str = "", retry_minutes: int = 10) -> bool:
    """Release a lease when no run was born; the task stays durable and open."""
    now = datetime.now(UTC)
    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
        if (found is None
                or str(found.get("autonomy_lease_owner") or "") != str(worker_id or "")
                or str(found.get("status") or "") in _TERMINALE):
            return False
        apply_transition(found, "queued", reason=reason, actor=worker_id)
        found.pop("autonomy_lease_owner", None)
        found.pop("autonomy_lease_until", None)
        found["autonomy_retry_after"] = (
            now + timedelta(minutes=max(1, min(int(retry_minutes), 120)))
        ).isoformat()
        if reason:
            found["autonomy_last_blocked_reason"] = str(reason)[:500]
        _save_all(items)
        return True


def unreported_exhausted_autonomy(*, now: datetime | None = None) -> list[dict[str, Any]]:
    """Tasks whose bounded retries ended without a terminal decision."""
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    exhausted: list[dict[str, Any]] = []
    for item in _load_all():
        if str(item.get("status") or "") not in _AABNE:
            continue
        if str(item.get("autonomy_mode") or "none") == "none":
            continue
        if int(item.get("autonomy_attempts") or 0) < _AUTONOMY_MAX_ATTEMPTS:
            continue
        lease_until = _iso(item.get("autonomy_lease_until"))
        if lease_until is not None and lease_until > moment:
            continue
        if item.get("autonomy_exhausted_reported_at"):
            continue
        exhausted.append(dict(item))
    return exhausted


def mark_autonomy_exhausted_reported(side_task_id: str) -> bool:
    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
        if found is None or str(found.get("status") or "") not in _AABNE:
            return False
        found["autonomy_exhausted_reported_at"] = datetime.now(UTC).isoformat()
        found["updated_at"] = found["autonomy_exhausted_reported_at"]
        _save_all(items)
        return True


def get(side_task_id: str) -> dict[str, Any] | None:
    return next((r for r in _load_all() if r.get("side_task_id") == side_task_id), None)


def fuldt_mandat(side_task_id: str, *, sendt: str = "") -> dict[str, Any]:
    """Det fulde mandat til en agent — og en ærlig melding om hvad der blev gjort.

    ## Hvorfor (2/12-2026)

    `agent_task_facade.derive` sendte `goal` videre som den tekst kalderen gav
    den. `side_task_id` blev kun brugt til idempotens og til `kobl_agent` EFTER
    dispatch — den bar intet indhold. Målt konsekvens: sendte kalderen en
    `projektion()` af mandatet, fik agenten en klippet tekst og havde ingen vej
    til at opdage det. Intet gik tabt i lageret; rækkevidden var bare ikke
    mekanisk.

    ## De fire udfald, og hvorfor de er forskellige

    - `projektion_af_mandatet` — den sendte tekst ER et præfiks af mandatet, så
      den er en klippet projektion af netop denne post. Agenten får hele teksten.
    - `uændret` — den sendte tekst er allerede hele mandatet, eller længere.
      Intet at genforene.
    - `anden_tekst_peger` — den sendte tekst er en ANDEN tekst (fx et
      team-medlems egen opgave). Den må ikke overskrives: kalderens instruks
      vinder, og agenten får i stedet en pegning med mandatets længde.
    - `intet_mandat` — posten findes ikke eller har ingen tekst. Den sendte
      tekst går uændret igennem; en fejlet læsning er ikke en grund til at
      fjerne en instruks.

    `note` er den linje der skal tilføjes til agentens goal. Den er tom når
    der ikke er noget at sige.
    """
    sid = str(side_task_id or "").strip()
    if not sid:
        return {"prompt": sendt, "grund": "intet_mandat", "note": "", "fuld_laengde": 0}
    try:
        post = get(sid)
    except Exception:
        logger.warning("side-opgave %s kunne ikke laeses til mandatopslag", sid, exc_info=True)
        return {"prompt": sendt, "grund": "intet_mandat", "note": "", "fuld_laengde": 0}
    if post is None:
        return {"prompt": sendt, "grund": "intet_mandat", "note": "", "fuld_laengde": 0}
    fuld = str(post.get("prompt") or "")
    if not fuld:
        return {"prompt": sendt, "grund": "intet_mandat", "note": "", "fuld_laengde": 0}

    ufuldstaendig = post.get("mandate_complete") is False
    hale = (
        f"\n\n[Runtime: dette er det FULDE mandat fra sideopgave {sid} "
        f"({len(fuld)} tegn)."
        + (" Mandatet er markeret UFLDSTAENDIGT — halen findes ikke; gæt den ikke."
           if ufuldstaendig else "")
        + "]"
    )

    if not sendt:
        return {"prompt": fuld + hale, "grund": "projektion_af_mandatet",
                "note": "", "fuld_laengde": len(fuld)}
    if len(fuld) <= len(sendt):
        return {"prompt": sendt, "grund": "uaendret", "note": "", "fuld_laengde": len(fuld)}
    if fuld.startswith(sendt):
        return {"prompt": fuld + hale, "grund": "projektion_af_mandatet",
                "note": "", "fuld_laengde": len(fuld)}
    # Kalderen har sendt en anden tekst. Den vinder — men agenten skal vide at
    # der findes et større mandat bag posten.
    note = (
        f"[Runtime: sideopgave {sid} baerer et fuldt mandat paa {len(fuld)} tegn. "
        "Opgaven ovenfor er kalderens instruks; mandatet er den bredere ramme."
        + (" Mandatet er markeret UFLDSTAENDIGT — halen findes ikke; gæt den ikke."
           if ufuldstaendig else "")
        + "]"
    )
    return {"prompt": sendt, "grund": "anden_tekst_peger", "note": note,
            "fuld_laengde": len(fuld)}


def saet_parent(side_task_id: str, parent_id: str = "") -> dict[str, Any]:
    """Sæt (eller fjern, med tom streng) en sideopgaves forælder.

    ``parent_id`` er den ENESTE persisterede relation; børn udledes af den
    (`relations`). Afviser ukendt id, selv-forælder og cyklusser.
    """
    parent = str(parent_id or "").strip()
    with med_laas(_STATE_KEY):
        items = _load_all()
        by_id = {r.get("side_task_id"): r for r in items}
        found = by_id.get(side_task_id)
        if found is None:
            return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}
        if parent:
            if parent not in by_id:
                return {"status": "error", "error": f"unknown parent_id {parent}"}
            node, seen = parent, set()
            while node and node not in seen:
                if node == side_task_id:
                    return {"status": "error", "error": "parent_id would create a cycle"}
                seen.add(node)
                node = str((by_id.get(node) or {}).get("parent_id") or "")
            found["parent_id"] = parent
        else:
            found.pop("parent_id", None)
        _save_all(items)
    return {"status": "ok", "side_task_id": side_task_id, "parent_id": parent}


def relations(side_task_id: str) -> dict[str, Any]:
    """Forælder og børn for én sideopgave. Børn udledes af andres ``parent_id``.

    Poster uden ``parent_id`` (alle gamle) har ingen forælder — ikke en fejl.
    """
    items = _load_all()
    me = next((r for r in items if r.get("side_task_id") == side_task_id), None)
    if me is None:
        return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}

    def _ref(r: dict[str, Any]) -> dict[str, Any]:
        return {"side_task_id": str(r.get("side_task_id") or ""),
                "title": str(r.get("title") or ""),
                "status": str(r.get("status") or ""),
                "owner_user_id": str(r.get("owner_user_id") or "")}

    pid = str(me.get("parent_id") or "")
    parent = next((r for r in items if r.get("side_task_id") == pid), None) if pid else None
    children = [_ref(r) for r in items if str(r.get("parent_id") or "") == side_task_id]
    return {"status": "ok", "side_task_id": side_task_id, "parent_id": pid,
            "parent": _ref(parent) if parent else None, "children": children}


def lager_sti() -> str:
    """Den FYSISKE fil hvor side-opgaverne bor — aldrig en gættet tabel.

    Målt 28/10-2026: et opslag efter side-opgaver i `kv_store` svarede
    «no such table». Det var ikke et manglende lager, men det forkerte: side
    tasks ligger i ``state/side_tasks.json``, ikke i nogen tabel. En korrekt
    skrivning blev derfor læst som en tavs fiasko, og svaret til Bjørn var
    «jeg har ikke adgang» om noget der lå lige for.

    Stien kommer fra `state_store._path`, som er den funktion der FAKTISK
    bestemmer placeringen — ikke en kopi af den.
    """
    return str(_path(_STATE_KEY))


# ── Persistens vs projektion (2/12-2026) ──────────────────────────────
#
# Fire adskilte lag, og de må ikke blandes sammen:
#
#   persistens    — hele mandatet, uklippet. Det bor her.
#   projektion    — budgetstyret visning MED eksplicit markør (`projektion`).
#   aktivering    — `get()` giver altid hele mandatet.
#   præsentation  — titel + tldr; det er hvad indbakken viser.
#
# Loftet nedenfor gælder derfor KUN hvad der vises, aldrig hvad der gemmes.
_PROJEKTION_LOFT: Final[int] = 12000


def projektion(record: dict[str, Any], *, maks: int | None = None) -> dict[str, Any]:
    """Budgetstyret visning af et mandat — aldrig en destruktion.

    Svarer både «er denne visning klippet?» og «findes originalen?». Det er
    hele forskellen på en projektion og et tab: en klippet visning hvis
    original stadig ligger i lageret er legitim; en klippet visning uden
    original er datatab, og den skal siges højt i stedet for at se ud som
    et komplet mandat.

    `persistens_ufuldstaendig` er sand når lagerets egen tekst er kortere
    end `prompt_chars` — altså når tabet er sket ved skrivning (poster fra
    før 2/12-2026). Sådan en hale kan ikke genskabes ved at læse; den skal
    findes i kilden eller markeres som manglende.
    """
    tekst = str(record.get("prompt") or "")
    fuld = int(record.get("prompt_chars") or len(tekst))
    tabt = fuld > len(tekst)
    loft = _PROJEKTION_LOFT if maks is None else max(1, int(maks))
    svar: dict[str, Any] = {
        "fuld_laengde": fuld,
        "persistens_ufuldstaendig": tabt,
        "mandat_fuldstaendigt": bool(record.get("mandate_complete", not tabt)),
        "original": "" if tabt else f"{lager_sti()}#{record.get('side_task_id', '')}",
    }
    if len(tekst) <= loft:
        svar.update({"tekst": tekst, "afkortet": False})
        return svar
    svar.update({"tekst": tekst[:loft], "afkortet": True})
    return svar


def verify_side_task(side_task_id: str) -> dict[str, Any]:
    """Slå en side-opgave op i det lager den faktisk bor i, og sig HVOR.

    Forskellen fra `get()` er tre ting, og de er hele pointen:

    1. **Stien med i svaret.** Uden den kan kalderen ikke se forskel på «ikke
       gemt» og «gemt et andet sted», og det var præcis fejlen 28/10-2026.
    2. **`not_found` skelnes fra `lager_ulaeseligt`.** Et ulæseligt lager er
       «ved ikke», ikke «findes ikke» — ellers melder vi en tavs fiasko om en
       skrivning der gik fint.
    3. **Antallet i lageret.** Er posten væk men filen fuld af andre, er det
       en anden fejl end en tom fil.
    """
    sid = str(side_task_id or "").strip()
    lager = lager_sti()
    if not sid:
        return {"status": "error", "error": "side_task_id er tomt", "lager": lager}
    try:
        poster = _load_all()
    except Exception as exc:  # noqa: BLE001 — «ukendt» maa ikke laeses som «findes ikke»
        logger.warning("side-opgaver: kunne ikke laese lageret: %s", exc)
        return {"status": "error", "error": "lager_ulaeseligt",
                "lager": lager, "details": str(exc)[:200]}
    record = next((r for r in poster if r.get("side_task_id") == sid), None)
    if record is None:
        return {"status": "not_found", "side_task_id": sid, "lager": lager,
                "antal_i_lageret": len(poster)}
    return {"status": "ok", "side_task_id": sid, "lager": lager,
            "antal_i_lageret": len(poster), "record": dict(record)}


def list_alle(*, maks: int = 50) -> list[dict[str, Any]]:
    """ALLE opgaver, nyeste først — også de lukkede.

    Bjørn 3/10-2026: «desk har ikk noget panel der viser opgaver der er
    flagged selv om jeg har trykket dem væk». `/cowork/side-tasks` svarer kun
    med de ÅBNE, så en opgave der blev lukket forsvandt sporløst — og dermed
    kunne man ikke se forskel på «lukket» og «blev den nogensinde gemt?».

    Målt samme dag: alle seks poster i hans fil var terminale, så kortet var
    korrekt tomt — men umuligt at skelne fra tabt data. Det var selve
    symptomet: persistensen VIRKEDE (bevist med to processer), men der var
    ingen visning der kunne vise det.
    """
    poster = sorted(_load_all(), key=lambda r: str(r.get("created_at", "")),
                    reverse=True)
    return poster[:max(1, int(maks))]


_REDIGERBARE_FELTER: Final[frozenset[str]] = frozenset(
    {"title", "prompt", "tldr", "autonomy_mode", "max_minutes", "max_tool_calls",
     "not_before", "path", "behavior", "evidence"}
)

# Hvor mange spor-poster en post bærer. Et loft, så en opgave der rettes igen
# og igen ikke vokser uden grænse.
_MAKS_REDIGERINGER: Final[int] = 20


def opdater(side_task_id: str, **aendringer: Any) -> dict[str, Any]:
    """Redigér en sideopgave der endnu ikke er taget op.

    ## Hvorfor ikke bare overskrive posten

    En opgave der er ``activated`` har et run der læser dens ``prompt`` lige nu.
    Ændrer vi teksten under fødderne på det, ved hverken runnet eller Bjørn
    hvad der faktisk blev kørt — og beviset ved lukning ville pege på en
    instruks der ikke længere findes. Derfor er redigering gated til de
    statusser hvor ingen læser posten endnu: ``pending`` og ``queued``.

    ``queued`` er med vilje inkluderet: den betyder «klar til at blive taget»,
    ikke «taget». Det er præcis det vindue hvor en rettelse stadig er gratis.

    Ukendte feltnavne afvises frem for at blive ignoreret — ellers ville en
    tastefejl se ud som en gemt ændring.

    Returnerer ``status: error`` med en brugbar tekst; kalderen (ruten) løfter
    den til en HTTP-fejl, så Desk kan vise hvorfor.
    """
    ukendte = sorted(set(aendringer) - _REDIGERBARE_FELTER)
    if ukendte:
        return {"status": "error",
                "error": f"kan ikke redigere {', '.join(ukendte)}"}

    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
        if found is None:
            return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}
        status_nu = str(found.get("status") or "")
        if status_nu in _TERMINALE:
            return {"status": "error",
                    "error": f"sideopgaven er allerede {status_nu} og kan ikke redigeres"}
        if status_nu not in ("pending", "queued", "paused", "blocked", "failed"):
            return {"status": "error",
                    "error": ("sideopgaven er i gang og kan ikke redigeres — "
                              "et run læser den lige nu")}

        foer = {k: found.get(k) for k in _REDIGERBARE_FELTER | {"max_minutes", "max_tool_calls"}}

        # Samme validering som `flag`. En redigering må ikke kunne omgå en
        # grænse som oprettelsen håndhæver.
        if "title" in aendringer:
            title = str(aendringer["title"] or "").strip()
            if not title:
                return {"status": "error", "error": "title kan ikke være tom"}
            found["title"] = title[:200]
        if "prompt" in aendringer:
            prompt = str(aendringer["prompt"] or "").strip()
            if not prompt:
                return {"status": "error", "error": "prompt kan ikke være tom"}
            # Samme regel som `flag`: en redigering må ikke være den vej
            # hvor et langt mandat alligevel bliver klippet.
            found["prompt"] = prompt
            found["prompt_chars"] = len(prompt)
        if "tldr" in aendringer:
            found["tldr"] = str(aendringer["tldr"] or "")[:600]
        for _felt, _grense in (("path", 300), ("behavior", 300), ("evidence", 1000)):
            if _felt in aendringer:
                found[_felt] = str(aendringer[_felt] or "").strip()[:_grense]
        if "autonomy_mode" in aendringer:
            autonomy = str(aendringer["autonomy_mode"] or "none").strip().lower()
            if autonomy not in _AUTONOMY_MODES:
                return {"status": "error", "error": "unknown autonomy_mode"}
            found["autonomy_mode"] = autonomy
        if "max_minutes" in aendringer or "max_tool_calls" in aendringer:
            try:
                minutes = max(5, min(int(aendringer.get(
                    "max_minutes", found.get("max_minutes", 20))), 60))
                tool_calls = max(3, min(int(aendringer.get(
                    "max_tool_calls", found.get("max_tool_calls", 12))), 40))
            except (TypeError, ValueError):  # ugyldigt budget er en klientfejl, ikke en krasch
                return {"status": "error", "error": "invalid autonomous budget"}
            found["max_minutes"] = minutes
            found["max_tool_calls"] = tool_calls
        if "not_before" in aendringer:
            raa = str(aendringer["not_before"] or "").strip()
            if not raa:
                found.pop("not_before", None)
            else:
                ts = _fremtid(raa)
                if ts is None:
                    return {"status": "error",
                            "error": ("not_before skal vaere et ISO-tidsstempel, "
                                      "fx 2026-10-20T09:00:00+02:00")}
                # En tid der allerede er passeret udskyder ingenting — samme
                # regel som i `flag`: vi gemmer den ikke som en indstilling
                # der ser ud til at virke uden at gøre noget.
                if ts > datetime.now(UTC):
                    found["not_before"] = ts.astimezone(UTC).isoformat()
                else:
                    found.pop("not_before", None)

        # Spor: kun hvad der FAKTISK ændrede sig. En identisk redigering to
        # gange er derfor en no-op — intet nyt spor, ingen skrivning, ingen fejl.
        diff = {k: {"fra": foer[k], "til": found.get(k)}
                for k in foer if foer[k] != found.get(k)}
        if diff:
            nu = datetime.now(UTC).isoformat()
            found["redigeret_at"] = nu
            spor = list(found.get("redigeringer") or [])
            spor.append({"at": nu, "felter": diff})
            found["redigeringer"] = spor[-_MAKS_REDIGERINGER:]
            _save_all(items)
    return {"status": "ok", "side_task_id": side_task_id,
            "title": found.get("title", ""),
            "autonomy_mode": found.get("autonomy_mode", "none"),
            "aendret": sorted(diff), "uændret": not diff}


def resolve(side_task_id: str, *, decision: str,
            arbejds_session: str | None = None,
            arbejds_run_id: str | None = None,
            lukket_af: str = "", reason: str = "", bevis: str = "") -> dict[str, Any]:
    """Apply one audited lifecycle transition.

    ``completed`` requires evidence; paused/blocked/failed/dismissed require a
    reason. Session and run links make runtime reconciliation possible.
    """
    decision = (decision or "").strip().lower()
    if decision not in _VALID_STATUSES or decision == "pending":
        return {"status": "error", "error": "unknown side-task decision"}
    if decision == "completed" and len(str(bevis or "").strip()) < _MIN_BEVIS:
        return {"status": "error",
                "error": ("completed kræver et bevis: hvad blev der faktisk gjort "
                          f"(mindst {_MIN_BEVIS} tegn). Uden det er lukningen en "
                          "påstand ingen kan efterprøve — kan opgaven ikke løses, "
                          "afvis den i stedet med en grund.")}
    if decision == "dismissed" and not str(reason or "").strip():
        return {"status": "error",
                "error": ("dismissed kræver en grund — en afvisning uden grund "
                          "kan ikke efterprøves")}
    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
        if found is None:
            return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}
        old = str(found.get("status") or "pending")
        if decision in {"queued", "activated", "running"}:
            gate_ok, gate_why = dispatch_gate(found)
            if not gate_ok:
                return {"status": "error", "code": "AWAITING_MANDATE", "error": gate_why}
        transition_error = validate_transition(old, decision, reason=reason)
        if transition_error:
            return {"status": "error", "error": transition_error}
        apply_transition(found, decision, reason=reason, actor=lukket_af)
        if arbejds_session:
            found["arbejds_session"] = str(arbejds_session)
        if arbejds_run_id:
            found["arbejds_run_id"] = str(arbejds_run_id)
        if lukket_af:
            found["lukket_af"] = str(lukket_af)[:60]
        if decision == "dismissed":
            found["dismiss_reason"] = str(reason).strip()[:500]
        if decision == "completed":
            found["bevis"] = str(bevis).strip()[:1000]
        gammel_vaekning = ""
        if decision in _TERMINALE:
            # A closed task must not retain wakeups or worker ownership.
            gammel_vaekning = str(found.get("vaekning_id") or "")
            found.pop("not_before", None)
            found.pop("vaekning_id", None)
            found.pop("autonomy_lease_owner", None)
            found.pop("autonomy_lease_until", None)
            found.pop("autonomy_retry_after", None)
        elif decision in {"paused", "blocked", "failed", "queued"}:
            found.pop("autonomy_lease_owner", None)
            found.pop("autonomy_lease_until", None)
        _save_all(items)
    if gammel_vaekning:
        _annuller_vaekning_id(gammel_vaekning)
    result: dict[str, Any] = {"status": "ok", "side_task_id": side_task_id,
                              "new_status": decision}
    if decision in _TERMINALE:
        result["inbox"] = _luk_indbakke_poster(
            side_task_id, decision,
            bevis=str(bevis or "").strip(), reason=str(reason or "").strip(),
        )
    return result


def _luk_indbakke_poster(side_task_id: str, decision: str, *,
                         bevis: str, reason: str) -> dict[str, Any]:
    """Luk indbakke-poster der handler om DENNE terminale sideopgave.

    Målt 8/11-2026: post 10342 («stadig åben efter 3 autonome forsøg») stod
    `aaben` 3 minutter efter at `side-61032568a1` var lukket med bevis, og
    post 10348 på samme måde. Posten skrives af `_report_exhausted` med
    `kilde_id = background-side-task-<id>`, men intet i lukke-stien kendte
    den — så indbakken blev ved med at sige «stadig åben» om færdigt arbejde.

    Der kan være flere poster pr. sideopgave: en lukket post får en ny
    generation (`background-side-task-<id>-<generation>`, se
    `report_background_outcome`). Derfor lukkes både det nøjagtige id og alle
    `<id>-…`-poster, men kun dem der stadig er åbne.

    En sovende sideopgave har desuden en gateway-post med id
    `vaek-side-opgave:<id>`. Den har med vilje ingen chat-adresse og kan derfor
    ikke forbruges af idle-wakeren. Når opgaven er terminal, er den post også
    afgjort og lukkes her; andre sideopgavers wakeup-poster røres ikke.

    Lukningen går gennem `db_inbox.afgoer` (den samme som `inbox_state` bruger),
    og `afgjort_grund` peger på beviset/grunden. Fejl SLUGES IKKE: de returneres
    i `fejl` og logges, for en post der ikke kan lukkes er en post der bliver
    ved med at lyve. Sideopgavens egen lukning står fast — den er allerede gemt.
    """
    out: dict[str, Any] = {"lukket": [], "fejl": []}
    try:
        from core.runtime import db_inbox
        from core.services import background_attention
        from core.services.wake_gateway import vaekning_kilde_id

        owner = background_attention._owner_user_id()
        if not owner:
            out["fejl"].append("ingen ejer — indbakke-poster kunne ikke slås op")
            logger.error("side_task %s lukket, men ejer mangler: indbakke-poster urørt",
                         side_task_id)
            return out
        background_prefix = f"background-side-task-{side_task_id}"
        wakeup_id = vaekning_kilde_id(f"side-opgave:{side_task_id}")
        if decision == "completed":
            ny_status = db_inbox.STATUS_DONE
            grund = f"sideopgave {side_task_id} lukket med bevis: {bevis}"[:500]
        else:
            ny_status = db_inbox.STATUS_DROP
            grund = f"sideopgave {side_task_id} afvist: {reason}"[:500]
        for post in db_inbox.liste(bruger_id=owner, kun_aabne=True, maks=5000):
            kilde_id = str(post.get("kilde_id") or "")
            kildetype = str(post.get("kildetype") or "")
            er_background = (
                kildetype == "background_attention"
                and (kilde_id == background_prefix
                     or kilde_id.startswith(background_prefix + "-"))
            )
            er_wakeup = kildetype == "vaekning" and kilde_id == wakeup_id
            if not er_background and not er_wakeup:
                continue
            r = db_inbox.afgoer(bruger_id=owner, kilde_id=kilde_id,
                                ny_status=ny_status, grund=grund)
            if r.get("status") in {"ok", "allerede"}:
                out["lukket"].append(kilde_id)
            else:
                out["fejl"].append(f"{kilde_id}: {r.get('error') or r.get('status')}")
    except Exception as exc:
        out["fejl"].append(f"{type(exc).__name__}: {exc}")
    if out["fejl"]:
        logger.error("side_task %s: indbakke-poster kunne ikke lukkes: %s",
                     side_task_id, out["fejl"])
    return out


def saet_skjult(side_task_id: str, *, skjult: bool = True) -> dict[str, Any]:
    """Vis eller skjul en ÅBEN opgave i chatkortet. Rører ikke dens status.

    Det er den bløde modsætning til ``resolve(..., 'dismissed')``: skjult er
    reversibelt, dismissed er det ikke. Bjørn 8/10-2026 bad om netop den
    forskel — krydset skal fjerne opgaven fra chatten, ikke afskrive den.

    En TERMINAL opgave afvises. Den vises ikke i kortet i forvejen, så et flag
    på den ville være en løgn om hvorfor den er væk: den er lukket, ikke skjult.
    """
    with med_laas(_STATE_KEY):
        items = _load_all()
        found = next((r for r in items if r.get("side_task_id") == side_task_id), None)
        if found is None:
            return {"status": "error", "error": f"unknown side_task_id {side_task_id}"}
        old = str(found.get("status") or "")
        if old in _TERMINALE:
            return {"status": "error",
                    "error": f"side task {side_task_id} is already {old} and cannot be hidden"}
        if skjult:
            found["skjult_i_chat"] = True
        else:
            found.pop("skjult_i_chat", None)
        found["updated_at"] = datetime.now(UTC).isoformat()
        _save_all(items)
    return {"status": "ok", "side_task_id": side_task_id, "skjult_i_chat": bool(skjult)}


def arbejds_session_for(session_id: str) -> dict[str, Any] | None:
    """Den ÅBNE side-opgave denne samtale blev startet for — eller ``None``.

    ## Hvorfor den findes

    Bjørn 3/10-2026: «op til trods løste han opgave og så måtte jeg minde ham
    om at markere den flaggede opgave færdig».

    Målt: desk starter opgaven i en NY samtale (`startSideOpgave` → ny session
    → `sendLoesrevet`) og sætter status til `activated`. Men den nye sessions
    id blev aldrig gemt på opgaven, så INTET kunne bagefter vide at den samtale
    hørte til opgave X. Dermed kunne hverken runtimen eller Jarvis selv lukke
    den — den stod som «(i gang)» i prompten indtil et menneske greb ind.

    Det er samme blokerede ligevægt som indbakke-spec'ens §2: en tilstand uden
    nogen der lukker den. Linket her er leddet der manglede.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return None
    for r in _load_all():
        if (r.get("status") in ACTIVE_STATUSES
                # En SOVENDE opgave er ikke denne samtales arbejde (16/10-2026).
                # Uden leddet ville lukke-instruksen stå i en samtale der ikke
                # må tage opgaven op endnu — og bede om en lukning af arbejde
                # der ikke er begyndt.
                and not sovende(r)
                and str(r.get("arbejds_session") or "") == sid):
            return r
    return None


def side_tasks_prompt_section(session_id: str | None = None) -> str | None:
    """Listen over åbne side-opgaver — og en eksplicit lukke-instruks når
    DENNE samtale er den der løser én af dem.

    Bjørn 3/10-2026: «måtte jeg minde ham om at markere den flaggede opgave
    færdig». Listen viste opgaven som «(i gang)», men intet sagde hvis ansvar
    det var at lukke den, eller at netop denne samtale VAR arbejdet. En liste
    uden et ansvar bliver stående.

    `session_id` er valgfri, så gamle kaldere ikke brækker — men uden den kan
    afsnittet ikke sige hvilken opgave turen hører til.
    """
    aabne = list_open()
    if not aabne:
        return None
    mit = arbejds_session_for(str(session_id or "")) if session_id else None
    aabne.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
    bullets = []
    for r in aabne[:_MAX_SHOWN]:
        # HELE id'et: Jarvis skal kunne afslutte opgaven med præcis det id han
        # ser. Et afkortet id (før: de sidste 10 tegn) kan han ikke bruge.
        sid = str(r.get("side_task_id", ""))
        title = _kort(str(r.get("title", "")), 70)
        # Kun et STIKORD af tldr'en (3/10-2026). Bjørn: «noget forurener
        # side-opgave sessionen … det er samme opgave han laver i en anden
        # session med mig». Målt samme dag stod der 240 tegn med
        # fremgangsmåden i — «Fixet er tre dele: stop aesthetic-daemonens
        # spam, flyt udgangen til send_session_notificati» — afkortet
        # midt i et ord. Det er ikke et flag, det er en arbejdsordre, og den
        # stod i HVER sessions prompt. Opgavens fulde tekst hører i den
        # samtale der løser den, ikke i alle de andre.
        tldr = _kort(str(r.get("tldr", "")).strip(), 70)
        suffix = f" — {tldr}" if tldr else ""
        # Timeren (16/10-2026): en sovende opgave er stadig ÅBEN — den skal ses,
        # men den må ikke læses som noget der skal tages nu. Tiden kommer fra
        # `sove_tekst`, så formateringen ikke findes i to kopier.
        sove = sove_tekst(r)
        status_tags = {
            "activated": "starter", "running": "i gang", "queued": "i kø",
            "paused": "pauset", "blocked": "blokeret", "failed": "fejlet",
        }
        tag = (f" ({sove})" if sove
               else f" ({status_tags[r.get('status')]})" if r.get("status") in status_tags
               else "")
        alder = _age_label(r.get("created_at"))
        alder_tag = f" ({alder})" if alder else ""
        bullets.append(f"  [{sid}]{tag} {title}{suffix}{alder_tag}")
    extra = f"  (+{len(aabne) - _MAX_SHOWN} mere)" if len(aabne) > _MAX_SHOWN else ""
    # Mærkningen. Tre egenskaber, som i `visible_run_guard_notices`: hvad
    # listen ER, hvad den IKKE er, og et eksplicit forbud mod den forkerte
    # læsning. Uden det sidste blev en flagget opgave læst som en opgave at
    # gå i gang med — i enhver samtale den stod i.
    afsnit = (
        f"Flaggede side-tasks (deferred) — {len(aabne)} AABNE. En HUSKELISTE, ikke opgaver du er "
        "sat til. Ingen af dem er bedt om i denne samtale, og du må IKKE "
        "begynde paa en af dem her. Er en af dem arbejdet i netop denne "
        "samtale, staar det udtrykkeligt nedenfor.\n"
        + "\n".join(bullets) + extra
    )
    if mit is not None:
        # Lukke-instruksen. Den staar KUN i den samtale opgaven blev startet
        # for, saa den ikke bliver stoej i alle andre ture.
        afsnit += (
            f"\n\nDENNE samtale er arbejdet paa [{mit.get('side_task_id')}] "
            f"«{mit.get('title')}». Naar den er loest, skal DU lukke den:\n"
            "  dismiss_side_task(side_task_id=\"" + str(mit.get("side_task_id")) + "\", "
            "decision=\"completed\", bevis=\"<hvad du faktisk gjorde>\")\n"
            "Uden et bevis AFVISES lukningen: «completed» er en paastand, og den "
            "skal kunne efterproeves bagefter. Kan den ikke loeses, saa AFVIS den "
            "med en grund (decision=\"dismissed\", reason=\"...\") i stedet for at "
            "lade den staa aaben. "
            "Ingen anden lukker den for dig."
        )
    return afsnit


def _exec_flag_side_task(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.session_context_resolve import aktiv_session_id, aktivt_run_id
    session_id = str(args.get("session_id") or aktiv_session_id("") or "")
    # Fælles felter til begge grene (budget + not_before): finding-grenen tabte
    # dem tavst (4/11 budget, 27/11-2026 not_before).
    budget = {"autonomy_mode": str(args.get("autonomy_mode") or "none"),
              "max_minutes": args.get("max_minutes") or 20,
              "max_tool_calls": args.get("max_tool_calls") or 12,
              "not_before": str(args.get("not_before") or "")}
    if args.get("finding_kind"):
        from core.services.run_finding_accounting import record_finding
        return record_finding(
            kind=str(args.get("finding_kind") or ""),
            disposition=str(args.get("disposition") or "side_task"),
            path=str(args.get("path") or ""),
            behavior=str(args.get("behavior") or ""),
            evidence=str(args.get("evidence") or ""),
            title=str(args.get("title") or ""),
            next_step=str(args.get("prompt") or ""),
            reason=str(args.get("reason") or ""),
            run_id=str(aktivt_run_id("") or ""), session_id=session_id,
            finding_key=str(args.get("finding_key") or ""),
            existing_side_task_id=str(args.get("existing_side_task_id") or ""),
            **budget,
        )
    return flag(
        title=str(args.get("title") or ""),
        prompt=str(args.get("prompt") or ""),
        tldr=str(args.get("tldr") or ""),
        session_id=session_id,
        finding_key=str(args.get("finding_key") or ""),
        evidence=str(args.get("evidence") or ""),
        **budget,
    )


def _exec_list_side_tasks(_args: dict[str, Any]) -> dict[str, Any]:
    items = list_open()
    return {"status": "ok", "side_tasks": items, "count": len(items)}


def _exec_dismiss_side_task(args: dict[str, Any]) -> dict[str, Any]:
    # `decision` er valgfri, så gamle kald uden den stadig betyder «drop den».
    # Med decision=completed kan Jarvis afslutte en opgave han har LAVET, uden
    # et nyt værktøj i det store register (simple_tools.py er over grænsen).
    decision = str(args.get("decision") or "dismissed").strip().lower()
    if decision not in _TERMINALE:
        return {"status": "error", "error": "decision must be 'completed' or 'dismissed'"}
    return resolve(str(args.get("side_task_id") or ""), decision=decision,
                   bevis=str(args.get("bevis") or ""),
                   reason=str(args.get("reason") or ""))


def _exec_activate_side_task(args: dict[str, Any]) -> dict[str, Any]:
    from core.services.session_context_resolve import aktiv_session_id, aktivt_run_id
    decision = str(args.get("status") or "running").strip().lower()
    if decision not in {"queued", "activated", "running", "paused", "blocked", "failed"}:
        return {"status": "error", "error": "unknown open side-task status"}
    return resolve(str(args.get("side_task_id") or ""), decision=decision,
                   arbejds_session=(str(args.get("session_id") or aktiv_session_id("") or "") or None)
                   if decision in ACTIVE_STATUSES else None,
                   arbejds_run_id=(str(args.get("run_id") or aktivt_run_id("") or "") or None)
                   if decision in ACTIVE_STATUSES else None,
                   reason=str(args.get("reason") or ""),
                   lukket_af="jarvis")


def _exec_update_side_task(args: dict[str, Any]) -> dict[str, Any]:
    """Ret en åben sideopgave på plads — id og finding_key bevares.

    Ingen mode-gate her: tilgængeligheden i chat og code afgøres kun af
    scope-listerne i tool_scoping (samme som flag/dismiss). Redigering er ikke
    farligere end oprettelse, og at tvinge dismiss+ny tabte historik.
    """
    felter = {k: v for k, v in args.items() if k in _REDIGERBARE_FELTER
              or k in ("max_minutes", "max_tool_calls")}
    if not felter:
        return {"status": "error", "error": "ingen felter at rette"}
    return opdater(str(args.get("side_task_id") or ""), **felter)


def _exec_snooze_side_task(args: dict[str, Any]) -> dict[str, Any]:
    """Udskyd en sideopgave til et tidspunkt (16/10-2026).

    Adskilt fra `activate_side_task` med vilje: en udskydelse er ikke en status.
    Opgaven er stadig `pending`/`queued` — den har bare en tid før den må tages
    op, og den tid er et FELT, ikke en tilstand.
    """
    return snooze(
        str(args.get("side_task_id") or ""),
        until=str(args.get("until") or ""),
        reason=str(args.get("reason") or ""),
    )


def _exec_wake_side_task(args: dict[str, Any]) -> dict[str, Any]:
    """Væk en sovende opgave før tid — modstykket til `snooze`."""
    return vaagn(
        str(args.get("side_task_id") or ""),
        reason=str(args.get("reason") or ""),
    )


SIDE_TASK_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "flag_side_task",
            "description": (
                "Capture a tangential thing-to-do without derailing the current "
                "task. Use this when you notice something during your main work "
                "that should be addressed later. For an unresolved test gap, "
                "set finding_kind='coverage_gap', disposition, path, behavior, "
                "evidence, and a concrete next step in prompt. Record fixed or "
                "declined findings with the same fields and a reason. A new "
                "relevant failing test must be fixed in current work, never "
                "deferred through a side task."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Short imperative phrase, e.g. 'Fix stale README badge'."},
                    "prompt": {"type": "string", "description": "Self-contained instructions; the picker won't have your context."},
                    "tldr": {"type": "string", "description": "Plain-English 1-2 sentence summary for the user."},
                    "session_id": {"type": "string"},
                    "finding_kind": {"type": "string", "enum": ["coverage_gap", "new_test_failure", "preexisting_test_failure", "other"]},
                    "disposition": {"type": "string", "enum": ["side_task", "fixed_now", "existing_side_task", "declined", "blocked"]},
                    "path": {"type": "string"},
                    "behavior": {"type": "string"},
                    "evidence": {"type": "string"},
                    "reason": {"type": "string"},
                    "finding_key": {"type": "string"},
                    "existing_side_task_id": {"type": "string"},
                    "not_before": {"type": "string",
                                   "description": "Optional ISO 8601 timestamp: the task sleeps until then and a self-wakeup is booked for that moment."},
                    "autonomy_mode": {
                        "type": "string", "enum": ["none", "inspect", "local_write"],
                        "description": (
                            "Explicit autonomous eligibility. Default none keeps this a reminder. "
                            "inspect may gather evidence; local_write may use already-approved local write tools."
                        ),
                    },
                    "max_minutes": {"type": "integer", "minimum": 5, "maximum": 60},
                    "max_tool_calls": {"type": "integer", "minimum": 3, "maximum": 40},
                },
                "required": ["title", "prompt"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_side_tasks",
            "description": "List open side-tasks — pending, queued and active — across all sessions.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_side_task",
            "description": (
                "Edit an OPEN side-task in place (fix a title, sharpen the prompt, change "
                "budget/autonomy/not_before) instead of dismiss + flag again — id, "
                "finding_key and history are kept, and the edit is traced in "
                "`redigeringer`. Pass only the fields to change. Refused for closed "
                "(completed/dismissed) tasks and for tasks a run is working on right "
                "now. Same edit twice is a no-op. Status is NOT editable here."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "side_task_id": {"type": "string"},
                    "title": {"type": "string"}, "prompt": {"type": "string"},
                    "tldr": {"type": "string"}, "path": {"type": "string"},
                    "behavior": {"type": "string"}, "evidence": {"type": "string"},
                    "not_before": {"type": "string",
                                   "description": "ISO timestamp; empty string clears it."},
                    "autonomy_mode": {"type": "string"},
                    "max_minutes": {"type": "integer"},
                    "max_tool_calls": {"type": "integer"},
                },
                "required": ["side_task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "dismiss_side_task",
            "description": (
                "Close a flagged side-task. decision='completed' when it has been done "
                "and you can say WHAT was done; decision='dismissed' (default) when the "
                "user said no or it's no longer relevant. Both are REFUSED without their "
                "reason: completed needs `bevis`, dismissed needs `reason`. A closure that "
                "carries no justification is what let a MEMORY section keep claiming "
                "'still open' about work that was already finished. Closed tasks "
                "disappear from the prompt and from Desk and cannot be reopened."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "side_task_id": {"type": "string"},
                    "decision": {"type": "string", "enum": ["completed", "dismissed"],
                                 "description": "completed = done; dismissed = dropped (default)."},
                    "bevis": {"type": "string",
                              "description": "REQUIRED for decision='completed': what was actually done, concretely — commit, file, or measured result."},
                    "reason": {"type": "string",
                               "description": "REQUIRED for decision='dismissed': why the task will not be solved."},
                },
                "required": ["side_task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "activate_side_task",
            "description": (
                "Update an open side-task lifecycle. Use running immediately when work "
                "actually begins; paused, blocked and failed REQUIRE a concrete reason. "
                "queued releases active ownership. Include session_id and run_id for active work."
            ),
            "parameters": {
                "type": "object",
                "properties": {"side_task_id": {"type": "string"},
                               "status": {"type": "string", "enum": ["queued", "activated", "running", "paused", "blocked", "failed"]},
                               "session_id": {"type": "string"}, "run_id": {"type": "string"},
                               "reason": {"type": "string", "description": "Required for paused, blocked and failed."}},
                "required": ["side_task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "snooze_side_task",
            "description": (
                "Postpone a flagged side-task until a future time: it stays OPEN "
                "and visible, is marked as sleeping, and a self-wakeup is booked "
                "for `until` so you are actually reminded. Use for 'not before "
                "Tuesday', 'after the deploy'. An `activated` task cannot be "
                "snoozed — queue it first. `until` must be an ISO timestamp in the "
                "FUTURE. Snoozing is NOT a dismissal: use dismiss_side_task when "
                "the task will not be solved at all."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "side_task_id": {"type": "string"},
                    "until": {"type": "string",
                              "description": "ISO 8601 timestamp in the future, e.g. 2026-10-20T09:00:00+02:00."},
                    "reason": {"type": "string",
                               "description": "Optional: why it is postponed."},
                },
                "required": ["side_task_id", "until"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wake_side_task",
            "description": (
                "Wake a sleeping side-task BEFORE its time — clears `not_before` "
                "and cancels the booked wakeup. Use when the reason for the "
                "postponement no longer holds."
            ),
            "parameters": {
                "type": "object",
                "properties": {"side_task_id": {"type": "string"},
                               "reason": {"type": "string"}},
                "required": ["side_task_id"],
            },
        },
    },
]




#: Efter så lang stilstand flyttes en `activated` opgave tilbage til ventende.
#: Stilstand kan aldrig markere `completed`; den status kræver en eksplicit
#: verificering. Tærsklen er et målbart udgangspunkt, ikke bevis på succes.
STILSTAND_MINUTTER: Final[float] = 30.0


def _minutter_siden(tidsstempel: Any) -> float | None:
    """Minutter siden et ISO-tidsstempel — ``None`` hvis det ikke kan læses.

    Fail mod `None`, altså «ved ikke», frem for 0 eller uendeligt: et
    ulæseligt tidsstempel må hverken udløse en lukning eller blokere en.
    """
    if not tidsstempel:
        return None
    try:
        ts = datetime.fromisoformat(str(tidsstempel))
    except (TypeError, ValueError):  # et ulaeseligt tidsstempel er «ved ikke»,
        # ikke «for laenge siden»: fail-retningen staar i docstringen, og en
        # lukning paa et gaet er uigenkaldelig (`completed` er terminal).
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    sekunder = (datetime.now(UTC) - ts).total_seconds()
    if sekunder < 0:
        return None
    return sekunder / 60.0


def _sidst_aktiv(session_id: str) -> str | None:
    """Hvornår samtalen sidst sagde noget (`chat_sessions.updated_at`).

    Verificeret live 3/10-2026: kolonnen følger den seneste besked præcist i
    alle tre aktive samtaler. Én kolonne, ingen besked-gennemløb — samme stil
    som `session_permission` og `session_view`, og modsat det udfaste
    `get_chat_session` der henter hele historikken for ét metadata-felt.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return None
    try:
        from core.runtime.db import connect
        with connect() as conn:
            r = conn.execute(
                "SELECT updated_at FROM chat_sessions WHERE session_id = ?", (sid,),
            ).fetchone()
        return str(r[0]) if r and r[0] else None
    except Exception:
        logger.warning("side-opgaver: kunne ikke laese aktivitet for %s",
                       sid, exc_info=True)
        return None


def _arbejds_run_aktiv(session_id: str) -> bool:
    """Et langt run må ikke omklassificeres på grund af stille chat-historik."""
    try:
        from core.services.visible_runs import get_active_visible_run
        active = get_active_visible_run() or {}
        return str(active.get("session_id") or "") == session_id
    except Exception:
        logger.warning("side-opgaver: kunne ikke laese aktivt run", exc_info=True)
        return True  # usikkerhed må ikke flytte en aktiv opgave tilbage


#: Assignmentets terminale statusser. Samme sæt som
#: `db_agent_contract.ASSIGNMENT_TERMINAL`; gentaget her fordi importen ville
#: trække DB-laget ind i en modul-load der også bruges af tests uden DB.
_ASSIGNMENT_TERMINAL: Final[frozenset[str]] = frozenset(
    {"completed", "failed", "cancelled", "timed_out", "declined"})


def _assignment_status(assignment_id: str, owner_user_id: str) -> str | None:
    """Slå assignmentets status op. `None` = ved ikke (læsningen fejlede).

    «Ved ikke» må ikke betyde «dødt»: fejeren flytter kun på et bevis, og en
    flytning er uigenkaldelig. Ejeren følger med, så opslaget ikke kan ramme
    en anden brugers assignment.
    """
    try:
        from core.runtime import db_agent_contract as _dac
        row = _dac.get_assignment(assignment_id=assignment_id,
                                  owner_user_id=owner_user_id)
        if row is None:
            return None
        return str(row.get("status") or "").strip() or None
    except Exception:
        logger.warning("side-opgaver: kunne ikke laese assignment %s",
                       assignment_id, exc_info=True)
        return None


def fej_faerdige(*, stilstand_minutter: float | None = None) -> dict[str, Any]:
    """Flyt forladte `activated` opgaver tilbage til `pending`.

    ## Hvorfor en fejer og ikke en overgang ved runnets slutning

    En opgave kan tage flere runs. Det første afsluttede run er ikke bevis
    for at hele sideopgaven er færdig.

    Stilstand er ikke bevis for at arbejdet er udført eller verificeret.
    `completed` er terminal og sættes kun eksplicit. Når en arbejdssamtale
    har ligget stille, gør vi opgaven ventende igen uden at tabe historikken.

    ## Hvorfor ingen ny daemon

    Huset har 40 daemoner der kun tikker når han har travlt. Fejeren kaldes i
    stedet fra to steder der allerede sker: opstart (som husets andre fejere i
    `app.py`) og hver runs efterbehandling. Den sidste betyder at fejningen
    sker netop når der ER aktivitet, uden at nogen poller.

    `tilbage_til_venter` tæller flyttede opgaver; `lukket` bevares som nul for
    gamle kaldere. `venter` tæller opgaver under tærsklen eller med aktivt run.

    Kaster aldrig: en fejer må ikke kunne vælte en opstart eller et run.
    """
    graense = float(stilstand_minutter if stilstand_minutter is not None
                    else STILSTAND_MINUTTER)
    # `agent_doed` initialiseres sammen med de andre tællere: de negative grene
    # i paused-blokken flytter med vilje INTET, og uden nøglen her ville en
    # læser ikke kunne skelne «rørte ingenting» fra «grenen findes ikke».
    svar: dict[str, Any] = {"lukket": 0, "venter": 0, "uden_link": 0, "ids": [],
                            "vaagnet": 0, "booket": 0, "vaagnede_ids": [],
                            "agent_doed": 0}
    try:
        # `list_open()` ligger INDE i try med vilje: fejeren kaldes fra
        # opstarten OG fra hver runs efterbehandling, og en fejer der kaster
        # vaelter begge. Kontrakten er «kaster aldrig», ogsaa naar laesningen
        # selv fejler — `test_fejningen_kaster_ALDRIG` pinner det.
        aabne = list_open()
        for r in aabne:
            if r.get("status") not in ACTIVE_STATUSES:
                continue
            sid = str(r.get("arbejds_session") or "").strip()
            if not sid:
                svar["uden_link"] += 1
                continue
            stille = _minutter_siden(_sidst_aktiv(sid))
            if stille is None:
                # Ved ikke → lad den staa. En opgave maa ikke flyttes paa et gaet.
                svar["venter"] += 1
                continue
            if stille < graense:
                svar["venter"] += 1
                continue
            if _arbejds_run_aktiv(sid):
                svar["venter"] += 1
                continue
            tid = str(r.get("side_task_id") or "")
            with med_laas(_STATE_KEY):
                items = _load_all()
                found = next((x for x in items if x.get("side_task_id") == tid), None)
                if found is None or found.get("status") not in ACTIVE_STATUSES:
                    continue
                apply_transition(found, "pending", reason=f"arbejdssession stille i {int(stille)}min",
                                 actor="runtime:stale-sweep")
                found["stale_at"] = datetime.now(UTC).isoformat()
                found["stale_reason"] = f"arbejdssession stille i {int(stille)}min"
                found.pop("arbejds_session", None)
                found.pop("arbejds_run_id", None)
                _save_all(items)
            svar["ids"].append(tid)
            svar["tilbage_til_venter"] = int(svar.get("tilbage_til_venter") or 0) + 1
            logger.info("side-opgave %s tilbage til ventende — %s stille i %d min",
                        tid, sid, int(stille))

        # ── Paused med et dødt agent-bånd (2/12-2026) ─────────────────────
        #
        # `frigiv_for_assignment` sætter MED VILJE opgaven til `paused` når
        # assignmentet bliver terminalt: agentens egen påstand om succes er
        # ikke bevis, så opgaven må ikke lukkes. Men `paused` står hverken i
        # ACTIVE_STATUSES (så grenen ovenfor springer den over) eller i
        # TERMINAL_STATUSES (så intet lukker den). Målt 2/12-2026: en paused
        # opgave med et dødt assignment ramte INGEN fejer og stod i praksis
        # fast for evigt — den måtte ryddes manuelt tre gange på én dag.
        #
        # Grenen lukker den IKKE. Den flytter den tilbage til `pending`, så
        # den igen står som en åben opgave der venter på en afgørelse med
        # bevis. Kontrakten «reconcile without ever inferring completion»
        # bevares: et dødt bånd er bevis for at agenten er væk, ikke for at
        # arbejdet er gjort.
        for r in aabne:
            if str(r.get("status") or "") != "paused":
                continue
            aid = str(r.get("assignment_id") or "").strip()
            if not aid:
                # En pause uden et agent-bånd er en menneskelig afgørelse.
                # Den må fejeren ikke røre.
                continue
            tid = str(r.get("side_task_id") or "")
            status = _assignment_status(aid, str(r.get("owner_user_id") or ""))
            if status is None:
                # Ved ikke → lad den stå. En flytning på et gæt er uigenkaldelig.
                svar["venter"] += 1
                continue
            if status not in _ASSIGNMENT_TERMINAL:
                svar["venter"] += 1
                continue
            with med_laas(_STATE_KEY):
                items = _load_all()
                found = next((x for x in items if x.get("side_task_id") == tid), None)
                if found is None or str(found.get("status") or "") != "paused":
                    continue
                if str(found.get("assignment_id") or "").strip() != aid:
                    continue  # et nyt bånd er koblet på imens
                apply_transition(
                    found, "pending",
                    reason=f"agent-assignment {aid} er {status} — review mangler",
                    actor="runtime:stale-sweep")
                found["stale_at"] = datetime.now(UTC).isoformat()
                found["stale_reason"] = f"agent-assignment {aid} sluttede som {status}"
                _save_all(items)
            svar["ids"].append(tid)
            svar["agent_doed"] = int(svar.get("agent_doed") or 0) + 1
            logger.info("side-opgave %s tilbage til ventende — assignment %s er %s",
                        tid, aid, status)

        # ── Timeren (16/10-2026) ──────────────────────────────────────────
        #
        # Samme fejer, fordi det er samme spørgsmål: hvad skal der ske med en
        # opgave hvis tid er inde? `not_before` er SANDHEDEN — vækningen er kun
        # måden at blive mindet på. Derfor to led, og det FØRSTE virker selv om
        # vækningen aldrig fyrer.
        nu = datetime.now(UTC)
        ventende: set[str] | None = None
        for r in aabne:
            nb = _fremtid(r.get("not_before"))
            if nb is None:
                continue
            tid = str(r.get("side_task_id") or "")
            if nb <= nu:
                # Tiden er inde. Vækningen kan være fyret, sprunget over eller
                # aldrig booket — feltet ryddes her, så opgaven står vågen i
                # næste prompt uanset hvad der skete med vækningen. Uden dette
                # led ville ÉN tabt vækning efterlade opgaven sovende for evigt.
                with med_laas(_STATE_KEY):
                    items = _load_all()
                    f = next((x for x in items if x.get("side_task_id") == tid), None)
                    if f is None:
                        continue
                    f_nb = _fremtid(f.get("not_before"))
                    if f_nb is None or f_nb > nu:
                        continue  # ryddet eller udskudt igen imens
                    f.pop("not_before", None)
                    f.pop("vaekning_id", None)
                    f["vaagnet_at"] = nu.isoformat()
                    f["updated_at"] = nu.isoformat()
                    _save_all(items)
                svar["vaagnede_ids"].append(tid)
                svar["vaagnet"] = int(svar.get("vaagnet") or 0) + 1
                logger.info("side-opgave %s vaagnet — not_before passeret", tid)
                continue
            # Sover stadig. Står der en vækning på den? Gør der ikke, og er
            # tiden inden for vækningens rækkevidde, bookes den her — det er
            # sådan en udskydelse længere end 24 timer alligevel bliver mindet
            # om. `_ventende_vaekning_ids` svarer None når den IKKE kunne læses;
            # så booker vi ikke, for vi ville ikke kunne se at der allerede står
            # én, og hver fejning ville lægge et led til.
            if str(r.get("vaekning_id") or ""):
                if ventende is None:
                    ventende = _ventende_vaekning_ids()
                if ventende is None or str(r.get("vaekning_id")) in ventende:
                    svar["venter"] += 1
                    continue
            vid = _book_vaekning(r, nu=nu)
            if not vid:
                svar["venter"] += 1
                continue
            with med_laas(_STATE_KEY):
                items = _load_all()
                f = next((x for x in items if x.get("side_task_id") == tid), None)
                if f is None or not f.get("not_before"):
                    continue
                f["vaekning_id"] = vid
                _save_all(items)
            svar["booket"] = int(svar.get("booket") or 0) + 1
    except Exception:
        logger.warning("side-opgave-fejning fejlede", exc_info=True)
    return svar
