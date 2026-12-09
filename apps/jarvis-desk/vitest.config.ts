import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // To desk-suiter importerer MOBILENS kilde for at sammenligne de to
  // implementeringer (`widgetLive.isolation` og `widgetLiveFreshness`). Vite
  // slår tsconfig op ud fra FILENS placering, så den lander på
  // `apps/mobile/tsconfig.json` — og den `extends`er `expo/tsconfig.base`, som
  // desk-jobbet ikke installerer. Målt 9/12-2026: begge suiter døde med
  // `TSConfckParseError: failed to resolve "extends":"expo/tsconfig.base"`,
  // reproduceret lokalt ved at skjule `apps/mobile/node_modules`.
  //
  // `tsconfigRaw` som STRENG springer opslaget over (vite: `typeof tsconfigRaw
  // !== "string"` → `loadTsconfigJsonForFile`). Værdierne spejler desks egen
  // tsconfig. Intet går tabt: ingen desk-test importerer via `paths`, og
  // `@`-aliaset står i `vite.config.ts`, ikke i tsconfig.
  esbuild: {
    tsconfigRaw: JSON.stringify({
      compilerOptions: {
        target: 'ES2022',
        jsx: 'react-jsx',
        useDefineForClassFields: true,
      },
    }),
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}', 'electron/**/*.test.ts'],
  },
})
