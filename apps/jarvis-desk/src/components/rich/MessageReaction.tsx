import './messageReaction.css'
import { useMemo, useRef, useState } from 'react'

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

export function MessageReaction({ reaction, onChange, variant = 'glass' }: {
  reaction?: string
  variant?: 'glass' | 'pastel'
  onChange?: (reaction: string) => Promise<boolean> | boolean | void
}) {
  const trigger = useRef<HTMLButtonElement>(null)
  const pendingRef = useRef(false)
  const [pending, setPending] = useState(false)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [fejl, setFejl] = useState('')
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
  return (
    <div className="msg-reaction-anchor" data-testid="message-reaction">
      {reaction && !onChange && <span data-variant={variant} className="msg-reaction-cloud" aria-label={`Reaktion ${reaction}`} title={`Reaktion ${reaction}`}>{reaction}</span>}
      {onChange && <button type="button" data-variant={variant} ref={trigger} className={reaction ? "msg-reaction-cloud msg-reaction-open" : "msg-reaction-open"} title={reaction ? `Reaktion ${reaction}` : undefined} aria-label={reaction ? 'Skift reaktion' : 'Tilføj reaktion'} aria-expanded={open} onClick={() => setOpen((value) => !value)}>{reaction || '＋'}</button>}
      {open && onChange && <section className="msg-reaction-picker" role="dialog" aria-label="Vælg reaktion" aria-busy={pending} onKeyDown={(event) => {
        if (event.key === 'Escape') { event.stopPropagation(); setOpen(false); trigger.current?.focus() }
      }}>
        <label className="msg-reaction-search">Søg emoji<input autoFocus type="search" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
        <div className="msg-reaction-options">
          {visible.map((category) => <div key={category.name} className="msg-reaction-category">
            <h4>{category.name}</h4>
            <div>{category.items.map(([emoji, label]) => <button key={`${emoji}-${label}`} type="button" disabled={pending} title={label} aria-label={`Reager med ${label} ${emoji}`} onClick={() => void choose(emoji)}>{emoji}</button>)}</div>
          </div>)}
        </div>
        {reaction && <button type="button" disabled={pending} className="msg-reaction-remove" onClick={() => void choose('')}>Fjern reaktion</button>}
        {fejl && <span role="alert">{fejl}</span>}
      </section>}
    </div>
  )
}
