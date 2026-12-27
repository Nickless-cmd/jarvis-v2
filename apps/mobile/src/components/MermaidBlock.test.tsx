import { act, render, waitFor } from '@testing-library/react-native'
import { MermaidBlock } from './MermaidBlock'
import { FladeStreamingContext } from './NativeRichBlock'
import { _nulstilMermaidCache } from '../lib/mermaid'

jest.mock('../state/AuthContext', () => ({
  useAuthOptional: () => ({
    config: { apiBaseUrl: 'https://api.example.dk/', authToken: 'tok' },
  }),
}))

const KODE = 'flowchart TD\n  A --> B'

describe('MermaidBlock (mobil)', () => {
  beforeEach(() => {
    _nulstilMermaidCache()
    jest.restoreAllMocks()
  })

  it('viser placeholder under streaming og henter intet', async () => {
    const fetchMock = jest.fn()
    global.fetch = fetchMock as never
    const screen = await render(
      <FladeStreamingContext.Provider value={true}>
        <MermaidBlock code={KODE} />
      </FladeStreamingContext.Provider>,
    )
    expect(screen.getByTestId('mermaid-pending')).toBeTruthy()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('tegner serverens PNG når blokken er færdig', async () => {
    global.fetch = jest.fn(async () => ({
      ok: true,
      json: async () => ({ png_base64: 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=', bredde: 1400, hoejde: 700 }),
    })) as never
    const screen = await render(<MermaidBlock code={KODE} />)
    await waitFor(() => expect(screen.getByTestId('mermaid-block')).toBeTruthy())
  })

  it('falder tilbage til rå kodeblok når diagrammet ikke kan tegnes', async () => {
    global.fetch = jest.fn(async () => ({
      ok: false,
      json: async () => ({ detail: 'mermaid afviste diagrammet' }),
    })) as never
    const screen = await render(<MermaidBlock code={'gantt\n  title Plan: Q1'} />)
    // CodeBlock viser sprognavnet — det er fallbacken, ikke en tom rude.
    await waitFor(() => expect(screen.getByText('mermaid')).toBeTruthy())
  })

  it('skift fra færdigt A til ventende B viser pending, ikke A', async () => {
    let loesB: ((v: unknown) => void) | undefined
    let kald = 0
    global.fetch = jest.fn(() => {
      kald += 1
      if (kald === 1) {
        return Promise.resolve({
          ok: true,
          json: async () => ({ png_base64: 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=', bredde: 1400, hoejde: 700 }),
        })
      }
      return new Promise((resolve) => { loesB = resolve })
    }) as never
    const screen = await render(<MermaidBlock code={KODE} />)
    await waitFor(() => expect(screen.getByTestId('mermaid-block')).toBeTruthy())
    await act(async () => {
      screen.rerender(<MermaidBlock code={'flowchart TD\n  C --> D'} />)
    })
    expect(screen.getByTestId('mermaid-pending')).toBeTruthy()
    expect(screen.queryByTestId('mermaid-block')).toBeNull()
    await act(async () => {
      loesB?.({ ok: false, json: async () => ({ detail: 'nej' }) })
    })
  })
})
