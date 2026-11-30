/** Build the real renderer fixture with the application's production Vite config. */
import { build } from 'vite'
import { resolve } from 'node:path'
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
const out = resolve(process.argv[2] || '/tmp/jarvis-code-lifecycle/desk')
const mode = process.argv[3] === 'web' ? 'web' : 'production'
const files = execFileSync('git', ['ls-files', 'src', 'electron', 'vite.config.ts', 'package-lock.json'], { encoding: 'utf8' })
  .trim().split('\n').filter((p) => /\.(tsx?|css|json)$/.test(p))
const hashes = Object.fromEntries(files.map((p) => [p, createHash('sha256').update(readFileSync(p)).digest('hex')]))
await build({ mode, build: { outDir: out, emptyOutDir: true,
  rollupOptions: { input: resolve('src/harness/code-lifecycle.html') } } })
writeFileSync(resolve(out, 'source-manifest.json'), JSON.stringify({
  mode, head: execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim(),
  sourceDigest: createHash('sha256').update(JSON.stringify(hashes)).digest('hex'), hashes,
  fixture: 'src/harness/code-lifecycle.html',
}, null, 2))
