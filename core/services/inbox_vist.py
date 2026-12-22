"""«Vist» = posten stod i en prompt der blev AFSENDT til modeludbyderen. Hverken mere eller mindre.

## De fire niveauer, og hvad dette modul bevidst IKKE påstår

1. **Eligibility** — visningen (`inbox_view_scope`) kan vise posten for den verificerede ejer i dette scope.
2. **Prompt-injektion** — `inbox_prompt_section` har RENDERET posten som en linje i sektionen. Samlingen er skrivebeskyttet
   (rev3-kontrakten, `test_ingen_marker_vist_sideeffekt_ved_prompt_samling`), så den stempler intet.
3. **Afsendelse** — den samlede prompt (`message`) når modelkaldets sømme i `visible_model` (`stream_visible_model` /
   `execute_visible_model`). **Først her** stemples `vist_at`.
4. **Dokumenteret stillingtagen** — `afgjort_at`/`afgjort_grund` (en afgørelse) — ALDRIG afledt af `vist_at`.

`vist_at` er derfor et bevis for at *teksten blev sendt*, ikke for at modellen har forstået, vurderet eller handlet på den. Intet
i systemet må behandle et stempel som en stillingtagen (se spec afsnit 3.4/4).

## Hvordan afsendelsen kobles til sektionen — uden gæt og uden at kunne forfalskes

Sektionen registrerer sin NØJAGTIGE tekst sammen med de post-id'er den viser og den kanoniske ejer. Ved afsendelsen
stemples en registreret sektion kun hvis (a) dens tekst står ordret i den afsendte prompt, og (b) den ejer der afsender nu
(autentificeret) er den ejer sektionen blev bygget for. En anden brugers indsatte kopi af en sektionstekst kan derfor ikke
stemple andres poster. Registret er processens eget (prewarm og afsendelse sker i samme proces) og begrænset i størrelse.

Slået fra som standard: runtime-keyen ``inbox_stempl_afsendt`` skal være ``on``.
"""
from __future__ import annotations

import logging
import threading
from collections import OrderedDict

logger = logging.getLogger(__name__)

_MAX_SEKTIONER = 64
_MAX_STEMPLET = 5000
_lock = threading.Lock()
_sektioner: "OrderedDict[str, tuple[str, tuple[str, ...]]]" = OrderedDict()
_stemplet: "OrderedDict[tuple[str, str], None]" = OrderedDict()


def aktiv() -> bool:
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key("inbox_stempl_afsendt") or "").strip().lower() in ("on", "1", "true", "yes")
    except Exception:  # ingen runtime.json/nøgle: slået fra
        logger.debug("inbox_vist: kunne ikke læse inbox_stempl_afsendt", exc_info=True)
        return False


def _kanonisk(bruger: object) -> str:
    from core.services.inbox_identity import kanonisk_ejer
    return kanonisk_ejer(bruger) or ""


def registrer_sektion(tekst: str, *, bruger_id: str, ids: list[str]) -> None:
    """Kaldes af prompt-sektionen med den tekst den lige har renderet. Skriver intet i databasen."""
    if not tekst or not ids:
        return
    ejer = _kanonisk(bruger_id)
    if not ejer:
        return                                  # ukendt/tvetydig ejer: aldrig stemplet
    with _lock:
        _sektioner[tekst] = (ejer, tuple(dict.fromkeys(str(i) for i in ids if str(i).strip())))
        _sektioner.move_to_end(tekst)
        while len(_sektioner) > _MAX_SEKTIONER:
            _sektioner.popitem(last=False)


def stempl_afsendt(message: str, *, session_id: str | None = None) -> int:
    """Stempl de poster hvis sektion står ordret i den afsendte prompt. Returnerer antal NYE stempler. Kaster aldrig."""
    if not message or not aktiv():
        return 0
    try:
        from core.identity.workspace_context import current_user_id
        afsender = _kanonisk(current_user_id())
    except Exception:  # ingen autentificeret afsender kan afgøres: intet stemples
        logger.debug("inbox_vist: afsender kunne ikke afgøres", exc_info=True)
        return 0
    if not afsender:
        return 0
    with _lock:
        kandidater = [(t, e, i) for t, (e, i) in _sektioner.items() if e == afsender]
    nye = 0
    for tekst, ejer, ids in kandidater:
        if tekst not in message:
            continue                            # samlet, men ikke afsendt (cache, afbrudt tur, anden prompt)
        todo = [i for i in ids if (ejer, i) not in _stemplet]
        if not todo:
            continue
        from core.runtime import db_inbox
        n = int(db_inbox.marker_vist(todo, bruger_id=ejer) or 0)
        with _lock:
            for i in todo:
                _stemplet[(ejer, i)] = None
            while len(_stemplet) > _MAX_STEMPLET:
                _stemplet.popitem(last=False)
        nye += n
        if n:
            try:
                from core.services.inbox_state import _spor
                _spor("inbox.vist", {"bruger_id": ejer, "antal": n, "poster": todo[:20],
                                     "session_id": str(session_id or ""), "niveau": "afsendt"})
            except Exception:  # sporing er bogføring og må aldrig stoppe afsendelsen
                logger.debug("inbox_vist: kunne ikke spore", exc_info=True)
    return nye


def ryd_til_test() -> None:
    with _lock:
        _sektioner.clear()
        _stemplet.clear()
