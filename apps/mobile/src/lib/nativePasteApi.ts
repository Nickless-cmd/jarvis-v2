import type { ApiConfig } from './types'
async function request(config: ApiConfig, path: string, init?: RequestInit) {
  const controller = new AbortController(), timer = setTimeout(() => controller.abort(), 30000)
  try {
    const response = await fetch(config.apiBaseUrl.replace(/\/+$/, '') + path, {
      ...init, headers: { Authorization: `Bearer ${config.authToken}`, 'Content-Type': 'application/json' },
      signal: controller.signal,
    })
    if (!response.ok) throw new Error(response.status === 401 || response.status === 403 ? 'Log ind igen for at synkronisere indsat tekst' : 'Indsat tekst kunne ikke synkroniseres. Kladden er bevaret.')
    return await response.json()
  } finally { clearTimeout(timer) }
}
export const postNativePaste = (config: ApiConfig, text: string): Promise<{ paste_id: string; reference: string }> => request(config, '/paste', { method: 'POST', body: JSON.stringify({ text }) })
export async function getNativePaste(config: ApiConfig, id: string): Promise<string> {
  const result = await request(config, '/paste/' + encodeURIComponent(id))
  if (typeof result.text !== 'string') throw new Error('Indsat tekst er utilgængelig')
  return result.text
}
