#!/usr/bin/env python3
#######################################################################
# Rosetta                                                             #
#######################################################################
#                                                                     #
# File:                                                               #
#   Rosetta_Setup/rosetta_test_io.py                                  #
#                                                                     #
# Purpose:                                                            #
#   Bench test of the limit jacks, E-stop button and signal tower.    #
#                                                                     #
# Version:                                                            #
#   1.0 - 31 December 2026                                            #
#                                                                     #
#######################################################################
"""Rosetta I/O test: limit switches, E-stop button and signal tower.

Shows the live state of the limit jacks and the E-stop button - one line
each, updated in place - so you can press/unplug each switch in turn and
watch it change. Doesn't need Rosetta: with LinuxCNC closed it loads the
7i92 card in a HAL session of its own (GPIO only - no stepgens, nothing
can move) and unloads it on exit. With Rosetta open it reads Rosetta's
pins instead, but LinuxCNC will then also react to every switch.

    python3 Rosetta_Setup/rosetta_test_io.py           # watch until Ctrl-C
    python3 Rosetta_Setup/rosetta_test_io.py --once    # print once and exit
    python3 Rosetta_Setup/rosetta_test_io.py -v        # full detail, and log
                                                           # each change with a time

With Rosetta closed the live display also shows the signal tower's three
outputs and takes commands at a "tower>" prompt:
    red on | red off | green on | green off | sound on | sound off
    all on | all off | polarity | help | quit
Everything is switched off again on exit. "polarity" flips the pin levels
(Rosetta drives the relays active high - on = pin high).

Wiring (see Rosetta.hal and Rosetta_Generate_Local_Ini.py): every switch is
normally-closed to ground on a pulled-up 7i92 GPIO input, so the raw
hm2_7i92.N.gpio.NNN.in pin reads
    FALSE = switch closed  = OK
    TRUE  = switch open    = TRIPPED (or unplugged / broken wire)
That raw pin is fed straight into joint.N.*-lim-sw-in and estop-fault-or,
where TRUE means "limit hit" / "fault". With Limit Switch Type set to NO
in Rosetta Settings the jacks are wired from .in_not instead; this program
reads whichever pin Rosetta.local.hal uses, so TRIPPED is right either way.

The program only reads pins; it never sets anything.
"""

import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import time

# Limit jack -> (card, GPIO) - same table as Rosetta_Generate_Local_Ini.py.
LIMIT_JACK_INPUT = {
    "1": ("hm2_7i92.0", "002"),
    "2": ("hm2_7i92.0", "006"),
    "3": ("hm2_7i92.0", "010"),
    "4": ("hm2_7i92.1", "002"),
    "5": ("hm2_7i92.1", "006"),
    "6": ("hm2_7i92.1", "010"),
}
ESTOP_BUTTON_PIN = "hm2_7i92.0.gpio.031.in"
ESTOP_OK_PIN = "estop-latch.0.ok-out"      # TRUE = machine out of E-stop
ESTOP_FAULT_PIN = "estop-fault-or.out"     # TRUE = button or card fault

# Signal tower outputs - same as Rosetta_Generate_Local_Ini.py's
# SIGNAL_TOWER_OUTPUT. Rosetta drives them active high (the production
# board's relays switch on when their input is high), the default here;
# the "polarity" command flips it to test a board that wants the opposite.
TOWER_OUTPUT = {
    "red": "hm2_7i92.0.gpio.016",
    "green": "hm2_7i92.0.gpio.033",
    "sound": "hm2_7i92.0.gpio.027",
}
TOWER_ACTIVE_LOW = False   # as Rosetta_Generate_Local_Ini.py

LINUXCNC_UP = False   # set in main(): only then ask LinuxCNC for its status
CONFIG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_HAL = os.path.join(CONFIG_DIR, "Rosetta.local.hal")


# ---------------------------------------------------------------- HAL access
try:
    import hal  # LinuxCNC's Python HAL module
except ImportError:
    hal = None


def read_pin(name):
    """Return a pin's value as bool/float, or None if the pin doesn't exist."""
    if hal is not None and hasattr(hal, "get_value"):
        try:
            return hal.get_value(name)
        except Exception:
            pass  # pin missing, or HAL not reachable this way: try halcmd
    if shutil.which("halcmd"):
        r = subprocess.run(["halcmd", "-s", "getp", name],
                           capture_output=True, text=True)
        if r.returncode == 0:
            v = r.stdout.strip()
            if v in ("TRUE", "FALSE"):
                return v == "TRUE"
            try:
                return float(v)
            except ValueError:
                return v
    return None


def hal_running():
    """True if a HAL session (LinuxCNC's, or anyone's) is already up."""
    return bool(shutil.which("halcmd")) and subprocess.run(
        ["halcmd", "-s", "getp", ESTOP_BUTTON_PIN],
        capture_output=True, text=True).returncode == 0


# ------------------------------------- our own HAL session (no LinuxCNC)
def card_ips():
    """The card address(es) this machine uses, from the last generated
    Rosetta.local.hal (falls back to the tracked Rosetta.hal)."""
    for f in (LOCAL_HAL, os.path.join(CONFIG_DIR, "Rosetta.hal")):
        try:
            m = re.search(r'^loadrt\s+hm2_eth\s+board_ip="([^"]+)"',
                          open(f).read(), re.M)
        except OSError:
            continue
        if m:
            return m.group(1)
    return "10.10.10.10"


def realtime_cmd():
    r = subprocess.run(["linuxcnc_var", "REALTIME"], capture_output=True, text=True)
    return r.stdout.strip() or "/usr/lib/linuxcnc/realtime"


def wait_for_ping(ip, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if subprocess.run(["ping", "-c1", "-W1", ip],
                          stdout=subprocess.DEVNULL).returncode == 0:
            return True
    return False


def start_own_hal(ips):
    """Load just the 7i92 card(s) - no stepgens, no motion, no LinuxCNC -
    and run its read/write in a 1 ms thread so the GPIO pins update."""
    for ip in ips.split(","):
        if not wait_for_ping(ip):
            sys.exit(f"The Mesa card at {ip} doesn't answer ping - "
                     "is the electronics box switched on and connected?")
    rt = realtime_cmd()
    if subprocess.run([rt, "start"], stdout=subprocess.DEVNULL).returncode != 0:
        sys.exit("Couldn't start the HAL realtime layer.")
    boards = len(ips.split(","))
    lines = [
        "loadrt hostmot2",
        f'loadrt hm2_eth board_ip="{ips}" '
        'config="num_encoders=0 num_inms=0 num_pwmgens=0 num_stepgens=0"',
        "loadrt threads name1=test-thread period1=1000000",
    ]
    for b in range(boards):
        lines.append(f"addf hm2_7i92.{b}.read test-thread")
    for b in range(boards):
        lines.append(f"addf hm2_7i92.{b}.write test-thread")
    lines.append("start")
    # Commands and output go through files, not pipes: halcmd starts
    # rtapi_app in the background, which keeps any pipe open for good.
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".hal", delete=False) as f:
        f.write("\n".join(lines) + "\n")
    out = tempfile.TemporaryFile("w+")
    try:
        r = subprocess.run(["halcmd", "-f", f.name], stdin=subprocess.DEVNULL,
                           stdout=out, stderr=out, timeout=30)
        out.seek(0)
        r.stdout = r.stderr = out.read()
    except subprocess.TimeoutExpired:
        stop_own_hal()
        sys.exit("Loading the Mesa card timed out.")
    finally:
        os.unlink(f.name)
    if r.returncode != 0:
        stop_own_hal()
        sys.exit("Couldn't load the Mesa card:\n" + (r.stderr or r.stdout).strip())
    time.sleep(0.1)  # let the thread read the inputs a few times


def stop_own_hal():
    subprocess.run(["halcmd", "stop"], capture_output=True)
    subprocess.run(["halcmd", "unload", "all"], capture_output=True)
    subprocess.run([realtime_cmd(), "stop"], stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ------------------------------------------------- what's wired this launch
def jack_assignments():
    """Map each jack's GPIO pin to the net name(s) in Rosetta.local.hal,
    e.g. 'hm2_7i92.0.gpio.002.in' -> 'x-limit-sw', and the joints it feeds."""
    nets, joints = {}, {}
    try:
        text = open(LOCAL_HAL).read()
    except OSError:
        return nets, joints
    for net, pin in re.findall(r"^net\s+(\S+)\s+<=\s+(\S+gpio\.\d{3}\.in(?:_not)?)\s*$",
                               text, re.M):
        nets[pin] = net
    for net, joint in re.findall(
            r"^net\s+(\S+)\s+=>\s+(joint\.\d+\.(?:neg|pos)-lim-sw-in)\s*$",
            text, re.M):
        joints.setdefault(net, []).append(joint)
    return nets, joints


def linuxcnc_view():
    """What LinuxCNC itself reports: E-stop and per-joint hard limits."""
    try:
        import linuxcnc
        s = linuxcnc.stat()
        s.poll()
    except Exception:
        return None
    lims = []
    for i in range(s.joints):
        j = s.joint[i]
        lims.append((i, bool(j["min_hard_limit"]), bool(j["max_hard_limit"])))
    return bool(s.estop), lims


# ------------------------------------------------------------------ display
def fmt_switch(v):
    if v is None:
        return "n/a"
    return "TRIPPED/OPEN" if v else "ok (closed)"


def snapshot(nets, joints):
    """Return an ordered list of (label, value-string) rows."""
    rows = []
    for jack, (card, io) in LIMIT_JACK_INPUT.items():
        pin = f"{card}.gpio.{io}.in"
        if pin + "_not" in nets:      # NO switches: wired from .in_not
            pin += "_not"
        v = read_pin(pin)
        if v is None and card.endswith(".1"):
            continue  # no expansion box loaded
        net = nets.get(pin)
        use = f"{net} -> {', '.join(joints.get(net, []))}" if net else "not assigned"
        rows.append((f"Limit jack {jack} ({pin})", f"{fmt_switch(v):13s}  [{use}]"))

    v = read_pin(ESTOP_BUTTON_PIN)
    used = "wired to E-stop" if ESTOP_BUTTON_PIN in nets else "not enabled in settings"
    rows.append((f"E-stop button ({ESTOP_BUTTON_PIN})",
                 f"{('PRESSED/OPEN' if v else 'released (closed)') if v is not None else 'n/a':13s}  [{used}]"))

    fault = read_pin(ESTOP_FAULT_PIN)
    if fault is not None:
        rows.append(("E-stop fault input (button OR card lost)",
                     "FAULT" if fault else "none"))
    ok = read_pin(ESTOP_OK_PIN)
    if ok is not None:
        rows.append(("E-stop latch", "machine enabled" if ok else "IN E-STOP"))

    lc = linuxcnc_view() if LINUXCNC_UP else None
    if lc is not None:
        estop, lims = lc
        rows.append(("LinuxCNC status: E-stop", "ACTIVE" if estop else "reset"))
        for i, lo, hi in lims:
            rows.append((f"LinuxCNC status: joint {i} hard limit",
                         f"min={'HIT' if lo else 'ok'}  max={'HIT' if hi else 'ok'}"))
    return rows


# ------------------------------------------------------------ signal tower
def halcmd(*args):
    r = subprocess.run(["halcmd", *args], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def tower_setup():
    """Make the three tower pins outputs, all off."""
    for pin in TOWER_OUTPUT.values():
        halcmd("setp", pin + ".is_output", "1")
        halcmd("setp", pin + ".invert_output", "1" if TOWER_ACTIVE_LOW else "0")
        halcmd("setp", pin + ".out", "0")


def tower_all_off():
    for pin in TOWER_OUTPUT.values():
        halcmd("setp", pin + ".out", "0")


def tower_rows():
    rows = []
    for name, pin in TOWER_OUTPUT.items():
        v = read_pin(pin + ".out")
        rows.append((name.capitalize(),
                     "n/a" if v is None else ("ON" if v else "off")))
    rows.append(("Polarity", "active low (on = pin pulled low)" if TOWER_ACTIVE_LOW
                 else "active high (on = pin high)"))
    return rows


TOWER_HELP = ("red|green|sound on|off, all on|off, polarity (flip),"
              " help, quit")


def tower_command(line):
    """Carry out one typed command; return a message for the status line."""
    global TOWER_ACTIVE_LOW
    words = line.lower().split()
    if not words:
        return ""
    if words[0] in ("q", "quit", "exit"):
        raise KeyboardInterrupt
    if words[0] in ("h", "help", "?"):
        return "Commands: " + TOWER_HELP
    if words[0] == "polarity":
        TOWER_ACTIVE_LOW = not TOWER_ACTIVE_LOW
        for pin in TOWER_OUTPUT.values():
            halcmd("setp", pin + ".invert_output", "1" if TOWER_ACTIVE_LOW else "0")
        return "Polarity flipped - outputs keep their on/off, the pin levels swap."
    if len(words) == 2 and words[1] in ("on", "off") and \
            (words[0] in TOWER_OUTPUT or words[0] == "all"):
        names = list(TOWER_OUTPUT) if words[0] == "all" else [words[0]]
        for name in names:
            ok, err = halcmd("setp", TOWER_OUTPUT[name] + ".out",
                             "1" if words[1] == "on" else "0")
            if not ok:
                return f"Couldn't set {name}: {err}"
        return f"{words[0]} {words[1]}"
    return f"Don't know '{line.strip()}'. Commands: " + TOWER_HELP


def brief_rows(nets):
    """One line per limit jack present, plus the E-stop button."""
    rows = []
    for jack, (card, io) in LIMIT_JACK_INPUT.items():
        pin = f"{card}.gpio.{io}.in"
        if pin + "_not" in nets:      # NO switches: wired from .in_not
            pin += "_not"
        v = read_pin(pin)
        if v is None and card.endswith(".1"):
            continue  # no expansion box loaded
        rows.append((f"Limit jack {jack}",
                     "n/a" if v is None else ("OPEN" if v else "closed")))
    v = read_pin(ESTOP_BUTTON_PIN)
    rows.append(("E-stop", "n/a" if v is None else ("OPEN" if v else "closed")))
    return rows


def watch_brief(nets, rate):
    """Draw the brief lines, then rewrite them in place when they change."""
    rows = brief_rows(nets)
    lines = [f"  {label:<12}  {value}" for label, value in rows]
    print("\n".join(lines), flush=True)
    try:
        while True:
            time.sleep(1.0 / rate)
            new = [f"  {label:<12}  {value}" for label, value in brief_rows(nets)]
            if new != lines:
                # Cursor up to the first line, then rewrite each one.
                sys.stdout.write(f"\033[{len(lines)}F")
                sys.stdout.write("".join(f"\033[K{line}\n" for line in new))
                sys.stdout.flush()
                lines = new
    except KeyboardInterrupt:
        print()


def watch_interactive(nets, rate):
    """Switch lines plus the tower's outputs, updated in place, with a
    prompt underneath for tower commands. Lines above the prompt are
    redrawn without disturbing what's being typed."""
    import select

    def block():
        rows = brief_rows(nets) + [("", "")] + tower_rows()
        return [f"  {label:<12}  {value}" if label else "" for label, value in rows]

    message = "Commands: " + TOWER_HELP
    lines = block()
    print("\n".join(lines) + "\n" + message)
    prompt = "tower> "
    sys.stdout.write(prompt)
    sys.stdout.flush()
    try:
        while True:
            ready, _, _ = select.select([sys.stdin], [], [], 1.0 / rate)
            if ready:
                line = sys.stdin.readline()
                if line == "":            # Ctrl-D
                    raise KeyboardInterrupt
                message = tower_command(line)
                # Enter left the cursor on the line below the prompt:
                # go back up over the block, message and prompt lines.
                lines = block()
                sys.stdout.write(f"\033[{len(lines) + 2}F")
                sys.stdout.write("".join(f"\033[K{l}\n" for l in lines))
                sys.stdout.write(f"\033[K{message}\n\033[K{prompt}")
                sys.stdout.flush()
                continue
            new = block()
            if new != lines:
                # Save the cursor (mid-typing), redraw the block, restore.
                sys.stdout.write(f"\0337\033[{len(new) + 1}F")
                sys.stdout.write("".join(f"\033[K{l}\n" for l in new))
                sys.stdout.write("\0338")
                sys.stdout.flush()
                lines = new
    except KeyboardInterrupt:
        print()


def print_table(rows):
    width = max(len(label) for label, _ in rows)
    for label, value in rows:
        print(f"  {label:<{width}}  {value}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--once", action="store_true", help="print once and exit")
    ap.add_argument("-v", "--verbose", action="store_true",
                    help="full detail (pins, assignments, E-stop chain, LinuxCNC status)"
                         " and a timestamped log of every change")
    ap.add_argument("--ip", help="card address(es), comma separated "
                    "(default: the one Rosetta last used)")
    ap.add_argument("--rate", type=float, default=10.0, help="polls per second (default 10)")
    args = ap.parse_args()

    global LINUXCNC_UP
    own_hal = not hal_running()
    LINUXCNC_UP = not own_hal
    if own_hal:
        if subprocess.run(["pgrep", "-x", "rtapi_app"],
                          stdout=subprocess.DEVNULL).returncode == 0:
            sys.exit("A HAL session is already running without the Mesa card - "
                     "close it first (halrun -U).")
    else:
        print("(Rosetta is running - LinuxCNC will also react to the switches."
              " Close it for a quiet test.)")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    signal.signal(signal.SIGHUP, lambda *_: sys.exit(0))
    try:
        if own_hal:
            start_own_hal(args.ip or card_ips())
            tower_setup()
        run(args, own_hal)
    finally:
        if own_hal:
            tower_all_off()
            time.sleep(0.05)  # let the thread write the "off" to the card
            stop_own_hal()


def run(args, own_hal):
    nets, joints = jack_assignments()
    if not args.verbose:
        if args.once:
            for label, value in brief_rows(nets):
                print(f"  {label:<12}  {value}")
        elif own_hal:
            watch_interactive(nets, args.rate)
        else:
            print("(Signal tower commands need Rosetta closed - Rosetta drives"
                  " those pins.)")
            watch_brief(nets, args.rate)
        return

    rows = snapshot(nets, joints)
    print(time.strftime("%H:%M:%S"), "Rosetta limit switch / E-stop state:")
    print_table(rows)
    if args.once:
        return

    print("\nWatching for changes (Ctrl-C to stop) - trip each switch in turn...\n")
    last = dict(rows)
    try:
        while True:
            time.sleep(1.0 / args.rate)
            for label, value in snapshot(nets, joints):
                if last.get(label) != value:
                    stamp = time.strftime("%H:%M:%S") + f".{int(time.time() * 10) % 10}"
                    print(f"{stamp}  {label}: {last.get(label)} -> {value}")
                    last[label] = value
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
