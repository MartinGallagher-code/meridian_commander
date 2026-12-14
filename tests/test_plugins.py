# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""Plug-in discovery and the built-in plug-ins."""

from __future__ import annotations

import curses
import importlib
import os

import pytest

from meridian_commander import plugins
from meridian_commander.plugin_api import PluginContext
from meridian_commander.plugins.find_files import FindFiles
from meridian_commander.plugins.terminal import TerminalPlugin

from test_containers import Engines


# -- discovery -----------------------------------------------------------------

def test_the_builtin_plugins_are_found():
    classes, errors = plugins.discover()
    names = [c.name for c in classes]
    assert "Find in other pane" in names
    assert errors == []
    # The menu is sorted by name so it does not shuffle between runs.
    assert names == sorted(names, key=str.lower)


def test_the_menu_offers_exactly_the_kept_builtins(tmp_path, monkeypatch):
    """MC-042 took fifteen plug-ins out; these seven are what is left.

    Terminal's class stays (the ``t`` key, the command and program panes,
    background jobs and container terminals are all built on it), but it is
    no longer offered in the menu.
    """
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))   # no user plug-ins
    names = [c.name for c in plugins.discover()[0]]
    assert names == ["Compare panes", "Containers", "Find in other pane",
                     "JSON push", "Make archive", "Processes", "SSH doctor"]


def test_each_builtin_answers_to_a_letter_of_its_own_name(tmp_path,
                                                         monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    classes = plugins.discover()[0]
    letters = dict(zip((c.name for c in classes),
                       plugins.menu_letters(classes)))
    assert letters == {
        "Compare panes": "o", "Containers": "n", "Find in other pane": "f",
        "JSON push": "u", "Make archive": "m", "Processes": "p",
        "SSH doctor": "s",
    }
    for name, letter in letters.items():
        assert letter in name.lower()
    assert "c" not in letters.values()            # Cancel's


def test_every_builtins_menu_row_fits_without_being_cut():
    for cls in plugins.discover()[0]:
        label = plugins.menu_label(cls)
        assert label == f"{cls.name} -- {cls.description}"
        assert len(label) <= plugins.MENU_LABEL_WIDTH


class _Described:
    name = "Mine"
    description = "Search every file under the other pane for a word"


def test_a_long_description_is_cut_at_a_word():
    label = plugins.menu_label(_Described, width=30)
    assert label == "Mine -- Search every file..."
    assert len(label) <= 30


def test_a_description_with_no_whole_word_room_is_cut_where_it_must_be():
    class Wordy(_Described):
        description = "Supercalifragilisticexpialidocious"
    label = plugins.menu_label(Wordy, width=20)
    assert label == "Mine -- Supercali..."
    assert len(label) == 20


def test_a_plugin_without_a_description_is_just_its_name():
    class Bare(_Described):
        description = ""
    assert plugins.menu_label(Bare) == "Mine"


def test_the_search_path_starts_with_the_builtins(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    dirs = plugins.plugin_dirs()
    assert dirs[0] == plugins.builtin_plugin_dir()
    assert dirs[1] == plugins.user_plugin_dir()
    assert dirs[1].endswith("meridian-commander/plugins")


def test_a_user_plugin_is_discovered(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    pdir = tmp_path / "meridian-commander" / "plugins"
    pdir.mkdir(parents=True)
    (pdir / "mine.py").write_text(
        "from meridian_commander.plugin_api import InputOutputPlugin\n"
        "class Mine(InputOutputPlugin):\n"
        "    name = 'Mine'\n"
        "    description = 'a user plugin'\n"
        "    def process(self, line):\n"
        "        return line\n"
    )
    classes, errors = plugins.discover()
    assert "Mine" in [c.name for c in classes]
    assert errors == []


def test_a_broken_user_plugin_is_reported_not_fatal(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    pdir = tmp_path / "meridian-commander" / "plugins"
    pdir.mkdir(parents=True)
    (pdir / "broken.py").write_text("raise RuntimeError('bad plugin')\n")

    classes, errors = plugins.discover()
    assert any("broken.py: bad plugin" in e for e in errors)
    # The working built-ins are still offered.
    assert "Find in other pane" in [c.name for c in classes]


def test_private_and_non_python_files_are_skipped(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    pdir = tmp_path / "meridian-commander" / "plugins"
    pdir.mkdir(parents=True)
    (pdir / "_helper.py").write_text("raise RuntimeError('never loaded')\n")
    (pdir / "notes.txt").write_text("not a plugin")

    _, errors = plugins.discover()
    assert errors == []


def test_a_missing_plugin_directory_is_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "nowhere"))
    _, errors = plugins.discover()
    assert errors == []


def test_a_builtin_that_fails_to_import_is_reported(monkeypatch):
    real_import = importlib.import_module

    def flaky(name, *args, **kwargs):
        if name.endswith(".find_files"):
            raise ImportError("pretend this one is broken")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(plugins.importlib, "import_module", flaky)
    classes, errors = plugins.discover()
    assert any("find_files: pretend this one is broken" in e for e in errors)
    assert "Find in other pane" not in [c.name for c in classes]


def test_a_duplicate_plugin_name_is_only_offered_once(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    pdir = tmp_path / "meridian-commander" / "plugins"
    pdir.mkdir(parents=True)
    (pdir / "clash.py").write_text(
        "from meridian_commander.plugin_api import InputOutputPlugin\n"
        "class Clash(InputOutputPlugin):\n"
        "    name = 'Find in other pane'\n"
        "    description = 'shadows a built-in'\n"
        "    def process(self, line):\n"
        "        return line\n"
    )
    classes, _ = plugins.discover()
    names = [c.name for c in classes]
    assert names.count("Find in other pane") == 1


# -- find in other pane --------------------------------------------------------

@pytest.fixture
def find_ctx(data_ctx):
    return data_ctx({
        "notes.txt": "x",
        "sub/deep.txt": "y",
        "sub/other.log": "z",
    })


def test_find_plugin_greeting_names_the_target(find_ctx):
    plugin = FindFiles(find_ctx)
    assert "Searching under" in plugin.greeting
    assert find_ctx.other_path in plugin.greeting


def test_find_plugin_needs_a_pattern(find_ctx):
    plugin = FindFiles(find_ctx)
    assert plugin.process("   ") == "Give a pattern, e.g. *.txt"


def test_find_plugin_lists_matches_recursively(find_ctx):
    plugin = FindFiles(find_ctx)
    summary = plugin.process("*.txt")
    printed = "\n".join(plugin.output)
    assert "notes.txt" in printed
    assert "sub/deep.txt" in printed
    assert "other.log" not in printed
    assert summary == "2 match(es)"


def test_find_plugin_marks_directories(find_ctx):
    plugin = FindFiles(find_ctx)
    plugin.process("sub")
    assert any(line.strip() == "sub/" for line in plugin.output)


def test_find_plugin_reports_an_unreadable_directory(data_ctx, monkeypatch):
    ctx = data_ctx({"sub/a.txt": "x"})
    real_listdir = ctx.other_fs.listdir

    def selective(path):
        if path.endswith("/sub"):
            raise PermissionError("permission denied")
        return real_listdir(path)

    monkeypatch.setattr(ctx.other_fs, "listdir", selective)
    plugin = FindFiles(ctx)
    plugin.process("*")
    assert any("permission denied" in line for line in plugin.output)


def test_find_plugin_stops_at_the_result_cap(data_ctx, monkeypatch):
    monkeypatch.setattr("meridian_commander.plugins.find_files.MAX_RESULTS", 3)
    ctx = data_ctx({f"f{i}.txt": "x" for i in range(10)})
    plugin = FindFiles(ctx)
    summary = plugin.process("*.txt")
    assert "stopped at 3" in summary


def test_find_plugin_respects_the_depth_cap(data_ctx, monkeypatch):
    monkeypatch.setattr("meridian_commander.plugins.find_files.MAX_DEPTH", 0)
    ctx = data_ctx({"a/b/deep.txt": "x"})
    assert FindFiles(ctx).process("deep") == "0 match(es)"


# -- every built-in, drawn by the application (MC-030) -------------------------

def _builtins() -> list[type]:
    """The plug-ins shipped in the package, as the menu offers them.

    Terminal is not in the menu since MC-042, but ``t`` opens it in a pane
    just as the menu opened the others, so it is drawn here too.
    """
    return [cls for cls in plugins.discover()[0]
            if cls.__module__.startswith(plugins.__name__ + ".")
            ] + [TerminalPlugin]


@pytest.mark.parametrize("cls", _builtins(), ids=lambda cls: cls.__name__)
def test_every_builtin_draws_as_the_active_panes_plugin(app, cls, tmp_path,
                                                        monkeypatch):
    """Each built-in opened as the menu opens it, then a whole frame drawn.

    The plug-ins' own suites draw each one into a window; only the
    application's draw() also asks the plug-in where the terminal's cursor
    goes.  1.21.0 to 1.25.0 ended the program there on Processes and
    Containers, which keep their selected row as ``cursor``.
    """
    engines = Engines(tmp_path / "engines", monkeypatch)
    engines.install("podman")             # Containers, not the machine's own
    monkeypatch.setenv("PATH", os.pathsep.join([str(engines.bin),
                                                "/usr/bin", "/bin"]))
    monkeypatch.setenv("SHELL", "/bin/sh")                    # Terminal
    monkeypatch.setattr(curses, "doupdate", lambda: None)
    shown: list[int] = []
    monkeypatch.setattr(curses, "curs_set", shown.append)
    plugin = cls(PluginContext(app=app, own_panel=app.left,
                               other_panel=app.right))
    app.left.plugin = plugin
    app.active = app.left
    try:
        app.draw()
    finally:
        plugin.on_exit()
    assert shown == []              # none of them has a cursor to show
