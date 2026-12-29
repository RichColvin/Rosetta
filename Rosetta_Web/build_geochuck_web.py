#!/usr/bin/env python3
#######################################################################
#                         Rosetta                                     #
#######################################################################
#
# File:
#   Rosetta_Web/build_geochuck_web.py
#
# Purpose:
#   TRIAL - makes Rosetta-Geometric-Chuck-Designer.html, the Geometric
#   Chuck Designer as one web page: the page (geochuck_web.html), the
#   Designer's own Python files, the fonts and the logo, all in one
#   file. Run it again after changing any of them:
#
#       python3 Rosetta_Web/build_geochuck_web.py
#
#   The page fetches Python for browsers (Pyodide) from the Internet
#   each time it's opened (the browser keeps a copy).
#
# Version
#   0.1 - 27 December 2026 - first trial
#   0.2 - 29 December 2026 - build() shared with build_rosette_web.py;
#         the tab icon is the dark logo, as the manuals'
#
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.
# MIT/X Consortium License - see Rosetta_Display/rosetta_geochuck.py.
#######################################################################

import base64
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DISPLAY = os.path.join(REPO, "Rosetta_Display")
MANUAL = os.path.join(REPO, "Rosetta_User_Manual")
PYODIDE = "0.28.3"
SOURCES = [os.path.join(DISPLAY, name) for name in (
    "rosetta_geochuck.py", "rosetta_rosettes.py", "Rosetta_GeoChuck_Designer.py", "Bazley_Index.csv")]
SOURCES.append(os.path.join(HERE, "geochuck_web.py"))
OUTPUT = os.path.join(HERE, "Rosetta-Geometric-Chuck-Designer.html")


def text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def b64(*path):
    with open(os.path.join(MANUAL, *path), "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def build(template, sources, output):
    """Puts the sources, fonts and logo into the template's @@...@@ marks
    (also used by build_rosette_web.py)."""
    version = re.search(r">(O/S [^<]+)</property>", text(os.path.join(DISPLAY, "Rosetta_Panel_v1.ui"))).group(1)
    sources = json.dumps({os.path.basename(p): text(p) for p in sources}).replace("<", "\\u003c")
    values = {"PYODIDE": PYODIDE, "VERSION": version, "LOGO": b64("Images", "RosettaLogo-White.png"),
              "ICON": b64("Images", "RosettaLogo.png"),      # the browser tab's, as the manuals
              "CASLON": b64("fonts", "LibreCaslonText.woff2"),
              "BASKERVILLE": b64("fonts", "LibreBaskerville.ttf"), "SOURCES": sources}
    page = re.sub(r"@@([A-Z]+)@@", lambda m: values[m.group(1)], text(os.path.join(HERE, template))
                  .replace("@@...@@", "@@"))
    with open(output, "w", encoding="utf-8") as f:
        f.write(page)
    print("Made %s, %d KB" % (os.path.relpath(output, REPO), os.path.getsize(output) // 1024))


def main():
    build("geochuck_web.html", SOURCES, OUTPUT)


if __name__ == "__main__":
    main()
