#######################################################################
#                         Rosetta                                     #
#######################################################################
#
# File:
#   Rosetta_Web/geochuck_web.py
#
# Purpose:
#   TRIAL - the Geometric Chuck Designer as a web page. This is the part
#   between the page (geochuck_web.html) and the Designer's own Python,
#   all of it running in the browser (Pyodide). The pattern, the G-code
#   and Bazley's figures come from the same files the Pi runs, unchanged:
#   rosetta_geochuck.py, rosetta_rosettes.py and Bazley_Index.csv. The
#   notes, setting ranges and the wording under the drawings are taken
#   out of Rosetta_GeoChuck_Designer.py itself (_borrow), whose window
#   can't run in a browser, so there is no second copy to keep in step.
#
#   build_geochuck_web.py puts it all into one HTML file.
#
# Version
#   0.1 - 27 December 2026 - first trial
#   0.2 - 29 December 2026 - the Beta box opens BETA_WHY
#
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.
# MIT/X Consortium License - see rosetta_geochuck.py.
#######################################################################

import ast
import html
import json
import os
import types

import numpy

import rosetta_geochuck as gc

rr = gc.rr

CONSTANTS = ("MADE_BY", "BETA_NOTE", "BETA_TOOLTIP", "BETA_WHY", "NO_CHECK_CIRCLE", "LENGTH_KEYS", "FEED_KEYS",
             "PATTERN_KEYS", "V_LIMIT", "RANGES", "NOTES")
METHODS = ("_convert", "_path", "_update_info", "_number", "_duration", "_axis_limit",
           "_check_circle_values")


def _borrow():
    """The constants and window-free methods of Rosetta_GeoChuck_Designer.py."""
    path = os.path.join(os.path.dirname(os.path.abspath(gc.__file__)), "Rosetta_GeoChuck_Designer.py")
    with open(path) as f:
        tree = ast.parse(f.read())
    body = [node for node in tree.body if isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", "") in CONSTANTS]
    window = next(node for node in tree.body
                  if isinstance(node, ast.ClassDef) and node.name == "DesignerWindow")
    body += [node for node in window.body if isinstance(node, ast.FunctionDef) and node.name in METHODS]
    space = {"gc": gc, "rr": rr, "numpy": numpy, "math": gc.math,
             "GLib": types.SimpleNamespace(markup_escape_text=html.escape)}
    exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), space)
    missing = [name for name in CONSTANTS + METHODS if name not in space]
    if missing:
        raise RuntimeError("Not found in Rosetta_GeoChuck_Designer.py: " + ", ".join(missing))
    return space


D = _borrow()

# What the web page does differently from the Pi.
GCODE_FOLDER_NOTE = "Save G-code puts the program in the gcode folder."
WEB_SAVE_NOTE = ("Save G-code downloads the program to this computer. Copy it to Rosetta's gcode "
                 "folder - on a USB stick, for example - and open it there.")


def notes():
    found = []
    for heading, text, anchor in D["NOTES"]:
        found.append({"heading": heading, "anchor": anchor,
                      "text": text.replace(GCODE_FOLDER_NOTE, WEB_SAVE_NOTE)})
    return found


class Designer:
    """The Designer without its window: holds the design, as DesignerWindow does."""

    def __init__(self):
        self.units = "inch"
        self.settings = {"axes": {}}
        self.info = types.SimpleNamespace(set_markup=self._set_markup)
        self.markup = ""
        self.too_many = 0
        self.bad_v, self.bad_k = [], []
        self._path_cache = (None, None)
        self.design = self._good = gc.clean_design({})

    def _set_markup(self, text):
        self.markup = text

    def _assigned_roles(self):
        return {"X", "Z", "C"}      # the machine isn't known here

    # ----- the page's calls: each takes and returns JSON -----

    def start(self, saved):
        """The last design used on this computer, if any."""
        try:
            saved = json.loads(saved) if saved else {}
            design = gc.clean_design(saved.get("design") or {})
            if gc.closing_turns(design) > gc.MAX_CLOSING_TURNS:
                design = gc.clean_design({})
            self._speeds(saved.get("speeds") or {})
        except (ValueError, AttributeError, TypeError):
            design = gc.clean_design({})
        self.units = design["units"]
        self.design = self._good = design
        figures = sorted(gc.bazley_index())
        return dict(self._shown(), presets=[name for name, _ in gc.PRESETS], notes=notes(),
                    ranges=D["RANGES"], beta=D["BETA_NOTE"], beta_tip=D["BETA_TOOLTIP"], beta_why=D["BETA_WHY"],
                    stages=gc.STAGES,
                    figures=[figures[0], figures[-1]] if figures else [1, 1])

    def update(self, form):
        """The form has changed."""
        self._read(form)
        return self._shown()

    def new(self):
        return self._use(self._convert(gc.clean_design({}), self.units))

    def set_units(self, units):
        factor = 25.4 if units == "mm" else 1.0 / 25.4
        if units != self.units:
            x = self.settings["axes"].get("X")
            if x and x.get("max_speed"):
                x["max_speed"] *= factor
        design = self._convert(self.design, units)
        self.units = units
        return self._use(design)

    def set_entry(self, entry, sure):
        """Chuck settings <-> stages: the pattern stays the same where it can."""
        design = dict(self.design)
        if entry == "chuck":
            chuck = gc.stages_to_chuck(design)
            if chuck is None and not sure:
                return {"ask": True}
            design.update(chuck or {})
        design["entry"] = entry
        return self._use(gc.clean_design(design))

    def preset(self, index):
        return self._use(gc.apply_preset(self.design, int(index), 1.0 if self.units == "inch" else 25.4))

    def bazley(self, figure, size):
        values = gc.bazley_design(figure, size)
        if values is None:
            return {"error": "There is no figure %d. Roy Lindley's catalogue has Bazley's figures 1 to "
                             "200 and 220 to 3454, and simple rose patterns 3501 to 3554." % figure}
        return self._use(gc.clean_design(dict(self.design, **values)))

    def open(self, name, text):
        path = "/tmp/opened.ngc"
        with open(path, "w") as f:
            f.write(text)
        design = gc.design_from_file(path)
        if design is None:
            return {"error": name + " wasn't saved by the Geometric Chuck Designer, so there's no "
                                    "design in it to open."}
        if gc.closing_turns(design) > gc.MAX_CLOSING_TURNS:
            return {"error": name + " needs too many turns of the work to close."}
        return self._use(self._convert(design, self.units))

    def machine(self, name, text):
        """Max Speeds and units from a RosettaSet_v1.ini or an exported settings file."""
        try:
            settings = json.loads("\n".join(line for line in text.splitlines()
                                            if not line.lstrip().startswith("#")))
            axes = settings["axes"]
            speeds = {axis: float(axes[axis]["max_speed"]) for axis in ("X", "C")
                      if (axes.get(axis) or {}).get("max_speed")}
            if not speeds:
                raise KeyError("max_speed")
        except (ValueError, KeyError, TypeError, AttributeError):
            return {"error": name + " has no Max Speeds for X or C in it. Choose the machine's "
                                    "RosettaSet_v1.ini, or a settings file saved by Rosetta Settings."}
        system = settings.get("measurement_system")
        units = {"Metric": "mm", "Imperial": "inch"}.get(system, self.units)
        self.set_units(units)
        self._speeds(speeds)
        return self._shown()

    def suggest_name(self):
        """The name for Save G-code, or why it can't be saved."""
        error = self._cannot_save()
        return {"error": error} if error else {"name": gc.default_file_name(self.design)}

    def save(self, name):
        error = self._cannot_save()
        name = name.strip().replace("/", "-").replace("\\", "-")
        if not name.lower().endswith(".ngc"):
            name += ".ngc"
        if not error and gc.name_is_reserved(name):
            error = ("A G-code file's name must not start with \"Rosetta\" (any case) or be M100 to "
                     "M199 - LinuxCNC would run it in place of Rosetta's own. Please choose another name.")
        if error:
            return {"error": error}
        return {"name": name, "text": gc.gcode(self.design)}

    def check_circle(self):
        radius, x_advance, deg_per_min = self._check_circle_values()
        if radius is None or radius <= 0:
            return {"error": D["NO_CHECK_CIRCLE"]}
        units = self.design["units"]
        then = rr.check_circle_advance_text(x_advance, units)
        return {"name": rr.check_circle_file_name(radius, units),
                "text": rr.check_circle_gcode(radius, units, deg_per_min, D["MADE_BY"], x_advance,
                                              self.design["c_direction"]),
                "message": "Put the cutter just touching the work where the cut will start and run it: "
                           "C turns once and the cutter draws a circle round C's axis. It should be %s "
                           "across. If it's smaller, move X out by half the difference; if bigger, move "
                           "X in - then draw it again to check.%s"
                           % (rr.check_circle_size(radius, units), (" " + then) if then else "")}

    # ----- inside -----

    def _speeds(self, speeds):
        self.settings = {"axes": {axis: {"max_speed": float(speeds[axis])} for axis in ("X", "C")
                                  if speeds.get(axis) and float(speeds[axis]) > 0}}

    def _use(self, design):
        self.design = self._good = design
        self.too_many, self.bad_v, self.bad_k = 0, [], []
        return self._shown()

    def _read(self, form):
        """As DesignerWindow._read_form: the form's values, keeping the last
        good value for a V or k that isn't a number, and the last good
        pattern when the new one would need too many turns to close."""
        self._speeds(form.pop("speeds", {}))
        values = dict(self.design, **{key: v for key, v in form.items() if v is not None})
        values["units"] = self.units
        self.bad_v = [n for n in (1, 2) if not self._v_ok(values["v%d" % n])]
        for n in self.bad_v:
            values["v%d" % n] = self.design["v%d" % n]
        self.bad_k = []
        if values["entry"] == "stages":
            for n in range(1, gc.STAGES + 1):
                if gc.parse_k(values["k%d" % n]) is None:
                    self.bad_k.append(n)
                    values["k%d" % n] = self.design["k%d" % n]
        design = gc.clean_design(values)
        self.too_many = gc.closing_turns(design)
        if self.too_many <= gc.MAX_CLOSING_TURNS:
            self.too_many = 0
            self._good = design
        else:
            for key in D["PATTERN_KEYS"]:
                design[key] = self._good[key]
            design = gc.clean_design(design)
        self.design = design

    @staticmethod
    def _v_ok(text):
        v = gc.parse_k(text)
        return v is not None and abs(v) <= D["V_LIMIT"]

    def _cannot_save(self):
        if not gc.stages(self.design):
            return "There is no pattern: every circle's radius is 0."
        if self.too_many:
            return ("These settings would need %d turns of the work before the pattern closes - more "
                    "than %d. Use a simpler fraction for V1, V2 or k."
                    % (self.too_many, gc.MAX_CLOSING_TURNS))
        return ""

    def _shown(self):
        """Everything the page shows for the design."""
        self._update_info()
        limits = {axis: self._axis_limit(axis) for axis in ("X", "C")}
        missing = [axis for axis in ("X", "C") if not limits[axis]]
        d = self.design
        shown = {"design": d, "units": self.units, "speeds": limits, "info": self.markup,
                 "no_speeds": missing, "bad_v": self.bad_v, "bad_k": self.bad_k,
                 "too_many": self.too_many, "pattern_ok": bool(gc.stages(d)), "pattern": None}
        if gc.stages(d):
            t = numpy.linspace(0.0, 2.0 * gc.math.pi * gc.closing_turns(d), 20000)
            z = gc.points(d, t)
            angles, radii, path_z, _ = self._path()
            along = numpy.concatenate(([0.0], numpy.cumsum(numpy.abs(numpy.diff(path_z)))))
            along = along / max(along[-1], 1e-12)
            shown["pattern"] = {"x": z.real, "y": z.imag, "along": along, "radii": radii, "angles": angles}
        return shown


for _name in METHODS:
    setattr(Designer, _name, D[_name])

designer = Designer()


def call(name, args):
    """One call from the page: (JSON, [arrays]) - the drawings' arrays go
    separately, as they are much quicker to pass on than text."""
    result = getattr(designer, name)(*json.loads(args))
    pattern = result.pop("pattern", None)
    arrays = [pattern[key].astype("float32") for key in ("x", "y", "along", "radii", "angles")] if pattern else []
    return json.dumps(result), arrays
