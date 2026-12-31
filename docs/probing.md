# Probing for Rosetta - plan (not started)

Written 30 December 2026 on the Mac, for picking up on the Raspberry Pi.
Roy Lindley wants to use a probe to set up work. Nothing is built yet:
Rich said "don't build it just yet". On the Pi, say: "read
docs/probing.md and let's build it" (or discuss it first).

**The probe is a touch plate** (Rich, 30 December 2026; section 3):
aluminum foil on the work on the jack's Signal pin, a ground clip on the
cutter. Normally open - it closes when the cutter touches the foil.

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
  on the linear slides (X Z U V W), not on B or the spindles. With the
  touch plate on top of the work, it's mostly a Z (depth) touch-off. Not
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

## 3. The probe: a touch plate (chosen 30 December 2026)

![Touch plate wiring: GX-12/2 plug, GND to the cutting frame or drilling spindle, Signal to aluminum foil on the object](probing_touch_plate.png)

A GX-12/2 plug into a limit jack set to Probe:

- **Signal -> aluminum foil laid on the work** (the "plate").
- **GND -> the cutting frame or drilling spindle** (a clip on the cutter).
- The cutter touching the foil connects Signal to GND: the probe trips.

Why this way round (Rich's first sketch had them swapped): the probe
reads "touching" whenever Signal reaches ground by *any* path. The
cutting frame is probably connected to the machine frame (motor case,
slide, bed), which may be grounded, and if Rosetta's supply ground ties
to it anywhere, Signal on the cutter would read touching all the time.
Foil on wood is the one part reliably isolated, so it carries Signal; a
GND clip on the cutter works whether or not the frame is grounded.

Why a touch plate: the cutter itself makes the contact, so there's no
probe-to-cutter offset to calibrate, and nothing to print or mount. (A
3D-printed switch probe for an AXA holder, using a McMaster-Carr
7779K13 snap-action switch, was discussed the same day and set aside:
it needs a cutter offset, senses one direction only, and has 0.06"
overtravel.)

Rules for using it (put these in the User Manual):

- **Foil isolated:** it must not touch the chuck, faceplate or the
  screws holding the work, or the probe reads touching before the
  cutter gets there. On metal work held in a metal chuck this method
  doesn't work.
- **Clip close to the cutter** - its arbor or holder. Don't rely on the
  path through the frame's bearings (greased ball bearings conduct
  unreliably, worst when turning).
- **Cutting frame or drill stopped** while probing: a spinning cutter
  scratches the foil and makes the contact flicker.
- **Foil flat:** a wrinkle adds more error than the foil's thickness.
  Kitchen foil is about 0.0006", heavy-duty about 0.001". Include it
  in G10 L20 (e.g. `G10 L20 P1 Z0.0006`) to get the wood's surface
  rather than the foil's.
- **Check the circuit before every probe move:** it's normally open, so
  a broken wire or a fallen-off clip means the probe never trips and
  the cutter feeds into the work. Touch the clip to the foil by hand
  and watch the panel's Probe light (below) first.
- **Short, slow moves:** start just above the work, e.g.
  `G38.2 Z-0.1 F2`, so a probe that never trips stops at the end of
  the move before doing much damage.
- **Cable:** shielded or twisted 2-conductor, kept away from the
  stepper motor cables. The Signal wire ends at foil on wood with only
  the card's pull-up holding it, so it can pick up noise.

### The Probe light

The light is on the Rosetta screen (main panel), not a lamp in the
wiring: the touch plate circuit only carries the 7i92 pull-up's few
milliamps. It shows the `probe-in` signal - the same one LinuxCNC's
`motion.probe-input` reads - so **lit = touching**, exactly as a G38
move will see it:

1. The 7i92's pull-up holds the jack's Signal pin high.
2. The cutter touching the foil connects Signal to GND: the pin reads
   low.
3. With Probe set to NO, low means touching: after the 3 ms debounce,
   `probe-in` goes true.
4. `probe-in` drives both `motion.probe-input` and the light.

Touch the clip to the foil by hand before each probe move:

| What you see | What it means |
|---|---|
| Off, then lit while touching | Everything's good - probe |
| Lit before anything touches | The foil is grounded somewhere (touching the chuck, a screw, damp wood?), or Probe is set to NC |
| Never lights | Broken wire, clip came off, lead in the wrong jack, or no jack set to Probe |

With the NC setting (a bought touch probe that opens on contact) the
light is on when the circuit *opens* - that's "touching" for that kind
of probe. Either way, lit always means touching.

This table belongs on the User Manual's touch plate page too.

## 4. Proposed build: a "Probe" choice on a limit jack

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
  (`limit_switch_type`) cover every jack, but the touch plate is NO
  (closes on contact) while the limit switches should stay NC. New
  setting RosettaSet_v1.ini `probe_type` ("NO"/"NC"; absent = **"NO"**,
  the touch plate). NC stays possible for a bought 3-D touch probe,
  many of which open on contact. Radios under the Limit Switch Type
  row, shown only while a jack is set to Probe.
- Right-hand notes column: a Probe section (the touch plate, its
  wiring - Signal to the foil, GND to the cutter - and the rules in
  section 3), with a User Manual button.

### Rosetta_Setup/Rosetta_Generate_Local_Ini.py

- Constants next to `PAUSE_JACK_VALUE` (line ~516): `PROBE_JACK_VALUE =
  "Probe"`.
- `_read_probe_jack(settings)`, a copy of `_read_pause_jack`: skip
  jacks 4-6 without the expansion box.
- `_read_probe_type(settings)`, like `_read_limit_switch_type`.
- `_probe_hal(probe_jack, probe_type)`, a copy of `_pause_button_hal`
  (line ~849), output:

  ```
  loadrt debounce cfg=1                  (check nothing else loads it)
  addf debounce.0 servo-thread
  setp debounce.0.delay 3                (servo periods: 3 ms)
  net probe-raw  <=  hm2_7i92.N.gpio.NNN.in_not   (NO; NC: .in)
  net probe-raw  =>  debounce.0.0.in
  net probe-in   <=  debounce.0.0.out
  net probe-in   =>  motion.probe-input
  ```

  The debounce guards against noise on the foil's long, high-impedance
  Signal wire tripping the probe early (the jacks have no InM
  debounce). 3 ms at F2 adds under 0.0001" - check the trip point
  doesn't shift measurably compared with no debounce. Look up
  `debounce`'s pin names and loading on the Pi's LinuxCNC version.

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

- **Probe light on the main panel** (needed, not optional - it's how
  the operator checks the circuit before each probe move, section 3):
  a HAL LED on the `probe-in` signal (after the debounce), shown only
  while a jack is set to Probe. Lit = touching - see "The Probe light"
  in section 3.
- `Rosetta_main.py` / `Rosetta_Axis_Commands.py`: nothing else needed
  for plain G38 in programs and MDI. Optional later: a touch-off button
  on the panel (G38.2, then G10 L20) with a foil-thickness setting.
- The signal tower and fault siren must **not** treat the probe as a
  fault (it isn't in `limit_nets`, so it shouldn't - confirm).
- A G38.2 that doesn't touch stops the program with an error - fine,
  but check how AXIS and the panel show it.
- Powered probes (if one is ever used instead of the touch plate):
  check its output against what the 7i92 inputs accept first. The
  touch plate, like a limit switch, needs no power of its own.

### User Manual (Rosetta_User_Manual)

- `InputsOutputsSound.html`: the Probe choice and its NC/NO setting.
- A new page, e.g. `TouchPlate.html`: the wiring diagram
  (`probing_touch_plate.png`), making the GX-12/2 lead, the rules in
  section 3, the Probe light check and its table, the Z touch-off example above, and
  the restart caveat (probe again each session).
- `LimitSwitchCabling.html`: a pointer to the touch plate page.
- `ReleaseNotes.html`; header Version lines per the file conventions.

### Test on the machine

1. Set a jack to Probe (NO); `halcmd show pin motion.probe-input` and
   the panel's Probe light - off when open, on when the clip touches
   the foil. Also try NC with a plain switch.
2. Leave the clip and foil apart, run the steppers and the cutting
   frame's motor: the Probe light must stay off (noise check, with and
   without the debounce).
3. Foil on a piece of wood, clip on a stopped cutter. MDI:
   `G38.2 Z-0.1 F2` - stops on touch, #5063 holds the Z where it
   touched. Repeat 5 times: how far apart are the readings?
4. Same move with the clip off the cutter - errors at the end of the
   move, no damage.
5. Foil touching the chuck - the Probe light is on before any move,
   and G38.2 refuses to start (probe already tripped).
6. `G91 G38.2 Z-0.1 F2` - confirms distance mode works as expected.
7. `G10 L20 P1 Z0.0006` - DRO reads 0.0006.
8. Restart: confirm the limit jacks, Pause button and E-stop still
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
