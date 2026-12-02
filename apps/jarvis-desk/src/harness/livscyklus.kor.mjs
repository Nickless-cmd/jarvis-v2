/** Kør matrixen i Chromium: `node livscyklus.kor.mjs <mappe> [scenarie...]` (vite på KONT_URL, standard port 5392). Gemmer én optagelse pr. scenarie og analyserer dem. */
import { chromium } from 'playwright'
import { mkdirSync, writeFileSync } from 'node:fs'
import { SCENARIER } from './livscyklus.scripts.mjs'
import { analyser } from './livscyklus.analyse.mjs'
const [, , mappe, ...valgte] = process.argv
const pace = process.env.PACE ?? 'h80'
mkdirSync(mappe, { recursive: true })
const url = process.env.KONT_URL ?? 'http://localhost:5392/src/harness/kontinuitet.html'
const b = await chromium.launch(process.env.CH ? { executablePath: process.env.CH } : {})
const udfald = {}
for (const [navn, script] of Object.entries(SCENARIER)) {
  if (valgte.length && !valgte.some((v) => navn.startsWith(v))) continue
  const p = await b.newPage({ viewport: { width: 900, height: 800 } })
  await p.goto(`${url}?pace=${pace}&rk=1&h=420&hist=0`, { waitUntil: 'networkidle' }); await p.waitForSelector('#scroll')
  await p.evaluate((s) => window.__spil(s), script)
  const dump = await p.evaluate(() => window.__dump())
  writeFileSync(`${mappe}/${navn}.json`, JSON.stringify({ ...dump, spec: navn }))
  const r = analyser(dump)
  udfald[navn] = r
  console.log(navn.padEnd(44), `tomrum ${String(r.samletTomrumMs).padStart(5)} ms (${r.tomrum.length})`, ` for tidligt ${r.forTidligt.length}`, ` aldrig aktiv ${r.aldrigAktiv.length}`)
  await p.close()
}
writeFileSync(`${mappe}/_oversigt.json`, JSON.stringify(udfald, null, 1))
await b.close()
