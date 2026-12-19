/** Resolve credential-bearing requests only within the configured API origin. */
export function protectedUrl(base: string, value: string): string {
  const origin = new URL(base)
  const url = new URL(value, origin)
  if (!['http:', 'https:'].includes(origin.protocol) || origin.username || origin.password || url.origin !== origin.origin || url.username || url.password) {
    throw new Error('Ugyldig beskyttet filadresse')
  }
  return url.toString()
}
