# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""What the site says: every feature in the README, and the screens of the tour.

``MENUS`` lays the README's Features list out the way the app lays out its
menus.  Each feature is under the name its README bullet gives it, word for
word, because ``build.py`` refuses to build a page that leaves one out or names
one the README no longer has: the site cannot fall behind the app again.

The key beside each feature is checked as well: every key the page names has
to be a key the app's own F1 help names (``helptext.SECTIONS``), apart from the
few words in ``NOT_HELP_KEYS``, each with the reason it is not in the help.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

#: (README name, the key that does it, one line on what it does)
Feature = Tuple[str, str, str]

MENUS: List[Tuple[str, List[Feature]]] = [
    ("The screen", [
        ("Turbo Vision looks", "Options",
         "A grey menu bar with a clock, a shaded blue desktop, framed panes, and grey "
         "dialogs with red hot letters and green buttons. Three schemes: turbo, midnight "
         "and mono."),
        ("A menu bar that reaches everything", "Esc",
         "Every entry is something a key also does, so the menus are where you find "
         "the keys."),
        ("Two independent panes", "Tab",
         "Two locations side by side. Tab moves between them; Ctrl-U swaps them."),
        ("Or one, at full width", "z",
         "The active pane takes the desktop, and the other waits exactly as it was."),
        ("View and edit in a pane", "Options",
         "F3 and F4 open in a pane rather than full-screen, and z puts the listing "
         "beside them."),
        ("Mouse support", "click",
         "Click to select, double-click to open, the wheel to scroll, and a right-click "
         "menu of actions."),
        ("Works even when F-keys are hijacked", "1–0",
         "Every function key has a digit, and the common actions a letter."),
        ("Per-pane hidden-file toggle", ".",
         "Show or hide dotfiles in each pane on its own."),
    ]),
    ("Getting around", [
        ("Home and mirror shortcuts", "~ =",
         "~ goes to this pane's home, the remote account's on a remote pane; = points "
         "the other pane here, on the same connection."),
        ("Back and forward", "< >",
         "Each pane remembers where it has been, across servers and archives."),
        ("Search a pane by name", "/",
         "Type part of a name and the cursor jumps to it."),
        ("Filter a pane", "F",
         "Only the names that match some text or a glob; the caption says how many "
         "are hidden."),
        ("The cursor stays put", "F8",
         "After a delete the bar settles on the next entry, not back at the top."),
        ("Presets", "b",
         "Saved places, local or remote, a letter each. Never a password."),
        ("Find files", "f",
         "Search a tree by substring or glob, remote panes too, and browse the hits."),
        ("Find results in a pane", "p",
         "Every hit listed in the pane by its path, where the pane's own keys work on "
         "the real files."),
        ("Find the space", "u",
         "Each directory shows a bar for its size: follow the longest down to what is "
         "filling the disk."),
    ]),
    ("Remote", [
        ("Local and networked locations", "F2",
         "Local disk, SFTP, an SSH shell or FTP in either pane. ~/.ssh/config is read, "
         "ProxyJump included."),
        ("Terminal inside the pane", "t",
         "A real terminal in the pane's directory, local or over the pane's own SSH "
         "connection."),
        ("Containers", "p l",
         "Podman or Docker images and containers; Enter opens a shell inside a running "
         "one."),
        ("A keystroke away from your shell", "Ctrl-O",
         "Browse, quit, and your shell is left where you navigated. bash, zsh and fish."),
    ]),
    ("Copying and syncing", [
        ("Copy & move across any pair of panes", "F5 F6",
         "Local and remote in any combination, through one streaming engine, never "
         "replacing a file without asking."),
        ("Copy and move in the background", "Ctrl-B",
         "The panes stay usable; J lists the jobs, to pause, resume or cancel."),
        ("Bidirectional directory sync", "F9",
         "The newest copy of every file, both ways, after a preview. Nothing is "
         "deleted."),
        ("Auto-sync", "Shift-F9",
         "Keeps the panes in step until you stop it; a deletion goes to the trash, "
         "never for good."),
        ("Tag multiple files", "Space + *",
         "One at a time, by pattern, or inverted: Midnight Commander's keys."),
        ("Archives as directories", "Enter",
         "Go into a zip or a tarball; copy out and in, rename and delete inside."),
    ]),
    ("Viewers and browsers", [
        ("File viewer", "F3",
         "Smart-case search, line numbers, and code coloured by its syntax."),
        ("Markdown viewer", "F3",
         "Rendered with real terminal attributes: headings ruled, tables aligned, links "
         "numbered."),
        ("PDF viewer", "F3",
         "Each page's text rebuilt from where the glyphs landed; i shows a scanned page."),
        ("Image viewer", "F3",
         "Real pixels over Sixel or kitty, half-blocks everywhere else."),
        ("Document viewer", "F3",
         "A .docx as text: headings ruled, lists indented, tables aligned."),
        ("Slide browser", "F3",
         "A .pptx a slide at a time, with t for the speaker notes."),
        ("Spreadsheet browser", "F3",
         "An .xlsx in a grid, with dates in the workbook's own formats."),
        ("Table browser", "F3",
         "TSV and CSV with a pinned header, aligned columns, filter and sort."),
        ("Floor plan browser", "F3",
         "A .dc layout drawn as the floor it describes, rack by rack."),
        ("Quick view", "Ctrl-Q",
         "The other pane shows whatever is under the cursor, and follows it."),
        ("Head and tail in a pane", "h",
         "The first and last lines of the other pane's file, following its cursor."),
        ("Side-by-side compare", "D",
         "Two files aligned line for line and scrolled as one."),
        ("Join two tables", "K",
         "The rows of two tables matched on the columns you mark."),
        ("Your own pager", "Options",
         "Point F3 at less or $PAGER for plain text; the browsers stay."),
    ]),
    ("Files", [
        ("File editor", "F4",
         "In-place editing with Ctrl-S, or your own vi, vim or $EDITOR, remote files too."),
        ("New file", "n r",
         "New files and renames without leaving for a shell; an existing file is "
         "restamped, never emptied."),
        ("Delete to the trash", "F8",
         "To the trash first, for good second; remote panes say it cannot be undone."),
        ("Look in the trash", "T",
         "The pane goes to the trash F8 uses, and < comes back."),
        ("Open with the system's application", "w",
         "open, xdg-open or wslview; a remote file is fetched first."),
        ("Symbolic links", "l",
         "Make a link in the other pane, or change where one points."),
        ("Permissions, owner and group", "a",
         "Nine rwx boxes and the octal number kept in step, recursive on request."),
        ("Run files", "Enter",
         "A script or a program runs in the real terminal, after a prompt for "
         "arguments."),
    ]),
    ("Your own tools", [
        ("Commands in the background", "&",
         "Dev servers and tail -f from a saved list, each with a terminal of its own."),
        ("Git", "p g",
         "The other pane's repository on keys: stage, diff, commit, amend, branches."),
        ("Pane plug-ins", "p",
         "A dozen lines of Python take over a pane, and see the other one."),
        ("In-app configuration", "C",
         "Edit config.ini and plug-ins in the built-in editor."),
        ("No required dependencies", "pip",
         "Local disks and FTP run on the standard library; SFTP adds paramiko."),
    ]),
]

#: Words the page shows as keys that the F1 help does not list, and why.
NOT_HELP_KEYS: Dict[str, str] = {
    "Options": "a menu: Esc, then O",
    "1–0": "the digits standing in for F1 to F10, which the help lists one by one",
    "Ctrl-O": "bound in the shell by meridian --shell-init, not in the app",
    "pip": "the installer, not a key",
}

#: The tour: (picture, key, title, what it shows).  Each picture is one that
#: ``shots.py`` takes, in every scheme.
TOUR: List[Tuple[str, str, str, str]] = [
    ("menu", "Esc", "The menu bar",
     "Esc opens the menus, and each entry names its key, so the menus are where the "
     "keys are learnt. This is Command: locations, presets, search, filter, compare, "
     "join, quick view, jobs and background commands."),
    ("copy", "F5", "Copy, to a server",
     "Two files tagged in yellow, then F5. The right-hand pane is web01 over SFTP, so "
     "the copy goes over the network. The dialog is grey and framed, with a shadow, "
     "and Ctrl-B would send the copy to the background."),
    ("sync", "F9", "A sync plan you approve",
     "F9 walks both trees, here a local project and a web root over SFTP, and lists "
     "every copy it would make, with its direction and its reason. Nothing is written "
     "until Yes, and nothing is ever deleted."),
    ("viewer", "F3", "Code, coloured by its syntax",
     "Keywords, strings, numbers, decorators and the names a def or class defines each "
     "get a colour that stays distinct even on an eight-colour terminal."),
    ("shell", "t", "A terminal in the pane",
     "t turns the pane into a real terminal in its directory, while the other pane, "
     "still on web01, keeps working. On a remote pane the shell runs on the server."),
    ("find", "f", "Find files",
     "f searches the tree by substring or glob and lists every hit with its size and "
     "date. View or edit one from the list, or Enter to go to it."),
    ("markdown", "F3", "Markdown, rendered",
     "Bold and code are real terminal attributes, headings are ruled, task lists get "
     "boxes, and the table is aligned. r shows the source."),
    ("image", "F3", "A PNG in half-blocks",
     "Two pixels to a character cell, from decoders written against the standard "
     "library. Terminals that speak Sixel or kitty get real pixels instead."),
    ("floorplan", "F3", "A .dc layout as a floor",
     "datacenter_visualization's small example: two halls and a meet-me room, a cell "
     "per rack, coloured by role. Enter walks into a rack."),
]

#: Every picture the page names, besides the recorded run's frames.
PICTURES = sorted({name for name, *_ in TOUR} | {"panes"})

#: The app's colour schemes, in the order its Options menu has them.
SCHEMES = ("turbo", "midnight", "mono")
