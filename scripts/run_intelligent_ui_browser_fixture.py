"""Run synthetic Desk Chat/Code smoke in an isolated user/network namespace.

This is not a real-provider, accessibility, or full acceptance test. It requires
Linux unprivileged user namespaces, bwrap, ip, the ai Python environment with
Playwright, Chromium, and a freshly built Desk dist. No host runtime home is mounted.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'tests/fixtures/intelligent_ui_browser'
PYTHON_ROOT = Path('/opt/conda')
# /opt/conda/envs/ai may be a symlink to another prefix (e.g. ~/miniconda3/envs/ai);
# bind the real directory too, or the link dangles inside the sandbox.
PYTHON_ENV = Path('/opt/conda/envs/ai').resolve()
BROWSER = Path.home() / '.cache/ms-playwright/chromium-1208'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='new empty artifact directory (default: temporary)')
    parser.add_argument('--browser', type=Path, default=BROWSER, help='Chromium directory')
    parser.add_argument('--render-ack', action='store_true', help='enable the synthetic render-ack pilot')
    parser.add_argument('--projection', action='store_true', help='enable synthetic client projection')
    parser.add_argument('--render-failure', action='store_true', help='simulate a client schema failure')
    parser.add_argument('--reduced-motion', action='store_true', help='exercise the rendered fixture with reduced motion')
    parser.add_argument('--selected-surface', action='store_true', help='exercise row 54: select a released surface and send its reference')
    parser.add_argument('--stats-a11y', action='store_true', help='check the semantic structure of the rendered stats fixture')
    parser.add_argument('--late-render-failure', action='store_true', help='buffer the synthetic stream to exercise a post-terminal mount failure')
    parser.add_argument('--slow-ack', action='store_true', help='delay the late ACK response beyond its offer deadline')
    parser.add_argument('--registered-card', choices=('side_tasks', 'routines'), help='exercise a native registered card')
    parser.add_argument('--catalog-unknown-client', action='store_true',
                        help='announce an unknown UI catalog version from the client (scenario 90)')
    parser.add_argument('--catalog-unknown-server', action='store_true',
                        help='deliver the registered card with an unknown catalog_version (scenario 90)')
    parser.add_argument('--pause-approval', action='store_true', help='exercise a real synthetic routine pause approval')
    parser.add_argument('--pause-deny', action='store_true', help='deny the synthetic routine pause instead of approving it')
    parser.add_argument('--box', action='store_true', help='use a nested synthetic box for render-failure recovery')
    parser.add_argument('--revision-unavailable', action='store_true', help='test closed revision pilot in a control surface')
    parser.add_argument('--revision-form', action='store_true', help='use a form in the revision-unavailable fixture')
    parser.add_argument('--legacy-mcp-client', action='store_true', help='inject a synthetic legacy MCP block into the browser stream')
    parser.add_argument('--markdown-example', action='store_true', help='exercise fenced code followed by a real surface')
    parser.add_argument('--markdown-backticks', action='store_true', help='use a four-backtick outer fence')
    parser.add_argument('--markdown-inline', action='store_true', help='use an inline code span containing a UI example')
    parser.add_argument('--markdown-unmatched', action='store_true', help='use an unmatched inline delimiter before the real surface')
    parser.add_argument('--markdown-indented', action='store_true', help='use an indented code example before the real surface')
    args = parser.parse_args()
    if args.legacy_mcp_client and (args.render_ack or args.registered_card or args.pause_approval
                                   or args.revision_unavailable or args.markdown_example or args.box):
        parser.error('--legacy-mcp-client requires the normal stats fixture without ACK')
    if args.stats_a11y and (args.render_failure or args.revision_unavailable or args.pause_approval or args.registered_card or args.box or args.markdown_example):
        parser.error('--stats-a11y requires the normal stats fixture')
    if args.markdown_backticks and not args.markdown_example:
        parser.error('--markdown-backticks requires --markdown-example')
    if args.markdown_inline and (not args.markdown_example or args.markdown_backticks):
        parser.error('--markdown-inline requires --markdown-example and excludes --markdown-backticks')
    if args.markdown_unmatched and (not args.markdown_example or args.markdown_backticks or args.markdown_inline):
        parser.error('--markdown-unmatched requires --markdown-example and excludes other variants')
    if args.markdown_indented and (not args.markdown_example or args.markdown_backticks or args.markdown_inline or args.markdown_unmatched):
        parser.error('--markdown-indented requires --markdown-example and excludes other variants')
    if args.markdown_example and (args.revision_unavailable or args.pause_approval or args.registered_card or args.render_failure or args.box):
        parser.error('--markdown-example cannot be combined with other fixture modes')
    if args.revision_form and not args.revision_unavailable:
        parser.error('--revision-form requires --revision-unavailable')
    if args.render_failure and not args.render_ack:
        parser.error('--render-failure requires --render-ack')
    if args.late_render_failure and not (args.render_failure and args.render_ack):
        parser.error('--late-render-failure requires --render-failure and --render-ack')
    if args.slow_ack and not args.late_render_failure:
        parser.error('--slow-ack requires --late-render-failure')
    if args.reduced_motion and (args.render_failure or args.registered_card):
        parser.error('--reduced-motion currently measures the rendered synthetic stats surface')
    if args.pause_approval and (not args.projection or args.registered_card or args.render_ack or args.reduced_motion):
        parser.error('--pause-approval requires --projection and cannot be combined with other fixture modes')
    if args.pause_deny and not args.pause_approval:
        parser.error('--pause-deny requires --pause-approval')
    if (args.catalog_unknown_client or args.catalog_unknown_server) and not args.registered_card:
        parser.error('--catalog-unknown-client/--catalog-unknown-server require --registered-card')
    if args.catalog_unknown_client and args.catalog_unknown_server:
        parser.error('--catalog-unknown-client and --catalog-unknown-server are separate scenarios')
    if args.box and (not args.render_failure or args.pause_approval or args.registered_card):
        parser.error('--box requires --render-failure and no card/approval mode')
    if args.revision_unavailable and (args.pause_approval or args.registered_card or args.render_ack or args.reduced_motion or args.box):
        parser.error('--revision-unavailable cannot be combined with other fixture modes')
    if not (ROOT / 'apps/jarvis-desk/dist-web/index.html').is_file():
        parser.error('run npm run build:web in apps/jarvis-desk before running')
    if not (args.browser / 'chrome-linux64/chrome').is_file():
        parser.error('Chromium executable not found')
    output = args.output.resolve() if args.output else Path(tempfile.mkdtemp(prefix='intelligent-ui-browser-'))
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error('artifact directory must be empty')
    command = [
        'unshare', '--user', '--map-root-user', '--net', 'sh', '-c',
        'ip link set lo up && exec bwrap "$@"', 'sandbox',
        '--unshare-pid', '--cap-drop', 'ALL',
        '--ro-bind', '/usr', '/usr', '--ro-bind', '/lib', '/lib',
        '--ro-bind', '/lib64', '/lib64', '--ro-bind', str(PYTHON_ROOT), str(PYTHON_ROOT),
        '--ro-bind', str(PYTHON_ENV), str(PYTHON_ENV),
        '--ro-bind', str(ROOT), '/repo', '--ro-bind', str(FIXTURE), '/fixture',
        '--ro-bind', str(args.browser.resolve()), '/browser', '--bind', str(output), '/sandbox',
        '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev', '--dir', '/home',
        '--clearenv', '--setenv', 'HOME', '/sandbox/home', '--setenv', 'PYTHONPATH', '/repo',
        '--setenv', 'JARVIS_HOME', '/sandbox/home/.jarvis-v2',
        '--setenv', 'JARVIS_DB_NOPOOL', '1', '--setenv', 'PATH', '/usr/bin:/bin',
        # Background daemons starve the ASGI loop; the 2 s ack offer deadline then expires
        # before the render_failed ack is recorded, so same-turn repair never sees the failure.
        '--setenv', 'JARVIS_ENABLE_RUNTIME_SERVICES', '0',
        '--setenv', 'FIXTURE_RENDER_ACK', '1' if args.render_ack else '0',
        '--setenv', 'FIXTURE_PROJECTION', '1' if args.projection else '0',
        '--setenv', 'FIXTURE_REGISTERED_CARD', args.registered_card or '',
        '--setenv', 'FIXTURE_CATALOG_UNKNOWN_CLIENT', '1' if args.catalog_unknown_client else '0',
        '--setenv', 'FIXTURE_CATALOG_UNKNOWN_SERVER', '1' if args.catalog_unknown_server else '0',
        '--setenv', 'FIXTURE_PAUSE_APPROVAL', '1' if args.pause_approval else '0',
        '--setenv', 'FIXTURE_PAUSE_DENY', '1' if args.pause_deny else '0',
        '--setenv', 'FIXTURE_BOX', '1' if args.box else '0',
        '--setenv', 'FIXTURE_REVISION_UNAVAILABLE', '1' if args.revision_unavailable else '0',
        '--setenv', 'FIXTURE_REVISION_FORM', '1' if args.revision_form else '0',
        '--setenv', 'FIXTURE_LEGACY_MCP_CLIENT', '1' if args.legacy_mcp_client else '0',
        '--setenv', 'FIXTURE_MARKDOWN_EXAMPLE', '1' if args.markdown_example else '0',
        '--setenv', 'FIXTURE_MARKDOWN_BACKTICKS', '1' if args.markdown_backticks else '0',
        '--setenv', 'FIXTURE_MARKDOWN_INLINE', '1' if args.markdown_inline else '0',
        '--setenv', 'FIXTURE_MARKDOWN_UNMATCHED', '1' if args.markdown_unmatched else '0',
        '--setenv', 'FIXTURE_MARKDOWN_INDENTED', '1' if args.markdown_indented else '0',
        '--setenv', 'FIXTURE_SELECTED_SURFACE', '1' if args.selected_surface else '0',
        '--setenv', 'FIXTURE_STATS_A11Y', '1' if args.stats_a11y else '0',
        '--setenv', 'FIXTURE_RENDER_FAILURE', '1' if args.render_failure else '0',
        '--setenv', 'FIXTURE_REDUCED_MOTION', '1' if args.reduced_motion else '0',
        '--setenv', 'FIXTURE_LATE_RENDER_FAILURE', '1' if args.late_render_failure else '0',
        '--setenv', 'FIXTURE_SLOW_ACK', '1' if args.slow_ack else '0',
        '--chdir', '/repo', str(PYTHON_ENV / 'bin/python'), '/fixture/supervisor.py',
    ]
    print(f'Artifacts: {output}', flush=True)
    try:
        result = subprocess.run(command, timeout=220, check=False)
    finally:
        # A token is only used inside this isolated fixture and is never an artifact.
        (output / 'token').unlink(missing_ok=True)
        (output / 'token-foreign').unlink(missing_ok=True)
    if result.returncode:
        raise SystemExit(result.returncode)


if __name__ == '__main__':
    main()
