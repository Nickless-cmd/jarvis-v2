/** Content Security Policy for Electron renderer pages. */
export function rendererCsp({ development, connectOrigins, widgetNonce }: {
  development: boolean
  connectOrigins: string[]
  /** Engangs-nonce for widget-dokumentets inline-scripts.
   *
   *  Prod-grenen har ikke `'unsafe-inline'` — den ville åbne hele rendereren.
   *  Men en `srcdoc`-iframe ARVER forælderens policy, så uden en nonce blev
   *  widget'ens egne scripts blokeret i den pakkede app, mens de kørte fint på
   *  web-fladen, hvor ingen forælder-policy findes. Målt 15/10-2026: proben i
   *  widget'ens script kørte slet ikke under prod-CSP'en, og rammen blev
   *  stående på 160 px.
   *
   *  Udelades noncen (web, mobil, dev, test), står direktivet uændret. Den
   *  bruges ALDRIG i dev-grenen: dér er `'unsafe-inline'` stadig aktiv, og en
   *  nonce i samme direktiv ville ophæve den — og dermed dræbe Vite og
   *  Reacts egne inline-scripts. */
  widgetNonce?: string
}): string[] {
  const connect = `connect-src 'self' ${connectOrigins.join(' ')}`
  if (development) return [
    "default-src 'self' http://localhost:5174 ws://localhost:5174",
    "script-src 'self' 'unsafe-inline' 'unsafe-eval' http://localhost:5174",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob: https://tile.openstreetmap.org",
    "font-src 'self' data:",
    // 27/10-2026: FilPreview viser PDF som blob:-iframe og video som
    // blob:-<video>. Uden frame-src/media-src falder begge tilbage til
    // default-src, og en blob:-URL er ikke 'self' — indholdet blokeres
    // tavst (blank rude, ingen fejlbesked). Samme regel i begge grene.
    "frame-src 'self' blob: https://www.youtube-nocookie.com",
    "media-src 'self' blob:",
    `${connect} http://localhost:5174 ws://localhost:5174`,
  ]
  // Rækkefølgen er ikke kosmetisk: `'nonce-…'` er en kilde som de andre, og en
  // tom værdi ville være en syntaksfejl der dropper HELE direktivet — derfor
  // tilføjes den kun når den findes.
  const scriptSrc = [
    "'self'",
    // Shiki's Oniguruma tokenizer compiles WebAssembly in the renderer.
    // This permits that operation without enabling JavaScript eval.
    "'wasm-unsafe-eval'",
    ...(widgetNonce ? [`'nonce-${widgetNonce}'`] : []),
  ]
  return [
    "default-src 'self'",
    `script-src ${scriptSrc.join(' ')}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob: https://tile.openstreetmap.org",
    "font-src 'self' data:",
    // 27/10-2026: FilPreview viser PDF som blob:-iframe og video som
    // blob:-<video>. Uden frame-src/media-src falder begge tilbage til
    // default-src 'self', og en blob:-URL er ikke 'self' — iframe'en blev
    // blokeret og panelet stod blankt (maalt: Bjørn saa en hvid rude,
    // ingen fejlbesked). En blob:-iframe ARVER forælderens policy, så
    // direktivet skal stå HER, ikke kun på iframe'ens egen respons.
    "frame-src 'self' blob: https://www.youtube-nocookie.com",
    "media-src 'self' blob:",
    connect,
  ]
}

/** Afgør om en subframe-navigation i Electron (`will-frame-navigate`) må tillades.
 *
 *  En sandboxet `srcdoc`-widget har uigennemsigtig origin (`initiator === 'null'`).
 *  Den må indlæse sit eget `about:srcdoc`, men aldrig navigere sig selv til
 *  eksterne URL'er, `'self'`, `blob:`, `data:` eller `file:`. Rendererens egne
 *  `blob:`-frames (FilPreview PDF) tillades kun når initiatoren ikke er `'null'`. */
export function erTilladtSubframeNavigation(details: {
  isMainFrame: boolean
  url: string
  initiator?: string | null
}): boolean {
  if (details.isMainFrame) return true
  const url = (details.url || '').trim().toLowerCase()
  if (url === 'about:srcdoc') return true
  const initiator = (details.initiator || '').trim().toLowerCase()
  if (url.startsWith('blob:') && initiator !== '' && initiator !== 'null') return true
  // YouTube-embed (syvende boelge): kun den ene origin og det ene sti-praefiks,
  // og aldrig fra en sandboxet widget (initiator 'null') — samme regel som
  // blob:-grenen ovenfor.
  if (url.startsWith('https://www.youtube-nocookie.com/embed/') && initiator !== '' && initiator !== 'null') return true
  return false
}
