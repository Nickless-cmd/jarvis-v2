// ESLint for jarvis-desk.
//
// Sat op 8/9-2026 efter at et `useMemo` under en betinget return braekkede hele
// visningen med React #310 hos Bjoern. Det vaerste ved den fejl var hvor stille
// den var: tsc var ren, alle 605 tests groenne, buildet lykkedes og releasen gik
// ud — appen var ubrugelig foerst da han aabnede den. Intet i kaeden kiggede paa
// hook-raekkefoelge.
//
// `npm run lint`-scriptet har eksisteret hele tiden og pegede paa en config der
// ikke fandtes.
//
// Regelsaettet er bevidst SMALT. Formaalet er de fejl der ikke kan ses i en
// test og ikke fanges af tsc — ikke at omskrive husets stil. En lint der
// larmer om formatering bliver slaaet fra, og saa er vagten vaek igen.

import js from '@eslint/js'
import tseslint from 'typescript-eslint'
import reactHooks from 'eslint-plugin-react-hooks'

export default tseslint.config(
  {
    ignores: ['dist/**', 'dist-iu2/**', 'dist-web/**', 'dist-electron/**', 'release/**', 'node_modules/**'],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ['**/*.{ts,tsx}'],
    plugins: { 'react-hooks': reactHooks },
    rules: {
      // ── grunden til at denne fil findes ──────────────────────────────────
      'react-hooks/rules-of-hooks': 'error',
      // Manglende afhaengigheder er en advarsel, ikke en fejl: flere effekter
      // her udelader BEVIDST en afhaengighed (se kommentarerne i
      // SessionContext og CodePanel), og en haard fejl ville tvinge dem til at
      // slaa hele reglen fra.
      'react-hooks/exhaustive-deps': 'warn',

      // ── stoej der ville faa nogen til at slukke for lint'en ──────────────
      '@typescript-eslint/no-explicit-any': 'off',
      '@typescript-eslint/no-unused-vars': [
        'warn',
        { argsIgnorePattern: '^_', varsIgnorePattern: '^_' },
      ],
      '@typescript-eslint/no-empty-object-type': 'off',
      'no-empty': ['error', { allowEmptyCatch: true }],
    },
  },
  {
    // Electron-hovedprocessen og tests koerer i Node, ikke i browseren.
    files: ['electron/**/*.ts', '**/*.test.{ts,tsx}', 'vite.config.ts'],
    languageOptions: {
      globals: {
        process: 'readonly', __dirname: 'readonly', require: 'readonly',
        console: 'readonly', Buffer: 'readonly', module: 'writable',
      },
    },
    rules: {
      // `electron/bridge.ts` baerer @ts-nocheck med vilje.
      '@typescript-eslint/ban-ts-comment': 'off',
    },
  },
  {
    // Build-hooks er CommonJS og koerer i Node under electron-builder.
    files: ['build-hooks/**/*.cjs', '**/*.cjs'],
    languageOptions: {
      sourceType: 'commonjs',
      globals: {
        require: 'readonly', module: 'writable', exports: 'writable',
        __dirname: 'readonly', process: 'readonly', console: 'readonly',
      },
    },
    rules: { '@typescript-eslint/no-require-imports': 'off' },
  },
  {
    // Canvas-tegning skrevet som taette udtryk (`a ? ctx.lineTo(…) : …`). Det
    // er en stil-praeference, ikke en fejl, og at omskrive tegnekoden for at
    // goere en linter glad ville vaere at aendre virkende kode uden grund.
    files: ['src/components/PresenceOrb.tsx'],
    rules: { '@typescript-eslint/no-unused-expressions': 'off' },
  },
  {
    // Mockups er standalone forhaandsvisninger — HTML + vanilla JS der aabnes
    // i en browser, ikke i appen. De bruger browser-globaler, og de bruger
    // `this`-aliaser med vilje (mekanikken kopieres direkte ind i en .html-fil).
    //
    // MAALT 4/10-2026: uden denne blok faldt CI med 38 fejl paa `document`,
    // `window` og `setTimeout` alene. Mockups laa ikke i `ignores`, saa
    // app'ens regelsaet blev koert paa browser-kode. Blokken her er valgt
    // frem for et ignore, saa filerne stadig bliver laest igennem.
    files: ['mockups/**/*.js'],
    languageOptions: {
      globals: {
        document: 'readonly', window: 'readonly', console: 'readonly',
        setTimeout: 'readonly', clearTimeout: 'readonly',
        setInterval: 'readonly', clearInterval: 'readonly',
        getComputedStyle: 'readonly', requestAnimationFrame: 'readonly',
      },
    },
    rules: { '@typescript-eslint/no-this-alias': 'off' },
  },
  {
    // Browser-harnessen (`src/harness/`) er Playwright-scripts: de koerer i
    // Node, men naesten al deres kode ligger inde i `page.evaluate`-callbacks
    // og eksekveres i Chromium. De er derfor hverken Node- eller app-kode.
    //
    // MAALT 27/11-2026: uden denne blok faldt ci med 96 `no-undef`-fejl paa
    // `window`, `document`, `performance`, `console` og
    // `requestAnimationFrame` — alle i de fire `.mjs`-filer. Fejlen stod i
    // hver eneste commit fra `720760114` til `8901c22d7`, mens jeg lokalt
    // koerte `tsc` og `vitest`, som begge springer lint over. Blokken er
    // valgt frem for et ignore, saa maalingerne stadig bliver laest igennem.
    files: ['src/harness/**/*.mjs'],
    languageOptions: {
      sourceType: 'module',
      globals: {
        process: 'readonly', console: 'readonly', URL: 'readonly',
        Buffer: 'readonly', __dirname: 'readonly', __filename: 'readonly',
        setTimeout: 'readonly', clearTimeout: 'readonly',
        setInterval: 'readonly', clearInterval: 'readonly',
        fetch: 'readonly', performance: 'readonly',
        document: 'readonly', window: 'readonly', localStorage: 'readonly',
        navigator: 'readonly', getComputedStyle: 'readonly',
        requestAnimationFrame: 'readonly', cancelAnimationFrame: 'readonly',
        // `Node.DOCUMENT_POSITION_FOLLOWING` i `maal-ekstra-runde.mjs` maaler
        // om hale-containeren staar EFTER besvarelsen i DOM'en. Uden den her
        // faldt ci paa praecis én `no-undef` — blokken ovenfor blev skrevet
        // samme dag og dækkede alt andet, saa fejlen var usynlig i 96-fixet.
        Node: 'readonly',
      },
    },
  },
  {
    // Standalone Node-scripts (fx `scripts/syntest.mjs`) koerer uden for
    // bundleren, men refererer ogsaa browser-globaler inde i `page.evaluate`-
    // callbacks, fordi koden eksekveres i den side der testes.
    //
    // MAALT 9/11-2026: uden denne blok faldt ci med 23 `no-undef`-fejl paa
    // `process`, `console`, `document`, `window`, `localStorage` og `URL` —
    // alle i `scripts/syntest.mjs`, som blev tilfoejet i 070310cff. Blokken er
    // valgt frem for et ignore, saa scriptet stadig bliver laest igennem.
    // MAALT 19/12-2026: samme fejlform igen, nu for maale-scripts i pakkens
    // rod (`afgoer*.mjs`, `maal-*.mjs`, `proeve-*-browser.mjs`, `dump-pwa.mjs`).
    // De blev tilfoejet med Intelligent UI uden at blive lagt i denne blok, saa
    // ci faldt med 241 `no-undef` paa browser-globaler der kun findes inde i
    // `page.evaluate`-callbacks. `*.mjs` daekker hele roden — de er alle
    // maalevaerktoejer der koerer i baade Node og Chromium.
    files: ['scripts/**/*.{mjs,js}', '*.mjs'],
    languageOptions: {
      sourceType: 'module',
      globals: {
        process: 'readonly', console: 'readonly', URL: 'readonly',
        Buffer: 'readonly', __dirname: 'readonly', __filename: 'readonly',
        setTimeout: 'readonly', clearTimeout: 'readonly',
        setInterval: 'readonly', clearInterval: 'readonly',
        fetch: 'readonly', performance: 'readonly',
        document: 'readonly', window: 'readonly', localStorage: 'readonly',
        navigator: 'readonly',
        // MAALT 30/11-2026: `verify-code-lifecycle.mjs` og
        // `verify-code-realistic.mjs` maaler computed style og DOM-mutationer
        // inde i `page.evaluate`-callbacks, saa koden koerer i Chromium — ikke
        // i Node. Uden de fem faldt ci med 12 `no-undef`-fejl, og
        // `desk-release` blev en kladde Bjoern ikke kunne hente.
        getComputedStyle: 'readonly', requestAnimationFrame: 'readonly',
        cancelAnimationFrame: 'readonly', MutationObserver: 'readonly',
        Element: 'readonly',
        // MAALT 19/12-2026: `proeve-intelligent-ui-browser.mjs` og
        // `maal-pwa-layout.mjs` bruger fetch- og DOM-typer inde i
        // `page.evaluate`, og `location` staar i flere af afgoer-scriptene.
        location: 'readonly', NodeFilter: 'readonly', Node: 'readonly',
        Headers: 'readonly', Response: 'readonly', TextDecoder: 'readonly',
        crypto: 'readonly',
      },
    },
    rules: {
      // Maalevaerktoej, ikke produktionskode: en ubrugt lokal midt i en
      // maaling er stoej, ikke en fejl der skal blokere en release.
      'no-unused-vars': 'warn',
      '@typescript-eslint/no-unused-vars': 'warn',
    },
  },
)
