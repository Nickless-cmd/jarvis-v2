import { useEffect, useMemo, useRef, useState } from 'react'
import { getSessionMilestones } from './api'
import { bygRailAnkre, KORT_SESSION, type RailAnker } from './railAnkre'

type Cfg = { apiBaseUrl: string; authToken: string | null } | null

/**
 * Saved rails ankre for en session — ét sted for både Chat og Code.
 *
 * Kapitlerne hentes ved sessionsskift og hver gang en tur slutter (`tur`
 * skifter til idle). Serveren cacher dem og regenererer først efter tre nye
 * ture, så et kald pr. tur koster ingen LLM-kald.
 */
export function useRailAnkre(
  cfg: Cfg,
  sessionId: string | null,
  beskeder: { id: string; role: string; content: unknown; created_at?: string }[],
  turErSlut: boolean,
  /** Beskeder brugeren selv har fastgjort — se `railAnkre.bygRailAnkre`. */
  fastgjorte: string[] = [],
  afventListe = false,
): RailAnker[] {
  // Korte samtaler bruger direkte ankre. Vent også på første indlæsning,
  // så et midlertidigt view under skift fra Chat til Code ikke henter igen.
  const lang = useMemo(() => beskeder.filter(m => m.role === 'user').length > KORT_SESSION, [beskeder])
  const base = cfg?.apiBaseUrl
  const token = cfg?.authToken
  const kilde = useMemo(() => base && sessionId && lang
    ? { config: { apiBaseUrl: base, authToken: token ?? null }, sessionId }
    : null, [base, token, sessionId, lang])
  type Kapitler = Awaited<ReturnType<typeof getSessionMilestones>>['milestones']
  const [svar, setSvar] = useState<{ kilde: typeof kilde; kapitler: Kapitler } | null>(null)
  const forrige = useRef<boolean | null>(null)
  const seneste = useRef<symbol | null>(null)

  useEffect(() => {
    // Også ved afmontering må et sent svar ikke længere anvendes.
    return () => { seneste.current = null; forrige.current = null }
  }, [kilde])
  useEffect(() => {
    if (!kilde) return
    const hent = () => {
      const nr = Symbol()
      seneste.current = nr
      getSessionMilestones(kilde.config, kilde.sessionId)
        .then(({ milestones }) => {
          if (nr === seneste.current && Array.isArray(milestones)) setSvar({ kilde, kapitler: milestones })
        })
        .catch(() => { /* Bevar seneste gyldige kapitler for denne samtale. */ })
    }
    // Et direkte link kan vise beskeder, før listen afslører Chat/Code.
    // Giv listen en kort frist, men lad et manglende listeopslag være ufarligt.
    if (forrige.current === null && afventListe) {
      const timer = window.setTimeout(() => { forrige.current = turErSlut; hent() }, 250)
      return () => window.clearTimeout(timer)
    }
    if (forrige.current === null || (!forrige.current && turErSlut)) hent()
    forrige.current = turErSlut
    return undefined
  }, [kilde, turErSlut, afventListe])

  return useMemo(
    () => bygRailAnkre(beskeder, svar?.kilde === kilde ? svar.kapitler : [], fastgjorte),
    [beskeder, svar, kilde, fastgjorte],
  )
}
