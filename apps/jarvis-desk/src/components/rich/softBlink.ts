import { galleryPending } from '../../lib/galleryPending'
import { useLayoutEffect, useRef } from 'react'

// Animate committed DOM only. The text pacer samples the named arrival
// on its own turn without changing the stream or render acknowledgements.
const seen = new Map<string, Set<string>>()
const surface = [
  '[data-blink-ready]', '.mermaid-block:not(.mermaid-pending)', '.flade-utilgaengelig',
  '.attachment-image', '.generated-gallery', '.video-block', '.fil-raekke',
  '.rv-widget', '.rv-widget-fejl', '.rv-widget-projektion',
].join(',')
const parts = [
  '.native-rich-title', '.native-stats > div', '.native-keyvalue > div',
  '.native-statdelta-post', '.native-timeline > li', '.native-gauge-post',
  '.native-progress-bjaelke > span', 'thead', 'tbody > tr', '.native-callout > p',
  '.native-progress-hoved', '.native-list li', '.native-leverance-post', '.native-badge li',
].join(',')

function targets(root: HTMLElement): HTMLElement[] {
  if (!root.hasAttribute('data-blink-ready')) return [root]
  const nodes = Array.from(root.querySelectorAll<HTMLElement>(parts))
  // Nested cards must never inherit an opacity curve from an animated parent.
  const items = nodes.filter(node => !node.parentElement?.closest(parts))
  if (items.length > 32) return [root]
  // Use one wrapper for opaque renderers. For a box with mixed children,
  // include the individual opaque children without animating the box again.
  for (const child of root.querySelectorAll<HTMLElement>('.native-rich')) {
    if (child.querySelector('.native-rich') || child.closest(parts)) continue
    const inside = items.filter(item => child.contains(item))
    if (inside.every(item => item.matches('.native-rich-title'))) {
      for (const item of inside) items.splice(items.indexOf(item), 1)
      items.push(child)
    }
    if (items.length > 32) return [root]
  }
  return items.length ? items.sort((a,b) => a.compareDocumentPosition(b) & 4 ? -1 : 1) : [root]
}

export function playSurface(root: HTMLElement): Animation[] {
  const running: Animation[] = []
  let delay = 0
  try {
    for (const el of targets(root)) {
      const row = el.matches('tbody > tr, .native-keyvalue > div')
      const card = el.matches('.native-stats > div, .native-statdelta-post, .native-gauge-post')
      const bar = el.matches('.native-progress-bjaelke > span')
      const duration = row ? 330 : card ? 285 : 310
      const frames: Keyframe[] = [
        { opacity: 0, filter: 'blur(2.6px)', offset: 0 },
        { opacity: .66, filter: 'blur(.7px)', offset: .42 },
        { opacity: 1, filter: 'blur(0px)', offset: 1 },
      ]
      if (bar) {
        frames[0]!.transform = 'scaleX(0)'
        frames[2]!.transform = 'scaleX(1)'
        for (const frame of frames) frame.transformOrigin = 'left center'
      }
      running.push(el.animate(frames, {
        id: 'jarvis-soft-blink', duration, delay: Math.min(delay, 650), easing: 'cubic-bezier(.22,.55,.3,1)', fill: 'backwards',
      }))
      delay += row ? 155 : card ? 88 : bar ? 35 : 170
    }
  } catch {
    // Older webviews may lack WAAPI. The DOM is visible without animation.
    for (const animation of running) animation.cancel()
    return []
  }
  return running
}

export function useSoftBlink(turn: string | undefined, live: boolean) {
  const ref = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const host = ref.current
    if (!host || !live || !turn || !window.MutationObserver || !Element.prototype.animate) return
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    const played = seen.get(turn) ?? new Set<string>()
    seen.set(turn, played)
    if (seen.size > 256) seen.delete(seen.keys().next().value!)
    let running: Animation[] = []
    const finish = () => {
      for (const a of running) a.cancel()
      running = []
    }
    function scan(initial = false) {
      let started = false
      const positions = new Map<string, number>()
      host!.querySelectorAll<HTMLElement>(surface).forEach(el => {
        if (el.parentElement?.closest(surface) || el.closest('.flade-ankomst--pip, .flade-ankomst--fuldskaerm')) return
        const base = el.dataset.blinkSource || el.dataset.blinkReady || el.classList[0] || el.tagName
        const index = positions.get(base) ?? 0
        positions.set(base, index + 1)
        const id = base + ':' + index
        if (played.has(id)) return
        if (!initial && el.matches('.generated-gallery') && galleryPending(el)) return
        played.add(id)
        // Anything already present when attaching belongs to replay/history.
        if (initial || document.hidden || reduced?.matches || el.closest('[hidden], [data-aaben="false"]')) return
        if (!started) finish()
        started = true
        running.push(...playSurface(el))
      })
    }
    scan(true)
    const observer = new MutationObserver(records => {
      for (const r of records) {
        if (r.type === 'attributes' || (r.target instanceof Element && r.target.matches('.mermaid-block:not(.mermaid-pending)')) || Array.from(r.addedNodes).some(n =>
          n instanceof Element && (n.matches(surface) || n.querySelector(surface) || n.closest('.generated-gallery')))) {
          scan()
          return
        }
      }
    })
    const imageReady = (event: Event) => {
      if (event.target instanceof HTMLImageElement && event.target.matches('.generated-main')) scan()
    }
    host.addEventListener('load', imageReady, true)
    host.addEventListener('error', imageReady, true)
    observer.observe(host, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-blink-ready'] })
    document.addEventListener('visibilitychange', finish)
    reduced?.addEventListener?.('change', finish)
    host.addEventListener('pointerdown', finish, true)
    host.addEventListener('focusin', finish)
    return () => {
      observer.disconnect()
      host.removeEventListener('load', imageReady, true)
      host.removeEventListener('error', imageReady, true)
      document.removeEventListener('visibilitychange', finish)
      reduced?.removeEventListener?.('change', finish)
      host.removeEventListener('pointerdown', finish, true)
      host.removeEventListener('focusin', finish)
      finish()
    }
  }, [live, turn])
  return ref
}
