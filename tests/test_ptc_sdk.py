"""PT-001: typet SDK-generator fra tool-registryet."""
from __future__ import annotations

import copy
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from core.services.ptc_sdk import (
    SDK_FILENAME,
    OmittedTool,
    generate_sdk,
    generate_sdk_from_registry,
    write_sdk,
)

ROOT = Path(__file__).resolve().parents[1]


def _tool(name, parameters, **extra):
    function = {"name": name, "description": "", **extra}
    if parameters is not None:
        function["parameters"] = parameters
    return {"type": "function", "function": function}


KNOWN = _tool(
    "central_cost",
    {
        "type": "object",
        "properties": {
            "window": {"type": "string", "enum": ["24h", "7d"]},
            "limit": {"type": "integer"},
            "keys": {"oneOf": [{"type": "string"},
                               {"type": "array", "items": {"type": "string"}}]},
            "note": {"type": ["string", "null"]},
            "odd-name": {"type": "array"},
        },
        "required": ["window"],
    },
)


def _reverse_dicts(value):
    if isinstance(value, dict):
        return {k: _reverse_dicts(value[k]) for k in reversed(list(value))}
    if isinstance(value, list):
        return [_reverse_dicts(v) for v in value]
    return value


def test_same_input_is_byte_identical_and_independent_of_insertion_order():
    defs = [KNOWN, _tool("b", {"type": "object", "properties": {}}), _tool("a", None)]
    first = generate_sdk(copy.deepcopy(defs))
    assert generate_sdk(copy.deepcopy(defs)) == first
    # Modsat raekkefoelge for baade vaerktoejer og alle dict-noegler.
    assert generate_sdk(_reverse_dicts(list(reversed(defs)))) == first


def test_union_member_order_from_registry_does_not_change_output():
    def tool(values):
        return _tool("g", {"type": "object", "properties": {"s": {"enum": values}}})

    assert generate_sdk([tool(["b", "a", "c"])]) == generate_sdk([tool(["c", "b", "a"])])


def test_known_tool_gets_expected_signature():
    sdk = generate_sdk([KNOWN])
    assert sdk.tool_names == ("central_cost",)
    assert sdk.omitted == ()
    assert """\
interface Tools {
  central_cost(args: {
    keys?: Array<string> | string;
    limit?: number;
    note?: null | string;
    "odd-name"?: Array<unknown>;
    window: "24h" | "7d";
  }): Promise<ToolResult>;
}

declare const tools: Tools;
""" in sdk.source
    assert "| { ok: true; [key: string]: unknown }\n  | { ok: false; error: string };" in sdk.source


def test_no_arguments_and_declared_return_type():
    sdk = generate_sdk([_tool(
        "ping", {"type": "object", "properties": {}},
        returns={"type": "object", "properties": {"pong": {"type": "boolean"}},
                 "required": ["pong"]},
    )])
    assert ("  ping(args?: Record<string, never>): Promise<{\n"
            "    pong: boolean;\n  }>;\n") in sdk.source


@pytest.mark.parametrize("definition, reason", [
    (_tool("x", None), "missing_schema"),
    (_tool("x", {}), "missing_schema"),
    (_tool("x", {"type": "string"}), "non_object_schema: type='string'"),
    (_tool("x", {"type": "object", "properties": {"a": {"$ref": "#/d"}}}),
     "unsupported_keyword: $ref"),
    (_tool("x", {"type": "object", "properties": {"a": {"type": "date"}}}),
     "unsupported_type: date"),
    (_tool("x", {"type": "object", "properties": {"a": {"enum": [{}]}}}),
     "unsupported_enum: dict"),
])
def test_untypable_tool_is_omitted_with_named_reason(definition, reason):
    sdk = generate_sdk([definition, KNOWN])
    assert sdk.tool_names == ("central_cost",)
    assert sdk.omitted == (OmittedTool("x", reason),)
    assert "  x(" not in sdk.source
    assert '//   udeladt "x": ' in sdk.source


def test_duplicate_and_unnamed_are_omitted():
    sdk = generate_sdk([KNOWN, copy.deepcopy(KNOWN), {"type": "function", "function": {}}])
    assert sdk.tool_names == ()
    assert sdk.omitted == (
        OmittedTool("<unavngivet>", "missing_name"),
        OmittedTool("central_cost", "duplicate_name"),
    )


def test_writer_writes_header_and_exact_source(tmp_path):
    sdk = generate_sdk([KNOWN])
    target = write_sdk(sdk, tmp_path / "sdk")
    assert target == tmp_path / "sdk" / SDK_FILENAME
    assert target.read_bytes() == sdk.source.encode("utf-8")
    assert sdk.source.startswith("// AUTO-GENERERET")
    assert "MAA IKKE REDIGERES" in sdk.source.splitlines()[0]
    assert write_sdk(sdk, tmp_path / "sdk").read_bytes() == sdk.source.encode("utf-8")
    assert [p.name for p in target.parent.iterdir()] == [SDK_FILENAME]


def test_real_registry_every_tool_is_accounted_for():
    from core.tools.simple_tools import get_tool_definitions

    names = {d["function"]["name"] for d in get_tool_definitions(role="owner", scope="")}
    sdk = generate_sdk_from_registry(role="owner", scope="")
    assert names, "tomt registry ville goere testen indholdsloes"
    assert set(sdk.tool_names) | {o.name for o in sdk.omitted} == names
    assert len(sdk.tool_names) + len(sdk.omitted) == len(names)
    assert "  read_file(args" in sdk.source


def test_real_registry_is_identical_across_processes_with_different_hash_seeds():
    code = (
        "import sys, hashlib\n"
        "from core.services.ptc_sdk import generate_sdk_from_registry as g\n"
        "s = g(role='owner', scope='').source.encode()\n"
        "print('SHA', hashlib.sha256(s).hexdigest())\n"
    )
    digests = []
    for seed in ("1", "2", "3", "4"):
        run = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
            env={**os.environ, "PYTHONHASHSEED": seed}, timeout=120, check=True,
        )
        digests.append([l for l in run.stdout.splitlines() if l.startswith("SHA ")])
    assert all(d == digests[0] for d in digests)
    assert len(digests[0]) == 1 and len(digests[0][0]) == 4 + hashlib.sha256().digest_size * 2


HOSTILE = _tool(
    "weird name",
    {"type": "object", "properties": {
        'q"uote': {"type": "string", "description": "luk */ blokken\nog */ igen",
                   "enum": ['a"b', "c\nd", "e f"]},
        "any": {"type": "object", "additionalProperties": {"type": "string"}},
    }},
    description="*/ declare const x: ; /*",
)


def test_output_parses_as_typescript(tmp_path):
    """Syntakstjek med Nodes indbyggede TS-parser — ingen afhaengigheder."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node findes ikke")
    script = (
        "const m=require('node:module');"
        "if(!m.stripTypeScriptTypes){process.exit(77)}"
        "m.stripTypeScriptTypes(require('node:fs').readFileSync(process.argv[1],'utf8'))"
    )

    def parse(path):
        return subprocess.run([node, "-e", script, str(path)],
                              capture_output=True, text=True, timeout=60)

    broken = tmp_path / "broken.d.ts"
    broken.write_text("interface Tools {\n  x(args: ): ;\n", encoding="utf-8")
    control = parse(broken)
    if control.returncode == 77:
        pytest.skip("node mangler stripTypeScriptTypes")
    assert control.returncode != 0, "positiv kontrol: parseren skal afvise fejl"

    hostile = write_sdk(generate_sdk([HOSTILE, KNOWN]), tmp_path / "hostile")
    real = write_sdk(generate_sdk_from_registry(role="owner", scope=""), tmp_path / "real")
    for path in (hostile, real):
        result = parse(path)
        assert result.returncode == 0, result.stderr[-2000:]


def test_output_typechecks_with_tsc(tmp_path):
    """Koeres naar `tsc` findes (PATH eller JARVIS_TSC); installerer intet."""
    tsc = os.environ.get("JARVIS_TSC") or shutil.which("tsc")
    if not tsc:
        pytest.skip("tsc findes ikke")
    real = write_sdk(generate_sdk_from_registry(role="owner", scope=""), tmp_path / "real")
    hostile = write_sdk(generate_sdk([HOSTILE, KNOWN]), tmp_path / "hostile")
    guest = tmp_path / "guest.ts"
    guest.write_text(
        "async function main() {\n"
        '  const r = await tools.central_cost({window: "7d"});\n'
        "  if (!r.ok) { const e: string = r.error; }\n"
        "  // @ts-expect-error window er paakraevet\n"
        "  await tools.central_cost({});\n"
        "}\n", encoding="utf-8")
    flags = ["--noEmit", "--strict", "--target", "es2022", "--skipLibCheck", "false"]
    for files in ([real], [hostile, guest]):
        result = subprocess.run([tsc, *flags, *map(str, files)], cwd=tmp_path,
                                capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stdout[-3000:]
