/**
 * BROWSER-HARNESS — den godkendte HTML-demos livscyklus, gennem den komponent
 * der faktisk tegner en besked (`MessageRow`).
 *
 * ## Kontrakten er demoen, ikke min fortolkning
 *
 * `~/Hentet/jarvis-livscyklus.html` (Bjørns maskine) er acceptkontrakten.
 * Dens `run()` er læst ord for ord, og rækkefølgen er:
 *
 *   Syntese A → R1 → Syntese B → R2 → [hovedfold lukker] → Slutbesked
 *     → R3 → Syntese C → R4 → Syntese D → tur afsluttet
 *
 * Demoen viser med sin `cycle()` præcis fire trin pr. runde:
 *
 *   hide()   → den aktive rundelinje fader ud (260 ms)
 *   round()  → den EFTERLADTE runde lander som en synlig række på sin plads
 *   text()   → syntesen paces ord for ord, mens den aktive linje er skjult
 *   show()   → den aktive linje fader ind igen med NÆSTE etiket
 *
 * R3/R4/C/D ligger EFTER den terminale leverance. Demoen holder dem synlige
 * hele turen og folder dem først væk ved tur-slut (`external.forEach(closed)`).
 * Uden dem kan en måling af «eksterne runder foldes væk» bestå på `0 === 0`.
 *
 * `?mode=chat|code`. `window.__trin(n)` ruller serveren frem,
 * `window.__delta(i, n)` klipper blok `i` til `n` tegn (delta-ankomst),
 * `window.__serverSlut()` afslutter turen, `window.__persisteret()` remounter
 * som en gemt besked (ingen pacing, ingen streaming).
 *
 * Køres med `npx vite --port 5299` → `/src/harness/rundelivscyklus.html?mode=code`.
 */
import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import '../styles/tokens.css'
import '../styles/raekkevisning.css'
import { MessageRow } from '../components/rich/MessageRow'
import { SettingsProvider } from '../contexts/SettingsContext'
import { RAEKKE_KEY } from '../lib/visningsPref'
import type { ContentBlock } from '../lib/sseProtocol'

localStorage.setItem(RAEKKE_KEY, '1')
const mode = new URLSearchParams(location.search).get('mode') === 'chat' ? 'chat' : 'code'
const LEN = Number(new URLSearchParams(location.search).get('len') ?? 4)

// A er kort: paceren er færdig med den når R1 ankommer, så R1 bliver synlig
// som aktiv linje. B og de øvrige er lange (`len`): de pacer længe nok til at
// fadet, overdragelsen og fold-animationen kan observeres frame for frame.
const lang = (navn: string) => `${navn}. ` + 'Dette er en lang syntese der skal pace gennem flere sekunder. '.repeat(navn === 'SYNTESE-A' ? 4 : LEN)
// `roundComplete` er RUNTIME-BEVISET for at alle kallene i runden er afsluttet
// (`round_complete`-eventet). Uden det i fixturen blev den produktionsgren der
// læser det, aldrig prøvet — og en måling af «linjen bliver skjult gennem
// syntesen» kunne bestå på et felt der aldrig var sat. Runtime sender det for
// R1's kald før syntese B ankommer, så fixturen skal gøre det samme.
const tool = (id: string, complete = false): ContentBlock => ({
  type: 'tool_use', id, name: 'bash', input: { command: `echo ${id}` },
  status: 'done', result: 'ok', roundComplete: complete,
})

// KUN SLUTBESKEDEN ER TERMINAL (28/11-2026). Fixturen stemplede før Syntese-A
// som `final_answer`, og så målte harnessen en verden hvor den FØRSTE syntese
// var slutsvaret: alt efter den faldt ud af folden. Runtime stempler i
// virkeligheden kun den terminale leverance med `delivery: 'terminal'`.
const text = (navn: string, terminal = false): ContentBlock => ({
  type: 'text', text: lang(navn), phase: terminal ? 'final_answer' : 'commentary',
  code_answer_protocol: 1,
  // `code_answer_start` er det signal der FAKTISK lukker folden i produktion
  // (`codeAnswerStarted`). Uden det stod `svarBegyndt` falsk for evigt, folden
  // blev aldrig lukket, og harnessen målte en verden hvor terminal-pacingen
  // altid kørte foran fold-animationen — målt 28/11-2026: `aaben=true`,
  // `ydreO=1.00` gennem hele trin 6. Målingen var derfor ugyldig, ikke grøn.
  ...(terminal ? { delivery: 'terminal' as const, code_answer_start: true } : {}),
})

// Indeks:  0     1            2    3            4    5          6    7    8    9
// `roundKey` er RUNTIME-BEVISET rundeidentitet (`begin_round` stempler den på
// hver blok). Uden den faldt `rundeTilstande` tilbage på sin ordinal-gætning, og
// målingen af «den aktive linje beholder sin identitet» kunne bestå på en
// identitet fixturen selv havde opdigtet. Målt 10/12-2026: fixturen havde NUL
// roundKey efter at komponenten begyndte at kræve den (49669b5b4).
const RUUNDE: Record<number, string> = {
  // Runden er ÉT modelkald. Teksten EFTER et værktøjskalds resultat skrives af
  // det NÆSTE modelkald og hører derfor til den næste runde — ikke til den
  // runde der kaldte værktøjet. Fixturen lagde før syntesen sammen med det kald
  // den fulgte (`round:1` = R1 + SYNTESE-B), så rundens sidste blok var kaldet
  // selv, `efterfoelgerFindes` var falsk for evigt, og overdragelsen aktiv →
  // afsluttet kunne ikke indtræffe: målt 10/12-2026 stod R1 `active` gennem
  // alle 629 frames. Mønstret her er runtime's: kaldet og den syntese der
  // indleder næste runde deler ALDRIG nøgle.
  0: 'rl:round:0',
  1: 'rl:round:1', 2: 'rl:round:1',
  3: 'rl:round:2', 4: 'rl:round:2',
  5: 'rl:round:3', 6: 'rl:round:3',
  7: 'rl:round:4', 8: 'rl:round:4',
  9: 'rl:round:5',
}
const ALLE: ContentBlock[] = [
  tool('r0'), text('SYNTESE-A'), tool('R1'), text('SYNTESE-B'), tool('R2'),
  text('SLUTBESKED', true),
  tool('R3'), text('SYNTESE-C'), tool('R4'), text('SYNTESE-D'),
].map((b, i) => ({ ...b, roundKey: RUUNDE[i] }))
// trin → antal blokke serveren har sendt
const ANTAL = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]

function Harness() {
  const [trin, setTrin] = useState(0)
  const [slut, setSlut] = useState(false)
  const [persist, setPersist] = useState(false)
  const w = window as unknown as Record<string, unknown>
  w.__trin = (n: number) => { setSlut(false); setTrin(n) }
  w.__serverSlut = () => setSlut(true)
  w.__persisteret = () => setPersist(true)
  // ── DELTA-LEVERING (28/11-2026) ────────────────────────────────────────
  // Fixturen leverede hver syntese som ÉN færdig blok. Det er ikke den form
  // serveren sender i: en syntese ankommer som deltas, og paceren indhenter i
  // pausen mellem dem. Uden deltas kan harnessen ikke afgøre om gaten holder
  // gennem hele syntesen eller slipper mellem to delta. `__delta(i, n)` klipper
  // blok `i` til `n` tegn, så ankomsten kan drives frame for frame.
  const [klippet, setKlippet] = useState<Record<number, number>>({})
  w.__delta = (i: number, n: number) => setKlippet((d) => ({ ...d, [i]: n }))
  w.__nulstilDelta = () => setKlippet({})
  // Blokkens FULDE længde — så målingen kan afgøre «paceren er bagud» mod det
  // target der faktisk gælder, i stedet for at gætte ud fra DOM'en.
  w.__fuld = (i: number) => {
    const b = ALLE[i]
    return b && b.type === 'text' ? b.text.length : 0
  }
  const blocks = ALLE.slice(0, ANTAL[trin]).map((b, i) => {
    const n = klippet[i]
    return n === undefined || b.type !== 'text' ? b : { ...b, text: b.text.slice(0, n) }
  })
  const streaming = !persist && !slut && trin > 0
  const live = !persist && trin > 0
  return (
    <SettingsProvider>
      <div style={{ maxWidth: 760, padding: 24 }}>
        <MessageRow
          key={persist ? 'gemt' : 'live'}
          role="assistant" presentation={mode} density="compact"
          blocks={persist ? ALLE : blocks}
          streaming={streaming}
          status={streaming ? 'working' : 'done'}
          // 10/12-2026 (Bjørn): grænsen må IKKE opdigtes af en prop. Før stod
          // her `trin > 1`, som erklærede svaret begyndt ved trin 2 — hvor der
          // endnu ikke findes nogen svarblok. Så blev synteserne A/B læst som
          // besvarelse, og målingen bestod på en grænse fixturen selv opdigtede.
          // Nu driver den ÆGTE svarblok grænsen (`delivery: 'terminal'` /
          // `code_answer_start`), præcis som runtimen stempler den.
          finalAnswerStarted={!persist && blocks.some((b) => b.type === 'text'
            && (b.delivery === 'terminal' || b.code_answer_start === true))}
          arbejdeEfterSvar={false}
          runId="rl-run" turId="rl-tur" beskedId="rl-besked"
          turStart={Date.now() - 5000}
          paceFinalAnswer={live && mode === 'chat'}
          flushFinalAnswer={false}
        />
      </div>
    </SettingsProvider>
  )
}
createRoot(document.getElementById('root')!).render(<Harness />)
