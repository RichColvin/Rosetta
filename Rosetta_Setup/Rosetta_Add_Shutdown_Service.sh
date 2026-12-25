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
#   Rosetta_Add_Shutdown_Service.sh
#
# Purpose:
#   Installs the service that stops LinuxCNC cleanly when Linux shuts
#   down or restarts while Rosetta is open: copies
#   rosetta-linuxcnc-shutdown.sh to /usr/local/sbin/ and
#   rosetta-linuxcnc-shutdown.service to /etc/systemd/system/ (both
#   root's, so no home-folder path and nothing a later move of the
#   repo folder can break), then enables and starts it - "--now"
#   matters: a unit that never started is never stopped, so the first
#   shutdown would skip it. See docs/shutdown.md.
#
#   Takes out the July 2026 hand-made reb-linuxcnc-shutdown.service
#   (one Pi only; it looks for REB.ini and no longer matches anything)
#   so the two don't both run.
#
#   Run by the installer (Step 14), and by
#   Rosetta_Setup/Rosetta_Update_Settings.py on every update
#   (ONE_TIME_STEPS) - which is how machines built before it get it;
#   it asks for the login's password (sudo). Writes
#   ~/.config/Rosetta/shutdown-service-added once done. After that it
#   only acts when the repo's script or unit differs from the
#   installed copy (an update changed them) - then it installs them
#   again; a machine whose owner removed the service is left alone.
#   --force installs regardless. Rosetta_Install_Check.py checks the
#   result.
#
# End User Customisation:
#   THE END USER OF THE ROSETTA SYSTEM SHOULD NOT MODIFY
#   THIS FILE.
#
#   Changes to this file are not supported by Colvin Tools nor
#   Brainwave Embedded.
#
# Version
#   1.0 - 04 December 2026
#
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.
#
# The MIT/X Consortium License applies - see LICENSE.
#######################################################################

SETUP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
MARKER="$HOME/.config/Rosetta/shutdown-service-added"
UNIT=rosetta-linuxcnc-shutdown.service
UNIT_FILE="/etc/systemd/system/$UNIT"
SCRIPT=/usr/local/sbin/rosetta-linuxcnc-shutdown.sh
OLD_UNIT=reb-linuxcnc-shutdown.service

if [ -f "$MARKER" ] && [ "$1" != "--force" ]; then
    if [ ! -e "$SCRIPT" ] && [ ! -e "$UNIT_FILE" ]; then
        echo "Shutdown service: removed on this machine - left as it is."
        exit 0
    fi
    if cmp -s "$SETUP_DIR/rosetta-linuxcnc-shutdown.sh" "$SCRIPT" &&
       cmp -s "$SETUP_DIR/$UNIT" "$UNIT_FILE"; then
        echo "Shutdown service: already installed on this machine."
        exit 0
    fi
    echo "Shutdown service: a newer version came with this update - installing it."
fi
mkdir -p "$(dirname "$MARKER")" || exit 1

if [ -e "/etc/systemd/system/$OLD_UNIT" ]; then
    echo "Shutdown service: taking out the old $OLD_UNIT."
    sudo systemctl disable --now "$OLD_UNIT" 2>/dev/null
    sudo rm -f "/etc/systemd/system/$OLD_UNIT"
fi

if sudo install -o root -g root -m 755 "$SETUP_DIR/rosetta-linuxcnc-shutdown.sh" "$SCRIPT" &&
   sudo install -o root -g root -m 644 "$SETUP_DIR/$UNIT" "$UNIT_FILE" &&
   sudo systemctl daemon-reload &&
   sudo systemctl enable "$UNIT" &&
   sudo systemctl start "$UNIT"; then
    echo "Shutdown service: installed - LinuxCNC is now stopped cleanly when the system shuts down."
    date '+%Y-%m-%d %H:%M' > "$MARKER"
else
    echo "Shutdown service: couldn't install - will try again next update."
fi
exit 0
