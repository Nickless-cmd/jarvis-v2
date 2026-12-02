import { describe, expect, it, vi } from 'vitest'
import { WIDGET_PALET_NOEGLER, laesWidgetPalet, sendWidgetPalet } from './widgetPalet'

function saetTema(accent: string, accentText: string) {
  const r = document.documentElement
  r.style.setProperty('--accent', accent)
  r.style.setProperty('--accent-text', accentText)
  r.style.setProperty('--on-accent', '#111111')
  r.style.setProperty('--fg', '#f0efec')
  r.style.setProperty('--fg-2', '#c3c2b7')
  r.style.setProperty('--bg', '#111111')
  r.style.setProperty('--bg-2', '#1a1a19')
  r.style.setProperty('--line', '#292929')
}

describe('widget-palet til iframen', () => {
  it('postMessage får den VALGTE accent som argument, og targetOrigin "*"', () => {
    saetTema('#a07feb', '#584681')
    const postMessage = vi.fn()
    sendWidgetPalet({ postMessage } as unknown as Window)
    expect(postMessage).toHaveBeenCalledTimes(1)
    const [besked, origin] = postMessage.mock.calls[0]!
    expect(origin).toBe('*')
    expect(besked.type).toBe('jarvis-palet')
    expect(besked.vaerdier['--accent']).toBe('#a07feb')
    expect(besked.vaerdier['--accent-text']).toBe('#584681')
    expect(Object.keys(besked.vaerdier).sort()).toEqual([...WIDGET_PALET_NOEGLER].sort())
  })

  it('skifter accenten, skifter argumentet', () => {
    saetTema('#6ee7a8', '#6ee7a8')
    expect(laesWidgetPalet().vaerdier['--accent']).toBe('#6ee7a8')
    saetTema('#e8a33d', '#805a22')
    expect(laesWidgetPalet().vaerdier['--accent']).toBe('#e8a33d')
  })

  it('sender kun farvestrenge', () => {
    saetTema('#a07feb', '#584681')
    for (const v of Object.values(laesWidgetPalet().vaerdier)) {
      expect(v).toMatch(/^(#[0-9a-fA-F]{3,8}|(rgb|rgba|hsl|hsla)\()/)
    }
  })
})
