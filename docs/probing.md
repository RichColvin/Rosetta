# Probing for Rosetta - plan (not started)

Written 30 December 2026 on the Mac, for picking up on the Raspberry Pi.
Roy Lindley wants to use a probe to set up work. Nothing is built yet:
Rich said "don't build it just yet". On the Pi, say: "read
docs/probing.md and let's build it" (or discuss it first).

## 1. How LinuxCNC probes

- One probe input per machine: the HAL pin **`motion.probe-input`**
  (TRUE = probe touching). Nothing in Rosetta drives it today.
- Probe moves are **G38.x**: the axis feeds at F until the probe changes
  state, then stops.

  | Code | Moves until the probe is... | If it never happens |
  |---|---|---|
  | G38.2 | touching (toward the work) | error, program stops |
  | G38.3 | touching | no error - check #5070 |
  | G38.4 | not touching (away) | error |
  | G38.5 | not touching | no error |

- Results: **#5061-#5069** = X Y Z A B C U V W where the probe tripped,
  in the current work coordinates; **#5070** = 1 if it tripped, 0 if
  not. #5070 always reads failed in AXIS's preview, so only trust it
  when the program actually runs.
- Setting up work from the result: **G10 L20 P1 <axis><value>** sets
  G54 so the current position reads <value>. Example, Z touch-off on a
  0.125" plate (Rosetta runs in inches):

  ```
  G38.2 Z-1 F2         (feed down until the tool touches the plate)
  G10 L20 P1 Z0.125    (here is Z = 0.125 in G54)
  G91 G0 Z0.1 G90      (back off)
  ```

- Rosetta's axes (`trivkins coordinates=XZBUVW`): probing makes sense
  on the linear slides (X Z U V W), not on B or the spindles. Not
  checked: whether LinuxCNC allows a rotary axis word in a G38 move.
  The docs read on the Mac were cut off before G38's "it is an error
  if" list - read it on the Pi before relying on either answer.

## 2. G90/G91 and coordinate systems

- G90/G91 only say whether a move's numbers are absolute or a distance
  from here. Probing works in either one; probing routines often use
  G91 ("probe down at most 1 inch from here"). Not tested on Rosetta
  yet - try `G91 G38.2 Z-1 F2` once the probe input is wired.
- What matters is the **machine coordinates** the offsets hang from.
  Rosetta has no home switches and `NO_FORCE_HOMING = 1`, so each axis's
  zero is wherever it sat when LinuxCNC started.
  - **Within one session:** probing and G10 L20 work fine.
  - **Across a restart:** saved G54-G59 offsets point somewhere else,
    because the zeros moved. Probe again at the start of each job
    (normal practice anyway). Also note `PARAMETER_FILE = sim.var`.

## 3. Proposed build: a "Probe" choice on a limit jack

Follow the existing **Pause button** jack (Beta 1.7, 13 November 2026)
almost line for line - it's the same idea: a limit jack used for
something other than a limit.

Hardware is already there: jacks 1-3 = `hm2_7i92.0` I/O 002/006/010,
jacks 4-6 = the same I/O on `hm2_7i92.1` (expansion box)
(`LIMIT_JACK_INPUT`). Plain GPIO, no InM debounce. That's fine for a
probe: motion latches the first edge, read every servo period
(`SERVO_PERIOD = 1000000`, 1 ms). At F2 (2 in/min) the axis moves
about 0.00003" per millisecond.

### Rosetta_Settings.py (Inputs, Outputs, and Sounds page)

- Next to `LIMIT_JACK_PAUSE` / `LIMIT_JACK_PAUSE_LABEL` (line ~318),
  add `LIMIT_JACK_PROBE = "Probe"` with the label "Probe".
- Offer it in each Limit Jack N combo (`_rebuild_limit_jack_combos`,
  line ~2212 adds the Pause choice).
- **One jack only** (one `motion.probe-input`), like Pause: the
  load-time rule at line ~380 ("lowest-numbered jack keeps it") and the
  duplicate check at line ~2610.
- **Its own NC/NO choice.** The existing Limit Switch Type radios
  (`limit_switch_type`) cover every jack, but probes differ:
  - A touch plate closes on contact (NO). Plate to the jack's signal
    pin, clip on the tool to ground - needs the tool grounded through
    the machine.
  - Many 3-D touch probes open on contact (NC).

  New setting, e.g. RosettaSet_v1.ini `probe_type` ("NO"/"NC"; decide
  the default with Rich - "NO" suits a touch plate). Radios under the
  Limit Switch Type row, shown only while a jack is set to Probe.
- Right-hand notes column: a Probe section (what it's for, NC vs NO,
  touch plate wiring), with a User Manual button.

### Rosetta_Setup/Rosetta_Generate_Local_Ini.py

- Constants next to `PAUSE_JACK_VALUE` (line ~516): `PROBE_JACK_VALUE =
  "Probe"`.
- `_read_probe_jack(settings)`, a copy of `_read_pause_jack`: skip
  jacks 4-6 without the expansion box.
- `_read_probe_type(settings)`, like `_read_limit_switch_type`.
- `_probe_hal(probe_jack, probe_type)`, a copy of `_pause_button_hal`
  (line ~849), output:

  ```
  net probe-in   <=  hm2_7i92.N.gpio.NNN.in   (or .in_not)
  net probe-in   =>  motion.probe-input
  ```

  Work out the polarity: `motion.probe-input` must be TRUE when
  touching. With the 7i92 pull-up, an open circuit reads high, so an
  NO probe (closes to ground on contact) reads low when touching ->
  use `.in_not`. An NC probe (opens on contact) reads high when
  touching -> `.in`. That's the same NC -> `.in`, NO -> `.in_not`
  mapping the limit jacks use. Still check it on the machine.
- Call it next to `_pause_button_hal` (line ~1744), and add a console
  line like the Pause one (line ~1776).
- `_limit_jack_hal` must skip a Probe jack (as it does Pause).

### Elsewhere to check

- `Rosetta_main.py` / `Rosetta_Axis_Commands.py`: nothing needed for
  plain G38 in programs and MDI. Optional later: a touch-off button on
  the panel (G38.2, then G10 L20) with a plate-thickness setting.
- The signal tower and fault siren must **not** treat the probe as a
  fault (it isn't in `limit_nets`, so it shouldn't - confirm).
- A G38.2 that doesn't touch stops the program with an error - fine,
  but check how AXIS and the panel show it.
- Powered probes: before plugging in a probe with its own electronics
  and supply, check its output against what the 7i92 inputs accept. A
  plain switch probe or a touch plate is like a limit switch.

### User Manual (Rosetta_User_Manual)

- `InputsOutputsSound.html`: the Probe choice and its NC/NO setting.
- `LimitSwitchCabling.html` (or a new page): touch plate wiring.
- A short how-to: the Z touch-off example above, and the restart
  caveat (probe again each session).
- `ReleaseNotes.html`; header Version lines per the file conventions.

### Test on the machine

1. Set a jack to Probe; `halcmd show pin motion.probe-input` - FALSE
   when open, TRUE when the plate touches. Try both NO and NC.
2. MDI: `G38.2 Z-0.5 F2` toward the plate - stops on touch, #5063
   holds the Z where it touched.
3. `G38.2` with nothing in the way - errors at the end of the move.
4. `G91 G38.2 Z-0.5 F2` - confirms distance mode works as expected.
5. `G10 L20 P1 Z0.125` - DRO reads 0.125.
6. Restart: confirm the limit jacks, Pause button and E-stop still
   behave as before.

## Also pending on the Pi (unrelated)

The Geometric Chuck Designer web page got a thanks panel for Roy
Lindley (commit f709f99, `GeometricChuckDesigner/index.html`, already
live). The template `geochuck_web.html` (built by
`build_geochuck_web.py`) still needs it, or the next build drops it:

- After `<details id="notes"><summary>Notes</summary></details>`:

  ```html
  <p class="thanks">Great thanks are due Roy Lindley, whose contributions made this Designer possible.</p>
  ```

- In the `<style>`, just before the `footer {` rule:

  ```css
  .thanks { margin: 14px 20px 18px; max-width: 900px; padding: 12px 18px; background: #fff;
    border-left: 5px solid var(--navy); border-radius: 4px; color: var(--navy); font-size: 18px; font-style: italic; }
  ```
