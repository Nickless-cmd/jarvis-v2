"""Validate declared provider geometry without contacting an external service."""
import math


def route_data_error(data: dict) -> str:
    if 'routeData' not in data:
        return ''
    r = data['routeData']
    if not isinstance(r, dict) or r.get('provider') != 'osrm' or r.get('profile') != 'driving' or r.get('geometry_status') != 'available':
        return 'mapview routeData kræver tilgængelig OSRM bil-geometri'
    if not isinstance(r.get('attribution'), str) or not r['attribution'].strip() or len(r['attribution']) > 200:
        return 'mapview routeData mangler attribution'
    def finite(v):
        return type(v) in (float, int) and abs(v) < 1e100 and math.isfinite(v)
    if any(not finite(r.get(k)) or r[k] < 0 for k in ('distance_km', 'duration_min')):
        return 'mapview routeData mangler gyldige afstand/tid'
    g = r.get('geometry')
    if not isinstance(g, dict) or g.get('type') != 'LineString':
        return 'mapview routeData mangler LineString'
    points = g.get('coordinates')
    if not isinstance(points, list) or not 2 <= len(points) <= 2048:
        return 'mapview routeData kræver 2-2048 koordinater'
    if any(not isinstance(p, list) or len(p) != 2 or not all(finite(v) for v in p) or abs(p[0]) > 180 or abs(p[1]) > 90 for p in points):
        return 'mapview routeData har ugyldige koordinater'
    return ''
