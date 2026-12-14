import { useEffect, useRef, type ReactNode } from 'react'
import { ArrowRight, ChevronRight } from 'lucide-react'

/** Fælles side-grammar for Arbejde 2.0: side-header, valgfri handling, fane-række,
 *  stat-række, sektionskort og foldesektion. Kun markup — ingen datahentning.
 *  `data-section`/`focusSection` følger samme kontrakt som CategoryPage. */
export function ArbejdePage<T extends string = string>({
  title, subtitle, status, action, tabs, activeTab, onTab, focusSection, children,
}: {
  title: string
  subtitle: string
  status?: ReactNode
  action?: ReactNode
  tabs?: ReadonlyArray<{ id: T; label: string }>
  activeTab?: T
  onTab?: (id: T) => void
  focusSection?: string
  children: ReactNode
}) {
  const root = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!focusSection) return
    const el = [...(root.current?.querySelectorAll<HTMLElement>('[data-section]') ?? [])]
      .find((e) => e.dataset.section === focusSection)
    el?.scrollIntoView?.({ block: 'start' })
  }, [focusSection])
  return (
    <div ref={root} className="arbejde-side">
      <header className="arbejde-hoved">
        <div className="arbejde-hoved-tekst">
          <div className="arbejde-titellinje">
            <h1>{title}</h1>
            {status}
          </div>
          <p>{subtitle}</p>
        </div>
        {action && <div className="arbejde-handling">{action}</div>}
      </header>
      {tabs && (
        <div className="arbejde-faner" role="tablist">
          {tabs.map((t) => (
            <button key={t.id} type="button" role="tab" aria-selected={activeTab === t.id}
              className="arbejde-fane" onClick={() => onTab?.(t.id)}>
              {t.label}
            </button>
          ))}
        </div>
      )}
      {children}
    </div>
  )
}

export type Tone = 'accent' | 'warn' | 'error' | 'neutral'

export function StatRaekke({ children }: { children: ReactNode }) {
  return <div className="arbejde-stats">{children}</div>
}

export function StatKort({ icon, tone = 'neutral', value, label, note }: {
  icon: ReactNode; tone?: Tone; value: string; label: string; note?: string
}) {
  return (
    <div className="arbejde-stat" role="group" aria-label={label}>
      <span className={`arbejde-ikon arbejde-ikon--${tone}`} aria-hidden="true">{icon}</span>
      <span className="arbejde-stat-tekst">
        <strong>{value}</strong>
        <span>{label}</span>
        {note && <em>{note}</em>}
      </span>
    </div>
  )
}

export function Sektion({ id, title, count, onSeAlle, children }: {
  id?: string; title: string; count?: string; onSeAlle?: () => void; children: ReactNode
}) {
  return (
    <section className="arbejde-sektion" data-section={id}>
      <div className="arbejde-sektion-hoved">
        <h2>{title}{count !== undefined && <span> ({count})</span>}</h2>
        {onSeAlle && (
          <button type="button" className="arbejde-se-alle" onClick={onSeAlle}
            aria-label={`Se alle: ${title}`}>
            Se alle <ArrowRight size={13} />
          </button>
        )}
      </div>
      <div className="arbejde-kort">{children}</div>
    </section>
  )
}

/** Sammenfoldet sektion som én række; indholdet vises først når den åbnes. */
export function FoldeSektion({ id, icon, title, count, resume, children }: {
  id?: string; icon: ReactNode; title: string; count: string; resume: string; children: ReactNode
}) {
  return (
    <details className="arbejde-kort arbejde-fold" data-section={id}>
      <summary>
        {icon}
        <h2>{title} <span>({count})</span></h2>
        <span className="arbejde-fold-resume">{resume}</span>
        <ChevronRight size={16} className="arbejde-fold-pil" />
      </summary>
      <div className="arbejde-fold-indhold">{children}</div>
    </details>
  )
}
