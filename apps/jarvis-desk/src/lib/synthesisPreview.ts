/** Display-only prefix. Canonical blocks and the pacing cursor retain every character. */
export const SYNTHESIS_PREVIEW_CHARS = 350
export function synthesisPreview(text: string): string {
  let count = 0, end = 0
  for (const character of text) {
    if (count++ === SYNTHESIS_PREVIEW_CHARS) return text.slice(0, end)
    end += character.length
  }
  return text
}
