import { Text } from 'react-native'
import type { Notifikation } from '../lib/apiClient'
import { Choice, Sheet, useSheetStyles } from './Sheet'

export type Headline = Pick<Notifikation, 'id' | 'titel' | 'tekst'>

export function latestNews(posts: Notifikation[] | null): Headline | null {
  let latest: Headline | null = null
  let time = -Infinity
  for (const post of posts ?? []) {
    if (post.foraeldet || post.kan_afgoere || post.slags === 'release') continue
    const at = Date.parse(post.oprettet)
    if (!Number.isFinite(at) || at <= time) continue
    const title = post.titel?.trim()
    const detail = post.tekst?.trim()
    if (!title || !detail || title === detail || detail.startsWith('{') || detail.startsWith('[')) continue
    latest = { id: post.id, titel: title, tekst: detail }
    time = at
  }
  return latest
}

// A preview never visits the notification endpoint or marks anything seen.
// Decisions and session links stay in the activity centre.
export function News({ post, close, all }: { post: Headline | null; close: () => void; all: () => void }) {
  const ui = useSheetStyles()
  return (
    <Sheet title={post?.titel || 'Aktivitet'} close={close}>
      <Text style={ui.body}>{post?.tekst || 'Beskeden er ikke længere tilgængelig.'}</Text>
      <Choice title="Se al aktivitet" action={all} />
      <Choice secondary title="Tilbage til start" action={close} />
    </Sheet>
  )
}
