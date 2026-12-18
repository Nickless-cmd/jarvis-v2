/** Kun til maal-paritet-bygget.mjs (række 74): web-build med BÅDE app-indgang og fladekatalog-siden. */
import { defineConfig, mergeConfig } from 'vite'
import { resolve } from 'node:path'
import base from './vite.config'

export default defineConfig((env) =>
  mergeConfig((base as (e: typeof env) => object)(env), {
    build: { rollupOptions: { input: {
      index: resolve(__dirname, 'index.html'),
      katalog: resolve(__dirname, 'flade-katalog-proeve.html'),
    } } },
  }),
)
