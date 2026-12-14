import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { NexusView } from './NexusView'
const state = vi.hoisted(() => ({ instances: [] as Array<{ close: ReturnType<typeof vi.fn> }>, hold: false, release: undefined as (() => void) | undefined }))
vi.mock('../../../../packages/nexus-client/client.js', () => ({
  NexusReadClient: class {
    close = vi.fn()
    principal: string
    constructor(options: { token: string }) { this.principal = options.token.endsWith('a') ? 'principal-a' : 'principal-b'; state.instances.push(this) }
    async connect() {
      if (state.hold) await new Promise<void>(resolve => { state.release = resolve })
      return { principal: this.principal }
    }
    async verifyIdentity() { return { principal: this.principal } }
    async read(operation: string) {
      if (operation === 'tasks.list') return { tasks: [{ side_task_id: 'shared-task', title: 'Shared task', owned_by_caller: false }] }
      if (operation === 'task.comments') return { comments: [{ principal_id: 'peer-a', body: '<script>inert shared comment</script>' }], total: 1 }
      return { messages: [{ message_id: 'test-message', summary: 'Only ' + this.principal, delivery_status: 'stored' }], total: 1 } }
  },
}))
beforeEach(() => { localStorage.clear(); state.instances.length = 0; state.hold = false; state.release = undefined })
afterEach(cleanup)
const config = { apiBaseUrl: 'https://example.test', authToken: 'test-user-a' }

it('makes no Nexus connection until explicitly enabled, and refuses missing host auth', async () => {
  const view = render(<NexusView config={undefined} />)
  expect(screen.getByRole('button', { name: 'Aktivér Nexus' })).toBeDisabled()
  view.rerender(<NexusView config={config} />)
  expect(state.instances).toHaveLength(0)
})

it('disable closes the shared client, removes its content and stops its view', async () => {
  render(<NexusView config={config} />)
  fireEvent.click(screen.getByRole('button', { name: 'Aktivér Nexus' }))
  await screen.findByText('Only principal-a')
  expect(screen.getByText('Read: unknown')).toBeInTheDocument()
  expect(document.body.textContent).not.toContain(config.authToken)
  fireEvent.click(screen.getByRole('button', { name: 'Deaktivér Nexus' }))
  expect(screen.queryByText('Only principal-a')).not.toBeInTheDocument()
  expect(state.instances[0]!.close).toHaveBeenCalled()
})

it('host identity changes dispose A before showing the verified B view', async () => {
  const view = render(<NexusView config={config} />)
  fireEvent.click(screen.getByRole('button', { name: 'Aktivér Nexus' }))
  await screen.findByText('Only principal-a')
  view.rerender(<NexusView config={{ ...config, authToken: 'test-user-b' }} />)
  expect(screen.queryByText('Only principal-a')).not.toBeInTheDocument()
  expect(screen.queryByText('Only principal-b')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Aktivér Nexus' }))
  await screen.findByText('Only principal-b')
  expect(state.instances[0]!.close).toHaveBeenCalled()
  view.unmount()
  expect(state.instances[1]!.close).toHaveBeenCalled()
})

it('a late authentication result cannot mount after disable', async () => {
  state.hold = true
  render(<NexusView config={config} />)
  fireEvent.click(screen.getByRole('button', { name: 'Aktivér Nexus' }))
  await waitFor(() => expect(state.release).toBeTypeOf('function'))
  fireEvent.click(screen.getByRole('button', { name: 'Deaktivér Nexus' }))
  state.release!()
  await waitFor(() => expect(state.instances[0]!.close).toHaveBeenCalled())
  expect(screen.queryByText('Only principal-a')).not.toBeInTheDocument()
})

it('shared tasks open discussion without offering private details', async () => {
  render(<NexusView config={config} />)
  fireEvent.click(screen.getByRole('button', { name: 'Aktivér Nexus' }))
  await screen.findByText('Only principal-a')
  fireEvent.click(screen.getByRole('button', { name: 'Tasks' }))
  await screen.findByText('Shared task')
  expect(screen.queryByRole('button', { name: 'Inspect task' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Read discussion' }))
  await screen.findByText('<script>inert shared comment</script>')
  expect(document.querySelector('script')).toBeNull()
})

it('remembers opt-in only for the same verified account and removes it on disable', async () => {
  let view = render(<NexusView config={config} currentUserId="user-a" />)
  expect(state.instances).toHaveLength(0)
  fireEvent.click(screen.getByRole('button', { name: 'Aktivér Nexus' }))
  await screen.findByText('Only principal-a')
  expect(Object.values(localStorage)).not.toContain(config.authToken)
  view.unmount()
  view = render(<NexusView config={config} currentUserId="user-a" />)
  await screen.findByText('Only principal-a')
  fireEvent.click(screen.getByRole('button', { name: 'Deaktivér Nexus' }))
  view.unmount()
  view = render(<NexusView config={config} currentUserId="user-a" />)
  expect(screen.getByRole('button', { name: 'Aktivér Nexus' })).toBeInTheDocument()
  view.unmount()
  view = render(<NexusView config={config} currentUserId="user-b" />)
  expect(screen.getByRole('button', { name: 'Aktivér Nexus' })).toBeInTheDocument()
})

it('storage failure keeps activation explicit and reports that it was not remembered', async () => {
  const saved = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('quota') })
  try {
    const view = render(<NexusView config={config} currentUserId="user-a" />)
    fireEvent.click(screen.getByRole('button', { name: 'Aktivér Nexus' }))
    await screen.findByText('Only principal-a')
    expect(screen.getByText('Valget kunne ikke gemmes på denne enhed. Det gælder kun denne åbning.')).toBeInTheDocument()
    view.unmount()
    render(<NexusView config={config} currentUserId="user-a" />)
    expect(screen.getByRole('button', { name: 'Aktivér Nexus' })).toBeInTheDocument()
  } finally { saved.mockRestore() }
})

it('an entity URL never enables a disabled account or grants access', async () => {
  history.replaceState(null, '', '/#nexus/message/nxm_a')
  try {
    render(<NexusView config={config} currentUserId="human-a" />)
    expect(state.instances).toHaveLength(0)
    expect(screen.getByRole('button', { name: 'Aktivér Nexus' })).toBeEnabled()
  } finally { history.replaceState(null, '', '/') }
})
