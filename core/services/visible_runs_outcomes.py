"""Persistence + terminal outcome for visible runs (fail/cancel forbliver i main).

Boy Scout-udtrækning (2026-07-07): udskilt fra ``core/services/visible_runs.py``.
Ren KODE-FLYTNING — ingen logik-ændring. Funktionerne re-eksporteres tilbage til
``visible_runs`` i bunden af den fil, så bare kald i ``_stream_visible_run`` +
eksisterende call-sites/monkeypatches virker.

Facade-seam: main-residente callables der monkeypatches i tests eller er delt
sandhed (``append_chat_message``, ``_assert_presentation_invariant``,
``PresentationInvariantError``, ``_bounded_error``, ``_get_visible_run_control``,
``get_visible_run_controller``, ``_update_cognitive_systems_async``,
``_EMPTY_RUN_FALLBACK``) refereres via ``_vr.X`` INDE i funktions-kroppe (lazy) →
patch ses på kald-tidspunkt, ingen import-cyklus. ``time.sleep`` patches i tests via
``vr.time.sleep`` — samme modul-objekt her, så ingen seam nødvendig.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from datetime import UTC, datetime


from core.eventbus.bus import event_bus
from core.memory.private_layer_pipeline import write_private_terminal_layers
from core.runtime.db import connect
from core.services.markdown_structure import normalize_markdown_structure
from core.services.visible_outcome_text import (
    mark_mid_word_truncation as _mark_mid_word_truncation,
    origin_of_session as _origin_of_session,
    preview_text as _preview_text,
)

logger = logging.getLogger(__name__)


def _normaliser_tekstblokke(blocks: list[dict]) -> list[dict]:
    """Samme blokstruktur-rettelse på tekstblokkene som på `content`.

    `normalize_markdown_structure` kørte kun på `content`, men klienterne
    tegner en gemt tur ud fra `content_json`. Målt 19/9-2026 i Bjørns tråd:
    en tabel skrevet på én linje stod som rå `| a | b | | c |` på telefonen,
    mens den samme tekst i `content` var rettet. Kaster aldrig — en blok der
    ikke kan rettes, gemmes som den er.
    """
    ud: list[dict] = []
    for b in blocks or []:
        if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
            try:
                b = {**b, "text": normalize_markdown_structure(b["text"])}
            except Exception:
                pass
        ud.append(b)
    return ud


def _med_udgivne_filer(blocks: list[dict], run: "_vr.VisibleRun") -> list[dict]:
    """Laeg turens udgivne filer paa deres plads i blok-arrayet.

    Hvor «deres plads» er, afhaenger af filen: et billede eller en video bliver
    ved sit vaerktoej, en dokumentfil laegges under prosaen. Delingen og dens
    historie staar i :func:`_indsaet_ved_deres_vaerktoej`.

    Ingen udgivne filer → arrayet urOert. En tom blok ville faa klienten til at
    tegne et hul der aldrig kan fyldes.
    """
    try:
        from core.services.published_files import as_blocks, take
        poster = take(str(getattr(run, "run_id", "") or ""))
        if not poster:
            return blocks
        return _indsaet_ved_deres_vaerktoej(list(blocks), as_blocks(poster))
    except Exception:
        logger.warning("visible_runs_outcomes: kunne ikke haefte udgivne filer", exc_info=True)
        return blocks


# Bloktyper der er noget man SER PÅ midt i en forklaring. Resten — `file`
# (pdf, docx, xlsx, pptx, zip) — er en leverance man HENTER, og den hører til
# svaret som helhed, ikke til det sted i tankestrømmen hvor den blev dannet.
_SET_FOR_OEJET = frozenset({"image", "video"})


def _indsaet_ved_deres_vaerktoej(
    blocks: list[dict], filer: list[dict],
) -> list[dict]:
    """Sæt hver udgiven fil på sin plads — to slags filer, to pladser.

    ## Hvad der var galt (13/9-2026)

    Målt på en ægte besked: 50 blokke, hvor begge billeder lå på plads 49 og
    50 — efter fyrre `progress`-blokke. Bjørn: «hans billeder kommer først
    efter streamen er slut i stedet for inde i streamen hvor de faktisk bliver
    lavet». Begge dele kom af ét udtryk: `list(blocks) + as_blocks(poster)`.

    ## Og hvad der stadig var galt (27/10-2026)

    Bjørn, to gange: «den ligger stadig i toppen af din besked istedet for
    bunden af din besked». En PDF dannet tidligt i turen stod på **blok 13 af
    124** — øverst, før al den prosa der handlede om den. Ankringen gjorde
    præcis hvad den skulle for et billede, og det forkerte for et dokument.

    ## Delingen

    Et billede eller en video **illustrerer** det der tales om netop dér, så
    den bliver ved sit værktøj. En dokumentfil er svarets **leverance** — man
    henter den når man har læst — så den lægges under prosaen, efter den
    sidste blok der ikke er værktøjsstøj.

    En mediefil uden anker — eller hvis værktøj ikke står i blokkene — lægges
    bagerst som før. Et gæt på en placering ville være værre: et billede ved
    den forkerte tekst læses som hørende til den.
    """
    if not filer:
        return blocks
    # Markøren går FØRST: en flade forfatteren selv har placeret skal ikke
    # flyttes af en anker-regel bagefter.
    blocks, filer = _monter_paa_plads(blocks, filer)
    return _indsat_ved_anker(blocks, filer)


def _indsat_ved_anker(blocks: list[dict], filer: list[dict]) -> list[dict]:
    """Indsæt hver mediefil lige efter sit eget værktøj (`tool_use_id`)."""
    if not filer:
        return blocks
    efter_id: dict[str, list[dict]] = {}
    bagerst: list[dict] = []
    for f in filer:
        tid = str(f.get("tool_use_id") or "")
        if tid:
            efter_id.setdefault(tid, []).append(f)
        else:
            bagerst.append(f)

    ud: list[dict] = []
    for b in blocks:
        ud.append(b)
        tid = str(b.get("tool_use_id") or "")
        if tid and tid in efter_id:
            ud.extend(efter_id.pop(tid))
    # Filer hvis vaerktoej ikke stod i blokkene skal stadig med — ellers ville
    # en manglende `progress`-blok faa billedet til at forsvinde helt.
    for rest in efter_id.values():
        bagerst.extend(rest)
    return ud + bagerst


_PLADS_RE = re.compile(r"⟦flade:([A-Za-z0-9_.:\-]{1,128})⟧")


def _monter_paa_plads(
    blocks: list[dict], filer: list[dict],
) -> tuple[list[dict], list[dict]]:
    """Montér hver flade dér hvor forfatteren satte dens markør.

    ## Hvorfor placeringen flyttede ud af koden (9/12-2026, Bjørn)

    Indtil nu havde placeringen ÉN ejer: en regel. En widget blev lagt i
    bunden, fordi `vis_widget` typisk kaldes i en runde FØR teksten skrives,
    så dens naturlige indeks var øverst. Reglen løste et ægte problem — men
    den gjorde samtidig kompositionen umulig: tre flader genereret under
    arbejdet endte altid i samme bunke, uanset hvad svaret handlede om.

    Bjørn ophævede reglen: «Der er forskel på, hvornår en præsentation bliver
    genereret, og hvor du vælger at placere den i slutsvaret.» Placeringen er
    forfatterens valg, ikke værktøjskaldets indeks.

    ## Hvorfor en markør i TEKSTEN

    `vis_widget` returnerer `⟦flade:<attachment_id>⟧`. Skrives den i
    slutsvaret, splittes tekstblokken og fladen monteres præcis der. Fordi
    markøren ligger i tekstblokken og ikke i en sideordnet tabel, følger
    placeringen med gennem persistens, replay og alle tre klienter uden at én
    af dem behøver egen logik.

    Ukendt id → markøren bliver stående i teksten. Et forsvundet id skal kunne
    ses; en flade der stille forsvinder er værre end en synlig fejl.
    """
    if not filer:
        return blocks, filer
    efter_id: dict[str, dict] = {}
    for f in filer:
        aid = str(f.get("attachment_id") or "")
        if aid:
            efter_id.setdefault(aid, f)
    if not efter_id:
        return blocks, filer

    ud: list[dict] = []
    brugte: set[str] = set()
    for b in blocks:
        if not (isinstance(b, dict) and b.get("type") == "text"
                and isinstance(b.get("text"), str)):
            ud.append(b)
            continue
        tekst = b["text"]
        if "⟦flade:" not in tekst:
            ud.append(b)
            continue

        dele: list[dict] = []
        sidste = 0
        brugt_her = False
        for m in _PLADS_RE.finditer(tekst):
            aid = m.group(1)
            fil = efter_id.get(aid)
            if fil is None:
                logger.warning(
                    "visible_runs_outcomes: ukendt flade-markoer «%s» — "
                    "markoeren bliver staaende", aid,
                )
                continue
            foer = tekst[sidste:m.start()]
            if foer.strip():
                dele.append({**b, "text": foer})
            dele.append(fil)
            brugte.add(aid)
            brugt_her = True
            sidste = m.end()

        if not brugt_her:
            ud.append(b)
            continue
        rest = tekst[sidste:]
        if rest.strip():
            dele.append({**b, "text": rest})
        ud.extend(dele or [b])

    return ud, [f for f in filer if str(f.get("attachment_id") or "") not in brugte]


def _with_thinking_block(
    blocks: list[dict], run: "_vr.VisibleRun", reasoning: str,
) -> list[dict]:
    """Sæt turens tænkning FORREST i blok-arrayet, hvis der blev tænkt.

    Ræsonneringens tekst har altid været persisteret i sin egen kolonne
    (`chat_messages.reasoning_content`), men lå UDEN FOR blok-arrayet — og
    klienten renderer efter blokke. Derfor forsvandt tænkningen fra tråden i
    samme øjeblik streamen sluttede: den var gemt, men ikke et sted nogen så på.

    Varigheden kommer fra visible_thinking_trace, som måler i SSE-laget hvor
    tænkningen faktisk åbner og lukker. Er der ingen måling (fx en model der
    ikke tænker), lægges ingen blok — en «Tænkte i 0 s»-linje ville være støj.

    Blokken lægges FØRST, fordi tænkningen kom først. ChatGPT viser den samme
    sted: sammenfoldet over svaret, ikke under det.
    """
    seconds = None
    try:
        from core.services import visible_thinking_trace
        seconds = visible_thinking_trace.take_seconds(str(run.run_id or ""))
    except Exception:
        seconds = None

    # Byggeren laegger nu turens tanker paa deres EGNE pladser (se
    # visible_turn_blocks: «think»-markoerer i interleave). Er de der, maa vi
    # ikke ogsaa haenge en samlet kopi i toppen — saa stod den foerste tanke to
    # gange. Varigheden hoerer stadig til, og den gives til den foerste tanke.
    for b in (blocks or []):
        if isinstance(b, dict) and b.get("type") == "thinking":
            if seconds is not None and "seconds" not in b:
                b["seconds"] = seconds
            return blocks

    text = str(reasoning or "").strip()
    if seconds is None and not text:
        return blocks

    block: dict = {"type": "thinking"}
    if seconds is not None:
        block["seconds"] = seconds
    if text:
        # Halen er nok: klienten viser den foldet ud, og en hel ræsonnering kan
        # være titusinder af tegn. Den fulde tekst bliver i reasoning_content.
        block["text"] = text[-4000:]
    return [block, *blocks]



def _med_tabt_optakt(tekst: str, blokke: object) -> str:
    """Giv `content` den optakt som blokkene har, men teksten mangler.

    ## Maalt 7/10-2026

    250 assistent-svar fra to doegn, flerblok-ture sammenlignet blok for blok:

        content == alle tekstblokke          6
        content == tekstblokke UDEN den 1.   179
        hverken eller                        47

    Altsaa: **77 % af svarene mangler deres aabning i `content`.** Og det er
    ikke kosmetik — `recent_chat_session_messages` og
    `chat_session_messages_since_last_compact` laeser begge `content`, saa den
    historik Jarvis ser af sine EGNE svar mangler deres foerste afsnit. Det
    tabte er substans, ikke stoej: «Tak — jeg er her. Og jeg kommer tilbage til
    noget der ikke er afsluttet: genstarten fra …».

    ## Hvorfor det sker

    `content` er `visible_output_text`, som den agentiske loekke samler. Det
    FOERSTE tekst-segment streames foer loekken begynder at samle, saa det
    lander kun i akkumulatorens `text_segments` — og dermed kun i blokkene.

    ## Hvorfor rettelsen sidder HER og kun PREPENDER

    Den kunne bygges af blokkene i stedet, men saa ville den gaa uden om alt
    det `normalized` allerede har vaeret igennem: leak-saneringen og
    `normalize_markdown_structure`. Derfor roeres selve svaret ikke — der
    saettes kun det foran som blokkene har og teksten mangler, og kun naar
    blokkenes tekst ENDER paa svaret. Gaelder det ikke, er forskellen noget
    andet end en tabt optakt, og saa lader vi den vaere.

    Self-safe: en fejl her maa aldrig koste et gemt svar.
    """
    try:
        if not isinstance(blokke, list) or not tekst.strip():
            return tekst
        dele = [str(b.get("text") or "") for b in blokke
                if isinstance(b, dict) and b.get("type") == "text"]
        dele = [d for d in dele if d.strip()]
        if len(dele) < 2:
            return tekst
        hel = "\n\n".join(dele)
        n_hel, n_tekst = _ws(hel), _ws(tekst)
        if n_hel == n_tekst or not n_hel.endswith(n_tekst):
            return tekst
        # Find optakten i den UNORMALISEREDE streng, saa den bevares som skrevet.
        for i in range(1, len(dele)):
            if _ws("\n\n".join(dele[i:])) == n_tekst:
                return "\n\n".join(dele[:i]) + "\n\n" + tekst
        return tekst
    except Exception as exc:
        logger.warning("kunne ikke genskabe tabt optakt: %s", exc)
        return tekst


def _ws(s: str) -> str:
    """Samme normalisering som klienternes `assistantNorm`."""
    import re as _re
    return _re.sub(r"\s+", " ", s or "").strip()


def _er_kun_reaktion(run: "_vr.VisibleRun", tekst: str) -> bool:
    """Er turens tekst blot det emoji turen selv satte som reaktion?

    Bjørn 10/12-2026: «den reaktion som du sætter lander osse som dit svar».
    Målt i `chat_messages`: tre assistent-rækker havde `content` = præcis det
    satte emoji, og hver af dem bar en `text`-blok med samme tegn. Emojiet var
    altså ikke en runtime-syntese — det var turens tekst, skrevet oveni den
    reaktion der allerede stod på brugerens besked. Brugeren fik det samme
    tegn to steder: som reaktion og som svar-boble.

    Reaktionen ER svaret når turen ikke har andet at sige. Derfor skal den
    ikke også persisteres som en besked. Værnet kræver at emojiet faktisk blev
    sat i DENNE kørsel — et svar der tilfældigvis er et emoji uden en reaktion
    bag sig rammes ikke.

    Self-safe: en fejl her må aldrig koste et gemt svar.
    """
    ren = str(tekst or "").strip()
    if not ren:
        return False
    try:
        from core.services.message_feedback import SUPPORTED_REACTIONS
    except Exception:
        return False
    if ren not in SUPPORTED_REACTIONS:
        return False
    sid = str(getattr(run, "session_id", "") or "")
    start = str(getattr(run, "started_at", "") or "")
    if not sid:
        return False
    try:
        from core.runtime.db import connect
        with connect() as conn:
            row = conn.execute(
                """SELECT 1 FROM message_reaction_events
                   WHERE session_id = ? AND actor_kind = 'assistant'
                     AND actor_id = 'jarvis' AND reaction = ?
                     AND (? = '' OR julianday(created_at) >= julianday(?))
                   LIMIT 1""",
                (sid, ren, start, start),
            ).fetchone()
        return row is not None
    except Exception:
        return False


def _persist_session_assistant_message(
    run: "_vr.VisibleRun",
    text: str,
    *,
    reasoning_content: str = "",
    blocks: list[dict] | None = None,
) -> None:
    if not run.session_id:
        return
    from core.services.code_answer_boundary import strip_answer_markers

    normalized = strip_answer_markers(str(text or "")).strip()
    # ── FLADE-VÆRN PÅ DEN FÆLLES UDGANG (2/12-2026) ────────────────────────
    # Målt i drift: en brudt `jarvis-ui`-blok (manglede `]` i et `values`-
    # array) blev skrevet direkte af modellen og stod RÅ i
    # chat_messages.content_json — `jarvis_ui_guard.normalisér` kørte ikke,
    # fordi den kun findes på fire udvalgte grene i visible_runs.py (5589,
    # 6313, 6942, 7198). Den vej chat mode faktisk tog, ramte ingen af dem.
    # Her er choke-punktet: ALT der bliver til en assistent-besked passerer
    # denne funktion. Normaliseringen degraderer en uparsebar blok til en
    # ærlig tekst frem for at lade rå JSON stå som om den var en flade.
    # Fail-open: fejler den, gemmes teksten uændret. Idempotent — er blokken
    # allerede degraderet på en tidligere gren, findes markøren ikke længere.
    # Tjekker ``"jarvis-ui"`` (ikke kun ``"```jarvis-ui"``) så bare blokke
    # uden fence også rammes af samme validering.
    if "jarvis-ui" in normalized:
        try:
            from core.services.jarvis_ui_guard import normalisér as _normalisér_flader
            normalized = _normalisér_flader(
                normalized, run_id=str(getattr(run, "run_id", "") or ""))
        except Exception:
            logger.debug("flade-værn: normalisering fejlede ved persist", exc_info=True)
    # B-skiven (4/12-2026): adoption/ekspressivitet — hvert svar tælles, med og
    # uden flade, så nævneren er alle svar. Fail-open.
    if normalized:
        try:
            from core.services.flade_adoption import noter_svar as _noter_svar
            _noter_svar(normalized, run_id=str(getattr(run, "run_id", "") or ""))
        except Exception:  # noqa: BLE001 — en måling må aldrig koste svaret
            logger.debug("flade-adoption: kunne ikke tælle svar", exc_info=True)
    if not normalized:
        return
    # Reaktion er ikke et svar (10/12-2026): når turen KUN satte et emoji, må
    # det ikke også blive en assistent-besked. Se `_er_kun_reaktion`.
    if _er_kun_reaktion(run, normalized):
        return
    if (getattr(run, "autonomous", False)
            and str(getattr(run, "user_message", "") or "").startswith("[SELF-WAKEUP FIRED")
            and normalized == "[wakeup:no-update]"):
        return
    # notify_user has already written the user-facing message. The model's
    # closing receipt belongs to the run, not to the chat transcript.
    if getattr(run, "autonomous", False) and blocks:
        notify_ids = {
            str(block.get("id") or "") for block in blocks
            if isinstance(block, dict) and block.get("type") == "tool_use"
            and block.get("name") == "notify_user"
        }
        delivered = any(
            isinstance(block, dict)
            and block.get("type") == "tool_result"
            and str(block.get("tool_use_id") or "") in notify_ids
            and not block.get("is_error")
            and str(block.get("status") or "") == "done"
            and str(block.get("content") or "").startswith("Delivered to: ")
            and any(
                (destination.startswith("webchat:")
                 and not destination.startswith(("webchat:failed(", "webchat:error(")))
                or destination.startswith("discord:dm:")
                for destination in str(block.get("content") or "")
                .removeprefix("Delivered to: ").split(", ")
            )
            for block in blocks
        )
        if delivered:
            return
    # ── Leak/dump-guard (2026-06-23, revideret 12/10-2026) ──────────────────
    # Model echoer et råt (kæmpe) tool-result som svar i stedet for at opsummere
    # (Bjørns 27KB-dumps). Observe-only → synlig i Centralen, raffineres med data.
    # Markør-leaks ([tool_result:/[bash]:) fanges separat af presentation_invariant.
    #
    # 12/10-2026: kriteriet var UDELUKKENDE længde (`> 8000 tegn`), og det var
    # en falsk-positiv-maskine. Målt over 14 dage gav det 102 "error"-incidents,
    # hvoraf NUL indeholdt rå tool-output — de var almindelige, grundige svar.
    # Ægte markør-leaks blokeres/saneres allerede af `_assert_presentation_invariant`
    # nedenfor (nerve: presentation_invariant, målt: 0 forekomster). Et langt svar
    # er ikke et dump; et dump er rå maskin-struktur i mængde. Kriteriet er derfor
    # INDHOLD, ikke længde.
    _raa_struktur = sum(normalized.count(_m) for _m in (
        '"tool_use_id"', "[tool_result:", "Use read_tool_result",
    ))
    if len(normalized) > 8000 and _raa_struktur >= 3:
        try:
            from core.services import followup_observer as _fo_leak
            _fo_leak.note_leak(
                run.run_id, provider=run.provider, model=run.model,
                chars=len(normalized),
                reason=(f"svar > 8000 tegn med {_raa_struktur} rå struktur-"
                        f"markører (sandsynlig dump)"))
        except Exception:
            pass
    # ── UDBYDER-FEJL-VAGT ved selve persisteringen (2026-09-02) ────────────
    # En udbyders fejlbesked må aldrig blive Jarvis' ord — og dermed hans
    # hukommelse. Vagten fandtes i forvejen, men kun på ANDEN pas
    # (_finalize_second_pass_visible_text), som næsten aldrig kører:
    # provider_second_pass_status er "skipped" for langt de fleste runs. Derfor
    # stod aihubmix' kvote-afvisning ordret i hans mund 35 gange på 14 dage,
    # næsten alle i den autonome lane.
    #
    # Her er choke-punktet: ALT der bliver til en assistent-besked passerer
    # denne funktion, uanset lane og pas.
    #
    # At kassere teksten er nødvendigt, men ikke nok — så fejler turen usynligt,
    # og netop dét mønster lod runtime kaste hans egne beslutninger væk i
    # månedsvis. Fejlen journaliseres derfor som en kendsgerning han kan SE
    # (autonomous_run_failures) og selv vælge at prøve igen på.
    try:
        from core.services.provider_error_guard import (
            describe, looks_like_provider_error,
        )
        if looks_like_provider_error(normalized):
            try:
                from core.services import autonomous_run_failures as _arf
                _arf.record_failure(
                    run_id=str(run.run_id or ""),
                    session_id=str(run.session_id or ""),
                    origin=_origin_of_session(str(run.session_id or "")),
                    provider=str(run.provider or ""),
                    model=str(run.model or ""),
                    detail=describe(normalized))
            except Exception:
                pass
            try:
                from core.runtime.db_central_incidents import record_central_incident
                record_central_incident(
                    cluster="runtime", nerve="provider_error_as_reply",
                    kind="provider_error_leaked", severity="error",
                    message=("udbyder-fejl standset før den blev gemt som svar: "
                             f"{describe(normalized)}"),
                    dedup=True)
            except Exception:
                pass
            logger.warning(
                "provider-error-not-persisted run_id=%s session=%s: %s",
                run.run_id, run.session_id, describe(normalized)[:160])
            return
    except Exception:
        # Fail-open: kan vagten ikke køre, må den ikke æde et ægte svar.
        pass
    normalized = _mark_mid_word_truncation(normalized)
    # 2026-06-11 (Bjørn frustration crisis fix D2): når LLM emitter
    # tool-result markers eller tool-calls som prose, raisede
    # _assert_presentation_invariant — exception blev caught af caller,
    # men da raise sker FØR append_chat_message + event_bus.publish er
    # konsekvensen at run markeres completed i DB mens beskeden ALDRIG
    # når Discord/webchat subscriber. Bjørn ser kun "💭 modtaget" og
    # tror Jarvis er hængt. Vi sanitizer i stedet og persister en
    # honest fejl-besked så user får besked, og leaket fortsat logges
    # som warning for dev-visibility.
    try:
        _vr._assert_presentation_invariant(normalized)
    except _vr.PresentationInvariantError as _leak_exc:
        logger.warning(
            "presentation-invariant-leak run_id=%s session=%s sanitized: %s",
            run.run_id, run.session_id, str(_leak_exc)[:200],
        )
        # Loop-cluster: tool-marker/tool-call-as-prose-leak SYNLIG i Centralen
        # (var kun en log-warning → usynlig). Det er en ægte svar-kvalitets-anomali
        # (Bjørns frustrations-krise). Self-safe.
        try:
            from core.services.central_core import central
            central().observe({
                "cluster": "loop", "nerve": "presentation_invariant",
                "run_id": str(run.run_id or ""), "session_id": str(run.session_id or ""),
                "leak": str(_leak_exc)[:160], "provider": str(run.provider or ""),
                "model": str(run.model or ""),
            })
        except Exception:
            pass
        normalized = (
            "⚠ Jeg endte med at gentage tool-resultater som prose i mit svar "
            "i stedet for at faktisk kalde værktøjet. Det er en fejl jeg ikke "
            "skulle have lavet. Spørg mig igen, så svarer jeg ordentligt."
        )
    # Rekonstruér blokstruktur fra Jarvis' inline-markører (` - `/`**X:**`).
    # Han emitterer inkonsistent newlines (~50% af svar er én lang linje);
    # dette gør beskeden konsistent renderbar på ALLE kanaler + i gemt historik.
    # Ren CPU-funktion → ingen --workers 1 frys-risiko. Se markdown_structure.py.
    normalized = normalize_markdown_structure(normalized)

    # Chat-kvalitet er observation, aldrig auto-redigering. Scope-vagten bor
    # ogsaa i observeren; dobbelt afgraensning beskytter code/cowork hvis denne
    # persistensfunktion senere kaldes fra en anden kontekst.
    try:
        from core.services.visible_chat_quality import observe_chat_response
        observe_chat_response(
            normalized, run_id=str(run.run_id or ""),
            session_id=str(run.session_id or ""), provider=str(run.provider or ""),
            model=str(run.model or ""),
        )
    except Exception:  # chat-kvalitetsmåling er best-effort og må ikke blokere persistens
        pass

    # Cross-user deling-guard (§4.4, TOTP Fase 4.2): hvis det udgående svar nævner
    # en ANDEN bruger end samtalepartneren, flag det. Detektion + eventbus-signal
    # nu (observérbart); det blokerende approval-kort er desk-UI i Fase 6. Best-
    # effort: en fejl her må ALDRIG spærre svaret.
    try:
        from core.identity.workspace_context import current_user_id as _cuid
        _cur = str(_cuid() or "")
        if _cur:
            # ── Privacy-cluster 🔒 GENNEM Den Intelligente Central (SECURITY, fail-closed) ──
            # YELLOW = nævner en anden bruger → kræver bekræftelse. RED = fail-closed
            # (gate-exception) → flag ALLIGEVEL (ved tvivl lækker vi aldrig i stilhed —
            # modsat det gamle except:pass). Security-nerve: kan ikke slås fra, kun isoleres.
            from core.services.central_core import central as _central_priv
            from core.services.gate_privacy import privacy_gate as _privacy_gate
            from core.services.gate_kernel import Decision as _PvDec, GateClass as _PvGK
            _pvv = _central_priv().decide(
                "cross_user_share", {"text": normalized, "current_user_id": _cur},
                _privacy_gate, cluster="privacy", klass=_PvGK.SECURITY)
            if _pvv.decision in (_PvDec.YELLOW, _PvDec.RED):
                _share = _pvv.evidence or {}
                # Event-publicering i SIN EGEN try/except: et publish-problem (fx ukendt
                # event-familie, som tidligere væltede HELE guarden og sprang record_pending
                # over → tavst cross-user-læk) må ALDRIG forhindre at den pending share-
                # beslutning registreres. Observabilitet er sekundært til approval-kortet.
                try:
                    from core.eventbus.bus import event_bus
                    event_bus.publish("cross_user_share.flagged", {
                        "session_id": run.session_id,
                        "current_user_id": _cur,
                        "mentioned_users": _share.get("mentioned_users"),
                        "prompt": _share.get("prompt"),
                    })
                except Exception:
                    pass
                # Registrér en pending share-beslutning → dukker op som kort i
                # Cowork-køen (Fase 6 #1). Bevidst IKKE i den live stream-sti.
                try:
                    from datetime import UTC, datetime
                    from uuid import uuid4
                    from core.services.share_guard_store import record_pending
                    record_pending(
                        decision_id=f"share-{uuid4().hex[:12]}",
                        session_id=run.session_id or "",
                        current_user_id=_cur,
                        mentioned_users=list(_share.get("mentioned_users") or []),
                        text_preview=normalized[:240],
                        created_at=datetime.now(UTC).isoformat(),
                    )
                except Exception:
                    pass
    except Exception as _share_exc:
        # Audit-remediation 2026-06-23: en fejl her spærrer ALDRIG svaret (Bjørns
        # availability-valg) — MEN den kollapsede privacy-guard er et potentielt
        # tavst cross-user-læk. Gør den LYD (severe incident) i stedet for except:pass.
        try:
            from core.runtime.db_central_incidents import record_central_incident
            record_central_incident(
                cluster="privacy", nerve="cross_user_share", kind="fail_open",
                severity="severe", run_id=str(run.run_id or ""), session_id=str(run.session_id or ""),
                message=f"cross_user_share-guard kastede → svaret sendt UDEN deling-tjek: "
                        f"{type(_share_exc).__name__}: {_share_exc}"[:300],
            )
        except Exception:
            pass

    # Struktureret content_json (spec 2026-07-09): persistér den kanoniske blok-
    # array når kill-switchen er ON, så tool-kort overlever reload uden reconcile.
    # Flag OFF eller ingen blokke → content_json=None → uændret tekst-kun adfærd.
    content_json = None
    # Bundet FOER try'en: `_med_tabt_optakt` nedenfor skal kunne se blokkene,
    # og et `locals()`-opslag ville tie hvis navnet aldrig blev sat.
    _blokke: list[dict] | None = None
    if blocks:
        try:
            from core.services.structured_content_flag import structured_content_v2_enabled
            if structured_content_v2_enabled():
                import json as _json
                _blokke = _with_thinking_block(blocks, run, str(reasoning_content or ""))
                _blokke = _med_udgivne_filer(_blokke, run)
                _blokke = _normaliser_tekstblokke(_blokke)
                content_json = _json.dumps(_blokke, ensure_ascii=False)
        except Exception:
            content_json = None

    normalized = _med_tabt_optakt(normalized, _blokke)

    message = _append_chat_message_with_retry(
        session_id=run.session_id,
        role="assistant",
        content=normalized,
        reasoning_content=str(reasoning_content or ""),
        content_json=content_json,
    )
    # HVILKET RUN SKREV DEN (6/10-2026). Uden denne linje har klienten ingen
    # præcis nøgle og må afdublere sin bro-kopi på en byte-sammenligning af
    # prosa — en prosa vi selv har omskrevet lige ovenfor (`_with_thinking_block`,
    # `_med_udgivne_filer`, `_normaliser_tekstblokke`). Det slog fejl, og Bjørn så
    # samme svar to gange i tråden. Se `besked_run_kobling` for hele kæden.
    #
    # Self-safe med vilje: en afdublerings-hjælp må aldrig koste et gemt svar.
    try:
        from core.services.besked_run_kobling import noter as _noter_run
        _noter_run(str((message or {}).get("id") or ""), str(run.run_id or ""))
    except Exception as exc:
        logger.warning("besked-run-kobling fejlede run_id=%s: %s", run.run_id, exc)
    if not bool(getattr(run, "autonomous", False)):
        try:
            from core.services.decision_action_gate import record_outcomes

            tool_names = [
                str(block.get("name") or block.get("tool") or "")
                for block in (blocks or [])
                if isinstance(block, dict) and block.get("type") in {"tool_use", "progress"}
            ]
            record_outcomes(
                run.run_id, str(getattr(run, "user_message", "") or ""), normalized,
                tool_names=tool_names,
            )
        except Exception as exc:
            logger.warning("decision action outcome recording failed run_id=%s: %s", run.run_id, exc)
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish("channel.chat_message_appended", {
            "session_id": run.session_id,
            "message": message,
            "source": "visible-run",
        })
    except Exception:  # self-safe: en fejlende chat-besked maa ikke vaelte turen
        pass


# Samme statusmaengde som zombie-slot-tjekket i `visible_runs.py:700-709`.
# Den fandtes allerede dér; her faar den ét navn i stedet for en kopi mere.
_TERMINALE_STATUSSER = ("completed", "error", "failed", "cancelled", "done")


def run_er_terminal(run_id: str) -> bool | None:
    """Er runnet slut? ``None`` = kunne ikke afgoeres.

    Nedluknings-sweepen i ``app.py`` antog at «posten staar stadig running»
    betyder «processen doede mens turen koerte». Den antagelse er forkert: en
    tur der fejler kan efterlade sin in-flight-post urort, og saa stempler
    sweepen den med ``api-nedlukning`` — en grund der er FALSK om den tur.

    Maalt 11/9-2026 paa fem ture der doede af «chat session not found»:

        doed 06:24:08 -> stemplet 06:24:25   (17 s efter)
        doed 06:29:38 -> stemplet 06:30:34   (56 s efter)
        doed 06:32:10 -> stemplet 06:32:47   (37 s efter)

    Alle fem stod `failed` i `visible_runs` foer nedlukningen overhovedet
    begyndte. Og `interrupted_for_session()` laeses i `visible_runs.py` for at
    saette `resume_context` — saa en fejlet tur kunne blive tilbudt som en
    AFBRUDT tur, med en grund der peger paa en genstart der aldrig ramte den.
    (Jarvis' maaling.)

    Raekken skrives KUN ved afslutning (`_persist_visible_run_outcome` kraever
    `finished_at`), saa ingen raekke betyder at runnet aldrig naaede dertil —
    en aegte zombie.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return None
    try:
        with connect() as conn:
            row = conn.execute(
                "SELECT status, finished_at FROM visible_runs WHERE run_id = ?",
                (rid,),
            ).fetchone()
    except Exception:
        logger.debug("kunne ikke slaa run-status op for %s", rid, exc_info=True)
        return None
    if not row:
        return False
    return (str(row[0] or "").strip().lower() in _TERMINALE_STATUSSER) or bool(row[1])


def _append_chat_message_with_retry(
    *,
    session_id: str,
    role: str,
    content: str,
    reasoning_content: str = "",
    content_json: str | None = None,
    # VAERKTOEJS-FELTERNE. `append_chat_message` har dem allerede; wrapperen
    # videresendte dem bare ikke, saa den kunne kun bruges til assistent-
    # beskeden. Nettoresultatet var skaevt: assistentens svar var beskyttet to
    # gange (retry + nerve), og vaerktoejsresultaterne — det eneste bevis paa
    # hvad turen faktisk GJORDE — nul gange. (Jarvis, 11/9-2026.)
    tool_name: str | None = None,
    tool_arguments: dict[str, object] | None = None,
    full_content: str | None = None,
    _backoffs: tuple[float, ...] = (0.2, 0.5),
) -> dict[str, object]:
    """H5 persist-retry (spec §11.2 P5): persistering må ALDRIG tabes tavst pga.
    et FORBIGÅENDE DB-blip. "Vist live, væk ved reload" er data-integritet, ikke
    bare en nerve. ``connect()`` har sqlite's default-busy_timeout (~5s), så dette
    er primært en bælte-og-seler mod ikke-lock-transienter (kortvarig I/O-glitch
    under WAL-checkpoint mv.); for ægte locks dækker busy_timeout det meste.

    Vi retry'er KUN forbigående sqlite-fejl (database is locked/busy). Permanente
    fejl (ValueError "chat session not found", IntegrityError, disk full) propageres
    UÆNDRET ved første forsøg — retry på dem ville bare spilde tid. Den endelige
    fejl (efter udtømte retries, eller en ikke-transient fejl) propageres til
    caller, som fyrer ``persist_failed``-nerven (backstop). Selv-sikker: kaster
    aldrig en NY fejl-type ud over hvad ``append_chat_message`` selv ville kaste."""
    import sqlite3

    attempt = 0
    while True:
        try:
            return _vr.append_chat_message(
                session_id=session_id,
                role=role,
                content=content,
                reasoning_content=reasoning_content,
                content_json=content_json,
                tool_name=tool_name,
                tool_arguments=tool_arguments,
                full_content=full_content,
            )
        except sqlite3.OperationalError as exc:
            text = str(exc).lower()
            transient = ("database is locked" in text) or ("database is busy" in text)
            if not transient or attempt >= len(_backoffs):
                # Ikke-transient ELLER retries udtømte → lad caller fyre
                # persist_failed-nerven (final-failure backstop).
                raise
            time.sleep(_backoffs[attempt])
            attempt += 1


def _survival_or_fallback() -> str:
    """OVERLEVELSES-STEMMEN (Bjørn 3. jul): når modellen svigter, lad Jarvis TALE fra
    Centralens durable selv (model-frit) i stedet for en tom stub. Falder tilbage til den
    generiske stub hvis Centralen intet selv har. Self-safe → aldrig tomt."""
    try:
        from core.services.central_self_state import survival_voice
        v = (survival_voice() or "").strip()
        if v:
            return v
    except Exception:  # self-safe: uden survival-voice falder vi tilbage til _EMPTY_RUN_FALLBACK
        pass
    return _vr._EMPTY_RUN_FALLBACK


def _session_last_role(session_id: str) -> str:
    """Sidste persisterede besked-rolle for en session (idempotens for invarianten)."""
    try:
        from core.runtime.db import connect
        with connect() as conn:
            row = conn.execute(
                "SELECT role FROM chat_messages WHERE session_id = ? "
                "ORDER BY id DESC LIMIT 1", (str(session_id or ""),)).fetchone()
        if not row:
            return ""
        return str((row[0] if not isinstance(row, dict) else row.get("role")) or "")
    except Exception:  # self-safe: ukendt sidste-rolle er aerligt tom, ikke en gaettet vaerdi
        return ""


def _guarantee_visible_outcome(run: "_vr.VisibleRun") -> None:
    """LIVSCYKLUS-INVARIANT (Bjørn 29. jun, #1): en completed INTERAKTIV run må ALDRIG
    ende uden synligt output. Når et run lukker 'completed' uden at have persisteret et
    assistant-svar (tavs cut — uanset hvilket lag der svigtede: tom first-pass,
    kortslutning, tom followup-runde), persistér en ærlig fallback så brugeren ALDRIG
    ser tomhed. Det dræber HELE den tavse-cut-klasse ved konvergens-punktet, uafhængigt
    af rod-årsag (#2 gjorde den synlig — dette gør den ufarlig).

    Idempotent: springer over hvis sidste besked allerede er assistant (bruger fik svar).
    Autonome runs må gerne ende tomt. ALDRIG kaste ind i run-finaliseringen."""
    try:
        if run.autonomous or not run.session_id:
            return
        _last_role = _session_last_role(run.session_id)
        if _last_role == "assistant":
            return
        _persist_session_assistant_message(run, _survival_or_fallback())
    except Exception:  # self-safe: en tabt assistant-besked maa ikke vaelte afslutningen
        pass


def _stemple_afslutning_synkront(
    run_id: str, *, status: str, finished_at: str, error: str | None = None
) -> None:
    """Skriv ``finished_at`` + ``status`` SYNKRONT — luk race-vinduet mod sweepen.

    Målt 3/10-2026: fire af dagens syv ``interrupted``-stempler sad på ture der
    HAVDE svaret. Rækkefølgen var: svaret skrives til ``chat_messages``
    (synkront), ``finished_at`` beregnes — og rækken i ``visible_runs`` skrives
    i en daemon-tråd bagefter. Ramte en nedlukning vinduet imellem, spurgte
    ``run_er_terminal`` «er runnet slut?» om en række der stadig stod ``running``
    med tom ``finished_at``, fik «nej», og stemplede et færdigt run som afbrudt.

    Vinduet er ikke mikroskopisk: kommentaren i ``set_last_visible_run_outcome``
    måler selv tråden til at kunne dække 1-15 s under WAL-pres.

    Ét UPDATE — ikke de tre INSERTs der blev flyttet til tråden 18/7. Det er kun
    ``visible_runs``-rækken som ``run_er_terminal`` læser der skal stå rigtigt;
    projektionerne (``visible_work_units``, ``visible_work_notes``) må fortsat
    følge i tråden. Ét UPDATE er hurtigt nok til at være synkront — det var de
    tre INSERTs under ét write-lock der ikke var.

    Rører KUN en række der ikke er afsluttet (``finished_at = ''``), så hverken
    et rigtigt udfald eller et sweep-stempel kan overskrives herfra. Self-safe:
    kaster aldrig.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return
    try:
        with connect() as conn:
            conn.execute(
                "UPDATE visible_runs SET status = ?, finished_at = ?, error = ? "
                "WHERE run_id = ? AND finished_at = ''",
                (
                    str(status or ""),
                    finished_at,
                    (_vr._bounded_error(error) if error else None),
                    rid,
                ),
            )
    except Exception:
        logger.debug("kunne ikke stemple afslutning synkront for %s", rid, exc_info=True)


#: (7/12-2026) Idempotens-vagt for HELE post-run-kæden — ikke kun cognitive-delen.
#:
#: ``set_last_visible_run_outcome`` kaldes fra ni terminale stier, og hvert kald
#: starter sin egen daemon-tråd der ender i ``_persist_visible_run_outcome``.
#: Uden en vagt her kørte de tunge bivirkninger igen for hvert kald:
#: ``write_private_terminal_layers`` havde ingen beskyttelse overhovedet, og
#: cognitive-vagten i ``visible_runs`` sad først EFTER de private lag. Målt
#: 7/12-2026: op til fire kald pr. run med sekunders mellemrum, 1639
#: personality_vector-kald fordelt på 13 run-id'er, $8,00 i ugen — og 478
#: ``daemon``-rækker bogført dobbelt.
#:
#: Vagten er in-memory og indsættelsesordnet: dobbeltfyringen sker inden for
#: sekunder i SAMME proces, så en genstart behøver ikke bevare den. Den er
#: loftet, så den ikke vokser ubegrænset i en langtkørende proces.
_POST_RUN_SEEN: dict[str, None] = {}
_POST_RUN_SEEN_MAX = 4096
_POST_RUN_LOCK = threading.Lock()


def _claim_post_run(run_id: str) -> bool:
    """Afgør atomisk om denne kørsel allerede har fået sin post-run-kæde.

    ``True`` for den FØRSTE kalder, ``False`` for alle senere. En tom
    ``run_id`` kan ikke deduplikeres og afvises derfor ikke — men et synligt
    run har altid en ``run_id``; den er primærnøgle i ``visible_runs``.

    HVORFOR TO LAG (7/12-2026): dict'en nedenfor er proces-lokal. api og
    runtime kalder begge ``_persist_visible_run_outcome`` for samme kørsel, så
    hver proces havde sit eget claim og dobbeltfyringen kunne overleve vagten.
    Kolonnen ``visible_runs.post_run_claimed_at`` giver det afgørende svar —
    atomisk på tværs af processer. Dict'en er forvagt: den sparer disken når
    samme proces spørger igen inden for sekunder.

    Kan claimet ikke skrives, kører kæden ALLIGEVEL. Et claim der fejler må
    ikke blive et nyt tavst stop for indre noter, vækst-noter og self-review —
    det ville bytte dobbeltfyring ud med tabte data.
    """
    rid = str(run_id or "")
    if not rid:
        return True
    with _POST_RUN_LOCK:
        if rid in _POST_RUN_SEEN:
            return False
    try:
        from core.runtime.db_visible import claim_post_run
        claimed = claim_post_run(rid)
    except Exception:
        logger.warning(
            "kunne ikke claim'e post-run-kaeden for %s — lader den koere "
            "frem for at standse den", rid[:24], exc_info=True)
        claimed = True
    if claimed:
        with _POST_RUN_LOCK:
            _POST_RUN_SEEN[rid] = None
            while len(_POST_RUN_SEEN) > _POST_RUN_SEEN_MAX:
                _POST_RUN_SEEN.pop(next(iter(_POST_RUN_SEEN)))
    return claimed


def _post_run_owner() -> str:
    """Denne proces' identitet til lease-ejerskab — ``<pid>:<starttid>``.

    Samme form som ``in_flight_runs.current_owner``: pid alene er ikke nok,
    for en genbrugt pid ville se ud som samme ejer. Starttiden gør identiteten
    entydig pr. proces-instans.

    Kan kilden ikke importeres, falder vi tilbage til pid alene — et svagere
    bevis, men bedre end ingen ejer. Fencing-tokenet er stadig det der afgør
    om en skrivning accepteres.
    """
    try:
        from core.services.in_flight_runs import current_owner
        return str(current_owner())
    except Exception:
        import os
        return f"{os.getpid()}:0"


def resume_post_run_chain(run_id: str) -> dict[str, object]:
    """Genoptag en afbrudt post-run-kæde for ét run — H3, 7/12-2026.

    Sweepen finder rækker med en udløbet lease; dette er den funktion der
    faktisk gør noget ved dem. Uden den er H1 og H2 korrekte men handlingsløse
    — præcis som D1 gjorde stage-tilstanden handlingsløs.

    ## Hvorfor `private_layers` kan genoptages og `cognitive` ikke altid

    ``visible_runs`` bar indtil 7/12-2026 **ingen** ``session_id``-kolonne.
    ``_update_cognitive_systems_async`` bruger session-id'et til at afgøre om
    kørslen er autonom (``auto-``-prefix). Uden det ville et autonomt run blive
    behandlet som en samtale, og daemonens eget prompt ville blive registreret
    som brugeradfærd — den fejl der blev rettet 1/10-2026.

    Kolonnen findes nu, sammen med brugerbeskedens preview, så genoptagelsen
    kan kalde samme sti som den normale afslutning. Rækker skrevet **før**
    ændringen bærer den ikke; for dem **abandonneres** stagen i stedet for at
    blive kørt med tomme data. Den bliver dermed synlig i
    ``exhausted_post_run_stages`` frem for at lyve om at være færdig.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return {"status": "skipped", "reason": "tom run_id"}
    from core.runtime.db_visible import (
        abandon_post_run_stage,
        claim_post_run_stage,
        fenced_stages_done,
        mark_post_run_stage_fenced,
        release_post_run_stage,
    )
    try:
        from core.runtime.db_visible import connect as _connect
        with _connect() as conn:
            row = conn.execute(
                "SELECT run_id, status, started_at, finished_at, capability_id, "
                "user_id, model, session_id, user_message_preview, text_preview "
                "FROM visible_runs WHERE run_id = ?", (rid,)
            ).fetchone()
    except Exception as exc:  # returneres som status til kalderen, ikke slugt
        return {"status": "error", "reason": f"kunne ikke læse run: {exc}"}
    if row is None:
        return {"status": "skipped", "reason": "run findes ikke"}
    faerdige = fenced_stages_done(rid)
    gjort: list[str] = []
    owner = _post_run_owner()

    if "private_layers" not in faerdige:
        tok = claim_post_run_stage(rid, "private_layers", owner)
        if not tok:
            return {"status": "contended", "reason": "en anden proces ejer stagen"}
        try:
            write_private_terminal_layers(
                run_id=rid,
                work_id=f"visible-work:{rid}",
                status=str(row[1] or "completed"),
                started_at=row[2],
                finished_at=str(row[3] or ""),
                user_message_preview=None,
                work_preview=None,
                capability_id=row[4],
            )
            mark_post_run_stage_fenced(rid, "private_layers", tok)
            gjort.append("private_layers")
        except Exception as exc:
            release_post_run_stage(rid, "private_layers", tok)
            return {"status": "error", "reason": f"private_layers: {exc}"}

    if "cognitive" not in faerdige:
        sid = str(row[7] or "")
        if not sid:
            # Rækker skrevet før 7/12-2026 bærer ikke session-id'et. Uden det
            # kan autonomi ikke afgøres, og et autonomt run behandlet som en
            # samtale registrerer daemonens eget prompt som brugeradfærd
            # (fejlen fra 1/10-2026). Vi abandonnerer i stedet for at gætte —
            # stagen bliver dermed synlig i `exhausted_post_run_stages`.
            abandon_post_run_stage(
                rid, "cognitive",
                "session_id findes ikke paa raekken (skrevet foer 7/12-2026); "
                "kan ikke afgoere om runnet er autonomt")
            gjort.append("cognitive:abandoned")
        else:
            tok = claim_post_run_stage(rid, "cognitive", owner)
            if not tok:
                return {"status": "contended", "reason": "en anden proces ejer stagen"}
            try:
                from core.services.visible_preview_crypto import reveal_preview
                # Samme kontrakt som den normale afslutning: claim, dispatch,
                # og lad workeren stemple via `completion`. Proces-vagten
                # frigives først her — efter claimet ejer vi stagen, så der er
                # intet løbende arbejde at beskytte, og en tidligere fejlet
                # worker må ikke blokere genoptagelsen for evigt.
                _vr._forget_cognitive_seen(rid)
                autonom = sid.startswith("auto-")
                bruger = reveal_preview(row[8], str(row[5] or "")) or ""
                svar = reveal_preview(row[9], str(row[5] or "")) or ""

                def _done(udfald: str = "unknown", _tok: int = tok) -> None:
                    """Kvittér stagen med det udfald workeren havde.

                    ``done`` stempler færdig. ``failed`` frigiver, så et nyt
                    forsøg kan tage den straks. ``unknown`` gør INTET: workeren
                    ved ikke om effekten landede, og en frigivelse ville sætte
                    sweep'en til at starte en tvilling på arbejde der måske er
                    i gang. Leasen udløber af sig selv.
                    """
                    if udfald == "done":
                        mark_post_run_stage_fenced(rid, "cognitive", _tok)
                    elif udfald == "failed":
                        release_post_run_stage(rid, "cognitive", _tok)

                _vr._update_cognitive_systems_async(
                    run_id=rid,
                    session_id=sid,
                    model=str(row[6] or ""),
                    user_message="" if autonom else bruger,
                    assistant_response=svar,
                    outcome_status=str(row[1] or "completed"),
                    user_id=str(row[5] or ""),
                    completion=_done,
                )
                gjort.append("cognitive:dispatched")
            except Exception as exc:
                release_post_run_stage(rid, "cognitive", tok)
                return {"status": "error", "reason": f"cognitive: {exc}"}

    return {"status": "ok", "stages": gjort}


def sweep_post_run_stages(limit: int = 20) -> dict[str, object]:
    """Find og genoptag forældreløse post-run-stages — H3, 7/12-2026.

    Kaldes periodisk. Findes der ingen sweep, kan en stage hvis lease er udløbet
    ligge for evigt: ingen proces ejer den, og ingen leder efter den. Det var
    nøjagtigt tilstanden før denne funktion — ``post_run_claimed_at`` blev
    nævnt i to filer og læst af ingen.

    Returnerer en optælling, ikke en påstand om succes: ``resumed`` er antallet
    af runs hvor mindst én stage blev gjort færdig, ``failed`` hvor genoptagelsen
    selv fejlede. Begge tal skal kunne ses, for en sweep der kun rapporterer
    succes gør et evigt-fejlende run usynligt.
    """
    from core.runtime.db_visible import (
        orphaned_post_run_runs,
        stale_post_run_stages,
    )
    kandidater = stale_post_run_stages(limit=limit)
    runs: dict[str, None] = {}
    for k in kandidater:
        runs.setdefault(str(k.get("run_id") or ""), None)
    # H8 (7/12-2026): et run der døde FØR sit første claim har ingen
    # stage-række, og `stale_post_run_stages` kan derfor ikke finde den —
    # uanset hvor længe den venter. Målt i drift: syv af otte runs efter den
    # nyeste udrulning havde seks stage-rækker, det ottende havde nul og lå
    # død. Uden denne gren var H3's genoptagelse blind for netop det scenarie
    # den blev bygget til.
    foraeldreloese = orphaned_post_run_runs(limit=limit)
    for r in foraeldreloese:
        runs.setdefault(str(r.get("run_id") or ""), None)
    if not runs:
        return {"status": "ok", "candidates": 0, "resumed": 0,
                "abandoned": 0, "failed": 0}
    resumed = 0
    abandoned = 0
    failed = 0
    for rid in runs:
        if not rid:
            continue
        try:
            out = resume_post_run_chain(rid)
        except Exception:
            logger.warning(
                "sweep_post_run_stages: genoptagelse af %s kastede",
                rid[:24], exc_info=True)
            failed += 1
            continue
        if out.get("status") == "ok":
            # ``ok`` betyder «kæden blev behandlet», ikke «arbejdet blev gjort».
            # MÅLT 7/12-2026 i drift: 20 runs fra 5/12 blev alle abandoned
            # (session_id mangler på rækker skrevet før 7/12), og sweep'en
            # rapporterede alligevel ``resumed: 20``. Et tal der tæller det
            # modsatte af hvad det hedder er samme fejlform som hele opgaven
            # handler om, så de to udfald tælles hver for sig.
            stages = [str(s) for s in (out.get("stages") or [])]
            if any(not s.endswith(":abandoned") for s in stages):
                resumed += 1
            else:
                abandoned += 1
        elif out.get("status") == "error":
            failed += 1
    return {
        "status": "ok",
        "candidates": len(kandidater) + len(foraeldreloese),
        "runs": len(runs),
        "resumed": resumed,
        "abandoned": abandoned,
        "failed": failed,
    }


def set_last_visible_run_outcome(
    run: "_vr.VisibleRun",
    *,
    status: str,
    error: str | None = None,
    text_preview: str | None = None,
) -> None:
    from core.services.visible_preview_crypto import preview_til_skrivning
    text_preview = preview_til_skrivning(text_preview, lambda t: t)
    finished_at = datetime.now(UTC).isoformat()
    outcome = {
        "run_id": run.run_id,
        "lane": run.lane,
        "provider": run.provider,
        "model": run.model,
        "status": status,
        "finished_at": finished_at,
        # Ejeren foelger med ud af processen, saa den friske tekst kan
        # afproeves mod SAMME noegle-graense som DB-raekken. Uden den kan en
        # laeser ikke afgoere om teksten er et svar eller chiffertekst —
        # `svar_for_run` returnerede den foer raat.
        "user_id": str(getattr(run, "user_id", "") or ""),
        "session_id": str(getattr(run, "session_id", "") or ""),
    }
    if error:
        outcome["error"] = error
    if text_preview:
        outcome["text_preview"] = text_preview
    # State-global _LAST_VISIBLE_RUN_OUTCOME bor i main (visible_runs) og læses af
    # get_last_visible_run_outcome dér. Skriv via _vr så det er SAMME objekt.
    _vr._LAST_VISIBLE_RUN_OUTCOME = outcome
    # ── Tur-integritets-verifikator (2026-06-23, Bjørn: ÉT runtime-checkpoint) ──
    # ALLE terminale stier (tool/no-tool/agentisk/non-agentisk) lander her med
    # status+preview. Et 'completed' run UDEN noget ægte svar = empty completion,
    # uanset sti/provider/model. Den agentiske guard fangede KUN den agentiske gren
    # → GLM's tekstløse-uden-tools cut smuttede udenom (verificeret 23. jun). Nu
    # fanget CENTRALT, det ene sted alle stier konvergerer. Self-safe; fyrer aldrig
    # på fejl/interrupted (egen håndtering) eller når preview faktisk har indhold.
    try:
        _ti_prev = str(text_preview or "").strip()
        if _ti_prev in ("[tool calls only]", "[Completed]", "[tool calls only]."):
            _ti_prev = ""
        if status == "completed" and not _ti_prev:
            from core.services import followup_observer as _fo_ti
            _fo_ti.note_empty_completion(
                run.run_id, provider=run.provider, model=run.model,
                session_id=run.session_id or "", path="unified_checkpoint")
            # #1 LIVSCYKLUS-INVARIANT: aldrig tavs tomhed — persistér fallback hvis
            # brugeren ikke fik et svar (idempotent + self-safe).
            _guarantee_visible_outcome(run)
    except Exception:  # self-safe: livscyklus-invarianten maa ikke vaelte turen
        pass
    # 2026-07-18 (hang-fix, målt): _persist_visible_run_outcome gør 3 DB-INSERTs under ÉT
    # write-lock. Under WAL-contention (2,7GB events-tabel + samtidige daemon/heartbeat/
    # inner-voice-writes) blokerede det 1-15s SYNKRONT lige efter svaret, FØR stream-luk →
    # "jarvis→tool→svar→hänger" (turn-trace: finalize-enter→after-outcome = 15,16s). Den
    # load-bearing del (in-memory _LAST_VISIBLE_RUN_OUTCOME + empty-completion-guard) er
    # ALLEREDE kørt synkront ovenfor; DB-projektionen (MC-dashboard/visible_runs) behøver
    # ikke blokere svaret. Kør den i en daemon-tråd så streamen lukker med det samme.
    # ── LUK RACE-VINDUET (3/10-2026) ────────────────────────────────────────
    # Rækken skrives i en daemon-tråd herunder for ikke at blokere svaret. Men
    # `run_er_terminal` læser netop DEN række — og nedluknings-sweepen spørger
    # den. Står rækken stadig `running` med tom `finished_at` når sweepen
    # spørger, stempler den et run der lige har svaret som afbrudt.
    # Ét synkront UPDATE lukker vinduet; den tunge projektion bliver i tråden.
    _stemple_afslutning_synkront(
        run.run_id, status=status, finished_at=finished_at, error=error)
    import threading as _t_outcome
    # 14/11-2026: afgøres HER, synkront. Sporet er en global; når tråden kører,
    # kan en senere kørsel have overskrevet det, og så ville målingen svare for
    # en anden kørsel.
    from core.services.visible_run_trace import run_never_reached_model
    _no_model_call = run_never_reached_model(run.run_id, text_preview)
    _t_outcome.Thread(
        target=_persist_visible_run_outcome,
        args=(run,),
        kwargs=dict(status=status, finished_at=finished_at,
                    text_preview=text_preview, error=error,
                    no_model_call=_no_model_call),
        name=f"outcome-persist-{str(run.run_id)[:10]}", daemon=True,
    ).start()


def persist_visible_run_start(run: "_vr.VisibleRun") -> None:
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
    profil_navn, profil_hash, profil_version = _profil_for_raekken(run)
    try:
        with connect() as conn:
            _sikr_profil_kolonner(conn)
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
                    datetime.now(UTC).isoformat(),
                    protect_preview(_preview_text(getattr(run, "user_message", "") or ""), member),
                    profil_navn, profil_hash, profil_version,
                    str(getattr(run, "user_id", "") or ""),
                    str(getattr(run, "tool_scope", "") or ""),
                    str(getattr(run, "session_id", "") or ""),
                    protect_preview(_preview_text(getattr(run, "user_message", "") or ""), member),
                ),
            )
    except Exception:
        logger.debug("kunne ikke skrive start-raekken for %s", rid, exc_info=True)



def _sikr_profil_kolonner(conn) -> None:
    """Doven migration — samme moenster som `kind` paa chat_sessions.

    Tre kolonner, fordi exit-kriteriet kraever baade version OG hash: hashen
    siger HVILKE regler, versionen siger hvordan de skal laeses. Navnet er med
    for at kunne laese en raekke uden at slaa hashen op.
    """
    for kolonne, definition in (
        ("profile_name", "TEXT NOT NULL DEFAULT ''"),
        ("profile_hash", "TEXT NOT NULL DEFAULT ''"),
        ("profile_schema_version", "INTEGER NOT NULL DEFAULT 0"),
    ):
        try:
            conn.execute(f"ALTER TABLE visible_runs ADD COLUMN {kolonne} {definition}")
        except Exception:
            pass  # findes allerede
    # INTET tilbagefyld. Gamle raekker koerte foer profilerne fandtes, og en
    # gaettet profil paa en historisk koersel ville vaere praecis den slags
    # «sandhed» man ikke kan efterproeve. Tom streng betyder aerligt «ukendt».


def _profil_for_raekken(run) -> tuple[str, str, int]:
    """(navn, hash, skema-version) for koerslen. Selv-sikker.

    Kan profilen ikke afgoeres, gemmes tomme vaerdier frem for et gaet. En
    forkert profil paa raekken er vaerre end ingen: den ville se ud som viden.
    """
    try:
        from core.runtime.run_profile import profil_for
        p = profil_for(run)
        return p.navn, p.hash, int(p.skema_version)
    except Exception:
        logger.debug("kunne ikke afgoere profil for koerslen", exc_info=True)
        return "", "", 0

def stamp_visible_run_interrupted(run_id: str, *, reason: str = "") -> bool:
    """Stempl en ``running``-række som ``interrupted`` — kun hvis den stadig kører.

    Smal og idempotent: rører ALDRIG en række der allerede har en terminal
    status, så et rigtigt udfald ikke kan overskrives af en sweep der kommer
    bagefter. Kaldes fra de to steder der allerede VED at et run blev dræbt:
    nedluknings-sweepen i ``app.py`` og boot-reconcileren. Returnerer True hvis
    rækken faktisk blev stemplet. Self-safe: kaster aldrig.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return False
    try:
        with connect() as conn:
            cur = conn.execute(
                "UPDATE visible_runs SET status = 'interrupted', finished_at = ?, "
                "error = ? WHERE run_id = ? AND status = 'running'",
                (
                    datetime.now(UTC).isoformat(),
                    str(reason or "")[:200] or None,
                    rid,
                ),
            )
            stemplet = bool(cur.rowcount)
            if stemplet:
                from core.services.visible_work_settlement import settle_terminal_work

                settle_terminal_work(conn, run_id=rid)
    except Exception:
        logger.debug("kunne ikke stemple %s interrupted", rid, exc_info=True)
        return False

    # ── SIG DET HØJT (14/9-2026) ────────────────────────────────────────────
    # Bjørn, efter at værten crashede to gange på tre minutter: «Et run må
    # aldrig dø».
    #
    # Genoptagelsen FINDES — `living_executive` planlægger en self-wakeup på
    # «Resume from interrupted visible run» — men den lytter efter eventet
    # `runtime.visible_run_interrupted`, og det blev udsendt ÉT sted: inde i
    # grenen for UDBYDER-fejl. Denne funktion lavede en bar UPDATE og tav.
    #
    # Og den kaldes præcis dér hvor det gør mest ondt: fra boot-reconcileren,
    # altså når en kørsel døde SAMMEN MED sin proces. Målt i aften: kørslen
    # der døde kl. 20:20 blev stemplet, og NUL self-wakeups fyrede. En kørsel
    # dræbt af et crash lå død for evigt, fordi det eneste der kunne vække den
    # var en udbyder-fejl — ikke en død.
    #
    # KUN når en række faktisk blev rørt. Sweepen kører ved hver opstart, og
    # udsendte den hver gang, ville én død kørsel vække Jarvis igen og igen.
    #
    # Udsendelsen må aldrig vælte stemplingen: en række der bliver stående
    # «running» blokerer næste tur, og det er værre end en tabt genoptagelse.
    if stemplet:
        try:
            event_bus.publish(
                "runtime.visible_run_interrupted",
                {
                    "run_id": rid,
                    "summary": str(reason or "")[:200],
                    "error": str(reason or "")[:200],
                    "kilde": "stamp_visible_run_interrupted",
                },
            )
        except Exception:
            logger.debug("kunne ikke udsende afbrydelsen for %s", rid, exc_info=True)
    return stemplet


def stamp_visible_run_superseded(run_id: str, *, reason: str = "") -> bool:
    """Luk en afløst række hvis genoptagelse skete under et andet run_id.

    ## Hullet (målt 25/9-2026)

    Et run der afbrydes midt i skrives til ``visible_runs`` med
    ``status='recovering'`` OG ``finished_at`` sat: journalen skal kunne
    genoptage det, men rækken beskriver en kørsel der ER slut. Genoptagelsen
    sker imidlertid under et NYT run_id (målt i loggen: «genoptog
    visible-1eb18b… som run visible-ddcc9dea…») — så den gamle række bliver
    aldrig rørt igen.

    ``stamp_visible_run_interrupted`` kan ikke bruges her: den kræver med vilje
    ``status='running'``, så et rigtigt udfald ikke kan overskrives. ``recovering``
    er ikke terminal — men den er heller ikke «i gang».

    Målt: 83 rækker stod ``recovering`` med ``finished_at`` sat, jævnt fordelt
    over ni dage (4–17 pr. dag) — og **76 af dem fandtes slet ikke i journalen**
    længere. Kun to havde en aktiv post. Uden denne vej er ``recovering`` en
    blindgyde i tabellen.

    ``interrupted`` er det ærlige svar: kørslen blev afbrudt, og resten lever i
    journalen under et andet run_id. ``settlement_shadow`` normaliserer allerede
    ``recovering`` → ``interrupted``, så de to lag siger nu det samme.

    ## Også ``running`` (målt 6/10-2026)

    ``recovering`` var ikke den eneste blindgyde. Genoptagelses-dispatcheren
    afregnede kun journal-posten, så en kørsel der døde UDEN at nå sin egen
    afslutning blev liggende ``running`` med tom ``finished_at``:
    ``visible-bd1727a4`` stod sådan uden ét eneste ``costs``-opslag, mens dens
    fortsættelse ``visible-3433cf05`` kørte færdig med 16. Først
    ``_ryd_visible_drift`` lukkede den 30 minutter senere — og indtil da
    blokerede den genstarts-vagten, altså hvert deploy.

    Derfor dækker WHERE nu begge tilstande. ``finished_at`` sættes KUN hvis den
    er tom: en ``recovering``-række har den allerede, og den er sand.

    ## Hvorfor netop denne, og ikke ``stamp_visible_run_interrupted``

    Den anden udsender ``runtime.visible_run_interrupted``, og
    ``living_executive`` planlægger en self-wakeup på det event («Resume from
    interrupted visible run»). Kaldt fra dispatcherens succes-sti ville den
    altså bede om en genoptagelse af noget der LIGE blev genoptaget. Denne er
    tavs med vilje — rækken er afløst, ikke efterladt.

    Rører aldrig ``error``: den er allerede sat og sand. Kalderen afgør om
    rækken er forældreløs; denne funktion stempler kun. Self-safe: kaster aldrig.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return False
    try:
        with connect() as conn:
            cur = conn.execute(
                "UPDATE visible_runs SET status = 'interrupted', "
                "finished_at = CASE WHEN finished_at = '' OR finished_at IS NULL "
                "THEN ? ELSE finished_at END "
                "WHERE run_id = ? AND status IN ('recovering', 'running')",
                (datetime.now(UTC).isoformat(), rid),
            )
            stemplet = bool(cur.rowcount)
            if stemplet:
                from core.services.visible_work_settlement import settle_terminal_work

                settle_terminal_work(conn, run_id=rid)
    except Exception:
        logger.debug(
            "kunne ikke lukke afloest raekke %s", rid, exc_info=True)
        return False
    if stemplet:
        logger.info(
            "visible_runs: %s var afloest under et andet run_id — "
            "stemplet 'interrupted' (%s)", rid, str(reason or "")[:120])
    return stemplet


def _persist_visible_run_outcome(
    run: "_vr.VisibleRun",
    *,
    status: str,
    finished_at: str,
    text_preview: str | None = None,
    error: str | None = None,
    no_model_call: bool = False,
) -> None:
    controller = _vr.get_visible_run_controller(run.run_id)
    shared = _vr._get_visible_run_control(run.run_id)
    started_at = controller.started_at if controller else shared.get("started_at")
    capability_id = controller.last_capability_id if controller else shared.get("capability_id")
    user_message_preview = controller.user_message_preview if controller else shared.get("current_user_message_preview")
    bounded_error = _vr._bounded_error(error) if error else None
    from core.services.visible_preview_crypto import (
        member_for_run, preview_til_skrivning, protect_preview,
    )
    text_preview = preview_til_skrivning(text_preview, lambda t: t)
    work_preview = text_preview or bounded_error
    member = member_for_run(run)
    stored_user_preview = protect_preview(user_message_preview, member) or ""
    stored_work_preview = protect_preview(work_preview, member)
    stored_text_preview = protect_preview(text_preview, member)
    stored_error = protect_preview(bounded_error, member)
    work_id = f"visible-work:{run.run_id}"
    note_id = f"visible-work-note:{run.run_id}"
    with connect() as conn:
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
    if no_model_call:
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
    _owner = _post_run_owner()
    faerdige = fenced_stages_done(run.run_id)

    if "private_layers" not in faerdige:
        _tok = claim_post_run_stage(run.run_id, "private_layers", _owner)
        if _tok:
            try:
                write_private_terminal_layers(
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
        logger.debug(
            "_persist_visible_run_outcome: %s har allerede kørt cognitive — "
            "springer den over", run.run_id,
        )
        return
    _tok_cognitive = claim_post_run_stage(run.run_id, "cognitive", _owner)
    if not _tok_cognitive:
        logger.debug(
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

    _vr._update_cognitive_systems_async(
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


# Bind the facade after exports exist: importing this module first must not
# make visible_runs re-export symbols from a partially initialized module.
import core.services.visible_runs as _vr  # noqa: E402
