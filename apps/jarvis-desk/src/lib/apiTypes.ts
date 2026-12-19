import type { ContentBlock } from './sseProtocol'

export interface ChatSession {
  id: string
  title: string
  updated_at: string
  message_count?: number
  /** Samtalens vedvarende art fra basen: 'chat' | 'code'. Serveren har sendt
   *  den hele tiden; klienten læste den bare ikke, og grupperede i stedet paa
   *  `workspace_kind` — se `sessionGroups.erKodeSamtale`. */
  kind?: string | null
  workspace_kind?: string | null
  /** Projektet — stien til arbejdstraeet. Gemt i basen siden begyndelsen, men
   *  sendt med foerst 16/9-2026, saa sidepanelet kan gruppere efter projekt. */
  workspace_root?: string | null
  /** Fastgjort (1/0) — staar OeVERST i listen. Serveren sorterer selv paa
   *  `pinned DESC`, saa klienten skal ikke sortere: den skal bare vise listen
   *  som den kommer. (Kolonnen har ligget i basen hele tiden; den blev foerst
   *  sendt med 29/9-2026 — samme moenster som `kind` og `workspace_root`.) */
  pinned?: number | null
  /** Arkiveret (1/0) — falder UD af listen. Listningen udelader arkiverede som
   *  standard, saa en arkiveret samtale forsvinder af sig selv uden at klienten
   *  filtrerer. Fastgjort og arkiveret udelukker hinanden: arkivering frigoer
   *  fastgoerelsen (se `set_session_flags` paa serveren). */
  archived?: number | null
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant' | 'tool' | 'system' | 'approval_request' | 'compact_marker'
  content: ContentBlock[]       // ændret fra string — understøtter tool_use/image
  created_at: string
  parent_id?: string | null     // branch-søm
  /** Hvem der skrev rækken. TOM betyder «skrevet af systemet» — rutinens
   *  opgave-linje har tomt felt, mens en besked Bjørn selv skrev i samme
   *  session har hans id. Rutinefladen skjuler netop systemets linje og
   *  beholder hans egen (15/11-2026). */
  user_id?: string
  /** Run'et der skrev beskeden. Serveren sender det KUN når den ved det, så
   *  `undefined` betyder «uvist» — aldrig «et andet run». Bruges til at droppe
   *  bro-kopien præcist i stedet for at sammenligne prosa serveren selv har
   *  omskrevet; se `mergeServer` og `core/services/besked_run_kobling.py`. */
  run_id?: string
  /** Blokkene praecis som SERVEREN gemte dem (31/10-2026).
   *
   *  `content` er allerede normaliseret til render-blokke, og den
   *  normalisering KAN ikke baere felter som `approval_id` og `status` —
   *  den er bygget til tekst, billeder og vaerktoejskald. En
   *  `approval_request`-raekke har derfor brug for den raa form ved siden af.
   *
   *  MAALT 31/10: uden dette felt faldt `m.content_json` til `undefined` i
   *  BEGGE views. Historik-grenen tegnede et TOMT kort, og fallbacken blev
   *  aldrig undertrykt — saa godkendelsen forsvandt fra PWA'en mens APK'en
   *  (gamle bundle) stadig viste den. */
  content_json?: unknown
}

export interface CompactionStats {
  marker_id: string
  tokens_before: number
  tokens_after: number
  freed_tokens: number
}

export interface WhoAmI {
  user_id: string
  /** Stabilt database-id. `user_id` kan stadig være et eksternt Discord-id. */
  canonical_user_id?: string
  display_name: string
  /** Rollerne fra `users.json` (samme opslag som `/api/whoami` bruger).
   *  `partner` er husstanden — Bjørn er `owner`, Michelle er `partner`,
   *  Mikkel/Lotte/Rune er `member`. Rangen er guest < member < partner <
   *  owner (`core/runtime/token_renewal.py`), og den har været en rigtig
   *  rolle i runtime hele tiden; typen her manglede den bare, så klienten
   *  viste «member» for et token der sagde «partner». (Bjørn 29/9-2026.) */
  role: 'owner' | 'partner' | 'member' | 'guest'
}

export interface ApiConfig {
  apiBaseUrl: string
  authToken: string | null
}

