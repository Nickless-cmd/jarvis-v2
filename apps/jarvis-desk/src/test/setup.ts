import '@testing-library/jest-dom/vitest'
import { beforeEach, vi } from 'vitest'
import { configure } from '@testing-library/dom'
import { rydFoldHukommelse } from '../lib/foldHukommelse'

/**
 * jsdom har ingen canvas, og @xterm/xterm kalder
 * `HTMLCanvasElement.prototype.getContext` allerede ved `new Terminal()`
 * (Color.ts). TerminalPane kan derfor ikke renderes i testmiljøet — terminalen
 * mockes her, så view-tests der åbner code-fladen ikke falder på en manglende
 * canvas-implementering (1/12-2026, CI: «Not implemented:
 * HTMLCanvasElement.prototype.getContext»).
 *
 * Stubben dækker de metoder TerminalPane faktisk kalder: `open`/`loadAddon`,
 * `write`/`writeln`/`clear`, `onData` (med `dispose`) og `dispose`. Den holder
 * ikke nogen kontrakt — den skal bare lade komponenten mounte uden at kaste.
 */
vi.mock('@xterm/xterm', () => {
  class TerminalStub {
    element = document.createElement('div')
    write(_s: string) {}
    writeln(_s: string) {}
    clear() {}
    open(_h?: HTMLElement) {}
    loadAddon(_a: unknown) {}
    onData(_cb: (key: string) => void) {
      return { dispose: () => {} }
    }
    dispose() {}
  }
  return { Terminal: TerminalStub }
})
vi.mock('@xterm/addon-fit', () => ({
  FitAddon: class {
    fit() {}
  },
}))

/**
 * Hvor længe `findBy*` og `waitFor` venter før de giver op.
 *
 * Standard er 1000 ms, og den er målt for kort på CI. 29/10-2026 faldt
 * `ChatView.test.tsx > shows optimistic user msg` på CI med
 * «Unable to find an element with the text: hej» efter 1205 ms, mens samme
 * test svarede på 355 ms lokalt og bestod 8/8 isoleret. Hele suiten tog
 * 187 s på CI mod 75 s her — runneren er ~2,5× langsommere, og en
 * `userEvent.type` på fire tastetryk plus den efterfølgende render kan
 * sagtens krydse et sekund når CPU'en er mættet af 392 parallelle filer.
 *
 * 17/10-2026 blev samme test rettet fra `getByText` (synkron, ventede slet
 * ikke) til `findByText`. Det var den rigtige retning, men utlistrækkelig:
 * den arvede stadig de 1000 ms. Fejlen kom igen med samme besked.
 *
 * 3000 ms er ~2,5× den målte fejlgrænse — nok til CI's last, ikke så meget
 * at en test der venter på noget der ALDRIG kommer kan hænge i minutter.
 * Dette ændrer hvad testene venter på, ikke hvad de påstår.
 *
 * `setup.asyncUtilTimeout.test.ts` fælder det hvis linjen forsvinder.
 */
configure({ asyncUtilTimeout: 3000 })

/**
 * jsdom har ingen ResizeObserver.
 *
 * Jarvis' browser-rude bruger den til at melde hullets rektangel ved ENHVER
 * ændring — et window-resize-lytteord ville misse et sidepanel der folder ud.
 * Manglen er testmiljøets, så den stubbes frem for at svække komponenten.
 *
 * Den stod før lokalt i JarvisBrowserPanel.test.tsx. Da ruden fik plads i BÅDE
 * chat- og code-fladen, betød det at enhver view-test der åbnede den bare så
 * et tomt træ — effekten kastede, og React pillede visningen ned igen uden at
 * sige hvorfor (21/9-2026).
 *
 * Den lokale udgave kaldte `cb()` bart, og det var nok for én komponent der
 * ignorerer argumentet. Som GLOBAL stub er det ikke nok: recharts' egen
 * ResponsiveContainer læser `entries[0].contentRect`, og otte cheap-lane-tests
 * gik ned på `Cannot read properties of undefined (reading '0')`. En stub der
 * gælder alle, skal holde den rigtige kontrakt.
 */
class ResizeObserverStub {
  constructor(private cb: (entries: unknown[], obs: unknown) => void) {}
  observe(target?: Element) {
    const r = target?.getBoundingClientRect?.()
    this.cb([{ target, contentRect: r ?? { width: 0, height: 0, top: 0, left: 0, bottom: 0, right: 0, x: 0, y: 0 } }], this)
  }
  disconnect() {}
  unobserve() {}
}
;(globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver = ResizeObserverStub

/**
 * Fold-hukommelsen er delt MODUL-state, ikke komponent-state.
 *
 * Den ligger uden for React med vilje (se `lib/foldHukommelse.ts`: et remount
 * må ikke nulstille folden), og derfor overlever den også fra én test til den
 * næste. Målt 30/10-2026: `ChatFlowPresentation.test.tsx` bruger `runId:
 * 'run-1'` i sin fælles render-hjælper, så én tests udfoldning blev læst som
 * `true` af alle de følgende — 11 tests faldt på `chat-flow-round-label`
 * manglede, fordi gruppen stod udfoldet.
 *
 * Det er testmiljøets problem, ikke komponentens: i produktion er nøglen unik
 * pr. besked. Derfor ryddes den her, ikke ved at svække komponenten.
 */
beforeEach(() => {
  rydFoldHukommelse()
})
