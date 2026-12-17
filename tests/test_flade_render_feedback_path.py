"""Pin what render-ack evidence reaches at turn end.

Measured: a client render_failed ack recorded in the process-local registry is
consumed once by active_render_notice() at terminal delivery. Its only product
is the fixed ACTIVE_UNKNOWN string appended to the user-visible delivery text.
Nothing re-enters the model's message list before the turn ends; the model
only sees it from history on a later turn.
"""
from types import SimpleNamespace

from core.services import flade_active_recovery as rec
from core.services.flade_ack_connections import AckConnections
from core.services.flade_render_ack_state import RunScope


def test_failed_ack_reaches_terminal_notice_only_as_fixed_text(monkeypatch):
    scope = RunScope("u1", "ws", "sess", "run-1")
    reg = AckConnections()
    conn = reg.open(scope)
    ticket = reg.offer(conn, "surf1", 1)
    assert ticket is not None
    assert reg.record(scope, conn, ticket, "render_failed") == "accepted"

    monkeypatch.setattr("core.services.flade_render_ack_state.enabled", lambda: True)
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "ws")
    monkeypatch.setattr("core.services.flade_ack_connections.connections", reg)
    run = SimpleNamespace(user_id="u1", session_id="sess", run_id="run-1")
    turn = SimpleNamespace(render_surface_ids={"surf1"})

    assert rec.active_render_notice(run, turn) == rec.ACTIVE_UNKNOWN
    # One-shot: a second checkpoint does not re-deliver the evidence.
    assert rec.active_render_notice(run, turn) == ""


def test_ack_timeout_uden_kvittering_er_ukendt_ikke_succes_og_ikke_fejl(monkeypatch):
    """Klokken løber ud uden ack: hverken succes- eller fejlevidens, intet notice."""
    from core.services.flade_render_ack_state import _MAX_DEADLINE_SECONDS

    now = [100.0]
    scope = RunScope("u1", "ws", "sess", "run-1")
    reg = AckConnections(clock=lambda: now[0])
    conn = reg.open(scope)
    ticket = reg.offer(conn, "surf1", 1)
    assert ticket is not None
    run_state = reg._connections[conn][1]
    assert run_state.status(scope, conn, ticket) == "server_accepted"

    now[0] += _MAX_DEADLINE_SECONDS + 0.01  # fristen udløber, ingen ack kommer

    assert run_state.status(scope, conn, ticket) == "ack_timeout"
    assert reg.confirmed_render(scope, {"surf1"}) is None  # ikke succes
    assert reg.observed_failure(scope, {"surf1"}) is None  # ikke fejl
    # En forsinket kvittering tæller ikke som evidens.
    assert reg.record(scope, conn, ticket, "rendered") == "expired"
    assert reg.confirmed_render(scope, {"surf1"}) is None

    monkeypatch.setattr("core.services.flade_render_ack_state.enabled", lambda: True)
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "ws")
    monkeypatch.setattr("core.services.flade_ack_connections.connections", reg)
    run = SimpleNamespace(user_id="u1", session_id="sess", run_id="run-1")
    turn = SimpleNamespace(render_surface_ids={"surf1"})
    assert rec.active_render_notice(run, turn) == ""  # hverken fejlpåstand eller succes
