#!/usr/bin/env python
"""Læg en ny mobil-APK op — og behold præcis én version tilbage.

Publiceringen var håndarbejde: scp APK'en op, skriv `latest.json`, håb på at
navnet passede. To ting gik galt ved det, og begge er der nu værn imod.

**1. Der blev ikke ryddet.** Mappen voksede til 1,3 GB i 13 APK'er hvoraf én
var i brug. Scriptet sletter alt undtagen den nye og den forrige.

**2. Der blev ryddet for hårdt.** Da der endelig blev ryddet, blev ALT på nær
den nye slettet — og dermed forsvandt muligheden for at pege `latest.json`
tilbage på en version der virkede. Ét skridt tilbage koster 100 MB og er den
eneste rullebane der findes.

Scriptet genstarter INTET. `mobile_update.py` læser manifestet ved hvert kald,
så en ny APK er synlig i samme øjeblik filen ligger der.

Brug:

    python scripts/publish_mobile_apk.py \
        --apk apps/mobile/android/app/build/outputs/apk/release/app-release.apk \
        --version 0.2.29 --version-code 130 \
        --notes "Hvad brugeren faktisk får ud af det." \
        --host bs@10.0.0.39

Uden `--host` arbejdes der i den lokale `--dir` (standard ~/.jarvis-v2/mobile).
`--dry-run` viser hvad der ville ske uden at røre noget.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

APK_MOENSTER = re.compile(r"^jarvis-mobile-(\d+)\.apk$")
# Certifikatet på den app, der allerede er installeret på telefonen (0.2.158).
# Et andet certifikat kan Android ikke installere som opdatering.
MOBILE_INSTALL_SIGNER_SHA256 = "fac61745dc0903786fb9ede62a962b399f7348f0bb6f899b8332667591033b9c"  # pragma: allowlist secret


def apk_navn(version_code: int) -> str:
    return f"jarvis-mobile-{version_code}.apk"


def find_apksigner() -> str | None:
    kandidater = sorted(glob.glob(str(Path.home() / "Android/Sdk/build-tools/*/apksigner")), reverse=True)
    return kandidater[0] if kandidater else shutil.which("apksigner")


def kontroller_apk_signatur(apk: Path) -> None:
    vaerktoej = find_apksigner()
    if not vaerktoej:
        raise SystemExit("apksigner mangler — kan ikke kontrollere APK-signatur")
    resultat = subprocess.run(
        [vaerktoej, "verify", "--print-certs", str(apk)],
        capture_output=True, text=True, timeout=60,
    )
    if resultat.returncode != 0:
        raise SystemExit(f"APK-signatur kan ikke verificeres: {resultat.stderr.strip()}")
    match = re.search(r"Signer #1 certificate SHA-256 digest: ([0-9a-fA-F]{64})", resultat.stdout)
    if not match:
        raise SystemExit("APK-signatur mangler i apksigner-resultatet")
    digest = match.group(1).lower()
    if digest != MOBILE_INSTALL_SIGNER_SHA256:
        raise SystemExit(
            f"Forkert APK-signatur: {digest}. Installeret app bruger "
            f"{MOBILE_INSTALL_SIGNER_SHA256}; Android afviser opdateringen."
        )
    print(f"APK-signatur matcher installeret app: {digest}")


def vaelg_hvad_der_slettes(
    filer: list[str], ny: str, forrige: str | None
) -> tuple[list[str], list[str]]:
    """Hvilke APK'er beholdes, og hvilke ryger?

    Ren funktion med vilje: det er DEN beslutning der sletter data, og den skal
    kunne prøves af uden en server i den anden ende.

    Beholder den nye og den forrige (det navn manifestet pegede på før). Er de
    to det samme — en genudgivelse af samme version — beholdes den næstnyeste i
    stedet, så der stadig ER et skridt tilbage.
    """
    apk = sorted(
        (f for f in filer if APK_MOENSTER.match(f)),
        key=lambda f: int(APK_MOENSTER.match(f).group(1)),  # type: ignore[union-attr]
        reverse=True,
    )
    behold = [ny]
    if forrige and forrige != ny and forrige in apk:
        behold.append(forrige)
    else:
        for f in apk:
            if f not in behold:
                behold.append(f)
                break
    return behold, [f for f in apk if f not in behold]


def _kald(host: str | None, kommando: str, *, dry: bool) -> str:
    """Kør en kommando lokalt eller på host. Returnerer stdout."""
    argv = ["ssh", host, "bash", "-c", shlex.quote(kommando)] if host else ["bash", "-c", kommando]
    if dry:
        print("  [dry-run] " + (" ".join(argv) if host else kommando))
        return ""
    res = subprocess.run(argv, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"kommando fejlede: {kommando}\n{res.stderr.strip()}")
    return res.stdout


def apk_version(apk: Path) -> tuple[int | None, str | None]:
    """(versionCode, versionName) læst ud af APK'ens EGEN manifest.

    Findes aapt2 ikke, returneres (None, None), og kalderen springer kontrollen
    over MED en synlig note. En kontrol der tavst ikke kører er værre end ingen
    kontrol — så tror man man har den.
    """
    import glob

    kandidater = sorted(
        glob.glob(str(Path.home() / "Android/Sdk/build-tools/*/aapt2")), reverse=True
    )
    if not kandidater:
        return None, None
    try:
        ud = subprocess.run(
            [kandidater[0], "dump", "badging", str(apk)],
            capture_output=True, text=True, timeout=60,
        ).stdout
    except Exception:
        return None, None
    kode = re.search(r"versionCode='(\d+)'", ud)
    navn = re.search(r"versionName='([^']*)'", ud)
    return (int(kode.group(1)) if kode else None,
            navn.group(1) if navn else None)


def hovedet(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk", required=True, help="sti til den byggede APK")
    p.add_argument("--version", required=True)
    p.add_argument("--version-code", required=True, type=int)
    p.add_argument("--notes", required=True, help="hvad brugeren får ud af det — i klar tekst")
    p.add_argument("--host", default="", help="fx bs@10.0.0.39; tom = lokalt")
    p.add_argument("--dir", default="~/.jarvis-v2/mobile")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)

    apk = Path(a.apk)
    if not apk.is_file():
        raise SystemExit(f"findes ikke: {apk}")
    kontroller_apk_signatur(apk)

    # Er APK'en DEN version vi siger den er?
    #
    # Målt 13/9-2026: nej. `app.json` blev bumpet til 0.2.65/166, men projektet
    # er prebuild-ejected, så `android/app/build.gradle` er den eneste kilde
    # APK'en bygges fra — og den stod stadig på 0.2.63/164. To udgivelser gik
    # igennem med et tal de ikke havde dækning for.
    #
    # Intet så forkert ud undervejs: bundlen HAVDE den nye kode, byte-kontrollen
    # nedenfor sagde god for filen, og telefonen installerede den uden brok.
    # Kun `versionCode` stod stille, så appen blev ved med at tilbyde den
    # opdatering den lige havde taget. To gange.
    #
    # Byte-kontrollen svarer på «kom filen uskadt frem». Den her svarer på «er
    # det den version vi tror» — og det var det andet spørgsmål der manglede.
    faktisk_kode, faktisk_navn = apk_version(apk)
    if faktisk_kode is None:
        print("ADVARSEL: aapt2 ikke fundet — APK'ens egen version er IKKE efterprøvet")
    else:
        print(f"APK'ens egen version: {faktisk_navn} / {faktisk_kode}")
        if faktisk_kode != a.version_code or faktisk_navn != a.version:
            raise SystemExit(
                f"AFVIGELSE: APK'en er {faktisk_navn}/{faktisk_kode}, men du udgiver "
                f"den som {a.version}/{a.version_code}.\n"
                f"  Ret android/app/build.gradle (versionCode + versionName) og byg igen.\n"
                f"  app.json alene er IKKE nok — den fodrer ikke det native build."
            )

    # Bærer APK'en KUN arm64-v8a?
    #
    # Målt 6/10-2026 (og igen med 234'eren, codex 7190cb5e3): bygges der uden
    # `-PreactNativeArchitectures=arm64-v8a`, kommer alle fire arkitekturer med,
    # og filen bliver 2,7x for stor — 156 MB mod 58 MB. Det er ikke kosmetik:
    # Bjørn henter den over mobilnettet.
    #
    # Kommandoen UDEN flaget virker også, så fejlen er TAVS. Jeg byggede selv
    # 279 uden flaget, selvom kommandoen stod i QUICK_FACTS. Derfor står
    # kontrollen her, hvor den ikke kan springes over.
    import zipfile

    arkitekturer = sorted({
        dele[1]
        for i in zipfile.ZipFile(apk).infolist()
        if i.filename.startswith("lib/") and len(dele := i.filename.split("/")) > 1
    })
    print(f"arkitekturer i APK: {arkitekturer}")
    if arkitekturer != ["arm64-v8a"]:
        raise SystemExit(
            f"AFVIGELSE: APK'en bærer {arkitekturer} — den skal kun bære arm64-v8a.\n"
            f"  Byg om med: ./gradlew :app:assembleRelease -PreactNativeArchitectures=arm64-v8a\n"
            f"  Bjørns telefon er arm64-only; de øvrige arkitekturer gør filen ~2,7x for stor."
        )

    host = a.host or None
    maal = a.dir
    navn = apk_navn(a.version_code)
    digest = hashlib.sha256()
    with apk.open("rb") as kilde:
        for chunk in iter(lambda: kilde.read(1024 * 1024), b""):
            digest.update(chunk)
    sha256 = digest.hexdigest()

    # Serialise publisher transactions on the destination. A crash leaves the
    # lock directory in place; an operator must inspect it before removing it.
    lock_root = '"$HOME"/' + shlex.quote(maal[2:].rstrip('/')) if maal.startswith('~/') else shlex.quote(maal.rstrip('/'))
    lock_path = f"{lock_root}/.publish.lock"
    if not a.dry_run:
        _kald(host, f"mkdir -- {lock_path}", dry=False)
    try:
        # Manifestet FØR vi rører noget — det er det der udpeger «den forrige».
        raa = _kald(host, f"cat {maal}/latest.json 2>/dev/null || true", dry=False)
        try:
            forrige = str(json.loads(raa).get("filename") or "") or None
        except Exception:
            forrige = None
        print(f"forrige udgave: {forrige or '(ingen)'}")

        # Stage bytes under a fresh name, verify, then install without overwriting an
        # existing version. Hard links make the create-if-absent step atomic on the
        # destination filesystem; the temporary file is in that same directory.
        print(f"lægger op: {navn} ({apk.stat().st_size / 1048576:.0f} MB)")
        if not a.dry_run:
            staging = f".jarvis-upload-{uuid.uuid4().hex}.tmp"
            dest = f"{host}:{maal}/{staging}" if host else f"{maal}/{staging}"
            argv_scp = ["scp", "-q", str(apk), dest] if host else ["cp", str(apk), Path(maal).expanduser() / staging]
            try:
                res = subprocess.run([str(x) for x in argv_scp], capture_output=True, text=True)
                if res.returncode != 0:
                    raise SystemExit(f"upload fejlede: {res.stderr.strip()}")
                staged_hash = _kald(host, f"sha256sum {maal}/{staging}", dry=False).split()[0]
                if staged_hash != sha256:
                    raise SystemExit("AFVIGELSE: uploadet APK matcher ikke SHA-256")
                _kald(host, f"ln {maal}/{staging} {maal}/{navn} 2>/dev/null || test -f {maal}/{navn}", dry=False)
                target_hash = _kald(host, f"sha256sum {maal}/{navn}", dry=False).split()[0]
                if target_hash != sha256:
                    raise SystemExit("AFVIGELSE: versionsnummer findes allerede med andre APK-bytes")
            finally:
                _kald(host, f"rm -f -- {maal}/{staging}", dry=False)
        else:
            print(f"  [dry-run] scp {apk} → {maal}/{navn}")

        # Gem det gamle manifest ved siden af. At beholde den forrige APK er kun
        # den halve rullebane — uden manifestet skal det skrives i hånden igen.
        # Navnet fandtes allerede i mappen fra tidligere håndarbejde; det genbruges.
        _kald(host, f"test -f {maal}/latest.json && cp {maal}/latest.json {maal}/latest.json.forrige || true",
              dry=a.dry_run)

        manifest = json.dumps({
            "version": a.version, "version_code": a.version_code,
            "notes": a.notes, "filename": navn, "sha256": sha256,
        }, ensure_ascii=False)
        manifest_tmp = f".jarvis-manifest-{uuid.uuid4().hex}.tmp"
        try:
            _kald(host, f"cat > {maal}/{manifest_tmp} <<'JSON'\n{manifest}\nJSON", dry=a.dry_run)
            _kald(host, f"mv -f -- {maal}/{manifest_tmp} {maal}/latest.json", dry=a.dry_run)
        finally:
            if not a.dry_run:
                _kald(host, f"rm -f -- {maal}/{manifest_tmp}", dry=False)

        filer = [f for f in _kald(host, f"ls -1 {maal} 2>/dev/null", dry=False).split() if f]
        if a.dry_run and navn not in filer:
            filer.append(navn)          # så oprydningen kan vises realistisk
        behold, slet = vaelg_hvad_der_slettes(filer, navn, forrige)
        print("beholder: " + ", ".join(behold))
        if slet:
            print("sletter:  " + ", ".join(slet))
            _kald(host, "rm -f -- " + " ".join(f"{maal}/{f}" for f in slet), dry=a.dry_run)
        else:
            print("sletter:  (intet)")

        if a.dry_run:
            return 0

        # Efterprøv at det der ligger der, ER det manifestet lover.
        tjek = _kald(host, f"cat {maal}/latest.json; echo; stat -c%s {maal}/{navn}", dry=False).strip().splitlines()
        stoerrelse = int(tjek[-1])
        if stoerrelse != apk.stat().st_size:
            raise SystemExit(f"AFVIGELSE: {navn} er {stoerrelse} bytes, kilden er {apk.stat().st_size}")
        print(f"efterprøvet: {navn} {stoerrelse} bytes; SHA-256 blev kontrolleret før manifestet")
        print("ingen service genstartet: manifestet læses ved hvert kald")
        if len(behold) > 1:
            print(f"rul tilbage med:  cp {maal}/latest.json.forrige {maal}/latest.json")
        return 0
    finally:
        if not a.dry_run:
            _kald(host, f"rmdir -- {lock_path}", dry=False)


if __name__ == "__main__":
    sys.exit(hovedet())
