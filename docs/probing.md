# Probing for Rosetta - built, not yet run on a machine

Written 30 December 2026 on the Mac; reviewed and corrected 31 December
2026 on the Pi, with probe moves tried in a simulated LinuxCNC 2.9.10
(no hardware). Roy Lindley wants to use a probe to set up work. Built 31
December 2026 as section 4 describes, with these differences: the jack
is read by `rosetta_settings_io.probe_jack` (shared by the generator and
the main panel, instead of a `_read_probe_jack`), and the Probe light is
a line of text on the main panel under the axes, beside All ENA Off, "Probe not
touching" / "Probe touching" (`Probe_Light`). Still to do: the machine
tests at the end, and new pictures for the User Manual.

**Decided (Rich):**

- **The probe is a touch plate** (30 December 2026; section 3): aluminum
  foil on the work on the jack's Signal pin, a ground clip on the cutter.
- **It plugs into a limit switch jack** (31 December 2026): in Rosetta
  Settings, one of the limit jacks can be set to Probe.
- **A Probe jack is always normally open (NO)** (31 December 2026),
  whatever Limit Switch Type is set to. That setting goes on applying to
  the limit switches and the Pause button.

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
- An F word is required, and it has to be G94 (units per minute): G93
  (inverse time) is refused with "Cannot probe with zero feed rate".
- G38.2 and G38.3 refuse to start if the probe already reads touching:
  "Probe is already tripped when starting G38.2 or G38.3 move". Moving
  away with an ordinary G0 while still touching is fine.
- A G38.2 that never touches stops at the end of its move with "G38.2
  move finished without making contact."
- **Touching during any other move stops the machine.** If the probe
  goes from open to touching during a G0/G1 or a jog, LinuxCNC stops it:
  "Probe tripped during non-probe move", "Probe tripped during a joint
  jog". Touching it while nothing is moving does nothing. So the clip
  and the foil come off before cutting, and electrical noise on the
  Signal wire could stop a job.
- Axes: Z and W tried in the simulation, X and C too; the others should
  be the same. On Rosetta, **Z probes the face of the work and X
  probes the side**. A rotary axis can be probed, but isn't needed for a
  touch-off.

### Setting zero from the touch

Z, on the face (Rosetta runs in inches; 0.0006 is the foil's thickness).
Start with the cutter less than 0.1" from the foil:

```
G91 G38.2 Z-0.1 F2                   (toward the work, 0.1 inch at most)
G10 L20 P1 Z[0.0006 + #5422 - #5063] (work surface = Z0 in G54)
G0 Z0.1                              (back off; still G91)
G90
```

- **Always write G91 on the probe line.** In G90, `Z-0.1` means "go to
  Z = -0.1", not "move 0.1": from Z = 2 that is a 2.1" move, and with
  the clip off the cutter would feed into the work the whole way.
- **Why `+ #5422 - #5063`:** the axis stops a little past where it
  touched, and `G10 L20` works from where it is now. #5422 is where Z is
  now, #5063 where it touched. A plain `G10 L20 P1 Z0.0006` is out by
  the difference. Measured in the simulation (Max Speed 0.3 in/sec,
  acceleration 20 in/sec2):

  | Feed | Stops past the recorded touch |
  |---|---|
  | F2 | 0.0001" |
  | F6 | 0.0007" |
  | F15 | 0.0036" |

  Send the G10 straight after the probe move, before anything else that
  moves the axis or changes the offsets.
- **X, on the side, needs G8 (radius mode).** Work of 1" radius:

  ```
  G8 G91 G38.2 X-0.1 F2
  G10 L20 P1 X[1.0006 + #5420 - #5061]
  G0 X0.1
  G90
  ```

  Probe results are always radii, but in G7 (diameter mode) the X words
  are diameters, so the two can't be mixed as above.
- For other axes: where it is now is #5420-#5428 and where it touched is
  #5061-#5069, both in the order X Y Z A B C U V W.

## 2. G90/G91 and coordinate systems

- Probing works in both G90 and G91 (tried in the simulation, same
  results). Use G91, for the reason above.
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
- **Take the clip and the foil off before cutting.** Left on, the first
  contact stops the program (section 1). Unplugging the lead is the
  surest way: with NO, an empty jack simply reads "not touching".
- **Foil flat:** a wrinkle adds more error than the foil's thickness.
  Kitchen foil is about 0.0006", heavy-duty about 0.001". Include it
  in G10 L20 (section 1's examples) to get the wood's surface rather
  than the foil's.
- **Check the circuit before every probe move:** it's normally open, so
  a broken wire or a fallen-off clip means the probe never trips and
  the cutter feeds into the work. Touch the clip to the foil by hand
  and watch the panel's Probe light (below) first.
- **Short, slow moves, in G91:** start close to the work, e.g.
  `G91 G38.2 Z-0.1 F2`, so a probe that never trips stops at the end of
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
3. A Probe jack is always NO, so low means touching: after the 3 ms
   debounce, `probe-in` goes true.
4. `probe-in` drives both `motion.probe-input` and the light.

With nothing moving, touch the clip to the foil by hand before each
probe move:

| What you see | What it means |
|---|---|
| Off, then lit while touching | Everything's good - probe |
| Lit before anything touches | The foil is grounded somewhere (touching the chuck, a screw, damp wood?), or the lead's two wires are shorted |
| Never lights | Broken wire, clip came off, lead in the wrong jack, or no jack set to Probe |

A bought touch probe that opens on contact (normally closed) can't be
used: a Probe jack is always NO.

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
  add `LIMIT_JACK_PROBE = "Probe"` with the label "Probe". Saved as the
  jack's `limit_switches` value, like "Pause", so no new setting is
  needed.
- Offer it in each Limit Jack N combo (`_rebuild_limit_jack_combos`,
  line ~2212 adds the Pause choice).
- **One jack only** (one `motion.probe-input`), like Pause: the
  load-time rule at line ~380 ("lowest-numbered jack keeps it") and the
  duplicate check at line ~2610.
- **Always NO** (Rich, 31 December 2026): no NC/NO choice for the probe
  and no new setting. The Limit Switch Type radios (`limit_switch_type`)
  don't apply to a Probe jack.

### Rosetta_Settings_v1.ui: the notes on the right, and tooltips

Rich, 31 December 2026: the notes must cover the probe. In the same
commit as the feature:

- **Limit Switches** notes, the list "For each jack choose", after the
  Pause button line:

  > * Probe - a touch plate instead of a limit switch (one jack only).

- **Limit Switch Type** notes, "The choice applies to all the limit
  jacks (1-6)." becomes:

  > The choice applies to all the limit jacks (1-6), except one set to
  > Probe, which is always normally open (NO).

- **New "Probe" notes section**, after Limit Switch Type, with two User
  Manual buttons, "Touch Plate Cabling" and "How the Probe Works" (add
  both to `MANUAL_LINKS` in Rosetta_Settings.py):

  > A probe finds the surface of the work for setting zero. It is a
  > touch plate: aluminum foil laid on the work, and a ground clip on the
  > cutter. Probe moves (G38.2) stop when the cutter touches the foil.
  >
  > Plug it into a limit jack: Signal (pin 1) to the foil, GND (pin 2) to
  > the clip. Set that jack to Probe - one jack only.
  >
  > A Probe jack is always normally open (NO), whatever Limit Switch Type
  > is set to. A broken wire or a clip that has come off reads as not
  > touching, so before every probe move touch the clip to the foil by
  > hand and check that the Probe light on the main screen comes on.
  >
  > Take the clip and foil off before cutting: touching during any other
  > move stops the machine.

- **Tooltips:** the six Limit Jack lists (say what Probe is), and both
  Limit Switch Type radios ("Applies to all the limit jacks (1-6)" - add
  "except one set to Probe, which is always normally open").
- Check that the longer notes column still scrolls properly on a
  1920 x 1080 screen.

### Rosetta_Setup/Rosetta_Generate_Local_Ini.py

- Constants next to `PAUSE_JACK_VALUE` (line ~516): `PROBE_JACK_VALUE =
  "Probe"`.
- `_read_probe_jack(settings)`, a copy of `_read_pause_jack`: skip
  jacks 4-6 without the expansion box.
- `_probe_hal(probe_jack)`, modelled on `_pause_button_hal` but with no
  switch type: **always `.in_not`**, never looking at
  `limit_switch_type`. Output:

  ```
  loadrt debounce cfg=1
  addf debounce.0 servo-thread
  setp debounce.0.delay 3                (servo periods: 3 ms)
  net probe-raw  <=  hm2_7i92.N.gpio.NNN.in_not
  net probe-raw  =>  debounce.0.0.in
  net probe-in   <=  debounce.0.0.out
  net probe-in   =>  motion.probe-input
  ```

  Checked on the Pi: these names are right for LinuxCNC 2.9.10 and
  nothing else in Rosetta loads `debounce`. It guards against noise on
  the foil's Signal wire (the jacks have no InM debounce), and in the
  simulation moved the trip point by under 0.0001" at F2.

  Polarity: the 7i92's pull-up holds an open circuit high, and contact
  pulls it to ground, so touching reads low and `.in_not` gives the TRUE
  that `motion.probe-input` needs. Still check it on the machine.
- Call it next to `_pause_button_hal` (line ~1744), and add a console
  line like the Pause one (line ~1776).
- `_limit_jack_hal` must skip a Probe jack (as it does Pause;
  `_parse_limit_value` already returns None for it).

### Elsewhere to check

- **Probe light on the main panel** (needed, not optional - it's how
  the operator checks the circuit before each probe move, section 3):
  a HAL LED on the `probe-in` signal (after the debounce), shown only
  while a jack is set to Probe. Lit = touching - see "The Probe light"
  in section 3.
- `Rosetta_main.py` line ~4928, the "limit switch is open" messages: it
  skips only `PAUSE_JACK_VALUE`, so it must skip "Probe" too, or it
  would take the probe for a limit switch on an axis.
- `Rosetta_main.py` / `Rosetta_Axis_Commands.py`: nothing else needed
  for plain G38 in programs and MDI. Optional later: a touch-off button
  on the panel (G38.2, then G10 L20) with a foil-thickness setting.
- The signal tower and fault siren must **not** treat the probe as a
  fault (it isn't in `limit_nets`, so it shouldn't - confirm).
- A G38.2 that doesn't touch stops the program with an error - fine,
  but check how AXIS and the panel show it.
- The program progress bar counts a probe move at its full length, so it
  jumps ahead when the probe touches early. Harmless.
- Powered probes (if one is ever used instead of the touch plate):
  check its output against what the 7i92 inputs accept first. The
  touch plate, like a limit switch, needs no power of its own.

### User Manual (Rosetta_User_Manual)

Rich, 31 December 2026: the manual must be updated too. In the same
commit as the feature, not before - the website and the machines get it
once `main` moves:

- **`InputsOutputsSound.html`**
  - Limit Switch Types: the Note says the setting applies to all limit
    switches and that NC and NO can't be mixed. Add that a jack set to
    Probe is the exception: always NO.
  - Switch Configuration table: a **Probe** row after Pause button; and
    "One **probe**" in the list below it.
  - A new **Probe** section after Pause Button (anchor `#Probe`, which
    "How the Probe Works" opens): what it's for, one jack only (a second
    is flagged Duplicate! and not saved), always NO whatever Limit Switch
    Type says, no red light or siren, and a link to the touch plate page.
- **A new page, `TouchPlate.html`** ("Touch Plate Cabling" opens it): the
  wiring diagram (`probing_touch_plate.png`), making the GX-12/2 lead
  (pin 1 Signal, red, to the foil; pin 2 GND, black, to the clip), the
  rules in section 3, the Probe light check and its table, the Z and X
  examples in section 1, and the restart caveat (probe again each
  session).
- **`LimitSwitchCabling.html`**: say that one jack can take a touch plate
  instead, with a link.
- **`index.html`**: links to the new page (beside Limit Switch & Pause
  Button Cabling) and to `#Probe` (beside Pause Button). Without a link
  from the contents page a page gets no Previous/Next.
- **`Troubleshooting.html`**: the Probe light never comes on; it is on
  all the time; "Probe is already tripped"; "Probe tripped during
  non-probe move".
- **`WhatRosettaAdds.html`**: an entry under Version 1 if it ships then.
  **`ReleaseNotes.html`**, by its own rules (after release).
- New pictures of the Inputs, Outputs, and Sounds page, showing Probe.
- Then run `python3 docs/build_manuals.py`.

### Test on the machine

1. Set a jack to Probe; `halcmd show pin motion.probe-input` and the
   panel's Probe light - off when open, on when the clip touches the
   foil. **Do this with Limit Switch Type on NC and again on NO: the
   probe must work the same both times**, and the limit switches must
   still follow the setting.
2. Leave the clip and foil apart, run the steppers and the cutting
   frame's motor: the Probe light must stay off (noise check, with and
   without the debounce). A flicker would also stop a running job.
3. Foil on a piece of wood, clip on a stopped cutter. MDI:
   `G91 G38.2 Z-0.1 F2` - stops on touch, #5063 holds the Z where it
   touched. Repeat 5 times: how far apart are the readings?
4. Same move with the clip off the cutter, **clear of the work** -
   errors at the end of the move.
5. Foil touching the chuck - the Probe light is on before any move,
   and G38.2 refuses to start (probe already tripped).
6. `G10 L20 P1 Z[0.0006 + #5422 - #5063]`, then back off and return to
   Z0 slowly: the cutter should just reach the wood's surface.
7. The X example on the side of the work, in G8.
8. Restart: confirm the limit jacks, Pause button and E-stop still
   behave as before.
