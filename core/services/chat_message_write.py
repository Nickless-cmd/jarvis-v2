"""Chat message persistence entry point, re-exported by chat_sessions."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import uuid4

#: Run-bindingens tilstande. En uverificeret binding kan ikke modsiges, men den
#: er heller ikke autoritativ: kun «verified» maa senere baere relationel evidens.
RUN_BINDING_VERIFIED = "verified"
RUN_BINDING_CONTRADICTORY = "contradictory"
RUN_BINDING_UNVERIFIED = "unverified"
RUN_BINDING_ABSENT = "absent"


def _ejer_ens(a: str, b: str) -> bool | None:
    """Samme ejer? True/False, None når det ikke kan afgøres.

    Live-DB'en bærer tre stempler for samme ejer (målt 26/12-2026): Discord-id
    (1246415163603816499), kanonisk bruger-id (cec46ec0…) og workspace-navnet
    «bjorn». Rå streng-lighed kalder dem en modstrid; den eksisterende kanoniske
    identitetsmekanisme afgør det. Et workspace-navn er aldrig et alias.
    """
    x, y = str(a or "").strip(), str(b or "").strip()
    if not x or not y:
        return None
    if x == y:
        return True
    try:
        from core.services.inbox_identity import er_samme_ejer

        if er_samme_ejer(x, y):
            return True
        from core.services.routine_migration import (
            canonical_identity_aliases,
            resolve_canonical_identity,
        )

        cx = resolve_canonical_identity(x)
        cy = resolve_canonical_identity(y)
        if cx and cy:
            if cx == cy:
                return True
            return y in canonical_identity_aliases(cx) or x in canonical_identity_aliases(cy)
    except Exception:  # aliasopslag utilgaengeligt → kan ikke afgoeres, aldrig et gaet
        return None
    # Mindst én side er ukendt for den kanoniske resolver: kan ikke afgøres.
    return None


def run_binding_status(conn, run_id: str, session_id: str, user_id: str, workspace_name: str) -> str:
    """Klassificér run-bindingen: verified / contradictory / unverified / absent.

    «verified»      rækken findes, dens ``session_id`` er sat og lig med
                    turnens session, og ejer/workspace stemmer hvor BEGGE sider
                    bærer dem. Autoriteten er run-rækkens egen ``session_id``
                    (skrevet af runtime ved run-start). Ejer/workspace er
                    korroborerende kontroller, ikke forudsætninger: mangler
                    evidensen på én side (tom i rækken eller tom i kaldet),
                    falder kontrollen væk, og verificeringen hviler på
                    session-match alene. «verified» siger derfor kun at runnet
                    hører til sessionen — aldrig at ejerforholdet er bevist.
    «contradictory» rækken findes og peger på en ANDEN session, ejer eller
                    workspace — bindingen afvises.
    «unverified»    rækken findes ikke, skemaet mangler eller opslaget fejler —
                    kan ikke modsiges, men er IKKE autoritativ evidens.
    «absent»        ingen run_id (legitim besked uden run-binding).
    """
    rid = str(run_id or "").strip()
    if not rid:
        return RUN_BINDING_ABSENT
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(visible_runs)")}
        if not cols:
            return RUN_BINDING_UNVERIFIED
        felt = [c for c in ("session_id", "user_id", "workspace_name") if c in cols]
        if not felt:
            return RUN_BINDING_UNVERIFIED
        row = conn.execute(
            f"SELECT {', '.join(felt)} FROM visible_runs WHERE run_id = ? "
            "ORDER BY id DESC LIMIT 1",
            (rid,),
        ).fetchone()
    except Exception:  # ukendt skema/laasefejl → kan ikke modsige, men ikke verificeret
        return RUN_BINDING_UNVERIFIED
    if not row:
        return RUN_BINDING_UNVERIFIED
    data = dict(zip(felt, row))
    rs = str(data.get("session_id") or "").strip()
    if not rs:
        return RUN_BINDING_UNVERIFIED
    if rs != str(session_id or "").strip():
        return RUN_BINDING_CONTRADICTORY
    ru = str(data.get("user_id") or "").strip()
    if ru and user_id:
        samme = _ejer_ens(ru, user_id)
        if samme is False:
            return RUN_BINDING_CONTRADICTORY
        if samme is None:
            return RUN_BINDING_UNVERIFIED
    rw = str(data.get("workspace_name") or "").strip()
    if rw and workspace_name and rw != str(workspace_name or "").strip():
        return RUN_BINDING_CONTRADICTORY
    return RUN_BINDING_VERIFIED


def _verificer_run_binding(conn, run_id: str, session_id: str, user_id: str, workspace_name: str) -> str:
    """Returnér run_id medmindre bindingen er MODSTRIDENDE.

    En modstridende binding (anden session/ejer/workspace) afvises (``""``).
    Ukendt run, manglende skema eller læsefejl er «unverified»: værdien bevares
    som skribentens eksplicitte påstand, men den er ikke autoritativ og må ikke
    senere bære relationel evidens (se ``run_binding_status``).
    """
    rid = str(run_id or "").strip()
    if not rid:
        return ""
    if (
        run_binding_status(conn, rid, session_id, user_id, workspace_name)
        == RUN_BINDING_CONTRADICTORY
    ):
        return ""
    return rid


def insert_prepared_legacy_row(
    conn, *, message_id: str, session_id: str, role: str, content: str,
    user_id: str, workspace_name: str, reasoning_content: str,
    content_json: str | None, created_at: str, encrypted: int, run_id: str,
) -> None:
    """Insert a prepared row on the caller's connection without committing it."""
    from core.services.projection_chat_messages import guard_direct_write

    guard_direct_write(session_id, conn=conn)
    conn.execute(
        "INSERT INTO chat_messages (message_id, session_id, role, content, user_id, "
        "workspace_name, reasoning_content, content_json, created_at, encrypted, run_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (message_id, session_id, role, content, user_id, workspace_name,
         reasoning_content, content_json, created_at, encrypted, run_id),
    )


def append_chat_message(
    *,
    session_id: str,
    role: str,
    content: str,
    created_at: str | None = None,
    tool_name: str | None = None,
    tool_arguments: dict[str, object] | None = None,
    full_content: str | None = None,
    user_id: str | None = None,
    workspace_name: str | None = None,
    reasoning_content: str = "",
    content_json: str | None = None,
    run_id: str | None = None,
) -> dict[str, object]:
    # Resolve compatibility hooks at call time so existing patches/imports of
    # chat_sessions retain their behaviour after the Boy Scout extraction.
    from core.services.chat_sessions import (
        _EXTERNAL_CONTENT_TOOLS, _infer_tool_name_from_content, _navngiv_fra_foerste_besked,
        _normalize_title, _recent_duplicate_user_message, _ryd_komponist_forslag,
        _time_label, connect, encrypt_session_text, logger, skriv_med_genforsoeg,
        build_tool_result_reference, parse_tool_result_reference, save_tool_result,
        json, UTC, datetime, uuid4,
    )
    normalized_session = (session_id or "").strip()
    if not normalized_session:
        raise ValueError("session_id must not be empty")
    normalized_role = (role or "").strip()
    # `approval_request` er UI-historik, ikke samtaletekst: et godkendelses-
    # kort der bliver liggende i transcriptet efter reload. Den er bevidst
    # IKKE en model-rolle — `transcript_sections` springer den over, saa den
    # aldrig naar prompten (se den fil). Samme praecedens som `compact_marker`:
    # en raekke i samme tabel, med en anden rolle.
    if normalized_role not in {
        "user", "assistant", "tool", "compact_marker", "approval_request",
    }:
        raise ValueError(
            "role must be user, assistant, tool, compact_marker, "
            "or approval_request"
        )
    normalized_content = str(content or "").strip()
    if not normalized_content:
        raise ValueError("content must not be empty")

    timestamp = created_at or datetime.now(UTC).isoformat()

    # Cross-client dedup (2026-07-12): sessioner holdes af serveren og DELES på tværs
    # af live-klienter (desk chat/code, mobil-companion, jarvis-code) der mirror/stream
    # til hinanden. Den SAMME brugerbesked kan derfor lande her to gange (mirror/retry)
    # → modellen ser beskeden dobbelt ("jeg fik din besked to gange"). Verificeret i
    # prod: 249 på-hinanden-følgende identiske bruger-dubletter, nogle 3× i træk.
    # Dedup ved konvergens-punktet: hvis den SENESTE besked i sessionen er en IDENTISK
    # brugerbesked inden for vinduet (= intet assistent-svar imellem), er det en dublet
    # → returnér den eksisterende række uden at indsætte igen (og uden at dobbelt-fyre
    # feel-layer-signalerne nedenfor). Fanger IKKE ægte gentagelser: de har et
    # assistent-svar imellem, så seneste besked er 'assistant', ikke 'user'.
    if normalized_role == "user":
        try:
            _dup = _recent_duplicate_user_message(normalized_session, normalized_content, timestamp)
        except Exception:
            _dup = None
        if _dup is not None:
            print(f"[chat] dedup: droppede dublet-brugerbesked session={normalized_session[:20]} "
                  f"len={len(normalized_content)}", flush=True)
            return _dup

        # En ny TUR starter her — og et forslag fra den forrige tur hoerer ikke
        # til denne. Bjoern 7/10-2026: «dine suggested next task skal altid
        # nulstilles i composer naar en ny tur starter, ellers haenger gamle ved
        # over mange beskeder». Det blev maalt samme aften: et forslag skrevet
        # 18:23 laa stadig i basen 3,5 time senere og blev returneret som
        # «aktuelt» efter hver tur, fordi foraeldelses-tjekket kun saa ét svar ad
        # gangen gennem et vindue paa seks raekker.
        #
        # Rydningen hoerer til HER, hvor turen BEGYNDER: det er et faktum og ikke
        # et gaet paa et tidsvindue. Forslaget skrives MENS turen koerer, altsaa
        # efter denne raekke — en frisk tur rammes derfor ikke af sin egen
        # rydning. Fejler den, maa chat-persisteringen ikke maerke det.
        try:
            _ryd_komponist_forslag(normalized_session, normalized_content)
        except Exception:  # en rydning maa ikke kunne vaelte chat-persisteringen
            pass

    # Feel-layer: let incoming user text produce a micro-resonance signal
    # BEFORE meaning-making. Fire-and-forget — never break chat persistence.
    if normalized_role == "user":
        try:
            from core.services.text_resonance import resonate
            resonate(normalized_content, source=f"chat:{normalized_session}")
        except Exception:
            pass
        # Lag 10: structural temperature stream — per-message synchronous
        # signal computation. Fire-and-forget, never block chat persistence.
        try:
            from core.services.user_temperature_engine import run_structural_stream
            run_structural_stream(
                workspace_id=current_workspace_name(),
                message=normalized_content,
                message_at=timestamp,
            )
        except Exception:
            pass
        # emotion-trigger: warmth/playfulness/tenderness from user-message content
        try:
            from core.services.emotion_concepts_channel_triggers import (
                on_channel_message_appended,
            )
            on_channel_message_appended({
                "session_id": normalized_session,
                "message": {"role": "user", "content": normalized_content},
            })
        except Exception:
            pass

    # Relationel varme: den følte kvalitet af relationen (tillid/legesyge/omsorg)
    # blev aldrig fodret — observe_* havde ingen kaldere (målt 7/11-2026), så
    # trust stod på 0.5 for evigt. Autonome sessioner tæller ikke: ingen partner
    # er til stede, så Jarvis' egne monologer er ikke omsorg givet til nogen.
    if normalized_role in ("user", "assistant"):
        try:
            from core.services.theory_of_mind import _is_autonomous_session
            if not _is_autonomous_session(normalized_session):
                from core.services import relational_warmth
                if normalized_role == "user":
                    relational_warmth.observe_incoming_text(normalized_content)
                else:
                    relational_warmth.observe_outgoing_text(normalized_content)
        except Exception:  # varmen er en maaling; fejl maa ikke tabe beskeden
            pass

    if normalized_role == "tool" and not parse_tool_result_reference(normalized_content):
        normalized_tool_name = (tool_name or _infer_tool_name_from_content(normalized_content) or "tool").strip()
        # 5/9-2026: STOREN faar hele resultatet, samtalen faar det klippede.
        # Referencen der laegges i samtalen lover «Use read_tool_result ... to
        # inspect the full output»; indtil nu blev kun den klippede tekst gemt,
        # saa midten (i ét maalt tilfaelde 131.200 tegn) fandtes ingen steder.
        _stored = str(full_content or "").strip() or normalized_content
        # Indlejret prompt-injection i eksternt indhold: scan_tool_output havde ingen
        # kaldere (målt 7/11-2026), så fundne mønstre nåede aldrig audit-loggen.
        # Kun scanning + registrering; teksten ændres IKKE.
        if normalized_tool_name in _EXTERNAL_CONTENT_TOOLS:
            try:
                from core.services.abuse_monitor import scan_tool_output
                scan_tool_output(_stored, source=normalized_tool_name)
            except Exception:  # scanningen er en registrering; den maa ikke tabe resultatet
                pass
        # ── G2: den foerste referenceproducerende vej (8/12-2026) ──────────
        # Raekkefoelgen er med vilje: referencen skrives FOERST naar der findes
        # en verificeret runtime-kontekst, og den gamle store er stadig
        # fallback. `reference_from_tool_result` returnerer None uden en
        # saadan kontekst (CLI, worker uden transport-graense), og saa sker
        # praecis det samme som foer — ingen adfaerdsaendring dér.
        #
        # Referencen faar sit EGET id (`rr:tool_result:<32 hex>`), som er det
        # DIL-bindingen og klienthydreringen laeser. Det gamle `tool-result-`
        # id bevares uaendret, saa alle eksisterende laesere (read_tool_result,
        # expand-kortet, GET-ruten) virker som foer.
        # Det KANONISKE resultat: er teksten JSON, gemmes strukturen — ikke
        # strengen. Uden det kan DIL-bindingen ikke pege ind i resultatet
        # (`{ref:<id>@<rev>.<sti>}` kraever en sti), og klienten ville staa
        # med en blob den ikke kan vise felter fra. Teksten bevares uaendret
        # i den gamle store, saa alle eksisterende laesere er upaavirkede.
        _ref_payload: object = _stored
        _ref_media = "text/plain"
        try:
            _parsed = json.loads(_stored)
        except (ValueError, TypeError):  # ikke JSON: teksten ER det kanoniske resultat, og det er gyldigt
            pass
        else:
            if isinstance(_parsed, (dict, list)):
                _ref_payload = _parsed
                _ref_media = "application/json"
        _ref = None
        try:
            from core.services.reference_contract import reference_from_tool_result

            _ref = reference_from_tool_result(
                tool_name=normalized_tool_name,
                result=_ref_payload,
                kind="tool_result",
                media_type=_ref_media,
                metadata={"tool_name": normalized_tool_name},
            )
        except Exception:  # en reference er additiv; fejl maa ikke tabe resultatet
            _ref = None
        # G2 (Bjoern 9/12-2026): en post hvor referenceproduktionen blev
        # FORSOEGT men fejlede maa ikke se ud som en post der aldrig var
        # kandidat. Uden markeringen tog `read_tool_result` den gamle gren og
        # leverede hele blobben — praecis den alternative adgangsvej den nye
        # vej skulle lukke. Markeringen goer at laeseren fejler LUKKET.
        _ref_attempted = _ref is None and _ref_payload is not _stored
        _extra = {}
        if _ref is not None:
            _extra = {"reference_id": _ref.id, "reference_revision": _ref.revision}
        elif _ref_attempted:
            _extra = {"reference_failed": True}
        result_id = save_tool_result(
            normalized_tool_name,
            tool_arguments or {},
            _stored,
            created_at=timestamp,
            extra_fields=_extra or None,
        )
        normalized_content = build_tool_result_reference(
            result_id,
            tool_name=normalized_tool_name,
            summary=normalized_content,
        )
        if _ref is not None:
            # Referencen annonceres i samme blok som det gamle id, saa
            # klienten kan hydrere uden en ekstra modelinferens.
            normalized_content += (
                f"\n[ref:{_ref.id}@{_ref.revision} — {_ref.kind}, "
                f"{_ref.media_type}, {_ref.bytes} bytes]"
            )
    message_id = f"message-{uuid4().hex}"
    # Run-identitet: TRE tilstande, ikke to.
    #   run_id is None  → intet eksplicit argument: implicit kontekstopslag
    #                     (ContextVar sat af koerslen) — historisk adfaerd.
    #   run_id == ""    → eksplicit FRAVAER af run-binding: bliver tom; en
    #                     fremmed aktiv ContextVar maa ikke laanes ind.
    #   run_id == "x"   → eksplicit binding, verificeret mod run-raekken.
    if run_id is None:
        try:
            from core.services.run_autonomy_context import current_run_id as _crid
            _run_id = str(_crid() or "").strip()
        except Exception:
            _run_id = ""
    else:
        _run_id = str(run_id).strip()
    # Genforsøg ved kortvarig skrivelås (20/9-2026). Blokken herunder er ÉN
    # transaktion: fejler en sætning, ruller den poolede forbindelse tilbage,
    # og intet er skrevet — derfor er et nyt forsøg sikkert.
    #
    # Hvorfor det betyder noget her og ikke kun for telemetri: fanget i en
    # testkørsel 20/9-2026 som «sqlite3.OperationalError: database is locked»
    # på netop denne INSERT. Samme fejl i drift ville koste Bjørn hans besked —
    # og funktionen siger selv nedenfor, at det er det værste udfald.
    def _skriv_raekken() -> tuple[bool, str, str]:
        nonlocal _run_id
        with connect() as conn:
            exists = conn.execute(
                "SELECT session_id, title, title_origin FROM chat_sessions WHERE session_id = ?",
                (normalized_session,),
            ).fetchone()
            if exists is None:
                raise ValueError("chat session not found")

            # Resolve user_id + workspace_name in this priority order:
            # 1. Explicit caller-provided values (used by discord_gateway when
            #    persisting the inbound user message *before* the worker thread
            #    sets the workspace_context — without this, user-authored rows
            #    end up with empty user_id and the model can't tell speakers apart).
            # 2. Current ContextVar (set by start_autonomous_run for assistant turns).
            # 3. Empty fallback.
            _user_id = (user_id or "").strip()
            _workspace_name = (workspace_name or "").strip()
            if not _user_id or not _workspace_name:
                try:
                    from core.identity.workspace_context import (
                        current_user_id as _cuid,
                        current_workspace_name as _cwn,
                    )
                    if not _user_id:
                        _user_id = _cuid() or ""
                    if not _workspace_name:
                        _workspace_name = _cwn() or ""
                except Exception:
                    pass

            # Verificér den eksplicitte run-binding mod den autoritative
            # run-række. En række der peger på en anden session/ejer/workspace
            # afviser bindingen (beskeden skrives stadig, uden run_id) — en
            # forsinket godkendelse eller et samtidigt run må ikke laane et
            # forkert run-id ind.
            if _run_id:
                _run_id = _verificer_run_binding(
                    conn, _run_id, normalized_session, _user_id, _workspace_name
                )

            next_title = str(exists["title"])
            next_title_origin = str(exists["title_origin"] or "legacy")
            if normalized_role == "user" and next_title == "New chat":
                next_title = _normalize_title(normalized_content) or next_title
                next_title_origin = "first_message"
                next_title = encrypt_session_text(
                    next_title, normalized_session,
                    user_id=_user_id, workspace_name=_workspace_name,
                )

            # For en ledger-session er `chat_messages` en PROJEKTION: hændelsen
            # skrives i ledgeren, og RÆKKEN er noget projektoren laver bagefter.
            # Det er hele forskellen på en tabel man skriver i, og en tabel man
            # udleder.
            from core.runtime.db_session_ledger import storage_mode as _tilstand
            try:
                _kanonisk = _tilstand(normalized_session, conn=conn) == "ledger"
            except Exception:
                # Kan tilstanden ikke læses, skrives rækken som altid. Retningen er
                # valgt bevidst: alternativet er at brugeren MISTER sin besked fordi
                # et opslag fejlede, og det er værre end en række projektoren ikke
                # har lavet. Logges højt, fordi det for en kanonisk session ville
                # give en række der ikke kan genskabes.
                logger.warning("chat_sessions: kunne ikke laese storage_mode for %s — "
                               "skriver som legacy", normalized_session, exc_info=True)
                _kanonisk = False

            if not _kanonisk:
                # Vagten bliver stående som sikkerhedsnet: enhver ANDEN skriver der
                # måtte finde vej hertil for en ledger-session, skal stoppes.
                from core.services.projection_chat_messages import guard_direct_write
                guard_direct_write(normalized_session, conn=conn)

                # §16.2 / task 3.3 — den gamle, direkte vej skal kryptere
                # præcis som projektoren gør for kanoniske sessioner. Ellers
                # ville hvilken LAGRINGSFORM sessionen tilfældigvis har,
                # afgøre om en members beskeder ligger læsbare.
                from core.services.chat_crypto import krypter_raekke
                _kr = krypter_raekke({
                    "content": normalized_content,
                    "reasoning_content": str(reasoning_content or ""),
                    "content_json": content_json,
                    "user_id": _user_id,
                    "workspace_name": _workspace_name,
                    "session_id": normalized_session,
                }, conn=conn)
                insert_prepared_legacy_row(
                    conn, message_id=message_id, session_id=normalized_session,
                    role=normalized_role, content=_kr["content"], user_id=_user_id,
                    workspace_name=_workspace_name, reasoning_content=_kr["reasoning_content"],
                    content_json=_kr["content_json"], created_at=timestamp,
                    encrypted=int(_kr.get("encrypted") or 0), run_id=_run_id,
                )

            conn.execute(
                """
                UPDATE chat_sessions
                SET title = ?, title_origin = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (next_title, next_title_origin, timestamp, normalized_session),
            )

        return _kanonisk, _user_id, _workspace_name

    _kanonisk, _user_id, _workspace_name = skriv_med_genforsoeg(_skriv_raekken)
    if _kanonisk:
        # Ledgeren er sandheden: skriv gennem handlet (lease + fencing), og lad
        # DET køre projektoren. Kalderen får først sin besked tilbage når rækken
        # findes — ellers kunne kaldet returnere en besked ingen læser kan se.
        #
        # Kaster hvis det fejler. MED VILJE anderledes end skygge-skrivningen:
        # her er der ingen anden kopi af beskeden, så en tavs fejl ville være
        # tabt data.
        from core.services.ledger_write_path import append_message as _ledger_skriv
        _ledger_skriv(normalized_session, role=normalized_role,
                      content=normalized_content, created_at=timestamp,
                      user_id=_user_id, workspace_name=_workspace_name,
                      reasoning_content=str(reasoning_content or ""),
                      content_json=content_json, message_id=message_id,
                      run_id=_run_id)
    else:
        # Skygge-skrivning. EFTER commit, aldrig fatal: `chat_messages` er
        # stadig sandheden, og en bruger må ikke miste sin besked fordi et
        # eksperiment fejlede. Springer selv over for `legacy`.
        from core.services.shadow_ledger_writer import shadow_append
        shadow_append(normalized_session, message_id=message_id,
                      role=normalized_role, content=normalized_content,
                      created_at=timestamp, user_id=_user_id,
                      workspace_name=_workspace_name,
                      reasoning_content=str(reasoning_content or ""),
                      content_json=content_json, run_id=_run_id)

    besked = {
        "id": message_id,
        "role": normalized_role,
        "content": normalized_content,
        "reasoning_content": str(reasoning_content or ""),
        "content_json": content_json,
        "ts": _time_label(timestamp),
        "created_at": timestamp,
    }

    # Brugerens egne beskeder annonceres nu ogsaa.
    #
    # `experience_correction_listener` lytter efter `channel.chat_message_appended`
    # og kraever `role == "user"` — den fanger Bjoerns rettelser («nej», «forkert»,
    # «du misforstod») og goer dem til lektier. Den har koert hele tiden.
    #
    # Men de 1.478 haendelser der fandtes, blev ALLE publiceret fra
    # visible_runs_outcomes.py:329 med role="assistant" — altsaa Jarvis' eget
    # svar. Listeneren afviste hver eneste paa foerste linje og faldt igennem
    # til `continue`. Derfor 0 correction-lektier, nogensinde. Maalt 7/9-2026.
    #
    # Udsendes fra append_chat_message frem for fra de fem kaldsteder, saa
    # enhver vej ind (mobil, desk, Discord, Telegram, openai-compat) er daekket
    # af ét sted. Discord-abonnenten filtrerer eksplicit paa role="assistant",
    # saa brugerbeskeder laekker ikke derover.
    #
    # Fire-and-forget: en doed event-bus maa aldrig koste en gemt besked.
    if normalized_role == "user":
        _navngiv_fra_foerste_besked(normalized_session, content)
        try:
            from core.eventbus.bus import event_bus
            event_bus.publish("channel.chat_message_appended", {
                "session_id": normalized_session,
                "message": besked,
                "source": "chat-append",
            })
        except Exception:
            pass

    return besked
