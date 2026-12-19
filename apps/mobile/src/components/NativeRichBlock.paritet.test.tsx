/**
 * Acceptkrav 74 (Desk/PWA-paritet for samme indhold) — mobilsiden.
 * Samme fixtur som Desk-testen (apps/jarvis-desk/src/components/rich/
 * NativeRichBlock.paritet-d6.test.tsx) renderes her i React Native; hver
 * synlig token og rodens tilgængelige navn (titel) skal findes.
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { render } from '@testing-library/react-native'
import { NativeRichBlock } from './NativeRichBlock'

type Fixtur = Record<string, { spec: { title?: string }; tokens: string[] }>
const FIXTUR: Fixtur = JSON.parse(readFileSync(
  resolve(__dirname, '../../../jarvis-desk/src/components/rich/fladeParitet.fixtur.json'), 'utf8'))

/** Al synlig tekst i RN-træet, flad. */
function tekster(node: unknown, ud: string[] = []): string[] {
  if (typeof node === 'string') ud.push(node)
  else if (Array.isArray(node)) node.forEach((n) => tekster(n, ud))
  else if (node && typeof node === 'object') tekster((node as { children?: unknown }).children, ud)
  return ud
}
function labels(node: unknown, ud: string[] = []): string[] {
  if (Array.isArray(node)) node.forEach((n) => labels(n, ud))
  else if (node && typeof node === 'object') {
    const p = (node as { props?: Record<string, unknown> }).props ?? {}
    if (typeof p.accessibilityLabel === 'string') ud.push(p.accessibilityLabel)
    labels((node as { children?: unknown }).children, ud)
  }
  return ud
}

describe('mobil: samme indhold som Desk', () => {
  it.each(Object.keys(FIXTUR))('%s: alle fixtur-tokens synlige og rod navngivet med titlen', async (type) => {
    const { spec, tokens } = FIXTUR[type]!
    const skærm = await render(<NativeRichBlock code={JSON.stringify(spec)} />)
    const json = skærm.toJSON()
    const synlig = tekster(json).join('\n')
    const navne = labels(json).join('\n')
    for (const t of tokens) expect(synlig + '\n' + navne).toContain(t)
    if (spec.title) expect(labels(json)).toContain(spec.title)
  })
})
