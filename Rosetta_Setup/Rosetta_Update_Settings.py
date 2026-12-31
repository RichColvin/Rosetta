#!/usr/bin/env python3
#######################################################################
#   RRRRRR    OOOOOO   SSSSSS  EEEEEEEE TTTTTTTT TTTTTTTT    AA       #
#   RR   RR  OO    OO SS       EE          TT       TT      AAAA      #
#   RR   RR  OO    OO SS       EE          TT       TT     AA  AA     #
#   RRRRRR   OO    OO  SSSSSS  EEEEEE      TT       TT    AA    AA    #
#   RR   RR  OO    OO       SS EE          TT       TT    AAAAAAAA    #
#   RR   RR  OO    OO       SS EE          TT       TT    AA    AA    #
#   RR    RR  OOOOOO   SSSSSS  EEEEEEEE    TT       TT    AA    AA    #
#                                                                     #
# Rosetta                                                             #
#######################################################################
#                                                                     #
# File:                                                               #
#   Rosetta_Update_Settings.py                                        #
#                                                                     #
# Purpose:                                                            #
#   Run by Rosetta_Update.sh after the latest files have been pulled  #
#   from GitHub. Adds to this machine's settings file                 #
#   (~/Documents/RosettaSet_v1.ini) any setting that the              #
#   shipped starting file (Rosetta_Setup/RosettaSet_v1.ini) has but   #
#   this machine's file doesn't - so a new feature's settings appear  #
#   in the file with sensible starting values. It never changes or    #
#   removes a value that is already there.                            #
#                                                                     #
#   This relies on Rosetta_Setup/RosettaSet_v1.ini always holding     #
#   every setting the programs use, with its starting value - keep it #
#   up to date whenever a new setting is added.                       #
#                                                                     #
#   Also gives each axis its own Max Speed / Max Acceleration / PID   #
#   Max Output (and each spindle its Indexing Max Output) the first   #
#   time, worked out from Rosetta.ini and the machine's own stepgen   #
#   values (see fill_speed_limits) - raising a stepgen Max Vel / Max  #
#   Accel only if it's now too low, the one case where an existing    #
#   value is changed.                                                 #
#                                                                     #
#   Then runs the one-time machine steps in ONE_TIME_STEPS (see       #
#   run_one_time_steps). They're here, not in Rosetta_Update.sh,      #
#   because this program is started fresh after the pull, while the   #
#   copy of Rosetta_Update.sh already running keeps its old steps     #
#   until the next update.                                            #
#                                                                     #
#   Finally calls Rosetta_Report_Version.report_version() - unlike    #
#   the one-time steps, this runs every update (see that file's       #
#   header).                                                          #
#                                                                     #
# Version                                                             #
#   1.0 - 03 October 2026                                             #
#   1.1 - 07 October 2026 - raise too-low stepgen Max Accel           #
#   1.2 - 08 October 2026 - fill in each axis's speed limits, which   #
#         moved from Rosetta.ini to Rosetta Settings (replaces 1.1's  #
#         rule)                                                       #
#   1.3 - 20 October 2026 - runs one-time machine steps (folder       #
#         shortcuts)                                                  #
#   1.4 - 23 October 2026 - runs the serial number one-time step, and #
#         reports this machine's version every update                 #
#   1.5 - 02 November 2026 - renamed from REB_Update_Settings.py;     #
#         ends with Rosetta_Renaming.finish (moves an older machine   #
#         over to the Rosetta names)                                  #
#   1.6 - 08 November 2026 - spindles still on the old indexing PID   #
#         (I 1, D 1.2) get I 0 and D 0                                #
#   1.7 - 09 November 2026 - removes old keys nothing reads           #
#         (channel_types, signal_tower_active_low, spindles' pid_vel) #
#   1.8 - 15 November 2026 - runs the Rosette Designer menu entry     #
#         one-time step                                               #
#   1.9 - 16 November 2026 - refreshes the installer's copy of the    #
#         update script in the home folder (~/Rosetta_Update.sh),     #
#         which git pull never changes                                #
#   1.10 - 17 November 2026 - runs the Shut Down one-time step (menu  #
#         entry and bottom-bar launcher)                              #
#   1.11 - 17 November 2026 - runs the Geometric Chuck Designer menu  #
#         entry one-time step                                         #
#   1.12 - 17 November 2026 - takes Backup and Update off the desktop #
#         (one-time step; they stay in the menu)                      #
#   1.13 - 21 November 2026 - adds the offline User Manual and Gcode  #
#         Library icons (desktop and menu; one-time step)             #
#   1.14 - 22 November 2026 - offers once to name the computer after  #
#         its serial number, e.g. rosetta-003 (one-time step)         #
#   1.15 - 24 November 2026 - sets up the Rosetta submenu and desktop #
#         icons where none were made by hand (one-time step)          #
#   1.16 - 24 November 2026 - schedules the weekly virus scan where   #
#         none was added by hand (one-time step)                      #
#   1.17 - 26 November 2026 - gives each axis the scale calculator's  #
#         settings, at 6,400 pulses per turn                          #
#   1.18 - 26 November 2026 - converts the calculator's lead_inch to  #
#         lead + lead_unit                                            #
#   1.19 - 04 December 2026 - installs the service that stops         #
#         LinuxCNC cleanly at shutdown (one-time step)                #
#   1.20 - 30 December 2026 - waits for the card when adding notes    #
#   1.21 - 31 December 2026 - fetches the Support Manual and adds it  #
#         to the menu (its copy is refreshed every update)            #
#   1.22 - 31 December 2026 - a tower set up before the relay choice  #
#         keeps its relays active low                                 #
#                                                                     #
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.        #
#                                                                     #
# The MIT/X Consortium License applies - see LICENSE.                 #
#######################################################################

import json
import os
import shutil
import subprocess
import sys
import time

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROSETTA_INI_PATH = os.path.join(REPO_DIR, "Rosetta.ini")
sys.path.insert(0, os.path.join(REPO_DIR, "Rosetta_Display"))
import rosetta_settings_io
import Rosetta_Report_Version
import Rosetta_Renaming

SEED_PATH = os.path.join(REPO_DIR, "Rosetta_Setup", "RosettaSet_v1.ini")
# One-time steps for machines built before a feature the installer now
# sets up. Each script decides for itself whether it has already run.
ONE_TIME_STEPS = (
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Add_Shortcuts.sh"),       # 20 October 2026
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Set_Serial_Number.sh"),   # 23 October 2026
    # Right after the serial number, which it names the computer from.
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Set_Machine_Name.sh"),    # 22 November 2026
    # before the steps that add to the Rosetta submenu it makes
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Add_Menu_And_Desktop.sh"),   # 24 November 2026
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Add_Rosette_Designer.sh"),  # 15 November 2026
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Add_Shut_Down.sh"),          # 17 November 2026
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Add_GeoChuck_Designer.sh"),  # 17 November 2026
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Remove_Desktop_Icons.sh"),   # 17 November 2026
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Add_Manuals.sh"),            # 21 November 2026
    # also brings the manual's copy up to date, every update
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Add_Support_Manual.sh"),     # 31 December 2026
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Add_Virus_Scan.sh"),         # 24 November 2026
    os.path.join(REPO_DIR, "Rosetta_Setup", "Rosetta_Add_Shutdown_Service.sh"),   # 04 December 2026
)
SETTINGS_PATH = rosetta_settings_io.SETTINGS_PATH

# Settings whose value is one whole choice, not a set of independent
# entries - if this machine has the key at all, it's left exactly as it
# is. Filling in single entries could break it: e.g. adding a missing
# channel from the starting file to channel_assignments can put the
# same axis on two channels, which makes every program ignore the whole
# assignment and fall back to the defaults.
WHOLE_VALUE_KEYS = ("channel_assignments", "limit_switches", "device_names")


def add_missing(user, seed, path=""):
    '''
    Copies into user every key seed has that user doesn't, recursing
    into dictionaries both have (e.g. each axis's settings), and returns
    the list of what was added. Existing values - including lists and
    WHOLE_VALUE_KEYS - are never changed.
    '''
    added = []
    for key, seed_value in seed.items():
        where = path + "/" + key if path else key
        if key not in user:
            user[key] = json.loads(json.dumps(seed_value))
            added.append(where)
        elif (isinstance(user[key], dict) and isinstance(seed_value, dict)
              and not (path == "" and key in WHOLE_VALUE_KEYS)):
            added += add_missing(user[key], seed_value, where)
    return added


# Each axis's stepgen ceiling (its saved "max_accel", which Rosetta.hal sets
# as the stepgen's maxaccel at startup, overriding Rosetta.ini's
# STEPGEN_MAXACCEL) must stay above the trajectory planner's limit
# (Rosetta.ini's MAX_ACCELERATION) or the stepgen can't keep up and the axis
# trips a following error on its first quick move. Rosetta.ini keeps a
# 1.5-2x margin; below 1.5x counts as too low.
AXIS_LETTERS = ("X", "Z", "B", "A", "C", "U", "V", "W")


def read_axis_planner(path=ROSETTA_INI_PATH):
    '''
    Returns {letter: (MAX_VELOCITY, MAX_ACCELERATION)} from each
    [AXIS_<letter>] section of Rosetta.ini - the starting point for an axis
    that has no Max Speed / Max Acceleration of its own yet.
    '''
    found = {}
    letter = None
    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if line.startswith("["):
                letter = line[6:-1] if line.startswith("[AXIS_") and line[6:-1] in AXIS_LETTERS else None
                if letter:
                    found[letter] = {}
                continue
            if letter is None or "=" not in line or line.startswith("#"):
                continue
            key, value = (part.strip() for part in line.split("=", 1))
            if key in ("MAX_VELOCITY", "MAX_ACCELERATION") and key not in found[letter]:
                try:
                    found[letter][key] = float(value)
                except ValueError:
                    pass
    return {k: (v["MAX_VELOCITY"], v["MAX_ACCELERATION"])
            for k, v in found.items() if len(v) == 2}


def fill_speed_limits(user, planner):
    '''
    Gives every axis that doesn't have one yet its Max Speed, Max
    Acceleration and PID Max Output, and every spindle its Indexing Max
    Output (rosetta_settings_io.fill_missing_limits). Must run before
    add_missing, so these come from this machine's own values rather
    than the starting file's. Returns a list of what was set or raised.
    '''
    changed = []
    system = user.get("measurement_system", "Imperial")
    for axis_id, entry in sorted(user.get("axes", {}).items()):
        if not isinstance(entry, dict):
            continue
        if axis_id in rosetta_settings_io.SPINDLE_IDS:
            notes = rosetta_settings_io.fill_missing_limits(axis_id, entry)
        elif axis_id in planner:
            notes = rosetta_settings_io.fill_missing_limits(axis_id, entry, planner[axis_id], system)
        else:
            continue
        changed += [axis_id + " " + note for note in notes]
    return changed


def fill_calculator(user):
    '''
    Gives every axis without them the scale calculator's settings
    (rosetta_settings_io.fill_missing_calculator) - 6,400 pulses per
    turn, what this machine's drives were set to before the calculator
    existed, rather than the starting file's 1,600 for new machines -
    and turns an old lead_inch into lead + lead_unit.
    Must run before add_missing. Returns a list of what was set.
    '''
    changed = []
    for axis_id, entry in sorted(user.get("axes", {}).items()):
        if isinstance(entry, dict) and axis_id in rosetta_settings_io.AXIS_IDS:
            changed += [axis_id + " " + note
                        for note in rosetta_settings_io.fill_missing_calculator(axis_id, entry)]
    return changed


def fix_spindle_index_pid(user):
    '''
    Gives each spindle whose indexing PID still has the old starting
    gains (P 2, I 1, D 1.2 - rosetta_settings_io.OLD_SPINDLE_PID_POS) the
    new ones, I 0 and D 0 (08 November 2026: the old ones overshot and
    crept back, so an index finished on screen seconds after the spindle
    stopped). A machine whose owner has tuned them is left alone. Returns
    a list of what was changed.
    '''
    changed = []
    old = rosetta_settings_io.OLD_SPINDLE_PID_POS
    for axis_id in rosetta_settings_io.SPINDLE_IDS:
        pid = user.get("axes", {}).get(axis_id, {}).get("pid_pos")
        if not isinstance(pid, dict):
            continue
        try:
            if all(float(pid.get(k)) == v for k, v in old.items()):
                pid["I"] = 0.0
                pid["D"] = 0.0
                changed.append(axis_id + " indexing PID: I 1 -> 0, D 1.2 -> 0")
        except (TypeError, ValueError):
            continue
    return changed


# Keys nothing reads any more (09 November 2026, tracker "Old keys in
# settings files"): top-level ones, and ones inside a spindle's axes
# entry.
OLD_TOP_LEVEL_KEYS = (
    "channel_types",            # Type choice, retired 4 September 2026
    "signal_tower_active_low",  # relay polarity checkbox, removed 11 October 2026
)
OLD_SPINDLE_KEYS = (
    "pid_vel",                  # spindle velocity PID, removed 08 October 2026
)


def remove_old_keys(user):
    '''
    Takes out of the machine's settings the keys left behind by
    features since removed (OLD_TOP_LEVEL_KEYS, OLD_SPINDLE_KEYS) -
    nothing reads them, they only clutter the file. Exported files are
    left alone: Import already ignores these keys. Returns a list of
    what was removed.
    '''
    removed = []
    for key in OLD_TOP_LEVEL_KEYS:
        if key in user:
            del user[key]
            removed.append(key)
    for axis_id in rosetta_settings_io.SPINDLE_IDS:
        entry = user.get("axes", {}).get(axis_id)
        if not isinstance(entry, dict):
            continue
        for key in OLD_SPINDLE_KEYS:
            if key in entry:
                del entry[key]
                removed.append(axis_id + " " + key)
    return removed


def add_notes_to_other_files(main_path):
    '''
    Gives every other Rosetta settings or export file in the
    settings folder (~/Documents) the explanatory notes - "Save All
    Settings As..." copies and "Save Subset" exports saved before the
    notes existed. Only *.ini files that read as a settings/export file
    (a JSON object with "axes") are touched, and only if the notes are
    missing; the settings themselves are written back unchanged, checked
    before the file is replaced. Backups (*.ini.bak-...) don't end in
    .ini, so they're left alone. A RosettaSet file that can't be read is
    reported and left as it is.
    '''
    folder = os.path.dirname(main_path)
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return
    for name in names:
        path = os.path.join(folder, name)
        if not name.endswith(".ini") or os.path.abspath(path) == os.path.abspath(main_path):
            continue
        try:
            with open(path, "r") as f:
                raw = f.read()
            data = rosetta_settings_io.parse_settings_text(raw)
        except (OSError, ValueError, UnicodeDecodeError) as e:
            if "RosettaSet" in name:
                print("NOTE: " + name + " could not be read (" + str(e).split(":")[0]
                      + ") - left as it is.")
            continue
        if not isinstance(data, dict) or "axes" not in data:
            continue
        new = rosetta_settings_io.settings_text(data)
        if new == raw or rosetta_settings_io.SETTINGS_HEADER in raw or rosetta_settings_io.EXPORT_HEADER in raw:
            continue
        tmp_path = path + ".tmp"
        try:
            with open(tmp_path, "w") as f:
                f.write(new)
                rosetta_settings_io.sync_file(f)
            with open(tmp_path, "r") as f:
                if rosetta_settings_io.parse_settings_text(f.read()) != data:
                    raise ValueError("settings changed on rewrite")
            rosetta_settings_io.replace_file(tmp_path, path)
            print("Added the explanatory notes to " + name)
        except (OSError, ValueError) as e:
            print("NOTE: could not add notes to " + name + " (" + str(e) + ") - left as it is.")
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def run_one_time_steps():
    '''
    Runs each ONE_TIME_STEPS script. A failure is reported but doesn't
    stop the update.
    '''
    for script in ONE_TIME_STEPS:
        sys.stdout.flush()      # keep this program's messages in order
        try:
            if subprocess.call([script]) != 0:
                print("WARNING: " + os.path.basename(script) + " reported a problem - see above.")
        except OSError as e:
            print("WARNING: could not run " + os.path.basename(script) + ": " + str(e))


def main():
    result = update_settings()
    # Before the version report below, so it carries the new serial
    # prefix (REB003 -> Rosetta003); finish() at the end checks again.
    Rosetta_Renaming.serial_prefix()
    run_one_time_steps()
    # Runs every update (not a one-time step) - after the serial-number
    # step above, so a number set just now is included in this report.
    Rosetta_Report_Version.report_version()
    refresh_home_update_copy()
    # Last: a machine built before the Rosetta renaming (02 November
    # 2026) is moved over to the new names - this renames the repo
    # folder itself, so nothing after it may use REPO_DIR.
    Rosetta_Renaming.finish(REPO_DIR)
    return result


# The installer copies Rosetta_Update.sh into the home folder, and a
# launcher may run that copy - which git pull never changes, so it would
# keep its old steps for ever (e.g. the check that Rosetta's programs
# are closed, 16 November 2026). Brought up to date every update.
HOME_UPDATE_COPY = os.path.expanduser("~/Rosetta_Update.sh")


def refresh_home_update_copy():
    '''
    Makes ~/Rosetta_Update.sh the same as the repo's, if it is a plain
    file (not a link or missing) and differs. It may be the script
    running right now: bash reads a script as it goes, so it's replaced
    by renaming a new file over it (the running copy keeps the old file)
    rather than written in place.
    '''
    source = os.path.join(REPO_DIR, "Rosetta_Update.sh")
    target = HOME_UPDATE_COPY
    if not os.path.isfile(target) or os.path.islink(target) or not os.path.isfile(source):
        return
    try:
        with open(source, "rb") as f:
            new = f.read()
        with open(target, "rb") as f:
            if f.read() == new:
                return
        temp = target + ".new"
        with open(temp, "wb") as f:
            f.write(new)
        os.chmod(temp, 0o755)
        os.replace(temp, target)
        print("Brought " + target + " up to date")
    except OSError as e:
        print("WARNING: could not bring " + target + " up to date: " + str(e))


def update_settings():
    print("Checking " + SETTINGS_PATH + " for new settings")

    try:
        with open(SEED_PATH, "r") as f:
            seed = rosetta_settings_io.parse_settings_text(f.read())
    except (OSError, ValueError) as e:
        print("ERROR: could not read " + SEED_PATH + ": " + str(e))
        return 1

    if not os.path.exists(SETTINGS_PATH):
        os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
        shutil.copyfile(SEED_PATH, SETTINGS_PATH)
        print("No settings file yet - copied the starting settings into place.")
        return 0

    with open(SETTINGS_PATH, "r") as f:
        raw = f.read()
    if raw.lstrip().startswith(("<?xml", "<settings")):
        # Old XML format: let the normal reader convert it (it backs up
        # the original first and writes the JSON version), then carry on.
        rosetta_settings_io.load_settings()
        with open(SETTINGS_PATH, "r") as f:
            raw = f.read()
    try:
        user = rosetta_settings_io.parse_settings_text(raw)
    except ValueError as e:
        # Never replace a file we can't read - it may hold the only copy
        # of this machine's calibration.
        print("ERROR: " + SETTINGS_PATH + " could not be read (" + str(e) + ") - left unchanged.")
        return 1
    if not isinstance(user, dict):
        print("ERROR: " + SETTINGS_PATH + " is not a settings file - left unchanged.")
        return 1

    try:
        raised = fill_speed_limits(user, read_axis_planner())
    except OSError as e:
        print("WARNING: could not read " + ROSETTA_INI_PATH + " (" + str(e) + ") - speed limits not filled in.")
        raised = []
    raised += fill_calculator(user)
    raised += fix_spindle_index_pid(user)
    removed = remove_old_keys(user)
    # Before add_missing, which would give a tower already working as
    # active low the starting file's "high" and reverse it.
    tower_kept_low = False
    if "signal_tower_relays" not in user and user.get("signal_tower") is True:
        user["signal_tower_relays"] = rosetta_settings_io.signal_tower_relays(user)
        tower_kept_low = True
    added = add_missing(user, seed)
    # A file from before the explanatory notes (08 October 2026 and
    # earlier) gets them now, rather than at the next program save.
    needs_notes = rosetta_settings_io.SETTINGS_HEADER not in raw
    add_notes_to_other_files(SETTINGS_PATH)
    if not added and not raised and not removed and not needs_notes and not tower_kept_low:
        print("Settings file is up to date - nothing to add.")
        return 0

    backup = SETTINGS_PATH + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(SETTINGS_PATH, backup)
    rosetta_settings_io.save_settings(user, SETTINGS_PATH)
    if added:
        print("Added %d new setting(s), using the starting values:" % len(added))
        for where in added:
            print("    " + where)
    if raised:
        print("Set up or changed %d tuning value(s) (see Rosetta Settings):" % len(raised))
        for what in raised:
            print("    " + what)
    if removed:
        print("Removed %d old setting(s) nothing uses any more:" % len(removed))
        for what in removed:
            print("    " + what)
    if tower_kept_low:
        print("Signal tower: relays kept as active low, as they were. If this machine has the")
        print("Rosetta PCB, change them to active high in Rosetta Settings.")
    if needs_notes:
        print("Added the notes explaining what the settings file is.")
    print("Previous settings file saved as " + backup)
    return 0


if __name__ == "__main__":
    sys.exit(main())
