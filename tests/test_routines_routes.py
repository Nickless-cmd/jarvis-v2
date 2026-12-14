def test_routines_router_exists():
    from apps.api.jarvis_api.routes.routines import router

    assert router.prefix == "/api/routines"


def test_activation_route_returns_state_and_hides_foreign_runs(monkeypatch):
    import pytest
    from fastapi import HTTPException

    from apps.api.jarvis_api.routes import routines

    class Service:
        def get_run_activation(self, run_id):
            if run_id != "mine":
                raise KeyError(run_id)
            return {"state": "waiting_session"}

    monkeypatch.setattr(routines, "_service", Service)
    assert routines.get_run_activation("mine") == {
        "activation": {"state": "waiting_session"},
    }
    with pytest.raises(HTTPException) as caught:
        routines.get_run_activation("foreign")
    assert caught.value.status_code == 404


def test_new_routines_cannot_choose_adaptive_context():
    import pytest
    from pydantic import ValidationError

    from apps.api.jarvis_api.routes.routines import router

    body = next(
        route for route in router.routes
        if route.path == "/api/routines" and "POST" in route.methods
    ).body_field.field_info.annotation
    with pytest.raises(ValidationError):
        body(
            name="x", instruction="y", capability_scope="chat",
            trigger_kind="manual", execution_mode="adaptive",
        )
