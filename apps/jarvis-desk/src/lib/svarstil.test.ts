import { beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch } from './api'
import { DEFAULT_CHAT_STYLE, hentSvarPreferences, hentSvarstil, saetChatStyle, saetSvarstil } from './svarstil'

vi.mock('./api', () => ({ apiFetch: vi.fn() }))
const config = {} as any

describe('svarstil', () => {
  beforeEach(() => vi.mocked(apiFetch).mockReset())
  it('falls back from unknown output style and merges partial chat style', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ output_style: 'wild' } as any)
    expect(await hentSvarstil(config)).toBe('balanced')
    vi.mocked(apiFetch).mockResolvedValueOnce({ output_style: 'concise', chat_style: { tone: 'direct' } } as any)
    expect(await hentSvarPreferences(config)).toEqual({ outputStyle: 'concise', chatStyle: { ...DEFAULT_CHAT_STYLE, tone: 'direct' } })
  })
  it('sends output and chat changes in separate server fields', async () => {
    vi.mocked(apiFetch).mockResolvedValue(undefined as any)
    await saetSvarstil(config, 'technical'); await saetChatStyle(config, { emoji: 'rare' })
    expect(apiFetch).toHaveBeenNthCalledWith(1, config, '/api/preferences', { method: 'POST', body: { output_style: 'technical' } })
    expect(apiFetch).toHaveBeenNthCalledWith(2, config, '/api/preferences', { method: 'POST', body: { chat_style: { emoji: 'rare' } } })
  })
})
