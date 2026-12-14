# Host boot classification: installation and log ownership

Status: deployed on CT105; repeatable installation notes.
Kind: operations evidence and setup for side-4334df4693.
Exclusions: no host configuration, reboot, new scheduler or automatic repair.

The tracked service/timer run the existing read-only host journal classifier as
`bs`, five minutes after container boot and daily at 06:30 with up to five minutes
of jitter. Persistent calendar scheduling catches missed runs. The current host
boot is reported as running, never classified as a cut.

From the CT105 checkout, install with the existing administrator context:

```bash
sudo install -d -o bs -g bs -m 0700 /home/bs/.jarvis-v2/logs
sudo touch /home/bs/.jarvis-v2/logs/vaert-boot-vagt.log
sudo chown bs:bs /home/bs/.jarvis-v2/logs/vaert-boot-vagt.log
sudo chmod 0600 /home/bs/.jarvis-v2/logs/vaert-boot-vagt.log
sudo install -m 0644 scripts/jarvis-vaert-boot-vagt.service /etc/systemd/system/
sudo install -m 0644 scripts/jarvis-vaert-boot-vagt.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now jarvis-vaert-boot-vagt.timer
systemctl list-timers jarvis-vaert-boot-vagt.timer
```

Precreate the append log without truncating it. Systemd opens StandardOutput
before changing to the service user; `User=bs` alone does not ensure a newly
created log belongs to bs. This was observed during the first installation and
corrected to bs:bs 0600. Recheck ownership after replacing or rotating the file.
The existing state remains under `~/.jarvis-v2/state`, outside the Git checkout.

Read-only checks:

```bash
systemd-analyze verify scripts/jarvis-vaert-boot-vagt.service scripts/jarvis-vaert-boot-vagt.timer
stat -c '%U:%G %a %n' /home/bs/.jarvis-v2/logs/vaert-boot-vagt.log
systemctl show jarvis-vaert-boot-vagt.service -p User -p ExecMainStatus
```

The 9 December 06:15:27 CET run expanded known boots from 19 to 29, identifying
seven additional historical cuts. This is classification of retained journal
evidence, not a diagnosis of why the host lost power. To stop scheduling, disable
the timer; retain logs and state as evidence.
