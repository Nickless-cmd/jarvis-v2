"""Select the shared Desk web build and serve its static files with safe caching."""
from __future__ import annotations

import re
from pathlib import Path

from fastapi.staticfiles import StaticFiles
from starlette.responses import Response


def ui_build_dir(repo_root: Path) -> Path | None:
    preferred = repo_root / "apps" / "jarvis-desk" / "dist-web"
    if preferred.is_dir():
        return preferred
    fallback = repo_root / "apps" / "ui" / "dist"
    return fallback if fallback.is_dir() else None


_HASHED_ASSET = re.compile(r"assets/.+-[A-Za-z0-9_-]{8,}\.[A-Za-z0-9]+\Z")

_CSP_FRAME_SRC = "frame-src blob: https://www.youtube-nocookie.com"
_CSP_META = f'<meta http-equiv="Content-Security-Policy" content="{_CSP_FRAME_SRC}">'


def _med_csp_meta(html: str) -> str:
    """Web-widgetporten (widgetBridgeGate) kan ikke laese HTTP-headere — den
    leder efter en meta i DOM'et. Samme politik som headeren, synlig for JS."""
    if 'http-equiv="content-security-policy"' in html.lower():
        return html
    idx = html.lower().find("<head>")
    if idx < 0:
        return html
    skaering = idx + len("<head>")
    return html[:skaering] + "\n    " + _CSP_META + html[skaering:]


class DeskUiFiles(StaticFiles):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Separate build: the standalone client does not bundle Desk/Electron.
        self.nexus = StaticFiles(
            directory=Path(self.directory).parent.parent / "nexus" / "dist",
            html=True, check_dir=False,
        )

    async def get_response(self, path, scope):
        if path in ("nexus-client", "nexus-client/"):
            response = await self.nexus.get_response("index.html", scope)
        elif path.startswith("nexus-client/"):
            path = path.removeprefix("nexus-client/")
            response = await self.nexus.get_response(path, scope)
        else:
            response = await super().get_response(path, scope)
        response.headers["cache-control"] = (
            "public, max-age=31536000, immutable"
            if _HASHED_ASSET.fullmatch(path) else "no-cache"
        )
        media_type = str(getattr(response, "media_type", "") or "").lower()
        # Rod-stien "/" normaliseres til "." af StaticFiles, og et 304-svar har
        # ingen media_type. Begge skal bære CSP'en: ellers beholder browseren
        # den politik der stod i sit cachede 200-svar — målt 19/12-2026, hvor
        # et 304 uden header holdt youtube-iframen blokeret efter CSP-fixet.
        if media_type.startswith("text/html") or path.endswith(".html") or path in ("", ".", "nexus-client", "nexus-client/"):
            # Bloker baade ekstern og same-origin iframe-selvnavigation paa
            # web/PWA-vaerten (bevarer srcdoc og FilPreview's blob:-iframes).
            response.headers.setdefault("Content-Security-Policy", "frame-src blob: https://www.youtube-nocookie.com")
            kilde = getattr(response, "path", None)
            if kilde and str(kilde).endswith(".html") and getattr(response, "status_code", 200) == 200:
                try:
                    html = Path(str(kilde)).read_text(encoding="utf-8")
                except OSError:  # filen kan ikke læses (fx forsvundet mellem stat og læsning): behold det oprindelige svar
                    return response
                nyt = _med_csp_meta(html)
                if nyt != html:
                    response = Response(content=nyt, media_type="text/html")
                    response.headers.setdefault("Content-Security-Policy", "frame-src blob: https://www.youtube-nocookie.com")
                    response.headers["cache-control"] = "no-cache"
        return response
