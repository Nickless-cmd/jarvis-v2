/**
 * Vite-konfiguration KUN til Code Mode-prøven (`src/harness/pacer-isolation/` + `kontinuitet.html`).
 * Den er produktionens konfiguration med ét tillæg: importer af `lib/usePacedBlocks` opløses til prøve-erstatningen,
 * som selv importerer den rigtige hook. Ingen kildefil i `src/lib` eller `src/components` er ændret.
 *   npx vite --config vite.proeve.config.ts --port 5392 --strictPort
 */
import { defineConfig, mergeConfig, type Plugin } from 'vite'
import { resolve } from 'node:path'
import base from './vite.config'

const erstat = resolve(__dirname, 'src/harness/pacer-isolation/usePacedBlocksProeve.ts')
const proeve: Plugin = {
  name: 'proeve-usePacedBlocks',
  enforce: 'pre',
  resolveId(kilde, importer) {
    if (!/\/lib\/usePacedBlocksH80(\.ts)?$/.test(kilde)) return null
    if (importer && importer.endsWith('usePacedBlocksProeve.ts')) return null
    return erstat
  },
}
export default defineConfig((env) =>
  mergeConfig((base as (e: typeof env) => object)(env), {
    plugins: [proeve],
    server: { port: 5392 },
  }),
)
