# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""Meridian Commander's configuration file.

Everything lives in one INI file, created with commented defaults on first
use::

    ~/.config/meridian-commander/config.ini     ($XDG_CONFIG_HOME honoured)

The ``[plugins]`` section configures plug-in discovery, and each plug-in reads
its own ``[plugin:<name>]`` section (e.g. ``[plugin:json_push]``).  The file
can be edited from inside the application (``C`` -> "Edit configuration");
changes take effect the next time a plug-in is opened.
"""

from __future__ import annotations

import configparser
import os
import re

DEFAULT_CONFIG = """\
; Meridian Commander configuration.
; Edit from within the app: press C and choose "Edit configuration".

[ui]
; Colour scheme: turbo (Borland blue), midnight (black ground), mono.
; Also switchable while running, from Options > Colours.
scheme = turbo
; External editor for F4.  Blank uses the built-in editor.
; A command line in shell syntax -- "vi", "vim", "nano", "emacs -nw" -- or
; "$EDITOR" to take whatever the environment names.  A file on a remote pane
; is fetched to a private temporary copy, edited, and written back if it
; changed.  Also switchable while running, from Options > Editor.
editor =
; External viewer (pager) for F3.  Blank uses the built-in viewer.
; A command line in shell syntax -- "less", "less -R", "more" -- or "$PAGER"
; to take whatever the environment names.  It is used for plain text only:
; a spreadsheet, document, deck, PDF, image or markdown file keeps the
; browser built for it, since a pager would show you the bytes.  A file on a
; remote pane is fetched to a private temporary copy and read there.
; Also switchable while running, from Options > Viewer.
viewer =
; Panes on screen at start: 2, or 1 for the active pane at full width with
; the other kept out of sight (Tab flips to it).  z switches between the two
; while running, as does Options > Single pane.
panes = 2
; Columns in each pane: short (name, size, time) or long, which adds the
; mode and the owner.  Also switchable while running, from Options.
listing = short
; Whether F8 on a local pane offers the trash first (yes) or deletes for
; good (no).  Remote panes and archives have no trash and always ask plainly.
trash = yes

[autosync]
; How often auto-sync (Shift-F9) looks at the two directories, in seconds:
; "interval" when both panes are on this machine, "remote_interval" when
; either is on another one (SFTP, SSH or FTP), where each look walks both
; trees over the network.  Neither goes below half a second.
interval = 2
remote_interval = 10

[plugins]
; Extra directories to search for plug-ins, colon-separated.
; Built-in plug-ins and ~/.config/meridian-commander/plugins/ are always used.
dirs =

[plugin:json_push]
; SSH server that hosts the JSON listener.
host =
port = 22
username =
; Leave password empty to use your SSH agent / default keys.
password =
key_filename =
; Listener address as seen FROM the server (loopback is typical).
listener_host = 127.0.0.1
listener_port = 9000
timeout = 15
"""


def config_dir() -> str:
    base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    return os.path.join(base, "meridian-commander")


def config_path() -> str:
    return os.path.join(config_dir(), "config.ini")


def _private_write(path: str):
    """Open ``path`` for writing, readable only by its owner.

    The file holds each plug-in's ``[plugin:<name>]`` section, and some of
    those sections have a ``password`` in them, so it must not be created at
    whatever the umask happens to allow.  The mode applies only when the file
    is created; an existing one keeps the permissions it has, which is the
    right answer for a file the user may have deliberately locked down
    further.
    """
    return os.fdopen(
        os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w")


def ensure_config() -> str:
    """Create the config file with commented defaults if missing; return path."""
    path = config_path()
    if not os.path.exists(path):
        os.makedirs(config_dir(), mode=0o700, exist_ok=True)
        with _private_write(path) as f:
            f.write(DEFAULT_CONFIG)
    return path


def load() -> configparser.ConfigParser:
    """The config file, parsed.  A missing or broken file yields an empty one.

    ``interpolation=None`` because every value here is a literal, not a
    template: an editor of ``vim -c "set titlestring=%f"`` or a pager of
    ``less -Ps%f`` is an ordinary setting, and with interpolation on the ``%``
    made writing it raise ``ValueError`` and reading it back raise
    ``InterpolationSyntaxError`` -- out of :func:`external_viewer`, which F3
    calls, so the file manager exited on a keystroke.
    """
    try:
        with open(config_path()) as f:
            return _parse(f.read())
    except OSError:
        return _parse("")


def _parse(text: str) -> configparser.ConfigParser:
    """``text`` as :func:`load` reads it: past an error, what came before it."""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
    except configparser.Error:
        pass
    return parser


def plugin_settings(name: str, defaults: dict) -> dict:
    """Merge a plug-in's ``[plugin:<name>]`` config section over ``defaults``.

    Empty values in the file are ignored so the defaults survive; values whose
    default is an int are coerced back to int.
    """
    merged = dict(defaults)
    parser = load()
    section = f"plugin:{name}"
    if parser.has_section(section):
        for key, value in parser.items(section):
            value = value.strip()
            if value == "":
                continue
            if isinstance(defaults.get(key), int):
                try:
                    merged[key] = int(value)
                    continue
                except ValueError:
                    pass
            merged[key] = value
    return merged


def colour_scheme() -> str:
    """The colour scheme named in ``[ui] scheme``, or the default.

    An unknown name is not an error worth stopping a file manager for: the
    theme falls back to ``turbo`` and the user sees the wrong colours rather
    than no application.
    """
    parser = load()
    return (parser.get("ui", "scheme", fallback="") or "").strip() or "turbo"


#: One ``key = value`` line: the key with its indent, the ``=`` or ``:`` with
#: the spaces round it, and the value.
_OPTION = re.compile(r"(\s*[^=:]*?)(\s*[=:][ \t]*)(.*)")


def _with_setting(text: str, section: str, key: str, value: str) -> str:
    """``text``, an INI file, with one setting changed and the rest as it was.

    Line by line, because :mod:`configparser` cannot write back the comments
    it read past.  The line that sets ``key`` gets the new value; a key that
    is not there goes after the last setting of its section, and a section
    that is not there at the end of the file.  Lines are told apart as
    configparser does it: one indented deeper than the setting above it
    carries that setting's value on, whatever it looks like.
    """
    lines = re.findall(r"[^\n]*\n|[^\n]+", text)
    eol = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += eol
    current = option = None     # where the scan is
    indent = 0
    at = None                   # the line that sets key,
    parts = None                # and that line, taken apart
    carried: list[int] = []     # the lines that carry its old value on
    last = None                 # the last line of the section with anything on
    margin = ""                 # that line's indent, for a line added after it
    for i, line in enumerate(lines):
        bare = line.strip()
        if not bare or bare[0] in "#;":
            continue
        lead = line[:len(line) - len(line.lstrip())]
        if option is not None and len(lead) > indent:
            if current == section:
                last = i
                if option == key and at is not None:
                    carried.append(i)
            continue
        indent = len(lead)
        header = configparser.ConfigParser.SECTCRE.match(bare)
        found = _OPTION.match(line)
        if header:
            current, option = header.group("header"), None
        elif found:
            option = found.group(1).strip().lower()
            if current == section and option == key and at is None:
                at, parts = i, found
        if current == section:
            last, margin = i, lead
    if at is not None and parts is not None:
        name, equals, _ = parts.groups()
        if equals[-1] in "=:":
            equals += " "
        lines[at] = f"{name}{equals}{value}".rstrip() + eol
        for i in reversed(carried):
            del lines[i]
    elif last is not None:
        lines.insert(last + 1, f"{margin}{key} = {value}".rstrip() + eol)
    else:
        lines += [eol] if lines else []
        lines += [f"[{section}]{eol}", f"{key} = {value}".rstrip() + eol]
    return "".join(lines)


def _save_ui(key: str, value: str) -> bool:
    """Write one ``[ui]`` setting back, keeping the rest of the file.

    Comments, order and spacing included: only the setting's own line changes
    (:func:`_with_setting`).  A file that is not there yet starts as the
    commented defaults, as :func:`ensure_config` would write it.

    The new text is read back before it is written, and has to say what the
    old one said but for this setting.  A file too broken for that is left
    alone rather than rewritten into something else, which is a failure to
    save like any other: it is reported instead of raised, since what was
    chosen from the menu is already in effect either way.
    """
    try:
        os.makedirs(config_dir(), mode=0o700, exist_ok=True)
        try:
            # newline="": a file with \r\n line ends keeps them.
            with open(config_path(), newline="") as f:
                text = f.read()
        except FileNotFoundError:
            text = DEFAULT_CONFIG
        wanted = _parse(text)
        if not wanted.has_section("ui"):
            wanted.add_section("ui")
        wanted.set("ui", key, value)
        text = _with_setting(text, "ui", key, value)
        if _parse(text) != wanted:
            return False
        with _private_write(config_path()) as f:
            f.write(text)
    except OSError:
        return False
    return True


def save_scheme(name: str) -> bool:
    """Remember a colour scheme chosen from the Options menu."""
    if colour_scheme() == name:
        return True
    return _save_ui("scheme", name)


def external_editor() -> str:
    """The command in ``[ui] editor``, or ``""`` for the built-in editor.

    Returned raw: ``$EDITOR`` is expanded when the command is about to be
    run, not when it is read, so changing the environment takes effect
    without editing the file.
    """
    parser = load()
    return (parser.get("ui", "editor", fallback="") or "").strip()


def save_editor(command: str) -> bool:
    """Remember an editor chosen from the Options menu."""
    command = command.strip()
    if external_editor() == command:
        return True
    return _save_ui("editor", command)


def external_viewer() -> str:
    """The command in ``[ui] viewer``, or ``""`` for the built-in viewer.

    Raw, like :func:`external_editor` and for the same reason: ``$PAGER`` is
    expanded when the command is about to be run, so a shell that sets it
    differently is honoured without the file being touched.
    """
    parser = load()
    return (parser.get("ui", "viewer", fallback="") or "").strip()


def save_viewer(command: str) -> bool:
    """Remember a viewer chosen from the Options menu."""
    command = command.strip()
    if external_viewer() == command:
        return True
    return _save_ui("viewer", command)


def single_pane() -> bool:
    """Whether ``[ui] panes`` asks to start with one pane on screen.

    Only ``1`` does.  Anything else -- blank, ``2``, a typo -- is the usual
    two: a pane out of sight is the setting that surprises someone, so it
    is the one that has to be asked for in so many words.
    """
    parser = load()
    return (parser.get("ui", "panes", fallback="") or "").strip() == "1"


def open_in_pane() -> bool:
    """Whether ``[ui] open_in`` asks for F3 and F4 to open in a pane.

    Only ``pane`` does.  Anything else -- blank, ``screen``, a typo -- is the
    full-screen viewer and editor the application has always opened.
    """
    parser = load()
    return (parser.get("ui", "open_in", fallback="") or "").strip() == "pane"


def save_open_in(pane: bool) -> bool:
    """Remember where F3 and F4 open, as chosen from the Options menu."""
    if open_in_pane() == pane:
        return True
    return _save_ui("open_in", "pane" if pane else "screen")


def long_listing() -> bool:
    """Whether ``[ui] listing`` asks for the mode and owner columns.

    Only ``long`` does; anything else is the usual short listing.
    """
    parser = load()
    return (parser.get("ui", "listing", fallback="") or "").strip() == "long"


def save_listing(long: bool) -> bool:
    """Remember the long or short listing chosen from the Options menu."""
    if long_listing() == long:
        return True
    return _save_ui("listing", "long" if long else "short")


def trash_enabled() -> bool:
    """Whether ``[ui] trash`` leaves F8 offering the trash on local panes.

    On unless it says ``no``: a mistaken F8 that can be undone is the default
    worth having, and turning it off has to be asked for.
    """
    parser = load()
    return (parser.get("ui", "trash", fallback="") or "").strip().lower() != "no"


def save_trash(on: bool) -> bool:
    """Remember the trash setting chosen from the Options menu."""
    if trash_enabled() == on:
        return True
    return _save_ui("trash", "yes" if on else "no")


#: The shortest interval ``[autosync]`` may set, in seconds: shorter would
#: have the checks walking both trees nearly all the time.
AUTOSYNC_MIN_INTERVAL = 0.5


def autosync_intervals(local: float = 2.0,
                       remote: float = 10.0) -> tuple[float, float]:
    """``[autosync] interval`` and ``remote_interval``, in seconds.

    Either one blank, not a number, or not a finite one is its default;
    one below :data:`AUTOSYNC_MIN_INTERVAL` is raised to it.
    """
    parser = load()
    found = []
    for key, default in (("interval", local), ("remote_interval", remote)):
        raw = (parser.get("autosync", key, fallback="") or "").strip()
        try:
            value = float(raw)
        except ValueError:
            value = default
        if value != value or value in (float("inf"), float("-inf")):
            value = default
        found.append(max(AUTOSYNC_MIN_INTERVAL, value))
    return found[0], found[1]


def extra_plugin_dirs() -> list[str]:
    """Directories listed in ``[plugins] dirs`` (colon-separated)."""
    parser = load()
    raw = parser.get("plugins", "dirs", fallback="") or ""
    return [os.path.expanduser(d) for d in raw.split(":") if d.strip()]
