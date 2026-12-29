# `core.browser` — reference

> Generated from source (AST). Regenerate: `python scripts/api_docs_gen.py`. DO NOT hand-edit.

## `core/browser/__init__.py`

_(no top-level classes or functions)_

## `core/browser/activity.py`
_Ephemeral browser actions. No URLs, selectors, text, pixels or persistent log._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_address` | `()` | — | [src](../../../core/browser/activity.py#L18) |
| function | `listener` | `()` | Only opened under the exclusive viewer lock. Telemetry is optional. | [src](../../../core/browser/activity.py#L23) |
| function | `_send` | `(kind, phase, point=…)` | — | [src](../../../core/browser/activity.py#L49) |
| function | `decode` | `(data, epoch, version)` | Allow only the current handoff generation and bounded public coordinates. | [src](../../../core/browser/activity.py#L61) |
| function | `track` | `(kind, fn)` | Publish the outcome of an admitted tool without its arguments or result. | [src](../../../core/browser/activity.py#L83) |
| function | `_viewport` | `(page)` | — | [src](../../../core/browser/activity.py#L97) |
| function | `_box` | `(locator, kind, click)` | — | [src](../../../core/browser/activity.py#L109) |
| function | `target` | `(ctx, locator, kind, *, click=…)` | Report only a visible target centre. Recheck permission after locating. | [src](../../../core/browser/activity.py#L137) |

## `core/browser/handoff.py`
_One owner stream. Persist the pause across sockets, processes and restarts._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `BrowserPaused` | `` | — | [src](../../../core/browser/handoff.py#L21) |
| method | `BrowserPaused.__init__` | `(self)` | — | [src](../../../core/browser/handoff.py#L22) |
| function | `_path` | `(name)` | — | [src](../../../core/browser/handoff.py#L26) |
| function | `_lock` | `(name, *, wait=…)` | — | [src](../../../core/browser/handoff.py#L31) |
| function | `_state` | `()` | — | [src](../../../core/browser/handoff.py#L45) |
| function | `_read` | `()` | — | [src](../../../core/browser/handoff.py#L63) |
| function | `check_active` | `()` | Reject operations interrupted while waiting for the page to become ready. | [src](../../../core/browser/handoff.py#L67) |
| function | `_write` | `(owner, *, stopped=…)` | — | [src](../../../core/browser/handoff.py#L73) |
| function | `agent_command` | `(fn)` | Wrap before submitting, execute inside the worker, across API/runtime. | [src](../../../core/browser/handoff.py#L85) |
| function | `panel` | `(owner)` | Only one viewer may receive pages or supply input. No implicit handback. | [src](../../../core/browser/handoff.py#L111) |
| class | `Panel` | `` | — | [src](../../../core/browser/handoff.py#L125) |
| method | `Panel.__init__` | `(self, owner)` | — | [src](../../../core/browser/handoff.py#L126) |
| method | `Panel.ready` | `(self)` | — | [src](../../../core/browser/handoff.py#L131) |
| method | `Panel.state` | `(self)` | — | [src](../../../core/browser/handoff.py#L136) |
| method | `Panel.event` | `(self, data)` | Drop activity while the panel is stopped, closed or controlled manually. | [src](../../../core/browser/handoff.py#L143) |
| method | `Panel.change` | `(self, action, version)` | — | [src](../../../core/browser/handoff.py#L150) |
| method | `Panel.command` | `(self, fn, version)` | — | [src](../../../core/browser/handoff.py#L172) |

## `core/browser/panel_field.py`
_One selected text field per owner WebSocket. All calls run on the browser worker._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| class | `PanelField` | `` | Hold a single-use DOM handle for one owner and control generation. | [src](../../../core/browser/panel_field.py#L33) |
| method | `PanelField.__init__` | `(self)` | — | [src](../../../core/browser/panel_field.py#L36) |
| method | `PanelField.clear` | `(self, _ctx=…)` | Release the selected field on cancellation or stream teardown. | [src](../../../core/browser/panel_field.py#L39) |
| method | `PanelField.apply` | `(self, ctx, message, version)` | Select, cancel or insert once. Only the result status leaves the worker. | [src](../../../core/browser/panel_field.py#L46) |

## `core/browser/playwright_session.py`
_Playwright browser session — dedicated worker thread._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `_cdp_port_open` | `()` | Return True if something is already listening on the CDP port. | [src](../../../core/browser/playwright_session.py#L51) |
| function | `_start_headless_chrome` | `()` | Launch a headless Chrome subprocess if the CDP port is not open. | [src](../../../core/browser/playwright_session.py#L60) |
| function | `_stop_headless_chrome` | `()` | Terminate the Chrome subprocess if we started it. | [src](../../../core/browser/playwright_session.py#L113) |
| class | `_WorkerState` | `` | Mutable state owned entirely by the worker thread. | [src](../../../core/browser/playwright_session.py#L131) |
| method | `_WorkerState.__init__` | `(self)` | — | [src](../../../core/browser/playwright_session.py#L135) |
| class | `_BrowserCtx` | `` | Context passed to each run_in_playwright callable. | [src](../../../core/browser/playwright_session.py#L141) |
| method | `_BrowserCtx.__init__` | `(self, page, browser, state)` | — | [src](../../../core/browser/playwright_session.py#L151) |
| method | `_BrowserCtx.all_pages` | `(self)` | Return all open pages across all browser contexts. | [src](../../../core/browser/playwright_session.py#L156) |
| method | `_BrowserCtx.switch_page` | `(self, page)` | Update the worker's active page (used by tab-switch operations). | [src](../../../core/browser/playwright_session.py#L168) |
| function | `_playwright_worker` | `(state, ready)` | Runs in its own thread.  Owns all Playwright sync API objects. | [src](../../../core/browser/playwright_session.py#L184) |
| function | `_ensure_worker` | `()` | Start the worker thread if it is not already running. | [src](../../../core/browser/playwright_session.py#L264) |
| function | `run_in_playwright` | `(fn, timeout=…)` | Execute *fn* in the Playwright worker thread and return its result. | [src](../../../core/browser/playwright_session.py#L289) |
| function | `_panel_worker` | `(fn, timeout=…)` | Transport for the owner stream and already guarded worker callbacks. | [src](../../../core/browser/playwright_session.py#L307) |
| function | `stop_browser_session` | `()` | Signal the worker to close the browser and stop.  Also stops any | [src](../../../core/browser/playwright_session.py#L328) |
| function | `get_all_pages` | `()` | Return all open pages.  Returns [] if no session is active. | [src](../../../core/browser/playwright_session.py#L343) |
| function | `switch_to_page_by_index` | `(index)` | Switch active page to the one at *index*.  Returns the new page. | [src](../../../core/browser/playwright_session.py#L354) |

## `core/browser/screencast.py`
_CDP-screencast af Jarvis' server-side browser — kilden til PWA'ens delte browser._

| Kind | Name | Signature | Summary | Source |
|---|---|---|---|---|
| function | `normaliser_url` | `(url)` | Kun http(s) og about:blank. file:, javascript:, chrome: m.fl. afvises. | [src](../../../core/browser/screencast.py#L33) |
| function | `_tal` | `(v, lo, hi)` | — | [src](../../../core/browser/screencast.py#L48) |
| class | `ScreencastSession` | `` | Én WS-forbindelses skærmstrøm + input mod den aktive side. | [src](../../../core/browser/screencast.py#L58) |
| method | `ScreencastSession.__init__` | `(self, *, quality=…, max_queue=…)` | — | [src](../../../core/browser/screencast.py#L61) |
| method | `ScreencastSession._on_frame` | `(self, params)` | — | [src](../../../core/browser/screencast.py#L70) |
| method | `ScreencastSession._detach` | `(self)` | — | [src](../../../core/browser/screencast.py#L93) |
| method | `ScreencastSession._attach` | `(self, ctx)` | — | [src](../../../core/browser/screencast.py#L103) |
| method | `ScreencastSession._start_fn` | `(self, ctx)` | — | [src](../../../core/browser/screencast.py#L113) |
| method | `ScreencastSession._pump_fn` | `(self, ctx)` | — | [src](../../../core/browser/screencast.py#L117) |
| method | `ScreencastSession._stop_fn` | `(self, ctx)` | — | [src](../../../core/browser/screencast.py#L132) |
| method | `ScreencastSession.start` | `(self)` | — | [src](../../../core/browser/screencast.py#L137) |
| method | `ScreencastSession.pump` | `(self)` | — | [src](../../../core/browser/screencast.py#L140) |
| method | `ScreencastSession.stop` | `(self)` | — | [src](../../../core/browser/screencast.py#L143) |
| method | `ScreencastSession.next_frame` | `(self, timeout=…)` | — | [src](../../../core/browser/screencast.py#L149) |
| function | `bygg_input` | `(msg)` | Oversaet en klientbesked til en worker-funktion, eller None hvis ugyldig. | [src](../../../core/browser/screencast.py#L158) |
| function | `hent_faner` | `(ctx)` | Faneliste i samme form som Electron-broens `faner()`. | [src](../../../core/browser/screencast.py#L263) |
| function | `_tab_rows` | `(ctx, pages)` | — | [src](../../../core/browser/screencast.py#L268) |
| class | `PanelTabs` | `` | One displayed list per socket. Only the browser worker reads or changes it. | [src](../../../core/browser/screencast.py#L286) |
| method | `PanelTabs.__init__` | `(self)` | — | [src](../../../core/browser/screencast.py#L289) |
| method | `PanelTabs.read` | `(self, ctx)` | Version the tab list when its pages, order, addresses or active tab change. | [src](../../../core/browser/screencast.py#L293) |
| method | `PanelTabs.command` | `(self, message)` | Bind navigation and tab actions to the rendered list at execution time. | [src](../../../core/browser/screencast.py#L305) |

