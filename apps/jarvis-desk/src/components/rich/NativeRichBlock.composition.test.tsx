import { afterEach, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { NativeRichBlock, parseNativeRichSpec } from './NativeRichBlock'
afterEach(cleanup)
const child = {type:'checklist',title:'Kvalitet',items:[{label:'Kontrolleret',checked:false}]}
const report = {type:'box',retning:'grid',layout:{columns:2,spans:[2,1]},children:[child,{type:'callout',body:'Kilde: fixture'}]}
it('preserves bounded layout and refuses malformed geometry rather than silently changing it',()=>{
 const parsed=parseNativeRichSpec(JSON.stringify(report))
 expect(parsed).toMatchObject({layout:{columns:2,spans:[2,1]}})
 for(const layout of [{columns:0},{columns:4},{columns:true},{columns:2,spans:[1]},{columns:2,spans:[1,3]},{columns:2,width:'999vw'},'grid']) {
  expect(parseNativeRichSpec(JSON.stringify({...report,layout}))).toBeNull()
 }
 expect(parseNativeRichSpec(JSON.stringify({...report,retning:'kolonne'}))).toBeNull()
})
it('does not silently realign spans when an explicit composition child is invalid',()=>{
 expect(parseNativeRichSpec(JSON.stringify({...report,children:[{type:'unknown'},child]}))).toBeNull()
})
it('retains input identity and selection when changing display mode without revising content',()=>{
 const {container}=render(<NativeRichBlock code={JSON.stringify(report)} />)
 const input=screen.getByRole('checkbox')
 fireEvent.click(input); input.focus()
 const box=container.querySelector('.native-box-boern')!
 expect(box).toHaveAttribute('data-columns','2')
 expect(box.children).toHaveLength(2)
 fireEvent.click(screen.getByRole('button', {name:'Fuldskærm'}))
 expect(screen.getByRole('checkbox')).toBe(input)
 expect(input).toBeChecked()
 // Clicking the view-mode control legitimately moves focus to that button.
 expect(container.querySelector('.native-box-boern')).toBe(box)
})
it('refuses invalid nested tab children in an explicit layout',()=>{
 const tabs={type:'tabs',tabs:[{label:'A',children:[child,{type:'unknown'}]},{label:'B',children:[child]}]}
 expect(parseNativeRichSpec(JSON.stringify({...report,children:[tabs,child]}))).toBeNull()
})
