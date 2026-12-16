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
  server: {
    proxy: {
      // Alt der ikke er en fil hos vite går til API'et.
      '/': {
        target: process.env.PROBE_API ?? 'http://127.0.0.1:8101',
        bypass: (req) => {
          const sti = (req.url ?? '/').split('?')[0]
          const lokal = sti === '/' || sti.startsWith('/@') ||
            [__dirname, resolve(__dirname, 'public')].some((rod) => existsSync(join(rod, sti)))
          return lokal ? req.url : undefined
        },
      },
    },
  },
}))
