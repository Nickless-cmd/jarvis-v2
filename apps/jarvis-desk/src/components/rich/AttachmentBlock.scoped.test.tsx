import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ fetchBlobWithAuth: vi.fn(), settings: { apiBaseUrl: 'https://api.test', authToken: 'token' } }))
vi.mock('../../lib/api', () => ({ fetchBlobWithAuth: mocks.fetchBlobWithAuth, absolutApiUrl: () => '', downloadBlob: vi.fn(), hentSigneretFilLink: vi.fn() }))
vi.mock('../../hooks/useSettings', () => ({ useSettings: () => ({ settings: mocks.settings }) }))
vi.mock('./BilledLightbox', () => ({ KlikbartBillede: ({ src }: { src: string }) => <img src={src} alt="visible image" /> }))
import { AttachmentBlock } from './AttachmentBlock'

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.clearAllMocks() })

it('hides an already visible scoped image after authorization is revoked', async () => {
  vi.useFakeTimers()
  vi.stubGlobal('URL', { createObjectURL: vi.fn(() => 'blob:one'), revokeObjectURL: vi.fn() })
  mocks.fetchBlobWithAuth.mockResolvedValueOnce(new Blob(['image'])).mockRejectedValueOnce(new Error('403'))
  render(<AttachmentBlock block={{ type: 'image', filename: 'foto', attachment_id: 'a', scopedReference: true } as any} />)
  await act(async () => { await Promise.resolve(); await Promise.resolve() })
  expect(screen.getByAltText('visible image')).toBeVisible()
  expect(mocks.fetchBlobWithAuth).toHaveBeenLastCalledWith(expect.anything(), expect.anything(), { revalidate: true })
  await act(async () => { vi.advanceTimersByTime(5000); await Promise.resolve(); await Promise.resolve() })
  expect(screen.queryByAltText('visible image')).toBeNull()
})

it('hides the previous account image immediately when the token changes', async () => {
  vi.useFakeTimers()
  vi.stubGlobal('URL', { createObjectURL: vi.fn(() => 'blob:one'), revokeObjectURL: vi.fn() })
  mocks.settings.authToken = 'first'  // noqa: literal-credential
  mocks.fetchBlobWithAuth.mockResolvedValueOnce(new Blob(['image'])).mockImplementationOnce(() => new Promise(() => {}))
  const block = { type: 'image', filename: 'foto', attachment_id: 'a', scopedReference: true } as any
  const view = render(<AttachmentBlock block={block} />)
  await act(async () => { await Promise.resolve(); await Promise.resolve() })
  expect(screen.getByAltText('visible image')).toBeVisible()
  mocks.settings.authToken = 'second'  // noqa: literal-credential
  view.rerender(<AttachmentBlock block={block} />)
  expect(screen.queryByAltText('visible image')).toBeNull()
})

it('stops reauthorization and clears scoped image after thirty seconds', async () => {
  vi.useFakeTimers()
  vi.stubGlobal('URL', { createObjectURL: vi.fn(() => 'blob:one'), revokeObjectURL: vi.fn() })
  mocks.fetchBlobWithAuth.mockResolvedValue(new Blob(['image']))
  render(<AttachmentBlock block={{ type: 'image', filename: 'foto', attachment_id: 'a', scopedReference: true } as any} />)
  await act(async () => { await Promise.resolve(); await Promise.resolve() })
  for (let i = 0; i < 6; i++) await act(async () => { vi.advanceTimersByTime(5000); await Promise.resolve(); await Promise.resolve() })
  const calls = mocks.fetchBlobWithAuth.mock.calls.length
  expect(screen.queryByAltText('visible image')).toBeNull()
  await act(async () => { vi.advanceTimersByTime(30000); await Promise.resolve() })
  expect(mocks.fetchBlobWithAuth).toHaveBeenCalledTimes(calls)
})
