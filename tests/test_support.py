# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""The harness itself, where a fault in it would stop the whole run."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from support import CURSES_SCREENS

_LARGE_SCREENS = """
import curses
from support import with_curses_screen

def fill(stdscr):
    rows, cols = stdscr.getmaxyx()
    for y in range(rows):
        for x in range(cols - 1):
            stdscr.addstr(y, x, "ab"[x % 2], curses.color_pair(1 + x % 2))
    stdscr.refresh()

for _ in range(10):
    with_curses_screen(100, 300, fill)
print("done")
"""


@pytest.mark.skipif(not CURSES_SCREENS, reason="no curses screens here")
def test_a_screen_after_a_large_picture_does_not_hang():
    """MC-047: ``initscr()`` repaints the last picture holding the GIL.

    In a process of its own, because the hang cannot be ended from inside:
    ``subprocess.run`` kills it when the time is up.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.pathsep.join([here, os.path.dirname(here)])
    done = subprocess.run([sys.executable, "-c", _LARGE_SCREENS],
                          env={**os.environ, "PYTHONPATH": path},
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert done.stdout.endswith("done\n")
