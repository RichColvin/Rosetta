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
#
# File:
#   Rosetta_Report_Version.py
#
# Purpose:
#   Run by Rosetta_Update_Settings.py on every update. Reports which Rosetta
#   O/S version this machine is running, so Colvin Tools can see who is
#   still using the system and what version they're on (useful if they
#   call for support).
#
#   Identified by this Pi's own hardware serial (HARDWARE_ID_PATHS
#   below) - unique with no coordination needed, so it's always
#   included and never collides, even for a self-built machine. The
#   friendly serial number an owner can set (Rosetta_Set_Serial_Number.sh,
#   ~/.config/Rosetta/serial - e.g. "4") is reported alongside it as a
#   label only, for talking to support; it does NOT need to be unique,
#   since the hardware ID is what actually identifies the machine.
#
#   POSTs the report as JSON to REPORT_URL
#   (https://rosetta.colvintools.com/Support/reb_report.php, a small PHP
#   script that appends each report to a log file server-side). Every
#   report is also always logged locally first
#   (~/.config/Rosetta/report_log.jsonl), regardless of whether the POST
#   succeeds, so nothing is lost if a machine is offline at update time
#   - send_report only ever sends the report built THIS run, though; it
#   doesn't replay older lines from the log if a previous send failed
#   (a possible later addition once we've seen how often that happens
#   in practice).
#
# End User Customisation:
#   THE END USER OF THE ROSETTA SYSTEM SHOULD NOT MODIFY
#   THIS FILE.
#
#   Changes to this file are not supported by Colvin Tools nor
#   Brainwave Embedded.
#
# Version
#   1.0 - 23 October 2026
#   1.1 - 23 October 2026 - REPORT_URL is live
#         (support.roseenginebutler.com/reb_report.php)
#   1.2 - 02 November 2026 - Rosetta: new REPORT_URL; reads the
#         "O/S ..." label with or without the old "REB " in front
#   1.3 - 04 November 2026 - REPORT_URL moved to rosetta.colvintools.com
#   1.4 - 13 November 2026 - reports the Pi's highest temperature and
#         undervoltage events since the last report
#   1.5 - 30 December 2026 - reports the microSD card's total writes and
#         recorded errors, with a level (ok / warning / alarm)
#
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.
#
# The MIT/X Consortium License applies - see LICENSE.
#######################################################################

import json
import os
import re
import time
import urllib.error
import urllib.request

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL_UI_PATH = os.path.join(REPO_DIR, "Rosetta_Display", "Rosetta_Panel_v1.ui")

SERIAL_PATH = os.path.expanduser("~/.config/Rosetta/serial")
REPORT_LOG_PATH = os.path.expanduser("~/.config/Rosetta/report_log.jsonl")

# Checked in order; the first that exists wins. Both are standard ways
# to read a Raspberry Pi's own unique board serial.
HARDWARE_ID_PATHS = (
    "/proc/cpuinfo",
    "/sys/firmware/devicetree/base/serial-number",
)

# The Pi's health since the last report (13 November 2026): the
# highest CPU temperature and any undervoltage events, kept by the main
# panel (Rosetta_main.py's "Pi temperature" section - path duplicated
# there). Sent with the report, then removed, so each report covers
# the time since the one before.
PI_HEALTH_PATH = os.path.expanduser("~/.config/Rosetta/pi_health.json")
PI_TEMP_PATH = "/sys/class/thermal/thermal_zone0/temp"

# The microSD card's health (30 December 2026). A card doesn't say how
# worn it is or which sectors are bad - its own controller hides both -
# so these are the figures Linux keeps in the card's file system: the
# total ever written to it, and the errors it has found on it. Both stay
# with the card through restarts, and start again when a card is
# re-imaged. The write limits are in whole-card rewrites (total written /
# the card's size): cautious, chosen by us - card makers rarely publish
# one. Any recorded error is an alarm.
CARD_REWRITES_WARNING = 100
CARD_REWRITES_ALARM = 300

REPORT_URL = "https://rosetta.colvintools.com/Support/reb_report.php"
REPORT_TIMEOUT_SECONDS = 10

# The label said "REB O/S ..." until the Rosetta rebranding (02 November
# 2026); either form is read.
VERSION_LABEL_PATTERN = re.compile(r">(?:REB )?O/S ([^<]+?) - ([^<]+?)</property>")


def read_hardware_id():
    try:
        with open("/proc/cpuinfo", "r") as f:
            for line in f:
                if line.startswith("Serial"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    try:
        with open("/sys/firmware/devicetree/base/serial-number", "rb") as f:
            return f.read().split(b"\x00", 1)[0].decode("ascii", "replace")
    except OSError:
        pass
    return None


def read_friendly_serial():
    try:
        with open(SERIAL_PATH, "r") as f:
            value = f.read().strip()
    except OSError:
        return None
    return value or None


def read_version():
    '''
    Pulls "1.0 beta 1" and "20 October 2026" out of the main panel's
    "O/S 1.0 Beta 1.2 - 26 October 2026" label (Rosetta_Panel_v1.ui) - the
    one CLAUDE.md's update procedure keeps current, so it's read here
    rather than kept as a separate copy that could drift.
    '''
    try:
        with open(PANEL_UI_PATH, "r") as f:
            text = f.read()
    except OSError:
        return None, None
    match = VERSION_LABEL_PATTERN.search(text)
    if not match:
        return None, None
    return match.group(1).strip(), match.group(2).strip()


def read_pi_health():
    '''
    The panel's record since the last report, as report fields (empty
    values when there's no record - LinuxCNC hasn't run since), plus
    the temperature now.
    '''
    try:
        with open(PI_HEALTH_PATH) as f:
            health = json.load(f)
        if not isinstance(health, dict):
            health = {}
    except (OSError, ValueError):
        health = {}
    try:
        with open(PI_TEMP_PATH) as f:
            now = round(int(f.read().strip()) / 1000.0, 1)
    except (OSError, ValueError):
        now = None
    return {
        "pi_temp_now_c": now,
        "pi_max_temp_c": health.get("max_temp_c"),
        "pi_max_temp_at": health.get("max_temp_at", ""),
        "pi_undervoltage_events": health.get("undervoltage_events", 0),
        "pi_undervoltage_last": health.get("undervoltage_last", ""),
        "pi_health_since": health.get("since", ""),
    }


def _read_number(path):
    try:
        with open(path) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def card_level(rewrites, errors):
    '''"ok", "warning" or "alarm"; "" when there are no figures.'''
    if errors or (rewrites is not None and rewrites >= CARD_REWRITES_ALARM):
        return "alarm"
    if rewrites is not None and rewrites >= CARD_REWRITES_WARNING:
        return "warning"
    if rewrites is None and errors is None:
        return ""
    return "ok"


def read_card_health():
    '''
    The figures for the card (or SSD) the system runs from, as report
    fields; None where Linux doesn't give one.
    '''
    device = os.stat("/").st_dev
    block = os.path.realpath("/sys/dev/block/%d:%d" % (os.major(device), os.minor(device)))
    ext4 = os.path.join("/sys/fs/ext4", os.path.basename(block))
    disk = os.path.dirname(block) if os.path.exists(os.path.join(block, "partition")) else block
    sectors = _read_number(os.path.join(disk, "size"))
    written_kb = _read_number(os.path.join(ext4, "lifetime_write_kbytes"))
    errors = _read_number(os.path.join(ext4, "errors_count"))
    last = _read_number(os.path.join(ext4, "last_error_time"))
    size_gb = round(sectors * 512 / 1e9, 1) if sectors else None
    written_gb = round(written_kb * 1024 / 1e9, 1) if written_kb is not None else None
    rewrites = round(written_gb / size_gb, 1) if size_gb and written_gb is not None else None
    return {
        "card_written_gb": written_gb,
        "card_size_gb": size_gb,
        "card_rewrites": rewrites,
        "card_errors": errors,
        "card_last_error_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(last)) if last else "",
        "card_level": card_level(rewrites, errors),
    }


def print_card_health(report):
    '''Tells whoever is running the update when the card needs attention.'''
    if report["card_level"] not in ("warning", "alarm"):
        return
    print("")
    if report["card_errors"]:
        print("*** THIS MACHINE'S microSD CARD HAS ERRORS ***")
        print("Linux has recorded " + str(report["card_errors"]) + " error(s) on it, the last on "
              + (report["card_last_error_at"] or "an unknown date") + ".")
        print("Back up to USB now (Applications > Rosetta), then contact support.")
    else:
        print("*** THIS MACHINE'S microSD CARD HAS HAD A LOT OF USE ***")
        print("The whole card has been rewritten about " + str(report["card_rewrites"]) + " times.")
        print("Back up to USB, and plan to replace the card.")
    print("")


def clear_pi_health():
    try:
        os.remove(PI_HEALTH_PATH)
    except FileNotFoundError:
        pass
    except OSError as e:
        print("WARNING: could not clear " + PI_HEALTH_PATH + ": " + str(e))


def build_report():
    version, version_date = read_version()
    report = {
        "hardware_id": read_hardware_id(),
        "serial_number": read_friendly_serial(),
        "version": version,
        "version_date": version_date,
        "reported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    report.update(read_pi_health())
    report.update(read_card_health())
    return report


def send_report(report):
    '''
    Logs the report locally first (so it's never lost even if the POST
    below fails or there's no network), then POSTs it to REPORT_URL.
    A failed POST only warns - it must never stop the rest of the
    update.
    '''
    os.makedirs(os.path.dirname(REPORT_LOG_PATH), exist_ok=True)
    with open(REPORT_LOG_PATH, "a") as f:
        f.write(json.dumps(report) + "\n")
    print("Version report logged to " + REPORT_LOG_PATH + ": " + json.dumps(report))

    if not REPORT_URL:
        return
    request = urllib.request.Request(
        REPORT_URL, data=json.dumps(report).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=REPORT_TIMEOUT_SECONDS) as response:
            print("Version report sent to " + REPORT_URL + " (" + str(response.status) + ")")
    except (urllib.error.URLError, OSError) as e:
        print("WARNING: could not send version report to " + REPORT_URL + ": " + str(e))


def report_version():
    try:
        report = build_report()
        send_report(report)
        print_card_health(report)
        # Logged locally by send_report whether or not it reached the
        # server, so the record can start afresh.
        clear_pi_health()
        return 0
    except OSError as e:
        print("WARNING: could not report this machine's version: " + str(e))
        return 1


if __name__ == "__main__":
    import sys
    sys.exit(report_version())
