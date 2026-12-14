import { Globe2, Lock, X } from 'lucide-react'

/**
 * Deling af en session — FORM endnu, ingen handling (4/12-2026, Bjørn:
 * «placeholder for nu -> share session privat or public»).
 *
 * De to valg er synlige, så formen er aftalt: et link der enten er privat
 * (kræver login) eller offentligt (alle med linket). Men der findes intet
 * endepunkt for deling, så knapperne er disabled med vilje. En knap der ser
 * ud som om den deler, men intet gør, er den slags teater fladen ikke må
 * bære — bedre at vise formen og sige hvad den mangler.
 */
export function ShareDialog({ onLuk }: { onLuk: () => void }) {
  return (
    <div className="share-overlay" role="dialog" aria-modal="true" aria-label="Del session" onClick={onLuk}>
      <div className="share-kort" onClick={(e) => e.stopPropagation()}>
        <div className="share-head">
          <span className="share-titel">Del session</span>
          <button type="button" className="icon-btn" aria-label="Luk" onClick={onLuk}>
            <X size={15} />
          </button>
        </div>
        <p className="share-note">
          Deling er ikke bygget endnu. Formen er låst: et link der enten er
          <strong> privat</strong> (kun dig) eller <strong>offentligt</strong> (alle med linket).
        </p>
        <div className="share-valg">
          <button type="button" className="share-knap" disabled>
            <Lock size={15} />
            <span>
              <strong>Privat</strong>
              <em>Kun dig — kræver login</em>
            </span>
          </button>
          <button type="button" className="share-knap" disabled>
            <Globe2 size={15} />
            <span>
              <strong>Offentlig</strong>
              <em>Alle med linket kan læse</em>
            </span>
          </button>
        </div>
        <div className="share-fod">Kommer senere — ingen af valgene er koblet op endnu.</div>
      </div>
    </div>
  )
}
