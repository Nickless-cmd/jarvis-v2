"""Attachment upload and serve endpoints.

Files are saved to ~/.jarvis-v2/uploads/{session_id}/{uuid}_{filename}.
Metadata is kept in an in-memory registry (_registry) — lost on server restart,
which is acceptable for session-scoped attachments.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from core.services.chat_sessions import get_chat_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/attachments", tags=["attachments"])
from apps.api.jarvis_api.routes.protected_attachment_stream import router as protected_stream_router
router.include_router(protected_stream_router)

_MAX_FILE_BYTES = 200 * 1024 * 1024  # 200 MB
# 4/12-2026 (Bjørn): «den fejler når jeg vil uploade et billede i composer».
# Loftet stod på 25 og blev ramt midt i en almindelig arbejdsaften — han kunne
# derefter ikke uploade et eneste skaermbillede mere i den session. To fejl:
# tallet var for lavt til en session der lever en hel dag, og det blev taalt fra
# `_registry`, som er et HUKOMMELSES-register der tommes ved genstart. Det gjorde
# loftet baade for lavt og inkonsekvent: samme session kunne afvises kl. 22 og
# acceptere 25 nye efter en genstart, selvom filerne stadig laa paa disken.
# Billeder sendes IKKE ind i konteksten — `apply_attachment_context` giver kun
# modellen en filsti at kalde `analyze_image` med — saa loftet værner diskplads,
# ikke prompt-størrelse. 200 rammer ikke en arbejdsdag (200 x 1,5 MB ≈ 300 MB)
# og standser stadig ubegrænset vækst.
_MAX_IMAGES_PER_SESSION = 200
_UPLOAD_DIR = Path.home() / ".jarvis-v2" / "uploads"

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".bmp", ".tif", ".tiff"}


def _image_count_on_disk(session_id: str) -> int:
    """Antal billeder der FAKTISK ligger i sessionens upload-mappe.

    Disken er den persistente sandhed: den overlever en genstart, og den er det
    brugeren kan se. Registret i hukommelsen kan ikke bruges til et loft — det
    nulstilles, og saa lyver tallet i begge retninger.
    """
    mappe = _UPLOAD_DIR / session_id
    try:
        return sum(
            1 for p in mappe.iterdir()
            if p.is_file() and p.suffix.lower() in _IMAGE_SUFFIXES
        )
    except (FileNotFoundError, NotADirectoryError):
        # Mappen findes ikke foer den foerste upload i en session — det er en
        # forventet tilstand, ikke en fejl, og svaret er nul billeder.
        return 0

_registry: dict[str, "AttachmentMeta"] = {}
# attachment_id -> udpakket sandkasse-rod, for arkiver.
_sandbox_roots: dict[str, str] = {}


@dataclass
class AttachmentMeta:
    id: str
    session_id: str
    filename: str
    mime_type: str
    size_bytes: int
    server_path: str


def get_attachment(attachment_id: str) -> AttachmentMeta | None:
    """Look up attachment metadata by ID (used by chat route for context injection).

    Kigger i hukommelses-registret FØRST og derefter i DB'en. Registret er hurtigt
    men dør med processen; DB-posten overlever genstart. Uden fallback'et
    forsvandt en vedhæftning fra en samtale, så snart api'en var genstartet —
    filen lå der stadig, men ingen kunne finde den.
    """
    hit = _registry.get(attachment_id)
    if hit is not None:
        return hit
    try:
        from core.services.attachment_service import get_attachment as _db_get
        row = _db_get(attachment_id)
    except Exception:
        row = None
    if not row:
        return None
    return AttachmentMeta(
        id=str(row.get("attachment_id") or attachment_id),
        session_id=str(row.get("session_id") or ""),
        filename=str(row.get("filename") or "fil"),
        mime_type=str(row.get("mime_type") or "application/octet-stream"),
        size_bytes=int(row.get("size_bytes") or 0),
        server_path=str(row.get("local_path") or ""),
    )


def get_attachment_meta_dicts(attachment_ids: list[str], *, session_id: str = "", principal: str = "") -> list[dict]:
    """Metadata som dicts, i den rækkefølge de blev vedhæftet.

    Bruges af chat-ruten til at lægge billed-referencer på brugerens besked.
    Ukendte id'er springes over frem for at give en tom plads klienten aldrig
    kan fylde.
    """
    if attachment_ids:
        from core.services.attachment_authorization import pilot_enabled, require_session_attachments
        if pilot_enabled():
            require_session_attachments(session_id, principal, attachment_ids)
    out: list[dict] = []
    for aid in attachment_ids or []:
        meta = get_attachment(str(aid or "").strip())
        if meta is None:
            continue
        out.append({
            "id": meta.id,
            "filename": meta.filename,
            "mime_type": meta.mime_type,
            "size_bytes": meta.size_bytes,
        })
    return out


def apply_attachment_context(message: str, attachment_ids: list[str] | None, *,
                             session_id: str = "", principal: str = "") -> str:
    """Prepend en attachment-direktiv-blok til beskeden, så Jarvis ved HVORDAN han
    ser filen (analyze_image / read_file med den eksakte server-sti). Delt mellem
    /chat/stream (v1) og /chat/stream/v2 så vision virker ens begge steder.
    Uden direktivet læser modellen "[Attached files: ...]" som flavour-tekst og
    påstår den ikke kan se billeder.
    """
    if not attachment_ids:
        return message
    from core.services.attachment_authorization import pilot_enabled, require_session_attachments
    if pilot_enabled():
        require_session_attachments(session_id, principal, attachment_ids)
    image_lines: list[str] = []
    other_lines: list[str] = []
    for aid in attachment_ids:
        meta = get_attachment(aid)
        if not meta:
            continue
        if meta.mime_type.startswith("image/"):
            image_lines.append(
                f"To see the image '{meta.filename}', call:\n"
                f"  analyze_image(image_path={meta.server_path!r})\n"
                f"Use that exact absolute path verbatim — do not abbreviate it."
            )
        else:
            sandbox = _sandbox_roots.get(aid, "")
            if sandbox:
                # Arkivet er ALLEREDE pakket ud i en sandkasse ved upload. Uden
                # denne linje ville han forsøge at unzippe det selv — altså køre
                # udpakning uden for det værn der findes.
                other_lines.append(
                    f"The archive '{meta.filename}' has already been extracted "
                    f"safely to:\n  {sandbox}\n"
                    f"Read files from THAT directory. Do NOT unzip it yourself."
                )
            else:
                other_lines.append(
                    f"To read the file '{meta.filename}', call:\n"
                    f"  read_file(path={meta.server_path!r})"
                )
    prefix_parts: list[str] = []
    if image_lines:
        prefix_parts.append(
            "[The user attached image(s) to this message. You CAN see images by "
            "using the analyze_image tool. Do NOT claim you cannot see images — "
            "the tool exists and works.]\n\n" + "\n\n".join(image_lines)
        )
    if other_lines:
        prefix_parts.append("[The user attached file(s):]\n\n" + "\n\n".join(other_lines))
    if not prefix_parts:
        return message
    return "\n\n".join(prefix_parts) + "\n\n---\n\n" + message



# Filtyper hvor «kunne ikke scannes» er en grund til at sige nej. Navnet tælles
# med, fordi mime-typen kommer fra klienten og kan lyve.
_EXECUTABLE_MIMES = {
    "application/x-msdownload", "application/x-msdos-program", "application/x-executable",
    "application/x-sharedlib", "application/x-mach-binary", "application/vnd.microsoft.portable-executable",
    "application/x-dosexec", "application/x-elf",
}
_EXECUTABLE_SUFFIXES = {
    ".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".com", ".scr", ".msi",
    ".sh", ".bash", ".ps1", ".vbs", ".js", ".jar", ".apk", ".deb", ".rpm", ".bin", ".app",
}


def _is_executable_like(mime: str, filename: str) -> bool:
    """Er filen af en type hvor en manglende scanning bør blokere?"""
    if str(mime or "").lower() in _EXECUTABLE_MIMES:
        return True
    return Path(str(filename or "")).suffix.lower() in _EXECUTABLE_SUFFIXES


@router.post("/upload")
async def upload_attachment(
    request: Request,
    file: UploadFile,
    session_id: str = Form(...),
) -> dict:
    """Upload a file and return its attachment_id."""
    session_id = session_id.strip()
    if not session_id or get_chat_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Chat session not found")
    from core.services.attachment_authorization import pilot_enabled, require_session_owner, verified_principal
    if pilot_enabled():
        require_session_owner(session_id, verified_principal(request))

    mime = file.content_type or "application/octet-stream"

    # Check image limit before reading data
    if mime.startswith("image/"):
        image_count = _image_count_on_disk(session_id)
        if image_count >= _MAX_IMAGES_PER_SESSION:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Sessionen har naaet loftet paa {_MAX_IMAGES_PER_SESSION} billeder "
                    f"({image_count} ligger i mappen). Start en ny samtale for at "
                    f"uploade flere — eller ryd op i ~/.jarvis-v2/uploads/{session_id}."
                ),
            )

    data = await file.read()
    if len(data) > _MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 200 MB limit")

    attachment_id = uuid4().hex
    safe_name = Path(file.filename or "upload").name
    dest_dir = _UPLOAD_DIR / session_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{attachment_id}_{safe_name}"
    dest_path.write_bytes(data)

    # Ingen uploadet fil må kunne eksekveres — heller ikke ved et uheld et helt
    # andet sted i systemet. 0600, ingen x-bit, uanset hvad filen påstod.
    try:
        from core.services.upload_sandbox import harden_upload, looks_like_archive
        harden_upload(dest_path)
        _is_archive = looks_like_archive(dest_path)
    except Exception:
        _is_archive = False

    # A1 (2026-06-22): malware-scan GENNEM Den Intelligente Central (execution🔒, SECURITY).
    # Scanneren var bygget men UWIRET — uploads blev skrevet til disk uscannede. Infected →
    # slet filen + afvis.
    #
    # SCAN-POLITIK (2026-09-02, Bjørn: «de skal scannes alle filer»):
    # ALT scannes. Forskellen ligger i hvad der sker når scanneren IKKE kan
    # svare — og den forskel følger risikoen, ikke princippet:
    #
    #   fail-CLOSED for arkiver og eksekverbart indhold. En zip vi ikke kunne
    #   se ind i, er præcis den vi helst ville have scannet.
    #
    #   fail-open for alt andet. Et dødt ClamAV må ikke gøre det umuligt at
    #   sende et skærmbillede eller en tekstfil; risikoen ved en uscannet .txt
    #   er ikke i nærheden af en uscannet .zip. (Fail-open er stadig SYNLIG:
    #   den flagges som incident nedenfor.)
    _fail_closed = _is_archive or _is_executable_like(mime, safe_name)
    try:
        from core.services.gate_execution import check_upload
        _scan = check_upload(str(dest_path), block_on_unavailable=_fail_closed)
    except Exception as _scan_exc:
        _scan = None
        # Fail-open synlighed (audit 2026-07-04): kaster scan-stien springes malware-scan
        # OVER og uploaden tillades — det er en SECURITY fail-open og MÅ ikke være tavs.
        # Flag incidenten, men bevar fail-open-adfærden (_scan=None → upload igennem).
        # Self-safe: incident-loggen kaster aldrig.
        try:
            from core.runtime.db_central_incidents import record_central_incident
            record_central_incident(
                cluster="execution", nerve="upload_scan", kind="fail_open",
                severity="error",
                message=f"check_upload kastede → malware-scan SPRUNGET OVER (upload tilladt) "
                        f"for {dest_path.name}: {type(_scan_exc).__name__}: {_scan_exc}"[:300],
                session_id=str(session_id or ""),
            )
        except Exception:
            pass
    if _scan is not None and not _scan.allowed:
        try:
            dest_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise HTTPException(
            status_code=400,
            detail=f"Upload afvist af malware-scan: {_scan.reason or 'infected'}",
        )

    # Arkiver pakkes ud i deres EGEN sandkasse, post for post — aldrig med
    # extractall. Zip-slip, zip-bomber og symlinks der peger ud af mappen
    # stoppes dér. Lykkes udpakningen, scannes det udpakkede træ igen: clamscans
    # arkiv-understøttelse har grænser (dybde, kryptering), og fladt indhold kan
    # scannes for hvad det er.
    _sandbox_root = ""
    if _is_archive:
        try:
            from core.services.upload_sandbox import safe_extract, scan_tree
            _ex = safe_extract(dest_path, attachment_id)
            if not _ex.ok:
                dest_path.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=400,
                    detail=f"Arkivet blev afvist: {_ex.reason}",
                )
            _clean, _why = scan_tree(_ex.root)
            if not _clean:
                import shutil as _shutil
                _shutil.rmtree(_ex.root, ignore_errors=True)
                dest_path.unlink(missing_ok=True)
                raise HTTPException(status_code=400, detail=f"Upload afvist: {_why}")
            _sandbox_root = _ex.root
        except HTTPException:
            raise
        except Exception as _ex_exc:
            # Kan vi ikke pakke ud, lader vi IKKE arkivet passere uåbnet: hele
            # pointen var at se hvad der er i det.
            dest_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=400,
                detail=f"Arkivet kunne ikke behandles sikkert: {type(_ex_exc).__name__}",
            ) from _ex_exc

    meta = AttachmentMeta(
        id=attachment_id,
        session_id=session_id,
        filename=safe_name,
        mime_type=mime,
        size_bytes=len(data),
        server_path=str(dest_path),
    )
    _registry[attachment_id] = meta
    if _sandbox_root:
        _sandbox_roots[attachment_id] = _sandbox_root

    # Gør posten holdbar. Registret ovenfor er processens korttidshukommelse;
    # uden en DB-post var en vedhæftning glemt ved næste genstart, og beskeden
    # der henviste til den pegede ud i ingenting. Self-safe: fejler skrivningen,
    # er uploaden stadig lykkedes — den overlever bare ikke en genstart.
    try:
        from core.services.attachment_service import _db_store
        _db_store(
            attachment_id=attachment_id,
            session_id=session_id,
            channel_type="upload",
            filename=safe_name,
            mime_type=mime,
            size_bytes=len(data),
            local_path=str(dest_path),
            source_url="",
        )
    except Exception as _store_exc:
        logger.warning("attachment %s ikke persisteret: %s", attachment_id[:8], _store_exc)
        if pilot_enabled():
            _registry.pop(attachment_id, None)
            _sandbox_roots.pop(attachment_id, None)
            if _sandbox_root:
                import shutil
                shutil.rmtree(_sandbox_root, ignore_errors=True)
            dest_path.unlink(missing_ok=True)
            raise HTTPException(status_code=503, detail="Vedhæftningen kunne ikke gemmes sikkert")

    return {
        "id": attachment_id,
        "filename": safe_name,
        "mime_type": mime,
        "size_bytes": len(data),
        "server_path": str(dest_path),
    }


# Registreres FØR /{attachment_id} så "images"/"image" ikke fanges som id.
@router.get("/images")
async def list_images(request: Request, limit: int = 200, session_id: str = "") -> dict:
    """Galleri-liste (#6): billed-attachments, user-scopet.

    `session_id` snævrer til én samtale. UDELADT betyder ALT — desk's galleri
    kalder uden og skal blive ved med at få hele historikken.
    """
    from core.identity.workspace_context import current_user_id
    from core.services.attachment_service import list_image_attachments
    from core.services.attachment_authorization import list_authorized_images, pilot_enabled, verified_principal
    if pilot_enabled():
        return {"items": list_authorized_images(verified_principal(request), session_id=session_id, limit=limit)}
    uid = current_user_id() or None
    return {"items": list_image_attachments(
        user_id=uid, limit=limit, session_id=(session_id or None),
    )}


@router.get("/media/{attachment_id}")
async def serve_media_from_db(attachment_id: str, request: Request) -> FileResponse:
    """Samme fil, medie-agnostisk navn — til video og alt andet Jarvis laver.

    Ruten nedenfor hed `/image/` men var aldrig billed-specifik: den saetter
    `media_type` fra raekkens egen mime, saa en video serveres allerede med
    `video/mp4`. Navnet loej dog, og en klient der skulle afspille noget ville
    hente fra en adresse der hed «image». Begge navne peger paa samme kode og
    samme user-scope; `/image/` bevares fordi klienterne bruger den i dag.
    """
    return await serve_image_from_db(attachment_id, request)


@router.get("/image/{attachment_id}")
async def serve_image_from_db(attachment_id: str, request: Request) -> FileResponse:
    """Serve et billede fra DB'ens local_path (virker for historiske billeder
    — i modsætning til /{attachment_id} der kun kender denne sessions registry).
    User-scopet: kun billeder fra sessioner brugeren deltog i."""
    from core.identity.workspace_context import current_user_id
    from core.services.attachment_service import (
        get_attachment, attachment_visible_to_user,
    )
    from core.services.attachment_authorization import pilot_enabled, require_session_attachments, verified_principal
    if pilot_enabled():
        principal = verified_principal(request)
        scoped_row = get_attachment(attachment_id)
        if not scoped_row:
            raise HTTPException(status_code=403, detail="Access denied")
        require_session_attachments(str(scoped_row.get("session_id") or ""), principal, [attachment_id])
    elif not attachment_visible_to_user(attachment_id, current_user_id() or None):
        raise HTTPException(status_code=403, detail="Access denied")
    row = get_attachment(attachment_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Attachment not found")
    from .widget_delivery_guard import blocked_widget
    if blocked_widget(row.get("channel_type"), row.get("mime_type")):
        raise HTTPException(status_code=403, detail="Widget er midlertidigt utilgængelig")
    local_path = str(row.get("local_path") or "")
    if not local_path or not Path(local_path).exists():
        raise HTTPException(status_code=404, detail="File missing from disk")
    return FileResponse(
        local_path,
        filename=str(row.get("filename") or "image"),
        media_type=str(row.get("mime_type") or "application/octet-stream"),
    )


@router.get("/{attachment_id}")
async def serve_attachment(attachment_id: str, request: Request, session_id: str = "") -> FileResponse:
    """Serve an uploaded file for browser display.

    ## Hvorfor `session_id` ikke laengere er paakraevet (7/10-2026)

    Den var PAAKRAEVET, og en klient der ikke sendte den fik et **422** — ikke
    et 404, ikke et 403, men en valideringsfejl der ligner et klient-problem og
    derfor ikke bliver undersoegt. Maalt i drift: mobilen hentede et
    widget-dokument 101 gange paa et kvarter og fik 422 hver gang, mens desk
    hentede den samme fil over `/media/` og fik 200. Ingen af de 101 fejl stod
    noget sted hvor nogen laeste dem.

    To ting er rettet her:

    1. `session_id` er valgfri. Uden den gaar vi til DB'en.
    2. Kender denne process' registry ikke id'et — fx et GENERERET dokument fra
       en tidligere proces — falder vi ogsaa tilbage til DB'en frem for at
       svare 404.

    Fallback'en er `/media/`'s opslag: `channel_attachments` og
    `attachment_visible_to_user`, altsaa samme user-scope. Ruten kan derfor
    ikke bruges til at hente noget brugeren ikke selv maa se.
    """
    meta = _registry.get(attachment_id)
    if meta is None or not session_id:
        # Ikke i denne process' registry (eller ingen session at scopes mod):
        # DB'en er den durable sandhed, og den er allerede user-scopet.
        return await serve_image_from_db(attachment_id, request)
    if meta.session_id != session_id:
        raise HTTPException(status_code=403, detail="Access denied")
    from core.identity.workspace_context import current_user_id
    from core.services.attachment_service import attachment_visible_to_user
    from core.services.attachment_authorization import pilot_enabled, require_session_attachments, verified_principal
    if pilot_enabled():
        require_session_attachments(session_id, verified_principal(request), [attachment_id])
    elif not attachment_visible_to_user(attachment_id, current_user_id() or None):
        # A freshly created session can have no message yet. Only a verified,
        # explicitly stamped owner can use that fallback.
        require_session_attachments(session_id, verified_principal(request), [attachment_id])
    from core.services.attachment_service import get_attachment as get_durable_attachment
    from .widget_delivery_guard import blocked_widget
    row = get_durable_attachment(attachment_id)
    if row and blocked_widget(row.get("channel_type"), row.get("mime_type")):
        raise HTTPException(status_code=403, detail="Widget er midlertidigt utilgængelig")
    if not Path(meta.server_path).exists():
        raise HTTPException(status_code=404, detail="File missing from disk")
    return FileResponse(
        meta.server_path,
        filename=meta.filename,
        media_type=meta.mime_type,
    )
