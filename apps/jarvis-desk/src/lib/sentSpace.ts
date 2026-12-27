// Udnyt den eksisterende sidste flex-række. En ekstra søskende ville også
// tilføje et ekstra gap. Kun scroll-koordinatoren må flytte læseren.
export function sentSpace(el: HTMLElement, row: HTMLElement, end: HTMLElement) {
  const gap = 16 // under masken i chat-viewport.css
  let current = row
  let occupied = -1
  let closed = false

  const measure = () => {
    if (closed || current.parentElement !== el || end.parentElement !== el) return
    const box = current.getBoundingClientRect()
    const style = getComputedStyle(el)
    const room = el.clientHeight - gap - (parseFloat(style.paddingBottom) || 0)
    // Procenten følger viewporten i SELVE layoutet. Ved lukning af et
    // spørgsmål ville en fast px-højde først blive rettet af observeren,
    // efter browseren allerede havde klemt scrollTop til den gamle bund.
    const used = end.getBoundingClientRect().top - box.top + gap - (parseFloat(style.paddingTop) || 0)
    if (used !== occupied) {
      occupied = used
      end.style.setProperty('--sent-used', used + 'px')
    }
    const anchor = end.offsetHeight > 1 ? 'none' : ''
    if (end.style.overflowAnchor !== anchor) end.style.overflowAnchor = anchor
    // Ved en besked højere end læsefeltet skal første linje stadig kunne
    // læses. Resten er almindelig historik, indtil læseren selv når bunden.
    if (box.height > room) {
      return Math.max(0, el.scrollTop + box.top - el.getBoundingClientRect().top - el.clientTop - gap)
    }
    return undefined
  }

  const sizes = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure)
  const observe = () => {
    sizes?.disconnect()
    sizes?.observe(el)
    for (let node: Element | null = current; node && node !== end; node = node.nextElementSibling) {
      sizes?.observe(node)
    }
  }
  const changes = new MutationObserver(() => {
    // Serverens id kan afløse det optimistiske. Bind pladsen til samme
    // brugerposition, aldrig til en senere besked fra en anden klient.
    if (current.parentElement !== el) {
      const replacement = el.querySelectorAll<HTMLElement>(':scope > [data-user-row]')
      const last = replacement[count - 1]
      if (!last || replacement.length !== count) { dispose(); return }
      current = last
    }
    observe()
    measure()
  })
  const count = el.querySelectorAll(':scope > [data-user-row]').length
  function dispose() {
    closed = true
    sizes?.disconnect()
    changes.disconnect()
    end.style.removeProperty('--sent-used')
    end.style.overflowAnchor = ''
  }
  changes.observe(el, { childList: true })
  observe()
  return { measure, dispose }
}
