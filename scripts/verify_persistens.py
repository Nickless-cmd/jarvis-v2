#!/usr/bin/env python
"""Vagt: et nyt varigt format skal skrives ind i registret med en dato.

## Hvorfor (20/9-2026)

DeepSeek-harness indførte `docs/persistence-changes/`: hver ændring i et
persisteret format får en DATERET record med en tvungen klassifikation —
tilføj et valgfrit felt er `same-version`; gør et felt påkrævet, omdøb eller
fjern er `version-bump`. Uden en record går ændringen ikke igennem.

Samme dag jeg læste det, havde jeg selv indført et nyt varigt format —
`device_presence.json`, med en håndskrevet «ignorér ukendte felter»-regel —
uden at registrere det nogen steder. Der var intet sted at registrere det.

Målt: 47 varige nøgler under `state_store`, spredt over hele træet, uden en
samlet fortegnelse. Ingen kunne svare på «hvad skriver vi egentlig til
disken, og hvem ejer det» uden at grepe.

## Hvad den kan — og ikke kan

Den kan se at en NØGLE opstår eller forsvinder, og kræve at den står i
registret med en ejer, en beskrivelse og en dato.

Den kan **ikke** se at et FELT inde i en nøgle skifter form. Deres mekanisme
kan, fordi TypeScript giver dem en typegraf at hashe; Python-dicts giver
ingen. Det er en ægte begrænsning og ikke noget der bliver sandt af at blive
fortiet: registret fanger nye formater, ikke ændrede felter.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
from collections import defaultdict
from pathlib import Path

ROD = Path(__file__).resolve().parents[1]
REGISTER = ROD / "docs/persistens/register.json"
OMRAADER = ("core", "apps/api", "scripts")
SKRIVERE = ("save_json", "save_json_strict", "save_json_private")
LAESERE = ("load_json", "load_json_private")

#: Append-only JSONL skrives ikke gennem `save_json` — de åbnes med
#: `.open("a")`. Uden dette var de usynlige for registret (målt 2/12-2026:
#: `flade_log.jsonl` og `visible_svar_dublet_log.jsonl` manglede begge,
#: mens testen meldte grønt fordi detektoren intet kunne se).
JSONL_ENDELSE = ".jsonl"


def _strengkonstanter(traeet: ast.Module) -> dict[str, str]:
    """Modul-globale strenge, så `save_json(_NAVN, …)` kan slås op."""
    ud = {}
    for n in traeet.body:
        if not isinstance(n, (ast.Assign, ast.AnnAssign)):
            continue
        if isinstance(n, ast.Assign):
            if len(n.targets) != 1 or not isinstance(n.targets[0], ast.Name):
                continue
            navn = n.targets[0].id
        else:
            if not isinstance(n.target, ast.Name):
                continue
            navn = n.target.id
        if isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
            ud[navn] = n.value.value
        # `_LOG_PATH = STATE_DIR / "x.jsonl"` er den form modulerne faktisk
        # bruger — uden denne gren er de usynlige (målt 2/12-2026).
        elif (isinstance(n.value, ast.BinOp)
                and isinstance(n.value.op, ast.Div)
                and isinstance(n.value.right, ast.Constant)
                and isinstance(n.value.right.value, str)):
            ud[navn] = n.value.right.value
    return ud


def _jsonl_stier(traeet: ast.Module, konst: dict[str, str]) -> set[str]:
    """Filnavne på JSONL-filer der ÅBNES til skrivning i modulet.

    To former dækkes, fordi det er dem træet faktisk bruger:
    `_LOG_PATH.open("a", …)` (en modulkonstant) og
    `(log_dir / "navn.jsonl").open("a", …)` (et udtryk).
    """
    fundet: set[str] = set()
    for n in ast.walk(traeet):
        if not isinstance(n, ast.Call):
            continue
        aabner = getattr(n.func, "attr", "")
        if aabner != "open":
            continue
        tilstand = ""
        if len(n.args) >= 1 and isinstance(n.args[0], ast.Constant):
            tilstand = str(n.args[0].value or "")
        for kw in n.keywords:
            if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                tilstand = str(kw.value.value or "")
        if "a" not in tilstand and "w" not in tilstand:
            continue
        navn = _filnavn_fra(n.func.value, konst)
        if navn.endswith(JSONL_ENDELSE):
            fundet.add(navn)
    return fundet


def _filnavn_fra(udtryk: ast.AST, konst: dict[str, str]) -> str:
    """Træk det sidste filnavn ud af `_LOG_PATH` eller `dir / "x.jsonl"`."""
    if isinstance(udtryk, ast.Name):
        return konst.get(udtryk.id, "")
    if isinstance(udtryk, ast.BinOp) and isinstance(udtryk.op, ast.Div):
        hoejre = udtryk.right
        if isinstance(hoejre, ast.Constant) and isinstance(hoejre.value, str):
            return hoejre.value
        if isinstance(hoejre, ast.Name):
            return konst.get(hoejre.id, "")
    return ""


def noegler_i_traeet() -> dict[str, set[str]]:
    """nøgle -> filer der skriver eller læser den."""
    fundet: dict[str, set[str]] = defaultdict(set)
    for omraade in OMRAADER:
        for p in (ROD / omraade).rglob("*.py"):
            if "__pycache__" in str(p):
                continue
            try:
                traeet = ast.parse(p.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError, OSError):
                continue  # ikke-parsende filer fanges af compileall
            konst = _strengkonstanter(traeet)
            for n in ast.walk(traeet):
                if not isinstance(n, ast.Call) or not n.args:
                    continue
                navn = getattr(n.func, "id", "") or getattr(n.func, "attr", "")
                if navn not in SKRIVERE + LAESERE:
                    continue
                a = n.args[0]
                noegle = ""
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    noegle = a.value
                elif isinstance(a, ast.Name):
                    noegle = konst.get(a.id, "")
                if noegle:
                    fundet[noegle].add(str(p.relative_to(ROD)))
            for navn in _jsonl_stier(traeet, konst):
                fundet[navn].add(str(p.relative_to(ROD)))
    return dict(fundet)


#: Beskrivelser der ikke siger noget. Tolereres for de 47 formater der var
#: der da registret blev oprettet; forbudt for nye.
TOM_BESKRIVELSE = "UDFYLD"


def _modulbeskrivelse(rel_sti: str) -> str:
    """Første linje af ejerens modul-docstring, eller en UDFYLD-plads."""
    try:
        traeet = ast.parse((ROD / rel_sti).read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError, OSError):
        # Ejeren kan ikke læses; så bliver beskrivelsen et efterslæb frem for
        # et gæt. Årsagen står i selve teksten der havner i registret.
        return f"{TOM_BESKRIVELSE}: kunne ikke læse {rel_sti}"
    doc = (ast.get_docstring(traeet) or "").strip().splitlines()
    return doc[0].strip() if doc else f"{TOM_BESKRIVELSE}: {rel_sti} har ingen docstring"


def _register() -> dict[str, dict]:
    try:
        return json.loads(REGISTER.read_text(encoding="utf-8"))["formater"]
    except (OSError, json.JSONDecodeError, KeyError):
        return {}   # intet register endnu = alt er nyt


#: Metoder hvis første argument ER SQL der køres.
SQL_KALD = ("execute", "executemany", "executescript")

#: Kommentarer og værdi-literaler i SQL. Én samlet alternation, så `--` inde i
#: en literal ikke læses som en kommentar (og omvendt).
_SQL_STOEJ = re.compile(r"--[^\n]*|/\*.*?(?:\*/|\Z)|'(?:[^']|'')*'", re.DOTALL)

#: Pladsholder for en værdi der først kendes ved kørsel (`f"... {x}"`).
_UKENDT = "\x00"


def _egne_noder(scope: ast.AST):
    """Noderne i et scope uden at gå ind i indlejrede funktioner og klasser."""
    koe = list(ast.iter_child_nodes(scope))
    while koe:
        n = koe.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef,
                              ast.ClassDef, ast.Lambda)):
            koe.extend(ast.iter_child_nodes(n))


def _sql_tekst(udtryk: ast.AST, navne: dict[str, ast.AST | None],
               set_foer: frozenset[str] = frozenset()) -> str:
    """Den statisk kendte tekst i et SQL-argument."""
    if isinstance(udtryk, ast.Constant) and isinstance(udtryk.value, str):
        return udtryk.value
    if isinstance(udtryk, ast.JoinedStr):
        return "".join(_sql_tekst(d, navne, set_foer) for d in udtryk.values)
    if isinstance(udtryk, ast.BinOp) and isinstance(udtryk.op, ast.Add):
        return (_sql_tekst(udtryk.left, navne, set_foer)
                + _sql_tekst(udtryk.right, navne, set_foer))
    if isinstance(udtryk, ast.Name) and udtryk.id not in set_foer:
        vaerdi = navne.get(udtryk.id)
        if vaerdi is not None:
            return _sql_tekst(vaerdi, navne, set_foer | {udtryk.id})
    return _UKENDT


def _bindinger(scope: ast.AST) -> dict[str, ast.AST | None]:
    """navn -> udtryk; ``None`` når navnet ikke har én entydig værdi."""
    ud: dict[str, ast.AST | None] = {}
    if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
        ud = {a.arg: None for a in ast.walk(scope.args) if isinstance(a, ast.arg)}
    vaerdier = {}
    for n in _egne_noder(scope):
        if isinstance(n, ast.Assign) and len(n.targets) == 1:
            vaerdier[id(n.targets[0])] = n.value
        elif isinstance(n, ast.AnnAssign) and n.value is not None:
            vaerdier[id(n.target)] = n.value
    for n in _egne_noder(scope):
        # AugAssign udelades bevidst: `sql += …` bevarer den oprindelige SQL.
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            if id(n) in vaerdier:
                ud[n.id] = None if n.id in ud else vaerdier[id(n)]
    return ud


def _koerte_sql(traeet: ast.Module) -> list[str]:
    """SQL der gives til et execute-kald, renset for kommentarer og literaler."""
    modul = _bindinger(traeet)
    ud: list[str] = []
    scopes = [traeet] + [n for n in ast.walk(traeet) if isinstance(
        n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for scope in scopes:
        navne = {**modul, **_bindinger(scope)}
        for n in _egne_noder(scope):
            if (isinstance(n, ast.Call) and n.args
                    and isinstance(n.func, ast.Attribute)
                    and n.func.attr in SQL_KALD):
                ud.append(_SQL_STOEJ.sub(" ", _sql_tekst(n.args[0], navne)))
    return ud


def _bruger_tabellen(sql: str, tabel: str) -> bool:
    """Er ``tabel`` — hele navnet — målet for en SQL-operation?"""
    operation = (r"\b(?:FROM|JOIN|INTO|UPDATE(?:\s+OR\s+\w+)?|"
                 r"(?:CREATE(?:\s+TEMP(?:ORARY)?)?|ALTER|DROP)\s+TABLE"
                 r"(?:\s+IF(?:\s+NOT)?\s+EXISTS)?)")
    navn = re.escape(tabel)
    maal = rf'(?:"{navn}"|`{navn}`|\[{navn}\]|{navn}(?![\w$.\x00]))'
    return re.search(rf"{operation}\s+(?:(?:main|temp)\.)?{maal}",
                     sql, re.IGNORECASE) is not None


def _i_ejer_filen(noegle: str, post: dict) -> bool:
    """Bruger ejer-filen stadig nøglen som tabel i en SQL-operation?

    ``noegler_i_traeet`` ser kun kald til ``save_json``/``load_json`` og
    ``.jsonl``-åbninger. Fire registrerede tabeller bruges i rå SQL
    og var derfor usynlige — de stod som «VÆK» mens koden skrev til dem
    (målt 16/12-2026: flade_late_tickets, discord_dm_attachment_journal,
    user_erasure_jobs, user_key_backend_provenance).

    Kun SQL der gives til ``execute*`` tæller. En kommentar, en docstring eller
    en ubrugt streng må ikke skjule et forældreløst format. Grænsen: kaldet ses
    statisk, så en funktion ingen kalder tæller stadig, og et tabelnavn der
    først sættes ind ved kørsel tæller ikke.
    """
    ejer = str(post.get("ejer") or "")
    if not ejer:
        return False
    try:
        traeet = ast.parse((ROD / ejer).read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError, OSError):
        return False  # ejeren kan ikke læses: så er brugen ikke dokumenteret
    return any(_bruger_tabellen(sql, noegle) for sql in _koerte_sql(traeet))


def afvigelser() -> tuple[list[str], list[str]]:
    """(uregistrerede nøgler, registrerede nøgler ingen rører længere)."""
    i_koden = noegler_i_traeet()
    i_register = _register()
    nye = sorted(k for k in i_koden if k not in i_register)
    forsvundne = sorted(k for k in i_register if k not in i_koden
                        and not _i_ejer_filen(k, i_register[k]))
    return nye, forsvundne


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--skriv-register", action="store_true",
                   help="fastfrys de nuværende nøgler som register")
    a = p.parse_args(argv)

    if a.skriv_register:
        i_koden = noegler_i_traeet()
        gammelt = _register()
        i_dag = __import__("time").strftime("%Y-%m-%d")
        formater = {
            k: gammelt.get(k) or {
                "ejer": sorted(filer)[0],
                # Ejerens egen modul-docstring er ægte information og et
                # bedre udgangspunkt end en UDFYLD-plads, som ingen retter.
                "beskrivelse": _modulbeskrivelse(sorted(filer)[0]),
                "registreret": i_dag,
            }
            for k, filer in sorted(i_koden.items())
        }
        REGISTER.parent.mkdir(parents=True, exist_ok=True)
        REGISTER.write_text(json.dumps(
            {"_forklaring": "Varige formater under state_store. Et nyt format "
                            "skal stå her med ejer, beskrivelse og dato. "
                            "Registret fanger nye NØGLER, ikke ændrede felter.",
             "formater": formater}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
        print(f"verify-persistens: register skrevet — {len(formater)} formater.")
        return 0

    nye, forsvundne = afvigelser()
    tomme = sorted(k for k, v in _register().items()
                   if str(v.get("beskrivelse") or "").startswith(TOM_BESKRIVELSE))
    if not nye and not forsvundne:
        if tomme:
            print(f"verify-persistens: {len(_register())} formater registreret "
                  f"— {len(tomme)} mangler stadig en rigtig beskrivelse "
                  f"(efterslæb, blokerer ikke).")
            return 0
        print(f"verify-persistens: {len(_register())} formater, alle registreret.")
        return 0
    print("\n❌ VERIFY-PERSISTENS — et varigt format uden en registrering\n")
    for k in nye:
        print(f"  NY: «{k}» skrives til disken, men står ikke i registret")
    for k in forsvundne:
        print(f"  VÆK: «{k}» står i registret, men ingen rører den længere "
              f"— er der data på disken der skal ryddes?")
    print(f"\nSkriv den ind i {REGISTER.relative_to(ROD)} med ejer, beskrivelse "
          f"og dato (`--skriv-register` laver skabelonen), og overvej om "
          f"ændringen fortjener en note under docs/notes/.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
