import { act, fireEvent, render, waitFor } from '@testing-library/react-native'
import { MermaidBlock } from './MermaidBlock'
import { FladeStreamingContext } from './NativeRichBlock'
import { _nulstilMermaidCache } from '../lib/mermaid'

let mockConfig: { apiBaseUrl: string; authToken: string; localUserId?: string } = {
  apiBaseUrl: 'https://api.example.dk/',
  authToken: 'tok',
}
jest.mock('../state/AuthContext', () => ({
  useAuthOptional: () => ({ config: mockConfig }),
}))

const KODE = 'flowchart TD\n  A --> B'

describe('MermaidBlock (mobil)', () => {
  beforeEach(() => {
    _nulstilMermaidCache()
    mockConfig = { apiBaseUrl: 'https://api.example.dk/', authToken: 'tok' }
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

  it('genlogin på samme konto efter 503 henter igen i stedet for at blive i fallback', async () => {
    mockConfig = {
      apiBaseUrl: 'https://api.example.dk/',
      authToken: 'tok',
      localUserId: 'user-a',
    }
    let kald = 0
    global.fetch = jest.fn(async () => {
      kald += 1
      if (kald === 1) {
        return { ok: false, status: 503, json: async () => ({ detail: 'busy' }) }
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({ png_base64: 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=', bredde: 1400, hoejde: 700 }),
      }
    }) as never
    const screen = await render(<MermaidBlock code={KODE} />)
    await waitFor(() => expect(screen.getByText('mermaid')).toBeTruthy())
    expect(kald).toBe(1)
    // Logout nulstiller cachen (epoch++), genlogin på SAMME konto/backend:
    // ny config-identitet, samme scope — kun epoch skifter.
    _nulstilMermaidCache()
    mockConfig = { ...mockConfig }
    await act(async () => {
      screen.rerender(<MermaidBlock code={KODE} />)
    })
    await waitFor(() => expect(screen.getByTestId('mermaid-block')).toBeTruthy())
    expect(kald).toBe(2)
  })

  it('401 + automatisk tokenfornyelse på samme konto henter igen', async () => {
    mockConfig = { apiBaseUrl: 'https://api.example.dk/', authToken: 'tok-gammel', localUserId: 'user-a' }
    let kald = 0
    global.fetch = jest.fn(async () => {
      kald += 1
      if (kald === 1) return { ok: false, status: 401, json: async () => ({ detail: 'expired' }) }
      return { ok: true, status: 200, json: async () => ({ png_base64: 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=', bredde: 1400, hoejde: 700 }) }
    }) as never
    const screen = await render(<MermaidBlock code={KODE} />)
    await waitFor(() => expect(screen.getByText('mermaid')).toBeTruthy())
    expect(kald).toBe(1)
    // Tokenfornyelse: samme konto/backend, nyt token, ingen cache-reset.
    mockConfig = { ...mockConfig, authToken: 'tok-ny' }
    await act(async () => { screen.rerender(<MermaidBlock code={KODE} />) })
    await waitFor(() => expect(screen.getByTestId('mermaid-block')).toBeTruthy())
    expect(kald).toBe(2)
  })

  it('Image.onError ved native afkodningsfejl viser kilden', async () => {
    global.fetch = jest.fn(async () => ({
      ok: true,
      json: async () => ({ png_base64: 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=', bredde: 1400, hoejde: 700 }),
    })) as never
    const screen = await render(<MermaidBlock code={KODE} />)
    await waitFor(() => expect(screen.getByTestId('mermaid-block')).toBeTruthy())
    await act(async () => { fireEvent(screen.getByLabelText('Mermaid-diagram'), 'error') })
    await waitFor(() => expect(screen.getByText('mermaid')).toBeTruthy())
    expect(screen.queryByTestId('mermaid-block')).toBeNull()
  })

  it('genmontering efter Image.onError henter igen i stedet for defekt cache', async () => {
    let kald = 0
    global.fetch = jest.fn(async () => {
      kald += 1
      return { ok: true, json: async () => ({ png_base64: 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=', bredde: 1400, hoejde: 700 }) }
    }) as never
    const screen = await render(<MermaidBlock code={KODE} />)
    await waitFor(() => expect(screen.getByTestId('mermaid-block')).toBeTruthy())
    await act(async () => { fireEvent(screen.getByLabelText('Mermaid-diagram'), 'error') })
    await waitFor(() => expect(screen.getByText('mermaid')).toBeTruthy())
    screen.unmount()
    const igen = await render(<MermaidBlock code={KODE} />)
    await waitFor(() => expect(igen.getByTestId('mermaid-block')).toBeTruthy())
    expect(kald).toBe(2)
  })
})
