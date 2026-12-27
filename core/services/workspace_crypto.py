"""Krypteret workspace-fil-I/O (spec §16, Lag 3).

To brugsformer:

1. **Eksplicit bruger** (`should_encrypt` / `write_workspace_file` / `read_workspace_file`):
   kalderen kender brugerens discord_id. Owner → plaintext; non-owner/ukendt →
   krypteret (.enc), fail-safe mod læk.

2. **Sti-nøglet** (`read_text_for_path` / `write_text_for_path`): kalderen har KUN
   en filsti og ved ikke hvilken bruger den tilhører (fx prompt-assembly der bygger
   for den aktive session, eller warmer-loop der itererer alle workspaces). Ejeren
   udledes fra `workspaces/<navn>/…` i stien. **Kun** filer under en registreret
   NON-owner members workspace krypteres; owner-workspace, shared Jarvis-state og
   ikke-bruger projekt-mapper forbliver plaintext. Dette er den sti readers/writers
   migreres til (Task 3.2).

**Feature-flag `ENCRYPT_ON_WRITE`** (env `JARVISX_ENCRYPT_WORKSPACES=1`, default OFF):
mens den er slået FRA skriver `write_text_for_path` altid plaintext, så readers/writers
kan migreres til helperen som en ren no-op. `read_text_for_path` læser ALTID `.enc`
transparent hvis den findes — uafhængigt af flaget — så læsning virker korrekt under og
efter udrulning. Krypteringen aktiveres først når hele læse-stien er migreret + verificeret.

Dekryptering sker KUN i memory (§16.5), aldrig skrevet i klartekst tilbage til disk.
"""
from __future__ import annotations

import errno
import logging
import os
import tempfile
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)

_ENC = ".enc"


def encrypt_on_write() -> bool:
    """True hvis non-owner skrivninger faktisk skal krypteres (sti-nøglet path).

    Default FALSE — så reader/writer-migration er en ren no-op indtil flippet.
    Aktivér med env JARVISX_ENCRYPT_WORKSPACES=1 (eller "true"/"yes").
    """
    return str(os.environ.get("JARVISX_ENCRYPT_WORKSPACES", "")).strip().lower() in {
        "1", "true", "yes", "on",
    }


# ── Eksplicit-bruger API (member write med kendt discord_id) ────────────────

def should_encrypt(user_id: str) -> bool:
    """True hvis denne brugers data skal krypteres (alle undtagen owner, §16.2).

    Owner (Bjørns egen workspace) er plaintext. Ubundet ("") = owner-kontekst.
    """
    uid = str(user_id or "").strip()
    if not uid:
        return False  # ubundet = owner
    try:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(uid)
        if u is not None and u.role == "owner":
            return False
    except Exception:
        # Retningen er fail-SAFE (vi krypterer naar vi ikke ved bedre), men
        # uden et spor kan man ikke se at owner-opslaget er brudt — og saa
        # bliver Bjorns egne filer krypteret uden at nogen forstaar hvorfor.
        logger.warning(
            "workspace_crypto: kunne ikke slaa bruger %r op — behandler som "
            "non-owner (krypterer)", uid, exc_info=True,
        )
    # Kendt non-owner ELLER ukendt → krypter (fail-safe mod læk).
    return True


def write_workspace_file(path: str, content: str | bytes, user_id: str) -> str:
    """Skriv en workspace-fil. Non-owner → krypteret (.enc); owner → plaintext.

    Returnerer den faktiske sti der blev skrevet. Ved kryptering fjernes en evt.
    gammel plaintext-variant så data ikke ligger ukrypteret tilbage.
    """
    data = content.encode("utf-8") if isinstance(content, str) else content
    if not should_encrypt(user_id):
        with open(path, "wb") as f:
            f.write(data)
        return path

    from core.services.encryption import encrypt
    from core.services.keyring_store import get_user_key
    key = get_user_key(user_id)
    enc_path = path + _ENC
    with open(enc_path, "wb") as f:
        f.write(encrypt(data, key))
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        # Den krypterede fil ER skrevet, men klartekst-udgaven ligger stadig
        # ved siden af. Det er praecis den lækage §16 findes for at forhindre,
        # saa den skal kunne ses — ikke bare fejle stille.
        logger.warning(
            "workspace_crypto: kunne ikke fjerne plaintext-rest %s efter "
            "krypteret skrivning — data ligger i klartekst", path, exc_info=True,
        )
    return enc_path


def read_workspace_file(path: str, user_id: str) -> bytes:
    """Læs en workspace-fil. Prøver krypteret (.enc) først for non-owner, ellers
    plaintext. Rejser FileNotFoundError hvis ingen variant findes."""
    enc_path = path + _ENC
    if should_encrypt(user_id) and os.path.exists(enc_path):
        from core.services.encryption import decrypt
        from core.services.keyring_store import get_user_key
        with open(enc_path, "rb") as f:
            return decrypt(f.read(), get_user_key(user_id))
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    if os.path.exists(enc_path):
        from core.services.encryption import decrypt
        from core.services.keyring_store import get_user_key
        with open(enc_path, "rb") as f:
            return decrypt(f.read(), get_user_key(user_id))
    raise FileNotFoundError(path)


# ── Sti-nøglet API (readers/writers migreres hertil, Task 3.2) ──────────────

def member_user_id_for_path(path: str | os.PathLike) -> str | None:
    """Udled discord_id for filens NON-owner ejer ud fra `workspaces/<navn>/…`.

    Returnerer None hvis stien ikke ligger under en registreret members workspace
    (dvs. owner-workspace, shared/, projekt-mapper, eller ukendt → ikke-krypteres).
    """
    parts = Path(path).expanduser().parts
    try:
        i = len(parts) - 1 - parts[::-1].index("workspaces")
    except ValueError:
        # Ingen "workspaces"-komponent: stien er ikke en member-fil. Det er et
        # gyldigt svar, ikke en fejl — ingen logning (ville stoeje paa hvert
        # shared/-opslag).
        return None
    if i + 1 >= len(parts):
        return None
    ws_name = parts[i + 1]
    # Ekskludér daemon-state under runtime/ — disse læses/skrives af daemons med
    # rå I/O (heartbeat-triggers, pkl-index) og må IKKE krypteres (§16 scope).
    rest = parts[i + 2:]
    if rest and rest[0] == "runtime":
        return None
    # Legacy users.json FØRST (discord-id-brugere). Returnerer discord_id som
    # krypterings-nøgle-id for members.
    try:
        from core.identity.users import find_user_by_workspace
        u = find_user_by_workspace(ws_name)
    except Exception:
        # FALDET ER FAIL-OPEN: vi gaar videre til SQLite-fallbacken, og hvis
        # den ogsaa fejler, skrives filen i KLARTEKST. Det er den ene retning
        # der aldrig maa vaere tavs.
        logger.warning(
            "workspace_crypto: users.json-opslag fejlede for workspace %r — "
            "falder videre (risiko: plaintext)", ws_name, exc_info=True,
        )
        u = None
    if u is not None:
        return None if u.role == "owner" else u.discord_id
    # SQLite-member-fallback (cutover): så en nyregistreret members workspace også
    # genkendes → krypteres (ellers lå deres filer plaintext). Nøgle-id = user_id.
    try:
        from core.runtime.db_users import get_user_row_by_workspace
        row = get_user_row_by_workspace(ws_name)
        if row:
            return None if str(row.get("role")) == "owner" else str(row.get("user_id"))
    except Exception:
        # Begge opslag er nu fejlet, og funktionen returnerer None = plaintext.
        # En medlemsfil bliver altsaa skrevet ukrypteret fordi to opslag fejlede
        # — uden dette spor er der intet at finde bagefter.
        logger.warning(
            "workspace_crypto: SQLite-member-opslag fejlede for workspace %r — "
            "filen behandles som plaintext", ws_name, exc_info=True,
        )
    return None  # ukendt projekt-mappe eller owner → plaintext


def read_text_for_path(path: str | os.PathLike, *, encoding: str = "utf-8") -> str | None:
    """Læs workspace-fil-tekst sti-nøglet. Returnerer None hvis hverken plaintext
    eller .enc findes. Dekrypterer transparent for member-filer (altid, uafhængigt
    af ENCRYPT_ON_WRITE — så læsning virker under/efter udrulning)."""
    p = str(path)
    member = member_user_id_for_path(p)
    enc_path = p + _ENC
    if member and os.path.exists(enc_path):
        from core.services.encryption import decrypt
        from core.services.keyring_store import get_user_key
        with open(enc_path, "rb") as f:
            return decrypt(f.read(), get_user_key(member)).decode(encoding, errors="replace")
    if os.path.exists(p):
        with open(p, "rb") as f:
            return f.read().decode(encoding, errors="replace")
    return None


def _advarsel_hvis_plaintext_for_member(p: str, member: str | None) -> None:
    """Log et spor naar en KENDT medlemsfil skrives i klartekst.

    13/11-2026: krypteringsvalget er gatet af miljoevariablen
    `JARVISX_ENCRYPT_WORKSPACES` (`encrypt_on_write`). Tjenesterne har den i
    deres systemd-unit, men en proces uden den — et engangsscript, en
    subprocess, et vaerktoejskoer — skrev plaintext ind i et medlems workspace
    uden at fejle. Kontrakten (flag-off = no-op-migration) er bevidst og
    bevares; det der ikke maa ske er at den er TAVS. Uden dette spor kan man
    bagefter ikke se hvilken proces der laekkede hvad.
    """
    if member and not encrypt_on_write():
        logger.warning(
            "workspace_crypto: PLAINTEXT-skrivning til medlems-workspace %s — "
            "JARVISX_ENCRYPT_WORKSPACES er ikke sat i denne proces (member=%s)",
            p, member,
        )


def write_text_for_path(path: str | os.PathLike, content: str | bytes) -> str:
    """Skriv workspace-fil-tekst sti-nøglet. Mens ENCRYPT_ON_WRITE er FRA skrives
    altid plaintext (ren no-op-migration). Når den er TIL: member-filer → .enc med
    members DEK, owner/shared/projekt → plaintext. Returnerer skrevet sti."""
    p = str(path)
    data = content.encode("utf-8") if isinstance(content, str) else content
    member = member_user_id_for_path(p)
    _advarsel_hvis_plaintext_for_member(p, member)
    if member and encrypt_on_write():
        from core.services.encryption import encrypt
        from core.services.keyring_store import get_user_key
        enc_path = p + _ENC
        with open(enc_path, "wb") as f:
            f.write(encrypt(data, get_user_key(member)))
        try:
            if os.path.exists(p):
                os.remove(p)
        except OSError:
            logger.warning(
                "workspace_crypto: kunne ikke fjerne plaintext-rest %s efter "
                "krypteret skrivning — data ligger i klartekst", p, exc_info=True,
            )
        return enc_path
    with open(p, "wb") as f:
        f.write(data)
    return p


def atomic_write_text_for_path(path: str | os.PathLike, content: str | bytes) -> str:
    """Som `write_text_for_path`, men atomisk (temp-fil + os.replace).

    Skrivere der ikke må efterlade en halv fil hvis processen dør midt i
    skrivningen (fx MEMORY.md) bruger denne i stedet. Samme sti-nøgle-regel:
    member-filer → .enc, owner/shared/projekt → plaintext.

    9/10-2026 (§16, Task 3.2): `memory_md_writer.upsert_section` læste og skrev
    rå plaintext. Med ENCRYPT_ON_WRITE tændt betød det at en skrivning til et
    member-workspace lagde en KLARTEKST-fil ved siden af den krypterede — målt:
    `workspaces/michelle/USER.md` (34 B klartekst) opstod ved siden af
    `USER.md.enc` (888 B). Den læste samtidig ikke den eksisterende .enc, så
    indholdet divergerede. Denne funktion lukker begge huller.
    """
    p = str(path)
    data = content.encode("utf-8") if isinstance(content, str) else content
    member = member_user_id_for_path(p)
    _advarsel_hvis_plaintext_for_member(p, member)
    if member and encrypt_on_write():
        from core.services.encryption import encrypt
        from core.services.keyring_store import get_user_key
        target = p + _ENC
        data = encrypt(data, get_user_key(member))
    else:
        target = p
    parent = os.path.dirname(target) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(target) + ".", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        # Publish uden at overskrive en fil nogen har oprettet samtidig: os.link lykkes kun når
        # target ikke findes (atomisk). Findes target, er den almindelige replace vejen.
        try:
            os.link(tmp, target)
        except OSError:
            os.replace(tmp, target)
        else:
            os.replace(tmp, target)
            os.unlink(tmp)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            # Temp-filen er allerede væk; den ægte fejl er den vi rejser nu.
            # Navngivet fordi et bart `pass` her ser ud som en slugt fejl.
            logger.debug(
                "workspace_crypto: temp-filen %s var allerede væk under oprydning",
                tmp,
            )
        raise
    # En .enc-skrivning må ikke efterlade en plaintext-rest ved siden af.
    if target.endswith(_ENC) and os.path.exists(p):
        try:
            os.remove(p)
        except OSError:
            # .enc er skrevet og er sandheden — men klartekst-udgaven ligger
            # stadig ved siden af, og det er hele grunden til at §16 findes.
            logger.warning(
                "workspace_crypto: kunne ikke fjerne plaintext-rest %s efter "
                "atomisk krypteret skrivning — data ligger i klartekst",
                p, exc_info=True,
            )
    return target


def write_restored_text_for_path(path: str | os.PathLike, content: str | bytes) -> str:
    """Gendan en fortrydelseskopi: atomisk skrivning der ALDRIG overskriver nyere indhold.

    Til ``deletion_undo._restore_file``. Adskilt fra ``atomic_write_text_for_path``, som andre
    kaldere bruger, fordi en fil ejeren har skrevet samtidig ikke må clobbes:

    - Findes target ikke: navnet claim'es atomisk via ``os.link`` (EEXIST = taget).
    - Findes target som TOM fil (sådan efterlader sletningen MEMORY.md): navnet overtages
      atomisk — den tomme inode fanges med et hardlink, navnet frigøres og claim'es igen.
      Har ejeren skrevet indhold i mellemtiden, vinder ejerens fil.
    - Findes target med indhold: ``FileExistsError`` (ejerens fil står urørt).

    Samme sti-nøgle-regel som ``atomic_write_text_for_path``: member → .enc, ellers plaintext.
    Returnerer skrevet sti.
    """
    p = str(path)
    data = content.encode("utf-8") if isinstance(content, str) else content
    member = member_user_id_for_path(p)
    _advarsel_hvis_plaintext_for_member(p, member)
    if member and encrypt_on_write():
        from core.services.encryption import encrypt
        from core.services.keyring_store import get_user_key
        target = p + _ENC
        data = encrypt(data, get_user_key(member))
    else:
        target = p
    parent = os.path.dirname(target) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(target) + ".", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        _publish_no_clobber(tmp, target)
    except BaseException:  # temp-filen skal ryddes foer fejlen gaar videre
        try:
            os.unlink(tmp)
        except OSError:  # temp-filen er allerede væk; den ægte fejl er den vi rejser nu
            logger.debug("workspace_crypto: temp-filen %s var allerede væk under oprydning", tmp)
        raise
    try:
        os.unlink(tmp)
    except OSError:  # target-linket er skrevet; temp-navnet er bare en ekstra reference til samme inode
        logger.debug("workspace_crypto: temp-filen %s var allerede væk efter publish", tmp)
    if target.endswith(_ENC) and os.path.exists(p):
        try:
            os.remove(p)
        except OSError:  # .enc er skrevet og er sandheden; klartekst-resten logges
            logger.warning(
                "workspace_crypto: kunne ikke fjerne plaintext-rest %s efter "
                "atomisk krypteret skrivning — data ligger i klartekst",
                p, exc_info=True,
            )
    return target


def _publish_no_clobber(tmp: str, target: str) -> None:
    """Gør den færdigskrevne temp-fil til ``target`` uden nogensinde at overskrive indhold.

    Kaster ``FileExistsError`` når target findes med indhold (eller blev taget i mellemtiden).
    """
    try:
        os.link(tmp, target)
        return
    except FileExistsError:  # navnet er taget — falder videre til tom-fil-overtagelse
        pass
    except OSError as exc:  # kun EEXIST betyder «navnet er taget»
        if exc.errno != errno.EEXIST:
            raise
    # Navnet er taget. Kun en TOM fil (sletningens efterladte MEMORY.md) må overtages.
    guard = f"{target}.restore-{uuid.uuid4().hex}.guard"
    try:
        os.link(target, guard)      # fanger den eksisterende inode (atomisk)
    except OSError:  # target kan ikke linkes: findes med indhold eller kan ikke overtages
        raise FileExistsError(f"restore: {target} findes og kan ikke overtages") from None
    try:
        if os.stat(guard).st_size != 0:
            raise FileExistsError(f"restore: {target} har indhold — ejerens fil vinder")
        os.unlink(target)           # frigør navnet; inoden lever i guard-linket
        try:
            os.link(tmp, target)    # claim navnet med vores indhold
        except FileExistsError:  # ejeren oprettede en ny fil i mellemtiden — den vinder
            raise
        except OSError as exc:  # Python kan rejse OSError(EEXIST) uden FileExistsError-typen
            if exc.errno == errno.EEXIST:
                raise FileExistsError(f"restore: {target} blev taget i mellemtiden") from None
            raise
        if os.stat(guard).st_size != 0:
            # Ejeren skrev til den gamle inode (åben fd) mellem tjek og unlink: deres indhold
            # skal vinde. Fjern vores egen fil (vi linkede den lige) og gendan ejerens inode.
            try:
                os.unlink(target)
            except OSError:  # vores egen fil var allerede væk; fortsæt med gendannelsen
                logger.debug("workspace_crypto: kunne ikke fjerne egen gendannelsesfil %s", target)
            try:
                os.link(guard, target)
            except OSError:  # kunne ikke gendanne ejerens inode; filen lades som den er
                logger.debug("workspace_crypto: kunne ikke gendanne ejerens inode %s", target)
            raise FileExistsError(f"restore: ejeren skrev indhold i {target} under gendannelsen")
    finally:
        try:
            os.unlink(guard)
        except OSError:  # guard-linket er væk (fx allerede ryddet); target og inoden er ikke påvirket
            logger.debug("workspace_crypto: guard-linket %s var allerede væk", guard)
