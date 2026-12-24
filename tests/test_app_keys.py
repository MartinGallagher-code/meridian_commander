# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""Key dispatch, the mouse, the plug-in/config menus, find, and main()."""

from __future__ import annotations

import ast
import curses
import inspect
import os
import re
import subprocess

import pytest

from meridian_commander import app as app_mod
from meridian_commander import dialogs
from meridian_commander.app import App, main
from meridian_commander.filesystems import LocalFileSystem

from meridian_commander.filesystems import (
    FTPFileSystem,
    SFTPFileSystem,
    SSHFileSystem,
)

from support import _ScriptedDialogs, _StubScreen, write, write_zip


class _RemoteLike:
    """Mixin: a remote backend that actually reads the local disk.

    The full-screen shell branches on the backend's *class*, so the pane needs
    a real SFTP/FTP type; everything it does with the files is delegated to a
    local backend so the pane still lists and refreshes.
    """

    def __init__(self, host="web1", username="deploy", port=22):
        self.host = host
        self.port = port
        self.typed_username = username
        self.username = username
        self._local = LocalFileSystem()

    def home(self):
        return self._local.home()

    def listdir(self, path):
        return self._local.listdir(path)

    def stat(self, path):
        return self._local.stat(path)

    def open_read(self, path):
        return self._local.open_read(path)

    def open_write(self, path):
        return self._local.open_write(path)

    def mkdir(self, path):
        self._local.mkdir(path)

    def remove(self, path):
        self._local.remove(path)

    def rmdir(self, path):
        self._local.rmdir(path)

    def rename(self, src, dst):
        self._local.rename(src, dst)

    def chmod(self, path, mode):
        self._local.chmod(path, mode)


class _SftpLike(_RemoteLike, SFTPFileSystem):
    def label(self):
        return f"sftp://{self.username}@{self.host}"


class _FtpLike(_RemoteLike, FTPFileSystem):
    def label(self):
        return f"ftp://{self.username}@{self.host}"


#: Wheel buttons are absent from some curses builds (Python 3.9 has no
#: BUTTON5_PRESSED). The app reads them with getattr at call time, so pinning
#: them here makes the wheel behave the same way on every build.
_WHEEL_UP = 0x08000000
_WHEEL_DOWN = 0x10000000


@pytest.fixture(autouse=True)
def _quiet_screen(monkeypatch):
    monkeypatch.setattr(curses, "doupdate", lambda: None)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    monkeypatch.setattr(curses, "ACS_VLINE",
                        getattr(curses, "ACS_VLINE", ord("|")), raising=False)
    monkeypatch.setattr(curses, "has_colors", lambda: False)
    monkeypatch.setattr(curses, "BUTTON4_PRESSED", _WHEEL_UP, raising=False)
    monkeypatch.setattr(curses, "BUTTON5_PRESSED", _WHEEL_DOWN, raising=False)


@pytest.fixture(autouse=True)
def _quiet_progress(monkeypatch):
    class _Progress:
        def __init__(self, stdscr, title):
            self.cancel = False

        def set_overall(self, text):
            pass

        def update(self, cur, total, label):
            pass

        def cancelled(self):
            return self.cancel

        def close(self):
            pass

    monkeypatch.setattr(dialogs, "ProgressDialog", _Progress)


def _names(panel):
    return [e.name for e in panel.entries]


def _point_at(panel, name):
    panel.move_to(_names(panel).index(name))


# -- pane history --------------------------------------------------------------

def test_after_making_the_panes_equal_the_other_one_can_go_back(app, tmp_path):
    """Set the panes equal to do something, then return to where it was."""
    app.right.chdir(str(tmp_path / "right" / "sub"))
    _point_at(app.right, "..")
    app.handle_key(ord("="))                 # right pane: same as the left
    assert app.right.path == str(tmp_path / "left")
    assert "'<' there goes back" in app.message
    app.handle_key(9)                        # Tab to it
    app.handle_key(ord("<"))
    assert app.right.path == str(tmp_path / "right" / "sub")
    assert app.message.startswith("Back: local:")
    app.handle_key(ord(">"))
    assert app.right.path == str(tmp_path / "left")
    assert app.message.startswith("Forward: local:")


def test_with_no_history_back_and_forward_say_so(app):
    app.handle_key(ord("<"))
    assert app.message == "Nothing further back in this pane's history"
    app.handle_key(ord(">"))
    assert app.message == "Nothing further forward in this pane's history"


def test_back_and_forward_are_on_the_command_menu(app, tmp_path):
    app.left.chdir(str(tmp_path / "left" / "sub"))
    app._dispatch("back")
    assert app.left.path == str(tmp_path / "left")
    app._dispatch("forward")
    assert app.left.path == str(tmp_path / "left" / "sub")


def test_back_goes_into_an_archive_the_pane_has_left(app, tmp_path):
    """Leaving it closed the archive; going back opens it again."""
    write_zip(str(tmp_path / "left" / "bundle.zip"), {"inside.txt": "x"})
    app.left.refresh()
    _point_at(app.left, "bundle.zip")
    app._activate_entry()
    archive = app.left.fs
    app.handle_key(curses.KEY_BACKSPACE)     # out again: the archive closes
    assert archive.closed and archive not in app._backends
    app.handle_key(ord("<"))
    assert app.left.fs is archive and not archive.closed
    assert archive.open_read("/inside.txt").read() == b"x"
    assert archive in app._backends


def test_an_archive_deleted_since_is_passed_over(app, tmp_path):
    write_zip(str(tmp_path / "left" / "bundle.zip"), {"inside.txt": "x"})
    app.left.refresh()
    _point_at(app.left, "bundle.zip")
    app._activate_entry()
    app.handle_key(curses.KEY_BACKSPACE)
    os.remove(tmp_path / "left" / "bundle.zip")
    app.handle_key(ord("<"))                 # the archive is gone ...
    # ... so back lands on the place before it: the directory it was in.
    assert isinstance(app.left.fs, LocalFileSystem)
    assert app.left.path == str(tmp_path / "left")


def test_a_still_open_archive_is_gone_back_into_as_it_is(app, tmp_path):
    write_zip(str(tmp_path / "left" / "bundle.zip"), {"a/inside.txt": "x"})
    app.left.refresh()
    _point_at(app.left, "bundle.zip")
    app._activate_entry()
    app.left.enter()                         # into a/
    archive = app.left.fs
    app.handle_key(ord("<"))
    assert app.left.fs is archive and app.left.path == "/"
    assert app._backends.count(archive) == 1


def test_connecting_with_f2_can_be_gone_back_from(app, tmp_path, monkeypatch):
    from support import _FakeRemoteBackend

    backend = _FakeRemoteBackend()
    backend.home = lambda: str(tmp_path / "right")
    monkeypatch.setattr(dialogs, "connect_dialog",
                        lambda stdscr: {"scheme": "sftp"})
    monkeypatch.setattr(app, "_connect", lambda info: backend)
    before = app.left.fs
    app.handle_key(ord("o"))
    assert app.left.fs is backend
    app.handle_key(ord("<"))
    assert app.left.fs is before and app.left.path == str(tmp_path / "left")


def test_a_connection_whose_home_cannot_be_listed(app, tmp_path, monkeypatch):
    from support import _FakeRemoteBackend

    backend = _FakeRemoteBackend()
    backend.home = lambda: str(tmp_path / "nowhere")
    monkeypatch.setattr(dialogs, "connect_dialog",
                        lambda stdscr: {"scheme": "sftp"})
    monkeypatch.setattr(app, "_connect", lambda info: backend)
    scripted = _ScriptedDialogs(monkeypatch)
    before = app.left.fs
    app.handle_key(ord("o"))
    assert "home directory cannot be listed" in scripted.last_message
    assert app.left.fs is before
    assert backend in app._backends            # still closed on the way out


# -- navigation keys -----------------------------------------------------------

def test_cursor_keys(app):
    app.handle_key(curses.KEY_DOWN)
    assert app.left.cursor == 1
    app.handle_key(ord("j"))
    assert app.left.cursor == 2
    app.handle_key(curses.KEY_UP)
    app.handle_key(ord("k"))
    assert app.left.cursor == 0
    app.handle_key(curses.KEY_END)
    assert app.left.cursor == len(app.left.entries) - 1
    app.handle_key(curses.KEY_HOME)
    assert app.left.cursor == 0
    app.handle_key(curses.KEY_NPAGE)
    assert app.left.cursor > 0
    app.handle_key(curses.KEY_PPAGE)
    assert app.left.cursor == 0


def test_tab_switches_panes(app):
    assert app.active is app.left
    app.handle_key(9)
    assert app.active is app.right


@pytest.mark.parametrize("key", [curses.KEY_ENTER, 10, 13, curses.KEY_RIGHT])
def test_enter_descends(app, tmp_path, key):
    _point_at(app.left, "sub")
    app.handle_key(key)
    assert app.left.path == str(tmp_path / "left" / "sub")


@pytest.mark.parametrize("key", [curses.KEY_BACKSPACE, 127, 8, curses.KEY_LEFT])
def test_backspace_goes_up(app, tmp_path, key):
    app.left.chdir(str(tmp_path / "left" / "sub"))
    app.handle_key(key)
    assert app.left.path == str(tmp_path / "left")


@pytest.mark.parametrize("key", [curses.KEY_IC, ord(" ")])
def test_tagging_keys(app, key):
    _point_at(app.left, "file.txt")
    before = app.left.cursor
    app.handle_key(key)
    assert "file.txt" in app.left.selected
    # The cursor advances so a run of files can be tagged quickly (clamped at
    # the end of the listing).
    assert app.left.cursor >= before


def test_tag_all_and_untag_all(app, monkeypatch):
    """+ and \\ ask for a pattern (MC-013); the default, *, is everything."""
    _ScriptedDialogs(monkeypatch, prompt=["*", "*", "*"])
    app.handle_key(ord("+"))
    assert ".." not in app.left.selected
    assert app.left.selected
    app.handle_key(ord("-"))
    assert app.left.selected == set()
    app.handle_key(ord("+"))
    app.handle_key(ord("\\"))
    assert app.left.selected == set()


def test_swap_and_reload_keys(app, tmp_path):
    left_path = app.left.path
    app.handle_key(21)                      # Ctrl-U
    assert app.right.path == left_path
    write(str(tmp_path / "left" / "added.txt"), "new")
    app.handle_key(18)                      # Ctrl-R
    assert "Reloaded" in app.message
    assert "added.txt" in _names(app.right)


def test_hidden_files_toggle(app):
    app.handle_key(ord("."))
    assert app.left.show_hidden is False
    assert "Hidden files hidden" in app.message
    app.handle_key(ord("."))
    assert "Hidden files shown" in app.message


def test_the_go_to_path_key(app, tmp_path, monkeypatch):
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "left" / "sub")])
    app.handle_key(7)                       # Ctrl-G
    assert app.left.path == str(tmp_path / "left" / "sub")


def test_the_sort_key(app, monkeypatch):
    _ScriptedDialogs(monkeypatch, menu=["Extension"])
    app.handle_key(20)                      # Ctrl-T
    assert app.active.sort_key == "ext"


def test_the_resize_key_is_absorbed(app):
    app.handle_key(curses.KEY_RESIZE)       # must not raise


def test_an_unknown_key_is_ignored(app):
    before = app.left.cursor
    app.handle_key(0x1234)
    assert app.left.cursor == before


# -- function keys -------------------------------------------------------------

@pytest.mark.parametrize("key", [curses.KEY_F1, ord("1"), ord("?")])
def test_the_help_key(app, monkeypatch, key):
    scripted = _ScriptedDialogs(monkeypatch)
    app.handle_key(key)
    assert scripted.messages[-1][0] == "Help"


@pytest.mark.parametrize("key", [curses.KEY_F2, ord("2"), ord("o")])
def test_the_connect_key(app, monkeypatch, key):
    monkeypatch.setattr(dialogs, "connect_dialog", lambda stdscr: None)
    app.handle_key(key)


@pytest.mark.parametrize("key", [curses.KEY_F7, ord("7")])
def test_the_mkdir_key(app, tmp_path, monkeypatch, key):
    _ScriptedDialogs(monkeypatch, prompt=[f"made-{key}"])
    app.handle_key(key)
    assert (tmp_path / "left" / f"made-{key}").is_dir()


def test_the_rename_key(app, tmp_path, monkeypatch):
    _point_at(app.left, "file.txt")
    _ScriptedDialogs(monkeypatch, prompt=["renamed.txt"])
    app.handle_key(ord("r"))
    assert (tmp_path / "left" / "renamed.txt").is_file()
    assert not (tmp_path / "left" / "file.txt").exists()


def test_the_new_file_key(app, tmp_path, monkeypatch):
    _ScriptedDialogs(monkeypatch, prompt=["fresh.txt"])
    app.handle_key(ord("n"))
    assert (tmp_path / "left" / "fresh.txt").is_file()
    assert (tmp_path / "left" / "fresh.txt").stat().st_size == 0


@pytest.mark.parametrize("key", [curses.KEY_F8, ord("8"), ord("d")])
def test_the_delete_key(app, tmp_path, monkeypatch, key):
    name = f"doomed-{key}"
    write(str(tmp_path / "left" / name), "x")
    app.left.refresh()
    _point_at(app.left, name)
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app.handle_key(key)
    assert not (tmp_path / "left" / name).exists()


@pytest.mark.parametrize("key", [curses.KEY_F5, ord("5"), ord("c")])
def test_the_copy_key(app, tmp_path, monkeypatch, key):
    _point_at(app.left, "file.txt")
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app.handle_key(key)
    assert (tmp_path / "right" / "file.txt").exists()


@pytest.mark.parametrize("key", [curses.KEY_F6, ord("6"), ord("m")])
def test_the_move_key(app, tmp_path, monkeypatch, key):
    name = f"movable-{key}"
    write(str(tmp_path / "left" / name), "x")
    app.left.refresh()
    _point_at(app.left, name)
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app.handle_key(key)
    assert (tmp_path / "right" / name).exists()


@pytest.mark.parametrize("key", [curses.KEY_F9, ord("9"), ord("s")])
def test_the_sync_key(app, monkeypatch, key):
    _ScriptedDialogs(monkeypatch, confirm=[False])
    app.handle_key(key)
    assert "cancelled" in app.message or "sync" in app.message.lower()


@pytest.mark.parametrize("key", [curses.KEY_F3, ord("3"), ord("v")])
def test_the_view_key(app, monkeypatch, key):
    opened = []
    monkeypatch.setattr(app_mod, "viewer_for",
                        lambda fs, path: _Recorder(opened, path))
    _point_at(app.left, "file.txt")
    app.handle_key(key)
    assert opened


@pytest.mark.parametrize("key", [curses.KEY_F4, ord("4"), ord("e")])
def test_the_edit_key(app, monkeypatch, key):
    opened = []
    monkeypatch.setattr(app_mod, "Editor",
                        lambda fs, path: _Recorder(opened, path))
    _point_at(app.left, "file.txt")
    app.handle_key(key)
    assert opened


class _Recorder:
    def __init__(self, log, path):
        log.append(path)

    def run(self, stdscr):
        return None


@pytest.mark.parametrize("key", [curses.KEY_F10, ord("0"), ord("q"), 3])
def test_the_quit_key_asks_first(app, monkeypatch, key):
    _ScriptedDialogs(monkeypatch, confirm=[False])
    app.handle_key(key)
    assert app.running is True
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app.handle_key(key)
    assert app.running is False


# -- plug-ins in a pane --------------------------------------------------------

class _Plugin:
    name = "Demo"
    description = "a demo plug-in"

    def __init__(self, ctx):
        self.ctx = ctx
        self.keys: list[int] = []
        self.answer = True
        self.exited = False

    def draw(self, stdscr, y, x, h, w):
        pass

    def handle_key(self, key):
        self.keys.append(key)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def on_exit(self):
        self.exited = True


def test_a_plugin_sees_keys_first(app):
    plugin = _Plugin(None)
    app.left.plugin = plugin
    app.handle_key(ord("x"))
    assert plugin.keys == [ord("x")]
    # It consumed the key, so the pane did not move.
    assert app.left.cursor == 0


def test_a_plugin_returning_false_closes_itself(app):
    plugin = _Plugin(None)
    plugin.answer = False
    app.left.plugin = plugin
    app.handle_key(ord("x"))
    assert app.left.plugin is None
    assert "Plugin closed" in app.message
    # on_exit is where a plug-in releases a pty or an SSH channel, and the
    # base class promises it is called when the plug-in closes -- including
    # when the plug-in is the one deciding to close.
    assert plugin.exited is True


def test_a_plugin_taking_over_a_pane_lets_the_last_one_go(app, tmp_path):
    """Otherwise whatever it was holding is never released."""
    from meridian_commander.peek import PeekPane

    write(str(tmp_path / "right" / "notes.txt"), "hello\n")
    app.right.refresh()
    _point_at(app.right, "notes.txt")
    plugin = _Plugin(None)
    app.left.plugin = plugin
    app._peek()
    assert plugin.exited is True
    assert isinstance(app.left.plugin, PeekPane)


def test_closing_the_application_lets_a_plugin_go(app):
    plugin = _Plugin(None)
    app.left.plugin = plugin
    app._close_backends()
    assert plugin.exited is True
    assert app.left.plugin is None


def test_a_plugin_whose_on_exit_raises_is_reported_not_fatal(app):
    class _Awkward(_Plugin):
        def on_exit(self):
            raise RuntimeError("could not let go")

    app.left.plugin = _Awkward(None)
    app._close_plugin(app.left)             # must not propagate
    assert app.left.plugin is None
    assert "could not let go" in app.message


def test_a_plugin_returning_none_hands_the_key_back(app):
    plugin = _Plugin(None)
    plugin.answer = None
    app.left.plugin = plugin
    app.handle_key(9)                       # Tab still switches panes
    assert app.active is app.right


def test_a_plugin_that_raises_is_reported_and_keeps_the_pane(app):
    plugin = _Plugin(None)
    plugin.answer = RuntimeError("plugin blew up")
    app.left.plugin = plugin
    app.handle_key(ord("x"))
    assert "Plugin error: plugin blew up" in app.message
    assert app.left.plugin is plugin


def test_a_resize_bypasses_the_plugin(app):
    plugin = _Plugin(None)
    app.left.plugin = plugin
    app.handle_key(curses.KEY_RESIZE)
    assert plugin.keys == []


@pytest.mark.parametrize("key", [ord("p"), curses.KEY_F11])
def test_the_plugin_menu_opens_one(app, monkeypatch, key):
    monkeypatch.setattr(app_mod, "dialogs", dialogs)
    _ScriptedDialogs(monkeypatch, menu=["Find in other pane"])
    app.handle_key(key)
    assert app.left.plugin is not None
    assert "opened" in app.message
    app.left.plugin = None


def test_the_plugin_menu_can_be_cancelled(app, monkeypatch):
    for answer in ["Cancel", None]:
        _ScriptedDialogs(monkeypatch, menu=[answer])
        app._plugin_mode()
        assert app.left.plugin is None


def test_the_plugin_menu_offers_a_letter_per_plugin(app, monkeypatch):
    monkeypatch.setattr(app_mod, "dialogs", dialogs)
    scripted = _ScriptedDialogs(monkeypatch, menu=["Find in other pane"])
    app._plugin_mode()
    keys = scripted.menu_keys[0]
    # One shortcut per plug-in plus "c" for the trailing Cancel entry, and no
    # letter is handed to two entries at once.
    assert keys[-1] == "c"
    letters = [k for k in keys if k]
    assert len(letters) == len(set(letters))
    # A plug-in with a unique initial gets it, like a preset does.
    title, options = scripted.menus[0]
    make_row = next(i for i, o in enumerate(options) if "Make archive" in o)
    assert keys[make_row] == "m"
    # Each letter is in its plug-in's name, and drawn there.
    assert scripted.menu_inline[0] is True
    for key, option in zip(keys, options):
        assert key in option.split(" -- ")[0].lower()
    app.left.plugin = None


def test_the_plugin_menu_with_nothing_to_offer(app, monkeypatch):
    monkeypatch.setattr("meridian_commander.plugins.discover",
                        lambda: ([], ["broken.py: bad"]))
    scripted = _ScriptedDialogs(monkeypatch)
    app._plugin_mode()
    assert "No plug-ins found" in scripted.last_message
    assert "broken.py: bad" in scripted.last_message


def test_a_plugin_that_fails_to_start_is_reported(app, monkeypatch):
    class _Broken:
        name = "Broken"
        description = "fails on open"

        def __init__(self, ctx):
            raise RuntimeError("cannot start")

    monkeypatch.setattr("meridian_commander.plugins.discover",
                        lambda: ([_Broken], []))
    scripted = _ScriptedDialogs(monkeypatch, menu=[0])
    app._plugin_mode()
    assert "failed to start" in scripted.last_message
    assert app.left.plugin is None


def test_load_errors_are_mentioned_when_a_plugin_opens(app, monkeypatch):
    monkeypatch.setattr("meridian_commander.plugins.discover",
                        lambda: ([_Plugin], ["broken.py: bad"]))
    _ScriptedDialogs(monkeypatch, menu=[0])
    app._plugin_mode()
    assert "1 plug-in(s) failed to load" in app.message
    app.left.plugin = None


# -- terminals -----------------------------------------------------------------

def test_the_in_pane_terminal_key(app, monkeypatch):
    opened = []

    class _Terminal:
        def __init__(self, ctx):
            opened.append(ctx)

        def on_exit(self):
            pass

    monkeypatch.setattr("meridian_commander.plugins.terminal.TerminalPlugin",
                        _Terminal)
    app.handle_key(ord("t"))
    assert opened
    assert "Terminal opened" in app.message
    app.left.plugin = None


def test_a_terminal_that_will_not_start_is_reported(app, monkeypatch):
    class _Broken:
        def __init__(self, ctx):
            raise RuntimeError("no shell here")

    monkeypatch.setattr("meridian_commander.plugins.terminal.TerminalPlugin",
                        _Broken)
    scripted = _ScriptedDialogs(monkeypatch)
    app.handle_key(ord("t"))
    assert "no shell here" in scripted.last_message
    assert app.left.plugin is None


def test_the_full_screen_shell_on_a_local_pane(app, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "call",
                        lambda cmd, cwd=None: calls.append((cmd, cwd)))
    for name in ("def_prog_mode", "endwin", "reset_prog_mode"):
        monkeypatch.setattr(curses, name, lambda: None)
    monkeypatch.setattr(os, "write", lambda fd, data: len(data))
    monkeypatch.setattr(app.stdscr, "clearok", lambda flag: None, raising=False)
    monkeypatch.setattr(app.stdscr, "refresh", lambda: None, raising=False)
    monkeypatch.setenv("SHELL", "/bin/zsh")

    app.handle_key(ord("!"))
    assert calls[0][0] == ["/bin/zsh"]
    assert calls[0][1] == str(tmp_path / "left")
    assert "Returned from shell" in app.message


def test_the_full_screen_shell_on_a_remote_pane(app, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "call",
                        lambda cmd, cwd=None: calls.append((cmd, cwd)))
    for name in ("def_prog_mode", "endwin", "reset_prog_mode"):
        monkeypatch.setattr(curses, name, lambda: None)
    monkeypatch.setattr(os, "write", lambda fd, data: len(data))
    monkeypatch.setattr(app.stdscr, "clearok", lambda flag: None, raising=False)
    monkeypatch.setattr(app.stdscr, "refresh", lambda: None, raising=False)

    backend = _SftpLike(host="web1", username="deploy", port=2222)
    app.left.set_location(backend, str(tmp_path / "left"))
    app.handle_key(ord("!"))
    cmd = calls[0][0]
    assert cmd[:2] == ["ssh", "-t"]
    assert "-p" in cmd and "2222" in cmd
    assert "deploy@web1" in cmd


def test_a_remote_shell_keeps_a_user_at_host_as_typed(app, tmp_path,
                                                      monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "call",
                        lambda cmd, cwd=None: calls.append(cmd))
    for name in ("def_prog_mode", "endwin", "reset_prog_mode"):
        monkeypatch.setattr(curses, name, lambda: None)
    monkeypatch.setattr(os, "write", lambda fd, data: len(data))
    monkeypatch.setattr(app.stdscr, "clearok", lambda flag: None, raising=False)
    monkeypatch.setattr(app.stdscr, "refresh", lambda: None, raising=False)

    backend = _SftpLike(host="deploy@web1", username="deploy", port=22)
    app.left.set_location(backend, str(tmp_path / "left"))
    app.handle_key(ord("!"))
    cmd = calls[0]
    assert "deploy@web1" in cmd
    assert "-p" not in cmd            # the default port is left to ssh


def test_the_full_screen_shell_is_declined_for_ftp(app, monkeypatch):
    app.left.fs = _FtpLike()
    scripted = _ScriptedDialogs(monkeypatch)
    app.handle_key(ord("!"))
    assert "only available for local, SFTP or SSH" in scripted.last_message


def test_help_names_every_kind_of_remote_pane(capsys):
    from meridian_commander.app import main

    with pytest.raises(SystemExit):
        main(["--help"])
    assert "SFTP/SSH/FTP" in capsys.readouterr().out


def test_a_shell_that_will_not_start_is_reported(app, monkeypatch):
    def explode(cmd, cwd=None):
        raise OSError("no such shell")

    monkeypatch.setattr(subprocess, "call", explode)
    for name in ("def_prog_mode", "endwin", "reset_prog_mode"):
        monkeypatch.setattr(curses, name, lambda: None)
    written = []
    monkeypatch.setattr(os, "write",
                        lambda fd, data: written.append(data) or len(data))
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    monkeypatch.setattr(app.stdscr, "clearok", lambda flag: None, raising=False)
    monkeypatch.setattr(app.stdscr, "refresh", lambda: None, raising=False)

    app.handle_key(ord("!"))
    assert any(b"Could not start terminal" in w for w in written)


def test_a_shell_failure_with_no_terminal_to_prompt_on(app, monkeypatch):
    def explode(cmd, cwd=None):
        raise OSError("no such shell")

    def no_input(prompt=""):
        raise EOFError()

    monkeypatch.setattr(subprocess, "call", explode)
    for name in ("def_prog_mode", "endwin", "reset_prog_mode"):
        monkeypatch.setattr(curses, name, lambda: None)
    monkeypatch.setattr(os, "write", lambda fd, data: len(data))
    monkeypatch.setattr("builtins.input", no_input)
    monkeypatch.setattr(app.stdscr, "clearok", lambda flag: None, raising=False)
    monkeypatch.setattr(app.stdscr, "refresh", lambda: None, raising=False)

    app.handle_key(ord("!"))              # must not raise


# -- the configuration menu ----------------------------------------------------

def test_the_config_menu_edits_the_config_file(app, tmp_path, monkeypatch):
    edited = []
    monkeypatch.setattr(app_mod, "Editor",
                        lambda fs, path: _Recorder(edited, path))
    _ScriptedDialogs(monkeypatch, menu=["Edit configuration"])
    app.handle_key(ord("C"))
    assert edited and edited[0].endswith("config.ini")
    assert "Configuration saved" in app.message


def test_the_config_menu_can_be_cancelled(app, monkeypatch):
    for answer in ["Cancel", None]:
        _ScriptedDialogs(monkeypatch, menu=[answer])
        app._config_menu()


def test_the_config_menu_edits_a_plugin_file(app, tmp_path, monkeypatch):
    edited = []
    monkeypatch.setattr(app_mod, "Editor",
                        lambda fs, path: _Recorder(edited, path))
    _ScriptedDialogs(monkeypatch, menu=["Edit a plug-in file", "find_files.py"])
    app._config_menu()
    assert edited and edited[0].endswith("find_files.py")
    assert "Plug-in saved" in app.message


def test_choosing_no_plugin_file_to_edit(app, monkeypatch):
    _ScriptedDialogs(monkeypatch, menu=["Edit a plug-in file", "Cancel"])
    app._config_menu()


def test_the_config_menu_when_there_are_no_plugin_files(app, monkeypatch):
    monkeypatch.setattr("meridian_commander.plugins.plugin_dirs",
                        lambda: ["/nowhere-at-all"])
    scripted = _ScriptedDialogs(monkeypatch, menu=["Edit a plug-in file"])
    app._config_menu()
    assert "No plug-in files found" in scripted.last_message


def test_the_config_menu_opens_the_user_plugin_folder(app, tmp_path,
                                                      monkeypatch):
    _ScriptedDialogs(monkeypatch, menu=["Open user plug-in folder"])
    app._config_menu()
    assert app.left.path.endswith("meridian-commander/plugins")


def test_opening_the_plugin_folder_from_a_remote_pane_switches_backend(
        app, tmp_path, monkeypatch):
    app.left.set_location(_SftpLike(), str(tmp_path / "left"))
    _ScriptedDialogs(monkeypatch, menu=["Open user plug-in folder"])
    app._config_menu()
    assert isinstance(app.left.fs, LocalFileSystem)
    assert app.left.path.endswith("plugins")


def test_an_editor_that_fails_from_the_config_menu(app, monkeypatch):
    class _Broken:
        def __init__(self, fs, path):
            raise OSError("read-only")

    monkeypatch.setattr(app_mod, "Editor", _Broken)
    scripted = _ScriptedDialogs(monkeypatch, menu=["Edit configuration"])
    app._config_menu()
    assert "read-only" in scripted.last_message


# -- find files ----------------------------------------------------------------

def test_find_files_jumps_to_a_result(app, tmp_path, monkeypatch):
    write(str(tmp_path / "left" / "sub" / "needle.txt"), "x")
    app.left.refresh()
    monkeypatch.setattr("meridian_commander.findfiles.FindBrowser",
                        lambda fs, root, pattern, matches, truncated:
                        _FakeBrowser("sub/needle.txt"))
    _ScriptedDialogs(monkeypatch, prompt=["needle"])
    app.handle_key(ord("f"))
    assert app.left.path == str(tmp_path / "left" / "sub")
    assert "Jumped to needle.txt" in app.message


class _FakeBrowser:
    def __init__(self, result, to_pane=False):
        self.result = result
        self.to_pane = to_pane

    def run(self, stdscr):
        return self.result


def test_find_files_jumps_to_a_result_in_the_same_directory(app, tmp_path,
                                                            monkeypatch):
    monkeypatch.setattr("meridian_commander.findfiles.FindBrowser",
                        lambda *a: _FakeBrowser("file.txt"))
    _ScriptedDialogs(monkeypatch, prompt=["file"])
    app._find_files()
    assert app.left.path == str(tmp_path / "left")
    assert "Jumped to file.txt" in app.message


def test_find_files_reports_a_directory_it_cannot_open(app, tmp_path,
                                                       monkeypatch):
    write(str(tmp_path / "left" / "sub" / "needle.txt"), "x")
    app.left.refresh()
    monkeypatch.setattr("meridian_commander.findfiles.FindBrowser",
                        lambda *a: _FakeBrowser("sub/needle.txt"))
    monkeypatch.setattr(app.left, "chdir", lambda path, keep_name=None: False)
    scripted = _ScriptedDialogs(monkeypatch, prompt=["needle"])
    app._find_files()
    assert "Cannot open" in scripted.last_message


def test_find_files_closing_without_choosing(app, monkeypatch):
    monkeypatch.setattr("meridian_commander.findfiles.FindBrowser",
                        lambda *a: _FakeBrowser(None))
    before = app.left.path
    _ScriptedDialogs(monkeypatch, prompt=["file"])
    app._find_files()
    assert app.left.path == before


def test_find_files_with_no_matches(app, monkeypatch):
    scripted = _ScriptedDialogs(monkeypatch, prompt=["no-such-name"])
    app._find_files()
    assert "No matches for 'no-such-name'" in scripted.last_message


def test_find_files_can_be_cancelled_at_the_prompt(app, monkeypatch):
    for answer in (None, ""):
        _ScriptedDialogs(monkeypatch, prompt=[answer])
        app._find_files()


def test_find_files_reports_progress(app, tmp_path, monkeypatch):
    write(str(tmp_path / "left" / "sub" / "needle.txt"), "x")
    app.left.refresh()
    seen = []

    class _Progress:
        def __init__(self, stdscr, title):
            pass

        def set_overall(self, text):
            seen.append(text)

        def update(self, cur, total, label):
            seen.append(label)

        def cancelled(self):
            return False

        def close(self):
            pass

    monkeypatch.setattr(dialogs, "ProgressDialog", _Progress)
    monkeypatch.setattr("meridian_commander.findfiles.FindBrowser",
                        lambda *a: _FakeBrowser(None))
    _ScriptedDialogs(monkeypatch, prompt=["needle"])
    app._find_files()
    assert any("Searching under" in s for s in seen)
    assert any("found -- in" in s for s in seen)


# -- the mouse -----------------------------------------------------------------

def _mouse(monkeypatch, mx, my, bstate):
    monkeypatch.setattr(curses, "getmouse", lambda: (0, mx, my, 0, bstate))


@pytest.fixture
def boxed(app):
    """Give the app the pane rectangles draw() would have recorded.

    The panes start on row 1: row 0 belongs to the menu bar.
    """
    app._panel_boxes = [(app.left, 1, 0, 21, 40), (app.right, 1, 40, 21, 40)]
    return app


def test_a_click_focuses_a_pane_and_moves_the_cursor(boxed, monkeypatch):
    _mouse(monkeypatch, 41, 4, curses.BUTTON1_CLICKED)
    boxed.handle_key(curses.KEY_MOUSE)
    assert boxed.active is boxed.right
    assert boxed.right.cursor == 1


def test_a_click_outside_any_pane_is_ignored(boxed, monkeypatch):
    _mouse(monkeypatch, 5, 23, curses.BUTTON1_CLICKED)
    boxed.handle_key(curses.KEY_MOUSE)
    assert boxed.active is boxed.left


def test_a_mouse_report_that_cannot_be_read_is_ignored(boxed, monkeypatch):
    def explode():
        raise curses.error("no mouse event")

    monkeypatch.setattr(curses, "getmouse", explode)
    boxed.handle_key(curses.KEY_MOUSE)


def test_a_double_click_opens_the_entry(boxed, tmp_path, monkeypatch):
    row = _names(boxed.left).index("sub")
    _mouse(monkeypatch, 5, 3 + row, curses.BUTTON1_DOUBLE_CLICKED)
    boxed.handle_key(curses.KEY_MOUSE)
    assert boxed.left.path == str(tmp_path / "left" / "sub")


def test_a_right_click_on_an_entry_opens_the_menu(boxed, monkeypatch):
    row = _names(boxed.left).index("file.txt")
    _mouse(monkeypatch, 5, 3 + row, curses.BUTTON3_CLICKED)
    scripted = _ScriptedDialogs(monkeypatch, menu=[None])
    boxed.handle_key(curses.KEY_MOUSE)
    assert scripted.menus


def test_a_right_click_on_the_header_still_opens_the_menu(boxed, monkeypatch):
    """The pane's own caption row -- row 1, under the menu bar."""
    _mouse(monkeypatch, 5, 1, curses.BUTTON3_CLICKED)
    scripted = _ScriptedDialogs(monkeypatch, menu=[None])
    boxed.handle_key(curses.KEY_MOUSE)
    assert scripted.menus


def test_the_wheel_scrolls_a_pane(boxed, monkeypatch):
    boxed.left.move_to(5)
    _mouse(monkeypatch, 5, 5, _WHEEL_DOWN)
    boxed.handle_key(curses.KEY_MOUSE)
    assert boxed.left.cursor == min(8, len(boxed.left.entries) - 1)
    _mouse(monkeypatch, 5, 5, _WHEEL_UP)
    boxed.handle_key(curses.KEY_MOUSE)
    assert boxed.left.cursor < 8


def test_the_wheel_scrolls_a_plugins_output(boxed, monkeypatch):
    plugin = _Plugin(None)
    boxed.left.plugin = plugin
    # A plug-in owning the active pane consumes KEY_MOUSE itself, so the
    # mouse handler is what turns a wheel event into a scroll.
    _mouse(monkeypatch, 5, 5, _WHEEL_UP)
    boxed._handle_mouse()
    _mouse(monkeypatch, 5, 5, _WHEEL_DOWN)
    boxed._handle_mouse()
    assert plugin.keys == [curses.KEY_PPAGE, curses.KEY_NPAGE]


def test_the_wheel_goes_to_a_plugins_own_wheel_when_it_has_one(boxed,
                                                               monkeypatch):
    """In the terminal PgUp and PgDn belong to the program: the wheel must
    scroll the history rather than page through less."""
    plugin = _Plugin(None)
    turns = []
    plugin.wheel = turns.append
    boxed.left.plugin = plugin
    _mouse(monkeypatch, 5, 5, _WHEEL_UP)
    boxed._handle_mouse()
    _mouse(monkeypatch, 5, 5, _WHEEL_DOWN)
    boxed._handle_mouse()
    assert turns == [3, -3]
    assert plugin.keys == []


def test_a_click_on_a_plugin_pane_only_focuses_it(boxed, monkeypatch):
    plugin = _Plugin(None)
    boxed.right.plugin = plugin
    _mouse(monkeypatch, 41, 5, curses.BUTTON1_CLICKED)
    boxed.handle_key(curses.KEY_MOUSE)
    assert boxed.active is boxed.right
    assert plugin.keys == []


def test_a_plugin_that_fails_to_scroll_is_ignored(boxed, monkeypatch):
    plugin = _Plugin(None)
    plugin.answer = RuntimeError("scroll failed")
    boxed.left.plugin = plugin
    _mouse(monkeypatch, 5, 5, _WHEEL_UP)
    boxed._handle_mouse()                   # must not raise


def test_a_click_below_the_last_entry_selects_nothing(boxed, monkeypatch):
    _mouse(monkeypatch, 5, 19, curses.BUTTON1_CLICKED)
    before = boxed.left.cursor
    boxed.handle_key(curses.KEY_MOUSE)
    assert boxed.left.cursor == before


# -- the entry point -----------------------------------------------------------

def test_main_wires_up_curses_and_runs_the_app(monkeypatch, tmp_path):
    started = {}

    def fake_wrapper(fn, args):
        screen = _FakeScreen()
        fn(screen, args)
        return None

    class _FakeScreen:
        def keypad(self, flag):
            started["keypad"] = flag

        def getmaxyx(self):
            return (24, 80)

    class _FakeApp:
        def __init__(self, stdscr, left_path=None, right_path=None,
                     single=False):
            started["paths"] = (left_path, right_path)
            started["single"] = single

        def run(self):
            started["ran"] = True

        def printwd_path(self):
            return "/somewhere"

    monkeypatch.setattr(curses, "wrapper", fake_wrapper)
    monkeypatch.setattr(app_mod, "App", _FakeApp)
    for name in ("use_default_colors", "raw"):
        monkeypatch.setattr(curses, name, lambda: None)
    monkeypatch.setattr(curses, "has_colors", lambda: True)
    monkeypatch.setattr(curses, "start_color", lambda: None)
    monkeypatch.setattr(curses, "init_pair", lambda *a: None)
    monkeypatch.setattr(curses, "mousemask", lambda mask: None)
    monkeypatch.setattr(curses, "mouseinterval", lambda ms: None)

    assert main([str(tmp_path), str(tmp_path)]) == 0
    assert started["ran"] is True
    assert started["keypad"] is True
    assert started["paths"] == (str(tmp_path), str(tmp_path))
    # No config.ini: two panes, as always.
    assert started["single"] is False


def _run_main_for_escdelay(monkeypatch):
    """Run main() far enough to see what it does with ESCDELAY."""
    def fake_wrapper(fn, args):
        class _Screen:
            def keypad(self, flag):
                pass

        fn(_Screen(), args)

    class _FakeApp:
        def __init__(self, stdscr, **kwargs):
            pass

        def run(self):
            pass

        def printwd_path(self):
            return None

    monkeypatch.setattr(curses, "wrapper", fake_wrapper)
    monkeypatch.setattr(app_mod, "App", _FakeApp)
    for name in ("use_default_colors", "raw"):
        monkeypatch.setattr(curses, name, lambda: None)
    monkeypatch.setattr(curses, "has_colors", lambda: False)
    monkeypatch.setattr(curses, "mousemask", lambda mask: None)
    monkeypatch.setattr(curses, "mouseinterval", lambda ms: None)
    return main([])


def test_main_shortens_the_escape_delay(monkeypatch):
    """curses waits a whole second after Esc by default, so leaving insert
    mode in vim in the terminal pane lagged that long."""
    delays = []
    monkeypatch.delenv("ESCDELAY", raising=False)
    monkeypatch.setattr(curses, "set_escdelay", delays.append)
    assert _run_main_for_escdelay(monkeypatch) == 0
    assert delays == [app_mod.ESCDELAY_MS]


def test_main_leaves_an_escape_delay_the_user_set(monkeypatch):
    delays = []
    monkeypatch.setenv("ESCDELAY", "200")
    monkeypatch.setattr(curses, "set_escdelay", delays.append)
    assert _run_main_for_escdelay(monkeypatch) == 0
    assert delays == []


def test_main_copes_with_a_curses_that_refuses_the_escape_delay(monkeypatch):
    def refuse(ms):
        raise curses.error("set_escdelay() returned ERR")

    monkeypatch.delenv("ESCDELAY", raising=False)
    monkeypatch.setattr(curses, "set_escdelay", refuse)
    assert _run_main_for_escdelay(monkeypatch) == 0


def test_main_copes_with_a_terminal_that_refuses_colour_and_mouse(monkeypatch):
    def fake_wrapper(fn, args):
        class _Screen:
            def keypad(self, flag):
                pass

        fn(_Screen(), args)

    class _FakeApp:
        def __init__(self, stdscr, left_path=None, right_path=None,
                     single=False):
            pass

        def run(self):
            pass

        def printwd_path(self):
            return None

    monkeypatch.setattr(curses, "wrapper", fake_wrapper)
    monkeypatch.setattr(app_mod, "App", _FakeApp)
    monkeypatch.setattr(curses, "raw", lambda: None)
    monkeypatch.setattr(curses, "has_colors", lambda: True)
    monkeypatch.setattr(curses, "start_color", lambda: None)

    def refuse(*args):
        raise curses.error("not supported")

    # Even the terminal's own default colours are refused here, which is a
    # thing an unusual terminfo entry does.
    monkeypatch.setattr(curses, "use_default_colors", refuse)
    monkeypatch.setattr(curses, "init_pair", refuse)
    monkeypatch.setattr(curses, "mousemask", refuse)
    assert main([]) == 0


def test_main_copes_with_a_locale_the_system_will_not_set(monkeypatch):
    """A container with no locales generated: the frames go ASCII, not away."""
    import locale

    def refuse(*args):
        raise locale.Error("unsupported locale setting")

    monkeypatch.setattr(locale, "setlocale", refuse)
    monkeypatch.setattr(curses, "wrapper", lambda fn, args: None)
    assert main([]) == 0


def test_main_on_a_monochrome_terminal(monkeypatch):
    def fake_wrapper(fn, args):
        class _Screen:
            def keypad(self, flag):
                pass

        fn(_Screen(), args)

    class _FakeApp:
        def __init__(self, stdscr, left_path=None, right_path=None,
                     single=False):
            pass

        def run(self):
            pass

        def printwd_path(self):
            return None

    monkeypatch.setattr(curses, "wrapper", fake_wrapper)
    monkeypatch.setattr(app_mod, "App", _FakeApp)
    for name in ("use_default_colors", "raw"):
        monkeypatch.setattr(curses, name, lambda: None)
    monkeypatch.setattr(curses, "has_colors", lambda: False)
    monkeypatch.setattr(curses, "mousemask", lambda mask: None)
    monkeypatch.setattr(curses, "mouseinterval", lambda ms: None)
    assert main([]) == 0


def test_main_swallows_a_keyboard_interrupt(monkeypatch):
    def interrupted(fn, args):
        raise KeyboardInterrupt()

    monkeypatch.setattr(curses, "wrapper", interrupted)
    assert main([]) == 0


def test_main_reports_its_version(capsys):
    with pytest.raises(SystemExit) as info:
        main(["--version"])
    assert info.value.code == 0
    printed = capsys.readouterr().out
    assert "meridian-commander" in printed
    assert "GPL-3.0-or-later" in printed


# -- where the panes open ------------------------------------------------------

@pytest.fixture
def _two_dirs(tmp_path, monkeypatch):
    """A home directory and a working directory that are not the same place."""
    home, work = tmp_path / "home", tmp_path / "work"
    home.mkdir()
    work.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(work)
    return home, work


def test_the_left_pane_opens_where_the_command_was_run(_two_dirs):
    home, work = _two_dirs
    app = App(_StubScreen())
    assert app.left.path == str(work)
    # The right pane is the other half of the pair, and stays at home.
    assert app.right.path == str(home)


def test_a_path_on_the_command_line_still_wins(_two_dirs, tmp_path):
    home, _work = _two_dirs
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    app = App(_StubScreen(), str(elsewhere))
    assert app.left.path == str(elsewhere)
    assert app.right.path == str(home)


def test_a_working_directory_that_is_gone_falls_back_to_home(_two_dirs,
                                                             monkeypatch):
    """A directory can be deleted under a running shell; that is not a crash."""
    home, _work = _two_dirs

    def deleted():
        raise FileNotFoundError("no such directory")

    monkeypatch.setattr(os, "getcwd", deleted)
    app = App(_StubScreen())
    assert app.left.path == str(home)


# -- the context menu ----------------------------------------------------------

def test_the_context_menu_view_and_edit(app, monkeypatch):
    opened = []
    monkeypatch.setattr(app_mod, "viewer_for",
                        lambda fs, path: _Recorder(opened, ("view", path)))
    monkeypatch.setattr(app_mod, "Editor",
                        lambda fs, path: _Recorder(opened, ("edit", path)))
    _point_at(app.left, "file.txt")

    _ScriptedDialogs(monkeypatch, menu=["View"])
    app._context_menu()
    _ScriptedDialogs(monkeypatch, menu=["Edit"])
    app._context_menu()
    assert [kind for kind, _ in opened] == ["view", "edit"]


def test_the_context_menu_copies_and_moves(app, tmp_path, monkeypatch):
    write(str(tmp_path / "left" / "movable.txt"), "payload")
    app.left.refresh()
    _point_at(app.left, "movable.txt")

    _ScriptedDialogs(monkeypatch, menu=["Copy to other pane"],
                     prompt=[str(tmp_path / "right")])
    app._context_menu()
    assert (tmp_path / "right" / "movable.txt").exists()

    _ScriptedDialogs(monkeypatch, menu=["Move to other pane"],
                     prompt=[str(tmp_path / "right" / "moved")])
    app._context_menu()
    assert not (tmp_path / "left" / "movable.txt").exists()


def test_the_context_menu_renames(app, tmp_path, monkeypatch):
    _point_at(app.left, "file.txt")
    _ScriptedDialogs(monkeypatch, menu=["Rename"], prompt=["renamed.txt"])
    app._context_menu()
    assert (tmp_path / "left" / "renamed.txt").exists()
    assert "Renamed" in app.message


def test_the_context_menu_deletes(app, tmp_path, monkeypatch):
    write(str(tmp_path / "left" / "doomed.txt"), "x")
    app.left.refresh()
    _point_at(app.left, "doomed.txt")
    _ScriptedDialogs(monkeypatch, menu=["Delete"], confirm=[True])
    app._context_menu()
    assert not (tmp_path / "left" / "doomed.txt").exists()


def test_the_context_menu_tags(app, monkeypatch):
    _point_at(app.left, "file.txt")
    _ScriptedDialogs(monkeypatch, menu=["Tag / untag"])
    app._context_menu()
    assert "file.txt" in app.left.selected


def test_the_context_menu_makes_a_directory(app, tmp_path, monkeypatch):
    _ScriptedDialogs(monkeypatch, menu=["New directory"], prompt=["ctxdir"])
    app._context_menu()
    assert (tmp_path / "left" / "ctxdir").is_dir()


def test_the_context_menu_makes_a_file(app, tmp_path, monkeypatch):
    _ScriptedDialogs(monkeypatch, menu=["New file"], prompt=["ctx.txt"])
    app._context_menu()
    assert (tmp_path / "left" / "ctx.txt").is_file()


def test_the_context_menu_compares_and_peeks(app, monkeypatch):
    from meridian_commander.peek import PeekPane

    opened = []
    monkeypatch.setattr(app_mod, "Comparison",
                        lambda *a: _Recorder(opened, ("compare", a[1], a[3])))
    _point_at(app.left, "file.txt")
    _point_at(app.right, "file.txt")

    _ScriptedDialogs(monkeypatch, menu=["Compare with other pane"])
    app._context_menu()
    assert [entry[0] for entry in opened] == ["compare"]

    _ScriptedDialogs(monkeypatch, menu=["Head + tail in this pane"])
    app._context_menu()
    # The pane itself becomes the view; nothing full-screen is opened.
    assert isinstance(app.left.plugin, PeekPane)


def test_the_context_menu_finds_files(app, tmp_path, monkeypatch):
    monkeypatch.setattr("meridian_commander.findfiles.FindBrowser",
                        lambda *a: _FakeBrowser(None))
    _ScriptedDialogs(monkeypatch, menu=["Find files here"], prompt=["file"])
    app._context_menu()


def test_the_context_menu_opens_a_terminal(app, monkeypatch):
    opened = []

    class _Terminal:
        def __init__(self, ctx):
            opened.append(ctx)

        def on_exit(self):
            pass

    monkeypatch.setattr("meridian_commander.plugins.terminal.TerminalPlugin",
                        _Terminal)
    _ScriptedDialogs(monkeypatch, menu=["Terminal in this pane"])
    app._context_menu()
    assert opened
    app.left.plugin = None


def test_the_context_menu_opens_a_full_screen_shell(app, monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "call",
                        lambda cmd, cwd=None: calls.append(cmd))
    for name in ("def_prog_mode", "endwin", "reset_prog_mode"):
        monkeypatch.setattr(curses, name, lambda: None)
    monkeypatch.setattr(os, "write", lambda fd, data: len(data))
    monkeypatch.setattr(app.stdscr, "clearok", lambda flag: None, raising=False)
    monkeypatch.setattr(app.stdscr, "refresh", lambda: None, raising=False)
    _ScriptedDialogs(monkeypatch, menu=["Full-screen shell"])
    app._context_menu()
    assert calls


def test_the_context_menu_titles_itself_after_the_entry(app, monkeypatch):
    _point_at(app.left, "file.txt")
    scripted = _ScriptedDialogs(monkeypatch, menu=["Cancel"])
    app._context_menu()
    assert scripted.menus[0][0] == "file.txt"


def test_the_context_menu_on_the_parent_entry_uses_the_directory(app,
                                                                 monkeypatch):
    app.left.move_to(0)
    scripted = _ScriptedDialogs(monkeypatch, menu=["Cancel"])
    app._context_menu()
    assert scripted.menus[0][0] == "left"


# -- rename --------------------------------------------------------------------

def test_rename_can_be_cancelled(app, tmp_path, monkeypatch):
    _point_at(app.left, "file.txt")
    for answer in (None, "", "file.txt"):
        _ScriptedDialogs(monkeypatch, prompt=[answer])
        app._rename()
    assert (tmp_path / "left" / "file.txt").exists()


def test_rename_refuses_the_parent_entry(app, monkeypatch):
    app.left.move_to(0)
    _ScriptedDialogs(monkeypatch)
    app._rename()


def test_rename_with_nothing_selected(app, monkeypatch):
    app.left.entries = []
    _ScriptedDialogs(monkeypatch)
    app._rename()


def test_a_failing_rename_is_reported(app, tmp_path, monkeypatch):
    _point_at(app.left, "file.txt")

    def explode(src, dst):
        raise OSError("permission denied")

    monkeypatch.setattr(app.left.fs, "rename", explode)
    scripted = _ScriptedDialogs(monkeypatch, prompt=["other.txt"])
    app._rename()
    assert "permission denied" in scripted.last_message


# -- the search mode -----------------------------------------------------------

class _SshLike(_RemoteLike, SSHFileSystem):
    def label(self):
        return f"ssh://{self.username}@{self.host}"


@pytest.fixture
def searching(app, tmp_path):
    """The left pane holding names to search, with the search mode on.

    Listed as: .., Reports/, sub/, file.txt, notes.txt, old-report.txt,
    report.txt.
    """
    (tmp_path / "left" / "Reports").mkdir()
    for name in ("notes.txt", "old-report.txt", "report.txt"):
        write(str(tmp_path / "left" / name), "x")
    app.left.refresh()
    app.handle_key(ord("/"))
    return app


def _type(app, text):
    for char in text:
        app.handle_key(ord(char) if ord(char) < 256 else char)


def _current(app):
    return app.active.current_name()


def _printable_hotkeys():
    """Every character the main keymap binds, read from handle_key itself.

    Read rather than listed, so a hotkey added later is tested here without
    anyone having to remember to add it: the search has to swallow it too.
    """
    source = inspect.getsource(App.handle_key)
    written = re.findall(r'ord\("((?:[^"\\]|\\.)+)"\)', source)
    return sorted({ast.literal_eval(f'"{text}"') for text in written} - {"/"})


_HOTKEYS = _printable_hotkeys()

#: What the search mode runs itself.  Any other method of the application
#: running while it is on is a hotkey that got out.
_THE_SEARCH_ITSELF = {"handle_key", "_search_key", "_start_search",
                      "_end_search", "_set_message"}


@pytest.fixture
def spy(searching, monkeypatch):
    """Record every action that runs, in the application and in the panes."""
    ran: list[str] = []
    for name in vars(App):
        if (name.startswith("_") and not name.startswith("__")
                and name not in _THE_SEARCH_ITSELF
                and callable(getattr(searching, name))):
            monkeypatch.setattr(searching, name,
                                lambda *a, _name=name, **k: ran.append(_name))
    for panel in (searching.left, searching.right):
        for name in ("move", "select_all", "clear_selection", "toggle_select",
                     "go_parent", "chdir", "refresh", "toggle_hidden",
                     "set_sort", "enter", "go_home", "back", "forward"):
            monkeypatch.setattr(panel, name,
                                lambda *a, _name=name, **k:
                                ran.append("panel." + _name))
    return ran


def test_slash_turns_the_search_on_and_slash_turns_it_off(app, monkeypatch):
    before = app.message
    app.handle_key(ord("/"))
    assert app.search is not None and app.search.panel is app.left
    assert "/ or Esc ends" in app.message
    app.handle_key(ord("/"))
    assert app.search is None
    assert app.message == before
    # Off again, the keys are hotkeys again.
    _ScriptedDialogs(monkeypatch, confirm=[False])
    app.handle_key(ord("q"))
    assert app.running is True and app.search is None


def test_turning_it_off_leaves_the_cursor_where_the_search_put_it(searching):
    _type(searching, "old")
    assert _current(searching) == "old-report.txt"
    searching.handle_key(ord("/"))
    assert searching.search is None
    assert _current(searching) == "old-report.txt"


def test_the_keymap_read_for_the_hotkey_test_is_the_real_one():
    # If the reading went wrong the next test would test nothing.
    assert set("qd8t!fx +-\\~<>=.?C0") <= set(_HOTKEYS)
    assert len(_HOTKEYS) >= 40


@pytest.mark.parametrize("char", _HOTKEYS)
def test_in_the_search_every_hotkey_is_part_of_the_name(searching, spy, char):
    searching.handle_key(ord(char))
    assert searching.search.pattern == char
    assert spy == []


def test_q_d_and_8_in_the_search_neither_quit_nor_delete(searching, tmp_path,
                                                          monkeypatch):
    scripted = _ScriptedDialogs(monkeypatch, confirm=[True, True, True])
    _type(searching, "report")
    for char in "qd8":
        searching.handle_key(ord(char))
    assert searching.running is True
    assert scripted.messages == []          # no quit or delete dialog
    assert (tmp_path / "left" / "report.txt").exists()
    assert searching.search.pattern == "reportqd8"


def test_each_key_goes_to_the_first_match(searching):
    searching.left.move_to(6)
    _type(searching, "r")
    assert _current(searching) == "Reports"     # a directory, so listed first
    _type(searching, "eport")
    assert _current(searching) == "Reports"
    _type(searching, ".")                   # only files have "report."
    assert _current(searching) == "old-report.txt"
    _type(searching, "t")
    assert searching.search.pattern == "report.t"


def test_a_capital_letter_makes_the_search_mind_case(searching):
    _type(searching, "re")
    assert _current(searching) == "Reports"
    searching.handle_key(curses.KEY_BACKSPACE)
    searching.handle_key(curses.KEY_BACKSPACE)
    _type(searching, "rE")
    assert searching.search.position() == (0, 0)


def test_characters_beyond_ascii_are_typed_into_the_pattern(searching,
                                                            tmp_path):
    for name in ("été.txt", "журнал"):
        write(str(tmp_path / "left" / name), "x")
    searching.left.refresh()
    searching.handle_key("ж")          # from U+0100 up, read_key's str
    assert _current(searching) == "журнал"
    searching.handle_key(curses.KEY_BACKSPACE)
    searching.handle_key(0xE9)              # Latin-1: an int, as getch gave
    assert _current(searching) == "été.txt"


@pytest.mark.parametrize("key", [curses.KEY_BACKSPACE, 127, 8])
def test_backspace_shortens_the_pattern_and_the_cursor_follows(searching,
                                                               key):
    path = searching.left.path
    _type(searching, "rep")
    searching.handle_key(curses.KEY_DOWN)
    _type(searching, "x")
    searching.handle_key(key)
    assert searching.search.pattern == "rep"
    assert _current(searching) == "Reports"
    assert searching.left.path == path          # not up to the parent


@pytest.mark.parametrize("down, up", [(curses.KEY_DOWN, curses.KEY_UP),
                                      (14, 16)])      # Ctrl-N, Ctrl-P
def test_next_and_previous_wrap_round(searching, down, up):
    _type(searching, "rep")
    seen = []
    for _ in range(4):
        searching.handle_key(down)
        seen.append(_current(searching))
    assert seen == ["old-report.txt", "report.txt", "Reports",
                    "old-report.txt"]
    searching.handle_key(up)
    searching.handle_key(up)
    assert _current(searching) == "report.txt"
    assert searching.search is not None


def test_insert_tags_the_match_and_goes_on_to_the_next(searching):
    _type(searching, "report")
    searching.handle_key(curses.KEY_IC)
    assert searching.left.selected == {"Reports"}
    assert _current(searching) == "old-report.txt"
    searching.handle_key(curses.KEY_IC)
    searching.handle_key(curses.KEY_IC)
    assert searching.left.selected == {"Reports", "old-report.txt",
                                       "report.txt"}
    assert searching.search is not None


def test_space_is_part_of_the_name_not_a_tag(searching, tmp_path):
    write(str(tmp_path / "left" / "my notes.txt"), "x")
    searching.left.refresh()
    _type(searching, "y n")
    assert _current(searching) == "my notes.txt"
    assert searching.left.selected == set()


def test_esc_ends_the_search_without_opening_the_menu_bar(searching,
                                                          monkeypatch):
    opened = []
    monkeypatch.setattr(searching, "open_menu", opened.append)
    _type(searching, "old")
    searching.handle_key(27)
    assert searching.search is None
    assert opened == []
    assert _current(searching) == "old-report.txt"


def test_alt_and_a_letter_end_the_search_and_open_that_menu(searching,
                                                            monkeypatch):
    opened, found = [], []
    monkeypatch.setattr(searching, "open_menu", opened.append)
    monkeypatch.setattr(searching, "_find_files", lambda: found.append(1))
    searching.stdscr.getch = lambda: ord("f")
    searching.handle_key(27)                # Alt+F: Esc, then the f
    assert searching.search is None
    assert opened == [1]                    # the File menu ...
    assert found == []                      # ... not f, find files


def test_enter_ends_the_search_and_opens_the_match(searching, tmp_path):
    _type(searching, "sub")
    searching.handle_key(10)
    assert searching.search is None
    assert searching.left.path == str(tmp_path / "left" / "sub")


def test_tab_ends_the_search_and_switches_panes(searching):
    _type(searching, "old")
    searching.handle_key(9)
    assert searching.search is None
    assert searching.active is searching.right
    assert searching.left.current_name() == "old-report.txt"


def test_a_real_f_key_ends_the_search_and_acts_on_the_match(searching,
                                                            tmp_path,
                                                            monkeypatch):
    _type(searching, "old")
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    searching.handle_key(curses.KEY_F5)
    assert searching.search is None
    assert (tmp_path / "right" / "old-report.txt").exists()


@pytest.mark.parametrize("key, cursor", [(curses.KEY_HOME, 0),
                                         (curses.KEY_END, 6)])
def test_other_keys_that_are_not_text_end_it_and_do_their_job(searching, key,
                                                              cursor):
    _type(searching, "old")
    searching.handle_key(key)
    assert searching.search is None
    assert searching.left.cursor == cursor


def test_a_change_of_directory_ends_the_search(searching, tmp_path):
    _type(searching, "rep")
    searching.handle_key(curses.KEY_LEFT)       # up to the parent
    assert searching.search is None
    assert searching.left.path == str(tmp_path)


def test_go_to_path_ends_the_search_first(searching, tmp_path, monkeypatch):
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    searching.handle_key(7)                     # Ctrl-G
    assert searching.search is None
    assert searching.left.path == str(tmp_path / "right")


def test_an_unbound_key_code_ends_the_search(searching):
    _type(searching, "old")
    searching.handle_key(0x1234)
    assert searching.search is None
    assert _current(searching) == "old-report.txt"


def test_a_resize_keeps_the_search(searching):
    _type(searching, "old")
    searching.handle_key(curses.KEY_RESIZE)
    assert searching.search is not None
    assert searching.search.pattern == "old"


def test_a_click_ends_the_search(searching, monkeypatch):
    searching._panel_boxes = [(searching.left, 1, 0, 21, 40),
                              (searching.right, 1, 40, 21, 40)]
    _type(searching, "old")
    _mouse(monkeypatch, 41, 4, curses.BUTTON1_CLICKED)
    searching.handle_key(curses.KEY_MOUSE)
    assert searching.search is None
    assert searching.active is searching.right


def test_a_click_in_the_searched_pane_ends_it_and_moves_the_cursor(
        searching, monkeypatch):
    searching._panel_boxes = [(searching.left, 1, 0, 21, 40),
                              (searching.right, 1, 40, 21, 40)]
    _type(searching, "old")
    _mouse(monkeypatch, 5, 3 + 3, curses.BUTTON1_CLICKED)      # file.txt
    searching.handle_key(curses.KEY_MOUSE)
    assert searching.search is None
    assert _current(searching) == "file.txt"


def test_a_plugin_pane_still_gets_the_slash(app):
    plugin = _Plugin(None)
    app.left.plugin = plugin
    app.handle_key(ord("/"))
    assert plugin.keys == [ord("/")]
    assert app.search is None


def test_a_plugin_that_hands_the_slash_back_is_not_searched(app):
    """It draws the pane, so a search would move a cursor nobody can see."""
    plugin = _Plugin(None)
    plugin.answer = None
    app.left.plugin = plugin
    app.handle_key(ord("/"))
    assert app.search is None
    assert "directory listing" in app.message


@pytest.mark.parametrize("backend", [_SftpLike, _SshLike, _FtpLike, "archive"])
def test_remote_and_archive_panes_are_searched_without_asking_them_again(
        app, tmp_path, monkeypatch, backend):
    if backend == "archive":
        write_zip(str(tmp_path / "left" / "bundle.zip"),
                  {"report.txt": "x", "notes.txt": "x", "old-report.txt": "x"})
        app.left.refresh()
        _point_at(app.left, "bundle.zip")
        app._activate_entry()
    else:
        for name in ("report.txt", "notes.txt", "old-report.txt"):
            write(str(tmp_path / "left" / name), "x")
        assert app.left.set_location(backend(), str(tmp_path / "left"))
    fs = app.left.fs
    asked = []
    real = fs.listdir
    monkeypatch.setattr(fs, "listdir",
                        lambda path: asked.append(path) or real(path))
    app.handle_key(ord("/"))
    _type(app, "rep")
    assert _current(app) == "old-report.txt"
    app.handle_key(curses.KEY_DOWN)
    assert _current(app) == "report.txt"
    app.handle_key(curses.KEY_BACKSPACE)
    app.handle_key(ord("/"))
    assert asked == []


# -- background commands (MC-027): the & menu and its dialogs -------------------

from meridian_commander import commands as saved_commands  # noqa: E402
from meridian_commander.app import MENUS  # noqa: E402
from meridian_commander.commandpane import CommandPane  # noqa: E402
from meridian_commander.commands import SavedCommand  # noqa: E402

from command_stubs import wait_until  # noqa: E402
from support import terminal_text  # noqa: E402


@pytest.fixture
def commanding(app, stubs):
    """The app, with the stub programs on its PATH; its commands are
    stopped at the end."""
    yield app
    app.commands.stop_all(0.5)


def _shown(command) -> str:
    with command.lock:
        return terminal_text(command.screen)


def _record_defaults(monkeypatch):
    """What each prompt was filled with, on top of the scripted answers."""
    defaults = []
    scripted = dialogs.prompt

    def prompt(stdscr, title, label, default="", **kwargs):
        defaults.append(default)
        return scripted(stdscr, title, label, default, **kwargs)

    monkeypatch.setattr(dialogs, "prompt", prompt)
    return defaults


def test_ampersand_opens_the_commands_menu(commanding, monkeypatch):
    saved_commands.save([SavedCommand("http", "python3 -m http.server 8000"),
                         SavedCommand("docs", "make livehtml", "/srv/docs")])
    scripted = _ScriptedDialogs(monkeypatch, menu=[None])
    commanding.handle_key(ord("&"))
    title, options = scripted.menus[0]
    assert title == "Background commands"
    assert options == ["docs  --  make livehtml  (in /srv/docs)",
                       "http  --  python3 -m http.server 8000",
                       "Type a command...", "Add...", "Edit...", "Delete...",
                       "Cancel"]
    # Each saved command has a letter of its own -- docs gives way to
    # Delete's d -- and the five fixed entries keep their initials.
    assert scripted.menu_keys[0] == ["b", "h", "t", "a", "e", "d", "c"]
    assert scripted.menu_texts[0] == \
        f"Blank directory: {commanding.left.path}"
    assert commanding.commands.commands == []


def test_the_command_menu_offers_it(commanding, monkeypatch):
    command_menu = next(m for m in MENUS if m["name"] == "command")
    entry = next(i for i in command_menu["items"]
                 if i.get("name") == "commands")
    assert entry["key"] == "&"
    assert entry["label"] == "Bac~k~ground commands..."
    scripted = _ScriptedDialogs(monkeypatch, menu=["Cancel"])
    commanding._dispatch("commands")
    assert scripted.menus[0][0] == "Background commands"
    assert commanding.commands.commands == []


def test_a_saved_command_starts_in_its_own_directory(commanding, tmp_path,
                                                     monkeypatch):
    site = tmp_path / "site"
    site.mkdir()
    saved_commands.save([SavedCommand("site", "fake-server 8123", str(site))])
    _ScriptedDialogs(monkeypatch, menu=["site"])
    commanding.handle_key(ord("&"))
    [command] = commanding.commands.commands
    assert (command.name, command.directory) == ("site", str(site))
    assert commanding.message == (f"Command &1 'site' running in {site} "
                                  f"-- J shows it")
    assert wait_until(lambda: f"port 8123 from {site}" in _shown(command))
    assert commanding.left.plugin is None            # in the background


@pytest.mark.parametrize("side", ["left", "right"])
def test_a_blank_directory_is_the_active_panes(commanding, monkeypatch, side):
    saved_commands.save([SavedCommand("here", "pwd")])
    commanding.active = getattr(commanding, side)
    _ScriptedDialogs(monkeypatch, menu=["here"])
    commanding.handle_key(ord("&"))
    assert commanding.commands.commands[0].directory == commanding.active.path


def test_a_saved_directory_may_start_with_a_tilde(commanding, tmp_path,
                                                  monkeypatch):
    (tmp_path / "site").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    saved_commands.save([SavedCommand("home", "true", "~/site")])
    _ScriptedDialogs(monkeypatch, menu=["home"])
    commanding.handle_key(ord("&"))
    assert commanding.commands.commands[0].directory == str(tmp_path / "site")


@pytest.mark.parametrize("directory", ["/no/such/directory", "site"])
def test_a_saved_directory_that_is_not_one_is_refused(commanding, monkeypatch,
                                                      directory):
    saved_commands.save([SavedCommand("gone", "true", directory)])
    scripted = _ScriptedDialogs(monkeypatch, menu=["gone"])
    commanding.handle_key(ord("&"))
    assert scripted.messages[-1] == (
        "Background commands",
        f"{directory} is not a directory\non this computer.", True)
    assert commanding.commands.commands == []


def test_a_saved_command_with_no_line_is_refused(commanding, monkeypatch):
    saved_commands.save([SavedCommand("bare", "")])
    scripted = _ScriptedDialogs(monkeypatch, menu=["bare"])
    commanding.handle_key(ord("&"))
    assert "'bare' has no command line" in scripted.last_message
    assert commanding.commands.commands == []


def test_a_saved_command_already_running_is_offered_to_show(commanding,
                                                            monkeypatch):
    saved_commands.save([SavedCommand("web", "fake-server")])
    scripted = _ScriptedDialogs(
        monkeypatch, menu=["web", "web", "Show it", "web", "Cancel",
                           "web", "Start another"])
    commanding.handle_key(ord("&"))
    [first] = commanding.commands.commands
    commanding.handle_key(ord("&"))
    assert scripted.menus[2] == ("web", ["Show it", "Start another", "Cancel"])
    assert scripted.menu_texts[2] == "'web' is running already (&1)."
    pane = commanding.left.plugin
    assert isinstance(pane, CommandPane) and pane.command is first
    commanding._close_plugin(commanding.left)
    commanding.handle_key(ord("&"))                  # then Cancel
    assert commanding.commands.commands == [first]
    commanding.handle_key(ord("&"))                  # then Start another
    assert len(commanding.commands.running()) == 2


def test_typing_a_command_runs_it_with_the_shell_here(commanding, monkeypatch):
    scripted = _ScriptedDialogs(
        monkeypatch, menu=["Type a command..."],
        prompt=["  echo typed-$((6*7)) | tr - +  ", None])
    commanding.handle_key(ord("&"))
    [command] = commanding.commands.commands
    assert command.line == "echo typed-$((6*7)) | tr - +"
    assert (command.name, command.directory) == ("echo", commanding.left.path)
    assert scripted.prompts[0] == f"Command to run in {commanding.left.path}:"
    assert wait_until(lambda: "typed+42" in _shown(command))
    # Offered to save, and Esc said no.
    assert scripted.prompts[1] == "Save it to the list as (Esc: not saved):"
    assert saved_commands.load() == []


def test_a_typed_command_that_cannot_start_is_not_offered_to_save(
        commanding, monkeypatch):
    from meridian_commander import background

    def no_pty(directory, argv):
        raise OSError("out of pseudo-terminals")

    monkeypatch.setattr(background, "spawn", no_pty)
    scripted = _ScriptedDialogs(monkeypatch, menu=["Type a command..."],
                                prompt=["fake-server"])
    commanding.handle_key(ord("&"))
    assert scripted.last_message == ("Could not start fake-server:\n"
                                     "out of pseudo-terminals")
    assert len(scripted.prompts) == 1 and commanding.commands.commands == []


@pytest.mark.parametrize("typed", [None, "   "])
def test_esc_or_nothing_typed_runs_nothing(commanding, monkeypatch, typed):
    scripted = _ScriptedDialogs(monkeypatch, menu=["Type a command..."],
                                prompt=[typed])
    commanding.handle_key(ord("&"))
    assert commanding.commands.commands == [] and len(scripted.prompts) == 1


def test_a_typed_command_can_be_saved(commanding, tmp_path, monkeypatch):
    scripted = _ScriptedDialogs(
        monkeypatch, menu=["Type a command..."],
        prompt=["fake-server 8200", " site ", str(tmp_path)])
    defaults = _record_defaults(monkeypatch)
    commanding.handle_key(ord("&"))
    assert defaults == ["", "fake-server", commanding.left.path]
    assert scripted.prompts[2] == ("Directory (blank: the active pane's when "
                                   "started):")
    assert saved_commands.load() == [
        SavedCommand("site", "fake-server 8200", str(tmp_path))]
    [command] = commanding.commands.commands
    assert command.name == "site"                    # the running one too
    assert commanding.message == ("Command &1 running, and saved as 'site' "
                                  "-- & starts it again")


@pytest.mark.parametrize("answers", [["bad[name"], ["ok", None]])
def test_a_typed_command_not_saved_after_all(commanding, monkeypatch,
                                             answers):
    scripted = _ScriptedDialogs(monkeypatch, menu=["Type a command..."],
                                prompt=["true"] + answers)
    commanding.handle_key(ord("&"))
    assert saved_commands.load() == []
    assert len(commanding.commands.commands) == 1    # it still ran
    if answers == ["bad[name"]:
        assert scripted.messages[-1][2] is True
        assert "cannot be empty, contain [ or ]" in scripted.last_message


def test_adding_a_command(commanding, monkeypatch):
    scripted = _ScriptedDialogs(monkeypatch, menu=["Add..."],
                                prompt=[" web ", " fake-server 9 ", "  "])
    defaults = _record_defaults(monkeypatch)
    commanding.handle_key(ord("&"))
    assert defaults == ["", "", ""]
    assert scripted.prompts == ["Name:", "Command line (run by your shell):",
                                "Directory (blank: the active pane's when "
                                "started):"]
    assert saved_commands.load() == [SavedCommand("web", "fake-server 9")]
    assert commanding.message == ("Command 'web' saved -- & then its letter "
                                  "starts it")
    assert commanding.commands.commands == []        # saved, not started


@pytest.mark.parametrize("answers", [[None], ["web", None],
                                     ["web", "true", None]])
def test_esc_at_any_prompt_adds_nothing(commanding, monkeypatch, answers):
    _ScriptedDialogs(monkeypatch, menu=["Add..."], prompt=answers)
    commanding.handle_key(ord("&"))
    assert saved_commands.load() == []


@pytest.mark.parametrize("answers, said", [
    (["DEFAULT"], "cannot be empty, contain [ or ],\nor be called DEFAULT."),
    (["  "], "cannot be empty"),
    (["web", "   "], "A command needs a command line."),
])
def test_adding_refuses_what_cannot_be_kept(commanding, monkeypatch, answers,
                                            said):
    scripted = _ScriptedDialogs(monkeypatch, menu=["Add..."], prompt=answers)
    commanding.handle_key(ord("&"))
    assert said in scripted.last_message and scripted.messages[-1][2]
    assert saved_commands.load() == []


@pytest.mark.parametrize("replace", [False, True])
def test_adding_over_a_name_already_there_asks(commanding, monkeypatch,
                                               replace):
    saved_commands.save([SavedCommand("web", "old")])
    scripted = _ScriptedDialogs(monkeypatch, menu=["Add..."],
                                prompt=["web", "new", ""], confirm=[replace])
    commanding.handle_key(ord("&"))
    assert scripted.messages[-1][1] == "'web' already exists.\nReplace it?"
    assert saved_commands.load() == [
        SavedCommand("web", "new" if replace else "old")]


def test_editing_changes_an_entry_in_place_renaming_it(commanding,
                                                       monkeypatch):
    saved_commands.save([SavedCommand("alpha", "a"),
                         SavedCommand("web", "serve", "/srv/web")])
    scripted = _ScriptedDialogs(monkeypatch, menu=["Edit...", "web"],
                                prompt=["site", "serve --port 9", ""])
    defaults = _record_defaults(monkeypatch)
    commanding.handle_key(ord("&"))
    assert scripted.menus[1][0] == "Edit command"
    assert scripted.menus[1][1] == ["alpha  --  a",
                                    "web  --  serve  (in /srv/web)", "Cancel"]
    assert scripted.menu_keys[1] == ["a", "w", "c"]
    assert defaults == ["web", "serve", "/srv/web"]   # filled in as they were
    assert saved_commands.load() == [SavedCommand("alpha", "a"),
                                     SavedCommand("site", "serve --port 9")]
    assert commanding.message == "Command 'site' saved"


def test_editing_without_a_rename_does_not_ask(commanding, monkeypatch):
    saved_commands.save([SavedCommand("web", "serve")])
    scripted = _ScriptedDialogs(monkeypatch, menu=["Edit...", "web"],
                                prompt=["web", "serve -v", ""])
    commanding.handle_key(ord("&"))
    assert saved_commands.load() == [SavedCommand("web", "serve -v")]
    assert not any("already exists" in text for _, text, _ in scripted.messages)


@pytest.mark.parametrize("menu, prompt", [
    (["Edit...", "Cancel"], []), (["Edit...", None], []),
    (["Edit...", "web"], [None]),
])
def test_an_edit_given_up_changes_nothing(commanding, monkeypatch, menu,
                                          prompt):
    saved_commands.save([SavedCommand("web", "serve")])
    _ScriptedDialogs(monkeypatch, menu=menu, prompt=prompt)
    commanding.handle_key(ord("&"))
    assert saved_commands.load() == [SavedCommand("web", "serve")]


@pytest.mark.parametrize("entry", ["Edit...", "Delete..."])
def test_nothing_to_edit_or_delete_says_so(commanding, monkeypatch, entry):
    scripted = _ScriptedDialogs(monkeypatch, menu=[entry])
    commanding.handle_key(ord("&"))
    assert scripted.messages == [("Background commands",
                                  "No commands saved yet.", False)]


def test_deleting_asks_first(commanding, monkeypatch):
    saved_commands.save([SavedCommand("web", "serve"),
                         SavedCommand("zz", "x")])
    scripted = _ScriptedDialogs(monkeypatch,
                                menu=["Delete...", "web", "Delete...", "web"],
                                confirm=[False, True])
    commanding.handle_key(ord("&"))
    assert scripted.messages[-1] == ("Delete command",
                                     "Delete 'web'?\nserve", False)
    assert len(saved_commands.load()) == 2
    commanding.handle_key(ord("&"))
    assert saved_commands.load() == [SavedCommand("zz", "x")]
    assert commanding.message == "Command 'web' deleted"


def test_a_list_that_cannot_be_written_says_so(commanding, monkeypatch):
    saved_commands.save([SavedCommand("web", "serve")])

    def refused(items, path=None):
        raise OSError("read-only file system")

    monkeypatch.setattr(saved_commands, "save", refused)
    scripted = _ScriptedDialogs(
        monkeypatch, menu=["Add...", "Delete...", "web"],
        prompt=["new", "x", ""], confirm=[True])
    commanding.handle_key(ord("&"))
    assert scripted.messages[-1] == (
        "Background commands",
        "Could not write commands:\nread-only file system", True)
    commanding.handle_key(ord("&"))
    assert scripted.messages[-1] == (
        "Delete command", "Could not write commands:\nread-only file system",
        True)


def test_the_help_describes_background_commands(app, monkeypatch):
    scripted = _ScriptedDialogs(monkeypatch)
    app.handle_key(curses.KEY_F1)
    # Each phrase under the key it belongs to, not merely somewhere.
    entries = {keys: text for section in scripted.helps[-1]
               for keys, text in section.entries}
    assert entries["&"].startswith("background commands")
    for phrase in ("Type a command", "Add/Edit/Delete the list",
                   "Ctrl-] then q hides it, k stops it", "local panes only",
                   "Quitting stops them"):
        assert phrase in entries["&"]
    for phrase in ("Enter shows one in", "k stops it, d removes an ended one"):
        assert phrase in entries["J"]


def test_the_manual_describes_what_the_help_does():
    """F1 and the manual name the same keys, where the manual is shipped."""
    usage = os.path.join(os.path.dirname(__file__), "..", "docs", "usage.md")
    if not os.path.exists(usage):
        pytest.skip("the manual is not part of this tree")
    with open(usage, encoding="utf-8") as handle:
        text = handle.read()
    assert "## Running commands in the background" in text
    for phrase in ("| `&` |", "**Type a command…**", "`Ctrl-]` then `q`",
                   "`Ctrl-]` then `k`", "commands.ini", "`d` removes"):
        assert phrase in text
