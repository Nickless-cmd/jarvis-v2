import { mergeRoutineMessages } from './routineMessageMerge'

const routine = { id: 'message-routine-1', role: 'assistant' as const, content: 'first', created_at: 'now' }
const user = { id: 'user-2', role: 'user' as const, content: 'later', created_at: 'later' }

it('upserts by id even after later user messages and replaces a changed projection', () => {
  const local = [routine, user]
  const once = mergeRoutineMessages(local, [routine], new Set([routine.id]))
  expect(once).toEqual(local)
  const twice = mergeRoutineMessages(once, [{ ...routine, content: 'hidden' }], new Set([routine.id]))
  expect(twice).toEqual([{ ...routine, content: 'hidden' }, user])
})

it('removes previously managed results that are withdrawn without disturbing other messages', () => {
  expect(mergeRoutineMessages([routine, user], [], new Set([routine.id]))).toEqual([user])
})

it('removes earlier routine messages loaded before the scoped lane was enabled', () => {
  const old = { ...routine, id: 'message-routine-old', content: 'previous raw result' }
  expect(mergeRoutineMessages([old, user], [], new Set())).toEqual([user])
})
