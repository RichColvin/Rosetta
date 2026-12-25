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
#   Rosetta_Card_Ready.py
#
# Purpose:
#   Run from Rosetta.local.hal just before `loadrt hm2_eth` (the
#   generator, Rosetta_Generate_Local_Ini.py's _card_setup_hal, puts the
#   line there):
#       loadusr -w python3 Rosetta_Setup/Rosetta_Card_Ready.py <ip> [<ip>]
#   Waits until every card both answers a ping and has a complete entry
#   in the Pi's ARP table (its network hardware address is known), then
#   a moment longer, then exits 0 so hm2_eth loads.
#
#   Why: on 03 December 2026 S/N 000 was restarted straight after
#   Rosetta closed and hm2_eth failed with "Could not retrieve hardware
#   address (MAC) of 10.10.10.10: Resource temporarily unavailable",
#   though the generator's wait_for_cards had just seen the card answer
#   and it answered again moments later. hm2_eth only tries for a short
#   time to learn the card's hardware address, and it removes the card's
#   ARP entry when LinuxCNC closes. Checking here, at the moment hm2_eth
#   is about to load, closes the gap of several seconds between the
#   generator's check and the driver loading. hm2_eth's failure shows
#   LinuxCNC's error window before Rosetta_Launch.sh could retry, which
#   is why the retry is here rather than in the launcher.
#
#   Gives up after READY_SECONDS with a message saying which card didn't
#   answer (it appears in LinuxCNC's error report) and exits 1, so HAL
#   stops just as it would have at hm2_eth - but with a reason.
#   Needs nothing of LinuxCNC's: it only pings and reads
#   /proc/net/arp, so it can also be run by hand from a terminal.
#
# End User Customisation:
#   THE END USER OF THE ROSETTA SYSTEM SHOULD NOT MODIFY
#   THIS FILE.
#
#   Changes to this file are not supported by Colvin Tools nor
#   Brainwave Embedded.
#
# Version
#   1.0 - 03 December 2026
#
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.
#
# The MIT/X Consortium License applies - see LICENSE.
#######################################################################

import subprocess
import sys
import time

# How long to keep trying before giving up. The generator's
# wait_for_cards has already waited for the electronics to be switched
# on, so this only covers a card that has just been reset or a brief
# network hiccup.
READY_SECONDS = 20

# Once every card is ready, wait this long and check once more, so a
# card that's only just come up has settled before hm2_eth talks to it.
SETTLE_SECONDS = 1.0

# ARP table flag: the entry is complete (hardware address known).
ATF_COM = 0x2


def _ping(ip):
    try:
        return subprocess.run(["ping", "-c", "1", "-W", "1", ip],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _arp_complete(ip):
    '''True if /proc/net/arp has a complete entry for ip - what hm2_eth reads.'''
    try:
        with open("/proc/net/arp") as f:
            lines = f.read().splitlines()[1:]
    except OSError:
        return False
    for line in lines:
        fields = line.split()
        if len(fields) >= 4 and fields[0] == ip:
            try:
                flags = int(fields[2], 16)
            except ValueError:
                return False
            return bool(flags & ATF_COM) and fields[3] != "00:00:00:00:00:00"
    return False


def card_ready(ip):
    return _ping(ip) and _arp_complete(ip)


def main(ips):
    if not ips:
        print("Rosetta_Card_Ready.py: no card addresses given - nothing to check.")
        return 0
    deadline = time.monotonic() + READY_SECONDS
    waited = False
    while True:
        not_ready = [ip for ip in ips if not card_ready(ip)]
        if not not_ready:
            time.sleep(SETTLE_SECONDS)
            not_ready = [ip for ip in ips if not card_ready(ip)]
            if not not_ready:
                if waited:
                    print("Rosetta_Card_Ready.py: card(s) " + ", ".join(ips) + " ready.")
                return 0
        if time.monotonic() >= deadline:
            print("Rosetta_Card_Ready.py: the Mesa card(s) " + ", ".join(not_ready)
                  + " didn't answer within " + str(READY_SECONDS) + " seconds, so the"
                  " card driver (hm2_eth) can't be loaded. Check the box is switched"
                  " on and its network cable, then start Rosetta again.")
            return 1
        if not waited:
            print("Rosetta_Card_Ready.py: waiting for card(s) " + ", ".join(not_ready) + " ...")
            waited = True
        time.sleep(0.5)


if __name__ == "__main__":
    sys.exit(main([a for a in sys.argv[1:] if not a.startswith("-")]))
