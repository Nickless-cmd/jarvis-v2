"""Security primitives for the Nexus Shared Workspace.

Provides path validation, symlink/traversal rejection, secret and credential
detection, unsafe/active content checks, safe download headers, constant-time
share-token hashing, and token-free audit logging.

Hard boundaries enforced here:
- Shared workspace paths are relative POSIX paths only (no absolute paths,
  drive prefixes, backslashes, NUL/control chars, ``..``, or ``.git``).
- Symlinks anywhere along a storage path are rejected fail-closed.
- Credential filenames and secret patterns are rejected before write or public
  publication.
- Uploaded bytes are never executable (mode 0600) and never treated as
  instructions or mandates.
- Active web content (HTML/SVG/JS) and executables are refused for public links,
  and all downloads carry strict attachment + CSP sandbox + nosniff headers.
- Raw share tokens are hashed with SHA-256 and never emitted to logs or audit.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import mimetypes
import os
import re
import secrets
import stat
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

logger = logging.getLogger(__name__)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

MAX_WORKSPACE_ID_LEN = 64
MAX_PATH_LEN = 240
MAX_FILENAME_LEN = 128
MAX_AUDIT_FIELD_LEN = 240

SAFE_WORKSPACE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}\Z")
SAFE_FILE_ID_RE = re.compile(r"^nsf_[a-f0-9]{16}\Z")
SAFE_LINK_ID_RE = re.compile(r"^nsl_[a-f0-9]{16}\Z")
SAFE_UPLOAD_ID_RE = re.compile(r"^nsu_[a-f0-9]{16}\Z")
SAFE_PUBLIC_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{24,128}\Z")

# Credential-style filenames refused on upload and public share.
_REFUSED_EXACT_NAMES = frozenset({
    "runtime.json",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    "authorized_keys",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "credentials.json",
    "secrets.json",
})
_REFUSED_SUFFIXES = (".key", ".pem", ".p12", ".pfx", ".jks", ".keystore", ".kdbx")

# Executable / script suffixes refused for public sharing (aligned with routes/attachments.py).
EXECUTABLE_SUFFIXES = frozenset({
    ".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".com", ".scr", ".msi",
    ".sh", ".bash", ".zsh", ".ps1", ".vbs", ".jar", ".apk", ".deb", ".rpm",
    ".bin", ".app", ".dmg", ".pkg", ".elf", ".hta", ".pif", ".cpl",
})
EXECUTABLE_MIMES = frozenset({
    "application/x-msdownload",
    "application/x-msdos-program",
    "application/x-executable",
    "application/x-sharedlib",
    "application/x-mach-binary",
    "application/vnd.microsoft.portable-executable",
    "application/x-dosexec",
    "application/x-elf",
    "application/x-sh",
    "application/x-shellscript",
})

# Active web content refused for public sharing to prevent XSS in trusted origin.
ACTIVE_WEB_SUFFIXES = frozenset({
    ".html", ".htm", ".xhtml", ".svg", ".svgz", ".js", ".mjs", ".cjs",
    ".xml", ".xsl", ".xslt", ".swf", ".wasm", ".mhtml", ".mht",
})
ACTIVE_WEB_MIMES = frozenset({
    "text/html",
    "application/xhtml+xml",
    "image/svg+xml",
    "text/javascript",
    "application/javascript",
    "application/x-javascript",
    "application/ecmascript",
    "text/xml",
    "application/xml",
    "application/wasm",
})

# Secret-content patterns (refused before storing or publishing).
_PRIVATE_KEY_RE = re.compile(rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", re.IGNORECASE)
_SECRET_INLINE_RE = re.compile(
    rb"(?i)(?:bearer\s+[A-Za-z0-9._~+/=-]{16,}"
    rb"|\b(?:sk|pk_live|rk_live|whsec|xox[baprs]|gh[opsu]|glpat|AIza)[-_][A-Za-z0-9._-]{12,}"
    rb"|\bAKIA[0-9A-Z]{16}\b"
    rb"|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"
)
_SECRET_ASSIGN_RE = re.compile(
    rb"(?im)^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.-]*)\s*[:=]\s*['\"]?([^\s'\"#]{8,})"
)
_SECRET_KEY_EXACT = frozenset({
    "secret", "token", "access_token", "refresh_token", "api_token",
    "bearer_token", "jarvisx_auth_secret", "system_api_token",
})
_SECRET_KEY_SUBSTR = (
    "api_key", "access_key", "private_key", "secret_key",
    "client_secret", "password", "passwd", "auth_secret",
)
_SAFE_PLACEHOLDER_VALUES = frozenset({
    "redacted", "[redacted]", "changeme", "example", "placeholder",
    "your_token_here", "your_api_key", "xxxxxxxx", "********",
})

# Audit keys that must NEVER carry raw token material.
_FORBIDDEN_AUDIT_KEYS = frozenset({
    "token", "raw_token", "share_token", "public_token", "authorization",
    "secret", "password", "bearer",
})


class SharedWorkspaceError(ValueError):
    """Structured refusal error carrying a stable machine-readable code."""

    def __init__(self, message: str, code: str = "DENIED") -> None:
        super().__init__(message)
        self.code = code


def now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def generate_share_token() -> str:
    """Generate a cryptographically unpredictable 256-bit URL-safe share token."""
    return secrets.token_urlsafe(32)


def hash_share_token(token: str) -> str:
    """Hash a raw share token with SHA-256; only the hash is ever persisted."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def validate_workspace_id(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise SharedWorkspaceError("workspace_id is required", code="INVALID_PARAMS")
    value = raw.strip()
    if not SAFE_WORKSPACE_ID_RE.fullmatch(value):
        raise SharedWorkspaceError(
            "invalid workspace_id: must match ^[a-z0-9][a-z0-9_-]{0,63}$",
            code="INVALID_PARAMS",
        )
    return value


def validate_file_id(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise SharedWorkspaceError("file_id is required", code="INVALID_PARAMS")
    value = raw.strip()
    if not SAFE_FILE_ID_RE.fullmatch(value):
        raise SharedWorkspaceError("invalid file_id", code="INVALID_PARAMS")
    return value


def validate_link_id(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise SharedWorkspaceError("link_id is required", code="INVALID_PARAMS")
    value = raw.strip()
    if not SAFE_LINK_ID_RE.fullmatch(value):
        raise SharedWorkspaceError("invalid link_id", code="INVALID_PARAMS")
    return value


def validate_upload_id(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise SharedWorkspaceError("upload_id is required", code="INVALID_PARAMS")
    value = raw.strip()
    if not SAFE_UPLOAD_ID_RE.fullmatch(value):
        raise SharedWorkspaceError("invalid upload_id", code="INVALID_PARAMS")
    return value


def is_credential_filename(name: str) -> bool:
    lowered = name.strip().lower()
    if not lowered:
        return True
    if lowered in _REFUSED_EXACT_NAMES:
        return True
    if lowered.startswith(".env"):
        return True
    if lowered.endswith(_REFUSED_SUFFIXES):
        return True
    return False


def validate_rel_path(raw: Any, *, allow_root: bool = False) -> str:
    """Validate and normalize a logical POSIX path inside a shared workspace.

    Rejects absolute paths, drive prefixes, backslashes, NUL/control characters,
    ``..`` traversal, ``.git`` segments, and credential-style filenames.
    """
    if raw is None:
        if allow_root:
            return ""
        raise SharedWorkspaceError("path is required", code="INVALID_PARAMS")
    if not isinstance(raw, str):
        raise SharedWorkspaceError("path must be a string", code="INVALID_PARAMS")
    if any(ch in raw for ch in ("\x00", "\n", "\r", "\t")):
        raise SharedWorkspaceError("control characters are forbidden in path", code="DENIED")
    if "\\" in raw:
        raise SharedWorkspaceError("backslashes are forbidden in path", code="DENIED")
    cleaned = raw.strip()
    if len(cleaned) > MAX_PATH_LEN:
        raise SharedWorkspaceError(f"path exceeds {MAX_PATH_LEN} characters", code="INVALID_PARAMS")
    if not cleaned or cleaned == ".":
        if allow_root:
            return ""
        raise SharedWorkspaceError("path is required", code="INVALID_PARAMS")
    if cleaned.startswith("/") or Path(cleaned).is_absolute():
        raise SharedWorkspaceError("absolute paths are forbidden", code="DENIED")
    first = cleaned.split("/", 1)[0]
    if ":" in first:
        raise SharedWorkspaceError("drive-prefixed paths are forbidden", code="DENIED")

    parts: list[str] = []
    for seg in cleaned.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            raise SharedWorkspaceError("path traversal ('..') is forbidden", code="DENIED")
        if seg.lower() == ".git":
            raise SharedWorkspaceError("'.git' path segments are forbidden", code="DENIED")
        if len(seg) > MAX_FILENAME_LEN:
            raise SharedWorkspaceError(f"path segment exceeds {MAX_FILENAME_LEN} chars", code="INVALID_PARAMS")
        if is_credential_filename(seg):
            raise SharedWorkspaceError(f"credential-style filename '{seg}' is forbidden", code="UNSAFE_CONTENT")
        parts.append(seg)

    if not parts:
        if allow_root:
            return ""
        raise SharedWorkspaceError("path must name a file or folder", code="INVALID_PARAMS")
    return PurePosixPath(*parts).as_posix()


def ensure_no_symlink_chain(root: Path, target: Path) -> Path:
    """Verify neither ``root`` nor any component between ``root`` and ``target`` is a symlink."""
    root_real = root.resolve()
    repo_real = REPOSITORY_ROOT.resolve()
    if root_real == repo_real or repo_real in root_real.parents or root_real in repo_real.parents:
        raise SharedWorkspaceError(
            "shared workspace root must never overlap the authoritative repository",
            code="DENIED",
        )
    if root.is_symlink():
        raise SharedWorkspaceError("shared workspace root must not be a symlink", code="DENIED")
    try:
        rel = target.relative_to(root)
    except ValueError as exc:
        raise SharedWorkspaceError("path escapes shared workspace root", code="DENIED") from exc
    cur = root
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            raise SharedWorkspaceError("symlinks are forbidden in shared workspace storage", code="DENIED")
    resolved = target.resolve()
    try:
        resolved.relative_to(root_real)
    except ValueError as exc:
        raise SharedWorkspaceError("resolved path escapes shared workspace root", code="DENIED") from exc
    return resolved


def is_binary_bytes(data: bytes) -> bool:
    """Heuristic check: NUL byte or invalid UTF-8 indicates binary data."""
    if not data:
        return False
    if b"\x00" in data[:8192]:
        return True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:  # non-UTF-8 bytes indicate binary content
        return True
    return False


def guess_mime_type(rel_path: str, data: bytes, supplied_mime: str = "") -> str:
    """Resolve a normalized MIME type without blindly trusting active web types."""
    supplied = str(supplied_mime or "").strip().lower().split(";", 1)[0].strip()
    guessed, _ = mimetypes.guess_type(rel_path)
    if supplied and "/" in supplied and len(supplied) <= 120:
        return supplied
    if guessed:
        return guessed.lower()
    return "application/octet-stream" if is_binary_bytes(data) else "text/plain"


def detect_secrets_in_bytes(data: bytes, rel_path: str = "") -> str | None:
    """Return a non-empty reason if ``data`` or ``rel_path`` appears to carry secrets/credentials.

    Never returns the secret value itself.
    """
    if rel_path:
        for seg in PurePosixPath(rel_path).parts:
            if is_credential_filename(seg):
                return "credential_filename"
    if not data:
        return None
    sample = data[: 2 * 1024 * 1024]
    if _PRIVATE_KEY_RE.search(sample):
        return "private_key_material"
    if _SECRET_INLINE_RE.search(sample):
        return "inline_credential_or_token"
    if not is_binary_bytes(sample[:8192]):
        for match in _SECRET_ASSIGN_RE.finditer(sample):
            key = match.group(1).decode("utf-8", errors="ignore").lower()
            val = match.group(2).decode("utf-8", errors="ignore").strip().lower()
            if val in _SAFE_PLACEHOLDER_VALUES or val.startswith(("${", "$", "<")):
                continue
            if (
                key in _SECRET_KEY_EXACT
                or key.endswith(("_secret", "_token", "_password", "_api_key", "_private_key"))
                or any(sub in key for sub in _SECRET_KEY_SUBSTR)
            ):
                return "credential_assignment"
    return None


def is_unsafe_executable(rel_path: str, mime_type: str, data: bytes = b"") -> bool:
    suffix = PurePosixPath(rel_path).suffix.lower()
    if suffix in EXECUTABLE_SUFFIXES:
        return True
    if str(mime_type or "").lower().split(";", 1)[0].strip() in EXECUTABLE_MIMES:
        return True
    if data[:4] == b"\x7fELF" or data[:2] == b"MZ":
        return True
    return False


def is_active_web_content(rel_path: str, mime_type: str, data: bytes = b"") -> bool:
    suffix = PurePosixPath(rel_path).suffix.lower()
    if suffix in ACTIVE_WEB_SUFFIXES:
        return True
    if str(mime_type or "").lower().split(";", 1)[0].strip() in ACTIVE_WEB_MIMES:
        return True
    head = data[:512].lstrip().lower()
    if head.startswith((b"<!doctype html", b"<html", b"<svg", b"<script")):
        return True
    return False


def check_public_content_safety(rel_path: str, mime_type: str, data: bytes) -> None:
    """Refuse secrets, executables, and active web content before public publication."""
    secret_reason = detect_secrets_in_bytes(data, rel_path=rel_path)
    if secret_reason:
        raise SharedWorkspaceError(
            f"public link refused: sensitive credential content detected ({secret_reason})",
            code="SECRET_CONTENT_REFUSED",
        )
    if is_unsafe_executable(rel_path, mime_type, data):
        raise SharedWorkspaceError(
            "public link refused: executable or script file type is not permitted for public sharing",
            code="UNSAFE_FILE_TYPE",
        )
    if is_active_web_content(rel_path, mime_type, data):
        raise SharedWorkspaceError(
            "public link refused: active web content (HTML/SVG/JS/XML) cannot be published directly",
            code="UNSAFE_ACTIVE_CONTENT",
        )


def scan_blob_for_malware(path: Path, *, fail_closed: bool = False) -> None:
    """Run existing malware scanner contract when available; infected ALWAYS refused."""
    try:
        from core.services.malware_scan import is_upload_allowed

        allowed, report = is_upload_allowed(str(path), block_on_unavailable=fail_closed)
    except Exception as exc:
        if fail_closed:
            raise SharedWorkspaceError(
                f"malware scan unavailable for high-risk file: {type(exc).__name__}",
                code="SCAN_UNAVAILABLE",
            ) from exc
        return
    if not allowed:
        raise SharedWorkspaceError(
            f"file rejected by security scan ({report.status})",
            code="MALWARE_REJECTED",
        )


def safe_download_headers(
    filename: str,
    mime_type: str,
    *,
    sha256: str,
    revision: int,
    file_id: str,
    public: bool = False,
) -> tuple[str, dict[str, str]]:
    """Build safe download MIME type and security headers preventing XSS / active execution."""
    clean_name = re.sub(r'[^A-Za-z0-9._ -]+', "_", PurePosixPath(filename).name).strip(" .") or "download.bin"
    lowered_mime = str(mime_type or "").lower().split(";", 1)[0].strip()
    if (
        not lowered_mime
        or lowered_mime in ACTIVE_WEB_MIMES
        or lowered_mime in EXECUTABLE_MIMES
        or PurePosixPath(filename).suffix.lower() in ACTIVE_WEB_SUFFIXES
    ):
        safe_mime = "application/octet-stream"
    elif lowered_mime.startswith("text/"):
        safe_mime = "text/plain; charset=utf-8"
    else:
        safe_mime = lowered_mime

    headers = {
        "Content-Disposition": f'attachment; filename="{clean_name}"',
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox; frame-ancestors 'none'",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store, max-age=0",
        "X-Nexus-File-Id": file_id,
        "X-Nexus-Revision": str(revision),
        "X-Nexus-SHA256": sha256,
        "X-Nexus-Untrusted-Data": "true",
    }
    if public:
        headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    return safe_mime, headers


def sanitize_audit_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip any forbidden token/secret keys before emitting to EventBus or audit log."""
    out: dict[str, Any] = {}
    for k, v in payload.items():
        lk = str(k).lower()
        if lk in _FORBIDDEN_AUDIT_KEYS or lk.endswith(("_token", "_secret")):
            continue
        if isinstance(v, str):
            out[str(k)] = v[:MAX_AUDIT_FIELD_LEN]
        elif isinstance(v, (int, float, bool)) or v is None:
            out[str(k)] = v
        elif isinstance(v, list):
            out[str(k)] = [str(item)[:120] for item in v[:30]]
        else:
            out[str(k)] = str(v)[:MAX_AUDIT_FIELD_LEN]
    return out


def write_private_atomic(path: Path, data: bytes) -> None:
    """Atomically write bytes with mode 0600 and fsync so crashes never leave half-files."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.{os.getpid()}.{secrets.token_hex(6)}.tmp"
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:  # temp file is mode 0600 and primary exception is re-raised below
            pass
        raise


def audit_shared_event(
    event_type: str,
    payload: dict[str, Any],
    *,
    audit_log_path: Path | None = None,
) -> None:
    """Publish a sanitized, token-free audit event to EventBus and optional private JSONL log."""
    clean = sanitize_audit_payload(payload)
    record = {
        "ts": now_iso(),
        "event": event_type,
        **clean,
    }
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(event_type, clean)
    except Exception:
        logger.warning("nexus shared audit: event_bus publish failed event=%s", event_type)
    if audit_log_path is not None:
        try:
            audit_log_path.parent.mkdir(parents=True, exist_ok=True)
            line = (json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
            fd = os.open(
                str(audit_log_path),
                os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW,
                0o600,
            )
            try:
                os.write(fd, line)
            finally:
                os.close(fd)
        except Exception:
            logger.warning("nexus shared audit: log append failed event=%s", event_type)
