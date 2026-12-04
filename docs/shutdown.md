# Stopping LinuxCNC cleanly when Linux shuts down

Planned 04 December 2026 by Chuck's Claude session; built in the repo
the same day on `dev-rich`. Not yet run on a machine - see the
tracker's "Shutdown service" row.

Files:

- `Rosetta_Setup/rosetta-linuxcnc-shutdown.sh` - does the work; copied
  to `/usr/local/sbin/` and run as root.
- `Rosetta_Setup/rosetta-linuxcnc-shutdown.service` - the systemd unit;
  copied to `/etc/systemd/system/`.
- `Rosetta_Setup/Rosetta_Add_Shutdown_Service.sh` - installs both
  (installer Step 14, and `ONE_TIME_STEPS` in
  `Rosetta_Update_Settings.py` for machines already built).
- `Rosetta_Setup/Rosetta_Install_Check.py` - "Shutdown service" section.
- Log: `/var/log/rosetta-linuxcnc-shutdown.log`.

## What it's for

If Linux shuts down while LinuxCNC is still open (the desktop's own Log
Out > Shut Down or Restart, `sudo poweroff`/`sudo reboot`, the Pi's
power button), systemd sends SIGTERM to every process in the session at
the same moment. LinuxCNC's realtime parts, `halcmd`, `milltask` and the
GUI are torn down in no particular order. Problems seen:

- `Rosetta_Shutdown.hal` didn't run, so the shutdown save
  (`Rosetta_Scale_Persist.py`, which writes `~/Documents/RosettaSet_v1.ini`)
  could be skipped or cut off half-way.
- Plymouth hung at shutdown while leftover HAL threads were running.

Rosetta's own Shut Down launcher (`Rosetta_Shut_Down.py`) already
refuses to power off while Rosetta is open, so this covers every
*other* way down. It does nothing if Rosetta was closed first, and
nothing can help if the power is simply cut.

## How it works

The unit is a `oneshot` with `RemainAfterExit=yes` and
`ExecStart=/bin/true`: it counts as running from boot and does nothing.
When systemd heads for `shutdown.target`/`reboot.target` it stops the
unit, which runs `ExecStop`, the script:

1. SIGTERM to AXIS (`pgrep -x axis`),
2. SIGTERM to the `linuxcnc` wrapper (`pgrep -x linuxcnc`),
3. waits up to 30 s for the wrapper to exit (`TimeoutStopSec=45` leaves
   room),
4. SIGKILL only if that times out.

**Why AXIS first:** the wrapper is a bash script that sets a SIGTERM
trap and runs AXIS in the foreground. Bash doesn't act on a trap while
waiting for a foreground child, so signalling only the wrapper does
nothing until AXIS exits. Signalling AXIS makes it exit, the wrapper's
`axis ...` call returns, and the wrapper runs its normal `Cleanup()`,
including the ini's `[HAL]SHUTDOWN` file.

Processes are found by name, so it doesn't matter which ini file was
used (`Rosetta.local.ini`) or whose home folder it's in; the script and
unit live in system folders, so a rename or move of the repo folder
can't break them.

## History - the July 2026 version on one Pi

One Pi got `/etc/systemd/system/reb-linuxcnc-shutdown.service` in July
2026, a symlink into the gitignored `scripts/` folder, so no other
machine had it. It found LinuxCNC with `pgrep -f "linuxcnc .*REB\.ini"`;
once the launcher began running `REB.local.ini`/`Rosetta.local.ini`
nothing matched, and every log line through 08 November 2026 reads
"linuxcnc not running, nothing to stop". `Rosetta_Add_Shutdown_Service.sh`
disables and removes that unit; the old `scripts/` folder can then be
deleted by hand.

## Differences from Chuck's plan

- Pids are joined onto one line (`pgrep -x ... | xargs`), so the log
  stays one line per step if more than one process matches; the
  "exited cleanly" line says after how many seconds.
- After its marker (`~/.config/Rosetta/shutdown-service-added`) is
  written, the install step still compares the repo's script and unit
  with the installed copies (`cmp`, no password) on every update and
  installs again when they differ - so a later change to the script
  reaches every machine without a new marker name. A machine whose
  owner removed the service (neither file installed) is left alone.
  `--force` installs regardless.
- `enable` then `start` instead of `enable --now` (same effect; a
  failure shows which half failed). Starting matters: a unit that never
  started is never stopped, so the first shutdown would skip it.
- Installer: added to Step 14 (Shut Down), so later steps keep their
  numbers.

## Checked so far

On a Mac with stand-in `linuxcnc`/`axis` programs: AXIS is signalled
first, the stand-in wrapper's cleanup runs and the script logs a clean
exit; with an AXIS that ignores SIGTERM it falls back to SIGKILL after
the wait. The install step with `sudo` stubbed: fresh install runs
install/daemon-reload/enable/start and writes the marker; marker with
nothing installed leaves it alone; `--force` installs again.

## How to test on a machine

1. Run `Rosetta_Setup/Rosetta_Add_Shutdown_Service.sh`. Then
   `systemctl status rosetta-linuxcnc-shutdown.service` should show
   `active (exited)`.
2. With Rosetta **closed**, `sudo reboot`. Afterwards
   `/var/log/rosetta-linuxcnc-shutdown.log` should end with "LinuxCNC
   not running, nothing to stop".
3. With Rosetta **open** (machine on, an axis enabled), `sudo reboot`.
   The log should show SIGTERM to AXIS, then to the wrapper, then
   "LinuxCNC exited cleanly", and **not** SIGKILL. Also check:
   - the shutdown didn't hang on the Plymouth screen;
   - `~/Documents/RosettaSet_v1.ini`'s modification time is from that
     shutdown (the shutdown save ran).
4. Repeat step 3 using the desktop's Log Out > Shut Down, and the Pi's
   power button.
5. Run `Rosetta_Install_Check.py`. The Shutdown service section should
   be OK.

## Things to watch

- **Race with the session.** The unit is ordered against
  `shutdown.target`, not the login session, so systemd may be
  signalling the session's processes at the same moment. In July the
  old script clearly reached a still-running LinuxCNC (its log showed
  30 s timeouts), so in practice it gets there first. If step 3 ever
  logs "LinuxCNC not running" while Rosetta was open, the ordering
  needs another look. The desktop's Log Out > Shut Down may end the
  Xfce session (and so AXIS) before systemd starts shutting down -
  step 4 will show whether the save still happens that way.
- **Motors left enabled.** This service makes LinuxCNC exit cleanly; it
  doesn't decide what the drives do afterwards. Once LinuxCNC exits the
  7i92's watchdog releases its outputs and only its weak pull-ups hold
  the ENA lines, which some DM542Ts read as enabled (tracker: "Drive
  enables on breakout-board builds", S/N 000 channels 00 and 01). No
  software can fix that; it needs the pull-up resistor proposed there.
