"""Bound input and private validation failures for surface requests."""
from apps.api.jarvis_api.routes.flade_validation import PrivateFladeLogRoute, PrivateRevisionRoute


def test_limits_and_messages():
    assert PrivateRevisionRoute.max_request_bytes == 1024 * 1024
    assert PrivateRevisionRoute.oversized_detail == "Revisionsinput er for stort"
    assert PrivateRevisionRoute.invalid_detail == "Ugyldigt revisionsinput"
    assert PrivateFladeLogRoute.max_request_bytes == 256 * 1024
    assert PrivateFladeLogRoute.oversized_detail == "Loginput er for stort"
    assert issubclass(PrivateFladeLogRoute, PrivateRevisionRoute)


def test_route_handler_is_callable():
    route = PrivateRevisionRoute(path="/x", endpoint=lambda: None)
    assert callable(route.get_route_handler())
