import { useEffect, useRef, type ReactNode } from 'react'
import { ArrowRight } from 'lucide-react'

/** Fælles side-grammar for ALLE Arbejde-destinationer.
 *
 *  5/12-2026: de øvrige zoner brugte en ældre `category-page`-ramme med egen
 *  typografi og luft, mens Mission Control brugte `arbejde-side`. Bjørn: «hvert
 *  punkt i siden menuen i arbejdsfladen trænger til den samme sammenhæng og
 *  struktur og design». Derfor arver denne komponent `arbejde-*`-klasserne, så
 *  alle sider deler header, sektionskort og rytme.
 *
 *  `category-page`-klassenavnene bevares som krog: eksisterende CSS-regler
 *  (fx `.category-page .account-fields`) og tests refererer dem. */
export function CategoryPage({
  title, description, status, action, children, wide = false, focusSection, className = '',
}: {
  title: string
  description: string
  status?: ReactNode
  action?: ReactNode
  children: ReactNode
  wide?: boolean
  focusSection?: string
  className?: string
}) {
  const root = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!focusSection) return
    const section = [...(root.current?.querySelectorAll<HTMLElement>('[data-section]') ?? [])]
      .find((element) => element.dataset.section === focusSection)
    section?.scrollIntoView?.({ block: 'start' })
  }, [focusSection])
  return (
    <div
      ref={root}
      className={`arbejde-side category-page${wide ? ' category-page--wide' : ''} ${className}`}
    >
      <header className="arbejde-hoved category-page-head">
        <div className="arbejde-hoved-tekst">
          <div className="arbejde-titellinje">
            <h1>{title}</h1>
            {status}
          </div>
          <p>{description}</p>
        </div>
        {action && <div className="arbejde-handling">{action}</div>}
      </header>
      <div className="category-page-content">{children}</div>
    </div>
  )
}

/** Sektionskort i samme rytme som `Sektion` i Arbejde-grammatikken. */
export function CategorySection({ id, title, description, count, onSeAlle, children }: {
  id?: string
  title: string
  description?: string
  count?: string
  onSeAlle?: () => void
  children: ReactNode
}) {
  return (
    <section className="arbejde-sektion category-section" data-section={id}>
      <div className="arbejde-sektion-hoved category-section-head">
        <div>
          <h2>
            {title}
            {count !== undefined && <span> ({count})</span>}
          </h2>
          {description && <p>{description}</p>}
        </div>
        {onSeAlle && (
          <button
            type="button"
            className="arbejde-se-alle"
            onClick={onSeAlle}
            aria-label={`Se alle: ${title}`}
          >
            Se alle <ArrowRight size={13} />
          </button>
        )}
      </div>
      <div className="arbejde-kort category-section-body">{children}</div>
    </section>
  )
}
