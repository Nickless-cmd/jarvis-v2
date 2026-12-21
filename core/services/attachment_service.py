"""attachment_service — download, store, and read channel attachments.

Shared by discord_gateway and telegram_gateway. Handles all file I/O and
DB persistence so gateways contain no download/storage logic.
"""
from __future__ import annotations

import base64
import logging
import mimetypes
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from core.runtime.config import JARVIS_HOME

logger = logging.getLogger(__name__)

MAX_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB
_MAX_TEXT_CHARS = 8_000
_UPLOAD_ROOT = JARVIS_HOME / "uploads"

_ALLOWED_SEND_ROOTS: list[Path] = [
    JARVIS_HOME / "uploads",
    JARVIS_HOME / "workspaces",
]


def _allowed_send_roots() -> list[Path]:
    """Rødder et fil-svar må sendes fra — beregnet ved KALD, ikke ved import.

    Den genererede billed-mappe (`shared_dir()/memory/generated`, hvor både
    openrouter_image og pollinations_image lægger filer) resolves dynamisk:
    `shared_dir()` læser HOME ved kald. En statisk kopi ville derfor pege på
    det forkerte træ i det øjeblik HOME flytter sig — og det gjorde den:
    målt 27/9-2026 gav `validate_send_path(<genereret .png>)` svaret
    (False, 'not-allowed'), mens en upload gik igennem. Uden denne rod
    fandtes der INGEN vej til at sende et genereret billede til en kanal.
    """
    rødder = list(_ALLOWED_SEND_ROOTS)
    try:
        from core.runtime.workspace_paths import shared_dir

        rødder.append(shared_dir() / "memory" / "generated")
    except Exception:
        logger.debug("kunne ikke resolve genereret-mappe", exc_info=True)
    return rødder


# ---------------------------------------------------------------------------
# Internal helpers (monkeypatchable in tests)
# ---------------------------------------------------------------------------

_DEFAULT_DOWNLOAD_HEADERS = {
    # Discord CDN (and Telegram via Bot API) reject the default Python-urllib
    # User-Agent as a bot. Use a stable Mozilla UA so attachments fetch.
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
}


def _http_download(url: str, headers: dict[str, str] | None) -> bytes:
    merged = dict(_DEFAULT_DOWNLOAD_HEADERS)
    if headers:
        merged.update(headers)
    req = urllib.request.Request(url, headers=merged)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def _http_download_bounded(url: str, headers: dict[str, str] | None) -> bytes:
    """Fetch only Discord CDN HTTPS URLs, without redirects or unbounded reads."""
    from urllib.parse import urlsplit
    import time
    parsed = urlsplit(str(url or ''))
    if (parsed.scheme != 'https' or parsed.hostname not in {'cdn.discordapp.com', 'media.discordapp.net'}
            or parsed.username or parsed.password or parsed.port not in (None, 443)
            or not parsed.path.startswith('/attachments/')):
        raise ValueError('unsupported attachment source')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, response_headers, newurl):
            return None
    merged = dict(_DEFAULT_DOWNLOAD_HEADERS)
    if headers:
        merged.update(headers)
    req = urllib.request.Request(url, headers=merged)
    deadline = time.monotonic() + 30.0
    parts = []
    total = 0
    with urllib.request.build_opener(NoRedirect).open(req, timeout=5) as resp:
        while True:
            if time.monotonic() >= deadline:
                raise TimeoutError('attachment download deadline')
            part = resp.read1(min(65536, MAX_SIZE_BYTES + 1 - total))
            if time.monotonic() >= deadline:
                raise TimeoutError('attachment download deadline')
            if not part:
                return b''.join(parts)
            total += len(part)
            if total > MAX_SIZE_BYTES:
                raise ValueError('attachment too large')
            parts.append(part)


def _db_store(
    *,
    attachment_id: str,
    session_id: str,
    channel_type: str,
    filename: str,
    mime_type: str,
    size_bytes: int,
    local_path: str,
    source_url: str,
) -> None:
    from core.runtime.db import (
        _ensure_channel_attachments_table,
        connect,
        store_channel_attachment,
    )
    with connect() as conn:
        _ensure_channel_attachments_table(conn)
        store_channel_attachment(
            conn=conn,
            attachment_id=attachment_id,
            session_id=session_id,
            channel_type=channel_type,
            filename=filename,
            mime_type=mime_type,
            size_bytes=size_bytes,
            local_path=local_path,
            source_url=source_url,
        )
        conn.commit()


def _db_get(attachment_id: str) -> dict | None:
    from core.runtime.db import (
        _ensure_channel_attachments_table,
        connect,
        get_channel_attachment,
    )
    with connect() as conn:
        _ensure_channel_attachments_table(conn)
        return get_channel_attachment(conn=conn, attachment_id=attachment_id)


def _db_list(session_id: str, limit: int) -> list[dict]:
    from core.runtime.db import (
        _ensure_channel_attachments_table,
        connect,
        list_channel_attachments,
    )
    with connect() as conn:
        _ensure_channel_attachments_table(conn)
        return list_channel_attachments(conn=conn, session_id=session_id, limit=limit)


def list_image_attachments(
    *, user_id: str | None = None, limit: int = 200, session_id: str | None = None,
) -> list[dict]:
    """List billed-attachments til galleriet (#6).

    Scoping pr. bruger som chat_sessions: user_id sat → kun billeder i
    sessioner brugeren deltog i. user_id=None → alle (owner/legacy).

    `session_id` snævrer til ÉN samtale. Udeladt betyder ALT — samme regel som
    `user_id` og som `kind` på chat_sessions: en ny parameter må ikke
    stiltiende smalne det eksisterende kaldere allerede får.

    `channel_type` kommer med ud, så den der viser billederne kan skelne dem
    Jarvis lavede fra dem brugeren sendte. Uden det felt ville galleriet være
    en bunke uden ophav.
    """
    from core.runtime.db import _ensure_channel_attachments_table, connect
    uid = (user_id or "").strip()
    sid = (session_id or "").strip()
    lim = max(1, min(int(limit or 200), 500))
    with connect() as conn:
        _ensure_channel_attachments_table(conn)
        if uid:
            rows = conn.execute(
                """
                SELECT attachment_id, session_id, filename, mime_type, created_at,
                       channel_type
                FROM channel_attachments ca
                -- Bevidst KUN billeder: begge klienter tegner denne liste som
                -- et galleri af <img>. En video her ville blive et tomt felt.
                -- Video vises i tråden via blokken, ikke i galleriet.
                WHERE ca.mime_type LIKE 'image/%'
                  AND (? = '' OR ca.session_id = ?)
                  AND EXISTS (
                      SELECT 1 FROM chat_messages mu
                      WHERE mu.session_id = ca.session_id AND mu.user_id = ?
                  )
                ORDER BY ca.created_at DESC LIMIT ?
                """,
                (sid, sid, uid, lim),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT attachment_id, session_id, filename, mime_type, created_at,
                       channel_type
                FROM channel_attachments
                WHERE mime_type LIKE 'image/%'
                  AND (? = '' OR session_id = ?)
                ORDER BY created_at DESC LIMIT ?
                """,
                (sid, sid, lim),
            ).fetchall()
    return [dict(r) for r in rows]


GENERERET = "generated"


def _send_generated_to_channel(session_id: str, local_path: str) -> None:
    """Send et NYLIGT genereret billede til den kanal sessionen hører til.

    ## Hvorfor den findes

    Målt 27/9-2026: Bjørn bad om et billede på Discord. Det blev genereret
    (1.240.612 bytes) og registreret — og var usynligt. Der findes ingen
    automatisk kobling fra `openrouter_image` til en kanal, og
    `validate_send_path` afviste end ikke stien manuelt. Jarvis skrev
    «Der er den, Bjørn! 🎨» om noget Bjørn ikke kunne se.

    Desk viser billedet fordi SSE-streamen bærer en `image`-blok. Discord har
    ingen blok-rendering — der SKAL en fil-vedhæftning til.

    Koblingen hører her og ikke i hvert værktøj: `register_generated_image`
    er det fælles punkt for både openrouter_image og pollinations_image, så
    én ændring dækker begge.

    Self-safe og tavs: fejler opslaget eller afsendelsen, er billedet stadig
    registreret og synligt i tråden. En kanal-fejl må aldrig kunne vælte en
    generering der lykkedes.
    """
    try:
        from core.services.discord_scoped_output import is_scoped_session
        from core.services.discord_dm_authority import bound_session
        if bound_session() or is_scoped_session(session_id):
            logger.info('generated Discord attachment withheld pending scoped release')
            return
        # Doven import: discord_gateway importerer attachment_service (via
        # validate_send_path), så en top-level import ville lukke en cirkel.
        from core.services.discord_gateway import (
            get_discord_channel_for_session,
            send_discord_file,
        )

        kanal = get_discord_channel_for_session(session_id)
        if not kanal:
            return
        send_discord_file(
            channel_id=int(kanal),
            text="",
            file_path=local_path,
        )
    except Exception:
        logger.debug(
            "register_generated_image: kunne ikke sende til kanal", exc_info=True
        )


def register_generated_media(
    *, local_path: str, mime_type: str = "application/octet-stream",
    source_url: str = "", session_id: str | None = None,
) -> str:
    """Gør en fil Jarvis LAVEDE synlig — returnerer attachment_id, ellers "".

    ## Hvorfor den findes

    Målt 12/9-2026 på runtime: `channel_attachments` havde 72 billeder, og
    ALLE var uploads. Billeder Jarvis genererede blev skrevet til
    `workspaces/<bruger>/memory/generated/` med en sidecar der ikke kender
    nogen session — og de 392 assistent-beskeder med billed-blokke havde
    tilsammen NUL af typen `image`. Han kunne altså lave et billede man aldrig
    kunne se.

    Filen bliver liggende hvor den er; det er kun opslaget der mangler.

    ## Hvorfor den ikke længere hedder «image» (28/9-2026)

    Den hed `register_generated_image` og tog alligevel `mime_type` som
    parameter — navnet løj om hvad den kunne. Video-værktøjet kaldte den slet
    ikke, så en genereret video kunne aldrig nå tråden. Nu er den medie-agnostisk,
    og `register_generated_image` står tilbage som en tynd indpakning, fordi
    både `openrouter_image_tools` og `pollinations_tools` kalder det navn.

    Bemærk hvad der IKKE blev generaliseret: `list_image_attachments` (som
    fodrer galleriet i begge klienter) og `image_data_url` (modellens egne
    øjne). Galleriet tegner `<img>`, og en video i en vision-prompt er ikke
    en ting. De to filtrerer stadig med vilje på `image/`.

    Self-safe og tavs på fejl: en registrering der slår fejl må aldrig kunne
    vælte den generering der lykkedes. Værktøjet svarer stadig med stien.
    """
    from pathlib import Path as _P
    from uuid import uuid4
    try:
        sti = _P(str(local_path))
        if not sti.exists():
            return ""
        if session_id is None:
            from core.services.session_context_resolve import aktiv_session_id
            session_id = aktiv_session_id()
        sid = str(session_id or "").strip()
        # UDEN en session ville filen staa uden ophav og dukke op i ENHVER
        # samtales liste. Hellere ikke registrere den.
        if not sid:
            return ""
        aid = uuid4().hex
        _db_store(
            attachment_id=aid,
            session_id=sid,
            channel_type=GENERERET,
            filename=sti.name,
            mime_type=mime_type or "application/octet-stream",
            size_bytes=int(sti.stat().st_size),
            local_path=str(sti),
            source_url=source_url or "",
        )
    except Exception:
        logger.debug("register_generated_media: kunne ikke registrere", exc_info=True)
        return ""
    # UDEN FOR try: rækken er skrevet, og en kanal-fejl må ikke koste
    # attachment_id'et. Billedet er synligt i tråden uanset hvad Discord gør.
    _send_generated_to_channel(sid, str(sti))
    return aid


def register_generated_image(
    *, local_path: str, mime_type: str = "image/jpeg", source_url: str = "",
    session_id: str | None = None,
) -> str:
    """Bagudkompatibelt navn. Se :func:`register_generated_media`."""
    return register_generated_media(
        local_path=local_path, mime_type=mime_type or "image/jpeg",
        source_url=source_url, session_id=session_id,
    )


def attachment_visible_to_user(attachment_id: str, user_id: str | None) -> bool:
    """Privacy-cluster GENNEM Centralen (observe): cross-user attachment-adgangs-beslutning
    synlig pr. attachment/bruger — UDEN at røre logikken. Self-safe."""
    visible = _attachment_visible_to_user_impl(attachment_id, user_id)
    try:
        from core.services.central_core import central
        central().observe({
            "cluster": "privacy", "nerve": "attachment_access",
            "attachment_id": str(attachment_id or ""),
            "user_id": str(user_id or ""), "visible": bool(visible),
        })
    except Exception:
        pass
    return visible


def _attachment_visible_to_user_impl(attachment_id: str, user_id: str | None) -> bool:
    """Må denne bruger se attachment'et? user_id tom → ja (owner/legacy).
    Ellers: kun hvis brugeren deltog i attachment'ets session."""
    uid = (user_id or "").strip()
    if not uid:
        return True
    row = _db_get(attachment_id)
    if not row:
        return False
    sid = str(row.get("session_id") or "")
    if not sid:
        return False
    from core.runtime.db import connect
    with connect() as conn:
        hit = conn.execute(
            "SELECT 1 FROM chat_messages WHERE session_id = ? AND user_id = ? LIMIT 1",
            (sid, uid),
        ).fetchone()
    return hit is not None


_GENERIC_IMAGE_PROMPT = "Beskriv indholdet af dette billede kortfattet på dansk."


def _call_vision(image_b64: str, *, model: str, prompt: str | None = None) -> str:
    """Send billedet til den VALGTE vision-backend.

    2026-09-05: gik foer altid til ollama. Nu afgoer `vision_provider` i
    runtime.json det (eller modelnavnet, hvis noeglen ikke er sat), saa Bjoern
    kan vaelge DeepSeeks vision-variant — samme model som den der svarer ham,
    bare med syn, til samme pris pr. token. Se core/services/vision_backend.py.
    """
    from core.services.vision_backend import describe, resolve_vision_target
    # 2026-09-05: bruger den model Bjoern har VALGT i composeren naar den selv
    # kan se — saa oejnene sidder i den model der svarer ham. Ellers den
    # konfigurerede vision-model, som hidtil. `model`-argumentet respekteres
    # stadig, saa kaldsteder der bevidst vaelger en model ikke overrules.
    provider, target, _src = resolve_vision_target()
    if not model:
        model = target
    # Provideren hoerer til modellen: er der givet en ANDEN model end den vi
    # lige resolvede, skal provideren udledes af DEN — ikke arves.
    if model != target:
        provider = ""
    return describe(image_b64=image_b64, model=model, provider=provider,
                    prompt=prompt or _GENERIC_IMAGE_PROMPT)["text"]


def _vision_model() -> str:
    # Pull from runtime.json — single source of truth for which model handles
    # vision. Falls back to a model that actually exists on the local Ollama
    # box (3b, not 7b — 7b was the historical default but isn't installed).
    try:
        from core.runtime.secrets import read_runtime_key
        cfg_model = read_runtime_key("vision_model_name")
        if cfg_model:
            return str(cfg_model)
    except Exception:
        # Falder videre til _DEFAULT_MODEL. Uden et spor kan man ikke se at
        # runtime.json var ulaeselig — kun at den valgte model ikke blev brugt,
        # hvilket ligner «Bjørn har ikke valgt nogen».
        logger.warning(
            "attachment_service: kunne ikke laese vision_model_name — falder "
            "videre til standardmodellen", exc_info=True,
        )
    try:
        from core.services.visual_memory import _DEFAULT_MODEL
        return _DEFAULT_MODEL
    except Exception:
        # Baade config OG standarden fejlede, saa vi lander paa en hardkodet
        # model der maaske slet ikke er installeret paa boksen.
        logger.warning(
            "attachment_service: kunne ikke laese _DEFAULT_MODEL — bruger "
            "hardkodet 'qwen2.5vl:3b'", exc_info=True,
        )
        return "qwen2.5vl:3b"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def download_and_store(
    *,
    url: str,
    filename: str,
    mime_type: str,
    size_bytes: int,
    session_id: str,
    channel_type: str,
    http_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Download file from URL and persist to uploads/ + DB.

    Returns {"status": "ok", "attachment_id": str, "local_path": str}
         or {"status": "error", "reason": str}
    """
    from core.services.discord_dm_authority import bound_identity
    dm = bound_identity()
    if dm is not None:
        from core.services.discord_dm_attachments import ingest
        return ingest(dm, url=url, filename=filename, mime_type=mime_type,
                      size_bytes=size_bytes, session_id=session_id,
                      channel_type=channel_type, headers=http_headers)
    if size_bytes > MAX_SIZE_BYTES:
        return {"status": "error", "reason": "too_large", "size_bytes": size_bytes}

    attachment_id = str(uuid.uuid4())
    dest_dir = _UPLOAD_ROOT / session_id
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning("attachment_service: mkdir failed: %s", exc)
        return {"status": "error", "reason": "disk_error"}

    safe_filename = Path(filename).name or "file"
    local_path = dest_dir / f"{attachment_id}_{safe_filename}"

    try:
        data = _http_download(url, http_headers)
    except Exception as exc:
        logger.warning("attachment_service: download failed for %s: %s", url, exc)
        return {"status": "error", "reason": "download_failed"}

    try:
        local_path.write_bytes(data)
    except OSError as exc:
        logger.warning("attachment_service: write failed: %s", exc)
        return {"status": "error", "reason": "disk_error"}

    if not mime_type:
        mime_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"

    try:
        _db_store(
            attachment_id=attachment_id,
            session_id=session_id,
            channel_type=channel_type,
            filename=safe_filename,
            mime_type=mime_type,
            size_bytes=len(data),
            local_path=str(local_path),
            source_url=url,
        )
    except Exception as exc:
        logger.warning("attachment_service: db store failed: %s", exc)

    return {
        "status": "ok",
        "attachment_id": attachment_id,
        "local_path": str(local_path),
    }


def resolve_attachment_id(vaerdi: str) -> str:
    """Oversæt det brugeren SKREV til et rigtigt `attachment_id`.

    ## Hvorfor den findes

    Målt på CT105 27/9-2026 over fjorten dage: `read_attachment` blev kaldt 20
    gange og fejlede **18**. Ikke fordi vedhæftningerne manglede — 16 af de 18
    peger på en række der ligger i `channel_attachments` lige nu. De blev bare
    slået op på den forkerte kolonne:

        8 kald sendte FILNAVNET             «Skærmbillede fra 2026-09-23 20-56-18.png»
        4 kald sendte en UUID der er præfiks af filnavnet
        4 kald sendte det GEMTE filnavn     «<id>_<original>.jpeg» (local_path)
        2 kald var reelt opfundne

    Det er ikke et værktøj i stykker. Det er et værktøj der kun accepterer det
    id ingen kan se. Jarvis ser filnavnet i sin kontekst, og sender det han ser.

    ## Rækkefølgen

    Det EKSAKTE id først — det må aldrig kunne blive skygget af et filnavn der
    tilfældigvis ligner. Derefter eksakt filnavn, så basenavnet af `local_path`,
    og til sidst et præfiks-match på filnavnet. Findes der flere, vælges den
    NYESTE: det er den der lige er sendt, og det er den man mener.

    Kan intet opløses, returneres værdien uændret, så kalderen fejler med
    præcis samme besked som før — vi gætter ikke en vedhæftning frem.
    """
    raa = str(vaerdi or "").strip()
    if not raa:
        return raa
    from core.runtime.db import _ensure_channel_attachments_table, connect
    try:
        with connect() as conn:
            _ensure_channel_attachments_table(conn)
            if conn.execute(
                "SELECT 1 FROM channel_attachments WHERE attachment_id = ?", (raa,)
            ).fetchone():
                return raa
            for sql, arg in (
                ("SELECT attachment_id FROM channel_attachments WHERE filename = ? "
                 "ORDER BY id DESC LIMIT 1", raa),
                ("SELECT attachment_id FROM channel_attachments "
                 "WHERE local_path LIKE ? ORDER BY id DESC LIMIT 1", "%/" + raa),
                ("SELECT attachment_id FROM channel_attachments WHERE filename LIKE ? "
                 "ORDER BY id DESC LIMIT 1", raa + "%"),
            ):
                row = conn.execute(sql, (arg,)).fetchone()
                if row and row[0]:
                    logger.info(
                        "read_attachment: %r opløst til attachment_id %s", raa, row[0])
                    return str(row[0])
    except Exception as exc:
        # Kan opslaget ikke laves, skal kalderen fejle som før — ikke hårdere.
        logger.warning("resolve_attachment_id(%r) fejlede: %s", raa, exc)
    return raa


def get_attachment(attachment_id: str) -> dict | None:
    """Return attachment metadata dict, or None if not found.

    ``None`` betyder «findes ikke» — men ogsaa «opslaget fejlede». Kalderen
    kan ikke skelne de to, saa fejlen efterlader et spor her. Det er den
    sammenblanding der goer en brudt DB identisk med en manglende fil.
    """
    try:
        return _db_get(attachment_id)
    except Exception:
        logger.warning(
            "attachment_service: opslag af attachment %s fejlede — returnerer "
            "None (kalderen kan ikke skelne det fra 'findes ikke')",
            attachment_id, exc_info=True,
        )
        return None


def list_attachments(session_id: str, limit: int = 20) -> list[dict]:
    """Return recent attachments for session, newest first.

    ``[]`` betyder «ingen vedhaeftninger» — men ogsaa «listen kunne ikke
    laeses». Uden et spor ser en brudt session ud som en tom.
    """
    try:
        return _db_list(session_id, limit)
    except Exception:
        logger.warning(
            "attachment_service: kunne ikke liste vedhaeftninger for session "
            "%s — returnerer tom liste", session_id, exc_info=True,
        )
        return []


_MAX_DIRECT_IMAGE_BYTES = 6 * 1024 * 1024


def image_data_url(attachment_id: str) -> str | None:
    """`data:`-URL til et billede — modellens EGNE øjne (2026-09-06).

    Bruges kun når den model der svarer selv kan se. Så skal pixels i hans
    kontekst, ikke en beskrivelse skrevet af en anden model før spørgsmålet
    fandtes. Kan han ikke se, er `read_attachment_content` stadig vejen.

    None når attachment ikke findes, ikke er et billede, eller er for stort
    til at ligge i konteksten.
    """
    row = _db_get(attachment_id)
    if row is None:
        return None
    mime = str(row.get("mime_type") or "")
    if not mime.startswith("image/"):
        return None
    try:
        data = Path(str(row.get("local_path") or "")).read_bytes()
    except Exception:
        logger.warning("attachment_service: kunne ikke laese %s", attachment_id)
        return None
    if not data or len(data) > _MAX_DIRECT_IMAGE_BYTES:
        return None
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def _looks_like_document(local_path: str) -> bool:
    """Billig præ-check (kun de første bytes) så almindelige binære ikke læses to gange."""
    try:
        with open(local_path, "rb") as fh:
            head = fh.read(5)
    except OSError:  # uleselig fil → ikke dokument; den rigtige læsning rapporterer fejlen
        return False
    return head[:5] == b"%PDF-" or head[:4] == b"PK\x03\x04"


def read_attachment_content(
    attachment_id: str, question: str = "",
) -> dict[str, Any]:
    """Read attachment content for Jarvis.

    image/*         → vision model answer (see below)
    text/*          → file text (truncated at 8000 chars)
    application/pdf → first 8000 chars via text extraction
    other           → metadata + hex preview

    ``question`` (2026-09-05): stil et konkret spørgsmål til BILLEDET i stedet
    for at nøjes med den generiske beskrivelse.

    Målt samme dag: han HAR øjne — `gemma4:31b-cloud` via ollama læste både
    farvekoder og småtekst korrekt på 0,5 s, gratis. Men prompten var hårdkodet
    til «beskriv kortfattet», så alt hvad Bjørn senere ville vide skulle
    besvares ud fra ét generisk resumé skrevet før spørgsmålet fandtes. Det er
    andenhånds syn: kan beskrivelsen ikke det man spørger om, er billedet
    allerede væk. Med et spørgsmål går det til pixels.
    """
    row = _db_get(attachment_id)
    if row is None:
        return {"status": "error", "reason": "not-found"}

    mime = str(row.get("mime_type") or "")
    local_path = str(row.get("local_path") or "")
    filename = str(row.get("filename") or "")

    if mime.startswith("image/"):
        try:
            data = Path(local_path).read_bytes()
            b64 = base64.b64encode(data).decode("ascii")
            from core.services.vision_backend import resolve_vision_target
            _vprov, model, _vsrc = resolve_vision_target()
            asked = " ".join(str(question or "").split()).strip()
            description = _call_vision(
                b64,
                model=model,
                prompt=(
                    f"{asked}\n\nSvar kun ud fra hvad du faktisk kan se i billedet."
                    if asked else _GENERIC_IMAGE_PROMPT
                ),
            )
            return {"status": "ok", "type": "image", "content": description,
                    "filename": filename, "question": asked}
        except Exception as exc:
            logger.warning("attachment_service: vision failed for %s: %s", attachment_id, exc)
            return {
                "status": "ok",
                "type": "image",
                "content": f"[Billede: {filename} — vision fejlede: {exc}]",
                "filename": filename,
            }

    if mime.startswith("text/") or mime == "application/json":
        try:
            text = Path(local_path).read_text(encoding="utf-8", errors="replace")
            return {
                "status": "ok",
                "type": "text",
                "content": text[:_MAX_TEXT_CHARS],
                "filename": filename,
            }
        except Exception as exc:
            logger.warning(
                "attachment_service: kunne ikke laese tekst-filen %s",
                attachment_id, exc_info=True,
            )
            return {"status": "error", "reason": f"read-failed: {exc}"}

    # Dokumenter (PDF/PPTX/XLSX/DOCX): begrænset, offline konvertering.
    # Signaturen afgør formatet — MIME/navn er kun hint. Ukendte binære
    # falder igennem til metadata-fallback uændret.
    from core.services import document_conversion as _dc
    if mime == "application/pdf" or _looks_like_document(local_path):
        data, err = _dc.read_bounded(local_path)
        if data is None:
            logger.warning("attachment_service: dokument ikke læst for %s: %s", attachment_id, err)
            return {"status": "error", "reason": err or "read-failed"}
        fmt = _dc.detect_format(data, filename, mime)
        if fmt is not None:
            res = _dc.convert_document(data, filename, mime)
            ok = res["extraction_status"] in ("complete", "truncated", "partial")
            out = {
                "status": "ok" if ok else "error",
                "type": "pdf" if res.get("format") == "pdf" else "document",
                "content": res.get("markdown", ""),
                "filename": filename,
                "attachment_id": attachment_id,
                "format": res.get("format"),
                "converter": res.get("converter"),
                "extraction_status": res["extraction_status"],
            }
            for k in ("reason", "warnings", "total_pages", "pages_read"):
                if res.get(k) is not None:
                    out[k] = res[k]
            if not ok:
                out["reason"] = res.get("reason", "unsupported")
            return out

    # Fallback: metadata + hex preview
    #
    # Status forbliver «ok»: metadata (navn, type, stoerrelse) ER gyldig, saa
    # kontrakten er uaendret. Men previewen kan vaere tom fordi laesningen
    # fejlede — ikke fordi filen er tom. Uden den skelnen ser en ulaeselig fil
    # ud som en tom fil, og det var den tavse fejl her.
    preview_note = ""
    try:
        data = Path(local_path).read_bytes()
        preview = data[:64].hex()
    except Exception:
        logger.warning(
            "attachment_service: kunne ikke laese binaer-filen %s — preview er "
            "tom fordi laesningen fejlede", attachment_id, exc_info=True,
        )
        preview = ""
        preview_note = " [utilgaengelig: laesningen fejlede]"
    return {
        "status": "ok",
        "type": "binary",
        "content": (
            f"Fil: {filename}\nType: {mime}\n"
            f"Størrelse: {row.get('size_bytes', 0)} bytes\n"
            f"Hex preview: {preview}{preview_note}"
        ),
        "filename": filename,
    }


def validate_send_path(path: str) -> tuple[bool, str]:
    """Return (ok, error_message) for outbound file send.

    Checks: path within allowed roots, file exists and readable, under 50 MB.

    Sti-tjekket er `is_relative_to`, ikke `startswith`: med prefix-sammenligning
    ville `<rod>-evil/fil` passere som om den lå UNDER roden. Rødderne beregnes
    ved kald, så genereret-mappen følger HOME (se `_allowed_send_roots`).
    """
    p = Path(path).resolve()
    allowed = any(
        p.is_relative_to(root.resolve())
        for root in _allowed_send_roots()
    )
    if not allowed:
        return False, "not-allowed"
    if not p.exists():
        return False, "not-found"
    if not p.is_file():
        return False, "not-a-file"
    size = p.stat().st_size
    if size > MAX_SIZE_BYTES:
        return False, f"file-too-large:{size}"
    return True, ""


