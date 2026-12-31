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
#   Rosetta_Add_Support_Manual.sh
#
# Purpose:
#   Puts the Rosetta Support Manual on this machine, to read without
#   the Internet, and adds it to the Applications menu's Rosetta
#   submenu - not to the desktop (Rich, 31 December 2026).
#
#   Unlike the User Manual and G-code Library, the Support Manual isn't
#   part of this repo: it has its own, RichColvin/RosettaSupportManual
#   (public, so no sign-in is needed). A copy of its main branch is
#   kept in ~/.local/share/Rosetta/SupportManual, with a link to it at
#   Rosetta_Support_Manual in this repo's folder (not tracked by git) -
#   beside Rosetta_User_Manual, as on the website, since its pages link
#   to the User Manual as ../Rosetta_User_Manual/.
#
#   Run by the installer (Step 16) and by
#   Rosetta_Setup/Rosetta_Update_Settings.py on every update
#   (ONE_TIME_STEPS). The copy is brought up to date every time; it is
#   replaced by what's on GitHub, so never edit it. Without the
#   Internet the copy already here stays as it is. The menu entry is
#   added once: ~/.config/Rosetta/support-manual-added is written then,
#   so an owner who removes the entry doesn't get it back. --force adds
#   it again.
#
# End User Customisation:
#   THE END USER OF THE ROSETTA SYSTEM SHOULD NOT MODIFY
#   THIS FILE.
#
#   Changes to this file are not supported by Colvin Tools nor
#   Brainwave Embedded.
#
# Version
#   1.0 - 31 December 2026
#
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.
#
# The MIT/X Consortium License applies - see LICENSE.
#######################################################################

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
SOURCE="https://github.com/RichColvin/RosettaSupportManual"
BRANCH="main"
COPY="$HOME/.local/share/Rosetta/SupportManual"
LINK="$REPO_DIR/Rosetta_Support_Manual"
MARKER="$HOME/.config/Rosetta/support-manual-added"
APPS_DIR="$HOME/.local/share/applications"
ENTRY="rosetta-support-manual.desktop"
MENU="$HOME/.config/menus/xfce-applications.menu"
NETWORK_SECONDS=300     # give up on a stalled download after this

export GIT_TERMINAL_PROMPT=0    # never stop to ask for a sign-in

# --- The copy of the manual ---
updated=false
if [ -d "$COPY/.git" ]; then
    timeout "$NETWORK_SECONDS" git -C "$COPY" fetch -q --depth 1 "$SOURCE" "$BRANCH" \
        && git -C "$COPY" reset -q --hard FETCH_HEAD && updated=true
fi
if [ ! -f "$COPY/Rosetta_Support_Manual/index.html" ]; then
    # None yet (or a damaged one): fetch it whole, beside the final
    # place, so a download cut off part way is never taken for a copy.
    mkdir -p "$(dirname "$COPY")" || exit 1
    rm -rf "$COPY.new"
    if timeout "$NETWORK_SECONDS" git clone -q --depth 1 --branch "$BRANCH" "$SOURCE" "$COPY.new" \
       && [ -f "$COPY.new/Rosetta_Support_Manual/index.html" ]; then
        rm -rf "$COPY" && mv "$COPY.new" "$COPY" && updated=true
    fi
    rm -rf "$COPY.new"
fi
if [ ! -f "$COPY/Rosetta_Support_Manual/index.html" ]; then
    echo "Support Manual: couldn't be fetched from GitHub - will try again on the next update."
    exit 0
fi
if [ "$updated" = true ]; then
    echo "Support Manual: this machine's copy is up to date."
else
    echo "Support Manual: couldn't check GitHub for changes - keeping the copy already here."
fi

# --- The link beside the User Manual ---
if [ -L "$LINK" ] || [ ! -e "$LINK" ]; then
    ln -sfn "$COPY/Rosetta_Support_Manual" "$LINK" || exit 1
fi

if [ -f "$MARKER" ] && [ "$1" != "--force" ]; then
    exit 0
fi

# --- Applications menu entry ---
mkdir -p "$APPS_DIR" "$(dirname "$MARKER")" || exit 1
cat > "$APPS_DIR/$ENTRY" <<DESKTOP_ENTRY || exit 1
[Desktop Entry]
Version=1.1
Type=Application
Name=Rosetta Support Manual
Comment=The Rosetta Support Manual - building, installing and diagnosing (works without the Internet)
Icon=$REPO_DIR/Rosetta_Setup/Images/Rosetta_Support_Manual.png
Exec=xdg-open $LINK/index.html
Terminal=false
Categories=X-XFCE;menulibre-rose-engine-butler;
DESKTOP_ENTRY

# --- List it in the Rosetta submenu ---
python3 - "$MENU" "$ENTRY" <<'ADD_TO_MENU'
import re, shutil, sys
path, entry = sys.argv[1:]
try:
    text = open(path).read()
except OSError:
    print("Support Manual: no " + path + " - Rosetta submenu not found.")
    sys.exit(2)
block = re.search(r"<Menu>\s*<Name>menulibre-(?:rose-engine-butler|rosetta)</Name>.*?</Menu>", text, re.S)
if not block:
    print("Support Manual: the Rosetta submenu isn't in " + path + ".")
    sys.exit(2)
if entry in block.group(0):
    sys.exit(0)
last = block.group(0).rfind("</Include>")
if last < 0:
    print("Support Manual: the Rosetta submenu has no entries to add beside.")
    sys.exit(2)
cut = block.start() + last + len("</Include>")
line_start = text.rfind("\n", 0, text.rfind("<Include>", 0, cut)) + 1
indent = text[line_start:text.find("<Include>", line_start)]
addition = "\n%s<Include>\n%s\t<Filename>%s</Filename>\n%s</Include>" % (indent, indent, entry, indent)
shutil.copy2(path, path + ".before-support-manual")
open(path, "w").write(text[:cut] + addition + text[cut:])
ADD_TO_MENU
if [ $? != 0 ]; then
    echo "Support Manual: menu entry written, but not listed in the Rosetta submenu - will try again next update."
else
    echo "Support Manual: added to Applications > Rosetta."
    date '+%Y-%m-%d %H:%M' > "$MARKER"
fi
exit 0
