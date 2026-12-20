"""OSRM contract fixtures only: no external calls or paid fallback."""
from urllib.parse import parse_qs, urlparse
import pytest
from core.tools import geolocation_tools as geo


GEOMETRY = {'type': 'LineString', 'coordinates': [[10.0, 55.0], [10.005, 55.003], [10.01, 55.01]]}


def route_payload(**overrides):
    return {'code': 'Ok', 'routes': [{'distance': 1250, 'duration': 120, 'legs': [], 'geometry': GEOMETRY, **overrides}]}


def test_full_geometry_request_preserves_lonlat_source_and_actual_profile(monkeypatch):
    requests = []
    def request(url, **kwargs):
        requests.append((url, kwargs))
        return route_payload()
    monkeypatch.setattr(geo, '_http_get_json', request)
    result = geo.route_directions([55, 10], [55.01, 10.01], 'bil')
    assert result['status'] == 'ok'
    assert result['geometry'] == GEOMETRY
    assert result['geometry_status'] == 'available'
    assert result['source'] == 'osm' and result['provider'] == 'osrm'
    assert result['profile'] == 'driving' and result['requested_profile'] == 'bil'
    assert 'OpenStreetMap' in result['attribution'] and 'OSRM' in result['attribution']
    assert result['distance_km'] == 1.25 and result['duration_min'] == 2
    assert len(requests) == 1
    url, options = requests[0]
    assert '/route/v1/driving/10.0,55.0;10.01,55.01' in url
    assert parse_qs(urlparse(url).query) == {'overview': ['full'], 'geometries': ['geojson'], 'steps': ['true']}
    assert options['max_bytes'] == 2_000_000


@pytest.mark.parametrize('profile', ['cycling', 'walking', 'cykel', 'gang', 'svaevefly'])
def test_unsupported_profile_fails_before_network_or_paid_escalation(monkeypatch, profile):
    def forbidden(*args, **kwargs):
        raise AssertionError('unsupported profile must not resolve addresses or call a provider')
    monkeypatch.setattr(geo, '_resolve_point', forbidden)
    monkeypatch.setattr(geo, 'google_route', forbidden)
    result = geo.route_directions('private address A', 'private address B', profile)
    assert result['status'] == 'error'
    assert result['source'] == 'osm'
    assert result['requested_profile'] == profile
    assert result['supported_profiles'] == ['driving']
    assert 'geometry' not in result


@pytest.mark.parametrize('geometry,status', [
    (None, 'missing'),
    ({'type': 'Polygon', 'coordinates': [[10, 55], [11, 56]]}, 'invalid'),
    ({'type': 'LineString', 'coordinates': [[10, 55], [181, 56]]}, 'invalid'),
    ({'type': 'LineString', 'coordinates': [[10, 55], [11, float('nan')]]}, 'invalid'),
    ({'type': 'LineString', 'coordinates': [[10, 55], [11, True]]}, 'invalid'),
    ({'type': 'LineString', 'coordinates': [[10, 55]]}, 'invalid'),
    ({'type': 'LineString', 'coordinates': [[10, 55]] * 2049}, 'too_large'),
])
def test_geometry_fails_closed_without_losing_valid_numeric_route(monkeypatch, geometry, status):
    monkeypatch.setattr(geo, '_http_get_json', lambda *a, **k: route_payload(geometry=geometry))
    result = geo.route_directions([55, 10], [56, 11])
    assert result['status'] == 'ok' and result['distance_km'] == 1.25
    assert result['geometry_status'] == status
    assert 'geometry' not in result
    assert result['geometry_note']


@pytest.mark.parametrize('point', [[91, 10], [55, 181], [float('nan'), 10], [float('inf'), 10], [10**1000, 10]])
def test_invalid_coordinates_never_leave_the_process(monkeypatch, point):
    def forbidden(*args, **kwargs):
        raise AssertionError('invalid coordinates must not be sent')
    monkeypatch.setattr(geo, '_http_get_json', forbidden)
    assert geo.route_directions(point, [55, 10])['status'] == 'error'


@pytest.mark.parametrize('payload', [[], {'code': 'NoRoute', 'routes': [route_payload()['routes'][0]]}, {'routes': ['bad']}, route_payload(distance=None), route_payload(duration=float('inf')), route_payload(distance=-1)])
def test_bad_route_response_does_not_invent_zero_metrics(monkeypatch, payload):
    monkeypatch.setattr(geo, '_http_get_json', lambda *a, **k: payload)
    result = geo.route_directions([55, 10], [56, 11])
    assert result['status'] == 'error'
    assert result['source'] == 'osm'
    assert 'distance_km' not in result and 'geometry' not in result


def test_response_byte_limit_is_enforced_before_json_decode(monkeypatch):
    reads = []
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self, size):
            reads.append(size)
            return b' ' * size
    monkeypatch.setattr(geo.urllib_request, 'urlopen', lambda *a, **k: Response())
    result = geo.route_directions([55, 10], [56, 11])
    assert reads == [2_000_001]
    assert result['status'] == 'error' and 'byte limit' in result['error']
    assert result['source'] == 'osm'


def test_geometry_limit_is_inclusive_and_not_simplified(monkeypatch):
    coords = [[10 + i / 10000, 55 + i / 10000] for i in range(2048)]
    geometry = {'type': 'LineString', 'coordinates': coords}
    monkeypatch.setattr(geo, '_http_get_json', lambda *a, **k: route_payload(geometry=geometry))
    result = geo.route_directions([55, 10], [56, 11])
    assert result['geometry']['coordinates'] == coords
    assert result['geometry']['coordinates'] is not coords


def test_boolean_input_coordinate_is_not_coerced_to_a_real_place(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('boolean coordinate must not be sent')
    monkeypatch.setattr(geo, '_http_get_json', forbidden)
    assert geo.route_directions([True, 10], [55, 10])['status'] == 'error'


def test_steps_are_bounded_and_malformed_provider_steps_do_not_crash(monkeypatch):
    legs = [{'steps': [None, {'name': 'x' * 10000, 'maneuver': None}] * 1000}]
    monkeypatch.setattr(geo, '_http_get_json', lambda *a, **k: route_payload(legs=legs))
    result = geo.route_directions([55, 10], [56, 11])
    assert result['status'] == 'ok'
    assert len(result['steps']) == 40
    assert all(len(s) <= 240 for s in result['steps'])
