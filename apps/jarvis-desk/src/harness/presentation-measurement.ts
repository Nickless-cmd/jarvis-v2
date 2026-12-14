/** Read-only DOM observation. It never writes to the renderer or the pacer. */
export function measurePresentation(root: HTMLElement) {
  const samples: Array<{ time: number; open: string | null; height: number; glyph: boolean }> = []
  const transitions: Array<{ kind: string; time: number }> = []
  const start = performance.now()
  let raf = 0
  let stopped = false
  const hasGlyph = (element: Element | null): boolean => {
    if (!element) return false
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT)
    while (walker.nextNode()) {
      const node = walker.currentNode
      if (!node.textContent?.trim()) continue
      let parent = node.parentElement
      let visible = true
      while (parent && root.contains(parent)) {
        const style = getComputedStyle(parent)
        if (style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) <= .01) visible = false
        parent = parent.parentElement
      }
      const range = document.createRange()
      range.selectNodeContents(node)
      if (visible && [...range.getClientRects()].some(rect => rect.height > 0 && rect.width > 0)) return true
    }
    return false
  }
  const tick = () => {
    const fold = root.querySelector('.chat-flow-gruppe-ydre, .rv-gruppe-ydre')
    const answer = root.querySelector('.chat-flow-answer-text, .rv-svar-tekst')
    samples.push({ time: performance.now() - start, open: fold?.getAttribute('data-aaben') ?? null,
      height: fold?.getBoundingClientRect().height ?? 0, glyph: hasGlyph(answer) })
    if (!stopped) raf = requestAnimationFrame(tick)
  }
  const transition = (event: Event) => {
    if ((event.target as Element)?.matches('.chat-flow-gruppe-ydre, .rv-gruppe-ydre'))
      transitions.push({ kind: event.type, time: performance.now() - start })
  }
  for (const kind of ['transitionstart', 'transitionend', 'transitioncancel']) root.addEventListener(kind, transition, true)
  raf = requestAnimationFrame(tick)
  return {
    report: () => {
      const firstClosed = samples.find(s => s.open === 'false')
      const firstGlyph = samples.find(s => s.glyph)
      const end = firstClosed && samples.find(s => s.time > firstClosed.time && s.height <= 1)
      return { samples, transitions, reducedMotion: matchMedia('(prefers-reduced-motion: reduce)').matches,
        headClosed: firstClosed?.time, firstGlyph: firstGlyph?.time, foldEnd: end?.time,
        stateBeforeGlyph: !!firstClosed && !!firstGlyph && firstClosed.time < firstGlyph.time,
        glyphBeforeFoldEnd: !!firstGlyph && !!end && firstGlyph.time < end.time }
    },
    stop: () => {
      stopped = true; cancelAnimationFrame(raf)
      for (const kind of ['transitionstart', 'transitionend', 'transitioncancel']) root.removeEventListener(kind, transition, true)
    },
  }
}
