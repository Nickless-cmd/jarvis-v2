import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getTree } from './api'
import { clearTreeCache, getTreeCached, invalidateTree, peekTree } from './treeCache'

vi.mock('./api', () => ({ getTree: vi.fn() }))
const c = {} as any

describe('treeCache', () => {
  beforeEach(() => { clearTreeCache(); vi.mocked(getTree).mockReset() })
  it('fetches once per composite key and returns the same cached array', async () => {
    const entries = [{ name: 'a' }] as any; vi.mocked(getTree).mockResolvedValue(entries)
    expect(await getTreeCached(c, 'container', '/r', 'p')).toBe(entries)
    expect(await getTreeCached(c, 'container', '/r', 'p')).toBe(entries)
    expect(getTree).toHaveBeenCalledOnce(); expect(peekTree('container', '/r', 'p')).toBe(entries)
  })
  it('keeps kind/root/path keys separate and invalidates one key', async () => {
    vi.mocked(getTree).mockResolvedValue([] as any)
    await getTreeCached(c, 'container', '/r', 'p'); await getTreeCached(c, 'workstation', '/r', 'p')
    invalidateTree('container', '/r', 'p'); expect(peekTree('container', '/r', 'p')).toBeUndefined(); expect(peekTree('workstation', '/r', 'p')).toEqual([])
  })
})
