# Repository durability after unexpected resets

Side task: `side-4750d5777a`. Implementation prepared locally; not deployed.

## Measurement

On CT105 (`bs@10.0.0.39`) on 2026-12-08: Git 2.53.0;
`/var/log/journal` exists and occupies 4.0 GiB; `jarvis-runtime` has
`StandardOutput=journal` and `StandardError=journal`. This verifies persistent
service logging, not every custom application log sink. The hardware root cause
remains a separate owner investigation (`side-5d0502f0f7`).

Git's [configuration reference](https://git-scm.com/docs/git-config#Documentation/git-config.txt-corefsync)
says the usual default excludes loose objects from durability guarantees.
An explicit policy is therefore appropriate for the observed reset risk.
For each deployment clone, apply these reproducible commands during rollout:

```sh
git -C /media/projects/jarvis-v2 config --local core.fsync committed,reference
git -C /media/projects/jarvis-v2 config --local core.fsyncMethod fsync
git -C /media/projects/jarvis-v2 config --show-origin --get core.fsync
git -C /media/projects/jarvis-v2 config --show-origin --get core.fsyncMethod
```

These commands have **not** been applied to the live container. Record previous
values before applying them; restore those values for rollback, or unset a key
only if it was previously absent. This trades additional I/O for durability;
it does not fix a faulty PSU, storage controller or host power loss.

## Detection

The existing once-per-process reboot detector schedules a daemon thread only
for `reboot.unexpected`. It checks `git cat-file -t HEAD` (must be a commit)
and `git fsck --connectivity-only --no-dangling`. Each subprocess has a
15-second timeout; retained output is bounded to 4 KiB per check. Boot does
not wait for the checks, and ticks do not reschedule them. Missing Git,
timeouts and invalid repositories produce failure evidence without throwing
into boot. Results are logged and published as `reboot.repository_integrity`
using the existing reboot event family; no repair or reset is attempted.

Connectivity checking does not prove full blob content integrity. The check is
bounded to the configured project repository and does not audit every unrelated
clone. A thread interrupted by another crash cannot claim a completed check.

## Validation

`tests/test_reboot_repository_check.py` plus
`tests/test_reboot_awareness_daemon.py`: 12 passed. Tests cover unexpected vs
clean restart, once-only scheduling, nonblocking boot, missing Git, timeout,
bounded failure evidence and event publication. Live reboot verification awaits
deployment at an idle window; no restart was triggered for this work.
