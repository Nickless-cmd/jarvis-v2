"""Fangst af Code-requesten til golden-diff (Chat Mode B+ krav).

Requesten skrives gennem ``core.services.prompt_dump.dump_payload`` (lane
``visible-stream``) og læses tilbage fra dump-filen — samme format som en rigtig
fangst. Tre fingeraftryk: SHA-256 af systembeskeder (volatile felter maskeret),
SHA-256 af sorteret tool-schema-JSON og den ordnede sektionsliste.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

GOLDEN_PATH = Path(__file__).parent / "golden" / "code_mode_request.json"

#: Nøgler der er frosne TEKSTER, ikke målinger. De beregnes ikke af capture'en og
#: skal bevares ved en genfangst — ellers sletter `GOLDEN_REFANG` dem tavst, og den
#: vagt der læser dem fejler på en manglende nøgle i stedet for på indhold.
#:
#: `code_path_source` stod her indtil 9/12-2026, og det var en fejl: den er en
#: MÅLING (`code_mode_source_guard.compute_all()`). Ved at bevare den gamle værdi
#: frøs en genfangst en tilstand der ikke længere var sand. Målt i et rent worktree
#: på 762407d01: både byte-vagten og kildevagten var røde FØR nogen ændring, fordi
#: referencen var ældre end kilden. Nu skrives den af samme funktion der måler den.
_BEVAREDE_NOEGLER: tuple[str, ...] = ("code_routing_hint",)

_MASKS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:?\d{2})?"), "<TS>"),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}\b"), "<DATE>"),
    (re.compile(r"\b\d{1,2}:\d{2}(:\d{2})?\b"), "<TIME>"),
    (re.compile(r"\b\d+\s*(min|minutter|sek|s|timer|t|h|dage|d)\b(?!\w)"), "<DUR>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"), "<UUID>"),
    (re.compile(r"\b(asg|run|visible|agent|msg|chat)-[0-9a-f]{8,}\b"), "<ID>"),
    (re.compile(r"/tmp/[^\s\"')]+"), "<TMP>"),
    # Hardware-/tæller-støj i halen: ændrer sig mellem to builds af samme tilstand.
    (re.compile(r"Krop: CPU [\d.]+% · [\d.]+°C · [\d.]+GB fri"), "Krop: <HW>"),
    (re.compile(r"\(×\d+\)"), "(×N)"),
    # "HER STÅR DU": git-tilstanden (gren, urent træ, seneste commit) følger
    # checkout'et, ikke prompt-koden.
    (re.compile(r"gren=\S+"), "gren=<GIT>"),
    (re.compile(r"træ=[^·]*"), "træ=<GIT> "),
    (re.compile(r"seneste=.*? · os="), "seneste=<GIT> · os="),
    # Indre liv og support-kapsel er LEVENDE tilstand, ikke prompt-kode: stemning,
    # længsel, puls, krop og selv-model skifter mellem to kald. Labels bevares, så
    # en strukturel ændring af sektionen stadig fanges — kun værdien maskeres.
    # (Målt 4/12-2026: golden fanget 13:29 og målt 14:15 afveg 22 tegn, alle i
    # «· Længsel: …» fra longing_signal_daemon — ikke en Code-regression.)
    (re.compile(r"^· ([^:\n]+): .*$", re.MULTILINE), r"· \1: <LIVE>"),
    (re.compile(r"^· (Puls)\b.*$", re.MULTILINE), r"· \1: <LIVE>"),
    (re.compile(r"^Jeg er \d+ lag af mig selv.*$", re.MULTILINE), "<SELF-STATE>"),
    (re.compile(r"^(valens|field_conflict|hint): .*$", re.MULTILINE), r"\1: <FIELD>"),
    (re.compile(r"^\[response_style_hint\] .*$", re.MULTILINE), "[response_style_hint] <FIELD>"),
    (re.compile(r"^- (Tick quality|Mood baseline|Decision adherence|Self-prediction)\b.*$", re.MULTILINE),
     r"- \1: <TELEMETRY>"),
    (re.compile(r"^(Gap|Bearing|Mood|Open thread|Environment): .*$", re.MULTILINE), r"\1: <CAPSULE>"),
    (re.compile(r"^(Active goals|Recent completions): .*$", re.MULTILINE), r"\1: <CAPSULE>"),
    # Affect-sætningen og bevidstheds-injektionerne er RUNTIME-TILSTAND, ikke
    # prompt-kode: værktøjs-loftet skifter med maskinpresset, og [HIGH:…]-linjerne
    # injiceres fra signaler der ændrer sig mellem to kald.
    # (Målt 6/12-2026: to kald i samme miljø afveg 363 tegn — præcis disse to
    # steder. Uden dem kan golden ikke genskabes, heller ikke på sin egen commit,
    # og så måler testen miljøet i stedet for Code-stien.)
    (re.compile(r"^⚙️ Affect-sat denne tur.*$", re.MULTILINE), "⚙️ Affect-sat denne tur: <LIVE>"),
    (re.compile(r"^\s*\[(HIGH|MEDIUM|LOW):\w+\s*[+\-]\s*\d+\].*$", re.MULTILINE), "<AWARENESS>"),
]


def mask_volatile(text: str) -> str:
    from core.runtime.config import PROJECT_ROOT

    text = text.replace(str(PROJECT_ROOT), "<PROJECT_ROOT>")
    # Golden fanges i en anden worktree end den målte — så den literale repo-sti
    # skal maskeres uafhængigt af hvorfra PROJECT_ROOT peger.
    text = text.replace("/media/projects/jarvis-v2", "<PROJECT_ROOT>")
    for pattern, repl in _MASKS:
        text = pattern.sub(repl, text)
    return text


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _compute_path_source() -> dict[str, str]:
    """Fingeraftrykkene af Code-scope-stien — målt, ikke bevaret."""
    from tests.code_mode_source_guard import compute_all

    return compute_all()


def capture_code_request(monkeypatch, tmp_path, capsys) -> dict:
    """Byg Code-requesten og fang den via prompt_dump (lane visible-stream)."""
    from core.services import prompt_dump
    from core.services.prompt_contract import (
        DYNAMIC_TAIL_SENTINEL,
        build_visible_chat_prompt_assembly,
    )
    from core.tools import tool_scoping
    from core.tools.simple_tools import get_tool_definitions

    # Frosne input: embedding-modellen findes ikke i testmiljøet, og fastembeds
    # download-retry sover 3 x 13 s. Det ændrer ingen prompt-tekst (recall falder
    # til den samme tomme tilstand i begge fangster), men holder testen under
    # pytest-timeout.
    from core.services import semantic_memory
    monkeypatch.setattr(semantic_memory, "_fastembed_enabled", lambda: False)

    # Frosset input: "Siden vi sidst snakkede" læser den proces-globale eventbus,
    # som andre tests/baggrundstråde fylder. Frys den til "ingen hændelser".
    from core.eventbus.bus import event_bus
    monkeypatch.setattr(event_bus, "recent", lambda *a, **k: [])
    monkeypatch.setattr(event_bus, "recent_since_id", lambda *a, **k: [])

    sentinel = tmp_path / "jarvis-prompt-dump"
    sentinel.write_text("1")
    dump_dir = tmp_path / "dumps"
    monkeypatch.setattr(prompt_dump, "_SENTINEL", str(sentinel))
    monkeypatch.setattr(prompt_dump, "_DUMP_DIR", str(dump_dir))

    token = tool_scoping.set_tool_scope("code")
    try:
        capsys.readouterr()  # nulstil, så kun denne builds sektionslinje står tilbage
        assembly = build_visible_chat_prompt_assembly(
            provider="deepseek", model="deepseek-v4-flash",
            user_message="ret fejlen i parseren", session_id="golden-code-session",
        )
        err = capsys.readouterr().err
        tools = get_tool_definitions(role="owner", scope="code")
    finally:
        tool_scoping.reset_tool_scope(token)

    cached, _, tail = assembly.text.partition(DYNAMIC_TAIL_SENTINEL)
    messages = [
        {"role": "system", "content": cached},
        {"role": "system", "content": tail},
    ]
    prompt_dump.dump_payload(
        provider="deepseek", model="deepseek-v4-flash", messages=messages,
        tools=tools, params={}, lane="visible-stream", round_index=1,
    )
    dumped = json.loads((dump_dir / "latest.json").read_text(encoding="utf-8"))
    assert dumped["lane"] == "visible-stream"

    system_text = "\n".join(
        m["content"] for m in dumped["messages"] if m.get("role") == "system"
    )
    sections: list[str] = []
    for line in err.splitlines():
        if line.startswith("prompt-assembly-parts"):
            sections = [
                tok.rsplit("=", 1)[0]
                for tok in line.split(" ")[4:] if "=" in tok
            ]
            # labels kan indeholde mellemrum — brug den rå del efter session=
    raw_parts = ""
    for line in err.splitlines():
        if line.startswith("prompt-assembly-parts"):
            raw_parts = line.split("session=", 1)[-1].split(" ", 1)[-1]
    labels = [
        re.sub(r"=\d+$", "", piece.strip())
        for piece in re.split(r"(?<=\d)\s(?=\S)", raw_parts) if piece.strip()
    ]
    tool_json = json.dumps(
        sorted(dumped["tools"], key=lambda d: d["function"]["name"]),
        sort_keys=True, ensure_ascii=False,
    )
    import os
    if os.environ.get("GOLDEN_DEBUG_DIR"):
        Path(os.environ["GOLDEN_DEBUG_DIR"]).mkdir(parents=True, exist_ok=True)
        (Path(os.environ["GOLDEN_DEBUG_DIR"]) / (tmp_path.name + ".txt")).write_text(mask_volatile(system_text))
    payload = {
        "system_sha256": _sha(mask_volatile(system_text)),
        "tools_sha256": _sha(tool_json),
        "tool_names": sorted(d["function"]["name"] for d in dumped["tools"]),
        "sections": labels or sections,
        "system_chars_masked": len(mask_volatile(system_text)),
        # `code_path_source` er en MÅLING af Code-scope-stien, ikke en frossen
        # tekst: den skrives af præcis den funktion `test_code_path_source_guard`
        # måler med, så en genfangst ikke kan fryse en forældet tilstand fast.
        "code_path_source": _compute_path_source(),
    }
    # Genfangst-vej (6/12-2026). Der fandtes ingen, så en genfangst blev kørt
    # gennem en håndskrevet runner der ikke brugte testens fixtures — og skrev
    # 89.098 tegn i stedet for 28.954. Golden må kun skrives af PRÆCIS den kode
    # der måler den, ellers fryser vagten noget andet fast end det den vogter.
    #
    # De to nøgler nedenfor beregnes ikke her: de er frosne tekster der læses af
    # `test_code_path_source_guard` og `test_code_routing_hint_text_is_frozen`.
    # De bevares fra den eksisterende fil, så en genfangst ikke tavst sletter dem.
    if os.environ.get("GOLDEN_REFANG"):
        bevaret: dict = {}
        if GOLDEN_PATH.exists():
            gammel = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
            for noegle in _BEVAREDE_NOEGLER:
                if noegle in gammel:
                    bevaret[noegle] = gammel[noegle]
        GOLDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN_PATH.write_text(
            json.dumps({**payload, **bevaret}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return payload
