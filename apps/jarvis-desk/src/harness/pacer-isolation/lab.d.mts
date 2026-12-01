export type Plan = [number, number][]
export interface LabScenarie { navn: string; plan: Plan; svarSidst: boolean }
export interface Segment { art: 'syntese' | 'svar'; fra: number; til: number }
export const LAB_SCENARIER: LabScenarie[]
export function byggTekst(scenarie: LabScenarie, seed?: number): { tekst: string; segmenter: Segment[]; total: number }
