import { createEvent, fireEvent, render, screen, within, waitFor, act } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MessageRow } from './MessageRow'
import { FladeKontrolContext, NativeRichBlock } from './NativeRichBlock'

afterEach(() => vi.useRealTimers())

describe('message controls addendum', () => {
  it.each(['chat','code'] as const)('puts a plus in existing %s actions and only the badge contains the chosen emoji', async presentation => {
    const change=vi.fn(async()=>true)
    const {container}=render(<MessageRow role="assistant" presentation={presentation} blocks={[{type:'text',text:'Answer'}]} density="compact" streaming={false} beskedId="m1" reaction="💻" onReaction={change}/>)
    const trigger=screen.getByRole('button',{name:'Skift reaktion'})
    expect(trigger.closest('.msg-actions')).not.toBeNull()
    expect(trigger.querySelector('svg')).toHaveAttribute('width','13')
    expect(trigger).not.toHaveTextContent('💻')
    expect(screen.getAllByText('💻')).toHaveLength(1)
    fireEvent.click(trigger)
    fireEvent.click(screen.getByRole('button',{name:'Fjern reaktion'}))
    await waitFor(()=>expect(change).toHaveBeenCalledWith('m1',''))
    expect(container.querySelector('.msg-reaction-cloud')).not.toBeNull()
  })
  it('keeps own-user reactions read-only even when a caller supplies a callback', () => {
    render(<MessageRow role="user" blocks={[{type:'text',text:'Question'}]} density="compact" streaming={false} beskedId="u1" reaction="💻" onReaction={vi.fn()}/>)
    expect(screen.getByLabelText('Reaktion 💻')).toBeInTheDocument()
    expect(screen.queryByRole('button',{name:'Skift reaktion'})).toBeNull()
    expect(screen.queryByRole('button',{name:'Tilføj reaktion'})).toBeNull()
  })
  it('does not render a surface ID disclosure or the old surface menu', () => {
    render(<MessageRow role="assistant" blocks={[{type:'text',text:'```jarvis-ui\n{"type":"stats","items":[{"label":"Total","value":"42"}]}\n```'}]} density="compact" streaming={false} sessionId="s" runId="r"/>)
    expect(screen.queryByRole('button',{name:'Vis flade-ID’er'})).toBeNull()
    expect(screen.queryByRole('button',{name:'Flere handlinger'})).toBeNull()
    expect(screen.queryByText('Eksportér HTML')).toBeNull()
  })
  it('reveals only the touched surface transiently without stopping its control and keeps it mounted through display modes', () => {
    vi.useFakeTimers()
    const code=JSON.stringify({type:'control',title:'Local control',fields:[{kind:'slider',bind:'n',label:'Amount',min:0,max:10,value:3}]})
    const {container}=render(<FladeKontrolContext.Provider value><NativeRichBlock code={code}/><NativeRichBlock code={code}/></FladeKontrolContext.Provider>)
    const surfaces=container.querySelectorAll('.flade-ankomst')
    const input=within(surfaces[0] as HTMLElement).getByRole('slider')
    const event=createEvent.pointerDown(input)
    Object.defineProperties(event,{pointerType:{value:'touch'},pointerId:{value:1}})
    expect(fireEvent(input,event)).toBe(true)
    const up=createEvent.pointerUp(input)
    Object.defineProperty(up,'pointerId',{value:1})
    fireEvent(input,up)
    fireEvent.change(input,{target:{value:'7'}})
    expect(input).toHaveValue('7')
    expect(surfaces[0]).toHaveAttribute('data-controls-visible','true')
    expect(surfaces[1]).not.toHaveAttribute('data-controls-visible','true')
    fireEvent.click(within(surfaces[0] as HTMLElement).getByRole('button',{name:'Pip'}))
    expect(surfaces[0]).toHaveClass('flade-ankomst--pip')
    expect(within(surfaces[0] as HTMLElement).getByRole('slider')).toBe(input)
    fireEvent.keyDown(document,{key:'Escape'})
    expect(surfaces[0]).not.toHaveClass('flade-ankomst--pip')
    act(()=>vi.advanceTimersByTime(2700))
    expect(surfaces[0]).not.toHaveAttribute('data-controls-visible','true')
  })
  it('does not reveal surface controls for a drag or cancellation and dismisses on outside touch', () => {
    const code=JSON.stringify({type:'stats',items:[{label:'Total',value:'42'}]})
    const {container}=render(<NativeRichBlock code={code}/>)
    const surface=container.querySelector('.flade-ankomst')!
    const pointer=(type: 'pointerDown'|'pointerMove'|'pointerUp'|'pointerCancel',target: Element,x: number)=>{
      const event=createEvent[type](target)
      Object.defineProperties(event,{pointerType:{value:'touch'},pointerId:{value:1},clientX:{value:x},clientY:{value:0}})
      fireEvent(target,event)
    }
    pointer('pointerDown',surface,0); pointer('pointerMove',surface,30); pointer('pointerUp',surface,30)
    expect(surface).not.toHaveAttribute('data-controls-visible')
    pointer('pointerDown',surface,0); pointer('pointerCancel',surface,0); pointer('pointerUp',surface,0)
    expect(surface).not.toHaveAttribute('data-controls-visible')
    pointer('pointerDown',surface,0); pointer('pointerUp',surface,0)
    expect(surface).toHaveAttribute('data-controls-visible','true')
    pointer('pointerDown',document.body,0)
    expect(surface).not.toHaveAttribute('data-controls-visible')
  })

})
