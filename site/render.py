# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""Draw a screen of terminal cells as an SVG picture.

The cells come from :class:`meridian_commander.vt.Screen`, the emulator the
app's own terminal pane uses, so a picture is exactly what the app wrote to a
terminal.  Each cell is drawn on a fixed grid rather than left to a font:

- **Backgrounds** are rectangles, merged into runs of one colour.
- **Box-drawing characters** are strokes from the cell's centre, so the
  frames join up whatever font the reader has.  A font's own ``═`` rarely
  meets the ``║`` in the next row.
- **Shades and blocks** (``░ ▒ ▓ █ ▀ ▄ ▌ ▐``) are patterns and rectangles, so
  the desktop is the app's dotted field and a half-block image stays square.
- **Text** is one ``<text>`` per stretch without a double space, placed by its
  column and squeezed to its cells with ``textLength``.  A viewer that
  collapses runs of spaces cannot then shift the rest of a row.

Nothing here reads a file or the clock, so the same cells always give the
same bytes.
"""

from __future__ import annotations

import re
from xml.sax.saxutils import escape

from meridian_commander import vt

#: One cell, in SVG units.  VGA text cells were 9 wide; 18 high leaves room
#: for a monospace font's descenders.
CW, CH = 9, 18

#: The sixteen colours, as the EGA drew them (meridian_commander.theme uses
#: these numbers).
EGA = ("#000000", "#aa0000", "#00aa00", "#aa5500", "#0000aa", "#aa00aa",
       "#00aaaa", "#aaaaaa", "#555555", "#ff5555", "#55ff55", "#ffff55",
       "#5555ff", "#ff55ff", "#55ffff", "#ffffff")

#: A terminal's own colours, for a cell that names none.
DEFAULT_FG, DEFAULT_BG = "#aaaaaa", "#000000"

FONT = "DejaVu Sans Mono, Menlo, Consolas, Liberation Mono, monospace"

#: Box drawing as strokes out of the cell's centre: (up, down, left, right),
#: each 0 (none), 1 (a single line) or 2 (a double line).
BOX = {
    "─": (0, 0, 1, 1), "│": (1, 1, 0, 0), "┌": (0, 1, 0, 1), "┐": (0, 1, 1, 0),
    "└": (1, 0, 0, 1), "┘": (1, 0, 1, 0), "├": (1, 1, 0, 1), "┤": (1, 1, 1, 0),
    "┬": (0, 1, 1, 1), "┴": (1, 0, 1, 1), "┼": (1, 1, 1, 1),
    "═": (0, 0, 2, 2), "║": (2, 2, 0, 0), "╔": (0, 2, 0, 2), "╗": (0, 2, 2, 0),
    "╚": (2, 0, 0, 2), "╝": (2, 0, 2, 0), "╠": (2, 2, 0, 2), "╣": (2, 2, 2, 0),
    "╦": (0, 2, 2, 2), "╩": (2, 0, 2, 2), "╬": (2, 2, 2, 2),
    "╡": (1, 1, 2, 0), "╞": (1, 1, 0, 2), "╢": (2, 2, 1, 0), "╟": (2, 2, 0, 1),
    "╤": (0, 1, 2, 2), "╧": (1, 0, 2, 2), "╒": (0, 1, 0, 2), "╕": (0, 1, 2, 0),
    "╘": (1, 0, 0, 2), "╛": (1, 0, 2, 0), "╓": (0, 2, 0, 1), "╖": (0, 2, 1, 0),
    "╙": (2, 0, 0, 1), "╜": (2, 0, 1, 0),
    "╥": (0, 2, 1, 1), "╨": (2, 0, 1, 1), "╪": (1, 1, 2, 2), "╫": (2, 2, 1, 1),
}

#: Block characters as a rectangle inside the cell: (x, y, width, height).
BLOCKS = {
    "█": (0, 0, CW, CH), "▀": (0, 0, CW, CH / 2), "▄": (0, CH / 2, CW, CH / 2),
    "▌": (0, 0, CW / 2, CH), "▐": (CW / 2, 0, CW / 2, CH),
}

#: The small shapes the frames and scrollbars use, drawn rather than typed.
SHAPES = "▲▼■◄►"

#: The dots of each shade, inside one cell.  ░ is the app's desktop.
SHADE_DOTS = {
    "░": [(1, 1), (5, 4), (1, 7), (5, 10), (1, 13), (5, 16)],
    "▒": [(x, y) for y in range(0, CH, 3)
          for x in ((0, 4, 8) if (y // 3) % 2 else (2, 6))],
    "▓": [(x, y) for y in range(0, CH, 2)
          for x in range(0 if (y // 2) % 2 else 1, CW, 2)],
}

#: What a wide character's second cell holds, while a row is being split.
_WIDE = "\0"

_NOT_TEXT = set(BOX) | set(BLOCKS) | set(SHADE_DOTS) | set(SHAPES)


def colour(number: int, default: str) -> str:
    """The colour ``number`` names, as ``#rrggbb``.

    ``vt.DEFAULT`` is the terminal's own colour, ``vt.RGB`` marks a 24-bit
    one, 0-15 are the EGA colours and 16-255 the xterm cube and greys.
    """
    if number == vt.DEFAULT:
        return default
    if number & vt.RGB:
        return "#%06x" % (number & 0xFFFFFF)
    if number < 16:
        return EGA[number]
    if number < 232:
        number -= 16
        level = (0, 95, 135, 175, 215, 255)
        return "#%02x%02x%02x" % (level[number // 36], level[number // 6 % 6],
                                  level[number % 6])
    grey = 8 + (number - 232) * 10
    return "#%02x%02x%02x" % (grey, grey, grey)


def inks(attr) -> tuple[str, str]:
    """A cell's (foreground, background), with reverse video applied.

    Reverse swaps the two after the defaults are filled in: a reversed cell
    that names no colours is grey on black turned round, black on grey,
    which is how a monochrome terminal draws the menu and key bars.
    """
    fg, bg, flags = attr
    ink, paper = colour(fg, DEFAULT_FG), colour(bg, DEFAULT_BG)
    return (paper, ink) if flags & vt.REVERSE else (ink, paper)


def cells(screen) -> list[tuple[list[str], list[tuple[int, int, int]]]]:
    """Copy a ``vt.Screen``'s rows as (characters, attributes) pairs."""
    return [(list(line.chars), list(line.attrs)) for line in screen.lines]


def text(rows) -> str:
    """The screen as plain text, a line per row, trailing spaces dropped."""
    return "\n".join("".join(c or "" for c in chars).rstrip()
                     for chars, _ in rows)


def _box(x: float, y: float, spec) -> str:
    """The path of one box-drawing character in the cell at ``x``, ``y``."""
    up, down, left, right = spec
    cx, cy = x + CW / 2, y + CH / 2
    gap = 1.6           # half the space between the strokes of a double line
    vertical, horizontal = max(up, down), max(left, right)
    # A double corner (╔ ╗ ╚ ╝): the inner stroke is shorter than the outer.
    corner = (vertical == 2 and horizontal == 2
              and bool(up) != bool(down) and bool(left) != bool(right))
    out = []
    # Only the directions the character has: a straight ═ or ║ has no
    # stroke across it.  A stem meeting a double line stops at its near
    # stroke (╤ starts at the lower line, ╢ ends at the left one).
    for d in ((-gap, gap) if vertical == 2 else (0,)) if up or down else ():
        if corner:
            s = 1 if right else -1
            top = y if up else cy + d * s
            bottom = y + CH if down else cy - d * s
        else:
            g = gap if horizontal == 2 else 0
            top = y if up else cy + g
            bottom = y + CH if down else cy - g
        out.append(f"M{cx + d:.1f} {top:.1f}V{bottom:.1f}")
    for d in ((-gap, gap) if horizontal == 2 else (0,)) if left or right else ():
        if corner:
            s = 1 if down else -1
            x0 = x if left else cx + d * s
            x1 = x + CW if right else cx - d * s
        else:
            g = gap if vertical == 2 else 0
            x0 = x if left else cx + g
            x1 = x + CW if right else cx - g
        out.append(f"M{x0:.1f} {cy + d:.1f}H{x1:.1f}")
    return "".join(out)


def _shape(ch: str, x: float, y: float) -> str:
    cx, cy = x + CW / 2, y + CH / 2
    return {
        "▲": f"M{cx - 3.5} {cy + 3}L{cx} {cy - 3.5}L{cx + 3.5} {cy + 3}Z",
        "▼": f"M{cx - 3.5} {cy - 3}L{cx} {cy + 3.5}L{cx + 3.5} {cy - 3}Z",
        "■": f"M{cx - 3} {cy - 3}h6v6h-6Z",
        "◄": f"M{cx + 3} {cy - 3.5}L{cx - 3.5} {cy}L{cx + 3} {cy + 3.5}Z",
        "►": f"M{cx - 3} {cy - 3.5}L{cx + 3.5} {cy}L{cx - 3} {cy + 3.5}Z",
    }[ch]


def svg(rows, title: str) -> str:
    """The SVG of ``rows`` (from :func:`cells`), titled ``title``.

    ``title`` is the picture's accessible name and its tooltip.
    """
    height_cells = len(rows)
    width_cells = max((len(chars) for chars, _ in rows), default=0)
    w, h = width_cells * CW, height_cells * CH
    rects: list[str] = []        # backgrounds, blocks and shapes
    texts: list[str] = []
    strokes: dict[str, list[str]] = {}
    shades: dict[tuple[str, str], list[str]] = {}
    for row, (chars, attrs) in enumerate(rows):
        y = row * CH
        cols = len(chars)
        col = 0
        while col < cols:                    # backgrounds, in runs
            paper = inks(attrs[col])[1]
            end = col + 1
            while end < cols and inks(attrs[end])[1] == paper:
                end += 1
            if paper != DEFAULT_BG:
                rects.append(f'<rect x="{col * CW}" y="{y}" width="{(end - col) * CW}" '
                             f'height="{CH}" fill="{paper}"/>')
            col = end
        col = 0
        while col < cols:                    # what is drawn on them
            ch = chars[col]
            ink = inks(attrs[col])[0]
            x = col * CW
            if ch in BOX:
                strokes.setdefault(ink, []).append(_box(x, y, BOX[ch]))
            elif ch in SHADE_DOTS:
                shades.setdefault((ch, ink), []).append(f"{x},{y}")
            elif ch in BLOCKS:
                bx, by, bw, bh = BLOCKS[ch]
                rects.append(f'<rect x="{x + bx:g}" y="{y + by:g}" width="{bw:g}" '
                             f'height="{bh:g}" fill="{ink}"/>')
            elif ch in SHAPES:
                rects.append(f'<path d="{_shape(ch, x, y)}" fill="{ink}"/>')
            elif ch and ch != " " and not attrs[col][2] & vt.INVISIBLE:
                end = _text_run(chars, attrs, col, y, texts)
                col = end
                continue
            col += 1
    defs, uses = [], []
    for index, ((ch, ink), places) in enumerate(shades.items()):
        dots = "".join(f'<rect x="{a}" y="{b}" width="1.6" height="1.6" fill="{ink}"/>'
                       for a, b in SHADE_DOTS[ch])
        defs.append(f'<pattern id="p{index}" width="{CW}" height="{CH}" '
                    f'patternUnits="userSpaceOnUse">{dots}</pattern>')
        uses.extend(f'<rect x="{p.split(",")[0]}" y="{p.split(",")[1]}" width="{CW}" '
                    f'height="{CH}" fill="url(#p{index})"/>' for p in places)
    paths = "".join(f'<path d="{"".join(parts)}" stroke="{ink}" stroke-width="1.4" '
                    f'fill="none"/>' for ink, parts in strokes.items())
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'width="{w}" height="{h}" role="img" aria-label="{escape(title, {chr(34): "&quot;"})}" '
        f'font-family="{FONT}" font-size="15">'
        f'<title>{escape(title)}</title><defs>{"".join(defs)}</defs>'
        f'<rect width="{w}" height="{h}" fill="{DEFAULT_BG}"/>'
        f'<g shape-rendering="crispEdges">{"".join(rects)}</g>'
        f'{"".join(uses)}{paths}{"".join(texts)}</svg>\n')


def _text_run(chars, attrs, start: int, y: int, out: list[str]) -> int:
    """Write the text from ``start`` that shares its attribute; return its end.

    A wide character fills two cells, the second of them empty in
    ``vt.Screen``.  It is kept as a placeholder while the run is split, so
    each stretch's ``textLength`` counts the cells it really covers.
    """
    attr = attrs[start]
    end = start
    run = []
    while end < len(chars) and attrs[end] == attr and chars[end] not in _NOT_TEXT:
        run.append(chars[end] or _WIDE)
        end += 1
    ink = inks(attr)[0]
    flags = attr[2]
    weight = ' font-weight="bold"' if flags & vt.BOLD else ""
    style = ' font-style="italic"' if flags & vt.ITALIC else ""
    decoration = []
    if flags & vt.UNDERLINE:
        decoration.append("underline")
    if flags & vt.STRIKE:
        decoration.append("line-through")
    deco = f' text-decoration="{" ".join(decoration)}"' if decoration else ""
    dim = ' opacity="0.6"' if flags & vt.DIM else ""
    for match in re.finditer(r"[^ ]+(?: [^ ]+)*", "".join(run)):
        stretch = match.group()
        x = (start + match.start()) * CW
        out.append(f'<text x="{x}" y="{y + CH - 5}" fill="{ink}" '
                   f'textLength="{len(stretch) * CW}" lengthAdjust="spacingAndGlyphs"'
                   f'{weight}{style}{deco}{dim}>{escape(stretch.replace(_WIDE, ""))}</text>')
    return end
