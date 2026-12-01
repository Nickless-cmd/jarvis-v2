export interface Clock { lastFrame: number | null; rate: number; [k: string]: unknown }
export type Cfg = Record<string, unknown>
export function startClock(): Clock
export function advance(cfg: Cfg, previous: Clock, now: number, target: number, shown: number): { clock: Clock; step: number }
export const KATALOG: Record<string, Cfg>
export const KONTROL: Cfg
export function holdCfg(f: number, opt?: Record<string, number>): Cfg
