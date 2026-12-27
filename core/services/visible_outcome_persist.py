"""Durable visible-run start and outcome projections."""
from __future__ import annotations

from core.services import visible_runs_outcomes as _o


def _lifecycle_only(run, member) -> bool:
    """A disabled member preview must not erase the autonomous run's lifecycle."""
    from core.services import chat_crypto

    return bool(getattr(run, "autonomous", False) and member
                and member.startswith(chat_crypto._CANONICAL_KEY)
                and not chat_crypto.canonical_v2_writes_enabled())


def persist_visible_run_start(run: "_o._vr.VisibleRun") -> None:
    """Skriv en ``running``-række i ``visible_runs`` i det øjeblik runnet starter.

    Baggrund (målt 12/9-2026): rækken blev KUN skrevet ved afslutning
    (``_persist_visible_run_outcome`` kræver ``finished_at``). Et run hvis
    daemon-tråd blev dræbt af en genstart efterlod derfor INTET spor — hverken
    i ``visible_runs`` eller i in-flight-trackeren. Wakeup-dispatcheren satte
    ``dispatched: True`` (fordi tråden startede), men der kom aldrig et svar, og
    ingen kunne se at et run havde været i gang. Spørgsmålet «fyret den?» kunne
    kun besvares ved at grave i event-loggen i hånden.

    ``finished_at=''`` er den eksisterende idiom i denne fil for «ikke
    afsluttet» — ``run_er_terminal`` læser netop ``bool(finished_at)``, så en
    igangværende række tæller korrekt som ikke-terminal. Ved normal afslutning
    overskriver ``_persist_visible_run_outcome`` rækken (ON CONFLICT); ved død
    stempler ``stamp_visible_run_interrupted`` den. Self-safe: kaster aldrig.
    """
    rid = str(getattr(run, "run_id", "") or "")
    if not rid:
        return
    from core.services.visible_preview_crypto import member_for_run, protect_preview
    member = member_for_run(run)
    profil_navn, profil_hash, profil_version = _o._profil_for_raekken(run)
    try:
        preview = "" if _lifecycle_only(run, member) else protect_preview(
            _o._preview_text(getattr(run, "user_message", "") or ""), member)
        with _o.connect() as conn:
            _o._sikr_profil_kolonner(conn)
            conn.execute(
                """
                INSERT INTO visible_runs (
                    run_id, lane, provider, model, status,
                    started_at, finished_at, text_preview, error, capability_id,
                    profile_name, profile_hash, profile_schema_version, user_id,
                    tool_scope, session_id, user_message_preview
                )
                VALUES (?, ?, ?, ?, 'running', ?, '', ?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO NOTHING
                """,
                (
                    rid,
                    str(getattr(run, "lane", "") or ""),
                    str(getattr(run, "provider", "") or ""),
                    str(getattr(run, "model", "") or ""),
                    _o.datetime.now(_o.UTC).isoformat(),
                    preview,
                    profil_navn, profil_hash, profil_version,
                    str(getattr(run, "user_id", "") or ""),
                    str(getattr(run, "tool_scope", "") or ""),
                    str(getattr(run, "session_id", "") or ""),
                    preview,
                ),
            )
    except Exception:
        _o.logger.debug("kunne ikke skrive start-raekken for %s", rid, exc_info=True)



def _persist_visible_run_outcome(
    run: "_o._vr.VisibleRun",
    *,
    status: str,
    finished_at: str,
    text_preview: str | None = None,
    error: str | None = None,
    no_model_call: bool = False,
) -> None:
    controller = _o._vr.get_visible_run_controller(run.run_id)
    shared = _o._vr._get_visible_run_control(run.run_id)
    started_at = controller.started_at if controller else shared.get("started_at")
    capability_id = controller.last_capability_id if controller else shared.get("capability_id")
    user_message_preview = controller.user_message_preview if controller else shared.get("current_user_message_preview")
    from core.services.visible_preview_crypto import (
        member_for_run, preview_til_skrivning, protect_preview,
    )
    bounded_error = preview_til_skrivning(error, _o._vr._bounded_error)
    text_preview = preview_til_skrivning(text_preview, lambda t: t)
    work_preview = text_preview or bounded_error
    member = member_for_run(run)
    lifecycle_only = _lifecycle_only(run, member)
    if lifecycle_only:
        # Keep the existing member write gate. No fallback plaintext, private
        # projections or cognitive dispatch for a run without storable content.
        stored_user_preview = ""
        stored_work_preview = stored_text_preview = stored_error = None
    else:
        stored_user_preview = protect_preview(user_message_preview, member) or ""
        stored_work_preview = protect_preview(work_preview, member)
        stored_text_preview = protect_preview(text_preview, member)
        stored_error = protect_preview(bounded_error, member)
    work_id = f"visible-work:{run.run_id}"
    note_id = f"visible-work-note:{run.run_id}"
    with _o.connect() as conn:
        conn.execute(
            """
            INSERT INTO visible_runs (
                run_id, lane, provider, model, status,
                started_at, finished_at, text_preview, error, capability_id, user_id,
                tool_scope, session_id, user_message_preview
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                lane=excluded.lane,
                provider=excluded.provider,
                model=excluded.model,
                status=excluded.status,
                started_at=excluded.started_at,
                finished_at=excluded.finished_at,
                text_preview=excluded.text_preview,
                error=excluded.error,
                capability_id=excluded.capability_id,
                user_id=excluded.user_id,
                tool_scope=excluded.tool_scope,
                session_id=excluded.session_id,
                user_message_preview=excluded.user_message_preview
            """,
            (
                run.run_id,
                run.lane,
                run.provider,
                run.model,
                status,
                started_at,
                finished_at,
                stored_text_preview,
                stored_error,
                capability_id,
                str(getattr(run, "user_id", "") or ""),
                str(getattr(run, "tool_scope", "") or ""),
                str(getattr(run, "session_id", "") or ""),
                stored_user_preview,
            ),
        )
        conn.execute(
            """
            INSERT INTO visible_work_units (
                work_id, run_id, status, lane, provider, model,
                started_at, finished_at, user_message_preview, capability_id, work_preview
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                work_id=excluded.work_id,
                status=excluded.status,
                lane=excluded.lane,
                provider=excluded.provider,
                model=excluded.model,
                started_at=excluded.started_at,
                finished_at=excluded.finished_at,
                user_message_preview=excluded.user_message_preview,
                capability_id=excluded.capability_id,
                work_preview=excluded.work_preview
            """,
            (
                work_id,
                run.run_id,
                status,
                run.lane,
                run.provider,
                run.model,
                started_at,
                finished_at,
                stored_user_preview,
                capability_id,
                stored_work_preview,
            ),
        )
        conn.execute(
            """
            INSERT INTO visible_work_notes (
                note_id, work_id, run_id, status, lane, provider, model,
                user_message_preview, capability_id, work_preview,
                projection_source, created_at, finished_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                note_id=excluded.note_id,
                work_id=excluded.work_id,
                status=excluded.status,
                lane=excluded.lane,
                provider=excluded.provider,
                model=excluded.model,
                user_message_preview=excluded.user_message_preview,
                capability_id=excluded.capability_id,
                work_preview=excluded.work_preview,
                projection_source=excluded.projection_source,
                created_at=excluded.created_at,
                finished_at=excluded.finished_at
            """,
            (
                note_id,
                work_id,
                run.run_id,
                status,
                run.lane,
                run.provider,
                run.model,
                stored_user_preview,
                capability_id,
                stored_work_preview,
                "visible-selected-work-item",
                started_at or finished_at,
                finished_at,
            ),
        )
        conn.commit()
    # De FAKTUELLE rækker (visible_runs, visible_work_units/notes ovenfor) er
    # skrevet. Resten er narrativ — indre noter, vækst-noter, self-review — og
    # har intet input når kørslen aldrig nåede modellen (14/11-2026).
    if no_model_call or lifecycle_only:
        return
    # ── PER-STAGE LEASE MED FENCING (H1–H5, 7/12-2026) ─────────────────────
    # Det binære claim er erstattet. Det kunne ikke skelne «startet» fra
    # «færdig», og det udløb aldrig — efter et crash stod det sat af en proces
    # der var død, og en ny proces kunne ikke overtage. Nu tages HVER stage for
    # sig med en lease der udløber, og hver skrivning kræver det fencing-token
    # der blev udstedt ved taget. En gammel ejer der vågner igen kan derfor
    # ikke overskrive den nye ejers arbejde — det kan tid alene ikke afgøre.
    #
    # D1 (rev.3): den gamle kode returnerede på et tabt claim FØR
    # stage-tilstanden blev læst, så genoptagelsen kunne præcis ikke nås i det
    # scenarie den blev bygget til. Et tabt claim betyder nu «spring denne
    # stage over», ikke «spring hele kæden over».
    from core.runtime.db_visible import (
        claim_post_run_stage,
        fenced_stages_done,
        mark_post_run_stage_fenced,
        release_post_run_stage,
    )
    _owner = _o._post_run_owner()
    faerdige = fenced_stages_done(run.run_id)

    if "private_layers" not in faerdige:
        _tok = claim_post_run_stage(run.run_id, "private_layers", _owner)
        if _tok:
            try:
                _o.write_private_terminal_layers(
                    run_id=run.run_id,
                    work_id=work_id,
                    status=status,
                    started_at=started_at,
                    finished_at=finished_at,
                    user_message_preview=user_message_preview,
                    work_preview=work_preview,
                    capability_id=capability_id,
                )
                mark_post_run_stage_fenced(run.run_id, "private_layers", _tok)
            except Exception:
                # Frigiv med det samme: næste forsøg skal ikke vente ti
                # minutter på at leasen udløber af sig selv.
                release_post_run_stage(run.run_id, "private_layers", _tok)
                raise

    # --- Cognitive Architecture: fire-and-forget post-run updates ---
    # Stagen stemples FÆRDIG af workeren selv gennem `completion` (H2).
    # Dispatch er ikke completion: `_update_cognitive_systems_async` starter en
    # tråd og returnerer, så at stemple her ville melde færdigt om arbejde der
    # måske aldrig blev gjort. Kaldes callbacket ikke, udløber leasen og en
    # sweep genoptager — det er den sikre retning.
    if "cognitive" in faerdige:
        _o.logger.debug(
            "_persist_visible_run_outcome: %s har allerede kørt cognitive — "
            "springer den over", run.run_id,
        )
        return
    _tok_cognitive = claim_post_run_stage(run.run_id, "cognitive", _owner)
    if not _tok_cognitive:
        _o.logger.debug(
            "_persist_visible_run_outcome: %s — cognitive-stagen er ejet af en "
            "anden proces; springer den over", run.run_id,
        )
        return

    def _cognitive_done(udfald: str = "unknown", _tok: int = _tok_cognitive) -> None:
        """Kvittér cognitive-stagen med det udfald workeren faktisk havde.

        Tre tilstande, ikke to (rettet 7/12-2026 efter GPT-review: «timeout må
        ikke blive dobbeltarbejde»). ``done`` stempler færdig. ``failed``
        FRIGIVER leasen, så næste forsøg kan tage den med det samme — arbejdet
        skete beviseligt ikke. ``unknown`` gør INTET: ventetiden løb ud mens
        producentens tråd stadig kørte, så effekten kan lande om lidt, og en
        frigivelse ville starte en konkurrerende tvilling. Leasen får lov at
        løbe ud; dør processen, udløber den af sig selv.
        """
        if udfald == "done":
            mark_post_run_stage_fenced(run.run_id, "cognitive", _tok)
        elif udfald == "failed":
            release_post_run_stage(run.run_id, "cognitive", _tok)

    _o._vr._update_cognitive_systems_async(
        run_id=run.run_id,
        session_id=run.session_id,
        model=run.model,
        user_message=(user_message_preview or "") if not getattr(run, "autonomous", False) else "",
        assistant_response=work_preview or "",
        outcome_status=status,
        user_id=str(getattr(run, "user_id", "") or ""),
        # The preview above is display text; consent classification needs the
        # whole message. Autonomous runs have no user message at all.
        full_user_message=(
            "" if getattr(run, "autonomous", False) else str(
                getattr(run, "consent_text", None)
                if getattr(run, "consent_text", None) is not None
                else getattr(run, "user_message", "") or ""
            )
        ),
    )


