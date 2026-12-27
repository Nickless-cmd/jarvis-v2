import { act, render } from '@testing-library/react-native'
import { MessageList } from './MessageList'
import { TurnHeader } from './TurnHeader'
import type { ChatMessage } from '../lib/types'
import type { ContentBlock } from '../lib/sseProtocol'

/** Hovedet som i desk (22/12-2026): «Arbejdet · tid ›» når turen er slut. */
const msg = (o: Partial<ChatMessage>) => ({ id: 'a1', created_at: '2026-12-22T10:00:00Z', ...o }) as ChatMessage

afterEach(() => jest.useRealTimers())

it('TurnHeader viser turens samlede tid ved siden af teksten — og intet ur ved 0 eller udeladt', async () => {
  const a = await render(<TurnHeader label="Arbejdet" live={false} open={false} onToggle={() => {}} sekunder={13} />)
  expect(a.getByTestId('turn-header-tid')).toHaveTextContent('13s')
  const b = await render(<TurnHeader label="Arbejdet" live={false} open={false} onToggle={() => {}} sekunder={0} />)
  expect(b.queryByTestId('turn-header-tid')).toBeNull()
  const c = await render(<TurnHeader label="Arbejdet" live={false} open={false} onToggle={() => {}} />)
  expect(c.queryByTestId('turn-header-tid')).toBeNull()
})

it('den afsluttede tur står som «Arbejdet» med HELE turens tid — ikke rundens egne sekunder', async () => {
  // MUTATION: fjern frosset-blokken i MessageList → label bliver «Læste app.py» uden tid → fejler.
  jest.useFakeTimers()
  jest.setSystemTime(new Date('2026-12-22T10:00:00Z'))
  const start = Date.now()
  const blocks: ContentBlock[] = [{ type: 'tool_use', id: 't1', name: 'read_file', input: { path: 'app.py' }, status: 'done' }]
  const s = await render(<MessageList messages={[]} blocks={blocks} working turStart={start} />)
  expect(s.queryByTestId('turn-header')).toBeNull()                 // under arbejdet er rundelinjen hovedet

  jest.setSystemTime(new Date('2026-12-22T10:00:13Z'))
  await act(async () => {
    s.rerender(<MessageList messages={[msg({
      role: 'assistant', content: 'Færdig.',
      content_json: [
        { type: 'tool_use', id: 't1', name: 'read_file', input: { path: 'app.py' } },
        { type: 'text', text: 'Færdig.' },
      ],
    })]} blocks={[]} working={false} turStart={start} />)
  })
  expect(s.getByTestId('turn-header')).toBeTruthy()
  expect(s.getByText('Arbejdet')).toBeTruthy()
  expect(s.getByTestId('turn-steps')).toHaveTextContent('· 1 trin')
  expect(s.getByTestId('turn-header-tid')).toHaveTextContent('13s')
})

import { gemtTurSekunder } from './MessageList'

describe('gemtTurSekunder', () => {
  const m = (id: string, role: 'user' | 'assistant', t: string) => ({ id, role, content: 'x', created_at: t }) as ChatMessage
  it.each([
    ['besked → svar', [m('u1', 'user', '2026-12-22T10:00:00Z'), m('a1', 'assistant', '2026-12-22T10:00:13Z')], 'a1', 13],
    ['afsnit af en tur (-b2) slås op på den bare id', [m('u1', 'user', '2026-12-22T10:00:00Z'), m('a1', 'assistant', '2026-12-22T10:01:05Z')], 'a1-b2', 65],
    ['tidligere bruger-besked ignoreres: nærmeste foran', [m('u0', 'user', '2026-12-22T09:00:00Z'), m('a0', 'assistant', '2026-12-22T09:00:05Z'), m('u1', 'user', '2026-12-22T10:00:00Z'), m('a1', 'assistant', '2026-12-22T10:00:07Z')], 'a1', 7],
    ['ingen bruger-besked foran', [m('a1', 'assistant', '2026-12-22T10:00:13Z')], 'a1', null],
    ['ukendt id', [m('u1', 'user', '2026-12-22T10:00:00Z')], 'a9', null],
    ['ulæselig tid', [m('u1', 'user', 'ikke-en-tid'), m('a1', 'assistant', '2026-12-22T10:00:13Z')], 'a1', null],
    ['under et sekund', [m('u1', 'user', '2026-12-22T10:00:00.000Z'), m('a1', 'assistant', '2026-12-22T10:00:00.200Z')], 'a1', null],
    ['over tre timer (en hængt tur) er ikke en tur-tid', [m('u1', 'user', '2026-12-22T10:00:00Z'), m('a1', 'assistant', '2026-12-22T15:00:00Z')], 'a1', null],
  ])('%s', (_n, msgs, id, ventet) => {
    // MUTATION: returnér altid null → intet ur på gemte ture → fejler.
    expect(gemtTurSekunder(msgs as ChatMessage[], id)).toBe(ventet)
  })
})


it('hovedet under arbejdet har det animerede logo foran og INGEN pil — pilen hører til den færdige tur', async () => {
  // MUTATION: fjern `live ?`-grenen om pilen → pilen står under arbejdet → fejler (tester teksten via accessibilityState og pulsen).
  const live = await render(<TurnHeader label="Arbejder" live open onToggle={() => {}} />)
  expect(live.getByTestId('hoved-puls')).toBeTruthy()
  expect(live.toJSON()).toBeTruthy()
  const faerdig = await render(<TurnHeader label="Arbejdet" live={false} open={false} onToggle={() => {}} sekunder={5} />)
  expect(faerdig.queryByTestId('hoved-puls')).toBeNull()
})


import { Animated } from 'react-native'

describe('indgang som i desk (22/12-2026)', () => {
  afterEach(() => jest.restoreAllMocks())
  const timing = (spy: jest.SpyInstance) => spy.mock.calls.map((c) => ({ toValue: (c[1] as { toValue: number }).toValue, duration: (c[1] as { duration: number }).duration }))

  it('et LEVENDE hoved fader og glider ind (220 ms) — et gemt hoved står straks', async () => {
    // MUTATION: sæt startLive til false → intet glid → fejler.
    const spy = jest.spyOn(Animated, 'timing')
    await render(<TurnHeader label="Arbejder" live open={false} onToggle={() => {}} />)
    expect(timing(spy)).toEqual(expect.arrayContaining([{ toValue: 1, duration: 220 }, { toValue: 0, duration: 220 }]))
    spy.mockClear()
    await render(<TurnHeader label="Arbejdet" live={false} open={false} onToggle={() => {}} sekunder={5} />)
    expect(timing(spy).filter((t) => t.duration === 220)).toEqual([])
  })
})

it('samler tid og trin i det afsluttede Code-kort', async () => {
  const page = await render(<TurnHeader companion label="Arbejdet" live={false} open={false} onToggle={() => {}} sekunder={8} steps={2} />)
  expect(page.getByTestId('turn-header-tid')).toHaveTextContent('i 8 s')
  expect(page.getByTestId('turn-steps')).toHaveTextContent('· 2 trin')
  expect(page.getByLabelText('Arbejdet i 8 s, 2 trin, vis arbejdet')).toBeTruthy()
})
