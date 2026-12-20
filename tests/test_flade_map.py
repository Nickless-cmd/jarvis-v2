from core.services.flade_map import route_data_error


def test_exact_geometry_requires_supported_evidence():
    route = dict(provider='osrm', profile='driving', geometry_status='available', attribution='OSM / OSRM', distance_km=2, duration_min=3,
                 geometry={'type': 'LineString', 'coordinates': [[12,55],[12.1,55.1]]})
    assert route_data_error({'routeData': route}) == ''
    for key, value in [('profile','walking'),('geometry_status','missing'),('attribution',''),('distance_km',float('inf'))]:
        assert route_data_error({'routeData': {**route,key:value}})
    assert route_data_error({'route': ['A','B']}) == ''
