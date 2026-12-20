import {describe, expect, it} from 'vitest'
import {describeTool, egenBeskrivelse} from './toolRound'

describe('PTC active descriptions', () => {
 it.each(['run_code','operator_run_code'])('uses description for %s', name => {
  expect(describeTool(name,{description:'Undersøger agenternes leverancer',code:'inspect(1)'},true)).toBe('Undersøger agenternes leverancer')
 })
 it('waits for the closed description field, not the entire arguments object', () => {
  expect(egenBeskrivelse('run_code',undefined,'{"description":"Undersøger')).toBe('')
  expect(egenBeskrivelse('run_code',undefined,'{"description":"Undersøger leverancer","code":"')).toBe('Undersøger leverancer')
  expect(egenBeskrivelse('run_code',undefined,'{"description":"Læser \\"status\\""')).toBe('Læser "status"')
 })
 it.each([null,{},7,'','  ','a\nb','a\rb','inspect(1)','run_code'])('rejects unusable description %j', description => {
  expect(egenBeskrivelse('run_code',{description,code:'inspect(1)'})).toBe('')
 })
 it('bounds descriptions and leaves completed summaries unchanged', () => {
  expect(egenBeskrivelse('run_code',{description:'x'.repeat(200)})).toBe('x'.repeat(60))
  expect(describeTool('run_code',{description:'Undersøger leverancer'},false)).toBe(describeTool('run_code',{},false))
 })
})

it.each(['inspect(1)','await tools.read_file({})','const values = []'])('rejects code-shaped title before future code exists: %s', description => {
 expect(egenBeskrivelse('run_code',undefined,JSON.stringify({description}).slice(0,-1)+',"code":"')).toBe('')
 expect(egenBeskrivelse('run_code',undefined,'{"code":"inspect(1)","description":"inspect(1)"')).toBe('')
})

it.each(['\nCheck\n','run-code','run_code…'])('rejects unusable PTC boundary form %j',description=>{
 expect(egenBeskrivelse('run_code',{description})).toBe('')
})
