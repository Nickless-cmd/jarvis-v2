"""Bounded, offline dokumentkonvertering til read_attachment (MarkItDown).

Tre adskilte lag:
  1. acquisition: ``read_bounded`` læser højst MAX_INPUT_BYTES+1 (ingen full-read-før-cap).
  2. validering: signatur + ZIP-container-budgets (antal, samlet/pr-entry, ratio).
  3. konvertering: kun PPTX/XLSX via MarkItDown med eksplicit allowlist af
     converters (ingen builtins, ingen plugins, ingen LLM) i en isoleret
     subprocess (python -I) med RLIMIT_AS/CPU, wall-timeout, netværks-/subprocess-
     spærring og ren stdin/stdout. PDF bruger eksisterende pypdf (side-trofast).

Intet caches eller persisteres. Kaldere ejer autorisation; helperen får kun bytes.
Resultatet er altid en dict med ``extraction_status`` (complete|truncated|partial|
unsupported|failed) – aldrig en tom succes.
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
import threading
import zipfile
from typing import Any

MAX_INPUT_BYTES = 20 * 1024 * 1024
MAX_ZIP_ENTRIES = 2_000
MAX_ZIP_ENTRY_BYTES = 50 * 1024 * 1024
MAX_ZIP_TOTAL_BYTES = 150 * 1024 * 1024
MAX_ZIP_RATIO = 200
MAX_OUTPUT_CHARS = 8_000          # samme loft som eksisterende text-læsning
_RAW_OUTPUT_CAP = 2_000_000       # worker-output før klip
WALL_SECONDS = 30
RLIMIT_AS_BYTES = 1536 * 1024 * 1024
RLIMIT_CPU_SECONDS = 30
_CONCURRENCY = threading.BoundedSemaphore(2)

_OFFICE = {
    "pptx": ("ppt/presentation.xml", ".pptx", "PptxConverter"),
    "xlsx": ("xl/workbook.xml", ".xlsx", "XlsxConverter"),
}
_UNSUPPORTED_REASON = {
    "docx": "docx-converter-dependency-missing (mammoth ikke installeret i runtime)",
}

_WORKER = r'''
import sys, io, json, resource, socket
a, c = int(sys.argv[1]), int(sys.argv[2])
resource.setrlimit(resource.RLIMIT_AS, (a, a))
resource.setrlimit(resource.RLIMIT_CPU, (c, c))
def _deny(*x, **k): raise PermissionError("denied-in-conversion")
socket.socket.connect = _deny; socket.socket.connect_ex = _deny
socket.create_connection = _deny; socket.getaddrinfo = _deny
import os, subprocess
for n in ("system","popen","fork","execv","execve","execvp","spawnv","posix_spawn"):
    if hasattr(os, n): setattr(os, n, _deny)
subprocess.Popen = _deny
import markitdown
from markitdown import MarkItDown
from markitdown import converters as cv
ver = getattr(markitdown, "__version__", "?")
name = sys.argv[3]
data = sys.stdin.buffer.read()
md = MarkItDown(enable_builtins=False, enable_plugins=False)
md.register_converter(getattr(cv, name)())
r = md.convert_stream(io.BytesIO(data), file_extension=sys.argv[4])
sys.stdout.write(json.dumps({"ok": True, "version": ver, "markdown": r.markdown[:int(sys.argv[5])]}))
'''


def read_bounded(path: str, limit: int = MAX_INPUT_BYTES) -> tuple[bytes | None, str | None]:
    """Læs højst limit bytes; returnér (None, 'too-large') hvis filen er større."""
    try:
        with open(path, "rb") as fh:
            data = fh.read(limit + 1)
    except OSError as exc:  # returneres som typet fejl-reason
        return None, f"read-failed: {type(exc).__name__}"
    if len(data) > limit:
        return None, "too-large"
    return data, None


def detect_format(data: bytes, filename: str = "", mime: str = "") -> str | None:
    """Signatur-baseret; navn/MIME er kun hint og kan ikke overstyre indholdet."""
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:4] != b"PK\x03\x04":
        return None
    try:
        names = set(zipfile.ZipFile(io.BytesIO(data)).namelist())
    except zipfile.BadZipFile:  # korrupt container rapporteres eksplicit som corrupt-zip
        return "corrupt-zip"
    if "word/document.xml" in names:
        return "docx"
    for fmt, (marker, _e, _c) in _OFFICE.items():
        if marker in names:
            return fmt
    return None


def _check_zip(data: bytes) -> str | None:
    try:
        infos = zipfile.ZipFile(io.BytesIO(data)).infolist()
    except zipfile.BadZipFile:  # korrupt container rapporteres eksplicit
        return "corrupt-container"
    if len(infos) > MAX_ZIP_ENTRIES:
        return "container-too-many-entries"
    total = 0
    for i in infos:
        if i.file_size > MAX_ZIP_ENTRY_BYTES:
            return "container-entry-too-large"
        if i.compress_size and i.file_size / i.compress_size > MAX_ZIP_RATIO and i.file_size > 1_000_000:
            return "container-ratio-exceeded"
        total += i.file_size
    if total > MAX_ZIP_TOTAL_BYTES:
        return "container-total-too-large"
    return None


def _fail(fmt: str | None, status: str, reason: str) -> dict[str, Any]:
    return {"extraction_status": status, "format": fmt, "reason": reason, "markdown": ""}


def _convert_pdf(data: bytes) -> dict[str, Any]:
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            return _fail("pdf", "unsupported", "encrypted-pdf")
        total = len(reader.pages)
        parts: list[str] = []
        used = 0
        read_pages = 0
        for idx, page in enumerate(reader.pages):
            if used >= MAX_OUTPUT_CHARS:
                break
            txt = (page.extract_text() or "").strip()
            read_pages = idx + 1
            if txt:
                parts.append(f"## Side {idx + 1}\n\n{txt}")
                used += len(txt)
    except Exception as exc:  # noqa: BLE001
        return _fail("pdf", "failed", f"parse-failed: {type(exc).__name__}")
    body = "\n\n".join(parts)
    if not body.strip():
        return _fail("pdf", "unsupported", "no-extractable-text (scannet? OCR er ikke aktiv)")
    clipped = len(body) > MAX_OUTPUT_CHARS
    return {
        "extraction_status": "truncated" if (clipped or read_pages < total) else "complete",
        "format": "pdf", "converter": "pypdf", "total_pages": total,
        "pages_read": read_pages, "markdown": body[:MAX_OUTPUT_CHARS],
    }


def convert_document(data: bytes, filename: str = "", mime: str = "") -> dict[str, Any]:
    """Konvertér allerede-autoriserede, størrelses-begrænsede bytes."""
    if len(data) > MAX_INPUT_BYTES:
        return _fail(None, "failed", "too-large")
    fmt = detect_format(data, filename, mime)
    if fmt == "pdf":
        return _convert_pdf(data)
    if fmt == "corrupt-zip":
        return _fail(None, "failed", "corrupt-container")
    if fmt in _UNSUPPORTED_REASON:
        return _fail(fmt, "unsupported", _UNSUPPORTED_REASON[fmt])
    if fmt not in _OFFICE:
        return _fail(fmt, "unsupported", "format-not-in-allowlist")
    bad = _check_zip(data)
    if bad:
        return _fail(fmt, "failed", bad)
    _marker, ext, conv = _OFFICE[fmt]
    if not _CONCURRENCY.acquire(blocking=False):
        return _fail(fmt, "failed", "busy-try-again")
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", _WORKER, str(RLIMIT_AS_BYTES),
             str(RLIMIT_CPU_SECONDS), conv, ext, str(_RAW_OUTPUT_CAP)],
            input=data, capture_output=True, timeout=WALL_SECONDS, check=False,
        )
    except subprocess.TimeoutExpired:  # timeout rapporteres som failed/timeout; subprocess.run dræber workeren
        return _fail(fmt, "failed", "timeout")
    except OSError as exc:  # worker kunne ikke startes; rapporteres som failed
        return _fail(fmt, "failed", f"worker-unavailable: {type(exc).__name__}")
    finally:
        _CONCURRENCY.release()
    if proc.returncode != 0:
        return _fail(fmt, "failed", "converter-error")
    try:
        out = json.loads(proc.stdout.decode("utf-8", errors="replace"))
    except ValueError:  # ugyldigt worker-output rapporteres som failed
        return _fail(fmt, "failed", "converter-bad-output")
    md = str(out.get("markdown") or "")
    if not md.strip():
        return _fail(fmt, "unsupported", "no-extractable-text")
    clipped = len(md) > MAX_OUTPUT_CHARS
    res = {
        "extraction_status": "truncated" if clipped else "complete",
        "format": fmt, "converter": f"markitdown {out.get('version')}",
        "markdown": md[:MAX_OUTPUT_CHARS],
    }
    if fmt == "xlsx":
        res["warnings"] = ["formler vises som cachede værdier; intet genberegnet"]
    return res
