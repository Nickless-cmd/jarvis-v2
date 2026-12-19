"""Select the shared Desk web build and serve its static files with safe caching."""
from __future__ import annotations

import re
from pathlib import Path

from fastapi.staticfiles import StaticFiles


def ui_build_dir(repo_root: Path) -> Path | None:
    preferred = repo_root / "apps" / "jarvis-desk" / "dist-web"
    if preferred.is_dir():
        return preferred
    fallback = repo_root / "apps" / "ui" / "dist"
    return fallback if fallback.is_dir() else None


_HASHED_ASSET = re.compile(r"assets/.+-[A-Za-z0-9_-]{8,}\.[A-Za-z0-9]+\Z")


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
        return response
