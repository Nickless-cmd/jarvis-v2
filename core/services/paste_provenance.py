"""Strukturel paste-proveniens: server-skrevet blok i brugerbeskedens `content_json`.

Rå tekst-markøren `[paste:<id> +N linjer]` er et mønster hvem som helst kan skrive
i sine egne ord. Den kan derfor ikke bære autoritet. Blokken her skrives KUN af
serveren, efter at referencen er slået op i paste-storen og fundet i den
indloggedes egen store med samme linjeantal. Læsere skal læse blokken — ikke
mønstret — når de skal vide hvad der er indsat tekst.
"""
from __future__ import annotations

import json
from typing import Any

from core.services.paste_store import PASTE_REFERENCE_RE, get_paste

PASTE_BLOCK_TYPE = "paste"
PASTE_BLOCK_ORIGIN = "user_paste"


def verified_paste_blocks(content: str, *, user_id: str) -> list[dict[str, Any]]:
    """Blokke for de paste-referencer i `content` der faktisk findes for brugeren.

    Ukendt id, fremmed ejer eller afvigende linjeantal → ingen blok. Referencen
    bliver stående i teksten som den er, men uden blok bærer den ingen proveniens.
    """
    raw = str(content or "")
    if not raw:
        return []
    uid = str(user_id or "")
    blocks: list[dict[str, Any]] = []
    seen: set[str] = set()
    for match in PASTE_REFERENCE_RE.finditer(raw):
        paste_id = str(match.group("paste_id") or "").strip()
        if not paste_id or paste_id in seen:
            continue
        try:
            declared = int(match.group("line_count"))
        except (TypeError, ValueError):  # reference uden tal — kan ikke verificeres
            continue
        data = get_paste(paste_id, user_id=uid)
        if not data:
            continue
        try:
            actual = int(data.get("line_count") or 0)
        except (TypeError, ValueError):  # paste-filen bærer ikke et tal — ingen blok
            continue
        if actual != declared:
            continue
        seen.add(paste_id)
        blocks.append(
            {
                "type": PASTE_BLOCK_TYPE,
                "paste_id": paste_id,
                "line_count": actual,
                "origin": PASTE_BLOCK_ORIGIN,
            }
        )
    return blocks


def merge_user_content_json(
    attachment_json: str | None, content: str, *, user_id: str
) -> str | None:
    """Brugerbeskedens `content_json`: vedhæftningsblokke + verificerede paste-blokke.

    None når hverken vedhæftninger eller verificerede pastes findes — beskeden
    beholder da sin hidtidige form uden en tom blok-array.
    """
    blocks: list[dict[str, Any]] = []
    if attachment_json:
        try:
            parsed = json.loads(attachment_json)
        except (TypeError, ValueError):
            parsed = []
        if isinstance(parsed, list):
            blocks.extend(b for b in parsed if isinstance(b, dict))
    blocks.extend(verified_paste_blocks(content, user_id=user_id))
    if not blocks:
        return None
    return json.dumps(blocks, ensure_ascii=False)


def paste_blocks_in_message(content_json: str | None) -> list[dict[str, Any]]:
    """Læs de server-skrevne paste-blokke ud af en gemt brugers `content_json`."""
    if not content_json:
        return []
    try:
        parsed = json.loads(content_json)
    except (TypeError, ValueError):  # legacy-række kan bære rå tekst, ikke JSON
        return []
    if not isinstance(parsed, list):
        return []
    return [
        b
        for b in parsed
        if isinstance(b, dict) and b.get("type") == PASTE_BLOCK_TYPE
    ]
