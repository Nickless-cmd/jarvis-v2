"""Een delt, skrivebeskyttet SQLite-forbindelse pr. traad til friske tjek paa hver request.

MAALT 22/12-2026 paa CT105: en ny ``mode=ro``-forbindelse koster 4,2 ms CPU med foerste forespoergsel (schemaet
skal parses), og ``verify_token`` aabner flere pr. request (kontogeneration, kontosperre, pilot-flag). En
delt forbindelse koster naesten intet. Laesningerne er stadig FRISKE: en forbindelse i autocommit ser hver ny
commit ved hver forespoergsel, og den holder ingen transaktion aaben, saa den hverken kan laese gammelt eller
holde et WAL-checkpoint tilbage. Forbindelsen genaabnes hvis databasefilen er skiftet ud (nyt inode/ny sti).
"""
from __future__ import annotations

import os
import sqlite3
import threading
from pathlib import Path

_local = threading.local()


class _SharedHandle:
    """Ser ud som en forbindelse; ``close()`` afslutter en evt. aaben transaktion men lukker IKKE forbindelsen,
    saa kaldere der lukker i ``finally`` ikke kaster den delte forbindelse vaek."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def __getattr__(self, name: str):
        return getattr(self._conn, name)

    def close(self) -> None:
        # En kalder kan have aabnet en eksplicit laese-transaktion (``BEGIN`` for et samlet snapshot). ``close()``
        # afslutter den, saa naeste bruger faar friske data og kan begynde sin egen — forbindelsen forbliver aaben.
        if self._conn.in_transaction:
            self._conn.rollback()


def shared_readonly(db_path: Path | str) -> _SharedHandle:
    path = Path(db_path).resolve()
    try:
        ident = (str(path), os.stat(path).st_ino)
    except OSError:
        ident = (str(path), -1)
    cache: dict = getattr(_local, "conns", None)
    if cache is None:
        cache = _local.conns = {}
    conn = cache.get(ident[0])
    if conn is not None and conn[0] != ident[1]:
        try:
            conn[1].close()
        finally:
            conn = None
    if conn is None:
        raw = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        cache[ident[0]] = conn = (ident[1], raw)
    return _SharedHandle(conn[1])
