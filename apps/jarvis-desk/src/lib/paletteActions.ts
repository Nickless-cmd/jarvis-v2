/**
 * Handlinger til Cmd+K-paletten (6/9-2026, Codex' punkt 6).
 *
 * Paletten søgte kun i samtaler. Store apps føles hurtige fordi navigationen
 * ikke kun hænger i sidebaren — man skal kunne skrive «arbejde» og lande der.
 *
 * Hver handling peger på noget der FAKTISK findes. En palette der tilbyder
 * destinationer som ikke er der, er værre end en der kun kan samtaler:
 * den lærer én at lade være med at bruge den.
 */
export interface PaletteHandling {
  id: string
  navn: string
  /** Hvad man ser når man lander — så valget ikke er et gæt. */
  hvad?: string
  /** Ord der også skal ramme den. Dansk OG engelsk: man skriver begge dele. */
  ord: string[]
  /** Kun for owner? */
  ejer?: boolean
}

export const PALETTE_HANDLINGER: PaletteHandling[] = [
  { id: 'zone:mc', navn: 'Mission Control', hvad: 'Kø, kørsler og godkendelser',
    ord: ['arbejde', 'work', 'cowork', 'queue', 'kø', 'godkend', 'runs'] },
  { id: 'zone:workspace', navn: 'Arbejdsområde', hvad: 'Mapper, lokal adgang og fortryd',
    ord: ['workbench', 'operator', 'kanal', 'checkpoint', 'fortryd', 'workspace'] },
  { id: 'zone:opgaver', navn: 'Opgaver', hvad: 'Sideopgaver Jarvis har flagget',
    ord: ['opgaver', 'sideopgaver', 'tasks', 'flag'] },
  { id: 'zone:agentPool', navn: 'Agent pool', hvad: 'Agenter, mål og seneste arbejde',
    ord: ['agent', 'agents', 'dispatch', 'råd'], ejer: true },
  { id: 'zone:notifikationer', navn: 'Notifikationer (historik)', hvad: 'Arkiv over tidligere beskeder fra Jarvis',
    ord: ['historik', 'arkiv', 'notifikationer', 'log'] },
  { id: 'zone:capacity', navn: 'Modeller og kapacitet', hvad: 'Cheap Lane og udbydere',
    ord: ['cheap', 'lane', 'model', 'provider', 'udbyder', 'kapacitet'], ejer: true },
  { id: 'zone:system', navn: 'Systemstatus', hvad: 'Central, Jarvis Mind og sandbox-observation',
    ord: ['central', 'mind', 'system', 'status', 'manifest'], ejer: true },
  { id: 'settings:general', navn: 'Indstillinger · Generelt', hvad: 'Udseende, sprog, notifikationer og lokation',
    ord: ['indstillinger', 'settings', 'tema', 'theme', 'dark', 'lys', 'sprog', 'svarstil', 'notif', 'notifikationer', 'push', 'besked', 'lokation', 'placering'] },
  { id: 'settings:account', navn: 'Indstillinger · Konto og sikkerhed', hvad: 'Profil, kvote, privatliv og tilladelser',
    ord: ['account', 'konto', 'kvote', 'quota', 'login', 'privacy', 'permission', 'tilladelse', 'privatliv', '2fa', 'enheder'] },
  { id: 'settings:jarvis', navn: 'Indstillinger · Jarvis og hukommelse', hvad: 'Hukommelse, tilstedeværelse og Jarvis',
    ord: ['memory', 'huske', 'minder', 'presence', 'tilstedeværelse'] },
  { id: 'settings:integrations', navn: 'Indstillinger · Værktøjer og forbindelser', hvad: 'Marketplace, apps, MCP og plugins',
    ord: ['marketplace', 'mcp', 'apps', 'connections', 'plugins', 'forbind'] },
  { id: 'settings:runtime', navn: 'Indstillinger · Runtime og hooks', hvad: 'Sandbox, miljøkontakter og tool-hooks',
    ord: ['runtime', 'hooks', 'tool-hooks', 'sandbox', 'sandkasse', 'env'], ejer: true },
  { id: 'settings:about', navn: 'Indstillinger · Forbindelse og om', hvad: 'Server, model, version og tastaturgenveje',
    ord: ['about', 'help', 'hjælp', 'genvej', 'forbindelse', 'connection'] },
  { id: 'surface:nexus', navn: 'Nexus', hvad: 'Valgfri samarbejdsvisning: rum, indbakke, opgaver og filer',
    ord: ['nexus', 'samarbejde', 'peers', 'rum', 'plugin'] },
  { id: 'surface:memory', navn: 'Hukommelse', hvad: 'Det han husker',
    ord: ['memory', 'huske', 'minder'] },
  // «og artifacts» stod her, men galleriet har aldrig vist andet end billeder
  // (det henter kun `listImages`). Artefakterne har deres egen flade nu.
  { id: 'surface:gallery', navn: 'Galleri', hvad: 'Billeder',
    ord: ['gallery', 'billeder', 'images'] },
  { id: 'surface:artifacts', navn: 'Artefakter', hvad: 'Filer Jarvis har skrevet og rettet i mappen',
    ord: ['artifacts', 'artefakter', 'filer', 'ændringer', 'diff'] },
  { id: 'surface:routines', navn: 'Rutiner', hvad: 'Opret, styr og se selvkørende arbejde',
    ord: ['routine', 'rutine', 'autonom', 'gentagelse', 'automation'] },
  { id: 'surface:scheduling', navn: 'Planlagt', hvad: 'Opgaver på klokken',
    ord: ['scheduling', 'planlagt', 'cron', 'schedule', 'wakeup'] },
]

/** Simpel delstrengs-match på navn og synonymer. Tom søgning → alt. */
export function filtrerHandlinger(
  q: string, erEjer: boolean, handlinger = PALETTE_HANDLINGER,
): PaletteHandling[] {
  const synlige = handlinger.filter((h) => !h.ejer || erEjer)
  const s = q.trim().toLowerCase()
  if (!s) return synlige
  return synlige.filter(
    (h) => h.navn.toLowerCase().includes(s)
      || (h.hvad ?? '').toLowerCase().includes(s)
      || h.ord.some((o) => o.includes(s)),
  )
}
