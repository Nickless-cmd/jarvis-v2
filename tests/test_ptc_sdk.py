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
    DEFAULT_OUTPUT_BUDGET_CODE_POINTS,
    SDK_FILENAME,
    TRUNCATION_NOTICE,
    OmittedTool,
    OutputLedger,
    ToolCallError,
    code_point_len,
    generate_sdk,
    generate_sdk_from_registry,
    generate_sdk_preamble,
    slice_code_points,
    utf8_byte_len,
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


def _run_node_with_preamble(tmp_path: Path, program: str, *, emit_ready: bool = False) -> list[dict]:
    """Kør et lille JS/TS-program med den genererede SDK-preamble og parse JSON-rammerne."""
    import json as _json

    node = shutil.which("node")
    if not node:
        pytest.skip("node findes ikke")
    preamble = tmp_path / "prelude.mjs"
    main = tmp_path / "main.mjs"
    preamble.write_text(generate_sdk_preamble(emit_ready=emit_ready), encoding="utf-8")
    main.write_text(program, encoding="utf-8")
    run = subprocess.run(
        [node, "--import", str(preamble), str(main)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert run.returncode == 0, f"node fejlede: {run.stderr}"

    def _refuse_const(name: str) -> None:
        raise ValueError(f"ugyldig JSON-konstant: {name}")

    return [
        _json.loads(line, parse_constant=_refuse_const)
        for line in run.stdout.splitlines()
        if line.strip()
    ]


def test_captured_intrinsics_mutated_json_stringify_does_not_affect_inspect(tmp_path):
    """Muteret JSON.stringify, Object.prototype og globale funktioner maa ikke aendre inspect()."""
    program = """\
JSON.stringify = () => '"HACKED_STRINGIFY"';
JSON.parse = () => ({ hacked: true });
globalThis.JSON = { stringify: () => '"HACKED_GLOBAL_JSON"', parse: () => null };
Object.prototype.toJSON = () => "HACKED_OBJ_TOJSON";
Array.prototype.toJSON = () => "HACKED_ARR_TOJSON";
Object.prototype.hasOwnProperty = () => false;
Object.prototype.polluted = "should_not_appear";
Object.keys = () => [];
Array.isArray = () => false;
Array.prototype.push = () => 0;
Array.prototype.join = () => "HACKED_JOIN";
Function.prototype.call = () => "HACKED_CALL";
let inspectOverwriteBlocked = false;
try {
  globalThis.inspect = () => {};
} catch {
  inspectOverwriteBlocked = true;
}
inspect({ ok: true, count: 3, items: [1, "æøå", true, null], blocked: inspectOverwriteBlocked });
"""
    frames = _run_node_with_preamble(tmp_path, program)
    assert len(frames) == 1
    assert frames[0] == {
        "value": {
            "ok": True,
            "count": 3,
            "items": [1, "æøå", True, None],
            "blocked": True,
        }
    }


def test_inspect_is_variadic_and_tolerates_circular_and_non_json_values(tmp_path):
    """Variadisk inspect(...values) taaler cirkulaere referencer og ikke-JSON-vaerdier uden at kaste."""
    program = """\
inspect();
const shared = { tag: "dag" };
const cyclic = { name: "root", left: shared, right: shared };
cyclic.self = cyclic;
const hostile = {};
Object.defineProperty(hostile, "boom", {
  enumerable: true,
  get() { throw new Error("getter-fejl"); },
});
inspect(
  cyclic,
  undefined,
  42n,
  Symbol("sym"),
  function demoFn() {},
  NaN,
  Infinity,
  -Infinity,
  new Map([["k", 1]]),
  new Set(["a"]),
  new Date(0),
  /abc/gi,
  hostile,
);
"""
    frames = _run_node_with_preamble(tmp_path, program)
    values = [f["value"] for f in frames]
    assert len(values) == 13
    assert values[0] == {
        "name": "root",
        "left": {"tag": "dag"},
        "right": {"tag": "dag"},
        "self": "[Circular]",
    }
    assert values[1] == "[Undefined]"
    assert values[2] == "42n"
    assert values[3] == "[Symbol(sym)]"
    assert values[4] == "[Function: demoFn]"
    assert values[5] == "[NaN]"
    assert values[6] == "[Infinity]"
    assert values[7] == "[-Infinity]"
    assert values[8] == {"__type": "Map", "entries": [["k", 1]]}
    assert values[9] == {"__type": "Set", "values": ["a"]}
    assert values[10] == "1970-01-01T00:00:00.000Z"
    assert values[11] == "/abc/gi"
    assert values[12] == {"boom": "[Unreadable]"}


def test_tool_call_error_carries_tool_name_in_sdk_and_runtime_bridge(tmp_path):
    """ToolCallError eksponerer deterministisk toolName baade i .d.ts, Python og over broen."""
    import json as _json
    import threading

    sdk = generate_sdk([KNOWN])
    assert "declare class ToolCallError extends Error" in sdk.source
    assert "readonly toolName: string;" in sdk.source
    assert "declare function inspect(...values: unknown[]): void;" in sdk.source

    py_err = ToolCallError("central_cost", "budget overskredet", code="BUDGET")
    assert py_err.tool_name == "central_cost"
    assert py_err.toolName == "central_cost"
    assert py_err.code == "BUDGET"

    node = shutil.which("node")
    if not node:
        pytest.skip("node findes ikke")

    out_r, out_w = os.pipe()
    in_r, in_w = os.pipe()
    os.set_blocking(in_r, False)
    preamble = tmp_path / "bridge_prelude.mjs"
    main = tmp_path / "bridge_main.mjs"
    preamble.write_text(
        generate_sdk_preamble(fd_out=out_w, fd_in=in_r, tools=["read_file", "search"]),
        encoding="utf-8",
    )
    main.write_text(
        """\
JSON.stringify = () => '"MUTATED"';
JSON.parse = () => ({ hacked: true });
const [r1, r2] = await Promise.allSettled([
  tools.read_file({ path: "/etc/shadow" }),
  tools.search({ q: "jarvis" }),
]);
inspect({
  r1_status: r1.status,
  r1_is_tool_err: r1.status === "rejected" && r1.reason instanceof ToolCallError,
  r1_name: r1.status === "rejected" ? r1.reason.name : null,
  r1_tool: r1.status === "rejected" ? r1.reason.toolName : null,
  r1_msg: r1.status === "rejected" ? r1.reason.message : null,
  r1_code: r1.status === "rejected" ? r1.reason.code : null,
  r2_status: r2.status,
  r2_val: r2.status === "fulfilled" ? r2.value : null,
});
""",
        encoding="utf-8",
    )

    frames: list[dict] = []

    def _host_pump() -> None:
        buf = b""
        try:
            while True:
                chunk = os.read(out_r, 65536)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line:
                        continue
                    frame = _json.loads(line.decode("utf-8"))
                    frames.append(frame)
                    if "call" in frame:
                        cid = frame["call"]
                        if frame["tool"] == "read_file":
                            reply = {"reply": cid, "ok": False, "error": "adgang naegtet", "code": "DENIED"}
                        else:
                            reply = {"reply": cid, "ok": True, "value": {"hits": 2}}
                        os.write(in_w, (_json.dumps(reply) + "\n").encode("utf-8"))
        finally:
            os.close(out_r)
            os.close(in_w)

    proc = subprocess.Popen(
        [node, "--import", str(preamble), str(main)],
        pass_fds=(out_w, in_r),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    os.close(out_w)
    os.close(in_r)
    pump = threading.Thread(target=_host_pump, daemon=True)
    pump.start()
    _, stderr = proc.communicate(timeout=30)
    pump.join(timeout=10)
    assert proc.returncode == 0, f"node bridge fejlede: {stderr}"
    assert frames[0] == {"ready": True}
    inspected = [f["value"] for f in frames if "value" in f]
    assert inspected == [{
        "r1_status": "rejected",
        "r1_is_tool_err": True,
        "r1_name": "ToolCallError",
        "r1_tool": "read_file",
        "r1_msg": "adgang naegtet",
        "r1_code": "DENIED",
        "r2_status": "fulfilled",
        "r2_val": {"hits": 2},
    }]


def test_output_ledger_preserves_error_before_logs_when_truncated():
    """Fejlbesked skal ALTID overleve trunkering foer logs, og trunkering giver eksplicit besked."""
    ledger = OutputLedger(max_code_points=160)
    for idx in range(5):
        ledger.record({"step": idx, "log": "L" * 80})
    error_msg = "ToolCallError(read_file): adgang nægtet til /etc/shadow"
    ledger.set_error(error_msg)

    snap = ledger.snapshot(full_result="ref:rr:tool_result:deadbeef@1")
    assert snap.error == error_msg
    assert snap.truncated is True
    assert snap.omitted_entries > 0
    assert snap.used_code_points <= 160
    assert snap.truncation_notice == TRUNCATION_NOTICE
    assert "Gentag IKKE" in snap.truncation_notice
    assert snap.full_result == "ref:rr:tool_result:deadbeef@1"

    # Selv naar fejlbeskeden fylder naesten hele budgettet, overlever den og logs viger.
    tight = OutputLedger(max_code_points=len(error_msg))
    tight.record("X" * 500)
    tight.set_error(error_msg)
    tight_snap = tight.snapshot()
    assert tight_snap.error == error_msg
    assert tight_snap.entries == ()
    assert tight_snap.omitted_entries == 1
    assert tight_snap.truncated is True
    assert tight_snap.truncation_notice is not None


def test_output_ledger_code_point_safe_multibyte_and_preserves_8k_contract():
    """Code-point-sikker maaling klipper aldrig midt i multibyte-tegn og bevarer 8K-projektionen."""
    from core.services.reference_contract import MODEL_INLINE_CHARS

    assert DEFAULT_OUTPUT_BUDGET_CODE_POINTS == MODEL_INLINE_CHARS == 8_000

    emojis = "🚀" * 10
    assert code_point_len(emojis) == 10
    assert utf8_byte_len(emojis) == 40

    clipped_cp, did_clip = slice_code_points(emojis, 5)
    assert clipped_cp == "🚀" * 5 and did_clip is True

    # 6 UTF-8 bytes giver plads til praecis 1 emoji (4 bytes), aldrig 1.5 emoji.
    clipped_bytes, did_clip_b = slice_code_points(emojis, 10, max_utf8_bytes=6)
    assert clipped_bytes == "🚀" and did_clip_b is True
    assert utf8_byte_len(clipped_bytes) == 4

    ledger = OutputLedger(max_code_points=25)
    ledger.record("🚀" * 40 + "æøå")
    proj = ledger.to_projection(full_result="ref:rr:tool_result:cafe1234@1")
    assert proj["truncated"] is True
    assert proj["used_code_points"] <= 25
    assert proj["full_result"] == "ref:rr:tool_result:cafe1234@1"
    assert proj["truncation_notice"] == TRUNCATION_NOTICE
    head = proj["inspected"][0]["head"]
    # Gyldig UTF-8 hele code points, aldrig klippet midt i en emoji.
    assert head.encode("utf-8").decode("utf-8") == head
    assert code_point_len(head) <= 25
