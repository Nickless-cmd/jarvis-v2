import { createContext, useContext, useState, type ReactNode } from 'react'

type Receipt = {
  session: string | null
  run?: string | null
  text: string
  state: 'sending' | 'queued' | 'ended' | 'unknown'
}
function useStore() {
  return useState<Receipt[]>([])
}
const Store = createContext<ReturnType<typeof useStore> | null>(null)

// Lives under the account boundary, across Chat/Code switches. Never
// persisted and never read by the automatic follow-up queue.
export function SteerReceipts({ children }: { children: ReactNode }) {
  const store = useStore()
  return <Store.Provider value={store}>{children}</Store.Provider>
}

export function useReceipts(session: string | null) {
  const fallback = useStore()
  const [all, update] = useContext(Store) ?? fallback
  const receipts = all.filter(item => item.session === session)
  function track(text: string, run?: string | null) {
    const item: Receipt = { session, run, text, state: 'sending' }
    update(prev => [...prev, item])
    return (state: Receipt['state']) => {
      update(prev => prev.map(i => i === item ? { ...i, state } : i))
    }
  }
  function dismiss(index: number) {
    const item = receipts[index]
    update(prev => prev.filter(row => row !== item))
  }
  return { receipts, track, dismiss }
}
export type ReceiptList = Pick<ReturnType<typeof useReceipts>, 'receipts' | 'dismiss'>
