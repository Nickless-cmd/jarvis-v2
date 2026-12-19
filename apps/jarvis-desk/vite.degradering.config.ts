/**
 * Kun til accept-scenariet `degradering` (scripts/run_flade_acceptance.py):
 * den RIGTIGE web-app fra `index.html`, med API'et proxet til den isolerede
 * instans, så klienten kan bruge sin egen origin som i produktion.
 */
import { defineConfig, mergeConfig, type ConfigEnv, type UserConfig } from 'vite'
import { existsSync } from 'node:fs'
import { join, resolve } from 'node:path'
import base from './vite.config'

export default defineConfig((env) => mergeConfig((base as (e: ConfigEnv) => UserConfig)(env), {
  plugins: [{
    // `/sw.js` bygges kun af produktions-bundlen. Under vite-dev ender
    // registreringen ellers i proxyet og giver 404 i konsollen (målt 18/12-2026:
    // «A bad HTTP response code (404) was received when fetching the script»).
    name: 'degradering-sw-stub',
    configureServer(server) {
      server.middlewares.use('/sw.js', (_req, res) => {
        res.setHeader('Content-Type', 'text/javascript')
        res.setHeader('Cache-Control', 'no-store')
        res.end('// accept-scenarie: ingen service worker under vite-dev\n')
      })
    },
  }],
  server: {
    proxy: {
      // Alt der ikke er en fil hos vite går til API'et.
      '/': {
        target: process.env.PROBE_API ?? 'http://127.0.0.1:8101',
        bypass: (req) => {
          const sti = (req.url ?? '/').split('?')[0]
          // Vites egne præfikser er ALTID lokale: på en ren checkout findes
          // `node_modules/.vite/deps` ikke endnu, når browseren første gang
          // beder om filerne (målt: proxyet til API'et gav 401).
          const lokal = sti === '/' || ['/@', '/src/', '/node_modules/'].some((p) => sti.startsWith(p)) ||
            [__dirname, resolve(__dirname, 'public'), resolve(__dirname, 'dist-web')].some((rod) => existsSync(join(rod, sti)))
          return lokal ? req.url : undefined
        },
      },
    },
  },
}))
