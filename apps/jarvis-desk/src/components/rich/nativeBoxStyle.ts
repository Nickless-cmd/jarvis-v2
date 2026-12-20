import type { CSSProperties } from 'react'
import type { NativeBoxLayout } from './nativeBoxLayout'
export function nativeBoxStyle(layout?: NativeBoxLayout): CSSProperties | undefined {
  if (!layout) return undefined
  return { '--native-columns': layout.columns, ...Object.fromEntries(Array.from({ length: 8 }, (_, i) => [`--native-span-${i}`, layout.spans?.[i] ?? 1])) } as CSSProperties
}
