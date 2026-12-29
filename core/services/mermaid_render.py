"""Mermaid → PNG bag én defensiv servergrænse.

Desk tegner ```mermaid selv. Mobilen og ``render_mermaid``-værktøjet bruger
denne service, fordi Mermaid kræver en rigtig layoutmotor til ``getBBox()``;
jsdom giver forkert geometri. Browseren er nødvendig, men diagramkilden er
ubetroet input. Den må aldrig blive til markup, netværksadgang eller ubundet
arbejde på værten.

Grænsen er fail-closed: validering før dyrere arbejde, bwrap uden netværk med
clearenv/frisk profil/read-only assets, systemd-scope med TasksMax/MemoryMax/
CPUQuota, højst to jobs på værten og ét pr. principal, ingen ventekø, én
monoton deadline og bundne outputstrømme. Kan grænsen ikke etableres, er
svaret ``renderer_unavailable``.

Chromium kører med ``--no-sandbox`` inde i bwrap: nested userns er blokeret
(``uid_map: Operation not permitted``, målt 28/12-2026), så Chromiums egen
sandkasse kan ikke etableres der. Sandkassen er bwrap alene — uden netværk,
read-only assets, clearenv og tmpfs. Flaget bruges aldrig uden for bwrap.
"""
from __future__ import annotations

import base64
import fcntl
import hashlib
import html
import json
import logging
import math
import os
import re
import shutil
import signal
import struct
import subprocess
import tempfile
import threading
import time
import uuid
import zlib
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

CHROME_STIER = (
    # Headless shell først: fuld Chrome 145 hænger i --dump-dom/--screenshot
    # på Nexus-værten (målt 28/12), shellen rendrer på ~0,5 s. Stien er
    # chrome-headless-shell-linux64/chrome-headless-shell i Playwright 1208.
    Path.home() / ".cache/ms-playwright/chromium_headless_shell-1208/chrome-headless-shell-linux64/chrome-headless-shell",
    Path.home() / ".cache/ms-playwright/chromium-1208/chrome-linux64/chrome",
)
MERMAID_STIER = (
    Path("/media/projects/jarvis-v2/apps/jarvis-desk/node_modules/mermaid/dist/mermaid.min.js"),
)
SIKKERHEDSNIVEAU = "strict"
POLICY_VERSION = "mermaid-p1-v1"

MAX_KILDE_BYTES = 20_000
MAX_BODY_BYTES = 128 * 1024
MAX_SVG_BYTES = 2 * 1024 * 1024
MAX_STDOUT_BYTES = 8 * 1024 * 1024
MAX_STDERR_BYTES = 64 * 1024
MAX_PNG_BYTES = 4_000_000
MAX_BREDDE = 1400
MAX_HOEJDE = 1600
MAX_PIXELS = MAX_BREDDE * MAX_HOEJDE
JOB_DEADLINE_S = 20.0
CLEANUP_GRACE_S = 2.0
TEGN_GRAENSE_S = int(JOB_DEADLINE_S)
MAX_GLOBALE_JOBS = 2
MAX_SUBSCRIBERS = 32
CACHE_MAX_BYTES = 32 * 1024 * 1024
CACHE_MAX_ENTRIES = 128
CACHE_TTL_S = 3600.0
NEGATIVE_CACHE_TTL_S = 60.0
PRINCIPAL_REQUESTS_PER_MINUTE = 60
PRINCIPAL_MISSES_PER_MINUTE = 20
WORKER_MEMORY_MAX = "768M"
WORKER_CPU_QUOTA = "200%"
WORKER_TASKS_MAX = 128
WORKER_TMPFS_BYTES = 64 * 1024 * 1024
WORKER_FILE_SIZE = 64 * 1024 * 1024
WORKER_OPEN_FILES = 512  # 128 dræbte fuld Chrome (Too many open files i zygote)
BAGGRUND = "#0d1117"


class MermaidFejl(RuntimeError):
    code = "mermaid_error"
    http_status = 422
    retryable = False
    deterministic = False

    def __init__(self, message: str, *, retry_after: int | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class MermaidUgyldig(MermaidFejl):
    code = "invalid_diagram"
    deterministic = True


class MermaidOptaget(MermaidFejl):
    code = "renderer_busy"
    http_status = 429
    retryable = True


class MermaidUtilgaengelig(MermaidFejl):
    code = "renderer_unavailable"
    http_status = 503
    retryable = True


class MermaidTimeout(MermaidFejl):
    code = "renderer_timeout"
    http_status = 504
    retryable = True


class MermaidAnnulleret(MermaidFejl):
    code = "renderer_cancelled"
    http_status = 499
    retryable = True


def find_chrome() -> Path | None:
    for sti in CHROME_STIER:
        if sti.exists() and sti.is_file():
            return sti
    return None


def find_mermaid() -> Path | None:
    for sti in MERMAID_STIER:
        if sti.exists() and sti.is_file():
            return sti
    return None


_asset_hash_cache: dict[tuple[str, int, int], str] = {}
_asset_hash_lock = threading.Lock()


def _asset_hash(path: Path) -> str:
    st = path.stat()
    key = (str(path), st.st_size, st.st_mtime_ns)
    with _asset_hash_lock:
        if key in _asset_hash_cache:
            return _asset_hash_cache[key]
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    digest = h.hexdigest()
    with _asset_hash_lock:
        _asset_hash_cache.clear()
        _asset_hash_cache[key] = digest
    return digest


def _minimal_env() -> dict[str, str]:
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    runtime = Path(f"/run/user/{os.getuid()}")
    if runtime.is_dir():
        env["XDG_RUNTIME_DIR"] = str(runtime)
        if (runtime / "bus").exists():
            env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime / 'bus'}"
    return env


def _scope_argv(unit: str) -> list[str]:
    exe = shutil.which("systemd-run")
    if not exe:
        raise MermaidUtilgaengelig("rendererens cgroup-grænse er ikke tilgængelig")
    return [
        exe, "--user", "--scope", "--quiet", "--collect", f"--unit={unit}",
        "-p", f"TasksMax={WORKER_TASKS_MAX}",
        "-p", f"MemoryMax={WORKER_MEMORY_MAX}",
        "-p", "MemorySwapMax=0",
        "-p", f"CPUQuota={WORKER_CPU_QUOTA}", "--",
    ]


def _prlimit_argv(cpu_seconds: int) -> list[str]:
    exe = shutil.which("prlimit")
    if not exe:
        raise MermaidUtilgaengelig("rendererens ressourcegrænse er ikke tilgængelig")
    return [
        exe, f"--cpu={max(1, int(cpu_seconds))}",
        f"--nofile={WORKER_OPEN_FILES}", f"--fsize={WORKER_FILE_SIZE}",
        "--core=0", "--",
    ]


def _bwrap_base_argv() -> list[str]:
    exe = shutil.which("bwrap")
    if not exe:
        raise MermaidUtilgaengelig("rendererens sandbox er ikke tilgængelig")
    argv = [exe, "--unshare-all", "--die-with-parent", "--new-session",
            "--cap-drop", "ALL", "--clearenv"]
    for path in ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64",
                  "/etc/ld.so.cache", "/etc/alternatives", "/etc/fonts",
                  "/etc/localtime"):
        if os.path.exists(path):
            argv += ["--ro-bind", path, path]
    argv += [
        "--proc", "/proc", "--dev", "/dev",
        "--size", str(WORKER_TMPFS_BYTES), "--tmpfs", "/tmp",
        "--tmpfs", "/home",
        "--setenv", "PATH", "/usr/bin:/bin",
        "--setenv", "HOME", "/tmp",
        "--setenv", "TMPDIR", "/tmp",
        "--setenv", "XDG_CACHE_HOME", "/tmp/cache",
        "--setenv", "XDG_CONFIG_HOME", "/tmp/config",
        "--setenv", "LANG", "C.UTF-8",
    ]
    return argv


_probe_lock = threading.Lock()
_probe_run_lock = threading.Lock()
_probe_cache: tuple[float, tuple[bool, str]] | None = None


def _sandbox_probe(*, force: bool = False) -> tuple[bool, str]:
    global _probe_cache
    now = time.monotonic()
    with _probe_lock:
        if not force and _probe_cache:
            ttl = 300.0 if _probe_cache[1][0] else 30.0
            if now - _probe_cache[0] < ttl:
                return _probe_cache[1]
    with _probe_run_lock:
        return _sandbox_probe_locked(force=force)


def _sandbox_probe_locked(*, force: bool = False) -> tuple[bool, str]:
    """Faktisk isoleret renderprøve — ikke kun /usr/bin/true i bwrap.

    Codex målte 28/12 falsk grøn: bwrap+true bestod, mens Chromium døde
    med exit 134 (No usable sandbox). Readiness må derfor kun sige klar,
    når begge stadier (mermaid→SVG og SVG→PNG) er kørt gennem den
    samme isolerede pipeline som et rigtigt job, med valideret PNG.
    Succes caches 300 s, fejl 30 s, så readiness ikke hamrer renderer
    men heller ikke hænger fast i en forældet fejl.
    """
    global _probe_cache
    now = time.monotonic()
    with _probe_lock:
        if not force and _probe_cache:
            ttl = 300.0 if _probe_cache[1][0] else 30.0
            if now - _probe_cache[0] < ttl:
                return _probe_cache[1]
    try:
        if find_chrome() is None or find_mermaid() is None:
            result = (False, "renderer-assets mangler")
        else:
            deadline = time.monotonic() + JOB_DEADLINE_S
            svg = _render_svg_locked(
                "flowchart LR\n  A[Probe] --> B[OK]",
                deadline=deadline, cancel_event=None, _skip_probe=True,
            )
            png, _w, _h = _rasterise_locked(
                svg, bredde=320, maks_hoejde=320,
                deadline=deadline, cancel_event=None, _skip_probe=True,
            )
            result = (True, "klar") if png else (
                False, "rendererens isolerede renderprøve gav intet output")
    except Exception:
        result = (False, "rendererens isolerede renderprøve fejlede "
                         "(sandbox/cgroup/Chromium)")
    with _probe_lock:
        _probe_cache = (time.monotonic(), result)
    return result


def readiness() -> dict[str, Any]:
    chrome, mermaid = find_chrome(), find_mermaid()
    sandbox_ok, grund = _sandbox_probe() if chrome and mermaid else (False, "assets mangler")
    data: dict[str, Any] = {
        "ready": bool(chrome and mermaid and sandbox_ok),
        "policy_version": POLICY_VERSION,
        "sandbox": sandbox_ok,
        "sandbox_reason": grund,
        "limits": {
            "global_jobs": MAX_GLOBALE_JOBS, "queue": 0,
            "deadline_s": JOB_DEADLINE_S, "cleanup_s": CLEANUP_GRACE_S,
            "memory_max": WORKER_MEMORY_MAX, "cpu_quota": WORKER_CPU_QUOTA,
            "tasks_max": WORKER_TASKS_MAX, "tmpfs_bytes": WORKER_TMPFS_BYTES,
        },
    }
    if chrome:
        data["chrome_sha256"] = _asset_hash(chrome)
    if mermaid:
        data["mermaid_sha256"] = _asset_hash(mermaid)
    return data


def tilgaengelig() -> tuple[bool, str]:
    if find_chrome() is None:
        return False, "ingen chromium-binær fundet (se CHROME_STIER)"
    if find_mermaid() is None:
        return False, "mermaid.js ikke fundet (se MERMAID_STIER)"
    return _sandbox_probe()


def _json_for_html_script(value: Any) -> str:
    return (
        json.dumps(value, ensure_ascii=True, separators=(",", ":"))
        .replace("<", "\\u003c").replace(">", "\\u003e")
        .replace("&", "\\u0026").replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _csp_hash(script: str) -> str:
    return "sha256-" + base64.b64encode(
        hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")


def _side(kilde: str) -> str:
    data_script = (
        f"const KILDE={_json_for_html_script(kilde)};"
        "mermaid.initialize({startOnLoad:false,theme:'dark',"
        f"securityLevel:{_json_for_html_script(SIKKERHEDSNIVEAU)},"
        "maxTextSize:20000,maxEdges:500,flowchart:{htmlLabels:true}});"
        "mermaid.render('jarvis-diagram',KILDE).then("
        "r=>{document.title=JSON.stringify({ok:true,svg:r.svg});}"
        ").catch(e=>{document.title=JSON.stringify({ok:false,fejl:'invalid'});});"
    )
    csp = (
        "default-src 'none'; "
        f"script-src file: '{_csp_hash(data_script)}'; "
        "style-src 'unsafe-inline'; img-src data:; font-src data:; "
        "connect-src 'none'; object-src 'none'; base-uri 'none'; "
        "form-action 'none'; worker-src blob:; child-src blob:"
    )
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\">"
        f"<meta http-equiv=\"Content-Security-Policy\" content=\"{html.escape(csp, quote=True)}\">"
        "</head><body>"
        "<script src=\"file:///opt/mermaid/mermaid.min.js\"></script>"
        f"<script>{data_script}</script></body></html>"
    )


def _svg_side(svg: str) -> str:
    csp = (
        "default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; "
        "img-src data:; font-src data:; connect-src 'none'; object-src 'none'; "
        "base-uri 'none'; form-action 'none'"
    )
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\">"
        f"<meta http-equiv=\"Content-Security-Policy\" content=\"{html.escape(csp, quote=True)}\">"
        f"<style>html,body{{margin:0;padding:0;background:{BAGGRUND};overflow:hidden;}}"
        "#w svg{width:100%!important;height:auto!important;max-width:none!important;display:block;}"
        f"</style></head><body><div id=\"w\">{svg}</div></body></html>"
    )
#: Fuldbredde-kolon. Ser ud som en kolon, er ikke mermaids grammatik-token.
_FULDBREDDE_KOLON = '：'

#: Et klokkeslæt (``HH:mm``, evt. med sekunder) og en dato, evt. med
#: klokkeslæt. Med ``dateFormat HH:mm`` er klokkeslæt opgavernes start/slut,
#: og deres kolon er IKKE grammatik — den må aldrig renses væk.
_GANTT_TID = r'\d{1,2}:\d{2}(?::\d{2})?'
_GANTT_DATO_TID = rf'(?:\d{{4}}-\d{{2}}-\d{{2}}(?:[ ]{_GANTT_TID})?|{_GANTT_TID})'
_GANTT_VARIGHED = r'\d+(?:\.\d+)?\s*(?:ms|[dwmyhs])'
_GANTT_ID = r'[A-Za-z_][A-Za-z0-9_-]*'

#: Hele metadata-delen efter en gantt-opgaves kolon, forankret i begge
#: ender: status-flag, så enten ``after <id>``, ``<id>, start, slut``,
#: ``start, slut`` eller en varighed. Forankringen er pointen — den
#: afgør HVILKEN kolon der er metadata-kolonnet. Den gamle regel tog den
#: SIDSTE kolon på linjen, så ``QA :t2, 10:00, 11:15`` fik alle sine
#: kolonner (også klokkeslætets og metadataens) skiftet til fuldbredde,
#: og et gyldigt diagram blev ødelagt af rensningen selv.
_GANTT_METADATA_LINJE = re.compile(
    r'^\s*(?:(?:done|active|crit|milestone)\s*,\s*)*'
    rf'(?:after\s+{_GANTT_ID}(?:\s*,\s*(?:{_GANTT_DATO_TID}|{_GANTT_VARIGHED}))?'
    rf'|{_GANTT_ID}\s*,\s*(?:{_GANTT_DATO_TID}|{_GANTT_VARIGHED})'
    rf'(?:\s*,\s*(?:{_GANTT_DATO_TID}|{_GANTT_VARIGHED}))?'
    rf'|{_GANTT_DATO_TID}(?:\s*,\s*(?:{_GANTT_DATO_TID}|{_GANTT_VARIGHED}))?'
    rf'|{_GANTT_VARIGHED})'
    r'\s*$',
    re.IGNORECASE,
)

#: Løs metadata-genkendelse til fallback: status, dato, klokkeslæt,
#: varighed eller `after` et sted efter kolonnet.
_GANTT_METADATA = re.compile(
    r'(?:\b(?:done|active|crit|milestone|after)\b|\d{4}-\d{2}-\d{2}'
    rf'|{_GANTT_TID}|\d+\s*(?:ms|[dwmyhs])\b)'
)


def rens_gantt_kolonner(kilde: str) -> str:
    """Uescapede koloner i gantt-titler/sektioner/opgavenavne → fuldbredde.

    Kendt fejl (companion-paritet, 27/12-2026): modellen skriver naturligt
    ``title Plan: Q1`` eller ``Review: kode :a1, 2026-01-01, 3d``, men i
    gantt-grammatikken er kolonnet det token der starter opgavens metadata,
    så mermaid afviser hele diagrammet og klienten falder tilbage til rå
    kode. Kolonnen i TEKSTEN er ikke en fejl i indholdet — den skal bare
    ikke læses som grammatik. Fuldbredde-kolon (：) tegnes som en kolon og
    parses ikke som token.

    Kun gantt røres, og kun tekst-kolonner: metadata-kolonnet på en
    opgavelinje står urørt. Det findes som den første kolon, hvor resten
    af linjen ER metadata (status/id/dato/klokkeslæt/varighed/after) —
    ikke som den sidste kolon, for med ``dateFormat HH:mm`` er den sidste
    kolon klokkeslætets (``QA :t2, 10:00, 11:15`` er gyldig og skal stå
    helt urørt). Genkendes metadataen ikke af den strenge regel, bruges
    en løsere: den sidste kolon, der ikke sidder inde i et klokkeslæt
    (ciffer på begge sider), og hvor resten indeholder metadata. Er der
    ingen metadata, er kolonnerne tekst. Alt andet — flowchart,
    sequence, … — returneres uændret; dér er kolonner lovlige og
    meningsbærende.

    Samme regel findes i desk (`rensGanttKolonner` i MermaidBlock.tsx),
    fordi desk rendrer klient-side og aldrig når denne funktion. Ændres
    reglen her, skal den ændres dér — testene på begge sider bruger de
    samme eksempler.
    """
    linjer = (kilde or '').split('\n')
    foerste = next((ln.strip() for ln in linjer if ln.strip()), '')
    if not foerste.lower().startswith('gantt'):
        return kilde
    ud: list[str] = []
    for ln in linjer:
        strippet = ln.strip()
        if re.match(r'(?i)(title|section)\b', strippet):
            ud.append(ln.replace(':', _FULDBREDDE_KOLON))
            continue
        if ':' not in ln or re.match(
            r'(?i)(dateformat|axisformat|tickinterval|excludes|includes|'
            r'todaymarker|weekday|weekend|%%)',
            strippet,
        ):
            ud.append(ln)
            continue
        kolonner = [i for i, tegn in enumerate(ln) if tegn == ':']
        # Metadata-kolonnet: første kolon hvor resten af linjen er metadata.
        # Tekst-kolonner før det renses; metadataen (inkl. klokkeslætets
        # kolonner) står urørt.
        valgt = next(
            (i for i in kolonner if _GANTT_METADATA_LINJE.match(ln[i + 1:])),
            None,
        )
        if valgt is None:
            # Løsere fallback til metadata den strenge regel ikke kender
            # (fx et id der starter med et ciffer): sidste kolon der ikke
            # sidder inde i et klokkeslæt, med metadata efter sig.
            valgt = next(
                (
                    i
                    for i in reversed(kolonner)
                    if not (
                        0 < i < len(ln) - 1
                        and ln[i - 1].isdigit()
                        and ln[i + 1].isdigit()
                    )
                    and _GANTT_METADATA.search(ln[i + 1:])
                ),
                None,
            )
        if valgt is None:
            ud.append(ln.replace(':', _FULDBREDDE_KOLON))
        else:
            ud.append(
                ln[:valgt].replace(':', _FULDBREDDE_KOLON) + ':' + ln[valgt + 1:]
            )
    return '\n'.join(ud)


_DIRECTIVE_RE = re.compile(r"%%\s*\{.*?\}\s*%%", re.DOTALL)


def _utf8_len(value: str) -> int:
    try:
        return len(value.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise MermaidUgyldig("mermaid-kilden er ikke gyldig UTF-8-tekst") from exc


def valider_kilde(kilde: Any) -> str:
    """Rå bytes først, så normalisering; begge under samme loft."""
    if not isinstance(kilde, str):
        raise MermaidUgyldig("kilde skal være tekst")
    if _utf8_len(kilde) > MAX_KILDE_BYTES:
        raise MermaidUgyldig(f"mermaid-kilden er over {MAX_KILDE_BYTES} bytes")
    stripped = kilde.strip()
    if not stripped:
        raise MermaidUgyldig("tom mermaid-kilde — der er intet diagram at tegne")
    if stripped.startswith("---") or _DIRECTIVE_RE.search(stripped):
        # Frontmatter/init-direktiver kan forsøge at svække securityLevel
        # eller ressource-lofter. Den faste konfiguration er hele kontrakten.
        raise MermaidUgyldig("mermaid-direktiver/frontmatter er ikke tilladt")
    normalized = rens_gantt_kolonner(stripped)
    if _utf8_len(normalized) > MAX_KILDE_BYTES:
        raise MermaidUgyldig(
            f"normaliseret mermaid-kilde er over {MAX_KILDE_BYTES} bytes")
    return normalized


_FORBUDTE_TAGS = {
    "script", "iframe", "object", "embed", "form", "input", "button",
    "link", "meta", "base", "animate", "animatetransform", "set",
    "audio", "video", "source", "track",
}
_FOREIGN_OK = {
    "div", "span", "p", "br", "b", "i", "strong", "em", "small", "sub",
    "sup", "ul", "ol", "li", "table", "thead", "tbody", "tr", "td", "th",
}
_URL_RE = re.compile(r"url\(\s*['\"]?\s*([^)'\"]+)", re.IGNORECASE)


class _SvgValidator(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[str] = []
        self.roots = 0
        self.in_style = False

    def _check(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _FORBUDTE_TAGS:
            raise MermaidUgyldig("SVG indeholder aktivt markup")
        if "foreignobject" in self.stack and tag not in _FOREIGN_OK:
            raise MermaidUgyldig("SVG foreignObject indeholder ikke-tilladt markup")
        for name, value in attrs:
            lname = name.lower()
            val = (value or "").strip()
            low = val.lower()
            if lname.startswith("on") or lname in {"action", "formaction"}:
                raise MermaidUgyldig("SVG indeholder en event-handler")
            if lname in {"href", "xlink:href", "src"}:
                if low.startswith(("javascript:", "vbscript:", "data:text/html")):
                    raise MermaidUgyldig("SVG indeholder en aktiv URL")
                if val and not val.startswith(("#", "data:image/")):
                    raise MermaidUgyldig("SVG indeholder en ekstern ressource")
            if lname == "style" or tag == "style":
                if "@import" in low or "expression(" in low or "javascript:" in low:
                    raise MermaidUgyldig("SVG indeholder aktiv CSS")
                for url in _URL_RE.findall(val):
                    if not url.strip().lower().startswith(("data:image/", "#")):
                        raise MermaidUgyldig("SVG CSS indeholder en ekstern ressource")

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if not self.stack:
            self.roots += 1
            if tag != "svg":
                raise MermaidUgyldig("resultatet er ikke en SVG")
        self._check(tag, attrs)
        if tag == "style":
            self.in_style = True
        self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        tag = tag.lower()
        if not self.stack:
            self.roots += 1
            if tag != "svg":
                raise MermaidUgyldig("resultatet er ikke en SVG")
        self._check(tag, attrs)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "style":
            self.in_style = False
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        elif tag in self.stack:
            while self.stack and self.stack[-1] != tag:
                self.stack.pop()
            if self.stack:
                self.stack.pop()

    def handle_data(self, data):
        if self.in_style:
            low = data.lower()
            if "@import" in low or "expression(" in low or "javascript:" in low:
                raise MermaidUgyldig("SVG indeholder aktiv CSS")
            for url in _URL_RE.findall(data):
                if not url.strip().lower().startswith(("data:image/", "#")):
                    raise MermaidUgyldig("SVG CSS indeholder en ekstern ressource")


def _maal(svg: str) -> tuple[float, float]:
    m = re.search(
        r'viewBox\s*=\s*["\']\s*([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+'
        r'([-+0-9.eE]+)\s+([-+0-9.eE]+)\s*["\']', svg)
    if m:
        vals = [float(x) for x in m.groups()]
        if all(math.isfinite(v) for v in vals) and vals[2] > 0 and vals[3] > 0:
            return vals[2], vals[3]
        raise MermaidUgyldig("SVG har ugyldig viewBox-geometri")
    b = re.search(r'\bwidth\s*=\s*["\']([0-9]+(?:\.[0-9]+)?)(?:px)?["\']', svg)
    h = re.search(r'\bheight\s*=\s*["\']([0-9]+(?:\.[0-9]+)?)(?:px)?["\']', svg)
    if b and h:
        width, height = float(b.group(1)), float(h.group(1))
        if math.isfinite(width) and math.isfinite(height) and width > 0 and height > 0:
            return width, height
    raise MermaidUgyldig("SVG mangler gyldig geometri")


def valider_svg(svg: Any) -> str:
    if not isinstance(svg, str):
        raise MermaidUgyldig("renderer svarede uden SVG-tekst")
    if _utf8_len(svg) > MAX_SVG_BYTES:
        raise MermaidUgyldig("SVG er over størrelsesgrænsen")
    stripped = svg.strip()
    if not stripped.lower().startswith("<svg"):
        raise MermaidUgyldig("renderer svarede uden SVG-indhold")
    parser = _SvgValidator()
    try:
        parser.feed(stripped)
        parser.close()
    except MermaidFejl:
        raise
    except Exception as exc:
        raise MermaidUgyldig("SVG kunne ikke valideres") from exc
    if parser.roots != 1:
        raise MermaidUgyldig("SVG har ikke præcis én rod")
    width, height = _maal(stripped)
    if width > 100_000 or height > 100_000:
        raise MermaidUgyldig("SVG-geometri er uden for grænsen")
    return stripped


def valider_png(png: Any) -> tuple[bytes, int, int]:
    if not isinstance(png, (bytes, bytearray)):
        raise MermaidUgyldig("renderer svarede uden PNG")
    data = bytes(png)
    if not data or len(data) > MAX_PNG_BYTES:
        raise MermaidUgyldig("PNG er tom eller over størrelsesgrænsen")
    if len(data) < 8 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise MermaidUgyldig("renderer svarede ikke med en PNG")
    pos = 8
    width = height = 0
    seen_ihdr = seen_iend = False
    while pos < len(data):
        if pos + 12 > len(data):
            raise MermaidUgyldig("PNG er trunkeret")
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        end = pos + 12 + length
        if length > MAX_PNG_BYTES or end > len(data):
            raise MermaidUgyldig("PNG-chunk er uden for grænsen")
        payload = data[pos + 8:pos + 8 + length]
        crc = struct.unpack(">I", data[pos + 8 + length:end])[0]
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != crc:
            raise MermaidUgyldig("PNG har ugyldig CRC")
        if not seen_ihdr:
            if kind != b"IHDR" or length != 13:
                raise MermaidUgyldig("PNG mangler gyldig IHDR")
            width, height = struct.unpack(">II", payload[:8])
            if not (1 <= width <= MAX_BREDDE and 1 <= height <= MAX_HOEJDE
                    and width * height <= MAX_PIXELS):
                raise MermaidUgyldig("PNG-dimensioner er uden for grænsen")
            seen_ihdr = True
        if kind == b"IEND":
            if length != 0 or end != len(data):
                raise MermaidUgyldig("PNG har ugyldig afslutning")
            seen_iend = True
        pos = end
    if not seen_ihdr or not seen_iend:
        raise MermaidUgyldig("PNG er ufuldstændig")
    return data, width, height


def _strict_json_object(text: str) -> dict[str, Any]:
    def pairs(items):
        obj: dict[str, Any] = {}
        for key, value in items:
            if key in obj:
                raise ValueError("duplicate field")
            obj[key] = value
        return obj

    data = json.loads(text, object_pairs_hook=pairs)
    if not isinstance(data, dict):
        raise ValueError("not an object")
    return data


def _parse_result_dom(dom: bytes) -> str:
    if len(dom) > MAX_STDOUT_BYTES:
        raise MermaidUgyldig("renderer-output er over grænsen")
    try:
        text = dom.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MermaidUgyldig("renderer-output er ikke UTF-8") from exc
    start = text.find("<title>")
    end = text.find("</title>", start)
    if start < 0 or end < 0 or text.find("<title>", start + 1) >= 0:
        raise MermaidUgyldig("renderer-resultat mangler entydig transport")
    raw_title = text[start + len("<title>"):end]
    if len(raw_title.encode("utf-8")) > MAX_SVG_BYTES + 4096:
        raise MermaidUgyldig("renderer-resultat er over grænsen")
    # Præcis ét HTML-lag. Literal &lt; i SVG-teksten skal forblive &lt;.
    decoded = html.unescape(raw_title)
    try:
        data = _strict_json_object(decoded)
    except Exception as exc:
        raise MermaidUgyldig("renderer-resultat er ikke gyldig JSON") from exc
    if set(data) not in ({"ok", "svg"}, {"ok", "fejl"}):
        raise MermaidUgyldig("renderer-resultat har ugyldigt skema")
    if type(data.get("ok")) is not bool:
        raise MermaidUgyldig("renderer-resultat har ugyldig ok-type")
    if data["ok"] is False:
        if not isinstance(data.get("fejl"), str):
            raise MermaidUgyldig("renderer-fejl har ugyldig type")
        raise MermaidUgyldig("mermaid afviste diagrammet")
    return valider_svg(data.get("svg"))


def _emit(kind: str, payload: dict[str, Any]) -> None:
    """Metadata-only lifecycle; aldrig kilde/SVG/token/sti/stderr."""
    try:
        from core.eventbus.bus import event_bus

        seq = event_bus.publish(kind, payload)
        if seq is None:
            log.warning("mermaid event droppet af fuld kø: %s", kind)
    except Exception:
        log.debug("mermaid event kunne ikke publiceres: %s", kind, exc_info=True)


def _lock_dir() -> Path:
    override = os.environ.get("JARVIS_MERMAID_LOCK_DIR")
    path = Path(override) if override else Path(
        tempfile.gettempdir()) / f"jarvis-mermaid-admission-{os.getuid()}"
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = path.stat()
        if st.st_uid != os.getuid() or (st.st_mode & 0o077):
            raise MermaidUtilgaengelig("rendererens admission-lås er usikker")
    except MermaidFejl:
        raise
    except OSError as exc:
        raise MermaidUtilgaengelig("rendererens admission-lås er ikke tilgængelig") from exc
    return path


class _Permit:
    def __init__(self, fds: list[int]):
        self._fds = fds

    def release(self) -> None:
        for fd in reversed(self._fds):
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:  # lock-filen kan allerede være væk ved cleanup
                pass
            os.close(fd)
        self._fds = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()


def _try_lock(path: Path) -> int | None:
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except BlockingIOError:
        os.close(fd)
        return None
    except OSError as exc:
        os.close(fd)
        raise MermaidUtilgaengelig("rendererens admission-lås fejlede") from exc


def _acquire_permit(principal: str) -> _Permit:
    """Host-global fail-fast admission: 2 jobs, 1 pr. principal, kø=0."""
    directory = _lock_dir()
    principal_key = hashlib.sha256(principal.encode("utf-8")).hexdigest()
    principal_fd = _try_lock(directory / f"principal-{principal_key}.lock")
    if principal_fd is None:
        raise MermaidOptaget("renderer er optaget", retry_after=2)
    for slot in range(MAX_GLOBALE_JOBS):
        fd = _try_lock(directory / f"slot-{slot}.lock")
        if fd is not None:
            return _Permit([principal_fd, fd])
    os.close(principal_fd)
    raise MermaidOptaget("renderer er optaget", retry_after=2)


_rate_lock = threading.Lock()
_rate_windows: dict[tuple[str, str], deque[float]] = {}


def _rate_check(principal: str, kind: str, limit: int) -> None:
    now = time.monotonic()
    key = (principal, kind)
    with _rate_lock:
        window = _rate_windows.setdefault(key, deque())
        while window and window[0] <= now - 60.0:
            window.popleft()
        if len(window) >= limit:
            retry = max(1, int(60.0 - (now - window[0])) + 1)
            raise MermaidOptaget("renderer-budget er brugt", retry_after=retry)
        window.append(now)
        # Hold bookkeeping bundet selv ved mange principals.
        if len(_rate_windows) > 4096:
            stale = [k for k, v in _rate_windows.items() if not v or v[-1] <= now - 60]
            for k in stale[:1024]:
                _rate_windows.pop(k, None)


def _reset_rate_for_tests() -> None:
    with _rate_lock:
        _rate_windows.clear()


@dataclass
class _StageResult:
    returncode: int
    stdout: bytes
    stderr: bytes


def _dir_size(path: Path) -> int:
    total = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:  # lock-filen kan allerede være væk ved cleanup
                pass
            if total > WORKER_TMPFS_BYTES:
                return total
    return total


def _kill_job(proc: subprocess.Popen, unit: str) -> None:
    """TERM hele jobbet, kort grace, derefter KILL; reap altid direkte barn."""
    systemctl = shutil.which("systemctl")
    if systemctl:
        try:
            subprocess.run(
                [systemctl, "--user", "kill", "--kill-who=all",
                 "--signal=SIGTERM", unit],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, env=_minimal_env(), timeout=2,
                close_fds=True,
            )
        except Exception:  # systemctl-kill er best-effort; process-group-kill nedenfor er autoritativ
            pass
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):  # processen kan allerede være død
        pass
    try:
        proc.wait(timeout=CLEANUP_GRACE_S)
        return
    except subprocess.TimeoutExpired:  # reap forsøges igen efter SIGKILL
        pass
    if systemctl:
        try:
            subprocess.run(
                [systemctl, "--user", "kill", "--kill-who=all",
                 "--signal=SIGKILL", unit],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, env=_minimal_env(), timeout=2,
                close_fds=True,
            )
        except Exception:  # systemctl-kill er best-effort; process-group-kill nedenfor er autoritativ
            pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):  # processen kan allerede være død
        pass
    try:
        proc.wait(timeout=CLEANUP_GRACE_S)
    except subprocess.TimeoutExpired:
        # Permit frigives først efter denne funktion; et ureapet barn er en
        # boundary-incident, ikke en succesfuld cleanup.
        raise MermaidUtilgaengelig("renderer-job kunne ikke ryddes op")


def _run_bounded(
    argv: list[str],
    *,
    unit: str,
    deadline: float,
    cancel_event: threading.Event | None,
    job_dir: Path,
    stdout_cap: int = MAX_STDOUT_BYTES,
    stderr_cap: int = MAX_STDERR_BYTES,
) -> _StageResult:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise MermaidTimeout("renderer-deadline er overskredet")
    if cancel_event is not None and cancel_event.is_set():
        raise MermaidAnnulleret("renderer-job blev annulleret")
    try:
        proc = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_minimal_env(),
            start_new_session=True,
            close_fds=True,
        )
    except OSError as exc:
        raise MermaidUtilgaengelig("renderer-processen kunne ikke startes") from exc
    assert proc.stdout is not None and proc.stderr is not None
    os.set_blocking(proc.stdout.fileno(), False)
    os.set_blocking(proc.stderr.fileno(), False)
    stdout = bytearray()
    stderr = bytearray()
    streams = {proc.stdout.fileno(): (proc.stdout, stdout, stdout_cap),
               proc.stderr.fileno(): (proc.stderr, stderr, stderr_cap)}
    failure: MermaidFejl | None = None
    try:
        while streams or proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                failure = MermaidAnnulleret("renderer-job blev annulleret")
                break
            if time.monotonic() >= deadline:
                failure = MermaidTimeout("renderer-deadline er overskredet")
                break
            if _dir_size(job_dir) > WORKER_TMPFS_BYTES:
                failure = MermaidUgyldig("renderer-output er over grænsen")
                break
            progressed = False
            for fd, (stream, buffer, cap) in list(streams.items()):
                try:
                    chunk = os.read(fd, 65536)
                except BlockingIOError:  # pipe er tom lige nu; deadline/cancel polles videre
                    continue
                except OSError:
                    chunk = b""
                progressed = True
                if not chunk:
                    streams.pop(fd, None)
                    continue
                if len(chunk) > cap - len(buffer):
                    failure = MermaidUgyldig("renderer-output er over grænsen")
                    break
                buffer.extend(chunk)
            if failure is not None:
                break
            if not progressed:
                time.sleep(0.01)
        if failure is not None:
            _kill_job(proc, unit)
            raise failure
        return _StageResult(proc.returncode or 0, bytes(stdout), bytes(stderr))
    finally:
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except Exception:  # selector-close må ikke skjule jobresultatet
                pass
        if proc.poll() is None and failure is None:
            _kill_job(proc, unit)


def _browser_argv(
    *,
    chrome: Path,
    mermaid: Path,
    job_dir: Path,
    unit: str,
    deadline: float,
    stage_args: list[str],
) -> list[str]:
    remaining = max(1, int(math.ceil(deadline - time.monotonic())))
    chrome_inside = f"/opt/mermaid/chromium/{chrome.name}"
    argv = _prlimit_argv(remaining + int(CLEANUP_GRACE_S)) + _scope_argv(unit)
    argv += _bwrap_base_argv()
    argv += [
        "--ro-bind", str(chrome.parent), "/opt/mermaid/chromium",
        "--ro-bind", str(mermaid), "/opt/mermaid/mermaid.min.js",
        "--bind", str(job_dir), "/job",
        "--chdir", "/job", "--", chrome_inside,
        # Chromium kan ikke etablere sin egen sandkasse inde i bwrap: nested
        # userns er blokeret (uid_map: Operation not permitted, målt 28/12-2026).
        # Sandkassen er derfor bwrap alene — uden netværk, read-only assets,
        # clearenv og tmpfs — og Chromiums indre sandkasse er slået fra.
        "--no-sandbox",
        "--headless", "--disable-gpu", "--disable-dev-shm-usage",
        "--no-first-run", "--no-default-browser-check",
        "--disable-extensions", "--disable-background-networking",
        "--disable-sync", "--disable-translate", "--mute-audio",
        "--metrics-recording-only",
        "--user-data-dir=/tmp/profile",
        "--disk-cache-dir=/tmp/cache",
    ]
    argv += stage_args
    return argv


def _run_stage(
    *,
    html_text: str,
    stage_args: list[str],
    deadline: float,
    cancel_event: threading.Event | None,
    output_name: str | None = None,
    _skip_probe: bool = False,
) -> tuple[_StageResult, bytes | None]:
    chrome, mermaid = find_chrome(), find_mermaid()
    if chrome is None or mermaid is None:
        raise MermaidUtilgaengelig("renderer-assets er ikke tilgængelige")
    ok, _grund = (True, "probe") if _skip_probe else _sandbox_probe()
    if not ok:
        raise MermaidUtilgaengelig("rendererens sandbox/cgroup-grænse er ikke tilgængelig")
    with tempfile.TemporaryDirectory(prefix="jarvis-mermaid-job-") as tmp:
        job_dir = Path(tmp)
        os.chmod(job_dir, 0o700)
        (job_dir / "diagram.html").write_text(html_text, encoding="utf-8")
        unit = f"jarvis-mermaid-{uuid.uuid4().hex}.scope"
        argv = _browser_argv(
            chrome=chrome, mermaid=mermaid, job_dir=job_dir, unit=unit,
            deadline=deadline, stage_args=stage_args,
        )
        result = _run_bounded(
            argv, unit=unit, deadline=deadline,
            cancel_event=cancel_event, job_dir=job_dir,
        )
        if result.returncode != 0:
            raise MermaidUtilgaengelig("renderer-processen fejlede")
        output = None
        if output_name:
            out_path = job_dir / output_name
            if not out_path.is_file() or out_path.is_symlink():
                raise MermaidUtilgaengelig("renderer skrev intet output")
            if out_path.stat().st_size > MAX_PNG_BYTES:
                raise MermaidUgyldig("PNG er over størrelsesgrænsen")
            output = out_path.read_bytes()
        return result, output


def _render_svg_locked(
    normalized: str,
    *,
    deadline: float,
    cancel_event: threading.Event | None,
    _skip_probe: bool = False,
) -> str:
    result, _ = _run_stage(
        html_text=_side(normalized),
        stage_args=["--virtual-time-budget=8000", "--dump-dom",
                    "file:///job/diagram.html"],
        deadline=deadline, cancel_event=cancel_event,
        _skip_probe=_skip_probe,
    )
    return _parse_result_dom(result.stdout)


def _rasterise_locked(
    svg: str,
    *,
    bredde: int,
    maks_hoejde: int,
    deadline: float,
    cancel_event: threading.Event | None,
    _skip_probe: bool = False,
) -> tuple[bytes, int, int]:
    valid_svg = valider_svg(svg)
    if not (1 <= int(bredde) <= MAX_BREDDE and 1 <= int(maks_hoejde) <= MAX_HOEJDE):
        raise MermaidUgyldig("PNG-mål er uden for grænsen")
    vb_b, vb_h = _maal(valid_svg)
    width = int(bredde)
    height = max(1, round(width * vb_h / vb_b))
    if height > maks_hoejde:
        height = int(maks_hoejde)
        width = max(1, round(height * vb_b / vb_h))
    if width * height > MAX_PIXELS:
        raise MermaidUgyldig("PNG-areal er uden for grænsen")
    _result, output = _run_stage(
        html_text=_svg_side(valid_svg),
        stage_args=[
            "--hide-scrollbars", "--virtual-time-budget=4000",
            f"--window-size={width},{height}",
            "--screenshot=/job/diagram.png", "file:///job/diagram.html",
        ],
        deadline=deadline, cancel_event=cancel_event,
        output_name="diagram.png", _skip_probe=_skip_probe,
    )
    return valider_png(output)


@dataclass
class _CacheEntry:
    expires: float
    size: int
    result: tuple[bytes, int, int] | None = None
    error: MermaidFejl | None = None


@dataclass
class _Flight:
    done: threading.Event = field(default_factory=threading.Event)
    cancel: threading.Event = field(default_factory=threading.Event)
    subscribers: int = 0
    result: tuple[bytes, int, int] | None = None
    error: BaseException | None = None


_cache: OrderedDict[str, _CacheEntry] = OrderedDict()
_cache_bytes = 0
_cache_lock = threading.Lock()
_flights: dict[str, _Flight] = {}
_flights_lock = threading.Lock()


def _cache_key(principal: str, generation: Any, normalized: str,
               bredde: int, maks_hoejde: int) -> str:
    material = "\0".join([
        POLICY_VERSION, principal, str(generation or ""), str(bredde), str(maks_hoejde),
        hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
    ])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _cache_get(key: str) -> _CacheEntry | None:
    global _cache_bytes
    now = time.monotonic()
    with _cache_lock:
        entry = _cache.get(key)
        if entry is None:
            return None
        if entry.expires <= now:
            _cache_bytes -= entry.size
            del _cache[key]
            return None
        _cache.move_to_end(key)
        return entry


def _cache_put(key: str, entry: _CacheEntry) -> None:
    global _cache_bytes
    if entry.size > CACHE_MAX_BYTES:
        return
    with _cache_lock:
        old = _cache.pop(key, None)
        if old:
            _cache_bytes -= old.size
        _cache[key] = entry
        _cache_bytes += entry.size
        while len(_cache) > CACHE_MAX_ENTRIES or _cache_bytes > CACHE_MAX_BYTES:
            _old_key, old_entry = _cache.popitem(last=False)
            _cache_bytes -= old_entry.size


def _clear_cache_for_tests() -> None:
    global _cache_bytes
    with _cache_lock:
        _cache.clear()
        _cache_bytes = 0
    with _flights_lock:
        _flights.clear()
    _reset_rate_for_tests()


def _detach_flight(key: str, flight: _Flight) -> None:
    with _flights_lock:
        flight.subscribers = max(0, flight.subscribers - 1)
        if flight.subscribers == 0 and not flight.done.is_set():
            flight.cancel.set()


def render_png(
    kilde: Any,
    *,
    principal: str,
    caller: str,
    generation: Any = None,
    bredde: int = MAX_BREDDE,
    maks_hoejde: int = MAX_HOEJDE,
    cancel_event: threading.Event | None = None,
) -> tuple[bytes, int, int]:
    """Én facade for API og tool: auth-principal ind, PNG ud.

    Cache/singleflight er principal/generation-scopede. Admission er
    host-global og fail-fast. Fejl deles med eksisterende waiters; kun
    deterministiske syntaxfejl negative-caches kort.
    """
    principal = (principal or "").strip()
    if not principal:
        raise MermaidUtilgaengelig("renderer-principal mangler")
    _rate_check(principal, "request", PRINCIPAL_REQUESTS_PER_MINUTE)
    normalized = valider_kilde(kilde)
    key = _cache_key(principal, generation, normalized, bredde, maks_hoejde)
    cached = _cache_get(key)
    if cached is not None:
        if cached.error is not None:
            raise cached.error
        assert cached.result is not None
        return cached.result

    with _flights_lock:
        flight = _flights.get(key)
        owner = flight is None
        if flight is None:
            flight = _Flight()
            _flights[key] = flight
        if flight.subscribers >= MAX_SUBSCRIBERS:
            raise MermaidOptaget("for mange ventende på samme diagram", retry_after=2)
        flight.subscribers += 1

    job_id = uuid.uuid4().hex
    started = time.monotonic()
    detached = False
    detach_lock = threading.Lock()
    faerdig = threading.Event()

    def detach_once() -> None:
        nonlocal detached
        with detach_lock:
            if detached:
                return
            detached = True
        _detach_flight(key, flight)

    watcher: threading.Thread | None = None
    if cancel_event is not None:
        def watch_cancel() -> None:
            # Afslut ved BÅDE afmelding og jobafslutning; ellers hænger
            # tråden efter succes, til cancel_event tilfældigvis sættes.
            while not faerdig.wait(timeout=0.05):
                if cancel_event.is_set():
                    detach_once()
                    return

        watcher = threading.Thread(
            target=watch_cancel, daemon=True, name="mermaid-cancel-watch")
        watcher.start()

    try:
        if not owner:
            while not flight.done.wait(timeout=0.05):
                if cancel_event is not None and cancel_event.is_set():
                    raise MermaidAnnulleret("renderer-job blev annulleret")
                if time.monotonic() - started > JOB_DEADLINE_S + CLEANUP_GRACE_S:
                    raise MermaidTimeout("renderer-deadline er overskredet")
            if flight.error is not None:
                raise flight.error
            assert flight.result is not None
            return flight.result

        _emit("mermaid.requested", {
            "job_id": job_id, "caller": caller, "policy_version": POLICY_VERSION,
            "source_bytes": len(normalized.encode("utf-8")),
            "subscribers": flight.subscribers,
        })
        try:
            _rate_check(principal, "miss", PRINCIPAL_MISSES_PER_MINUTE)
            with _acquire_permit(principal):
                deadline = time.monotonic() + JOB_DEADLINE_S
                _emit("mermaid.admitted", {
                    "job_id": job_id, "caller": caller,
                    "global_limit": MAX_GLOBALE_JOBS, "queue": 0,
                    "deadline_s": JOB_DEADLINE_S,
                })
                svg = _render_svg_locked(
                    normalized, deadline=deadline, cancel_event=flight.cancel)
                result = _rasterise_locked(
                    svg, bredde=bredde, maks_hoejde=maks_hoejde,
                    deadline=deadline, cancel_event=flight.cancel)
            flight.result = result
            _cache_put(key, _CacheEntry(
                expires=time.monotonic() + CACHE_TTL_S,
                size=len(result[0]), result=result))
            _emit("mermaid.succeeded", {
                "job_id": job_id, "caller": caller,
                "duration_ms": int((time.monotonic() - started) * 1000),
                "png_bytes": len(result[0]), "width": result[1],
                "height": result[2], "subscribers": flight.subscribers,
            })
            return result
        except BaseException as exc:
            flight.error = exc
            if isinstance(exc, MermaidFejl):
                if exc.deterministic:
                    _cache_put(key, _CacheEntry(
                        expires=time.monotonic() + NEGATIVE_CACHE_TTL_S,
                        size=256, error=exc))
                kind = {
                    "renderer_busy": "mermaid.admission_denied",
                    "renderer_timeout": "mermaid.timed_out",
                    "renderer_cancelled": "mermaid.cancelled",
                }.get(exc.code, "mermaid.failed")
                _emit(kind, {
                    "job_id": job_id, "caller": caller, "error_code": exc.code,
                    "duration_ms": int((time.monotonic() - started) * 1000),
                    "subscribers": flight.subscribers,
                })
            raise
        finally:
            flight.done.set()
            with _flights_lock:
                if _flights.get(key) is flight:
                    del _flights[key]
            _emit("mermaid.cleaned", {
                "job_id": job_id, "caller": caller,
                "duration_ms": int((time.monotonic() - started) * 1000),
            })
    finally:
        faerdig.set()
        detach_once()
        if watcher is not None:
            watcher.join(timeout=1)


def render(kilde: str, *, timeout: int = TEGN_GRAENSE_S) -> str:
    """Kompatibilitetsvej; samme sandbox/admission/deadline som facaden."""
    normalized = valider_kilde(kilde)
    deadline = time.monotonic() + min(float(timeout), JOB_DEADLINE_S)
    with _acquire_permit("lowlevel:render"):
        return _render_svg_locked(normalized, deadline=deadline, cancel_event=None)


def rasteriser(
    svg: str,
    *,
    bredde: int,
    maks_hoejde: int,
    timeout: int = TEGN_GRAENSE_S,
) -> bytes:
    """Kompatibilitetsvej; samme sandbox/admission/deadline som facaden."""
    deadline = time.monotonic() + min(float(timeout), JOB_DEADLINE_S)
    with _acquire_permit("lowlevel:rasteriser"):
        png, _width, _height = _rasterise_locked(
            svg, bredde=bredde, maks_hoejde=maks_hoejde,
            deadline=deadline, cancel_event=None)
        return png
