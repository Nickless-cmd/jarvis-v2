"""Fælles media-artifact-kontrakt for billede- og videoværktøjer + DIL/HTML-bro.

Samler én fælles vej for:
- Autoriseret reference-validering (ingen vilkårlig filadgang, path traversal,
  SSRF eller credential-lækage).
- Gemning i det eksisterende autoriserede artifact-lager (``shared_dir() / memory/generated``)
  med SHA-256, dimensioner/varighed, MIME, sidecar-proveniens og
  ``register_generated_media`` + ``published_files.note``.
- Sikker opløsning af autoriserede ``attachment_id``'er til CSP-kompatible
  ``data:``-URI'er for DIL/HTML-præsentationer (``widget_dokument.pak``) —
  uden netværksadgang, uden udløbne provider-links og uden autoplay med lyd.
"""
from __future__ import annotations

import base64
from datetime import UTC, datetime
import hashlib
import html as _html
import json
import logging
from pathlib import Path
import re
import struct
from typing import Any

logger = logging.getLogger(__name__)

GENERATED_REL = "memory/generated"

MIME_EXT: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
}

EXT_MIME: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
}

_MAX_REF_BYTES_DEFAULT = 16 * 1024 * 1024


def generated_dir() -> Path:
    from core.runtime.workspace_paths import shared_dir
    return shared_dir() / GENERATED_REL


def safe_filename(prompt: str, gen_id: str, ext: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9æøåÆØÅ_-]+", "-", str(prompt or "").strip())[:60]
    slug = re.sub(r"-+", "-", slug).strip("-") or "media"
    timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    suffix = ext if ext.startswith(".") else f".{ext}"
    return f"{timestamp}-{slug}-{gen_id[-6:]}{suffix}"


def detect_image_info(raw: bytes, fallback_mime: str = "image/png") -> tuple[int | None, int | None, str]:
    """Udled (width, height, mime_type) fra billedets header i ren Python."""
    if not raw or len(raw) < 12:
        return None, None, fallback_mime

    # PNG
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
        w, h = struct.unpack(">II", raw[16:24])
        return int(w), int(h), "image/png"

    # GIF
    if raw[:6] in (b"GIF87a", b"GIF89a") and len(raw) >= 10:
        w, h = struct.unpack("<HH", raw[6:10])
        return int(w), int(h), "image/gif"

    # WebP
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        chunk = raw[12:16]
        if chunk == b"VP8X" and len(raw) >= 30:
            w = 1 + int.from_bytes(raw[24:27], "little")
            h = 1 + int.from_bytes(raw[27:30], "little")
            return w, h, "image/webp"
        if chunk == b"VP8 " and len(raw) >= 30:
            w, h = struct.unpack("<HH", raw[26:30])
            return int(w & 0x3FFF), int(h & 0x3FFF), "image/webp"
        if chunk == b"VP8L" and len(raw) >= 25:
            b0, b1, b2, b3 = raw[21:25]
            w = 1 + (((b1 & 0x3F) << 8) | b0)
            h = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
            return int(w), int(h), "image/webp"
        return None, None, "image/webp"

    # JPEG
    if raw[:2] == b"\xff\xd8":
        i = 2
        n = len(raw)
        while i + 4 < n:
            if raw[i] != 0xFF:
                i += 1
                continue
            while i < n and raw[i] == 0xFF:
                i += 1
            if i >= n:
                break
            marker = raw[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > n:
                break
            seg_len = struct.unpack(">H", raw[i:i + 2])[0]
            if seg_len < 2 or i + seg_len > n:
                break
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if i + 7 <= n:
                    h, w = struct.unpack(">HH", raw[i + 3:i + 7])
                    return int(w), int(h), "image/jpeg"
                break
            i += seg_len
        return None, None, "image/jpeg"

    return None, None, fallback_mime


def _resolve_published_files_root() -> Path | None:
    """Resolve aktiv brugers ``files/u/<workspace>`` (med owner-fallback kun når ingen bruger er sat)."""
    from core.runtime.workspace_paths import NoUserContextError, published_files_dir
    try:
        return published_files_dir().resolve()
    except NoUserContextError:
        from core.identity.workspace_context import current_user_id
        uid = current_user_id()
        if uid:
            logger.warning(
                "media_artifact: kunne ikke opløse published_files_dir for ukendt user_id=%r",
                uid,
            )
            return None
        try:
            from core.identity.users import get_owner
            owner = get_owner()
            owner_id = str(getattr(owner, "discord_id", "") or "").strip() if owner else ""
            if owner_id:
                return published_files_dir(owner_id).resolve()
        except Exception as exc:
            logger.warning(
                "media_artifact: kunne ikke opløse owner published_files_dir: %s",
                exc,
            )
        return None


def _default_authorized_roots() -> list[Path]:
    roots: list[Path] = []
    rh: Path | None = None
    try:
        from core.runtime.workspace_paths import (
            _jarvis_home,
            shared_dir,
            workspace_dir_or_owner,
        )
        rh = _jarvis_home().resolve()
        roots.append(shared_dir().resolve())
        roots.append(workspace_dir_or_owner().resolve())
    except Exception as exc:
        logger.warning(
            "media_artifact: kunne ikke opløse workspace_paths-rødder: %s",
            exc,
        )

    try:
        pub_root = _resolve_published_files_root()
        if pub_root is not None:
            roots.append(pub_root)
    except Exception as exc:
        logger.warning(
            "media_artifact: kunne ikke opløse published_files_dir: %s",
            exc,
        )

    if rh is None:
        rh = (Path.home() / ".jarvis-v2").resolve()

    roots.append((rh / "uploads").resolve())
    roots.append((rh / "state" / "attachments").resolve())
    roots.append((rh / "state" / "agent-artifacts").resolve())

    try:
        from core.services.attachment_service import _UPLOAD_ROOT
        roots.append(Path(_UPLOAD_ROOT).resolve())
    except Exception as exc:
        logger.warning(
            "media_artifact: kunne ikke opløse attachment_service._UPLOAD_ROOT: %s",
            exc,
        )

    return list(dict.fromkeys(roots))


def _forbidden_roots() -> list[Path]:
    home = Path.home().resolve()
    forbidden = [
        Path("/etc").resolve(),
        Path("/proc").resolve(),
        Path("/sys").resolve(),
        (home / ".ssh").resolve(),
        (home / ".aws").resolve(),
        (home / ".gnupg").resolve(),
    ]
    try:
        from core.runtime.workspace_paths import _jarvis_home
        rh = _jarvis_home().resolve()
        forbidden.extend([(rh / "config").resolve(), (rh / "auth").resolve()])
    except Exception as exc:
        logger.warning(
            "media_artifact: kunne ikke opløse jarvis_home for forbidden_roots: %s",
            exc,
        )
    forbidden.extend([
        (home / ".jarvis-v2" / "config").resolve(),
        (home / ".jarvis-v2" / "auth").resolve(),
    ])
    return list(dict.fromkeys(forbidden))


def _is_under(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:  # returneres som fejl/fallback til kalderen
        return False


def validate_authorized_media_path(
    raw_path: str,
    *,
    allowed_media_prefix: str = "image/",
    extra_allowed_roots: list[Path] | None = None,
    max_bytes: int = _MAX_REF_BYTES_DEFAULT,
) -> tuple[Path | None, str]:
    """Validér at ``raw_path`` er en autoriseret lokal mediefil (ingen SSRF/traversal/secrets)."""
    raw = str(raw_path or "").strip()
    if not raw:
        return None, "tom reference-sti"
    low = raw.lower()
    if low.startswith(("http://", "https://", "ftp://", "file://", "gopher://", "data:")):
        return None, (
            "Eksterne URL'er og vilkårlige data-URI'er afvises som reference (SSRF-værn). "
            "Brug en autoriseret lokal filsti eller vedhæftning."
        )

    try:
        resolved = Path(raw).expanduser().resolve(strict=True)
    except FileNotFoundError:  # returneres som fejl/fallback til kalderen
        return None, f"referencefil findes ikke: {raw}"
    except Exception as exc:  # returneres som fejl/fallback til kalderen
        return None, f"ugyldig reference-sti: {exc}"

    if not resolved.is_file():
        return None, f"reference er ikke en fil: {raw}"

    for bad in _forbidden_roots():
        if _is_under(resolved, bad):
            return None, "reference-sti afvist (beskyttet system- eller credential-mappe)"

    roots = _default_authorized_roots()
    if extra_allowed_roots:
        roots.extend(Path(r).expanduser().resolve() for r in extra_allowed_roots)
    if not any(_is_under(resolved, root) for root in roots):
        return None, (
            "reference-sti ligger uden for autoriserede workspace-/attachment-mapper "
            "(vilkårlig filadgang er blokeret)"
        )

    size = resolved.stat().st_size
    if size <= 0:
        return None, "referencefil er tom"
    if size > max_bytes:
        return None, f"referencefil er for stor ({size} bytes > {max_bytes})"

    mime = EXT_MIME.get(resolved.suffix.lower(), "")
    if allowed_media_prefix == "image/":
        head = resolved.read_bytes()[:64]
        _, _, detected = detect_image_info(head, fallback_mime=mime)
        mime = detected or mime
    if not mime.startswith(allowed_media_prefix):
        return None, f"referencefil er ikke en gyldig {allowed_media_prefix}*-fil (fik {mime or 'ukendt'})"

    return resolved, ""


def write_sidecar(media_path: Path, metadata: dict[str, Any]) -> None:
    try:
        sidecar = media_path.with_suffix(media_path.suffix + ".json")
        sidecar.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.debug("media_artifact: sidecar write failed: %s", exc)


def save_media_artifact(
    raw: bytes,
    *,
    prompt: str,
    gen_id: str,
    provider: str,
    model: str,
    mime_type: str,
    funding_source: str,
    cost_usd: float = 0.0,
    job_id: str = "",
    duration_seconds: float | None = None,
    save_dir: Path | None = None,
    extra: dict[str, Any] | None = None,
    index: int = 0,
    total_count: int = 1,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Gem mediebytes i artifact-lageret med hash, sidecar og attachment-registrering."""
    if not raw:
        return {"status": "error", "text": "tomt medieindhold"}

    width: int | None = None
    height: int | None = None
    resolved_mime = str(mime_type or "application/octet-stream").strip()
    if resolved_mime.startswith("image/"):
        width, height, detected_mime = detect_image_info(raw, fallback_mime=resolved_mime)
        resolved_mime = detected_mime or resolved_mime

    ext = MIME_EXT.get(resolved_mime, ".bin")
    target_dir = save_dir or generated_dir()
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except Exception as exc:  # returneres som fejl/fallback til kalderen
        return {"status": "error", "text": f"kunne ikke oprette artifact-mappe: {exc}"}

    filename = safe_filename(prompt, gen_id, ext)
    if total_count > 1:
        filename = f"{Path(filename).stem}-{index + 1}{ext}"
    path = target_dir / filename
    try:
        path.write_bytes(raw)
    except Exception as exc:  # returneres som fejl/fallback til kalderen
        return {"status": "error", "text": f"kunne ikke skrive artifact-fil: {exc}"}

    sha256_hex = hashlib.sha256(raw).hexdigest()
    created_at = datetime.now(UTC).isoformat()
    metadata: dict[str, Any] = {
        "generation_id": gen_id,
        "job_id": job_id or gen_id,
        "index": index,
        "prompt": prompt,
        "provider": provider,
        "model": model,
        "funding_source": funding_source,
        "cost_usd": round(float(cost_usd), 6),
        "media_type": resolved_mime,
        "mime_type": resolved_mime,
        "bytes": len(raw),
        "sha256": sha256_hex,
        "width": width,
        "height": height,
        "duration_seconds": duration_seconds,
        "created_at": created_at,
        **(extra or {}),
    }
    write_sidecar(path, metadata)

    attachment_id = ""
    try:
        from core.services.attachment_service import register_generated_media
        attachment_id = register_generated_media(
            local_path=str(path),
            mime_type=resolved_mime,
            source_url="",
            session_id=session_id,
        )
    except Exception as exc:
        logger.warning(
            "media_artifact: kunne ikke registrere %s som attachment: %s",
            path, exc,
        )

    # G2 (Bjoern 8/12-2026): mediet bliver en autoriseret reference, saa
    # klienten kan hydrere filen og modellen kun faar METADATA — ikke bytes.
    # `logical_id` er filstien, saa samme artifact altid peger paa samme
    # reference i stedet for at skabe en ny ved hver gentaget skrivning.
    reference_id = ""
    try:
        from core.services.reference_contract import reference_from_tool_result

        # OPAK reference (Bjoern 9/12-2026): den fysiske host-sti maa ikke
        # eksponeres — hverken til modellen eller til en uautoriseret klient.
        # Artifact-lageret er fortsat den autoritative kilde; referencen er
        # kun en adresse til den, med eksakt revision. Hydreringen slaar
        # artifactet op gennem ``attachment_id``/``generation_id``, ikke
        # gennem en sti nogen kan gætte eller genbruge.
        _ref = reference_from_tool_result(
            tool_name="media_artifact",
            result={
                "mime_type": resolved_mime,
                "bytes": len(raw),
                "sha256": sha256_hex,
                "width": width,
                "height": height,
                "duration_seconds": duration_seconds,
                "attachment_id": attachment_id,
                "generation_id": gen_id,
            },
            kind="media",
            media_type=resolved_mime,
            logical_id=f"media:{gen_id}:{index}",
            metadata={"generation_id": gen_id, "index": index},
        )
        if _ref is not None:
            reference_id = _ref.id
    except Exception:  # referencen er additiv; fejl maa ikke tabe artifactet
        reference_id = ""

    return {
        "status": "ok",
        "path": str(path),
        "bytes": len(raw),
        "sha256": sha256_hex,
        "media_type": resolved_mime,
        "mime_type": resolved_mime,
        "width": width,
        "height": height,
        "duration_seconds": duration_seconds,
        "attachment_id": attachment_id,
        "reference_id": reference_id,
        "metadata": metadata,
    }


def note_media_on_turn(args: dict[str, Any], items: list[dict[str, Any]]) -> int:
    """Læg genererede billeder/videoer på turen så Desk/PWA/mobil viser dem inline."""
    attached = 0
    try:
        from core.services.published_files import note as _note
        turn_key = str(args.get("_runtime_turn_id") or args.get("_runtime_run_id") or "")
        tool_use_id = str(args.get("_runtime_tool_use_id") or "")
        for item in items:
            if not isinstance(item, dict):
                continue
            sti = str(item.get("path") or "")
            aid = str(item.get("attachment_id") or "")
            if not aid:
                logger.warning(
                    "media_artifact: mediet noteres ikke (attachment=%r, sti=%r)",
                    aid, sti,
                )
                continue
            _note(
                turn_key,
                filename=Path(sti).name if sti else "media",
                mime_type=str(item.get("media_type") or item.get("mime_type") or "application/octet-stream"),
                size_bytes=int(item.get("bytes") or 0),
                attachment_id=aid,
                tool_use_id=tool_use_id,
            )
            attached += 1
    except Exception:
        logger.debug("media_artifact: kunne ikke haefte paa turen", exc_info=True)
    return attached


def visibility_warning(attached: int, total: int, *, noun: str = "medie(r)") -> str:
    if attached >= max(1, total):
        return ""
    return (
        f" ADVARSEL: {max(1, total) - attached} af {max(1, total)} {noun} kunne ikke vises i "
        "samtalen (mangler fil eller attachment-registrering) — de ligger kun "
        "på disken. Påstå ikke at brugeren kan se dem."
    )


def resolve_attachment_data_uri(
    attachment_id: str,
    *,
    user_id: str | None = None,
    max_bytes: int = 200 * 1024,
) -> dict[str, Any]:
    """Opløs en autoriseret vedhæftning til en CSP-sikker ``data:``-URI til DIL/HTML.

    Bruger eksisterende ``attachment_service`` og ``attachment_visible_to_user``:
    - Afviser manglende/uautoriseret adgang.
    - Eksponerer aldrig rå lokale stier eller provider-tokens.
    - Fungerer offline i eksporterede/genåbnede HTML-præsentationer uden udløbne links.
    """
    aid = str(attachment_id or "").strip()
    if not aid:
        return {"status": "error", "error": "attachment_id er tomt"}
    try:
        from core.services.attachment_service import (
            attachment_visible_to_user,
            get_attachment,
        )
        if not attachment_visible_to_user(aid, user_id):
            return {"status": "error", "error": "adgang afvist til denne vedhæftning"}
        rec = get_attachment(aid)
    except Exception as exc:  # returneres som fejl/fallback til kalderen
        return {"status": "error", "error": f"kunne ikke slå vedhæftning op: {exc}"}

    if not rec:
        return {"status": "error", "error": "vedhæftning ikke fundet"}

    mime = str(rec.get("mime_type") or "").strip()
    if not (mime.startswith("image/") or mime.startswith("video/")):
        return {"status": "error", "error": f"vedhæftning er ikke billede eller video ({mime or 'ukendt'})"}

    local_path = Path(str(rec.get("local_path") or ""))
    if not local_path.is_file():
        return {"status": "error", "error": "vedhæftningens fil findes ikke på disken"}

    data = local_path.read_bytes()
    if not data:
        return {"status": "error", "error": "vedhæftningen er tom"}
    if len(data) > max_bytes:
        return {
            "status": "error",
            "error": (
                f"vedhæftning er for stor til inline data-URI ({len(data)} bytes > {max_bytes} bytes)"
            ),
        }

    b64 = base64.b64encode(data).decode("ascii")
    return {
        "status": "ok",
        "attachment_id": aid,
        "mime_type": mime,
        "bytes": len(data),
        "data_uri": f"data:{mime};base64,{b64}",
        "filename": str(rec.get("filename") or local_path.name),
    }


def build_media_html_fragment(
    attachment_id: str,
    *,
    user_id: str | None = None,
    alt: str = "",
    caption: str = "",
    poster_attachment_id: str | None = None,
    max_bytes: int = 200 * 1024,
) -> dict[str, Any]:
    """Byg et sikkert HTML-fragment (``<img>`` eller ``<video controls muted>``) til DIL/HTML.

    Ingen automatisk videoafspilning med lyd (altid ``controls muted playsinline``,
    aldrig ``autoplay``). Bevarer aspect ratio, responsivitet og tekstalternativ.
    """
    resolved = resolve_attachment_data_uri(attachment_id, user_id=user_id, max_bytes=max_bytes)
    if resolved.get("status") != "ok":
        return resolved

    mime = str(resolved["mime_type"])
    data_uri = str(resolved["data_uri"])
    safe_alt = _html.escape(str(alt or resolved.get("filename") or "Medie"), quote=True)
    safe_cap = _html.escape(str(caption or ""), quote=False)
    cap_html = f"<figcaption style=\"font-size:12px;color:var(--fg-2);margin-top:6px\">{safe_cap}</figcaption>" if safe_cap else ""

    if mime.startswith("image/"):
        frag = (
            f'<figure style="margin:0;max-width:100%" data-attachment-id="{_html.escape(attachment_id, quote=True)}">'
            f'<img src="{data_uri}" alt="{safe_alt}" '
            'style="display:block;max-width:100%;height:auto;border-radius:var(--radius)" />'
            f"{cap_html}</figure>"
        )
    else:
        poster_attr = ""
        if poster_attachment_id:
            poster = resolve_attachment_data_uri(
                poster_attachment_id, user_id=user_id, max_bytes=max_bytes
            )
            if poster.get("status") == "ok" and str(poster.get("mime_type", "")).startswith("image/"):
                poster_attr = f' poster="{poster["data_uri"]}"'
        frag = (
            f'<figure style="margin:0;max-width:100%" data-attachment-id="{_html.escape(attachment_id, quote=True)}">'
            f'<video controls muted playsinline preload="metadata"{poster_attr} '
            f'aria-label="{safe_alt}" '
            'style="display:block;max-width:100%;height:auto;border-radius:var(--radius)">'
            f'<source src="{data_uri}" type="{_html.escape(mime, quote=True)}" />'
            f"{safe_alt}"
            "</video>"
            f"{cap_html}</figure>"
        )

    return {
        "status": "ok",
        "attachment_id": attachment_id,
        "mime_type": mime,
        "bytes": resolved["bytes"],
        "html": frag,
    }
