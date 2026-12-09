"""PTC → UI: et MODELGENERERET program komponerer en sammensat præsentation.

Beviser den ende der manglede: ikke at værktøjet står i toolboxen, men at et
program der kalder `vaelg_flade` faktisk producerer flader der kan tegnes.

Programmet er skrevet som modellen ville skrive det — det kender kun
`tools.<navn>` og `inspect`. Det komponerer tre flader til én præsentation.
"""
from __future__ import annotations

import json
import sys

from core.services import ptc_dispatch, ptc_runtime

PROGRAM = r"""
const status = await tools.vaelg_flade({
  opgave: 'facts',
  indhold: {
    title: 'MN-EIU — leverance',
    items: [
      { key: 'Præsentationsklasse', value: 'indført', detail: 'barrieren kræver stadig read_only' },
      { key: 'Merge-regressioner', value: '0', detail: '10 fundet, 10 rettet' },
      { key: 'Frontend', value: 'npm ci', detail: '1084 pakker, reproducerbart' },
      { key: 'Vitest', value: '950 grønne', detail: 'flade-komponenter' },
    ],
  },
});

const fremdrift = await tools.vaelg_flade({
  opgave: 'progress',
  indhold: {
    title: 'Bestillingen',
    items: [
      { label: 'PTC → UI', value: 4, max: 5, detail: 'dette run er beviset' },
      { label: 'Visuel redigering', value: 3, max: 4 },
      { label: 'Historik + rollback', value: 4, max: 4 },
      { label: 'Skabelon + eksport', value: 4, max: 4 },
    ],
  },
});

const forloeb = await tools.vaelg_flade({
  opgave: 'sequence',
  indhold: {
    title: 'Fra bestilling til flade',
    items: [
      { time: '09:12', title: 'Main rykker', detail: '0494da134', status: 'done' },
      { time: '09:22', title: 'Worktree + npm ci', detail: 'reproducerbart', status: 'done' },
      { time: '09:27', title: 'Rollback beviset', detail: 'debounce ryddet', status: 'done' },
      { time: 'nu', title: 'Programmet komponerer', detail: 'tre flader, ét kald', status: 'current' },
    ],
  },
});

inspect({ antal: 3, blokke: [status, fremdrift, forloeb] });
"""


def main() -> int:
    def dispatch(call):
        navn, args = call.tool, dict(call.arguments or {})
        from core.tools.simple_tools import _TOOL_HANDLERS
        fn = _TOOL_HANDLERS.get(navn)
        if fn is None:
            return ptc_runtime.ptc_bridge.DispatchResult(False, error=f"ukendt værktøj {navn}")
        try:
            return ptc_runtime.ptc_bridge.DispatchResult(True, value=fn(args))
        except Exception as exc:  # noqa: BLE001 — demoen skal vise fejlen, ikke skjule den
            return ptc_runtime.ptc_bridge.DispatchResult(False, error=f"{type(exc).__name__}: {exc}")

    ud = ptc_runtime.execute(
        PROGRAM,
        bindings=["vaelg_flade"],
        dispatch=dispatch,
        limits=ptc_runtime.Limits(timeout_s=30.0),
    )
    print(json.dumps(ud.result, ensure_ascii=False, indent=2)[:4000])
    # Gem de tre blokke, saa browseren kan tegne dem.
    try:
        insp = ud.result.get("inspected") or []
        if insp and isinstance(insp[0], dict) and insp[0].get("blokke"):
            open("/media/projects/tmpwork/ptc-flader.json", "w", encoding="utf-8").write(
                json.dumps(insp[0]["blokke"], ensure_ascii=False))
            print("\nGEMT: /media/projects/tmpwork/ptc-flader.json")
    except Exception as exc:  # noqa: BLE001
        print(f"(kunne ikke gemme blokke: {exc})")
    return 0 if ud.result.get("status") == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
