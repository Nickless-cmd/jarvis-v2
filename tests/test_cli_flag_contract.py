"""Fase C: vores CLI-kommando valideres mod binærens EGEN flag-liste.

Hvorfor denne fil findes: de tre CLI-ruter bygges som argv-lister i
``agent_cli_backend._command`` og ``agent_cli_agy.agy_command``, og intet
tidligere holdt dem op mod den installerede binær. Et flag der omdøbes eller
fjernes i en CLI-opgradering gør derfor ruten ugyldig UDEN at nogen test
fejler — kaldet fejler først i drift, hvor det ser ud som en agent-fejl og
ikke som en adapter-fejl.

Testen er gratis: ``--help`` bruger ingen kvote, intet netværk og ingen model.
Den springes over når binæren ikke findes, så CI uden CLI'er stadig er grøn —
men på en maskine hvor ruten faktisk kan køre, måler den noget.

MÅLT 6/12-2026 på CT105:
  codex-cli 0.166.0 · claude 2.1.337 · agy 1.5.25

Fundet ved den første måling (fase C, divergenser mod sideopgavens krav):
  * Codex: ``--ephemeral`` persisterer ingen session, så ``codex exec resume``
    (som findes) kan ikke bruges på vores kald. Fase C kræver «explicit session
    resume»; fase F kræver en persisteret session-ID. Det er en åben divergens,
    ikke en fejl i denne test.
  * Claude: ``--no-session-persistence`` har samme virkning, og ``--resume``
    sendes ikke. Samme divergens.
  * AGY: ``--json-schema`` og ``--conversation`` findes i binæren men sendes
    ikke. Samme divergens.
  * Claude læsende ruter: fase C kræver «enforced isolation, not only plan
    mode». Vi bruger ``--permission-mode plan``, som er en INSTRUKS — målt
    24/11-2026 med tom ``permission_denials`` fordi agenten selv afstod. AGY
    løser det med bwrap (kernehåndhævet); Claude gør ikke. Det er en kendt,
    dokumenteret afvejning i ``_command``, ikke noget denne test kan rette.
"""

from __future__ import annotations

import re
import shutil
import subprocess

import pytest

from core.services import agent_cli_agy as agy
from core.services.agent_cli_backend import _command

# Kun lange flag valideres. Kortflag (``-C``, ``-p``, ``-o``) har ingen
# entydig form i ``--help`` og ville give falske negativer.
_LANGT_FLAG = re.compile(r"^--[a-z][a-z0-9-]*$")


def _flag_i(argv: list[str]) -> set[str]:
    """Lange flag i argv — værdier og prompt springes over.

    En værdi som ``workspace-write`` eller en JSON-streng starter ikke med
    ``--``, så den kan ikke forveksles med et flag.
    """
    return {a for a in argv if _LANGT_FLAG.match(a)}


def _hjaelp(executable: str, underkommando: list[str] | None = None) -> str:
    """Binærens egen ``--help`` — den autoritative flag-liste.

    ``underkommando`` er en liste fordi en CLI kan have to niveauer:
    ``codex exec --help`` og ``codex exec resume --help`` har FORSKELLIGE
    flag-sæt. Blev resume-formen valideret mod ``exec``-hjælpen, ville et flag
    der kun findes på det ene niveau gå fri — målt 6/12-2026, hvor ``--color``
    blev sendt til ``resume`` som ikke kender det.
    """
    if shutil.which(executable) is None:
        pytest.skip(f"{executable} er ikke installeret her")
    argv = [executable] + list(underkommando or []) + ["--help"]
    try:
        ud = subprocess.run(argv, capture_output=True, text=True, timeout=45)
    except (OSError, subprocess.TimeoutExpired) as exc:  # pragma: no cover - miljøafhængigt
        pytest.skip(f"{executable} --help kunne ikke køres: {exc}")
    tekst = f"{ud.stdout}\n{ud.stderr}"
    if not tekst.strip():
        pytest.skip(f"{executable} --help gav ingen output")
    return tekst


def _manglende(executable: str, argv: list[str], underkommando: list[str] | None = None) -> list[str]:
    tekst = _hjaelp(executable, underkommando)
    return sorted(f for f in _flag_i(argv) if f not in tekst)


@pytest.mark.parametrize("policy", ["worktree-write", "read-only-runtime"])
@pytest.mark.parametrize("resume_id", ["", "th_abc"], ids=["foerste-koersel", "genoptaget"])
def test_codex_flag_findes_i_binaeren(policy, resume_id, tmp_path):
    """Hvert ``--flag`` vi sender til ``codex exec`` skal findes i dens help.

    Målt 6/12-2026 mod codex-cli 0.166.0: ``--ephemeral``, ``--color``,
    ``--sandbox``, ``--json``, ``--output-last-message`` og ``--model`` findes
    alle på ``exec``-niveau. Testen fejler den dag et af dem forsvinder.

    ``resume`` er en SUBKOMMANDO med sit EGET flag-sæt, og den valideres derfor
    mod sin egen ``--help``. Uden den gren gik ``--color`` fri her: flaget
    findes på ``exec`` men ikke på ``exec resume``, og den genoptagne rute
    fejlede først i drift med ``unexpected argument '--color'`` (målt 6/12-2026).
    """
    cmd = _command("codex-cli", "codex", "gpt-5.4", str(tmp_path), "gør det",
                   policy=policy, output_path=str(tmp_path / "out"), resume_id=resume_id)
    under = ["exec", "resume"] if resume_id else ["exec"]
    mangler = _manglende("codex", cmd, underkommando=under)
    assert mangler == [], f"codex {' '.join(under)} kender ikke: {mangler}"


#: Den claude-version flag-kontrakten er MÅLT mod (6/12-2026). ``--restricted`` og
#: ``--permission-prompts`` findes fra den; en ældre binær kender dem ikke, og testen
#: ville da være rød på en maskine der bare ikke er opdateret (review 7/12-2026, R6:
#: CheifOne havde 2.1.161, CT105 har 2.1.337 og er grøn).
_CLAUDE_MAALT_MOD = (2, 1, 337)


def _kraev_mindst_version(executable: str, mindst: tuple[int, int, int]) -> None:
    if shutil.which(executable) is None:
        pytest.skip(f"{executable} er ikke installeret her")
    try:
        ud = subprocess.run([executable, "--version"], capture_output=True, text=True,
                            timeout=15).stdout
    except (OSError, subprocess.SubprocessError):
        pytest.skip(f"kunne ikke læse {executable}s version")
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", ud)
    if not m:
        pytest.skip(f"kunne ikke læse versionen af {executable}: {ud.strip()!r}")
    fundet = tuple(int(x) for x in m.groups())
    if fundet < mindst:
        pytest.skip(f"{executable} {'.'.join(map(str, fundet))} er ældre end den version "
                    f"kontrakten er målt mod ({'.'.join(map(str, mindst))})")


@pytest.mark.parametrize("policy", ["worktree-write", "read-only-runtime"])
def test_claude_flag_findes_i_binaeren(policy, tmp_path):
    """Hvert ``--flag`` vi sender til ``claude`` skal findes i dens help.

    Målt 6/12-2026 mod claude 2.1.337: ``--print``, ``--restricted``,
    ``--no-session-persistence``, ``--permission-prompts``,
    ``--output-format``, ``--verbose``, ``--tools``, ``--permission-mode`` og
    ``--allowedTools`` findes alle.
    """
    _kraev_mindst_version("claude", _CLAUDE_MAALT_MOD)
    cmd = _command("claude-cli", "claude", "default", str(tmp_path), "gør det",
                   policy=policy, output_path=str(tmp_path / "out"))
    mangler = _manglende("claude", cmd)
    assert mangler == [], f"claude kender ikke: {mangler}"


def test_agy_flag_findes_i_binaeren(tmp_path):
    """Hvert ``--flag`` vi sender til ``agy`` skal findes i dens help.

    Målt 6/12-2026 mod agy 1.5.25: ``--output-format``, ``--mode``,
    ``--settings`` og ``--model`` findes alle. Den læsende rute pakkes i bwrap
    og valideres derfor ikke her — den er dækket af ``test_agent_cli_agy``.
    """
    cmd = agy.agy_command("agy", "default", str(tmp_path), "gør det", writes=True)
    mangler = _manglende("agy", cmd)
    assert mangler == [], f"agy kender ikke: {mangler}"


def test_agy_laesende_rute_har_ingen_flag_over_bwrap(tmp_path):
    """Den læsende rute må ikke sende agy-flag gennem bwrap's eget argv.

    bwrap har sine egne flag (``--ro-bind``, ``--tmpfs`` …); de skal stå FØR
    agy-kommandoen, ellers læses de som agy-flag. Testen fæstner rækkefølgen,
    som er let at brække ved en refaktorering af wrapperen.
    """
    cmd = agy.agy_command("agy", "default", str(tmp_path), "gør det", writes=False,
                          bwrap="/usr/bin/bwrap")
    assert cmd[0] == "/usr/bin/bwrap"
    assert "agy" in cmd, "agy-kommandoen skal stå inde i wrapperen"
    i = cmd.index("agy")
    # Målt rækkefølge: ``bwrap … --chdir <root> agy -p <prompt>``. Arbejdsmappen
    # sættes af bwrap FØR agy starter, så agy's egen argv begynder ved ``-p``.
    assert cmd[i - 2] == "--chdir", "agy skal starte efter --chdir <root>"
    assert cmd[i - 1] == str(tmp_path), "chdir-værdien skal være opgavens rod"
    assert cmd[i + 1] == "-p", "agy's egen argv starter med prompt-flaget"
