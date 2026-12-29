/// <reference lib="dom" />

export const labels = {
  navigate: 'Åbner side', read: 'Læser siden', click: 'Klikker', type: 'Skriver',
  submit: 'Sender formular', screenshot: 'Tager skærmbillede', tabs: 'Finder faner',
  switch: 'Skifter fane', close: 'Lukker fane',
}

export type Activity = {
  version: string
  kind: keyof typeof labels
  phase: 'busy' | 'done' | 'error'
  point?: { tab: number; x: number; y: number }
}

export function validActivity(value: Partial<Activity>): value is Activity {
  const p = value.point
  return typeof value.version === 'string' && typeof value.kind === 'string' &&
    Object.hasOwn(labels, value.kind) &&
    (value.phase === 'busy' || value.phase === 'done' || value.phase === 'error') &&
    (p === undefined || (p !== null && Number.isSafeInteger(p.tab) && p.tab >= 0 &&
      [p.x, p.y].every(n => Number.isFinite(n) && n >= 0 && n <= 1)))
}

// Shared by the PWA overlay and Desk's isolated input shield. Self-contained
// for Electron. No access to the underlying document, no hit testing.
export function paintPoint(host: HTMLElement, x: number, y: number) {
  host.querySelector('[data-jarvis-pointer]')?.remove()
  const pin = document.createElement('span')
  pin.dataset.jarvisPointer = ''
  pin.setAttribute('aria-hidden', 'true')
  pin.style.cssText = 'pointer-events:none;position:absolute;z-index:3;display:flex;align-items:flex-start;gap:2px;color:#0c2925;filter:drop-shadow(0 1px 3px #0007);font:600 12px system-ui'
  const left = x > .7, up = y > .84
  pin.style.left = x*100+'%'
  pin.style.top = y*100+'%'
  pin.style.transform = 'translate('+(left ? '-100%' : '0')+','+(up ? '-100%' : '0')+')'
  pin.style.flexDirection = left ? 'row-reverse' : 'row'
  const arrow = document.createElement('span')
  arrow.style.cssText = 'width:18px;height:21px;background:#76efd2;clip-path:polygon(0 0,100% 52%,59% 60%,38% 100%)'
  arrow.style.transform = 'scale('+(left ? -1 : 1)+','+(up ? -1 : 1)+')'
  const name = document.createElement('span')
  name.style.cssText = 'padding:3px 8px;background:#76efd2;border-radius:20px'
  name.textContent = 'Jarvis'
  pin.append(arrow, name)
  host.append(pin)
  if (pin.animate && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    pin.animate([{ opacity: 0 }, { opacity: 1, offset: .1 }, { opacity: 1, offset: .75 }, { opacity: 0 }], 1350)
  }
  const timer = window.setTimeout(() => pin.remove(), 1350)
  return () => { window.clearTimeout(timer); pin.remove() }
}
