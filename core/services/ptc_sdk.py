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

/** Deterministisk fejl fra et vaerktoejskald — baerer navnet paa det kald der fejlede. */
declare class ToolCallError extends Error {
  readonly name: "ToolCallError";
  readonly toolName: string;
  readonly code?: string;
  constructor(toolName: string, message: string, code?: string);
}

/** Send en eller flere vaerdier tilbage til modellen. Taaler cirkulaere referencer og ikke-JSON-vaerdier. */
declare function inspect(...values: unknown[]): void;
"""

#: Standardbudget i Unicode code points — matcher ``reference_contract.MODEL_INLINE_CHARS``.
DEFAULT_OUTPUT_BUDGET_CODE_POINTS = 8_000

#: Eksplicit vejledning til modellen ved afkortning, saa gennemfoerte handlinger ikke gentages.
TRUNCATION_NOTICE = (
    "Output blev afkortet pga. stoerrelsesgraensen. "
    "Gentag IKKE allerede gennemfoerte handlinger eller vaerktoejskald — "
    "brug det viste output eller hent det fulde resultat via reference-tokenet."
)


class ToolCallError(Exception):
    """Deterministisk fejl fra et mislykket vaerktoejskald med eksplicit ``toolName``."""

    def __init__(
        self, tool_name: str, message: str, *, code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.tool_name = str(tool_name)
        self.message = str(message)
        self.code = code

    @property
    def toolName(self) -> str:
        """JS/DSH-kompatibelt alias for ``tool_name``."""
        return self.tool_name


def code_point_len(text: str) -> int:
    """Antal Unicode code points i ``text`` (maaler tegn, ikke raa bytes)."""
    return len(text)


def utf8_byte_len(text: str) -> int:
    """Antal UTF-8-bytes for ``text`` (erstatning ved enlige surrogater)."""
    return len(text.encode("utf-8", errors="replace"))


def slice_code_points(
    text: str,
    max_code_points: int,
    *,
    max_utf8_bytes: int | None = None,
) -> tuple[str, bool]:
    """Klip ``text`` paa hele Unicode code points (og valgfrit UTF-8-byte-loft).

    Klipper ALDRIG midt i et multibyte-tegn; returvaerdien er altid gyldig UTF-8.
    Returnerer ``(klippet_tekst, blev_klippet)``.
    """
    if max_code_points <= 0 or (max_utf8_bytes is not None and max_utf8_bytes <= 0):
        return "", bool(text)
    truncated = False
    if len(text) > max_code_points:
        text = text[:max_code_points]
        truncated = True
    if max_utf8_bytes is not None:
        used_bytes = 0
        end_idx = 0
        for idx, ch in enumerate(text):
            ch_bytes = len(ch.encode("utf-8", errors="replace"))
            if used_bytes + ch_bytes > max_utf8_bytes:
                truncated = True
                break
            used_bytes += ch_bytes
            end_idx = idx + 1
        if end_idx < len(text):
            text = text[:end_idx]
            truncated = True
    return text, truncated


@dataclass(frozen=True)
class OutputSnapshot:
    """Budgetteret model-projektion fra ``OutputLedger``."""

    entries: tuple[Any, ...]
    omitted_entries: int
    error: str | None
    truncated: bool
    truncation_notice: str | None
    used_code_points: int
    used_utf8_bytes: int
    max_code_points: int
    full_result: str | None = None


class OutputLedger:
    """Code-point-sikkert output-regnskab med fejlprioritet foer logs.

    Bevarer 8.000-tegns modelprojektionen som standard (``DEFAULT_OUTPUT_BUDGET_CODE_POINTS``)
    og respekterer ``ReferenceContract``-tokens i ``full_result``. Naar budgettet strammer,
    reserveres fejlbeskeden ALTID foer logs/inspicerede vaerdier, og ved afkortning
    vedhaeftes ``TRUNCATION_NOTICE`` med eksplicit forbud mod at gentage gennemfoerte handlinger.
    """

    def __init__(
        self,
        *,
        max_code_points: int = DEFAULT_OUTPUT_BUDGET_CODE_POINTS,
        max_utf8_bytes: int | None = None,
    ) -> None:
        if max_code_points < 0:
            raise ValueError("max_code_points skal vaere >= 0")
        if max_utf8_bytes is not None and max_utf8_bytes < 0:
            raise ValueError("max_utf8_bytes skal vaere >= 0")
        self._max_code_points = int(max_code_points)
        self._max_utf8_bytes = None if max_utf8_bytes is None else int(max_utf8_bytes)
        self._entries: list[tuple[Any, str]] = []
        self._error: str | None = None
        self._external_truncated = False

    @property
    def max_code_points(self) -> int:
        """Maksimalt antal Unicode code points tilladt i projektionen."""
        return self._max_code_points

    @property
    def max_utf8_bytes(self) -> int | None:
        """Valgfrit UTF-8-byte-loft haandhaevet paa hele code points."""
        return self._max_utf8_bytes

    @property
    def error(self) -> str | None:
        """Registreret fejlbesked, eller ``None``."""
        return self._error

    def record(self, value: Any) -> None:
        """Tilfoej en inspiceret vaerdi eller log-post til regnskabet."""
        text = json.dumps(value, ensure_ascii=False, default=str)
        self._entries.append((value, text))

    def set_error(self, message: str) -> None:
        """Registrer en fejlbesked — reserveres ALTID foer logs ved projektion."""
        self._error = str(message)

    def mark_truncated(self) -> None:
        """Markér at raa capture allerede blev afkortet opstroems."""
        self._external_truncated = True

    def snapshot(self, *, full_result: str | None = None) -> OutputSnapshot:
        """Byg en deterministisk, code-point-sikker projektion inden for budgettet."""
        remaining_cp = self._max_code_points
        remaining_bytes = self._max_utf8_bytes

        error_text: str | None = None
        error_clipped = False
        used_cp = 0
        used_bytes = 0

        # 1. Fejlbeskeden reserverer budget FOER logs/inspicerede vaerdier.
        if self._error is not None:
            error_text, error_clipped = slice_code_points(
                self._error, remaining_cp, max_utf8_bytes=remaining_bytes,
            )
            err_cp = code_point_len(error_text)
            err_bytes = utf8_byte_len(error_text)
            used_cp += err_cp
            used_bytes += err_bytes
            remaining_cp -= err_cp
            if remaining_bytes is not None:
                remaining_bytes -= err_bytes

        # 2. Logs/inspicerede vaerdier faar kun den plads der er tilbage.
        shown: list[Any] = []
        omitted = 0
        for index, (value, text) in enumerate(self._entries):
            entry_cp = code_point_len(text)
            entry_bytes = utf8_byte_len(text)
            fits_cp = entry_cp <= remaining_cp
            fits_bytes = remaining_bytes is None or entry_bytes <= remaining_bytes
            if fits_cp and fits_bytes:
                shown.append(value)
                used_cp += entry_cp
                used_bytes += entry_bytes
                remaining_cp -= entry_cp
                if remaining_bytes is not None:
                    remaining_bytes -= entry_bytes
                continue
            head, _ = slice_code_points(
                text, remaining_cp, max_utf8_bytes=remaining_bytes,
            )
            if head:
                shown.append({
                    "truncated": True,
                    "index": index,
                    "chars": entry_cp,
                    "head": head,
                })
                head_cp = code_point_len(head)
                head_bytes = utf8_byte_len(head)
                used_cp += head_cp
                used_bytes += head_bytes
                remaining_cp -= head_cp
                if remaining_bytes is not None:
                    remaining_bytes -= head_bytes
            omitted = len(self._entries) - index
            break

        truncated = bool(self._external_truncated or error_clipped or omitted > 0)
        notice = TRUNCATION_NOTICE if truncated else None
        return OutputSnapshot(
            entries=tuple(shown),
            omitted_entries=omitted,
            error=error_text,
            truncated=truncated,
            truncation_notice=notice,
            used_code_points=used_cp,
            used_utf8_bytes=used_bytes,
            max_code_points=self._max_code_points,
            full_result=full_result,
        )

    def to_projection(self, *, full_result: str | None = None) -> dict[str, Any]:
        """Returnér projektionen som et model-klart dict (bevarer 8K + ReferenceContract)."""
        snap = self.snapshot(full_result=full_result)
        out: dict[str, Any] = {
            "inspected": list(snap.entries),
            "inspected_count": len(self._entries),
            "inspected_omitted": snap.omitted_entries,
            "truncated": snap.truncated,
            "used_code_points": snap.used_code_points,
            "used_utf8_bytes": snap.used_utf8_bytes,
        }
        if snap.error is not None:
            out["error"] = snap.error
        if snap.truncation_notice is not None:
            out["truncation_notice"] = snap.truncation_notice
        if snap.full_result is not None:
            out["full_result"] = snap.full_result
        return out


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
    if "bash_read" in behold:
        from core.services.ptc_bash_read import DEFINITION
        definitioner.append(DEFINITION)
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


_PREAMBLE_CORE = """\
import { writeSync as __rawWriteSync, readSync as __rawReadSync } from "node:fs";

// Captured intrinsics: bundet ved opstart FOER modelkode koerer, saa mutationer
// af JSON.stringify, Object.prototype, Array.prototype eller Function.prototype
// ikke kan forfalske serialisering, inspect() eller vaerktoejsbroen.
const __bind = Function.prototype.bind;
const __fnCall = Function.prototype.call;
const __uncurry = (fn) => __bind.call(__fnCall, fn);

const __jsonStringify = JSON.stringify;
const __jsonParse = JSON.parse;
const __hasOwn = __uncurry(Object.prototype.hasOwnProperty);
const __objToString = __uncurry(Object.prototype.toString);
const __objectKeys = Object.keys;
const __defineProperty = Object.defineProperty;
const __getOwnPropDesc = Object.getOwnPropertyDescriptor;
const __objectCreate = Object.create;
const __objectIs = Object.is;
const __isArray = Array.isArray;
const __arrayPush = __uncurry(Array.prototype.push);
const __arrayJoin = __uncurry(Array.prototype.join);
const __stringSlice = __uncurry(String.prototype.slice);
const __numberIsFinite = Number.isFinite;
const __numberIsNaN = Number.isNaN;
const __String = String;
const __Error = Error;
const __Set = Set;
const __setHas = __uncurry(Set.prototype.has);
const __setAdd = __uncurry(Set.prototype.add);
const __setDelete = __uncurry(Set.prototype.delete);
const __setValues = __uncurry(Set.prototype.values);
const __Map = Map;
const __mapGet = __uncurry(Map.prototype.get);
const __mapSet = __uncurry(Map.prototype.set);
const __mapDelete = __uncurry(Map.prototype.delete);
const __mapClear = __uncurry(Map.prototype.clear);
const __mapValues = __uncurry(Map.prototype.values);
const __mapEntries = __uncurry(Map.prototype.entries);
const __dateGetTime = __uncurry(Date.prototype.getTime);
const __dateToISOString = __uncurry(Date.prototype.toISOString);
const __regexpToString = __uncurry(RegExp.prototype.toString);
const __symbolToString = __uncurry(Symbol.prototype.toString);
const __bigintToString = __uncurry(BigInt.prototype.toString);
const __bufferFrom = __bind.call(Buffer.from, Buffer);
const __bufferAlloc = __bind.call(Buffer.alloc, Buffer);
const __bufferConcat = __bind.call(Buffer.concat, Buffer);
const __bufferIsBuffer = __bind.call(Buffer.isBuffer, Buffer);
const __bufferSubarray = __uncurry(Buffer.prototype.subarray);
const __bufferIndexOf = __uncurry(Buffer.prototype.indexOf);
const __bufferToString = __uncurry(Buffer.prototype.toString);
const __isView = ArrayBuffer.isView;
const __Promise = Promise;
const __setInterval = setInterval;
const __writeSync = __rawWriteSync;
const __readSync = __rawReadSync;

const __mapSizeDesc = __getOwnPropDesc(Map.prototype, "size");
const __mapSize = __mapSizeDesc && __mapSizeDesc.get ? __uncurry(__mapSizeDesc.get) : null;
const __setSizeDesc = __getOwnPropDesc(Set.prototype, "size");
const __setSize = __setSizeDesc && __setSizeDesc.get ? __uncurry(__setSizeDesc.get) : null;
const __regexpSourceDesc = __getOwnPropDesc(RegExp.prototype, "source");
const __regexpSource = __regexpSourceDesc && __regexpSourceDesc.get ? __uncurry(__regexpSourceDesc.get) : null;
const __mapIterNext = __uncurry(Object.getPrototypeOf(new Map()[Symbol.iterator]()).next);
const __setIterNext = __uncurry(Object.getPrototypeOf(new Set()[Symbol.iterator]()).next);

const __MAX_DEPTH = 64;

const __isDate = (v) => { try { __dateGetTime(v); return true; } catch { return false; } };
const __isRegExp = (v) => { try { return __regexpSource !== null && typeof __regexpSource(v) === "string"; } catch { return false; } };
const __isMap = (v) => { try { return __mapSize !== null && typeof __mapSize(v) === "number"; } catch { return false; } };
const __isSet = (v) => { try { return __setSize !== null && typeof __setSize(v) === "number"; } catch { return false; } };

const __safeString = (v) => {
  try {
    if (typeof v === "string") return v;
    if (typeof v === "symbol") return __symbolToString(v);
    if (typeof v === "bigint") return __bigintToString(v) + "n";
    return __String(v);
  } catch {
    return "[Unprintable]";
  }
};

// Sikker JSON-serialisering med captured intrinsics:
// - kalder KUN __jsonStringify paa primitive strenge/tal (aldrig paa objekter,
//   saa en muteret Object.prototype.toJSON / Array.prototype.toJSON ignoreres)
// - haandterer cirkulaere referencer, BigInt, Symbol, undefined, Function,
//   NaN, Infinity, Date, RegExp, Map, Set, Error/ToolCallError og kaste-getters
//   uden nogensinde at kaste.
const __safeJson = (value, seen, depth) => {
  if (depth > __MAX_DEPTH) return '"[MaxDepth]"';
  if (value === null) return "null";
  const kind = typeof value;
  if (kind === "boolean") return value ? "true" : "false";
  if (kind === "number") {
    if (__numberIsNaN(value)) return '"[NaN]"';
    if (!__numberIsFinite(value)) return value > 0 ? '"[Infinity]"' : '"[-Infinity]"';
    if (__objectIs(value, -0)) return "0";
    return __jsonStringify(value);
  }
  if (kind === "string") return __jsonStringify(value);
  if (kind === "undefined") return '"[Undefined]"';
  if (kind === "bigint") return __jsonStringify(__bigintToString(value) + "n");
  if (kind === "symbol") return __jsonStringify("[" + __symbolToString(value) + "]");
  if (kind === "function") {
    let fname = "anonymous";
    try {
      if (typeof value.name === "string" && value.name.length > 0) fname = value.name;
    } catch {}
    return __jsonStringify("[Function: " + fname + "]");
  }
  if (__setHas(seen, value)) return '"[Circular]"';
  __setAdd(seen, value);
  try {
    if (__isDate(value)) {
      const t = __dateGetTime(value);
      return __numberIsNaN(t) ? '"[Invalid Date]"' : __jsonStringify(__dateToISOString(value));
    }
    if (__isRegExp(value)) {
      return __jsonStringify(__regexpToString(value));
    }
    if (value instanceof __Error || __objToString(value) === "[object Error]") {
      const errParts = [];
      let ename = "Error";
      let emsg = "";
      try { if (typeof value.name === "string") ename = value.name; } catch {}
      try { if (typeof value.message === "string") emsg = value.message; } catch {}
      __arrayPush(errParts, '"name":' + __jsonStringify(ename));
      __arrayPush(errParts, '"message":' + __jsonStringify(emsg));
      try {
        if (__hasOwn(value, "toolName") && typeof value.toolName === "string") {
          __arrayPush(errParts, '"toolName":' + __jsonStringify(value.toolName));
        }
        if (__hasOwn(value, "code") && value.code !== undefined) {
          __arrayPush(errParts, '"code":' + __jsonStringify(__safeString(value.code)));
        }
      } catch {}
      return "{" + __arrayJoin(errParts, ",") + "}";
    }
    if (__isArray(value)) {
      const len = value.length;
      const parts = [];
      for (let i = 0; i < len; i++) {
        if (!__hasOwn(value, i)) {
          __arrayPush(parts, '"[Empty]"');
          continue;
        }
        let item;
        try { item = value[i]; }
        catch { __arrayPush(parts, '"[Unreadable]"'); continue; }
        __arrayPush(parts, __safeJson(item, seen, depth + 1));
      }
      return "[" + __arrayJoin(parts, ",") + "]";
    }
    if (__isMap(value)) {
      const entries = [];
      const iter = __mapEntries(value);
      for (;;) {
        const step = __mapIterNext(iter);
        if (step.done) break;
        const pair = step.value;
        __arrayPush(entries, "[" + __safeJson(pair[0], seen, depth + 1) + "," + __safeJson(pair[1], seen, depth + 1) + "]");
      }
      return '{"__type":"Map","entries":[' + __arrayJoin(entries, ",") + "]}";
    }
    if (__isSet(value)) {
      const vals = [];
      const iter = __setValues(value);
      for (;;) {
        const step = __setIterNext(iter);
        if (step.done) break;
        __arrayPush(vals, __safeJson(step.value, seen, depth + 1));
      }
      return '{"__type":"Set","values":[' + __arrayJoin(vals, ",") + "]}";
    }
    if (__bufferIsBuffer(value) || __isView(value)) {
      const tag = __objToString(value);
      const label = __bufferIsBuffer(value) ? "Buffer" : __stringSlice(tag, 8, -1);
      return __jsonStringify("[" + label + "(" + value.byteLength + ")]");
    }
    let keys;
    try { keys = __objectKeys(value); }
    catch { return '"[Unreadable]"'; }
    const parts = [];
    for (let i = 0; i < keys.length; i++) {
      const k = keys[i];
      let v;
      try { v = value[k]; }
      catch {
        __arrayPush(parts, __jsonStringify(k) + ':"[Unreadable]"');
        continue;
      }
      __arrayPush(parts, __jsonStringify(k) + ":" + __safeJson(v, seen, depth + 1));
    }
    return "{" + __arrayJoin(parts, ",") + "}";
  } catch {
    return '"[Unserializable]"';
  } finally {
    __setDelete(seen, value);
  }
};

class ToolCallError extends __Error {
  constructor(toolName, message, code) {
    const t = typeof toolName === "string" ? toolName : __safeString(toolName ?? "");
    const m = typeof message === "string" ? message : __safeString(message ?? "kaldet blev afvist");
    super(m);
    __defineProperty(this, "name", { value: "ToolCallError", enumerable: true, configurable: true, writable: false });
    __defineProperty(this, "toolName", { value: t, enumerable: true, configurable: true, writable: false });
    if (code !== undefined) {
      __defineProperty(this, "code", { value: __safeString(code), enumerable: true, configurable: true, writable: false });
    }
  }
}

__defineProperty(globalThis, "ToolCallError", {
  value: ToolCallError,
  writable: false,
  configurable: false,
  enumerable: false,
});

const __send = (frame) => {
  const bytes = __bufferFrom(frame + "\\n", "utf8");
  for (let n = 0; n < bytes.length; ) n += __writeSync(__OUT_FD__, bytes, n);
};

function __inspect() {
  for (let i = 0; i < arguments.length; i++) {
    const seen = new __Set();
    const encoded = __safeJson(arguments[i], seen, 0);
    __send('{"value":' + encoded + "}");
  }
}

__defineProperty(globalThis, "inspect", {
  value: __inspect,
  writable: false,
  configurable: false,
  enumerable: false,
});
"""

_PREAMBLE_BRIDGE = """\
const __pending = new __Map();
let __seq = 0;
let __rx = { data: __bufferAlloc(0), pos: 0 };

const __failAll = (message) => {
  const iter = __mapValues(__pending);
  for (;;) {
    const step = __mapIterNext(iter);
    if (step.done) break;
    const slot = step.value;
    slot.reject(new ToolCallError(slot.tool, message, "BRIDGE_ERROR"));
  }
  __mapClear(__pending);
};

const __drain = () => {
  for (;;) {
    const idx = __bufferIndexOf(__rx.data, 10, __rx.pos);
    if (idx < 0) return;
    const line = __bufferToString(__bufferSubarray(__rx.data, __rx.pos, idx), "utf8");
    __rx.pos = idx + 1;
    if (!line.length) continue;
    let frame;
    try { frame = __jsonParse(line); } catch { continue; }
    if (!frame || typeof frame.reply !== "number") continue;
    const slot = __mapGet(__pending, frame.reply);
    if (slot === undefined) continue;
    __mapDelete(__pending, frame.reply);
    if (frame.ok) {
      slot.resolve(frame.value);
    } else {
      const msg = typeof frame.error === "string" ? frame.error : "kaldet blev afvist";
      const code = typeof frame.code === "string" ? frame.code : undefined;
      slot.reject(new ToolCallError(slot.tool, msg, code));
    }
    if (__mapSize !== null ? __mapSize(__pending) === 0 : __pending.size === 0) __pollUnref();
  }
};

const __pump = () => {
  for (;;) {
    const chunk = __bufferAlloc(65536);
    let n;
    try { n = __readSync(__in, chunk, 0, chunk.length, null); }
    catch (e) {
      if (e && (e.code === "EAGAIN" || e.code === "EWOULDBLOCK")) return;
      __failAll("vaerktoejsbroen fejlede: " + (e && e.message ? e.message : "ukendt"));
      return;
    }
    if (typeof n !== "number") return;
    if (n <= 0) { __failAll("vaerktoejsbroen blev lukket"); return; }
    __rx.data = __bufferConcat([__bufferSubarray(__rx.data, __rx.pos), __bufferSubarray(chunk, 0, n)]);
    __rx.pos = 0;
    __drain();
  }
};

const __poll = __setInterval(__pump, 2);
const __pollRef = __bind.call(__poll.ref, __poll);
const __pollUnref = __bind.call(__poll.unref, __poll);
__pollUnref();

const __call = (tool, args) => {
  const id = ++__seq;
  const seen = new __Set();
  const payload = '{"call":' + id + ',"tool":' + __jsonStringify(tool)
    + ',"arguments":' + __safeJson(args === undefined ? __objectCreate(null) : args, seen, 0) + "}";
  return new __Promise((resolve, reject) => {
    __mapSet(__pending, id, { resolve, reject, tool });
    __pollRef();
    __send(payload);
  });
};

const __tools = __objectCreate(null);
for (let i = 0; i < __names.length; i++) {
  const name = __names[i];
  __tools[name] = (args) => __call(name, args);
}
__defineProperty(globalThis, "tools", {
  value: __tools,
  writable: false,
  configurable: false,
  enumerable: false,
});
"""


def generate_sdk_preamble(
    *,
    fd_out: int | None = None,
    fd_in: int | None = None,
    tools: Iterable[str] = (),
    emit_ready: bool | None = None,
) -> str:
    """Generer ESM-SDK-preamble med captured intrinsics, variadisk ``inspect`` og ``ToolCallError``.

    Fanger ``JSON.stringify``, ``JSON.parse``, ``Object.prototype``-opslag og
    ``inspect`` ved opstart foer modelkode koerer. Hvis ``fd_in`` angives,
    tilfoejes vaerktoejsbroen hvor afviste kald deterministisk kaster
    ``ToolCallError`` med ``toolName``.
    """
    out_fd = 1 if fd_out is None else int(fd_out)
    send_ready = (fd_out is not None) if emit_ready is None else bool(emit_ready)
    parts = [_PREAMBLE_CORE.replace("__OUT_FD__", str(out_fd))]
    if send_ready:
        parts.append('__send(\'{"ready":true}\');\n')
    if fd_in is not None:
        tool_list = sorted({str(t) for t in tools if str(t).strip()})
        parts.append(f"const __in = {int(fd_in)};\n")
        parts.append(f"const __names = {json.dumps(tool_list, ensure_ascii=False)};\n")
        parts.append(_PREAMBLE_BRIDGE)
    return "".join(parts)
