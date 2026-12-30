import { apiFetch, type ApiConfig } from './api'

export async function getTurnTimeline(config: ApiConfig) {
  const view = await apiFetch<{ status: string; ttft?: Timeline }>(config, '/central/continuity-v1', { cache: 'no-store' })
  return ['ok', 'empty', 'not_started'].includes(view.status) ? view.ttft : undefined
}

type Time = number | null
export interface Attempt {
  attempt: number
  round?: number
  block?: number
  seq?: number
  s1?: Time
  build_start?: Time
  s2?: Time
  s3?: Time
  s4h?: Time
  s4t?: Time
  s4f?: Time
  s4x?: Time
  s5?: Time
  s5_end?: Time
  history_count?: number
  tool_count?: number
  body_bytes?: number
  post_tool_ms?: Time
}
export interface TurnReport {
  trace_id: string
  client?: { type: string; mode: string; build: string }
  matched?: { attempt: number; block: number; seq: number } | null
  marks_ms?: { c1: Time; c2: Time; processed: Time; commit: Time; c3: Time }
  flags?: { hidden: boolean; reconnect: boolean; replay: boolean; out_of_view: boolean; late: boolean }
  attempts?: Attempt[]
}
export interface Timeline {
  version: number
  enabled: boolean
  reports?: TurnReport[]
  lost?: number
}
