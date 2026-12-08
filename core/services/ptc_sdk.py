"""Typet TypeScript-SDK genereret fra tool-registryet — MN-EIU PT-001.

Spec: «registry generates typed arguments and canonical return values; model
calls `run_code({code, description})`». Dette modul er KUN generatoren. Det
hverken koerer kode eller kalder vaerktoejer; sandkasse og `run_code` bor andre
steder.

Kilden er `core.tools.simple_tools.get_tool_definitions()` — samme filtrerede
katalog (rolle, scope, udrulnings-gate) som modellen faar annonceret. Der holdes
ingen kopi.

Determinisme: samme definitioner giver byte-identisk output. Vaerktoejer,
properties, udeladelser og union-medlemmer (`enum`, `type`, `oneOf`) sorteres.
Det sidste er noedvendigt: registryet bygger mindst et `enum` af en uordnet
samling, saa raekkefoelgen skifter med `PYTHONHASHSEED`. En union er uden orden.

Der gaettes ikke. Kan et skema ikke oversaettes trofast, udelades vaerktoejet
med en navngivet grund, som baade returneres og skrives i filens header. Hvor
skemaet selv intet kraever (fx `array` uden `items`), bliver typen `unknown`.

Returtypen: registryet angiver i dag ingen. Uden `function.returns` faar et
vaerktoej `Promise<ToolResult>`. Det er en KONTRAKT for bindingen i runtime —
handlerne selv returnerer `{"status": ...}`, saa den der binder `tools.*` skal
oversaette til `{ok}`-formen.
"""
from __future__ import annotations

import json
import math
import os
import re
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

SDK_FILENAME = "jarvis-tools.d.ts"

# Navngivne grunde til udeladelse. En grund kan have detaljer efter kolon.
MISSING_NAME = "missing_name"
DUPLICATE_NAME = "duplicate_name"
MISSING_SCHEMA = "missing_schema"
NON_OBJECT_SCHEMA = "non_object_schema"
INVALID_SCHEMA = "invalid_schema"
UNSUPPORTED_KEYWORD = "unsupported_keyword"
UNSUPPORTED_TYPE = "unsupported_type"
UNSUPPORTED_ENUM = "unsupported_enum"

# Noegleord der aendrer typen, og som generatoren ikke oversaetter. At ignorere
# dem ville give en signatur der lover noget andet end skemaet.
_UNSUPPORTED = (
    "$ref", "$dynamicRef", "not", "if", "then", "else",
    "patternProperties", "prefixItems", "dependentSchemas",
)
_PRIMITIVES = {
    "string": "string", "integer": "number", "number": "number",
    "boolean": "boolean", "null": "null",
}
_IDENTIFIER = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*\Z")

_HEADER = (
    "// AUTO-GENERERET af core/services/ptc_sdk.py — MAA IKKE REDIGERES.\n"
    "// Aendr tool-registryet og generer igen; haandrettelser overskrives.\n"
)
_PRELUDE = """\
/** Kanonisk resultat for vaerktoejer uden deklareret returtype. */
type ToolResult =
  | { ok: true; [key: string]: unknown }
  | { ok: false; error: string };
"""


@dataclass(frozen=True)
class OmittedTool:
    name: str
    reason: str


@dataclass(frozen=True)
class PtcSdk:
    source: str
    tool_names: tuple[str, ...]
    omitted: tuple[OmittedTool, ...]


class _Untypable(Exception):
    """Skemaet kan ikke oversaettes; beskeden er den navngivne grund."""


def _literal(value: Any) -> str:
    if value is None or isinstance(value, (str, bool, int)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, float) and math.isfinite(value):
        return json.dumps(value)
    raise _Untypable(f"{UNSUPPORTED_ENUM}: {type(value).__name__}")


def _key(name: str) -> str:
    return name if _IDENTIFIER.match(name) else json.dumps(name, ensure_ascii=False)


def _doc(text: Any, indent: str) -> str:
    """JSDoc-blok, eller tom streng. `*/` i teksten maa ikke lukke blokken."""
    if not isinstance(text, str) or not text.strip():
        return ""
    safe = text.replace("\r\n", "\n").replace("\r", "\n").replace("*/", "*\\/")
    lines = [line.rstrip() for line in safe.strip().split("\n")]
    if len(lines) == 1:
        return f"{indent}/** {lines[0]} */\n"
    body = "".join(f"{indent} *{' ' + line if line else ''}\n" for line in lines)
    return f"{indent}/**\n{body}{indent} */\n"


def _join(parts: list[str], operator: str) -> str:
    unique = sorted(set(parts))
    if len(unique) == 1:
        return unique[0]
    return operator.join(f"({p})" if operator == " & " else p for p in unique)


def _ts_type(schema: Any, indent: str) -> str:
    """Oversaet et JSON-skema til en TypeScript-type."""
    if schema is True:
        return "unknown"
    if schema is False:
        return "never"
    if not isinstance(schema, dict):
        raise _Untypable(f"{INVALID_SCHEMA}: {type(schema).__name__}")
    for word in _UNSUPPORTED:
        if word in schema:
            raise _Untypable(f"{UNSUPPORTED_KEYWORD}: {word}")

    if "const" in schema:
        return _literal(schema["const"])
    if "enum" in schema:
        values = schema["enum"]
        if not isinstance(values, list) or not values:
            raise _Untypable(f"{UNSUPPORTED_ENUM}: tom eller ikke en liste")
        return _join([_literal(v) for v in values], " | ")

    for word, operator in (("oneOf", " | "), ("anyOf", " | "), ("allOf", " & ")):
        if word not in schema:
            continue
        branches = schema[word]
        if not isinstance(branches, list) or not branches:
            raise _Untypable(f"{INVALID_SCHEMA}: {word} er ikke en liste")
        # Soeskende-struktur ved siden af en kombinator ville gaa tabt.
        if "properties" in schema or "items" in schema:
            raise _Untypable(f"{UNSUPPORTED_KEYWORD}: {word} med properties/items")
        return _join([_ts_type(b, indent) for b in branches], operator)

    kind = schema.get("type")
    if kind is None:
        if "properties" in schema or "additionalProperties" in schema:
            kind = "object"
        elif "items" in schema:
            kind = "array"
        else:
            return "unknown"
    if isinstance(kind, list):
        if not kind:
            raise _Untypable(f"{UNSUPPORTED_TYPE}: tom type-liste")
        return _join([_ts_type({**schema, "type": k}, indent) for k in kind], " | ")
    if not isinstance(kind, str):
        raise _Untypable(f"{UNSUPPORTED_TYPE}: {kind!r}")
    if kind in _PRIMITIVES:
        return _PRIMITIVES[kind]
    if kind == "array":
        items = schema.get("items", True)
        if isinstance(items, list):
            raise _Untypable(f"{UNSUPPORTED_KEYWORD}: tuple-items")
        return f"Array<{_ts_type(items, indent)}>"
    if kind == "object":
        return _ts_object(schema, indent)
    raise _Untypable(f"{UNSUPPORTED_TYPE}: {kind}")


def _ts_object(schema: dict, indent: str) -> str:
    properties = schema.get("properties", {})
    required = schema.get("required", [])
    if not isinstance(properties, dict):
        raise _Untypable(f"{INVALID_SCHEMA}: properties er ikke et objekt")
    if not isinstance(required, list) or not all(isinstance(r, str) for r in required):
        raise _Untypable(f"{INVALID_SCHEMA}: required er ikke en liste af navne")
    extra = schema.get("additionalProperties")

    names = sorted(set(properties) | set(required))
    if not names:
        if extra is False:
            return "Record<string, never>"
        value = "unknown" if extra is None else _ts_type(extra, indent)
        # Et eksplicit tomt `properties` betyder «ingen argumenter».
        if extra is None and "properties" in schema:
            return "Record<string, never>"
        return f"Record<string, {value}>"

    inner = indent + "  "
    out = "{\n"
    for name in names:
        prop = properties.get(name, True)
        out += _doc(prop.get("description") if isinstance(prop, dict) else None, inner)
        optional = "" if name in required else "?"
        out += f"{inner}{_key(name)}{optional}: {_ts_type(prop, inner)};\n"
    if extra is not None and extra is not False:
        # `unknown`: en snaevrere index-signatur ville kollidere med felterne.
        out += f"{inner}[key: string]: unknown;\n"
    return out + indent + "}"


def _method(function: dict, name: str) -> str:
    if "parameters" not in function or function["parameters"] is None:
        raise _Untypable(MISSING_SCHEMA)
    parameters = function["parameters"]
    if not isinstance(parameters, dict) or not parameters:
        raise _Untypable(MISSING_SCHEMA)
    if parameters.get("type") != "object":
        raise _Untypable(f"{NON_OBJECT_SCHEMA}: type={parameters.get('type')!r}")
    args = _ts_type(parameters, "  ")
    optional = "" if parameters.get("required") else "?"
    returns = function.get("returns")
    result = "ToolResult" if returns is None else _ts_type(returns, "  ")
    return (
        _doc(function.get("description"), "  ")
        + f"  {_key(name)}(args{optional}: {args}): Promise<{result}>;\n"
    )


def _function_of(definition: Any) -> dict:
    if not isinstance(definition, dict):
        return {}
    function = definition.get("function", definition)
    return function if isinstance(function, dict) else {}


def generate_sdk(definitions: list[dict[str, Any]]) -> PtcSdk:
    """Ren funktion: tool-definitioner ind, `.d.ts` og udeladelser ud."""
    omitted: list[OmittedTool] = []
    named: list[tuple[str, dict]] = []
    for definition in definitions:
        function = _function_of(definition)
        name = function.get("name")
        if not isinstance(name, str) or not name.strip():
            omitted.append(OmittedTool("<unavngivet>", MISSING_NAME))
            continue
        named.append((name, function))

    counts = Counter(name for name, _ in named)
    omitted += [OmittedTool(n, DUPLICATE_NAME) for n, c in counts.items() if c > 1]

    methods: list[str] = []
    included: list[str] = []
    for name, function in sorted(
        (item for item in named if counts[item[0]] == 1), key=lambda item: item[0]
    ):
        try:
            methods.append(_method(function, name))
        except _Untypable as exc:
            omitted.append(OmittedTool(name, str(exc)))
        except RecursionError:
            omitted.append(OmittedTool(name, f"{INVALID_SCHEMA}: for dybt"))
        else:
            included.append(name)

    omitted.sort(key=lambda o: (o.name, o.reason))
    header = _HEADER + f"// Vaerktoejer: {len(included)}. Udeladt: {len(omitted)}.\n"
    for item in omitted:
        # json.dumps holder navne/grunde med linjeskift inde i kommentaren.
        header += f"//   udeladt {json.dumps(item.name)}: {json.dumps(item.reason)}\n"
    source = (
        header + "\n" + _PRELUDE + "\ninterface Tools {\n"
        + "\n".join(methods)
        + "}\n\ndeclare const tools: Tools;\n"
    )
    return PtcSdk(source=source, tool_names=tuple(included), omitted=tuple(omitted))


def generate_sdk_from_registry(
    role: str | None = None, scope: str | None = None,
) -> PtcSdk:
    """Generer fra det levende registry.

    `role`/`scope` sendes uaendret til `get_tool_definitions`; None betyder den
    aktuelle konteksts autorisation. Angiv dem eksplicit naar output skal vaere
    reproducerbart paa tvaers af kontekster.
    """
    from core.tools.simple_tools import get_tool_definitions

    return generate_sdk(get_tool_definitions(role=role, scope=scope))


def generate_sdk_for_toolbox(
    names: Iterable[str], *, role: str | None = None, scope: str | None = None,
) -> PtcSdk:
    """Generér SDK for praecis de bindinger programmet FAAR — ikke kataloget.

    ``names`` er ``ptc_dispatch.bindings_for(ctx)``: den autoriserede toolbox
    efter mutationsbarrieren. Definitionerne hentes fra det levende registry, så
    beskrivelser og skemaer ikke kopieres, men kun de navne der faktisk kan
    kaldes tages med. Et værktøj der aldrig kan passere barrieren skal ikke stå
    i signaturfladen og love noget det ikke kan holde.
    """
    from core.tools.simple_tools import get_tool_definitions

    behold = {str(n) for n in names if str(n).strip()}
    definitioner = [
        d for d in get_tool_definitions(role=role, scope=scope)
        if str((_function_of(d) or {}).get("name") or "") in behold
    ]
    return generate_sdk(definitioner)


def write_sdk(sdk: PtcSdk, directory: str | os.PathLike[str]) -> Path:
    """Skriv SDK'et atomisk til `directory/jarvis-tools.d.ts`."""
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / SDK_FILENAME
    handle, temporary = tempfile.mkstemp(dir=target_dir, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(sdk.source.encode("utf-8"))
        os.chmod(temporary, 0o644)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return target
