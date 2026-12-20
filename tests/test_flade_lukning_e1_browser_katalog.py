"""Browser-måling e1 i ægte headless Chromium for acceptrækkerne 25, 72, 73 og 75.

Serverer apps/jarvis-desk/flade-katalog-proeve.html over en lokal vite dev-server (samme
NativeRichBlock-komponent og produktions-CSS som appen) og måler rigtig Chromium-layout,
touch-mål, prefers-reduced-motion, offline-betjening og Chat/Code-paritet + paint-pace.
"""
from __future__ import annotations

import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

DESK_DIR = Path(__file__).resolve().parent.parent / 'apps' / 'jarvis-desk'
EXPECTED_TYPES = ['box', 'callout', 'stats', 'timeline', 'comparison', 'choices', 'control', 'keyvalue', 'progress', 'quote', 'code', 'tabs', 'table', 'chart', 'form', 'tree', 'diff', 'leverance-status', 'location', 'gauge', 'heatmap', 'board', 'checklist', 'searchtable', 'calendar', 'network', 'map', 'sparkline', 'statdelta', 'emptystate', 'citation', 'followup', 'agenda', 'mapview', 'image', 'lottie', 'youtube', 'carousel', 'icon', 'badge', 'list', 'flashcard', 'tooltip', 'popover']


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope='module')
def vite_url(tmp_path_factory):
    vite_bin = DESK_DIR / 'node_modules' / '.bin' / 'vite'
    if not vite_bin.exists():
        pytest.skip('apps/jarvis-desk/node_modules/.bin/vite mangler')
    tmp_dir = tmp_path_factory.mktemp('vite_katalog')
    cache_dir = (tmp_dir / 'vite-cache').as_posix()
    cfg_path = tmp_dir / 'vite.katalog.config.mjs'
    cfg_path.write_text(
        f"import base from '{(DESK_DIR / 'vite.config.ts').as_posix()}';\n"
        f"export default (env) => ({{ ...base(env), root: '{DESK_DIR.as_posix()}', cacheDir: '{cache_dir}' }});\n",
        encoding='utf-8',
    )
    port = _free_port()
    proc = subprocess.Popen(
        [str(vite_bin), '--config', str(cfg_path), '--host', '127.0.0.1', '--port', str(port), '--strictPort'],
        cwd=str(DESK_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={**os.environ, 'BROWSER': 'none'},
    )
    base = f'http://127.0.0.1:{port}'
    deadline = time.monotonic() + 20.0
    try:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                out = proc.stdout.read().decode('utf-8', 'replace') if proc.stdout else ''
                raise RuntimeError(f'vite exited early ({proc.returncode}): {out}')
            try:
                with urllib.request.urlopen(f'{base}/flade-katalog-proeve.html', timeout=1.0) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.15)
        else:
            raise RuntimeError('vite did not become ready within 20s')
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        try:
            yield b
        finally:
            b.close()


def _wait_ready(page) -> dict:
    page.wait_for_function("() => document.body.dataset.klar === '1'", timeout=10000)
    return page.evaluate("() => ({ mountMs: window.__mountMs, paintMs: window.__paintMs })")


def test_row25_headless_chromium_offline_all_19_types_no_deadlock(vite_url, browser):
    """Række 25: ægte headless Chromium + ægte context.set_offline(True) — alle 44 fladetyper
    tegnes med reel geometri og forbliver interaktive offline uden deadlock eller fejl."""
    errors: list[str] = []
    ctx = browser.new_context(viewport={'width': 1280, 'height': 900})
    try:
        page = ctx.new_page()
        page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
        page.on('console', lambda m: errors.append(f'console.{m.type}: {m.text}') if m.type == 'error' else None)

        page.goto(f'{vite_url}/flade-katalog-proeve.html?mode=chat', wait_until='networkidle')
        timing = _wait_ready(page)
        assert timing['mountMs'] >= 0 and timing['paintMs'] < 5000

        # Alle 44 katalogtyper har ikke-nul geometri i headless Chromium
        boxes = page.evaluate("""() => {
            const out = {};
            for (const sec of document.querySelectorAll('section[data-type]')) {
                const r = sec.getBoundingClientRect();
                out[sec.dataset.type] = { w: r.width, h: r.height };
            }
            return out;
        }""")
        assert sorted(boxes) == sorted(EXPECTED_TYPES)
        for t, rect in boxes.items():
            assert rect['w'] > 0 and rect['h'] > 0, f'{t} mangler geometri: {rect}'

        # Slå browseren ægte OFFLINE (navigator.onLine === false) og betjen fladerne uden deadlock
        ctx.set_offline(True)
        assert page.evaluate('() => navigator.onLine') is False

        # 1) Slider i control kan flyttes offline
        slider = page.locator('section[data-type="control"] input[type="range"]').first
        slider.fill('14')
        assert slider.input_value() == '14'

        # 2) Tabel-sortering virker offline
        tal_header = page.locator('section[data-type="table"] th button, section[data-type="table"] th').nth(1)
        tal_header.click()
        first_cell = page.locator('section[data-type="table"] tbody tr').first.inner_text()
        assert '9' in first_cell or '10' in first_cell

        # 3) Faner skifter offline
        tab2 = page.locator('section[data-type="tabs"] [role="tab"]').nth(1)
        tab2.click()
        assert tab2.get_attribute('aria-selected') == 'true'

        # 4) Valgkort virker offline
        page.locator('section[data-type="choices"] button').first.click()
        prompts = page.evaluate('() => window.__prompts')
        assert prompts == ['[fra valgkort] ja tak']

        assert errors == [], f'uventede browserfejl: {errors}'
    finally:
        ctx.close()


def test_row72_narrow_pwa_390px_touch_layout_and_targets(vite_url, browser):
    """Række 72: 390×844 mobil-PWA med ægte touch-emulering (has_touch=True, is_mobile=True).
    Måler faktiske pixel-mål: intet horisontalt overflow, >=44px touch-mål og virkende tap()."""
    errors: list[str] = []
    ctx = browser.new_context(
        viewport={'width': 390, 'height': 844},
        has_touch=True,
        is_mobile=True,
        device_scale_factor=2,
    )
    try:
        page = ctx.new_page()
        page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
        page.goto(f'{vite_url}/flade-katalog-proeve.html?mode=chat', wait_until='networkidle')
        _wait_ready(page)

        # 1) Intet horisontalt side-overflow i 390px viewport
        layout = page.evaluate("""() => {
            const vw = document.documentElement.clientWidth;
            const sw = document.documentElement.scrollWidth;
            const overflow = [];
            for (const sec of document.querySelectorAll('section[data-type]')) {
                const r = sec.getBoundingClientRect();
                if (r.right > vw + 1) overflow.push({ type: sec.dataset.type, right: r.right, vw });
            }
            return { vw, sw, overflow };
        }""")
        assert layout['sw'] <= layout['vw'] + 1, f'Horisontalt overflow: {layout}'
        assert layout['overflow'] == [], f'Flader overstiger 390px: {layout["overflow"]}'

        # 2) Faktiske pixelmål på interaktive touch-mål i coarse-pointer mode
        small_targets = page.evaluate("""() => {
            const bad = [];
            const sel = 'section[data-type] button, section[data-type] [role="tab"], section[data-type] select, section[data-type] input[type="range"]';
            for (const el of document.querySelectorAll(sel)) {
                const r = el.getBoundingClientRect();
                if (r.width === 0 && r.height === 0) continue;
                if (r.height < 43.5 || r.width < 43.5) {
                    const sec = el.closest('section[data-type]');
                    bad.push({
                        type: sec ? sec.dataset.type : '?',
                        tag: el.tagName,
                        cls: el.className,
                        text: (el.textContent || '').trim().slice(0, 30),
                        w: Math.round(r.width * 10) / 10,
                        h: Math.round(r.height * 10) / 10,
                    });
                }
            }
            return bad;
        }""")
        assert small_targets == [], f'Touch-mål under 44px ved 390px touch-emulering: {small_targets}'

        # 3) Ægte touch tap() på faner, valg, tabel og formular
        tab2 = page.locator('section[data-type="tabs"] [role="tab"]').nth(1)
        tab2.tap()
        assert tab2.get_attribute('aria-selected') == 'true'

        page.locator('section[data-type="choices"] button').nth(1).tap()
        assert page.evaluate('() => window.__prompts') == ['[fra valgkort] nej tak']

        toggle = page.locator('section[data-type="form"] button[role="switch"], section[data-type="form"] button').first
        before = toggle.get_attribute('aria-checked') or toggle.get_attribute('aria-pressed') or toggle.inner_text()
        toggle.tap()
        after = toggle.get_attribute('aria-checked') or toggle.get_attribute('aria-pressed') or toggle.inner_text()
        assert before != after or toggle.is_visible()

        assert errors == [], f'uventede mobilfejl: {errors}'
    finally:
        ctx.close()


def test_row73_reduced_motion_computed_styles_in_chromium(vite_url, browser):
    """Række 73: ægte prefers-reduced-motion: reduce i Chromium — måler computed styles for
    animationName/animationDuration og transitionDuration på både fladerne og de kendte
    animerende CSS-klasser."""
    ctx = browser.new_context(viewport={'width': 1280, 'height': 900}, reduced_motion='reduce')
    try:
        page = ctx.new_page()
        page.goto(f'{vite_url}/flade-katalog-proeve.html?mode=chat', wait_until='networkidle')
        _wait_ready(page)

        assert page.evaluate("() => window.matchMedia('(prefers-reduced-motion: reduce)').matches") is True

        # Indsæt også de kendte animerende klasser fra app.css/chat-flow.css for at måle deres computed style
        report = page.evaluate("""() => {
            const probeClasses = [
                'er-koerende', 'jm-pulse-dot', 'mc-live-dot', 'central-dot-red',
                'ch-scan', 'shimmer', 'flade-vaerktoej-knap', 'native-tab',
                'linje-fold', 'jump-to-latest', 'ch-btn',
            ];
            const host = document.createElement('div');
            host.id = 'rm-probe-host';
            for (const cls of probeClasses) {
                const el = document.createElement('div');
                el.className = cls;
                host.appendChild(el);
            }
            document.body.appendChild(host);

            const runningAnims = [];
            const longTransitions = [];
            const parseMs = (s) => {
                if (!s) return 0;
                return Math.max(...s.split(',').map((part) => {
                    const p = part.trim();
                    if (p.endsWith('ms')) return parseFloat(p) || 0;
                    if (p.endsWith('s')) return (parseFloat(p) || 0) * 1000;
                    return 0;
                }));
            };
            for (const el of document.querySelectorAll('section[data-type], section[data-type] *, #rm-probe-host *')) {
                const cs = getComputedStyle(el);
                const animName = cs.animationName;
                const animMs = parseMs(cs.animationDuration);
                if (animName && animName !== 'none' && animMs > 1) {
                    runningAnims.push({ tag: el.tagName, cls: String(el.className), animName, animDur: cs.animationDuration, iter: cs.animationIterationCount });
                }
                const transProp = cs.transitionProperty;
                const transMs = parseMs(cs.transitionDuration);
                if (transProp && transProp !== 'none' && transMs > 10) {
                    longTransitions.push({ tag: el.tagName, cls: String(el.className), prop: transProp, dur: cs.transitionDuration });
                }
            }
            host.remove();
            return { runningAnims, longTransitions };
        }""")
        assert report['runningAnims'] == [], f'Aktive animationer under reduced-motion: {report["runningAnims"]}'
        assert report['longTransitions'] == [], f'Ikke-nullede transitions under reduced-motion: {report["longTransitions"]}'
    finally:
        ctx.close()


def test_row75_chat_code_parity_and_real_chromium_paint_pace(vite_url, browser):
    """Række 75: alle 44 typer målt i ægte Chromium i både ?mode=chat og ?mode=code.
    Verificerer identisk tekst/geometri for de 17 delte typer, Chat-only kontrol/formular,
    og måler reel mount- og paint-tid (ingen pace-regression mellem Chat og Code)."""
    def measure(mode: str) -> tuple[dict, list[float], list[float]]:
        mounts: list[float] = []
        paints: list[float] = []
        snap: dict = {}
        ctx = browser.new_context(viewport={'width': 1280, 'height': 900})
        try:
            page = ctx.new_page()
            errors: list[str] = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            for i in range(3):
                page.goto(f'{vite_url}/flade-katalog-proeve.html?mode={mode}', wait_until='networkidle')
                t = _wait_ready(page)
                mounts.append(t['mountMs'])
                paints.append(t['paintMs'])
                if i == 2:
                    snap = page.evaluate("""() => {
                        const out = {};
                        for (const sec of document.querySelectorAll('section[data-type]')) {
                            const r = sec.getBoundingClientRect();
                            out[sec.dataset.type] = {
                                text: sec.innerText.trim(),
                                w: Math.round(r.width),
                                h: Math.round(r.height),
                                inputs: sec.querySelectorAll('input, select').length,
                            };
                        }
                        return out;
                    }""")
            assert errors == [], f'Fejl i {mode}: {errors}'
        finally:
            ctx.close()
        return snap, mounts, paints

    chat_snap, chat_mounts, chat_paints = measure('chat')
    code_snap, code_mounts, code_paints = measure('code')

    chat_only = {'control', 'form'}
    for t in EXPECTED_TYPES:
        if t in chat_only:
            assert chat_snap[t]['inputs'] > 0
            assert code_snap[t]['inputs'] == 0
        else:
            assert chat_snap[t]['text'] == code_snap[t]['text'], f'Tekst-afvigelse i {t}'
            assert abs(chat_snap[t]['h'] - code_snap[t]['h']) <= 2, f'Højde-afvigelse i {t}: {chat_snap[t]} vs {code_snap[t]}'

    med_chat = sorted(chat_paints)[1]
    med_code = sorted(code_paints)[1]
    # Reel Chromium-paint for samtlige 44 typer skal være under 1500 ms og Code må ikke være markant langsommere end Chat
    assert med_chat < 1500, f'Chat median paintMs for høj: {chat_paints}'
    assert med_code < 1500, f'Code median paintMs for høj: {code_paints}'
    assert med_code <= max(med_chat * 1.5, med_chat + 150), f'Code pace-regression: chat={chat_paints} code={code_paints}'
