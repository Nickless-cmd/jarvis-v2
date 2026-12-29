"""Gmail-connector — API-klient + tool-handlers (vertical: search + list).

Bruger BRUGERENS egen Google-token fra oauth_store (get_fresh_token → auto-refresh).
Google-pakken deler ÉN OAuth (provider="google"), så tokenet hentes under "google".
Intet token / manglende scope → {"status":"error","error":"gmail_not_connected"}.

`send_message` er bygget men IKKE registreret som tool endnu — afsendelse af mail
på brugerens vegne kræver approval-flow (følger separat). Kun læse-tools er live.
"""
from __future__ import annotations

from core.services.oauth_store import get_fresh_token

_API = "https://gmail.googleapis.com/gmail/v1/users/me"
_PROVIDER = "google"

GMAIL_CONNECTOR_TOOL_DEFINITIONS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "gmail_search",
            "description": (
                "Søg i brugerens Gmail via deres EGEN forbundne Google-konto (connector). "
                "Bruger Gmail-søgesyntaks (fx 'from:bank is:unread newer_than:7d'). "
                "Kræver at brugeren har forbundet Gmail i Marketplace. Returnerer "
                "afsender/emne/uddrag/dato — ikke fuld brødtekst."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Gmail-søgeudtryk, fx 'is:unread from:chef'"},
                    "max_results": {"type": "integer", "description": "Maks antal mails (1-25, standard 10)"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gmail_send",
            "description": (
                "Send en mail på brugerens vegne via deres EGEN forbundne Gmail. "
                "KRÆVER brugerens godkendelse (approval-kort) før afsendelse — kald bare "
                "værktøjet direkte, runtime håndterer godkendelsen. Kræver forbundet Gmail. "
                "En identisk mail (samme til, emne og tekst) der allerede er sendt inden "
                "for 10 minutter afvises med 'already_sent' — det er et værn mod dubletter, "
                "ikke en fejl. Skal den bevidst gentages, sæt allow_resend=true."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "Modtagerens email-adresse"},
                    "subject": {"type": "string", "description": "Emnelinje"},
                    "body": {"type": "string", "description": "Mailens tekst (ren tekst)"},
                    "allow_resend": {
                        "type": "boolean",
                        "description": (
                            "Send alligevel selv om en identisk mail gik ud inden for "
                            "10 minutter. Kun når gentagelsen er en bevidst beslutning."
                        ),
                    },
                },
                "required": ["to", "subject", "body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gmail_modify",
            "description": (
                "Flyt, arkivér eller gendan EKSPLICITTE Gmail-beskeder via deres EGEN "
                "forbundne konto. Kræver message-id'er fra gmail_search/gmail_list — "
                "der er ingen søgestreng, så bred oprydning kræver at id'erne først er "
                "listet. dry_run er sand som standard og ændrer intet; kald igen med "
                "dry_run=false for at udføre. Maks 500 id'er pr. kald."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "message_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Liste af Gmail message-id'er (fra gmail_search)",
                    },
                    "action": {
                        "type": "string",
                        "enum": ["trash", "archive", "untrash"],
                        "description": "trash = Papirkurv, archive = fjern fra indbakke, untrash = tilbage",
                    },
                    "dry_run": {
                        "type": "boolean",
                        "description": "Sand = vis kun hvad der ville ske (standard). Falsk = udfør.",
                    },
                },
                "required": ["message_ids"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gmail_list",
            "description": (
                "List de nyeste mails i brugerens Gmail-indbakke via deres EGEN forbundne "
                "Google-konto (connector). Kræver forbundet Gmail i Marketplace."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "max_results": {"type": "integer", "description": "Maks antal mails (1-25, standard 10)"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gmail_get",
            "description": (
                "Læs HELE brødteksten i én Gmail-besked via brugerens EGEN forbundne konto. "
                "gmail_search/gmail_list returnerer kun et uddrag (snippet) — brug denne når "
                "svaret afhænger af hvad der faktisk står i mailen. Tager et message-id fra "
                "gmail_search/gmail_list. Foretrækker text/plain og falder tilbage til "
                "text/html (rå) hvis der ikke findes ren tekst."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "message_id": {
                        "type": "string",
                        "description": "Gmail message-id (fra gmail_search eller gmail_list)",
                    },
                },
                "required": ["message_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gmail_filter_list",
            "description": (
                "List de filtre der findes på brugerens EGEN Gmail-konto. Et filter "
                "er en varig regel: den rammer både eksisterende og fremtidige mails "
                "fra samme afsender. Brug denne FØR du opretter et nyt, så du ikke "
                "laver dubletter af en regel der allerede findes."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gmail_filter_create",
            "description": (
                "Opret et VARIGT filter på brugerens EGEN Gmail-konto. Bruges når en "
                "afsender bliver ved med at sende uønsket mail: et filter rammer dem "
                "der kommer i morgen, hvor gmail_modify kun flytter dem der allerede "
                "er kommet. Angiv mindst ét kriterium (fx from) og en handling "
                "(arkivér = removeLabelIds ['INBOX'], eller tilføj en label). "
                "dry_run er sand som standard og opretter intet — kald igen med "
                "dry_run=false for at udføre. Videresendelse kan IKKE sættes: en "
                "forward-regel kan lække hele postkassen, så den kræver en bevidst "
                "udvidelse af værktøjet."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "criteria": {
                        "type": "object",
                        "description": (
                            "Hvad filteret matcher. Felter: from, to, subject, query "
                            "(Gmail-søgesyntaks), negatedQuery, hasAttachment, "
                            "excludeChats, size, sizeComparison. Mindst ét påkrævet."
                        ),
                    },
                    "action": {
                        "type": "object",
                        "description": (
                            "Hvad der sker med matchende mails. Felter: addLabelIds "
                            "(liste af label-id'er, fx ['STARRED']) og removeLabelIds "
                            "(fx ['INBOX'] for at arkivere)."
                        ),
                    },
                    "dry_run": {
                        "type": "boolean",
                        "description": "Sand = vis kun hvad der ville blive oprettet (standard). Falsk = opret.",
                    },
                },
                "required": ["criteria", "action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gmail_filter_delete",
            "description": (
                "Slet et filter på brugerens EGEN Gmail-konto via dets id (fra "
                "gmail_filter_list). Sletningen påvirker kun FREMTIDIGE mails — "
                "mails filteret allerede har flyttet bliver hvor de er. dry_run er "
                "sand som standard; kald igen med dry_run=false for at slette."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filter_id": {
                        "type": "string",
                        "description": "Filterets id (fra gmail_filter_list)",
                    },
                    "dry_run": {
                        "type": "boolean",
                        "description": "Sand = vis kun hvad der ville ske (standard). Falsk = slet.",
                    },
                },
                "required": ["filter_id"],
            },
        },
    },
]


def _token(user_id: str) -> dict | None:
    tok = get_fresh_token(user_id, _PROVIDER)
    if not tok or not tok.get("access_token"):
        return None
    return tok


def _headers(token: dict) -> dict:
    return {"Authorization": f"Bearer {token.get('access_token')}"}


def _clamp(n, lo: int, hi: int, default: int) -> int:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def _fetch_messages(user_id: str, query: str | None, max_results: int) -> dict:
    """Fælles kerne for search/list: hent id-liste → berig med headers/snippet."""
    token = _token(user_id)
    if not token:
        return {"status": "error", "error": "gmail_not_connected"}
    n = _clamp(max_results, 1, 25, 10)
    try:
        import httpx
        params: dict = {"maxResults": n}
        if query:
            params["q"] = query
        r = httpx.get(f"{_API}/messages", headers=_headers(token), params=params, timeout=20)
        if r.status_code == 401:
            return {"status": "error", "error": "gmail_not_connected"}
        if r.status_code == 403:
            return {"status": "error", "error": "gmail_scope_missing"}
        if r.status_code != 200:
            return {"status": "error", "error": f"gmail_http_{r.status_code}"}
        ids = [m.get("id") for m in (r.json().get("messages") or []) if isinstance(m, dict)]
        out = []
        for mid in ids:
            mr = httpx.get(
                f"{_API}/messages/{mid}",
                headers=_headers(token),
                params={"format": "metadata", "metadataHeaders": ["Subject", "From", "Date"]},
                timeout=20,
            )
            if mr.status_code != 200:
                continue
            md = mr.json()
            hdrs = {h.get("name", "").lower(): h.get("value", "")
                    for h in (md.get("payload", {}).get("headers") or []) if isinstance(h, dict)}
            out.append({
                "id": mid,
                "from": hdrs.get("from", ""),
                "subject": hdrs.get("subject", "(intet emne)"),
                "date": hdrs.get("date", ""),
                "snippet": md.get("snippet", ""),
                "unread": "UNREAD" in (md.get("labelIds") or []),
            })
        return {"status": "ok", "messages": out, "count": len(out)}
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": f"gmail_request_failed: {e}"}


def search(user_id: str, query: str, *, max_results: int = 10) -> dict:
    if not (query or "").strip():
        return {"status": "error", "error": "query_required"}
    return _fetch_messages(user_id, query, max_results)


def list_inbox(user_id: str, *, max_results: int = 10) -> dict:
    return _fetch_messages(user_id, None, max_results)


def _extract_body(payload: dict) -> tuple[str, str]:
    """Fold payload-træet ud og returnér (ren_tekst, html).

    Gmail lægger brødteksten forskelligt: en simpel mail har `body.data` på
    toppen, en multipart-mail har `parts[]` i vilkårlig dybde, og enkelte
    klienter sender kun `text/html`. Vi samler ALLE text/plain-dele (de er
    kanoniske) og bruger html kun hvis der slet ikke findes ren tekst.
    """
    import base64

    plain: list[str] = []
    html: list[str] = []

    def _walk(node: dict) -> None:
        if not isinstance(node, dict):
            return
        mime = (node.get("mimeType") or "").lower()
        data = (node.get("body") or {}).get("data")
        if data and mime in ("text/plain", "text/html"):
            try:
                padded = data + "=" * (-len(data) % 4)
                tekst = base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                tekst = ""
            if tekst:
                (plain if mime == "text/plain" else html).append(tekst)
        for part in (node.get("parts") or []):
            _walk(part)

    _walk(payload)
    return "\n".join(plain).strip(), "\n".join(html).strip()


def get_message(user_id: str, message_id: str) -> dict:
    """Hent ÉN mail med fuld brødtekst (format=full).

    `_fetch_messages` bruger `format=metadata`, som bevidst kun giver headers
    og snippet. Det er nok til at liste, men ikke til at svare på en mail —
    målt 10/11-2026, hvor svaret fra Krak lå efter snippet-grænsen og jeg
    derfor ikke kunne afgøre hvad de faktisk havde forbeholdt sig.
    """
    mid = (message_id or "").strip()
    if not mid:
        return {"status": "error", "error": "message_id_required"}
    token = _token(user_id)
    if not token:
        return {"status": "error", "error": "gmail_not_connected"}
    try:
        import httpx
        r = httpx.get(
            f"{_API}/messages/{mid}",
            headers=_headers(token),
            params={"format": "full"},
            timeout=20,
        )
        if r.status_code == 401:
            return {"status": "error", "error": "gmail_not_connected"}
        if r.status_code == 403:
            return {"status": "error", "error": "gmail_scope_missing"}
        if r.status_code == 404:
            return {"status": "error", "error": "message_not_found", "message_id": mid}
        if r.status_code != 200:
            return {"status": "error", "error": f"gmail_http_{r.status_code}"}
        md = r.json()
        payload = md.get("payload") or {}
        hdrs = {h.get("name", "").lower(): h.get("value", "")
                for h in (payload.get("headers") or []) if isinstance(h, dict)}
        plain, html = _extract_body(payload)
        return {
            "status": "ok",
            "id": mid,
            "from": hdrs.get("from", ""),
            "to": hdrs.get("to", ""),
            "subject": hdrs.get("subject", "(intet emne)"),
            "date": hdrs.get("date", ""),
            "body": plain or html,
            "content_type": "text/plain" if plain else ("text/html" if html else "tom"),
            "truncated": False,
            "unread": "UNREAD" in (md.get("labelIds") or []),
        }
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": f"gmail_request_failed: {e}"}


_AKTIONER: dict[str, dict] = {
    "trash": {"add": ["TRASH"], "remove": ["INBOX"]},
    "archive": {"add": [], "remove": ["INBOX"]},
    "untrash": {"add": ["INBOX"], "remove": ["TRASH"]},
}

# Gmail batchModify tager op til 1000 id'er. Vi holder os under og kræver
# eksplicitte id'er — aldrig en søgestreng — så et kald ikke kan ramme bredt
# ved et uheld i en formulering.
_MAX_BATCH = 500


def modify_messages(
    user_id: str,
    message_ids: list[str],
    *,
    action: str = "trash",
    dry_run: bool = True,
) -> dict:
    """Flyt/arkivér/fortryd på EKSPLICITTE message-id'er.

    `dry_run` er default: et kald uden `dry_run=false` ændrer intet, men viser
    hvad der ville ske. Det er med vilje — den her funktion kan flytte tusinder
    af mails, og et forkert argument må ikke kunne gøre det i ét hug.

    Id'erne skal komme fra `search()`/`list_inbox()`. Der er ingen søgestreng i
    signaturen, så bred sletning kræver at kalderen selv har listet dem.
    """
    token = _token(user_id)
    if not token:
        return {"status": "error", "error": "gmail_not_connected"}
    plan = _AKTIONER.get((action or "").strip().lower())
    if not plan:
        return {"status": "error", "error": f"ukendt_handling: {action}",
                "gyldige": sorted(_AKTIONER)}
    ids = [str(i).strip() for i in (message_ids or []) if str(i).strip()]
    if not ids:
        return {"status": "error", "error": "message_ids_required"}
    if len(ids) > _MAX_BATCH:
        return {"status": "error",
                "error": f"for_mange_ids: {len(ids)} > {_MAX_BATCH}",
                "hint": "del op i flere kald"}
    if dry_run:
        return {
            "status": "ok",
            "dry_run": True,
            "action": action,
            "count": len(ids),
            "would_add": plan["add"],
            "would_remove": plan["remove"],
            "sample_ids": ids[:5],
            "note": "Intet ændret. Kald igen med dry_run=false for at udføre.",
        }
    try:
        import httpx
        r = httpx.post(
            f"{_API}/messages/batchModify",
            headers=_headers(token),
            json={"ids": ids, "addLabelIds": plan["add"], "removeLabelIds": plan["remove"]},
            timeout=60,
        )
        if r.status_code == 401:
            return {"status": "error", "error": "gmail_not_connected"}
        if r.status_code == 403:
            return {"status": "error", "error": "gmail_scope_missing",
                    "hint": "tokenet mangler gmail.modify — forbind Gmail igen"}
        if r.status_code not in (200, 204):
            return {"status": "error", "error": f"gmail_http_{r.status_code}"}
        return {"status": "ok", "dry_run": False, "action": action, "modified": len(ids)}
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": f"gmail_request_failed: {e}"}


# ── Filtre: den VARIGE oprydning ──────────────────────────────────────────
#
# `modify_messages` flytter mails der ALLEREDE er kommet. Et filter rammer dem
# der kommer i morgen. Uden den er oprydning et evigt arbejde: målt 8/11-2026
# sendte myawardwallet.com tre mails samme dag under tre forskellige
# afsendernavne fra samme domæne — hver især uskyldig, tilsammen spam.
#
# `action.forward` er BEVIDST ikke eksponeret. En videresendelsesregel sender
# hver matchende mail til en ekstern adresse, og det er den ene handling i hele
# Gmail-API'et der kan lække en komplet postkasse varigt — også efter at
# passwordet er skiftet. Skal den bruges, kræver det en bevidst udvidelse med
# sin egen godkendelse, ikke et argument i et almindeligt værktøjskald.

_KRITERIE_FELTER = {
    "from", "to", "subject", "query", "negatedQuery",
    "hasAttachment", "excludeChats", "size", "sizeComparison",
}
_AKTION_FELTER = {"addLabelIds", "removeLabelIds"}

_FILTERS = f"{_API}/settings/filters"


def _filter_fejl(r) -> dict | None:
    """Fælles HTTP-fejlmapping for filter-endpoints."""
    if r.status_code == 401:
        return {"status": "error", "error": "gmail_not_connected"}
    if r.status_code == 403:
        return {"status": "error", "error": "gmail_scope_missing",
                "hint": "tokenet mangler gmail.settings.basic — forbind Gmail igen"}
    return None


def list_filters(user_id: str) -> dict:
    """List alle filtre på brugerens konto."""
    token = _token(user_id)
    if not token:
        return {"status": "error", "error": "gmail_not_connected"}
    try:
        import httpx
        r = httpx.get(_FILTERS, headers=_headers(token), timeout=20)
        fejl = _filter_fejl(r)
        if fejl:
            return fejl
        # Gmail svarer 204 No Content naar kontoen ingen filtre har — maalt
        # 25/11-2026 mod Michelles konto. Det er et gyldigt «tom liste», ikke
        # en fejl; uden denne gren blev en ren konto rapporteret som gmail_http_204.
        if r.status_code == 204:
            return {"status": "ok", "filters": [], "count": 0}
        if r.status_code != 200:
            return {"status": "error", "error": f"gmail_http_{r.status_code}"}
        filtre = r.json().get("filter") or []
        out = []
        for f in filtre:
            if not isinstance(f, dict):
                continue
            out.append({
                "id": f.get("id", ""),
                "criteria": f.get("criteria") or {},
                "action": f.get("action") or {},
            })
        return {"status": "ok", "filters": out, "count": len(out)}
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": f"gmail_request_failed: {e}"}


def _kriterie_sat(v) -> bool:
    """Er dette kriterie reelt sat? Booleaner tæller kun når de er sande.

    `hasAttachment: true` er et fuldgyldigt filter alene — men et felt der
    bare er `False` betyder «ikke angivet» i Gmail's semantik, ikke «matcher
    mails uden vedhæftelse».
    """
    if isinstance(v, bool):
        return v
    return bool(str(v).strip())


def create_filter(
    user_id: str,
    criteria: dict,
    action: dict,
    *,
    dry_run: bool = True,
) -> dict:
    """Opret et varigt filter. `dry_run` er default — et kald ændrer intet.

    Kriterier og handling valideres FØR noget sendes: et ukendt felt afvises
    frem for at blive ignoreret, fordi Gmail ellers opretter et filter der
    matcher bredere end kalderen troede.
    """
    token = _token(user_id)
    if not token:
        return {"status": "error", "error": "gmail_not_connected"}

    if not isinstance(criteria, dict) or not criteria:
        return {"status": "error", "error": "criteria_required",
                "gyldige": sorted(_KRITERIE_FELTER)}
    ukendte = sorted(set(criteria) - _KRITERIE_FELTER)
    if ukendte:
        return {"status": "error", "error": f"ukendte_kriterier: {', '.join(ukendte)}",
                "gyldige": sorted(_KRITERIE_FELTER)}
    if not any(_kriterie_sat(v) for v in criteria.values()):
        return {"status": "error", "error": "criteria_tomt",
                "hint": "mindst ét kriterium skal have en værdi"}

    if not isinstance(action, dict) or not action:
        return {"status": "error", "error": "action_required",
                "gyldige": sorted(_AKTION_FELTER)}
    if "forward" in action:
        return {"status": "error", "error": "forward_ikke_tilladt",
                "hint": ("en videresendelsesregel kan lække hele postkassen og "
                         "kræver en bevidst udvidelse af værktøjet")}
    ukendte_a = sorted(set(action) - _AKTION_FELTER)
    if ukendte_a:
        return {"status": "error", "error": f"ukendte_action_felter: {', '.join(ukendte_a)}",
                "gyldige": sorted(_AKTION_FELTER)}

    body = {"criteria": criteria, "action": action}
    if dry_run:
        return {
            "status": "ok",
            "dry_run": True,
            "would_create": body,
            "note": "Intet oprettet. Kald igen med dry_run=false for at udføre.",
        }
    try:
        import httpx
        r = httpx.post(_FILTERS, headers=_headers(token), json=body, timeout=30)
        fejl = _filter_fejl(r)
        if fejl:
            return fejl
        if r.status_code not in (200, 201):
            return {"status": "error", "error": f"gmail_http_{r.status_code}"}
        data = r.json() if r.content else {}
        return {"status": "ok", "dry_run": False,
                "id": data.get("id", ""),
                "criteria": data.get("criteria") or criteria,
                "action": data.get("action") or action}
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": f"gmail_request_failed: {e}"}


def delete_filter(user_id: str, filter_id: str, *, dry_run: bool = True) -> dict:
    """Slet et filter. Påvirker kun fremtidige mails — ikke dem det alt har flyttet."""
    token = _token(user_id)
    if not token:
        return {"status": "error", "error": "gmail_not_connected"}
    fid = (filter_id or "").strip()
    if not fid:
        return {"status": "error", "error": "filter_id_required"}
    if dry_run:
        return {
            "status": "ok",
            "dry_run": True,
            "would_delete": fid,
            "note": "Intet slettet. Kald igen med dry_run=false for at udføre.",
        }
    try:
        import httpx
        r = httpx.delete(f"{_FILTERS}/{fid}", headers=_headers(token), timeout=20)
        fejl = _filter_fejl(r)
        if fejl:
            return fejl
        if r.status_code == 404:
            return {"status": "error", "error": "filter_not_found", "filter_id": fid}
        if r.status_code not in (200, 204):
            return {"status": "error", "error": f"gmail_http_{r.status_code}"}
        return {"status": "ok", "dry_run": False, "deleted": fid}
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": f"gmail_request_failed: {e}"}


def send_message(user_id: str, to: str, subject: str, body: str) -> dict:
    """Send en mail på brugerens vegne. KRÆVER approval-flow før den eksponeres som tool."""
    token = _token(user_id)
    if not token:
        return {"status": "error", "error": "gmail_not_connected"}
    if not (to or "").strip():
        return {"status": "error", "error": "to_required"}
    try:
        import base64
        from email.message import EmailMessage
        import httpx
        msg = EmailMessage()
        msg["To"] = to
        msg["Subject"] = subject or ""
        msg.set_content(body or "")
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        r = httpx.post(f"{_API}/messages/send", headers=_headers(token),
                       json={"raw": raw}, timeout=20)
        if r.status_code == 401:
            return {"status": "error", "error": "gmail_not_connected"}
        if r.status_code == 403:
            return {"status": "error", "error": "gmail_scope_missing"}
        if r.status_code not in (200, 202):
            return {"status": "error", "error": f"gmail_http_{r.status_code}"}
        return {"status": "ok", "id": r.json().get("id")}
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": f"gmail_request_failed: {e}"}


def _display_header(value: str, limit: int) -> str:
    """Kun én kort linje. Fjern også usynlig retningsstyring fra mailen."""
    import unicodedata

    line = " ".join(str(value or "")[:2048].split())
    return "".join(c for c in line if not unicodedata.category(c).startswith("C"))[:limit]


def important_inbox(user_id: str) -> dict:
    """Companion læser højst tre ulæste mails markeret som vigtige af Gmail."""
    import re
    import time
    from email.utils import parseaddr

    import httpx

    from core.services import connectors, oauth_store

    hidden = {"items": []}
    if not user_id or not connectors.is_enabled(user_id, "gmail"):
        return hidden
    # Delte Google-tokens til fx kalenderen giver ikke adgang til Gmail.
    request = connectors.oauth_request_for("gmail")
    stored = oauth_store.get_token(user_id, _PROVIDER) or {}
    if not request or not set(request[1]).issubset(str(stored.get("scope") or "").split()):
        return hidden
    token = _token(user_id)
    if not token or (token.get("expires_at") and float(token["expires_at"]) <= time.time()):
        return hidden
    labels = ["INBOX", "IMPORTANT", "UNREAD"]
    items = []
    with httpx.Client(headers=_headers(token), timeout=4.0) as client:
        listing = client.get(f"{_API}/messages", params={
            "labelIds": labels, "maxResults": 4, "fields": "messages(id)",
        })
        listing.raise_for_status()
        messages = listing.json().get("messages") or []
        for message in messages[:3]:
            mid = message.get("id")
            if not isinstance(mid, str) or not re.fullmatch(r"[a-fA-F0-9]{1,32}", mid):
                continue
            result = client.get(f"{_API}/messages/{mid}", params={
                "format": "metadata", "metadataHeaders": ["From", "Subject"],
                "fields": "id,labelIds,internalDate,payload(headers)",
            })
            if result.status_code == 404:
                continue
            result.raise_for_status()
            data = result.json()
            # Læst, arkiveret eller slettet mellem listen og opslaget?
            if data.get("id") != mid or not set(labels).issubset(data.get("labelIds") or []):
                continue
            headers = {h["name"].lower(): h.get("value") for h in data["payload"].get("headers", [])}
            name, address = parseaddr(_display_header(headers.get("from"), 320))
            items.append({
                "id": mid,
                "sender": (name or address)[:70],
                "subject": _display_header(headers.get("subject"), 140),
                "received_ms": int(data.get("internalDate") or 0),
            })
    # Vis ikke et forsinket svar efter kontoskift eller deaktivering.
    current = oauth_store.get_token(user_id, _PROVIDER) or {}
    if current.get("access_token") != token["access_token"] or not connectors.is_enabled(user_id, "gmail"):
        return hidden
    return {"items": items, "more": len(messages) > 3}
