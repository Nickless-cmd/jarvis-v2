# i-have-adhd — vendored 1:1

- Source: https://github.com/ayghri/i-have-adhd (MIT, see LICENSE next to this file)
- Commit: 658a9d0 (2026-12-10), file `skills/i-have-adhd/SKILL.md`
- SKILL.md here is byte-identical to upstream. `tests/test_output_style.py` pins its sha256,
  so a drive-by edit fails the suite instead of silently drifting from the original.
- The ONLY Jarvis-specific text is `_ADHD_ADAPTER` in `core/context/output_style.py`,
  appended after the body, never inside it.
