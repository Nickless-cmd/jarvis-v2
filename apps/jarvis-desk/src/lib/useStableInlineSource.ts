import { useRef } from 'react'

/** Keep live bytes for the same authenticated resource across persistence. */
export function useStableInlineSource(scope: string, address: string, source: string | null, retain = true): string | null {
  const cached = useRef<{ scope: string; source: string } | null>(null)
  if (cached.current?.scope !== scope || !retain || !address) cached.current = null
  if (source && retain && address) cached.current = { scope, source }
  return source || cached.current?.source || null
}
