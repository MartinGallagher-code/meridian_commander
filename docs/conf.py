# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher

# Sphinx configuration for the Read the Docs manual.
#
# The project's website is built from site/ instead (site/build.py, published
# by .github/workflows/pages.yml at each release), so nothing here is served
# anywhere but Read the Docs.  The manual's front-page picture is one the site
# takes of the running app, linked by its address on the site.

import os
import sys

# The API reference imports the package. Read the Docs installs it with pip,
# but this lets a plain local `sphinx-build` work from a checkout too.
sys.path.insert(0, os.path.abspath(".."))

from meridian_commander import __version__

project = "Meridian Commander"
author = "Martin J. Gallagher"
copyright = "2026, Martin J. Gallagher"
version = __version__
release = __version__

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.viewcode",
    "sphinx_rtd_theme",
]

exclude_patterns = ["_build"]

# The tutorial links to section anchors GitHub-style; generate matching ones.
myst_heading_anchors = 3

autodoc_member_order = "bysource"

html_theme = "sphinx_rtd_theme"
html_theme_options = {
    "collapse_navigation": False,
}

# The look: Turbo C++'s help window, over the theme (docs/_static/tv.css).
# System monospace only; nothing is loaded from anywhere else.
html_static_path = ["_static"]
html_css_files = ["tv.css"]
html_favicon = "_static/dial.svg"
html_logo = "_static/dial.svg"
html_title = f"Meridian Commander {version} manual"
html_theme_options["style_nav_header_background"] = "#aaaaaa"
exclude_patterns += ["_static"]
