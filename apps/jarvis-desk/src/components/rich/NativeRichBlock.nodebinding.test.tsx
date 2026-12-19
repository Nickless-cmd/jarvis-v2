import { cleanup, fireEvent, render, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { NativeRichBlock, FladeKontrolContext } from './NativeRichBlock'
import { FladeDeferredTurnContext } from '../../lib/fladeDeferredTurn'
import { udførDeferredTool } from '../../lib/fladeHandling'
import kontrakt from '../../../../../tests/fixtures/flade_node_kontrakt.json'

// Fixturen er serverens faktiske manifest (pytest holder den lig ruten).
// Her køres den ægte parser, renderer og klient; kun netværket er byttet ud.
afterEach(cleanup)
// id'et er ugennemsigtigt for klienten; serverens øvrige felter er fixturens.
const actions = kontrakt.actions.map((a, i) => ({ ...a, id: String(i).repeat(64) }))

const blokke = [...kontrakt.content.matchAll(/```jarvis-ui\n(.*)\n```/g)].map((m) => m[1]!)

describe('nodebinding gennem den rigtige renderer', () => {
  it('hver synlig knap rammer sin egen erklærede node, også i faner og kopiflader', async () => {
    const ramt: string[] = []
    const fetcher = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      if (String(url).includes('/action-manifest')) {
        return new Response(JSON.stringify({ mode: 'standard', actions }))
      }
      const address = JSON.parse(String(init?.body)).address
      ramt.push(address.widgetInstanceId)
      return new Response(JSON.stringify({ status: 'delivered', result: 'ok', address }))
    })
    const config = { apiBaseUrl: 'https://api.test', authToken: 'token' }
    const { container } = render(
      <FladeKontrolContext.Provider value>
        <FladeDeferredTurnContext.Provider value={{
          accountId: 'owner', conversationId: 'c1', sourceMessageId: kontrakt.sourceMessageId,
          run: (request) => udførDeferredTool(config, request, { fetcher }),
        }}>
          <div className="chat-flow">{blokke.map((kode, i) => <NativeRichBlock key={i} code={kode} />)}</div>
        </FladeDeferredTurnContext.Provider>
      </FladeKontrolContext.Provider>,
    )
    const flader = [...container.querySelectorAll('[data-flade-noder]')]
    expect(flader).toHaveLength(2)
    const tryk = async (knap: Element) => {
      const foer = ramt.length
      fireEvent.click(knap)
      await waitFor(() => expect(ramt).toHaveLength(foer + 1))
    }
    for (const flade of flader) {
      for (const knap of flade.querySelectorAll('.native-tool button')) await tryk(knap)
      fireEvent.click(flade.querySelectorAll('[role="tab"]')[1]!)
      await tryk(flade.querySelector('[role="tabpanel"] .native-tool button')!)
    }
    expect(ramt).toEqual(actions.map((a) => a.id))
  })
})
