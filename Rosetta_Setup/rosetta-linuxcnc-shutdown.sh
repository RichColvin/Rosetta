#!/bin/bash
#######################################################################
#   RRRRRR    OOOOOO   SSSSSS  EEEEEEEE TTTTTTTT TTTTTTTT    AA       #
#   RR   RR  OO    OO SS       EE          TT       TT      AAAA      #
#   RR   RR  OO    OO SS       EE          TT       TT     AA  AA     #
#   RRRRRR   OO    OO  SSSSSS  EEEEEE      TT       TT    AA    AA    #
#   RR   RR  OO    OO       SS EE          TT       TT    AAAAAAAA    #
#   RR   RR  OO    OO       SS EE          TT       TT    AA    AA    #
#   RR    RR  OOOOOO   SSSSSS  EEEEEEEE    TT       TT    AA    AA    #
#                                                                     #
#                         Rosetta                                     #
#######################################################################
#
# LinuxCNC configuration for use with a Rose Engine
#
# File:
#   rosetta-linuxcnc-shutdown.sh
#
# Purpose:
#   Stops LinuxCNC cleanly when Linux shuts down or restarts while
#   Rosetta is still open (the desktop's own Log Out > Shut Down,
#   "sudo reboot", the Pi's power button). Without it systemd sends
#   SIGTERM to every process at once, so Rosetta_Shutdown.hal - the
#   shutdown save of ~/Documents/RosettaSet_v1.ini - can be skipped or
#   cut off, and the shutdown can hang on the leftover HAL threads.
#   Rosetta's own Shut Down launcher won't power off while Rosetta is
#   open, so this covers every other way down.
#
#   Run as root by rosetta-linuxcnc-shutdown.service (its ExecStop),
#   from a copy in /usr/local/sbin/ that
#   Rosetta_Add_Shutdown_Service.sh installs - never from the repo.
#   Logs to /var/log/rosetta-linuxcnc-shutdown.log. See
#   docs/shutdown.md.
#
#   AXIS is signalled first: the linuxcnc wrapper is a bash script
#   whose SIGTERM trap waits until its foreground child (AXIS) exits,
#   so signalling only the wrapper does nothing until it times out.
#   Once AXIS exits the wrapper runs its normal Cleanup, including
#   [HAL]SHUTDOWN. Processes are found by name (linuxcnc, axis), so it
#   doesn't matter which ini file or home folder was used.
#
# End User Customisation:
#   THE END USER OF THE ROSETTA SYSTEM SHOULD NOT MODIFY
#   THIS FILE.
#
#   Changes to this file are not supported by Colvin Tools nor
#   Brainwave Embedded.
#
# Version
#   1.0 - 04 December 2026 - from Chuck's plan (docs/shutdown.md),
#         replacing the July 2026 hand-made reb-linuxcnc-shutdown.sh
#         on one Pi, which looked for REB.ini and no longer matched
#
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.
#
# The MIT/X Consortium License applies - see LICENSE.
#######################################################################

LOG=/var/log/rosetta-linuxcnc-shutdown.log
WAIT_SECONDS=30

WRAPPER_PID=$(pgrep -x linuxcnc | xargs)

if [ -z "$WRAPPER_PID" ]; then
    echo "$(date): LinuxCNC not running, nothing to stop" >> "$LOG"
    exit 0
fi

# The wrapper defers its SIGTERM trap while AXIS runs in the
# foreground, so AXIS has to be told first.
GUI_PID=$(pgrep -x axis | xargs)
if [ -n "$GUI_PID" ]; then
    echo "$(date): sending SIGTERM to AXIS (pid $GUI_PID)" >> "$LOG"
    kill -TERM $GUI_PID
else
    echo "$(date): AXIS not found, signalling the wrapper only" >> "$LOG"
fi

echo "$(date): sending SIGTERM to the linuxcnc wrapper (pid $WRAPPER_PID)" >> "$LOG"
kill -TERM $WRAPPER_PID

# Wait for a clean exit (Rosetta_Shutdown.hal, the shutdown save, HAL
# teardown) rather than let the shutdown carry on underneath it.
# The pids are left unquoted on purpose: if pgrep ever returns more
# than one, each is signalled.
for i in $(seq 1 $WAIT_SECONDS); do
    if ! pgrep -x linuxcnc > /dev/null; then
        echo "$(date): LinuxCNC exited cleanly after ${i} s" >> "$LOG"
        exit 0
    fi
    sleep 1
done

echo "$(date): LinuxCNC did not exit after $WAIT_SECONDS s, sending SIGKILL" >> "$LOG"
kill -KILL $GUI_PID $WRAPPER_PID 2>/dev/null
exit 0
