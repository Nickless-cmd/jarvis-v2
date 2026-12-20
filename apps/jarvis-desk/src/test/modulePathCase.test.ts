import { readdirSync } from 'node:fs'
import { join, relative, resolve } from 'node:path'
import { expect, it } from 'vitest'

it('keeps TypeScript module stems unambiguous on case-insensitive filesystems', () => {
  const root = resolve(process.cwd(), 'src')
  const modules = new Map<string, string[]>()
  const visit = (directory: string) => {
    for (const entry of readdirSync(directory, { withFileTypes: true })) {
      const path = join(directory, entry.name)
      if (entry.isDirectory()) visit(path)
      else if (/\.tsx?$/.test(entry.name)) {
        const name = relative(root, path)
        const stem = name.replace(/\.tsx?$/, '').toLowerCase()
        modules.set(stem, [...(modules.get(stem) ?? []), name])
      }
    }
  }
  visit(root)
  // NativeMap.tsx + nativeMap.ts resolves differently on Windows and Linux.
  expect([...modules.values()].filter(names => names.length > 1)).toEqual([])
})
