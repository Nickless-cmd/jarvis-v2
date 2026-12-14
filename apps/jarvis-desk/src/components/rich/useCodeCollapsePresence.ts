import { useLayoutEffect, useRef, useState } from 'react'

/** Keep Code Mode's existing content until its real CSS collapse finishes.
 * Animation.finished also settles when transitionend is missing; cancellation
 * rechecks the current animation rather than completing an obsolete close.
 * No duration is shared with the pacer or guessed from a JavaScript timer.
 */
export function useCodeCollapsePresence(open: boolean, subtree = false) {
  const ref = useRef<HTMLDivElement>(null)
  const [present, setPresent] = useState(open)
  if (open && !present) setPresent(true)
  useLayoutEffect(() => {
    if (open || !present) return
    let cancelled = false
    let frame = 0
    const settle = () => {
      frame = requestAnimationFrame(() => {
        if (cancelled) return
        const animations = ref.current?.getAnimations?.({ subtree }).filter((a) => a.playState === 'running'
          && (!subtree || 'transitionProperty' in a)) ?? []
        if (animations.length) {
          void Promise.allSettled(animations.map((a) => a.finished)).then(() => {
            if (!cancelled) settle()
          })
        } else {
          setPresent(false)
        }
      })
    }
    // Wait for style resolution: the transition is created after this commit.
    settle()
    return () => { cancelled = true; cancelAnimationFrame(frame) }
  }, [open, present, subtree])
  return { ref, present }
}
