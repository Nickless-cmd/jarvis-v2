# Chat sensory projection — side-4c82ed83a4

Chat slim now renders the same recorded sensory-state projection in the
`senses and continuity` section and the wake-up block's `Environment` line.
It reads existing visual-memory and ambient-audio records; it never captures
new observations or calls an inference provider.

Visual records contain prose, not structured motion or room-state fields.
The projection therefore reports an observation's age and leaves change
unknown, except for two explicit no-change reports. Audio retains the recorded
amplitude category, with its age and amplitude provenance. Missing, invalid,
timezone-less, future or older-than-12-hour timestamps produce unknown state.
This does not establish that the room is empty or that there is no movement.

Only `mode=chat` with `prompt_chat/slim` enabled uses the projection.
`prompt_chat/senses=true` restores the legacy block; disabling the master does
the same. Code, heartbeat, agent and unspecified modes retain legacy rendering.
Other continuity content, including music and personal-project context, remains.

Validation: 91 focused tests pass across sensory projection, private layers,
continuity, capsule writers, ambient audio, prompt assembly and Chat switches.
Coverage includes stale/invalid observation handling, read-only collection,
exact legacy renderer rollback and unchanged non-Chat renderers. The actual
visible-prompt integration test also checks Chat projection versus legacy
Chat rollback and Code output. Test network guards intercepted incidental
background model-loading attempts; no live inference benchmark was performed.

This is one part of the broader slim-prompt task. QUICK_FACTS, actionable
meta-learning filtering, a full matched prompt comparison and live behavioral
acceptance remain outstanding. No total prompt reduction or answer-quality
improvement is claimed from this change.
