import './messageReaction.css'
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { createPortal } from 'react-dom'
import { Plus, X } from 'lucide-react'

const CATEGORIES: Array<{ name: string; items: Array<[string, string]> }> = [
  { name: 'Følelser', items: [
    ['😀','glad'],['😃','smil'],['😄','grin'],['😁','stort smil'],['😆','griner'],['😅','lettet grin'],['😂','græder af grin'],['🤣','ruller af grin'],['😊','venlig'],['🙂','rolig'],['🙃','ironisk'],['😉','blink'],['😍','begejstret'],['🥰','kærlig'],['😋','nam'],['😜','fjollet'],['🤪','skør'],['🤗','omsorg'],['🤭','fniser'],['🤫','hys'],['🤔','tænksom'],['🧐','nysgerrig'],['😐','neutral'],['😶','mundlam'],['😏','skævt smil'],['🙄','suk'],['😬','akavet'],['😔','ked af det'],['😴','søvnig'],['🥵','overophedet'],['🥶','fryser'],['🤯','overrasket'],['🥳','fest'],['😎','cool'],['😕','forvirret'],['🥺','rørt'],['😢','trist'],['😭','græder'],['😱','chokeret'],['😤','frustreret'],['😡','vred'],['🤬','meget vred'],
  ]},
  { name: 'Hjerter', items: [
    ['🫶','omsorg'],['💖','glimtende hjerte'],['💗','voksende hjerte'],['💓','bankende hjerte'],['💕','to hjerter'],['💞','snurrende hjerter'],['💟','hjertepynt'],['❣️','hjerte udråb'],['💔','knust hjerte'],['❤️','rødt hjerte'],['🧡','orange hjerte'],['💛','gult hjerte'],['💚','grønt hjerte'],['💙','blåt hjerte'],['💜','lilla hjerte'],['🤍','hvidt hjerte'],
  ]},
  { name: 'Gestus', items: [
    ['👋','hej'],['👌','okay'],['🤌','præcist'],['🤏','lidt'],['✌️','sejr'],['🤞','krydser fingre'],['🫰','fingerhjerte'],['🤟','kærlighed'],['🤘','rock'],['👉','derhen'],['👆','op'],['👇','ned'],['🫵','dig'],['👍','enig'],['👎','uenig'],['👊','knuckles'],['👏','klap'],['🙌','hurra'],['🤝','aftale'],['🙏','tak'],
  ]},
  { name: 'Fejring', items: [
    ['🎉','fejring'],['🎊','konfetti'],['🎈','ballon'],['🎁','gave'],['🏆','trofæ'],['🥇','guldmedalje'],['🥈','sølvmedalje'],['🥉','bronzemedalje'],['💯','hundrede'],['💢','irritation'],['💥','bang'],['💫','svimmel'],['🌟','stjerne'],['⭐','stjerne'],['✨','glimmer'],['🚀','raket'],
  ]},
  { name: 'Teknik', items: [
    ['👨‍💻','udvikler'],['🧠','hjerne'],['🧪','eksperiment'],['🧬','dna'],['🔬','mikroskop'],['🔭','teleskop'],['🛠️','værktøj'],['⚙️','gear'],['🧰','værktøjskasse'],['💻','computer'],['🖥️','skærm'],['⌨️','tastatur'],['🖱️','mus'],['📱','telefon'],['📡','antenne'],['🔋','batteri'],['💡','idé'],['📈','vækst'],['📉','fald'],['🧮','regning'],
  ]},
  { name: 'Natur og andet', items: [
    ['🌈','regnbue'],['☀️','sol'],['🔥','ild'],['💧','dråbe'],['🌊','bølge'],['🌱','spire'],['🍀','firkløver'],['🌸','blomst'],['🌻','solsikke'],['🌹','rose'],['🌍','jordklode'],['🌙','måne'],['💎','diamant'],['☕','kaffe'],['🍕','pizza'],['🥑','avocado'],
  ]},
]

function isTouchLayout() {
  return window.matchMedia?.('(pointer: coarse), (max-width: 600px)').matches ?? false
}

export function MessageReaction({ reaction, onChange, variant = 'glass', placement = 'badge' }: {
  reaction?: string
  placement?: 'badge' | 'action'
  variant?: 'glass' | 'pastel'
  onChange?: (reaction: string) => Promise<boolean> | boolean | void
}) {
  const trigger = useRef<HTMLButtonElement>(null)
  const [pickerStyle, setPickerStyle] = useState<CSSProperties>({})
  const picker = useRef<HTMLElement>(null)
  const pendingRef = useRef(false)
  const [pending, setPending] = useState(false)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [fejl, setFejl] = useState('')
  const close = () => { setOpen(false); trigger.current?.focus() }
  useEffect(() => {
    if (!open) return
    const outside = (event: globalThis.PointerEvent) => {
      if (!picker.current?.contains(event.target as Node) && !trigger.current?.contains(event.target as Node)) setOpen(false)
    }
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') { event.stopPropagation(); close() } }
    document.addEventListener('pointerdown', outside, true)
    document.addEventListener('keydown', escape)
    return () => { document.removeEventListener('pointerdown', outside, true); document.removeEventListener('keydown', escape) }
  }, [open])
  useLayoutEffect(() => {
    if (!open) return
    const place = (event?: Event) => {
      if (event?.target instanceof Node && picker.current?.contains(event.target)) return
      const rect = trigger.current?.getBoundingClientRect()
      if (!rect) return
      const viewport = window.visualViewport
      const left = viewport?.offsetLeft || 0, top = viewport?.offsetTop || 0
      const vw = viewport?.width || window.innerWidth, vh = viewport?.height || window.innerHeight
      const width = Math.min(320, vw - 16), maxHeight = Math.min(340, vh - 16)
      // The software keyboard can cover the trigger while the user is searching.
      // Keep the touch picker in the visible viewport, independent of the row.
      if (isTouchLayout()) {
        setPickerStyle({ width, height: maxHeight, maxHeight,
          left: left + (vw - width) / 2, top: top + (vh - maxHeight) / 2 })
        return
      }
      if (rect.width > 0 && (rect.bottom <= top || rect.top >= top + vh || rect.right <= left || rect.left >= left + vw)) { setOpen(false); return }
      const height = Math.min(picker.current?.offsetHeight || maxHeight, maxHeight)
      setPickerStyle({ width, maxHeight,
        left: Math.max(left + 8, Math.min(rect.left, left + vw - width - 8)),
        top: Math.max(top + 8, Math.min(rect.top >= top + height + 8 ? rect.top - height - 6 : rect.bottom + 6, top + vh - height - 8)) })
    }
    place(); window.addEventListener('resize', place); window.addEventListener('scroll', place, true)
    window.visualViewport?.addEventListener('resize', place); window.visualViewport?.addEventListener('scroll', place)
    return () => { window.removeEventListener('resize', place); window.removeEventListener('scroll', place, true)
      window.visualViewport?.removeEventListener('resize', place); window.visualViewport?.removeEventListener('scroll', place) }
  }, [open, query])
  const visible = useMemo(() => CATEGORIES.map((category) => ({
    ...category,
    items: category.items.filter(([emoji, label]) => !query || `${emoji} ${label} ${category.name}`.toLowerCase().includes(query.toLowerCase())),
  })).filter((category) => category.items.length), [query])
  const choose = async (emoji: string) => {
    if (!onChange || pendingRef.current) return
    pendingRef.current = true
    setPending(true)
    setFejl('')
    const next = emoji === reaction ? '' : emoji
    try {
      if (await onChange(next) === false) { setFejl('Kunne ikke gemme reaktionen'); return }
      setOpen(false)
      trigger.current?.focus()
    } catch {
      setFejl('Kunne ikke gemme reaktionen')
    } finally {
      pendingRef.current = false
      setPending(false)
    }
  }
  if (!reaction && !onChange) return null
  return (
    <div className={placement === 'action' ? 'msg-reaction-action' : 'msg-reaction-anchor'} data-testid={placement === 'action' ? 'message-reaction-action' : 'message-reaction-badge'}>
      {reaction && !onChange && <span data-variant={variant} className="msg-reaction-cloud" aria-label={`Reaktion ${reaction}`} title={`Reaktion ${reaction}`}>{reaction}</span>}
      {onChange && <button type="button" data-variant={variant} ref={trigger} className={placement === 'action' ? "msg-action-btn" : reaction ? "msg-reaction-cloud msg-reaction-open" : "msg-reaction-open"} title={reaction ? `Reaktion ${reaction}` : undefined} aria-label={reaction ? 'Skift reaktion' : 'Tilføj reaktion'} aria-expanded={open} onClick={() => setOpen((value) => !value)}>{placement === 'action' ? <Plus size={13} /> : reaction || '＋'}</button>}
      {open && onChange && createPortal(<section ref={picker} style={pickerStyle} className="msg-reaction-picker" role="dialog" aria-label="Vælg reaktion" aria-busy={pending} onKeyDown={(event) => {
        if (event.key === 'Escape') { event.stopPropagation(); setOpen(false); trigger.current?.focus() }
      }}>
        <button type="button" className="msg-action-btn msg-reaction-close" aria-label="Luk reaktionsvælger" onClick={close}><X size={13} aria-hidden="true" /></button>
        <label className="msg-reaction-search">Søg emoji<input autoFocus={!isTouchLayout()} type="search" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
        <div className="msg-reaction-options">
          {visible.map((category) => <div key={category.name} className="msg-reaction-category">
            <h4>{category.name}</h4>
            <div>{category.items.map(([emoji, label]) => <button key={`${emoji}-${label}`} type="button" disabled={pending} title={label} aria-label={`Reager med ${label} ${emoji}`} onClick={() => void choose(emoji)}>{emoji}</button>)}</div>
          </div>)}
        </div>
        {reaction && <button type="button" disabled={pending} className="msg-reaction-remove" onClick={() => void choose('')}>Fjern reaktion</button>}
        {fejl && <span role="alert">{fejl}</span>}
      </section>, document.body)}
    </div>
  )
}
