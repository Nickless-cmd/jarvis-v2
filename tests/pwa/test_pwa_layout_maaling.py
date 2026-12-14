"""Attesterbar PWA-layoutdom, autoriseret af Nexus' test-registry.

Den direkte live-kørsel aktiveres af ``maal-pwa-layout.mjs``. De fire normale
tests er netværksfri, så hele filen også kan køres som et revisionsbundet
``test.run``-job i Nexus' isolerede testdomæne.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import pytest
from playwright.sync_api import Browser, Error as PlaywrightError, Page, sync_playwright


REPO = Path(__file__).resolve().parents[2]
FIXTURE_DIR = REPO / "tests" / "fixtures" / "pwa_layout"
FIXTURE = FIXTURE_DIR / "svar-fixture.html"
DEFAULT_MIN_FILL = 0.80


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *_args: object) -> None:
        pass


@contextmanager
def _fixture_server():
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(_QuietHandler, directory=str(FIXTURE_DIR))
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/{FIXTURE.name}"
    finally:
        server.shutdown()
        thread.join(timeout=3)
        server.server_close()


def _read_token(path: str) -> str:
    if not path:
        return ""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    token = str(payload.get("token") or "").strip()
    if not token:
        raise ValueError(f"token mangler i {path}")
    return token


def _wait_for_finished_answer(page: Page, timeout_ms: int) -> dict[str, object]:
    """Require both the runtime flag and animated word spans to be inactive."""
    page.wait_for_function(
        """() => {
          const answer = [...document.querySelectorAll('.msg-jarvis')].at(-1)
          const activeWords = answer?.querySelectorAll('.streaming-word-tail').length ?? 0
          const streamingFlag = document.querySelectorAll('.composer-stop, [data-streaming="true"]').length
          return Boolean(answer) && activeWords === 0 && streamingFlag === 0
        }""",
        timeout=timeout_ms,
        polling=200,
    )
    # A quiet interval prevents measuring between the flag disappearing and
    # the final React layout commit.
    first = page.locator(".msg-jarvis").last.inner_text()
    page.wait_for_timeout(500)
    second = page.locator(".msg-jarvis").last.inner_text()
    if first != second:
        return _wait_for_finished_answer(page, timeout_ms)
    return {"streaming_flag": False, "active_word_spans": 0, "stable_ms": 500}


def _measure_paragraphs(page: Page, forced_width: int | None = None) -> list[dict[str, object]]:
    if forced_width:
        page.locator(".msg-jarvis").last.locator(".jarvis-body").evaluate(
            "(node, width) => { node.style.width = `${width}px`; node.style.maxWidth = `${width}px` }",
            forced_width,
        )
    return page.locator(".msg-jarvis").last.evaluate(
        """(answer) => {
          const body = answer.querySelector('.jarvis-body') || answer
          const rounded = value => Math.round(value)
          return [...body.querySelectorAll('p')].map((paragraph, index) => {
            const rects = []
            const walker = document.createTreeWalker(paragraph, NodeFilter.SHOW_TEXT)
            let node
            while ((node = walker.nextNode())) {
              if (!node.textContent.trim()) continue
              const range = document.createRange()
              range.selectNodeContents(node)
              for (const rect of range.getClientRects()) {
                if (rect.width > 0 && rect.height > 0) {
                  rects.push({ top: rounded(rect.top), left: rect.left, right: rect.right })
                }
              }
            }
            const lines = new Map()
            for (const rect of rects) {
              const line = lines.get(rect.top) || { left: rect.left, right: rect.right }
              line.left = Math.min(line.left, rect.left)
              line.right = Math.max(line.right, rect.right)
              lines.set(rect.top, line)
            }
            const containerWidth = paragraph.getBoundingClientRect().width
            const widths = [...lines.values()].map(line => line.right - line.left)
            const widest = widths.length ? Math.max(...widths) : 0
            const text = paragraph.textContent || ''
            return {
              index,
              text: text.slice(0, 100),
              word_count: (text.trim().match(/\\S+/gu) || []).length,
              span_count: paragraph.querySelectorAll(
                'jarvis-stream-word, span.streaming-word-tail, span.streaming-word-settled'
              ).length,
              line_tops_y: [...lines.keys()].sort((a, b) => a - b),
              line_count: lines.size,
              line_widths_px: widths.map(rounded),
              container_width_px: rounded(containerWidth),
              widest_line_px: rounded(widest),
              fill_ratio: containerWidth ? Number((widest / containerWidth).toFixed(4)) : 0,
            }
          })
        }"""
    )


def _asset_revisions(page: Page, dist_dir: Path) -> list[dict[str, object]]:
    urls: list[dict[str, str]] = page.evaluate(
        """() => [
          ...[...document.scripts].filter(x => x.src).map(x => ({kind: 'script', url: x.src})),
          ...[...document.querySelectorAll('link[rel~="stylesheet"]')]
            .filter(x => x.href).map(x => ({kind: 'stylesheet', url: x.href})),
        ]"""
    )
    assets: list[dict[str, object]] = []
    for item in urls:
        response = page.context.request.get(item["url"])
        body = response.body() if response.ok else b""
        relative = urlparse(item["url"]).path.lstrip("/")
        candidate = dist_dir / relative
        local_md5 = hashlib.md5(candidate.read_bytes()).hexdigest() if candidate.is_file() else None
        loaded_md5 = hashlib.md5(body).hexdigest() if response.ok else None
        assets.append(
            {
                **item,
                "loaded_md5": loaded_md5,
                "dist_web_path": str(candidate),
                "dist_web_md5": local_md5,
                "matches_dist_web": bool(loaded_md5 and local_md5 and loaded_md5 == local_md5),
            }
        )
    return assets


def _verdict(paragraphs: list[dict[str, object]], minimum: float) -> dict[str, object]:
    eligible = [p for p in paragraphs if int(p["word_count"]) > 8]
    failures = [p for p in eligible if float(p["fill_ratio"]) < minimum]
    return {
        "status": "pass" if eligible and not failures else "fail",
        "minimum_fill_ratio": minimum,
        "eligible_paragraphs": len(eligible),
        "failed_paragraph_indexes": [p["index"] for p in failures],
    }


def _run_measurement(
    browser: Browser,
    *,
    url: str,
    dist_dir: Path,
    minimum: float = DEFAULT_MIN_FILL,
    session: str = "",
    token: str = "",
    timeout_ms: int = 60_000,
    forced_width: int | None = None,
) -> dict[str, object]:
    context = browser.new_context(
        viewport={"width": 393, "height": 851},
        device_scale_factor=2,
        is_mobile=True,
        has_touch=True,
    )
    try:
        origin = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        if token:
            context.add_init_script(
                """([origin, token]) => {
                  localStorage.setItem('jarvis:web-auth', JSON.stringify({origin, authToken: token}))
                  localStorage.setItem('jarvis-desk:ai-notice-v1', '1')
                }""",
                [origin, token],
            )
        target = url
        if session and "session=" not in target:
            target += ("&" if "?" in target else "?") + f"session={session}"
        page = context.new_page()
        page.goto(target, wait_until="domcontentloaded", timeout=timeout_ms)
        page.wait_for_selector(".msg-jarvis", timeout=timeout_ms)
        completion = _wait_for_finished_answer(page, timeout_ms)
        paragraphs = _measure_paragraphs(page, forced_width)
        report = {
            "url": target,
            "completion": completion,
            "service_worker": {
                "controlled": page.evaluate("() => Boolean(navigator.serviceWorker?.controller)"),
                "script_url": page.evaluate(
                    "() => navigator.serviceWorker?.controller?.scriptURL || null"
                ),
            },
            "assets": _asset_revisions(page, dist_dir),
            "paragraphs": paragraphs,
            "verdict": _verdict(paragraphs, minimum),
        }
        return report
    finally:
        context.close()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        try:
            instance = playwright.chromium.launch()
        except PlaywrightError as exc:
            pytest.skip(f"Chromium er ikke tilladt i denne sandbox: {exc}")
        yield instance
        instance.close()


@pytest.fixture(scope="module")
def fixture_report(browser: Browser):
    with _fixture_server() as url:
        yield _run_measurement(browser, url=url, dist_dir=FIXTURE_DIR)


def test_source_contract_measures_distinct_line_tops_after_streaming():
    source = (REPO / "apps" / "jarvis-desk" / "maal-pwa-layout.mjs").read_text(
        encoding="utf-8"
    )
    assert "Math.round(rect.top)" in source or "rounded(rect.top)" in source
    assert "line_tops_y: [...lines.keys()]" in source
    assert "line_count: lines.size" in source
    assert "span_count:" in source
    assert ".streaming-word-tail" in source
    assert ".composer-stop" in source
    assert "stable_ms: 500" in source


def test_fill_threshold_has_green_and_red_verdicts():
    paragraphs = [
        {"index": 0, "word_count": 12, "fill_ratio": 0.91},
        {"index": 1, "word_count": 7, "fill_ratio": 0.20},
    ]
    assert _verdict(paragraphs, DEFAULT_MIN_FILL)["status"] == "pass"
    red = _verdict(paragraphs, 1.01)
    assert red["status"] == "fail"
    assert red["failed_paragraph_indexes"] == [0]


def test_source_contract_attests_assets_and_service_worker():
    source = (REPO / "apps" / "jarvis-desk" / "maal-pwa-layout.mjs").read_text(
        encoding="utf-8"
    )
    for field in (
        "loaded_md5",
        "dist_web_md5",
        "matches_dist_web",
        "navigator.serviceWorker?.controller",
    ):
        assert field in source
    assert hashlib.md5(FIXTURE.read_bytes()).hexdigest()


@pytest.mark.skipif(
    os.environ.get("PWA_LAYOUT_BROWSER_FIXTURE") != "1",
    reason="opt-in browser fixture",
)
def test_browser_fixture_records_real_geometry_when_chromium_is_available(fixture_report):
    assert fixture_report["completion"] == {
        "streaming_flag": False,
        "active_word_spans": 0,
        "stable_ms": 500,
    }
    for paragraph in fixture_report["paragraphs"]:
        assert paragraph["line_count"] == len(paragraph["line_tops_y"])
        assert paragraph["line_tops_y"] == sorted(set(paragraph["line_tops_y"]))
        assert "span_count" in paragraph
    assert _verdict(fixture_report["paragraphs"], DEFAULT_MIN_FILL)["status"] == "pass"
    assert _verdict(fixture_report["paragraphs"], 1.01)["status"] == "fail"
    assert fixture_report["assets"]
    assert all(asset["loaded_md5"] for asset in fixture_report["assets"])
    assert all(asset["matches_dist_web"] for asset in fixture_report["assets"])
    assert "controlled" in fixture_report["service_worker"]


def test_registry_authorises_target_and_reports_revision_binding():
    from core.services.nexus_ops_tests import _authorised_target, _revision

    target, node = _authorised_target("tests/pwa/test_pwa_layout_maaling.py")
    binding = _revision()
    assert target == "tests/pwa/test_pwa_layout_maaling.py"
    assert node == ""
    assert binding["revision"]
    assert set(binding) == {"revision", "dirty", "dirty_hash"}


@pytest.mark.skipif(os.environ.get("PWA_LAYOUT_LIVE") != "1", reason="live CLI only")
@pytest.mark.timeout(120)
def test_live_pwa_layout(browser: Browser):
    url = os.environ["PWA_LAYOUT_URL"]
    report = _run_measurement(
        browser,
        url=url,
        session=os.environ.get("PWA_LAYOUT_SESSION", ""),
        token=_read_token(os.environ.get("PWA_AUTH_TOKEN_FILE", "")),
        dist_dir=Path(os.environ["PWA_DIST_DIR"]),
        minimum=float(os.environ.get("PWA_MIN_FILL", DEFAULT_MIN_FILL)),
        forced_width=int(os.environ["PWA_FORCE_CONTAINER_WIDTH"])
        if os.environ.get("PWA_FORCE_CONTAINER_WIDTH")
        else None,
        timeout_ms=int(os.environ.get("PWA_LAYOUT_TIMEOUT_MS", "60000")),
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    assert report["verdict"]["status"] == "pass", report["verdict"]
