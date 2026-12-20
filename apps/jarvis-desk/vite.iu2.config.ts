import { defineConfig, mergeConfig } from 'vite'
import base from './vite.config'
// Isolated acceptance preview: never replaces the shipped app entry or build output.
export default defineConfig(env => mergeConfig(typeof base === 'function' ? base(env) : base, {
  build: {outDir: 'dist-iu2', rollupOptions: {input: 'iu2-composition.html'}},
}))
