#######################################################################
#                         Rosetta                                     #
#######################################################################
#
# File:
#   Rosetta_Web/rosette_web.py
#
# Purpose:
#   TRIAL - the Rosette Designer as a web page. This is the part between
#   the page (rosette_web.html) and the Designer's own Python, all of it
#   running in the browser (Pyodide). The rosettes, the G-code and the
#   STL, STEP and SVG files come from the same files the Pi runs,
#   unchanged: rosetta_rosettes.py and rosetta_rosette_3d.py. The notes,
#   setting ranges, the wording under the drawings and the drawings
#   themselves are taken out of Rosetta_Rosette_Designer.py (_borrow),
#   whose window can't run in a browser, so there is no second copy to
#   keep in step. The drawing methods draw on a Recorder, which stands
#   in for the window's cairo context; the page plays its list back.
#
#   build_rosette_web.py puts it all into one HTML file.
#
# Version
#   0.1 - 29 December 2026 - first trial
#
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.
# MIT/X Consortium License - see rosetta_rosettes.py.
#######################################################################

import ast
import html
import json
import math
import os
import types

import numpy

import rosetta_rosettes as rr
import rosetta_rosette_3d as r3d

CONSTANTS = ("MADE_BY", "NO_CHECK_CIRCLE", "LENGTH_KEYS", "FEED_KEYS", "RANGES", "PRINT_RANGES", "NOTES",
             "AXIS_INK", "INK", "GUIDE", "BACKGROUND", "WOOD", "FIRST_HEADINGS", "ELLIPSE_HEADING",
             "WRAP_HEADING", "PUMP_HEADING")
WINDOW_METHODS = ("_convert", "_axis_limit", "_update_info", "_number", "_duration", "_lateral_axis",
                  "_draw_profile", "_draw_cut", "_depths", "_depth_shade", "_stroke_path", "_draw_face",
                  "_draw_side", "_check_circle_values")
PRINT_METHODS = ("_same", "_update_message", "_draw", "_size_text")


def _borrow(class_name, methods):
    """The constants of Rosetta_Rosette_Designer.py, and these methods of one of its classes."""
    path = os.path.join(os.path.dirname(os.path.abspath(rr.__file__)), "Rosetta_Rosette_Designer.py")
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    body = [node for node in tree.body if isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", "") in CONSTANTS]
    window = next(node for node in tree.body
                  if isinstance(node, ast.ClassDef) and node.name == class_name)
    body += [node for node in window.body if isinstance(node, ast.FunctionDef) and node.name in methods]
    space = {"rr": rr, "r3d": r3d, "numpy": numpy, "math": math,
             "GLib": types.SimpleNamespace(markup_escape_text=html.escape)}
    exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), space)
    missing = [name for name in CONSTANTS + methods if name not in space]
    if missing:
        raise RuntimeError("Not found in Rosetta_Rosette_Designer.py: " + ", ".join(missing))
    return space


D = _borrow("DesignerWindow", WINDOW_METHODS)
P = _borrow("PrintDialog", PRINT_METHODS)

PREFIXES = ("", rr.WRAP, rr.SECOND)
# Shapes each rosette doesn't offer, as RosetteControls.
LEFT_OUT = {"": ("none",), rr.SECOND: ("none", "ellipse"), rr.WRAP: ("ellipse",)}

# What the web page does differently from the Pi: (the Designer's words, the page's).
WEB_NOTES = (
    ("Save G-code puts the program in the gcode folder.",
     "Save G-code downloads the program to this computer. Copy it to Rosetta's gcode folder - on a USB "
     "stick, for example - and open it there."),
    (", in the Rosettes folder in Documents. Both are in millimetres",
     ". Each has its own button, and downloads to this computer. Both are in millimetres"),
    ("It goes in the Rosettes folder in Documents, and its size", "It downloads to this computer, and its size"),
)


def notes():
    found = [{"heading": heading, "text": text, "anchor": anchor} for heading, text, anchor in D["NOTES"]]
    for old, new in WEB_NOTES:
        changed = [note for note in found if old in note["text"]]
        if not changed:
            raise RuntimeError("Not in Rosetta_Rosette_Designer.py's NOTES any more: " + old)
        for note in changed:
            note["text"] = note["text"].replace(old, new)
    return found


class Recorder:
    """Stands in for a cairo context: a list of numbers the page plays
    back on a canvas (PLAY in rosette_web.html has the same codes)."""

    def __init__(self):
        self.ops, self.texts = [], []
        self.point, self.size = (0.0, 0.0), 10.0

    def set_source_rgb(self, r, g, b):
        self.ops += (0, r, g, b)

    def set_line_width(self, width):
        self.ops += (1, width)

    def move_to(self, x, y):
        self.point = (x, y)
        self.ops += (2, x, y)

    def line_to(self, x, y):
        self.ops += (3, x, y)

    def arc(self, x, y, radius, start, end):
        self.ops += (4, x, y, radius, start, end)

    def arc_negative(self, x, y, radius, start, end):
        self.ops += (5, x, y, radius, start, end)

    def stroke(self):
        self.ops.append(6)

    def fill(self):
        self.ops.append(7)

    def close_path(self):
        self.ops.append(8)

    def rectangle(self, x, y, width, height):
        self.ops += (9, x, y, width, height)

    def show_text(self, text):
        self.ops += (10, self.point[0], self.point[1], len(self.texts), self.size)
        self.texts.append(text)

    def set_line_cap(self, cap):
        self.ops += (11, cap)

    def new_path(self):
        self.ops.append(12)

    def paint(self):
        self.ops.append(13)

    def set_fill_rule(self, rule):
        pass                    # always 0 (winding), a canvas's own

    def set_font_size(self, size):
        self.size = size

    def text_extents(self, text):
        return types.SimpleNamespace(width=0.5 * self.size * len(text))


def _record(draw, size):
    """(numbers, texts) for one of the Designer's draw methods."""
    area = types.SimpleNamespace(get_allocated_width=lambda: size[0], get_allocated_height=lambda: size[1])
    recorder = Recorder()
    if min(size) > 60:
        draw(area, recorder)
    return numpy.array(recorder.ops, dtype="float32"), recorder.texts


class _Label:
    """Stands in for a Gtk.Label."""
    markup = ""

    def set_markup(self, text):
        self.markup = text


class Printer:
    """PrintDialog without its window: Save for 3D Printing, or Save as SVG."""

    def __init__(self, design, svg):
        self.svg = svg
        self.units = design["units"]
        self.message = _Label()
        self.can_save = False
        self.save_button = types.SimpleNamespace(set_sensitive=self._set_can_save)
        # STL and STEP each have a button here, so both are always on offer.
        self.design = dict(design, print_stl=True, print_step=True)
        if svg:
            self.design["print_axis"] = "X"
        if self.design["print_machine"] != "other":
            self.design.update(r3d.machine_values(self.design, self.design["print_machine"]))
        self._work_out()

    def _set_can_save(self, ok):
        self.can_save = bool(ok)

    def change(self, values):
        """As PrintDialog._changed: a machine fills in its values, and a
        value of one's own makes the machine Other."""
        d = self.design
        changed = [key for key, value in values.items() if value is not None and key.startswith("print_")
                   and not self._same(value, d[key])]
        d.update({key: values[key] for key in changed})
        if "print_machine" in changed:
            d.update(r3d.machine_values(d, d["print_machine"]))
        else:
            usual = r3d.machine_values(d, d["print_machine"])
            if any(key in usual and not self._same(usual[key], d[key]) for key in changed if key != "print_axis"):
                d["print_machine"] = "other"
        self._work_out()

    def _work_out(self):
        self.design = rr.clean_design(self.design)
        try:
            self.geo = r3d.Rosette3D(self.design, flat=self.svg)
            self.printed = self.geo if self.svg else r3d.Rosette3D(self.design, printed=True)
        except Exception as e:      # as PrintDialog: never leave it unusable
            self.geo = self.printed = None
            print("Rosette Designer: 3D shape failed: %r" % (e,))
        self._update_message()


for _name in PRINT_METHODS:
    setattr(Printer, _name, P[_name])


class Designer:
    """The Designer without its window: holds the design, as DesignerWindow does."""

    def __init__(self):
        self.units = "inch"
        self.settings = {"axes": {}}
        self.info, self.profile_title, self.cut_title = _Label(), _Label(), _Label()
        self.sizes = {"profile": (400, 170), "cut": (400, 380), "print": (380, 380)}
        self.printer = None
        self.design = rr.clean_design({})

    def _assigned_roles(self):
        return {"X", "Z", "C"}      # the machine isn't known here

    # ----- the page's calls: each takes and returns JSON -----

    def start(self, saved, sizes):
        """The last design used on this computer, if any."""
        self.sizes.update(sizes)
        try:
            saved = json.loads(saved) if saved else {}
            design = rr.clean_design(saved.get("design") or {})
            self._speeds(saved.get("speeds") or {})
        except (ValueError, AttributeError, TypeError):
            design = rr.clean_design({})
        self.units = design["units"]
        self.design = design
        shapes = {prefix: [(key, rr.SHAPES[key][0]) for key in
                           sorted(rr.SHAPE_IDS, key=lambda key: key != "none") if key not in LEFT_OUT[prefix]]
                  for prefix in PREFIXES}
        return dict(self._shown(), shapes=shapes, notes=notes(), ranges=D["RANGES"],
                    print_ranges=D["PRINT_RANGES"],
                    machines=[(key, name) for key, (name, _) in r3d.MACHINES.items()])

    def update(self, form):
        """The form has changed."""
        self._read(form)
        return self._shown()

    def resize(self, sizes):
        """Only the drawings again, at the page's new size."""
        self.sizes.update(sizes)
        return {"drawings": self._drawings()}

    def new(self):
        return self._use(self._convert(rr.clean_design({}), self.units))

    def set_units(self, units):
        factor = 25.4 if units == "mm" else 1.0 / 25.4
        if units != self.units:
            for axis in ("X", "Z"):
                limit = self.settings["axes"].get(axis)
                if limit:
                    limit["max_speed"] *= factor
        design = self._convert(self.design, units)
        self.units = units
        return self._use(design)

    def phase_unit(self, prefix, unit):
        """The same phase, shown in the other unit."""
        return self._use(rr.clean_design(dict(self.design, **{prefix + "phase_unit": unit})))

    def straight(self, prefix):
        d = self.design
        amplitude = rr.straight_sides_amplitude(rr.rosette(d, prefix), d["preview_radius"], d["radius_at"])
        low, high = D["RANGES"][self.units]["amplitude"][:2]
        return self._use(rr.clean_design(dict(d, **{prefix + "amplitude": min(max(amplitude, low), high)})))

    def open(self, name, text):
        path = "/tmp/opened.ngc"
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        design = rr.design_from_file(path)
        if design is None:
            return {"error": name + " wasn't saved by the Rosette Designer, so there's no design in it to open."}
        return self._use(self._convert(design, self.units))

    def machine(self, name, text):
        """Max Speeds and units from a RosettaSet_v1.ini or an exported settings file."""
        try:
            settings = json.loads("\n".join(line for line in text.splitlines()
                                            if not line.lstrip().startswith("#")))
            axes = settings["axes"]
            speeds = {axis: float(axes[axis]["max_speed"]) for axis in ("X", "Z", "C")
                      if (axes.get(axis) or {}).get("max_speed")}
            if not speeds:
                raise KeyError("max_speed")
        except (ValueError, KeyError, TypeError, AttributeError):
            return {"error": name + " has no Max Speeds for X, Z or C in it. Choose the machine's "
                                    "RosettaSet_v1.ini, or a settings file saved by Rosetta Settings."}
        self.set_units({"Metric": "mm", "Imperial": "inch"}.get(settings.get("measurement_system"), self.units))
        self._speeds(speeds)
        return self._shown()

    def suggest_name(self):
        return {"name": rr.default_file_name(self.design)}

    def save(self, name):
        name = self._file_name(name, ".ngc")
        if rr.name_is_reserved(name):
            return {"error": "A G-code file's name must not start with \"Rosetta\" (any case) or be M100 to "
                             "M199 - LinuxCNC would run it in place of Rosetta's own. Please choose another "
                             "name."}
        return {"name": name, "text": rr.gcode(self.design)}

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

    # Save for 3D Printing and Save as SVG

    def print_open(self, svg):
        if svg and "X" not in r3d.print_axes(self.design):
            return {"error": "An SVG is a flat outline, and a pumping rosette's pattern is in the height of "
                             "its rim - its outline is a plain circle. Use Save for 3D Printing instead, or "
                             "set Motion to Rocking to save this pattern as a rocking rosette."}
        self.printer = Printer(self.design, svg)
        return self._print_shown()

    def print_change(self, values, sizes):
        self.sizes.update(sizes)
        self.printer.change(values)
        return self._print_shown()

    def print_name(self, kind):
        return {"name": r3d.default_name(self.printer.design, self.printer.geo.axis) + "." + kind}

    def print_save(self, kind, name):
        """The STL, STEP or SVG file itself, as bytes, and what to say about it."""
        printer = self.printer
        name = self._file_name(name, "." + kind)
        base = os.path.splitext(name)[0]
        folder = "/tmp/rosettes"
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, base + "." + kind)
        try:
            if kind == "svg":
                geo = r3d.save_svg(printer.design, path)
            else:
                _, geo = r3d.save(printer.design, folder, base, printer.geo.axis, kind == "stl", kind == "step")
            with open(path, "rb") as f:
                data = f.read()
            os.remove(path)
        except (OSError, ValueError) as e:
            return {"error": str(e)}
        size = printer._size_text(geo)
        if kind == "svg":
            message = ("It is at true size - %s. Check that size after opening it in your laser's or router's "
                       "software: some programs scale an SVG." % size)
        else:
            message = "The file is in millimetres - %s." % size
            if kind == "stl":
                message += " If your slicer asks what units the STL is in, choose millimetres."
            if geo.kind == "pump":
                message += ("\n\nPumping rosette: print it at the smallest layer height your printer can, and "
                            "use a rubber that rides over the ridges left (e.g. one with a roller bearing on "
                            "its nose).")
        return {"name": os.path.basename(path), "message": message,
                "file": numpy.frombuffer(data, dtype="uint8")}

    # ----- inside -----

    @staticmethod
    def _file_name(name, extension):
        name = name.strip().replace("/", "-").replace("\\", "-") or "Rosette"
        return name if name.lower().endswith(extension) else name + extension

    def _speeds(self, speeds):
        self.settings = {"axes": {axis: {"max_speed": float(speeds[axis])} for axis in ("X", "Z", "C")
                                  if speeds.get(axis) and float(speeds[axis]) > 0}}

    def _use(self, design):
        self.design = design
        return self._shown()

    @staticmethod
    def _whole(ros):
        """A whole repeat in the unit the phase is shown in, as RosetteControls."""
        if ros["phase_unit"] == "deg":
            return 360.0 / rr.repeats(ros)
        return 100.0 * rr.count_per_repeat(ros["shape"], ros["lobes"])

    def _read(self, form):
        """As DesignerWindow._read_form; a box that isn't a number (None) keeps its last value."""
        self._speeds(form.pop("speeds", {}))
        phases = form.pop("phases", {})
        values = dict(self.design, **{key: v for key, v in form.items() if v is not None})
        values["units"] = self.units
        design = rr.clean_design(values)        # whole groups of lobes, which the phase needs
        for prefix, phase in phases.items():
            if phase is not None:
                design[prefix + "phase"] = min(phase / self._whole(rr.rosette(design, prefix)), 1.0)
        self.design = rr.clean_design(design)

    def _rosettes(self):
        """How each rosette's controls are shown, as DesignerWindow._changed and
        RosetteControls.update_sensitivity."""
        d = self.design
        ellipse, both = rr.ellipse_base(d) is not None, d["motion"] == "both"
        first = D["ELLIPSE_HEADING"] if d["shape"] == "ellipse" else D["FIRST_HEADINGS"][d["motion"]]
        found = {}
        for prefix, shown, heading in (("", True, first), (rr.WRAP, ellipse, D["WRAP_HEADING"]),
                                       (rr.SECOND, both, D["PUMP_HEADING"])):
            ros = rr.rosette(d, prefix)
            per = 1 if ros["shape"] == "holtz_s" else rr.count_per_repeat(ros["shape"], ros["lobes"])
            whole = self._whole(ros)
            axis = "Z" if prefix == rr.SECOND or (not prefix and d["motion"] == "pump") else "X"
            found[prefix] = {
                "shown": shown, "heading": heading, "lobe_step": per,
                "waves": ros["shape"] not in ("ellipse", "none"),
                "phase": ros["phase"] * whole, "phase_max": whole,
                "straight": (ros["shape"] == "polygon" and not ros["invert"] and prefix != rr.WRAP
                             and axis == "X" and d["surface"] == "face")}
        return found

    def _drawings(self):
        return [_record(self._draw_profile, self.sizes["profile"]), _record(self._draw_cut, self.sizes["cut"])]

    def _shown(self):
        """Everything the page shows for the design."""
        self._update_info()
        d = self.design
        limits = {axis: self._axis_limit(axis) for axis in ("X", "Z", "C")}
        moving = sorted(set(rr.rosettes(d)) | {"C"})
        ellipse = rr.ellipse_base(d) is not None
        return {"design": d, "units": self.units, "speeds": limits, "info": self.info.markup,
                "profile_title": self.profile_title.markup, "cut_title": self.cut_title.markup,
                "no_speeds": [axis for axis in moving if not limits[axis]],
                "rosettes": self._rosettes(), "ellipse": ellipse,
                "sized": not (ellipse and d["surface"] == "face"), "drawings": self._drawings()}

    def _print_shown(self):
        printer = self.printer
        # The mounting is kept with the design; with SVG, 3D Printing's own
        # choice of rosette stays as it was.
        kept = {key: self.design[key] for key in ("print_stl", "print_step")}
        if printer.svg:
            kept["print_axis"] = self.design["print_axis"]
        self.design = dict(printer.design, **kept)
        return {"design": self.design, "print": printer.design, "svg": printer.svg,
                "both": len(r3d.print_axes(printer.design)) > 1 and not printer.svg,
                "axis": r3d.chosen_axis(printer.design),
                "pump": printer.geo is not None and printer.geo.kind == "pump",
                "message": printer.message.markup, "can_save": printer.can_save,
                "drawings": [_record(printer._draw, self.sizes["print"])]}


for _name in WINDOW_METHODS:
    setattr(Designer, _name, D[_name])

designer = Designer()


def call(name, args):
    """One call from the page: (JSON, [arrays]) - drawings and files go
    separately, as they are much quicker to pass on than text."""
    result = getattr(designer, name)(*json.loads(args))
    arrays = []
    if "drawings" in result:
        drawings = result.pop("drawings")
        arrays = [numbers for numbers, _ in drawings]
        result["texts"] = [texts for _, texts in drawings]
    if "file" in result:
        arrays = [result.pop("file")]
    return json.dumps(result), arrays
