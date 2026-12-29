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
#                         Rosetta                                     #
#######################################################################
#
# File:
#   docs/build_manuals.py
#
# Purpose:
#   Refreshes the parts of the offline manuals (Rosetta_User_Manual/,
#   Rosetta_Gcode_Library/) that are made from the pages themselves.
#   Run it after editing, adding or renaming a manual page, and at every
#   release (after the version label in Rosetta_Panel_v1.ui changes):
#
#       python3 docs/build_manuals.py
#
#   It writes, in both folders:
#     - search-index.js: every page's title, headings and text, for the
#       search box in the header (rosetta-docs.js). A script file, not
#       JSON, so it loads from file:// with no web server.
#     - each page's Previous / Next links (between <!--pager--> and
#       <!--/pager-->), in the order of that manual's contents page
#       (index.html). Pages the contents page doesn't link get none.
#     - each page's version line under the title in the header (between
#       <!--version--> and <!--/version-->). User Manual: the same text
#       as the programs show, OS_Version_Label in
#       Rosetta_Display/Rosetta_Panel_v1.ui. G-code Library: "Programs
#       updated" and the newest date among its programs' versions.
#     - G-code Library: on each page that downloads Gcode/X.ngc, X.ngc's
#       version and compatibility (between <!--program-version--> and
#       <!--/program-version-->, added above the download link), read
#       from the program's header lines
#         ( Version 1.0, 17 December 2026 ... )
#         ( Compatibility: ... )   - and any following "(   ..." lines
#       A program with no Compatibility line gets DEFAULT_COMPATIBILITY.
#     - G-code Library contents page: " - ver x.x" beside each link to a
#       program's page (<span class="program-ver">).
#   It also rebuilds the two Designers' web pages (Rosetta_Web/), so
#   they have this version and its Designer code, and copies them into
#   the website's repo (Rosetta-Website, when it is beside this one, as
#   on Rich's Mac) - commit and push that repo to put them online.
#   Running it twice changes nothing the second time. Standard library
#   only, so it runs on the Pi or a Mac.
#
# Version
#   1.0 - 21 November 2026
#   1.1 - 21 November 2026 - the version line moved to the header
#   1.2 - 23 November 2026 - <wbr> joins the words either side in the
#         search index (it was read as a space)
#   1.3 - 03 December 2026 - "Rosetta" in its own font: a
#         <span class="rosetta"> joins its word to the text either side
#         in the search index, and the Previous / Next links show it too
#   1.4 - 17 December 2026 - G-code Library programs are versioned on
#         their own: each program page shows its program's Version and
#         Compatibility (from the .ngc file's header), and the library's
#         header shows the date of its newest program, not the O/S;
#         its contents page shows each program's version beside its link
#   1.5 - 29 December 2026 - rebuilds the Designers' web pages too
#
# Copyright (c) 2026-2027 Colvin Tools and Brainwave Embedded.
#
# The MIT/X Consortium License applies - see LICENSE.
#######################################################################

import datetime
import html
import json
import os
import re
import shutil
import sys
from html.parser import HTMLParser

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANUALS = (("Rosetta_User_Manual", "User Manual"),
           ("Rosetta_Gcode_Library", "G-code Library"))
PANEL_UI = os.path.join(REPO, "Rosetta_Display", "Rosetta_Panel_v1.ui")
LIBRARY = "Rosetta_Gcode_Library"
WEB = os.path.join(REPO, "Rosetta_Web")
WEBSITE = os.path.join(os.path.dirname(REPO), "Rosetta-Website")
DEFAULT_COMPATIBILITY = "No issues with any version of Rosetta have been identified."

# The system's name, shown in its logo's font (rosetta-docs.css, class
# "rosetta") - not in file names, paths or addresses (Rosetta.ini,
# ~/linuxcnc/configs/Rosetta, Rosetta_User_Manual/) or "the Rosetta login".
ROSETTA_WORD = re.compile(r"(?<![\w\-./\\~])Rosetta(?![\w\-/\\]|\.\w| login)")


def styled(title):
    '''A page title as HTML, with "Rosetta" in its own font.'''
    return ROSETTA_WORD.sub('<span class="rosetta">Rosetta</span>', html.escape(title))


class Page(HTMLParser):
    '''Title, headings (id, text) and plain text of a manual page's
    <div class="content"> (plus its <h1>), and its local links in order.'''

    SKIP = {"script", "style", "nav", "math"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.heads, self.text, self.links = "", [], [], []
        self._in_h1 = self._depth = 0
        self._content = False
        self._content_depth = 0
        self._skip = 0
        self._head = None
        self._glue = False
        self._after_data = False          # the last thing read was text
        self._in_rosetta = False          # inside <span class="rosetta">
        self._rosetta_end = False         # just after its </span>

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        adjacent, self._after_data = self._after_data, False
        if self._rosetta_end:             # another tag after </span>: not joined
            self._glue = self._rosetta_end = False
        if tag == "span" and "rosetta" in (a.get("class") or "").split():
            self._in_rosetta = True
            self._glue = self._glue or adjacent   # "Rosetta" joins text right before it
        if tag == "div" and "content" in (a.get("class") or "").split():
            self._content, self._content_depth = True, 0
        if self._content and tag == "div":
            self._content_depth += 1
        if tag in self.SKIP:
            self._skip += 1
        if tag == "h1" and not self._content and not self.title:
            self._in_h1 = 1
        if self._content and tag in ("h1", "h2", "h3") and a.get("id"):
            self._head = [a["id"], ""]
        if self._content and tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag == "wbr":
            self._glue = True             # a break point, not a space

    def handle_endtag(self, tag):
        self._after_data = False
        if self._rosetta_end:
            self._glue = self._rosetta_end = False
        if tag == "span" and self._in_rosetta:
            self._in_rosetta = False
            self._glue = self._rosetta_end = True # text right after it joins "Rosetta"
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "h1" and self._in_h1:
            self._in_h1 = 0
        if self._head and tag in ("h1", "h2", "h3"):
            self.heads.append((self._head[0], " ".join(self._head[1].split())))
            self._head = None
        if self._content and tag == "div":
            self._content_depth -= 1
            if self._content_depth == 0:
                self._content = False

    def handle_data(self, data):
        if self._in_h1:
            self.title += data
        if self._content and not self._skip:
            if self._glue and self.text:
                self.text[-1] += data
            else:
                self.text.append(data)
            if self._head:
                self._head[1] += data
        self._glue = self._rosetta_end = False
        self._after_data = True


def parse(path):
    p = Page()
    p.feed(open(path, encoding="utf-8").read())
    p.title = " ".join(p.title.split())
    return p


def version():
    m = re.search(r'id="OS_Version_Label".*?<property name="label"[^>]*>([^<]+)</property>',
                  open(PANEL_UI, encoding="utf-8").read(), re.S)
    return html.unescape(m.group(1)).strip() if m else ""


def program_info(ngc):
    '''(version, date, compatibility) from a G-code program's header.'''
    try:
        lines = open(ngc, encoding="utf-8").read().splitlines()
    except OSError:
        return None
    ver = date = None
    compat = []
    for i, line in enumerate(lines):
        m = re.match(r"\(\s*Version\s+(\d+\.\d+)[,\s-]+(\d{1,2} [A-Za-z]+ \d{4})", line)
        if m and not ver:
            ver, date = m.group(1), m.group(2)
        m = re.match(r"\(\s*Compatibility:\s*(.*?)\s*\)\s*$", line)
        if m and not compat:
            compat.append(m.group(1))
            for more in lines[i + 1:]:
                c = re.match(r"\(\s{2,}(\S.*?)\s*\)\s*$", more)
                if not c:
                    break
                compat.append(c.group(1))
    if not ver:
        return None
    return ver, date, " ".join(compat) or DEFAULT_COMPATIBILITY


def stamp_library():
    '''Program versions on the G-code Library's pages; returns its version line.'''
    base = os.path.join(REPO, LIBRARY)
    newest = None
    versions = {}
    for f in sorted(os.listdir(base)):
        if not f.endswith(".html"):
            continue
        path = os.path.join(base, f)
        text = open(path, encoding="utf-8").read()
        m = re.search(r'href="Gcode/([^"]+\.ngc)"', text)
        info = program_info(os.path.join(base, "Gcode", m.group(1))) if m else None
        if not info:
            continue
        ver, date, compat = info
        versions[f] = ver
        when = datetime.datetime.strptime(date, "%d %B %Y")
        newest = max(newest or when, when)
        block = ('<p class="program-version"><strong>Version %s</strong> - %s<br/>'
                 '<strong>Compatibility:</strong> %s</p>'
                 % (ver, date, styled(compat).replace("&#x27;", "&rsquo;")))
        new = text
        if "<!--program-version-->" not in new:
            new = new.replace('<p><a class="download"',
                              '<!--program-version--><!--/program-version-->\n<p><a class="download"', 1)
        new = replace_block(new, "program-version", block) or new
        if new != text:
            open(path, "w", encoding="utf-8").write(new)
    index = os.path.join(base, "index.html")
    text = open(index, encoding="utf-8").read()
    new = text
    for f, ver in versions.items():
        new = re.sub(r'(<a href="%s">[^<]*</a>)(?: <span class="program-ver">[^<]*</span>)?' % re.escape(f),
                     lambda m: '%s <span class="program-ver">- ver %s</span>' % (m.group(1), ver), new)
    if new != text:
        open(index, "w", encoding="utf-8").write(new)
    return "Programs updated " + newest.strftime("%d %B %Y") if newest else ""


def contents_order(folder, pages):
    '''Local pages in the order the contents page first links them.'''
    order = []
    for href in pages["index.html"].links:
        if "/" in href or href.startswith(("http", "mailto", "#")):
            continue
        name = href.split("#")[0]
        if name.endswith(".html") and name != "index.html" and name in pages and name not in order:
            order.append(name)
    return order


def replace_block(text, marker, new):
    start, end = "<!--%s-->" % marker, "<!--/%s-->" % marker
    if start in text:
        return re.sub(re.escape(start) + ".*?" + re.escape(end), lambda m: start + new + end, text, flags=re.S)
    return None


def designer_pages():
    '''Rebuilds the Designers' web pages and copies them to the website's repo.'''
    sys.path.insert(0, WEB)
    import build_geochuck_web
    import build_rosette_web
    for page, folder in ((build_geochuck_web, "GeometricChuckDesigner"),
                         (build_rosette_web, "RosetteDesigner")):
        page.main()
        if not os.path.isdir(WEBSITE):
            print("  Rosetta-Website isn't beside this repo - not copied to the website.")
            continue
        target = os.path.join(WEBSITE, folder, "index.html")
        old = open(target, "rb").read() if os.path.exists(target) else None
        if open(page.OUTPUT, "rb").read() == old:
            print("  %s: the website's copy is already the same." % folder)
        else:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(page.OUTPUT, target)
            print("  %s: copied to Rosetta-Website - commit and push it to put it online." % folder)


def main():
    labels = {"Rosetta_User_Manual": version()}
    labels[LIBRARY] = stamp_library()
    data = {}
    for folder, name in MANUALS:
        base = os.path.join(REPO, folder)
        data[folder] = {f: parse(os.path.join(base, f))
                        for f in sorted(os.listdir(base)) if f.endswith(".html")}

    for folder, name in MANUALS:
        base = os.path.join(REPO, folder)
        pages = data[folder]

        # --- search index (paths relative to this folder) ---
        entries = []
        for other, other_name in MANUALS:
            prefix = "" if other == folder else "../%s/" % other
            for f, p in data[other].items():
                text = " ".join(" ".join(p.text).split())
                entries.append({"u": prefix + f, "m": other_name, "t": p.title,
                                "h": p.heads, "x": text})
        js = ("// Made by docs/build_manuals.py - don't edit; run it again instead.\n"
              "window.ROSETTA_SEARCH = " + json.dumps(entries, ensure_ascii=False, separators=(",", ":")) + ";\n")
        open(os.path.join(base, "search-index.js"), "w", encoding="utf-8").write(js)

        # --- previous / next, version line ---
        order = contents_order(folder, pages)
        for f in pages:
            path = os.path.join(base, f)
            text = open(path, encoding="utf-8").read()
            new = text
            if f in order:
                i = order.index(f)
                links = []
                if i > 0:
                    links.append('<a class="pager-prev" href="%s"><span>Previous</span>%s</a>'
                                 % (order[i - 1], styled(pages[order[i - 1]].title)))
                links.append('<a class="pager-contents" href="index.html"><span>%s</span>Contents</a>' % name)
                if i < len(order) - 1:
                    links.append('<a class="pager-next" href="%s"><span>Next</span>%s</a>'
                                 % (order[i + 1], styled(pages[order[i + 1]].title)))
                pager = '<nav class="pager" aria-label="Previous and next page">%s</nav>' % "".join(links)
            else:
                pager = ""
            if "<!--pager-->" not in new:
                new = new.replace("</main>", "<!--pager--><!--/pager-->\n</main>", 1)
            new = replace_block(new, "pager", pager)
            stamp = html.escape(labels[folder])
            if "<!--version-->" in new:
                new = replace_block(new, "version", stamp)
            if new != text:
                open(path, "w", encoding="utf-8").write(new)
        print("%s: %d pages, %d in contents order, search index %d KB"
              % (folder, len(pages), len(order), len(js) // 1024))
    print("Version line:", labels["Rosetta_User_Manual"] or "(not found)")
    print("G-code Library line:", labels[LIBRARY] or "(no program versions found)")
    designer_pages()


if __name__ == "__main__":
    main()
