#!/usr/bin/env python3
#######################################################################
#                         Rosetta                                     #
#######################################################################
#
# File:
#   Rosetta_Web/build_rosette_web.py
#
# Purpose:
#   TRIAL - makes Rosetta-Rosette-Designer.html, the Rosette Designer
#   as one web page: the page (rosette_web.html), the Designer's own
#   Python files, the fonts and the logo, all in one file. Run it again
#   after changing any of them:
#
#       python3 Rosetta_Web/build_rosette_web.py
#
#   The page fetches Python for browsers (Pyodide) from the Internet
#   each time it's opened (the browser keeps a copy).
#
# Version
#   0.1 - 29 December 2026 - first trial
#
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.
# MIT/X Consortium License - see Rosetta_Display/rosetta_rosettes.py.
#######################################################################

import os

from build_geochuck_web import DISPLAY, HERE, build

SOURCES = [os.path.join(DISPLAY, name) for name in (
    "rosetta_rosettes.py", "rosetta_rosette_3d.py", "Rosetta_Rosette_Designer.py")]
SOURCES.append(os.path.join(HERE, "rosette_web.py"))
OUTPUT = os.path.join(HERE, "Rosetta-Rosette-Designer.html")


def main():
    build("rosette_web.html", SOURCES, OUTPUT)


if __name__ == "__main__":
    main()
