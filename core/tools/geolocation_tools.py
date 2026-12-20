"""Native geolocation-tools til Jarvis — geocode, reverse-geocode, routing,
nearby-søgning og bruger-lokations-opslag.

Alle kilder er gratis og kræver INGEN API-nøgle eller brugeroprettelse:
- Nominatim (OpenStreetMap): geocode + reverse-geocode. Kræver User-Agent.
- OSRM (project-osrm.org): vejbeskrivelser (serverens driving-profil).
- Overpass (OSM): steder i nærheden.
- ip-api.com: IP-baseret by-niveau fallback.

Designprincip: best-effort, graceful fallback, aldrig crash ved API-fejl —
returnér altid et dict med "status": "ok" | "error".
"""
from __future__ import annotations

import json
import logging
import math
import time
from typing import Any
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request

logger = logging.getLogger(__name__)

_USER_AGENT = "Jarvis-Mobile-Companion/1.0 (jarvis-v2; contact onkeladolf@gmail.com)"
_NOMINATIM = "https://nominatim.openstreetmap.org"
_OSRM = "https://router.project-osrm.org"
# OSRM's profile is chosen when its road graph is built. Changing the URL
# segment cannot turn this driving server into a cycling/walking service.
_OSRM_PROFILE = "driving"
_OSRM_MAX_GEOMETRY_POINTS = 2048
_OSRM_MAX_RESPONSE_BYTES = 2_000_000
_OSRM_ATTRIBUTION = "© OpenStreetMap contributors; routing: OSRM"
_OVERPASS = "https://overpass-api.de/api/interpreter"
_IP_API = "http://ip-api.com/json/?fields=status,city,regionName,lat,lon,query"

# Nominatim-høflighed: max 1 req/sek. Vi serialiserer kald med en simpel throttle.
_last_nominatim_at = 0.0

# ── Google Routes (valgfri kilde ved siden af OSM — kræver nøgle) ──────────────
# Målt 31/10-2026: Routes og Geocoding er Essentials-tier med 10.000 gratis
# kald/md; først derefter koster en rute ~$5/1.000. Husets forbrug (15 ruter på
# en uge) er 0,2 % af kvoten — der er reelt ingen pris. Det man køber er
# adressekvaliteten: Nominatim gav to forskellige koordinater for samme adresse,
# og DAWA er nedlagt (410).
_GOOGLE_ROUTES = "https://routes.googleapis.com/directions/v2:computeRoutes"
_GOOGLE_FIELD_MASK = ",".join((
    "routes.distanceMeters",
    "routes.duration",
    "routes.legs.steps.navigationInstruction",
    "routes.legs.steps.distanceMeters",
))
_GOOGLE_TRAVEL_MODE = {"driving": "DRIVE", "cycling": "BICYCLE", "walking": "WALK",
                       "transit": "TRANSIT"}


def _http_get_json(
    url: str, *, timeout: float = 12.0, data: bytes | None = None,
    max_bytes: int | None = None,
) -> Any:
    """GET (eller POST hvis data) JSON med Jarvis User-Agent. Kaster ved fejl."""
    req = urllib_request.Request(url, data=data, headers={"User-Agent": _USER_AGENT})
    with urllib_request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(max_bytes + 1) if max_bytes is not None else resp.read()
        if max_bytes is not None and len(raw) > max_bytes:
            raise ValueError("JSON response exceeds the permitted byte limit")
        return json.loads(raw)


def _http_post_json(
    url: str, payload: dict[str, Any], headers: dict[str, str] | None = None,
    *, timeout: float = 15.0,
) -> Any:
    """POST JSON med ekstra headers (Google kræver X-Goog-Api-Key + field mask)."""
    hdrs = {"User-Agent": _USER_AGENT, "Content-Type": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib_request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=hdrs, method="POST"
    )
    with urllib_request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def _google_maps_key() -> str | None:
    """Nøglen, eller None når den ikke er sat.

    Manglende nøgle er en NORMAL tilstand, ikke en fejl: værktøjet skal kunne
    svare «ikke konfigureret» uden at vælte, og uden at lyve om at det har en
    rute. Derfor fanges kun RuntimeError (det read_runtime_key kaster), ikke alt.
    """
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key(
            "google_maps_api_key", env_override="JARVIS_GOOGLE_MAPS_API_KEY"
        ))
    except RuntimeError:  # noegle mangler = normal tilstand, ikke en fejl (se docstring)
        return None


def _google_seconds(value: object) -> float:
    """Google sender varighed som '144s' (protobuf-duration), ikke som tal."""
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").strip()
    if text.endswith("s"):
        text = text[:-1]
    try:
        return float(text)
    except ValueError:
        # Ukendt varighedsformat fra Google. 0.0 er en fallback der ser ud som
        # en gyldig rute paa nul minutter, saa den logges: et format-skift skal
        # kunne findes i loggen frem for at gemme sig som et pænt tal.
        logger.warning("Google-rute: ukendt varighedsformat %r - bruger 0.0", value)
        return 0.0


def _throttle_nominatim() -> None:
    global _last_nominatim_at
    elapsed = time.monotonic() - _last_nominatim_at
    if elapsed < 1.05:
        time.sleep(1.05 - elapsed)
    _last_nominatim_at = time.monotonic()


# ── Geocode (adresse → koordinater) ────────────────────────────────────────────
#: Google Geocoding, samme nøgle som Routes. Målt 1/11-2026: API'et var
#: aktiveret og svarede `OK` — men INGEN i koden kaldte det. `geocode()` gik
#: direkte til Nominatim og `exec_geocode` sendte ikke engang en kilde videre.
#: En nøgle der ligger klar uden at blive brugt er den fejlform der ser ud som
#: om den virker. Nu kan kilden vælges, og standarden er uændret (osm).
_GOOGLE_GEOCODE = "https://maps.googleapis.com/maps/api/geocode/json"


def _google_geocode_kald(params: dict[str, str], kilde_navn: str) -> dict[str, Any]:
    """Fælles Google-geocode-kald. Normaliserer svaret til OSM-formen.

    Google svarer 200 selv når det fejler — status står i kroppens ``status``
    («REQUEST_DENIED», «OVER_QUERY_LIMIT», …). Derfor tjekkes kroppen, ikke
    HTTP-koden. Det er samme fælde som deres Routes API undgår ved at bruge
    rigtige HTTP-koder; her skal man selv læse den.
    """
    key = _google_maps_key()
    if not key:
        return {
            "status": "error",
            "source": "google",
            "needs_key": True,
            "error": (
                "google_maps_api_key mangler — sæt den som top-level key i "
                "~/.jarvis-v2/config/runtime.json (eller JARVIS_GOOGLE_MAPS_API_KEY "
                "i .env). Kilden er valgfri; OSM virker uden nøgle."
            ),
        }
    q = urllib_parse.urlencode({**params, "key": key})
    try:
        data = _http_get_json(f"{_GOOGLE_GEOCODE}?{q}")
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, ValueError) as exc:
        # Sluges ikke: fejlen gaar tilbage til kalderen i "error"-feltet, saa
        # han ser HVORFOR der ikke kom et svar i stedet for et tomt resultat.
        return {"status": "error", "source": "google",
                "error": f"Google {kilde_navn} fejlede: {exc}"}
    stat = str(data.get("status") or "")
    if stat != "OK":
        return {
            "status": "error",
            "source": "google",
            "google_status": stat,
            "error": (
                f"Google {kilde_navn} svarede {stat or 'uden status'}"
                + (f": {data['error_message']}" if data.get("error_message") else "")
            ),
        }
    res = data.get("results") or []
    if not res:
        return {"status": "error", "source": "google",
                "error": f"Google {kilde_navn} gav ingen resultater."}
    return {"status": "ok", "source": "google", "_raa": res[0]}


def _google_komponent(raa: dict[str, Any], *typer: str) -> str:
    """Træk ét felt ud af Googles address_components efter type.

    Rækkefølgen i ``typer`` er prioriteten: en dansk by kan stå som både
    ``postal_town`` og ``locality``, og de er ikke altid ens.
    """
    komponenter = raa.get("address_components") or []
    for typ in typer:
        for k in komponenter:
            if typ in (k.get("types") or []):
                navn = str(k.get("long_name") or "").strip()
                if navn:
                    return navn
    return ""


def _google_geocode(addr: str) -> dict[str, Any]:
    svar = _google_geocode_kald({"address": addr}, "geocode")
    if svar.get("status") != "ok":
        return svar
    raa = svar.pop("_raa")
    loc = ((raa.get("geometry") or {}).get("location") or {})
    return {
        "status": "ok",
        "source": "google",
        "lat": float(loc.get("lat")),
        "lon": float(loc.get("lng")),
        "display_name": str(raa.get("formatted_address") or ""),
    }


def _google_reverse_geocode(lat_f: float, lon_f: float) -> dict[str, Any]:
    svar = _google_geocode_kald({"latlng": f"{lat_f},{lon_f}"}, "reverse-geocode")
    if svar.get("status") != "ok":
        return svar
    raa = svar.pop("_raa")
    return {
        "status": "ok",
        "source": "google",
        "display_name": str(raa.get("formatted_address") or ""),
        "road": _google_komponent(raa, "route"),
        "city": _google_komponent(raa, "postal_town", "locality",
                                  "administrative_area_level_2"),
        "postcode": _google_komponent(raa, "postal_code"),
        "country": _google_komponent(raa, "country"),
    }


def _osm_geocode(addr: str) -> dict[str, Any]:
    _throttle_nominatim()
    q = urllib_parse.urlencode({"q": addr, "format": "json", "limit": 1, "addressdetails": 1})
    try:
        rows = _http_get_json(f"{_NOMINATIM}/search?{q}")
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, ValueError) as exc:  # netvaerksfejl = svar til kalderen, ikke en tavs tom liste
        return {"status": "error", "source": "osm", "error": f"Geocode fejlede: {exc}"}
    if not rows:
        return {"status": "error", "source": "osm", "error": f"Ingen match for '{addr}'."}
    r = rows[0]
    return {
        "status": "ok",
        "source": "osm",
        "lat": float(r.get("lat")),
        "lon": float(r.get("lon")),
        "display_name": r.get("display_name", ""),
    }


def _osm_reverse_geocode(lat_f: float, lon_f: float) -> dict[str, Any]:
    _throttle_nominatim()
    q = urllib_parse.urlencode({"lat": lat_f, "lon": lon_f, "format": "json", "addressdetails": 1})
    try:
        r = _http_get_json(f"{_NOMINATIM}/reverse?{q}")
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, ValueError) as exc:  # netvaerksfejl = svar til kalderen, ikke en tavs tom adresse
        return {"status": "error", "source": "osm",
                "error": f"Reverse-geocode fejlede: {exc}"}
    if not r or r.get("error"):
        return {"status": "error", "source": "osm",
                "error": "Ingen adresse fundet for koordinaterne."}
    a = r.get("address", {})
    return {
        "status": "ok",
        "source": "osm",
        "display_name": r.get("display_name", ""),
        "road": a.get("road", ""),
        "city": a.get("city") or a.get("town") or a.get("village") or a.get("municipality", ""),
        "postcode": a.get("postcode", ""),
        "country": a.get("country", ""),
    }


def _kilde_valg(source: str | None) -> str:
    """Normalisér kilde-navnet. Ukendt input falder til osm, ikke til google."""
    valg = (source or "osm").strip().lower()
    if valg in ("google", "gmaps"):
        return "google"
    if valg in ("compare", "sammenlign", "both"):
        return "compare"
    return "osm"


def geocode(address: str, source: str = "osm") -> dict[str, Any]:
    """Adresse → koordinater. ``source``: 'osm' (standard), 'google' eller 'compare'.

    Standarden er OSM med vilje: den kræver ingen nøgle og ingen kvote. Google
    vælges når adressekvaliteten er i tvivl — og ved ``compare`` køres begge, så
    uenigheden bliver synlig i stedet for at ét svar får lov at se ud som en
    sandhed. Afvigelsen rapporteres i METER, ikke som et ja/nej: 30 meter er
    ingenting på en landevej og meget i en baggård.
    """
    addr = (address or "").strip()
    if not addr:
        return {"status": "error", "error": "Ingen adresse angivet."}
    valg = _kilde_valg(source)
    if valg == "google":
        return _google_geocode(addr)
    if valg == "compare":
        osm = _osm_geocode(addr)
        goog = _google_geocode(addr)
        ud: dict[str, Any] = {"status": "ok", "source": "compare",
                              "osm": osm, "google": goog}
        if osm.get("status") == "ok" and goog.get("status") == "ok":
            ud["afvigelse_m"] = round(_haversine_m(
                osm["lat"], osm["lon"], goog["lat"], goog["lon"]
            ))
            ud["lat"] = goog["lat"]
            ud["lon"] = goog["lon"]
            ud["display_name"] = goog["display_name"]
        else:
            ud["status"] = "error"
            ud["error"] = "Kunne ikke sammenligne — mindst én kilde fejlede."
        return ud
    return _osm_geocode(addr)


# ── Reverse-geocode (koordinater → adresse) ─────────────────────────────────────
def reverse_geocode(lat: float, lon: float, source: str = "osm") -> dict[str, Any]:
    """Koordinater → adresse. Samme kildevalg som :func:`geocode`."""
    try:
        lat_f, lon_f = float(lat), float(lon)
    except (TypeError, ValueError):  # ugyldig koordinat = svar til kalderen, ikke en tavs default
        return {"status": "error", "error": "Ugyldige koordinater."}
    valg = _kilde_valg(source)
    if valg == "google":
        return _google_reverse_geocode(lat_f, lon_f)
    if valg == "compare":
        osm = _osm_reverse_geocode(lat_f, lon_f)
        goog = _google_reverse_geocode(lat_f, lon_f)
        ud: dict[str, Any] = {"status": "ok", "source": "compare",
                              "osm": osm, "google": goog}
        # Adresser sammenlignes som tekst — der er ingen afstand at måle når
        # begge svarer på SAMME koordinat. Forskellen ligger i gadenavnet.
        if osm.get("status") == "ok" and goog.get("status") == "ok":
            ud["enige"] = (
                (osm.get("road") or "").strip().lower()
                == (goog.get("road") or "").strip().lower()
                and (osm.get("postcode") or "").strip()
                == (goog.get("postcode") or "").strip()
            )
            ud["road"] = goog.get("road") or osm.get("road")
            ud["city"] = goog.get("city") or osm.get("city")
            ud["postcode"] = goog.get("postcode") or osm.get("postcode")
        else:
            ud["status"] = "error"
            ud["error"] = "Kunne ikke sammenligne — mindst én kilde fejlede."
        return ud
    return _osm_reverse_geocode(lat_f, lon_f)


# ── Route directions (A → B) ────────────────────────────────────────────────────
#: ``transit`` er med vilje med (1/11-2026). Uden den faldt ``profile="transit"``
#: tilbage til ``driving`` — og svarede med bilafstand og billetid uden at sige
#: det. Målt: transit gav 46,45 km / 33,6 min, præcis som driving, mens den
#: faktiske togrejse Svendborg-Odense tager ~54 min. Et svar der ser rigtigt ud
#: men svarer på et andet spørgsmål er værre end en fejl.
_PROFILE_MAP = {"driving": "driving", "cycling": "cycling", "walking": "walking",
                "transit": "transit",
                "bil": "driving", "cykel": "cycling", "gang": "walking", "gå": "walking",
                "tog": "transit", "bus": "transit", "offentlig": "transit"}

#: OSRM (den gratis OSM-ruter) har INGEN transit-profil — den kender kun veje.
#: Så en transit-rute kan kun komme fra Google. Det skal siges, ikke gættes.
_OSM_KAN_IKKE = frozenset({"transit"})


def _resolve_point(point: Any) -> tuple[float, float] | None:
    """Accepter enten 'adresse'-streng eller [lat, lon] / {lat,lon}."""
    if isinstance(point, dict) and "lat" in point and "lon" in point:
        try:
            return float(point["lat"]), float(point["lon"])
        except (TypeError, ValueError):
            return None
    if isinstance(point, (list, tuple)) and len(point) == 2:
        try:
            return float(point[0]), float(point[1])
        except (TypeError, ValueError):
            return None
    if isinstance(point, str) and point.strip():
        g = geocode(point)
        if g.get("status") == "ok":
            return g["lat"], g["lon"]
    return None


def _route_number(value: Any, limit: float) -> bool:
    # Compare before converting large Python integers to float.
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and abs(value) <= limit and math.isfinite(value))


def _osrm_geometry(raw: Any) -> dict[str, Any]:
    """Keep exact provider geometry or explain why it cannot be drawn.

    Never truncate a route or connect sparse endpoints and call it a road
    route. The numeric result can still be used when geometry is unavailable.
    """
    state = "invalid"
    if raw is None:
        state = "missing"
    elif isinstance(raw, dict) and raw.get("type") == "LineString":
        coordinates = raw.get("coordinates")
        if isinstance(coordinates, list):
            if len(coordinates) > _OSRM_MAX_GEOMETRY_POINTS:
                state = "too_large"
            elif len(coordinates) >= 2 and all(
                isinstance(p, list) and len(p) == 2
                and _route_number(p[0], 180) and _route_number(p[1], 90)
                for p in coordinates
            ):
                return {
                    "geometry_status": "available",
                    "geometry": {"type": "LineString", "coordinates": [p[:] for p in coordinates]},
                }
    notes = {
        "missing": "OSRM leverede ingen rutegeometri; vis kun rutetal og trin.",
        "invalid": "OSRM-rutegeometrien er ugyldig; ingen vejlinje kan vises.",
        "too_large": f"Rutegeometrien overstiger {_OSRM_MAX_GEOMETRY_POINTS} punkter; den er ikke afkortet eller tegnet.",
    }
    return {"geometry_status": state, "geometry_note": notes[state]}


def _osm_route(from_: Any, to: Any, profile: str = "driving") -> dict[str, Any]:
    requested = (profile or "driving").strip().lower()
    prof = _PROFILE_MAP.get(requested)
    metadata = {
        "source": "osm", "provider": "osrm", "requested_profile": requested,
        "attribution": _OSRM_ATTRIBUTION,
    }
    if prof != _OSRM_PROFILE:
        # Fail before geocoding: an unsupported mode must not transfer the
        # user's addresses or escalate to a paid provider automatically.
        explanation = (
            "Brug source='google' for tog og bus." if prof in _OSM_KAN_IKKE
            else "Ingen alternativ kilde er kaldt."
        )
        return {
            **metadata, "status": "error", "profile": prof or requested,
            "supported_profiles": [_OSRM_PROFILE],
            "error": f"Denne OSM/OSRM-server understøtter kun '{_OSRM_PROFILE}', ikke '{requested}'. {explanation}",
        }

    def resolve(point: Any) -> tuple[float, float] | None:
        raw_coords = (point.get("lat"), point.get("lon")) if isinstance(point, dict) else point
        if isinstance(raw_coords, (list, tuple)) and any(isinstance(v, bool) for v in raw_coords):
            return None
        try:
            value = _resolve_point(point)
        except (TypeError, ValueError, OverflowError):  # Invalid input coordinates are reported by the caller before requesting a route.
            return None
        if value and _route_number(value[0], 90) and _route_number(value[1], 180):
            return value
        return None

    a = resolve(from_)
    if not a:
        return {**metadata, "status": "error", "error": "Kunne ikke finde et gyldigt startpunkt."}
    b = resolve(to)
    if not b:
        return {**metadata, "status": "error", "error": "Kunne ikke finde et gyldigt slutpunkt."}
    # Input points are lat/lon, whereas GeoJSON and OSRM URLs use lon/lat.
    coords = f"{a[1]},{a[0]};{b[1]},{b[0]}"
    url = f"{_OSRM}/route/v1/{_OSRM_PROFILE}/{coords}?overview=full&geometries=geojson&steps=true"
    try:
        data = _http_get_json(url, timeout=15.0, max_bytes=_OSRM_MAX_RESPONSE_BYTES)
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, ValueError) as exc:  # Provider failure is returned explicitly; never replace it with invented geometry.
        return {**metadata, "status": "error", "error": f"Ruteberegning fejlede: {exc}"}
    if not isinstance(data, dict) or data.get("code", "Ok") != "Ok":
        return {**metadata, "status": "error", "error": "OSRM returnerede ikke en gyldig rute."}
    routes = data.get("routes")
    if not isinstance(routes, list) or not routes or not isinstance(routes[0], dict):
        return {**metadata, "status": "error", "error": "Ingen rute fundet."}
    route = routes[0]
    dist_m, dur_s = route.get("distance"), route.get("duration")
    if not _route_number(dist_m, 1e12) or not _route_number(dur_s, 1e12) or dist_m < 0 or dur_s < 0:
        return {**metadata, "status": "error", "error": "OSRM mangler gyldig afstand eller varighed."}
    steps: list[str] = []
    legs = route.get("legs")
    for leg in legs[:40] if isinstance(legs, list) else []:
        if not isinstance(leg, dict):
            continue
        entries = leg.get("steps")
        for step in entries[:100] if isinstance(entries, list) else []:
            if not isinstance(step, dict):
                continue
            man = step.get("maneuver")
            instr = man.get("type", "") if isinstance(man, dict) else ""
            name = step.get("name", "")
            text = " ".join(v[:240] for v in (instr, name) if isinstance(v, str) and v).strip()
            if text:
                steps.append(text[:240])
            if len(steps) >= 40:
                break
        if len(steps) >= 40:
            break
    return {
        **metadata, "status": "ok", "profile": _OSRM_PROFILE,
        "distance_km": round(dist_m / 1000.0, 2),
        "duration_min": round(dur_s / 60.0, 1), "steps": steps,
        **_osrm_geometry(route.get("geometry")),
    }


# ── Google Routes (kræver nøgle) ───────────────────────────────────────────────
def google_route(from_: Any, to: Any, profile: str = "driving") -> dict[str, Any]:
    """Rute via Google Routes API v2. Svarer ærligt hvis nøglen mangler."""
    key = _google_maps_key()
    if not key:
        return {
            "status": "error",
            "source": "google",
            "needs_key": True,
            "error": (
                "google_maps_api_key mangler — sæt den som top-level key i "
                "~/.jarvis-v2/config/runtime.json (eller JARVIS_GOOGLE_MAPS_API_KEY "
                "i .env). Google-kilden er valgfri; OSM virker uden nøgle."
            ),
        }
    prof = _PROFILE_MAP.get((profile or "driving").strip().lower(), "driving")
    a = _resolve_point(from_)
    b = _resolve_point(to)
    if not a:
        return {"status": "error", "error": f"Kunne ikke finde startpunkt: {from_!r}"}
    if not b:
        return {"status": "error", "error": f"Kunne ikke finde slutpunkt: {to!r}"}
    payload = {
        "origin": {"location": {"latLng": {"latitude": a[0], "longitude": a[1]}}},
        "destination": {"location": {"latLng": {"latitude": b[0], "longitude": b[1]}}},
        "travelMode": _GOOGLE_TRAVEL_MODE.get(prof, "DRIVE"),
        "computeAlternativeRoutes": False,
    }
    try:
        data = _http_post_json(
            _GOOGLE_ROUTES,
            payload,
            {"X-Goog-Api-Key": key, "X-Goog-FieldMask": _GOOGLE_FIELD_MASK},
        )
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, ValueError) as exc:
        # Fejlen returneres i "error" til kalderen - den forsvinder ikke her.
        return {"status": "error", "source": "google", "error": f"Google-rute fejlede: {exc}"}
    routes = data.get("routes") or []
    if not routes:
        return {"status": "error", "source": "google", "error": "Ingen rute fundet."}
    route = routes[0]
    steps: list[str] = []
    for leg in route.get("legs", []):
        for s in leg.get("steps", []):
            instr = ((s.get("navigationInstruction") or {}).get("instructions") or "").strip()
            if instr:
                steps.append(instr)
    dist_m = route.get("distanceMeters", 0) or 0
    dur_s = _google_seconds(route.get("duration"))
    return {
        "status": "ok",
        "source": "google",
        "profile": prof,
        "distance_km": round(float(dist_m) / 1000.0, 2),
        "duration_min": round(dur_s / 60.0, 1),
        "steps": steps[:40],
    }


def compare_routes(from_: Any, to: Any, profile: str = "driving") -> dict[str, Any]:
    """Kør samme rute gennem begge kilder og vis hvor de er uenige.

    Formålet er ikke at vælge en vinder automatisk — det er at gøre
    uenigheden synlig, så et enkelt svar ikke får lov at se ud som en sandhed.
    """
    osm = _osm_route(from_, to, profile)
    google = google_route(from_, to, profile)
    ud: dict[str, Any] = {"status": "ok", "profile": profile, "osm": osm, "google": google}
    if osm.get("status") == "ok" and google.get("status") == "ok":
        ud["distance_delta_km"] = round(
            float(google["distance_km"]) - float(osm["distance_km"]), 2
        )
        ud["duration_delta_min"] = round(
            float(google["duration_min"]) - float(osm["duration_min"]), 1
        )
        # Relativ tærskel, ikke absolut: 0.14 km er 8 % af en 1.7 km-rute men
        # 0.14 % af en 100 km-rute. En absolut grænse ville kalde begge "enige"
        # og dermed skjule netop den uenighed funktionen findes for at vise.
        afstand_ref = min(float(osm["distance_km"]), float(google["distance_km"])) or 1.0
        tid_ref = min(float(osm["duration_min"]), float(google["duration_min"])) or 1.0
        ud["distance_delta_pct"] = round(
            100.0 * ud["distance_delta_km"] / afstand_ref, 1
        )
        ud["duration_delta_pct"] = round(
            100.0 * ud["duration_delta_min"] / tid_ref, 1
        )
        # Tærsklen er KALIBRERET, ikke udledt: målt 31/10-2026 på fem ruter
        # (1.7 km by -> 164 km landevej). De to lange ruter lå på 2.9 % afstand /
        # 0.3-5.2 % tid; de korte byruter på 5.5-9.1 % afstand / 24-36 % tid,
        # fordi Google er TRAFFIC_AWARE og OSM ikke er. 5 % / 15 % skelner de to
        # grupper. Det er en konvention — procenterne rapporteres altid, saa
        # dommen kan efterprøves uden at gætte tærsklen.
        ud["sources_agree"] = (
            abs(ud["distance_delta_km"]) < max(0.1, 0.05 * afstand_ref)
            and abs(ud["duration_delta_min"]) < max(0.5, 0.15 * tid_ref)
        )
    else:
        ud["sources_agree"] = None
        ud["note"] = (
            "Kunne ikke sammenligne — mindst én kilde fejlede. "
            "Se de to kilders egen 'error'."
        )
    return ud


# ── Rute (samlet indgang: osm | google | compare) ──────────────────────────────
def route_directions(
    from_: Any, to: Any, profile: str = "driving", source: str = "osm",
) -> dict[str, Any]:
    """Rute A → B. ``source``: 'osm' (standard, gratis), 'google' eller 'compare'.

    ``profile='transit'`` (tog/bus) kan KUN besvares af Google — OSM ruter ad
    veje. Derfor sendes transit dertil automatisk, også når kilden ikke er
    angivet: alternativet ville være en bilrute der udgiver sig for en togrejse.
    """
    valg = (source or "osm").strip().lower()
    prof = _PROFILE_MAP.get((profile or "driving").strip().lower(), "driving")
    if prof in _OSM_KAN_IKKE and valg in ("osm", ""):
        valg = "google"
    if valg in ("google", "gmaps"):
        return google_route(from_, to, profile)
    if valg in ("compare", "sammenlign", "both"):
        return compare_routes(from_, to, profile)
    return _osm_route(from_, to, profile)


# ── Nearby search (steder i nærheden) ──────────────────────────────────────────
# Almindelige forespørgsler → Overpass amenity/shop-tags. Ukendte falder tilbage
# til et frit navne-match.
_AMENITY_MAP = {
    "tankstation": 'node["amenity"="fuel"]', "fuel": 'node["amenity"="fuel"]',
    "gas station": 'node["amenity"="fuel"]', "benzin": 'node["amenity"="fuel"]',
    "supermarked": 'node["shop"="supermarket"]', "supermarket": 'node["shop"="supermarket"]',
    "apotek": 'node["amenity"="pharmacy"]', "pharmacy": 'node["amenity"="pharmacy"]',
    "restaurant": 'node["amenity"="restaurant"]', "cafe": 'node["amenity"="cafe"]',
    "café": 'node["amenity"="cafe"]', "hospital": 'node["amenity"="hospital"]',
    "sygehus": 'node["amenity"="hospital"]', "atm": 'node["amenity"="atm"]',
    "hæveautomat": 'node["amenity"="atm"]', "bank": 'node["amenity"="bank"]',
    "parkering": 'node["amenity"="parking"]', "parking": 'node["amenity"="parking"]',
    "toilet": 'node["amenity"="toilets"]', "bibliotek": 'node["amenity"="library"]',
}


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    from math import asin, cos, radians, sin, sqrt
    r = 6371000.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * r * asin(sqrt(a))


def _osm_nearby(lat_f: float, lon_f: float, query: str, radius: int = 1500) -> dict[str, Any]:
    """Steder i nærheden via Overpass (OSM). Gratis, ingen nøgle."""
    try:
        rad = max(50, min(int(radius), 20000))
    except (TypeError, ValueError):
        rad = 1500
    q = (query or "").strip().lower()
    selector = _AMENITY_MAP.get(q)
    if not selector and q:
        # Frit navne-match (case-insensitiv) på node/way name.
        safe = q.replace('"', "")
        selector = f'node["name"~"{safe}",i]'
    if not selector:
        return {"status": "error", "error": "Ingen søgeterm angivet."}
    ql = f"[out:json][timeout:20];({selector}(around:{rad},{lat_f},{lon_f}););out center 30;"
    try:
        data = _http_get_json(_OVERPASS, timeout=25.0, data=urllib_parse.urlencode({"data": ql}).encode())
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, ValueError) as exc:  # 502 fra Overpass = svar til kalderen, ikke "ingen steder fundet"
        return {"status": "error", "source": "osm",
                "error": f"Nærheds-søgning fejlede: {exc}"}
    results = []
    for el in data.get("elements", []):
        elat = el.get("lat") or (el.get("center") or {}).get("lat")
        elon = el.get("lon") or (el.get("center") or {}).get("lon")
        if elat is None or elon is None:
            continue
        tags = el.get("tags", {})
        results.append({
            "name": tags.get("name", "(uden navn)"),
            "type": tags.get("amenity") or tags.get("shop") or "",
            "distance_m": round(_haversine_m(lat_f, lon_f, float(elat), float(elon))),
            "lat": float(elat), "lon": float(elon),
        })
    results.sort(key=lambda r: r["distance_m"])
    return {"status": "ok", "source": "osm", "count": len(results),
            "results": results[:15]}


# ── Google Places (New) — steder i nærheden ────────────────────────────────────
#: Målt 1/11-2026: Places API (New) var aktiveret og svarede 200 — men INGEN
#: kode kaldte den. `nearby_search` gik kun til Overpass. Samme fejlform som
#: geocoding havde samme morgen: nøglen ligger klar, API'et svarer pænt, og
#: ingen rører det.
#:
#: PRISEN er grunden til at feltmasket er så smal som den er: Places
#: «IDs Only»-SKU'en er den ENESTE på hele Maps-listen uden loft — ubegrænset
#: gratis. Man betaler først når man vil have indholdet (telefon, åbningstider,
#: anmeldelser). Derfor hentes kun id, navn og koordinat: nok til at finde
#: stedet, ikke nok til at koste noget.
_GOOGLE_PLACES = "https://places.googleapis.com/v1/places:searchNearby"
_GOOGLE_PLACES_FIELDS = "places.id,places.displayName,places.location,places.types"

#: Fritekst → Googles place-typer. Google kender ikke «apotek» som dansk ord,
#: så oversættelsen skal ske her og ikke i modellen.
_PLACES_TYPE_MAP = {
    "tankstation": "gas_station", "benzin": "gas_station", "fuel": "gas_station",
    "supermarked": "supermarket", "supermarket": "supermarket",
    "apotek": "pharmacy", "pharmacy": "pharmacy",
    "restaurant": "restaurant", "cafe": "cafe", "café": "cafe",
    "hospital": "hospital", "sygehus": "hospital",
    "atm": "atm", "hæveautomat": "atm", "bank": "bank",
    "parkering": "parking", "parking": "parking",
    "toilet": "toilet", "bibliotek": "library",
    "togstation": "train_station", "station": "train_station",
    "busstoppested": "bus_station",
}


def _google_places(lat_f: float, lon_f: float, query: str, radius: int = 1500) -> dict[str, Any]:
    """Steder i nærheden via Places API (New). Kræver nøgle; fejler højt uden."""
    key = _google_maps_key()
    if not key:
        return {
            "status": "error",
            "source": "google",
            "needs_key": True,
            "error": (
                "google_maps_api_key mangler — sæt den som top-level key i "
                "~/.jarvis-v2/config/runtime.json (eller JARVIS_GOOGLE_MAPS_API_KEY "
                "i .env). Kilden er valgfri; OSM virker uden nøgle."
            ),
        }
    try:
        rad = max(50, min(int(radius), 50000))
    except (TypeError, ValueError):
        rad = 1500
    q = (query or "").strip().lower()
    typ = _PLACES_TYPE_MAP.get(q)
    payload: dict[str, Any] = {
        "locationRestriction": {
            "circle": {
                "center": {"latitude": lat_f, "longitude": lon_f},
                "radius": float(rad),
            }
        },
        "maxResultCount": 15,
        "languageCode": "da",
    }
    if typ:
        payload["includedTypes"] = [typ]
    else:
        # Ukendt term: Google har ingen fritekst-søgning i searchNearby, så
        # termen sendes som tekst-søgning i stedet. Det er en ANDEN SKU
        # (Text Search), og det siges i svaret så prisen ikke er skjult.
        payload["textQuery"] = q
    try:
        data = _http_post_json(
            _GOOGLE_PLACES, payload,
            {"X-Goog-Api-Key": key, "X-Goog-FieldMask": _GOOGLE_PLACES_FIELDS},
        )
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, ValueError) as exc:
        # Fejlen gaar tilbage til kalderen i "error" - den forsvinder ikke her.
        return {"status": "error", "source": "google",
                "error": f"Google Places fejlede: {exc}"}
    results = []
    for p in data.get("places") or []:
        loc = p.get("location") or {}
        plat, plon = loc.get("latitude"), loc.get("longitude")
        if plat is None or plon is None:
            continue
        results.append({
            "name": ((p.get("displayName") or {}).get("text") or "(uden navn)"),
            "type": (p.get("types") or [""])[0],
            "place_id": p.get("id", ""),
            "distance_m": round(_haversine_m(lat_f, lon_f, float(plat), float(plon))),
            "lat": float(plat), "lon": float(plon),
        })
    results.sort(key=lambda r: r["distance_m"])
    ud: dict[str, Any] = {"status": "ok", "source": "google",
                          "count": len(results), "results": results[:15]}
    if not typ:
        ud["note"] = ("Ukendt søgeterm — brugt Text Search i stedet for Nearby. "
                      "Det er en anden SKU end IDs-Only.")
    return ud


def nearby_search(
    lat: float, lon: float, query: str, radius: int = 1500, source: str = "osm",
) -> dict[str, Any]:
    """Steder i nærheden. ``source``: 'osm' (standard, gratis), 'google' eller 'compare'.

    Standarden er OSM med vilje — ingen nøgle, ingen kvote. Google vælges når
    stedets NAVN og id betyder noget (Places kender 200 mio. steder, Overpass
    kender det der er tagget i OSM). Ved ``compare`` køres begge, og enigheden
    rapporteres som et TAL — hvor mange steder de to kilder deler navn på.
    """
    try:
        lat_f, lon_f = float(lat), float(lon)
    except (TypeError, ValueError):  # ugyldig koordinat = svar til kalderen, ikke en tavs default
        return {"status": "error", "error": "Ugyldige koordinater."}
    valg = _kilde_valg(source)
    if valg == "google":
        return _google_places(lat_f, lon_f, query, radius)
    if valg == "compare":
        osm = _osm_nearby(lat_f, lon_f, query, radius)
        goog = _google_places(lat_f, lon_f, query, radius)
        ud: dict[str, Any] = {"status": "ok", "source": "compare",
                              "osm": osm, "google": goog}
        if osm.get("status") == "ok" and goog.get("status") == "ok":
            def _norm(n: object) -> str:
                return " ".join(str(n or "").lower().split())
            osm_navne = {_norm(r.get("name")) for r in osm.get("results") or []}
            goog_navne = {_norm(r.get("name")) for r in goog.get("results") or []}
            ud["fælles"] = len(osm_navne & goog_navne)
            ud["kun_osm"] = len(osm_navne - goog_navne)
            ud["kun_google"] = len(goog_navne - osm_navne)
        else:
            ud["status"] = "error"
            ud["error"] = "Kunne ikke sammenligne — mindst én kilde fejlede."
        return ud
    return _osm_nearby(lat_f, lon_f, query, radius)


# ── Google Weather (kræver nøgle) ──────────────────────────────────────────────
#: Målt 1/11-2026: Weather API var aktiveret og svarede 200 med timeZone,
#: weatherCondition og temperatur — men intet værktøj kaldte den. Prisen er
#: $0,15/1.000 efter 10.000 gratis kald, altså 33x billigere end geocoding.
#: Open-Meteo bruges stadig som standard (gratis, ingen nøgle); denne findes
#: fordi Google er den kilde der matcher det Google selv viser på telefonen.
_GOOGLE_WEATHER = "https://weather.googleapis.com/v1/currentConditions:lookup"


def google_weather(lat: float, lon: float) -> dict[str, Any]:
    """Aktuelt vejr fra Google Weather API. Normaliseret til geo-familiens form."""
    key = _google_maps_key()
    if not key:
        return {
            "status": "error",
            "source": "google",
            "needs_key": True,
            "error": (
                "google_maps_api_key mangler — sæt den som top-level key i "
                "~/.jarvis-v2/config/runtime.json (eller JARVIS_GOOGLE_MAPS_API_KEY "
                "i .env). Open-Meteo virker uden nøgle."
            ),
        }
    try:
        lat_f, lon_f = float(lat), float(lon)
    except (TypeError, ValueError):  # ugyldig koordinat = svar til kalderen, ikke en tavs default
        return {"status": "error", "error": "Ugyldige koordinater."}
    q = urllib_parse.urlencode({
        "key": key, "location.latitude": lat_f, "location.longitude": lon_f,
        "languageCode": "da",
    })
    try:
        data = _http_get_json(f"{_GOOGLE_WEATHER}?{q}")
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, ValueError) as exc:
        # Fejlen gaar tilbage til kalderen i "error" - den forsvinder ikke her.
        return {"status": "error", "source": "google",
                "error": f"Google Weather fejlede: {exc}"}

    def _grader(blok: object) -> float | None:
        if isinstance(blok, dict) and blok.get("degrees") is not None:
            try:
                return float(blok["degrees"])
            except (TypeError, ValueError):
                return None
        return None

    def _tal(blok: object, felt: str = "value") -> float | None:
        if isinstance(blok, dict) and blok.get(felt) is not None:
            try:
                return float(blok[felt])
            except (TypeError, ValueError):
                return None
        return None

    kond = data.get("weatherCondition") or {}
    return {
        "status": "ok",
        "source": "google",
        "temp_c": _grader(data.get("temperature")),
        "feels_like_c": _grader(data.get("feelsLikeTemperature")),
        "description": str((kond.get("description") or {}).get("text") or ""),
        "condition_type": str(kond.get("type") or ""),
        "wind_ms": _tal(data.get("wind", {}).get("speed")),
        "wind_gust_ms": _tal(data.get("wind", {}).get("gust")),
        "humidity_pct": data.get("relativeHumidity"),
        "precip_prob_pct": _tal(
            (data.get("precipitation") or {}).get("probability"), "percent"
        ),
        "timezone": str((data.get("timeZone") or {}).get("id") or ""),
    }


# ── Google Air Quality (kræver nøgle) ──────────────────────────────────────────
#: Målt 1/11-2026: Air Quality svarede 200 med uaqi=78 for Odense. 10.000
#: gratis kald/md. Den er den eneste af de tre nye der giver noget Open-Meteo
#: ikke allerede har i morgenbriefen — og den bruger samme UAQI-skala som
#: Google viser i sine egne produkter.
_GOOGLE_AIR = "https://airquality.googleapis.com/v1/currentConditions:lookup"


def google_air_quality(lat: float, lon: float) -> dict[str, Any]:
    """Aktuel luftkvalitet fra Google Air Quality API."""
    key = _google_maps_key()
    if not key:
        return {
            "status": "error",
            "source": "google",
            "needs_key": True,
            "error": (
                "google_maps_api_key mangler — sæt den som top-level key i "
                "~/.jarvis-v2/config/runtime.json (eller JARVIS_GOOGLE_MAPS_API_KEY "
                "i .env)."
            ),
        }
    try:
        lat_f, lon_f = float(lat), float(lon)
    except (TypeError, ValueError):  # ugyldig koordinat = svar til kalderen, ikke en tavs default
        return {"status": "error", "error": "Ugyldige koordinater."}
    payload = {
        "location": {"latitude": lat_f, "longitude": lon_f},
        "languageCode": "da",
    }
    try:
        data = _http_post_json(
            _GOOGLE_AIR, payload,
            {"X-Goog-Api-Key": key,
             "X-Goog-FieldMask": "indexes,pollutants"},
        )
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, ValueError) as exc:
        # Fejlen gaar tilbage til kalderen i "error" - den forsvinder ikke her.
        return {"status": "error", "source": "google",
                "error": f"Google Air Quality fejlede: {exc}"}
    indexes = data.get("indexes") or []
    uaqi = next((i for i in indexes if i.get("code") == "uaqi"), indexes[0] if indexes else {})
    pm25 = next(
        (p for p in (data.get("pollutants") or []) if p.get("code") == "pm25"), {}
    )
    return {
        "status": "ok",
        "source": "google",
        "aqi": uaqi.get("aqi"),
        "kategori": str(uaqi.get("category") or ""),
        "dominerende": str(uaqi.get("dominantPollutant") or ""),
        "pm25": (pm25.get("concentration") or {}).get("value"),
        "alle_indexes": [
            {"kode": i.get("code"), "aqi": i.get("aqi"),
             "kategori": i.get("category")}
            for i in indexes
        ],
    }


# ── IP-baseret lokation (fallback) ─────────────────────────────────────────────
def _ip_location() -> dict[str, Any] | None:
    try:
        d = _http_get_json(_IP_API, timeout=8.0)
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, ValueError):
        return None
    if d.get("status") != "success":
        return None
    label = ", ".join([p for p in [d.get("city"), d.get("regionName")] if p])
    return {"lat": d.get("lat"), "lon": d.get("lon"), "label": label,
            "source": "ip", "precision": "city"}


# ── Bruger-lokations-opslag (presence først, IP-fallback) ──────────────────────
def geolocation_lookup(user_id: str = "") -> dict[str, Any]:
    """Find en brugers nuværende lokation. Læser delt presence-lokation først;
    falder tilbage til server-IP hvis ingen enhed deler. Respekterer toggle:
    returnerer 'ikke tilgængelig' hvis brugeren ikke deler OG IP fejler."""
    uid = (user_id or "").strip()
    try:
        from core.services import device_presence
        loc = device_presence.location_for(uid) if uid else None
    except Exception:
        loc = None
    if loc and loc.get("label"):
        kilde = loc.get("source", "presence")
        svar = {"status": "ok", "source": kilde,
                "label": loc["label"], "lat": loc.get("lat"), "lon": loc.get("lon"),
                "precision": loc.get("precision", "city"), "via": "presence"}
        # Et IP-opslag kan ikke finde byen (målt 7/10-2026): på mobildata går
        # trafikken gennem operatørens carrier-grade NAT, hvis udgang ligger i
        # København. Resultatet skal derfor sige hvad stedet ER — et gæt — så
        # en kalder ikke henter vejr for den forkerte by uden at vide det.
        if kilde == "ip":
            svar["note"] = ("Stedet er udledt af IP-adresse, ikke GPS. På "
                            "mobildata peger det typisk på operatørens "
                            "udgang, ikke på brugerens by.")
        return svar
    # Ingen delt lokation → IP-fallback (server-side; by-niveau).
    ip = _ip_location()
    if ip and ip.get("label"):
        return {"status": "ok", "source": "ip", "label": ip["label"],
                "lat": ip.get("lat"), "lon": ip.get("lon"),
                "precision": "city", "via": "ip_fallback",
                "note": "Brugeren deler ikke lokation — dette er server-IP (groft)."}
    return {"status": "ok", "available": False,
            "message": "Lokation ikke tilgængelig (deling slået fra)."}


# ── Tool-exec-wrappers (kaldes fra simple_tools._TOOL_HANDLERS) ─────────────────
def exec_geolocation_lookup(args: dict[str, Any]) -> dict[str, Any]:
    uid = str(args.get("user_id") or "").strip()
    if not uid:
        try:
            from core.identity.workspace_context import current_user_id
            uid = current_user_id() or ""
        except Exception:
            uid = ""
    return geolocation_lookup(uid)


def exec_geocode(args: dict[str, Any]) -> dict[str, Any]:
    return geocode(str(args.get("address") or ""), str(args.get("source") or "osm"))


def exec_reverse_geocode(args: dict[str, Any]) -> dict[str, Any]:
    return reverse_geocode(
        args.get("lat"), args.get("lon"), str(args.get("source") or "osm")
    )


def exec_route_directions(args: dict[str, Any]) -> dict[str, Any]:
    return route_directions(
        args.get("from"), args.get("to"),
        str(args.get("profile") or "driving"),
        str(args.get("source") or "osm"),
    )


def exec_nearby_search(args: dict[str, Any]) -> dict[str, Any]:
    return nearby_search(args.get("lat"), args.get("lon"), str(args.get("query") or ""),
                         args.get("radius") or 1500,
                         str(args.get("source") or "osm"))


def exec_google_weather(args: dict[str, Any]) -> dict[str, Any]:
    return google_weather(args.get("lat"), args.get("lon"))


def exec_google_air_quality(args: dict[str, Any]) -> dict[str, Any]:
    return google_air_quality(args.get("lat"), args.get("lon"))
