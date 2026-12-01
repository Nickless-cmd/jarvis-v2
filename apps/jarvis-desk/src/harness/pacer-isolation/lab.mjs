/**
 * Scenarier og tekst til pacer-lab. Ren JS, deterministisk; kører i browseren.
 *
 * En leveringsplan ([tMs, tegn]) deles i «synteser» og et evt. slutsvar: leveringer der ligger mere end 1,5 s fra
 * hinanden er hver sin syntese (som i Code Mode, hvor værktøjskald står imellem). Til hver får laben ægte Markdown
 * i PRÆCIS det antal tegn planen leverer, så alle kolonner modtager samme tekst på samme tidspunkt.
 */
import * as S from './schedules.mjs'
import { bursts } from './metrics.mjs'

const lig = (n, pakOrd = 15, pakMs = 500) => {
  const ud = []
  const pak = Math.round(pakOrd * 6.3)
  let sendt = 0
  for (let t = 0; sendt < n; t += pakMs) { const x = Math.min(pak, n - sendt); ud.push([t, x]); sendt += x }
  return ud
}

/** `svarSidst`: den sidste levering er slutsvaret (overskrift, punkter), ikke en syntese. */
export const LAB_SCENARIER = [
  { navn: 'Korte agentiske synteser (som video 1)', plan: S.agentisk(S.AGENTISKE.kort), svarSidst: true },
  { navn: 'Længere synteser (som video 2)', plan: S.agentisk(S.AGENTISKE.lang), svarSidst: true },
  { navn: 'Korte synteser med netværksjitter', plan: S.agentisk(S.AGENTISKE.kort, true), svarSidst: true },
  { navn: 'Gentagne impulser oven på jævn strøm', plan: S.KANDIDAT_PLANER['gentagne impulser oven på 90 tegn/s'].plan, svarSidst: false },
  { navn: 'Netværksjitter: uregelmæssig levering', plan: S.KANDIDAT_PLANER['netværksjitter: uregelmæssig ~200 tegn/s'].plan, svarSidst: false },
  { navn: 'Netværksjitter: stalls og hug', plan: S.KANDIDAT_PLANER['netværksjitter: stalls og hug (200 tegn/s)'].plan, svarSidst: false },
  { navn: 'Netværksjitter: Poisson', plan: S.KANDIDAT_PLANER['netværksjitter: poisson (mean 250 ms, 50 tegn)'].plan, svarSidst: false },
  { navn: 'Afsluttende besvarelse, jævn (ca. 1400 tegn)', plan: lig(1400), svarSidst: true },
  { navn: 'Afsluttende besvarelse, i store hug', plan: [[0, 380], [1200, 420], [2600, 300], [3300, 350]], svarSidst: true },
  { navn: 'Én kort syntese, så slutsvar', plan: [[0, 150], ...lig(900).map(([t, n]) => [t + 6500, n])], svarSidst: true },
]

let seed = 1
const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296 }

const SYNTESER = [
  'Jeg har læst `{f}` og fundet årsagen: værdien bliver sat før **{b}** er klar.',
  'Nu retter jeg kontrakten i den fælles model og kører testen igen.',
  'Testen fejlede på `{f}`, så jeg ser på hvad `{b}` faktisk returnerer.',
  'Det ligner en kapløbstilstand mellem to opdateringer, ikke en fejl i selve beregningen.',
  'Jeg samler først de berørte filer og måler bagefter, så vi ikke gætter.',
  '**Fundet:** `{b}` bliver kaldt to gange, og den anden gang overskriver den første.',
  'Rettelsen er lille: jeg flytter kaldet til efter `{f}` og beholder resten uændret.',
  'Nu kører jeg hele suiten, fordi ændringen kan ramme flere moduler end de tre jeg rørte.',
  'Resultatet matcher det forventede, og de to ældre fejl er uafhængige af denne ændring.',
  'Jeg tjekker lige om samme mønster findes i `{f}`, før jeg går videre til næste trin.',
  'Der er ingen andre kaldere af `{b}`, så ændringen er lokal.',
  'Testen jeg skrev først fejler som forventet, så jeg ved at den faktisk måler fejlen.',
  'Det betyder at **rækkefølgen** er afgørende, ikke selve værdien.',
  'Jeg læser loggen igen for at se om den anden fejl hænger sammen med den første.',
  'Typerne passer, men en enkelt grænse mangler en vagt, som jeg tilføjer nu.',
  'Efter rettelsen er forskellen målbar: kaldet sker nu præcis én gang pr. runde.',
  'Jeg lader `{f}` stå urørt, fordi den ikke er en del af årsagen.',
  'Nu har jeg nok til at samle det hele i ét commit med en forklaring.',
]
const SVAR = [
  'Jeg har rettet fejlen i `{f}` og verificeret den med både de målrettede tests og hele suiten.',
  'Årsagen var, at `{b}` blev kaldt før den fælles model var klar, så den første værdi gik tabt.',
  'Alle ændringer ligger i ét commit, og intet i produktionen er rørt udover den ene fil.',
  'Jeg har ikke ændret opførslen for de eksisterende kald, kun rækkefølgen de udføres i.',
]
const PUNKTER = [
  'kaldet til `{b}` er flyttet til efter `{f}`',
  'testen dækker nu begge rækkefølger og fejler hvis de byttes om',
  'ingen ændring i konfigurationen eller i de eksterne grænseflader',
  'de to ældre fejl er uændrede og registreret separat',
]
const FIL = ['paceRate.ts', 'streamReducer.ts', 'MessageRow.tsx', 'rundeTrin.ts', 'codeTurn.ts']
const FUNK = ['naesteRate', 'foldToolResults', 'visibleBlocks', 'arbejdsTrin', 'afslut']
const fyldTpl = (s) => s.replace(/\{f\}/g, FIL[Math.floor(rnd() * FIL.length)]).replace(/\{b\}/g, FUNK[Math.floor(rnd() * FUNK.length)])

/** Greedy på ord, så resultatet er præcis `n` tegn (rest fyldt med mellemrum). Strukturtegn (\n) hænger fast på det forrige ord. */
function tilLaengde(tokens, n) {
  let ud = ''
  for (const t of tokens) {
    const del = t.startsWith('\n') ? t : (ud ? ' ' + t : t)
    if (ud.length + del.length > n - 1) break
    ud += del
  }
  if (/[\wæøåÆØÅ`*]$/.test(ud) && ud.length < n) ud += '.'
  return ud.padEnd(n, ' ').slice(0, n)
}
/** Én pulje pr. scenarie, så ingen sætning gentages før alle er brugt (på tværs af synteserne). */
let delPulje = () => ''
function pulje(kilde) {
  let kø = []
  return () => { if (!kø.length) { kø = kilde.map((_, i) => i); for (let i = kø.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [kø[i], kø[j]] = [kø[j], kø[i]] } } return kilde[kø.pop()] }
}
function syntese(n) {
  const tokens = []
  while (tokens.join(' ').length < n + 40) tokens.push(...fyldTpl(delPulje()).split(' '))
  return tilLaengde(tokens, n)
}
function svar(n) {
  const tokens = ['**Resultat:**', ...fyldTpl(SVAR[0]).split(' '), ...fyldTpl(SVAR[1]).split(' '), '\n\n## Hvad er ændret\n\n-']
  PUNKTER.forEach((p, i) => { tokens.push(...fyldTpl(p).split(' ')); tokens.push(i < PUNKTER.length - 1 ? '\n-' : '\n\n') })
  tokens.push(...fyldTpl(SVAR[2]).split(' '), ...fyldTpl(SVAR[3]).split(' '))
  while (tokens.join(' ').length < n + 40) tokens.push(...fyldTpl(delPulje()).split(' '))
  return tilLaengde(tokens, n)
}

/** Byg tekst og segmenter for et scenarie. Returnerer { tekst, segmenter:[{art, fra, til}], total }. */
export function byggTekst(scenarie, s = 5) {
  seed = s
  delPulje = pulje(SYNTESER)
  const b = bursts(scenarie.plan, 1500)
  let tekst = ''
  const segmenter = []
  b.forEach((x, i) => {
    const n = x.total - x.foer
    const erSvar = scenarie.svarSidst && i === b.length - 1
    const del = erSvar ? svar(n) : syntese(n)
    segmenter.push({ art: erSvar ? 'svar' : 'syntese', fra: tekst.length, til: tekst.length + n })
    tekst += del
  })
  return { tekst, segmenter, total: tekst.length }
}
