# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""The application's file operations: copy, move, delete, mkdir, sync, view."""

from __future__ import annotations

import curses
import os
import shutil
import zipfile

import pytest

from meridian_commander import app as app_mod
from meridian_commander import dialogs
from meridian_commander import sync as sync_mod
from meridian_commander.archive import ArchiveFileSystem
from meridian_commander.filesystems import LocalFileSystem
from meridian_commander.operations import OperationCancelled
from meridian_commander.viewer import Viewer

from support import _ScriptedDialogs, read, write, write_tar, write_zip


@pytest.fixture(autouse=True)
def _no_refresh(monkeypatch):
    """_sync draws mid-operation; the stub screen cannot paint a real one.

    ACS_VLINE only exists once curses has been initialised on a real
    terminal, so it is pinned here rather than depending on test order.
    """
    monkeypatch.setattr(curses, "doupdate", lambda: None)
    monkeypatch.setattr(curses, "ACS_VLINE",
                        getattr(curses, "ACS_VLINE", ord("|")), raising=False)
    monkeypatch.setattr(curses, "has_colors", lambda: False)


@pytest.fixture(autouse=True)
def _quiet_progress(monkeypatch):
    """Replace the progress window; it needs a real screen and adds nothing."""

    class _Progress:
        def __init__(self, stdscr, title):
            self.title = title
            self.updates: list = []
            self.overall: list[str] = []
            self.cancel_after = None
            self.closed = False

        def set_overall(self, text):
            self.overall.append(text)

        def update(self, cur, total, label):
            self.updates.append((cur, total, label))

        def cancelled(self):
            if self.cancel_after is None:
                return False
            return len(self.overall) > self.cancel_after

        def close(self):
            self.closed = True

    made = []

    def factory(stdscr, title):
        dlg = _Progress(stdscr, title)
        made.append(dlg)
        return dlg

    monkeypatch.setattr(dialogs, "ProgressDialog", factory)
    return made


def _files(app, tmp_path, **names):
    for name, content in names.items():
        write(str(tmp_path / "left" / name), content)
    app.left.refresh()


def _point_at(panel, name):
    panel.move_to([e.name for e in panel.entries].index(name))


# -- copy and move -------------------------------------------------------------

def test_a_relative_destination_lands_beside_the_other_pane(app, tmp_path,
                                                           monkeypatch):
    """The prompt is pre-filled with the pane's path; clearing it and typing a
    folder name is the ordinary way to ask for a new folder beside it.

    That used to be written next to wherever the shell that started the
    application happened to be, where the pane would never show it.
    """
    _files(app, tmp_path, a="payload")
    _point_at(app.left, "a")
    _ScriptedDialogs(monkeypatch, prompt=["backup"])
    app._copy()
    assert read(str(tmp_path / "right" / "backup" / "a")) == "payload"
    assert not (tmp_path / "backup").exists()


def test_copy_the_entry_under_the_cursor(app, tmp_path, monkeypatch):
    _files(app, tmp_path, a="payload")
    _point_at(app.left, "a")
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._copy()
    assert read(str(tmp_path / "right" / "a")) == "payload"
    assert "Copy complete: 1 item(s)" in app.message


def test_copy_several_tagged_entries(app, tmp_path, monkeypatch):
    _files(app, tmp_path, a="one", b="two")
    app.left.selected = {"a", "b"}
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._copy()
    assert "Copy 2 items to:" in scripted.prompts[0]
    assert read(str(tmp_path / "right" / "a")) == "one"
    assert read(str(tmp_path / "right" / "b")) == "two"
    # The tags are cleared once the work is done.
    assert app.left.selected == set()


def test_move_removes_the_source(app, tmp_path, monkeypatch):
    _files(app, tmp_path, a="payload")
    _point_at(app.left, "a")
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._move()
    assert read(str(tmp_path / "right" / "a")) == "payload"
    assert not (tmp_path / "left" / "a").exists()
    assert "Move complete" in app.message


def test_a_copy_says_which_symlinked_directories_it_left(app, tmp_path,
                                                         monkeypatch):
    """An archive cannot hold a link, so a link to a directory is left out
    and named rather than turned into an empty directory."""
    path = _into_archive(app, tmp_path)
    write(str(tmp_path / "left" / "tree" / "a.txt"), "A")
    (tmp_path / "left" / "tree" / "sub").mkdir()
    os.symlink(str(tmp_path / "left" / "tree" / "sub"),
               str(tmp_path / "left" / "tree" / "link"))
    app.left.refresh()
    _point_at(app.left, "tree")
    scripted = _ScriptedDialogs(monkeypatch, prompt=["/"])

    app._copy()

    assert _zip_contents(path)["tree/a.txt"] == b"A"
    assert "1 symlinked directory skipped" in app.message
    assert "link" in scripted.last_message


def test_a_move_that_skipped_a_link_says_the_source_was_kept(app, tmp_path,
                                                             monkeypatch):
    path = _into_archive(app, tmp_path)
    write(str(tmp_path / "left" / "tree" / "a.txt"), "A")
    (tmp_path / "left" / "tree" / "sub").mkdir()
    for name in ("link", "link2"):
        os.symlink(str(tmp_path / "left" / "tree" / "sub"),
                   str(tmp_path / "left" / "tree" / name))
    app.left.refresh()
    _point_at(app.left, "tree")
    _ScriptedDialogs(monkeypatch, prompt=["/"])

    app._move()

    assert _zip_contents(path)["tree/a.txt"] == b"A"
    assert "2 symlinked directories skipped" in app.message
    assert app.message.endswith(", source kept")
    assert (tmp_path / "left" / "tree" / "a.txt").exists()


# -- keeping the other pane true ----------------------------------------------

def _both_panes_on(app, path):
    """Point the right pane at ``path`` too, as '=' (mirror) would."""
    app.right.set_location(app.left.fs, str(path))


def test_a_delete_reaches_the_other_pane_showing_the_same_directory(
        app, tmp_path, monkeypatch):
    """Only the pane doing the work used to be reloaded.

    The deleted file stayed listed in the other pane, where Enter on it failed
    and F5 offered to copy something that was no longer there.
    """
    _files(app, tmp_path, doomed="x")
    _both_panes_on(app, tmp_path / "left")
    _point_at(app.left, "doomed")
    _ScriptedDialogs(monkeypatch, confirm=[True])

    app._delete()

    assert "doomed" not in [e.name for e in app.right.entries]
    assert app.message == "Deleted 1 item(s)"


@pytest.mark.parametrize("action, prompt, expected", [
    ("_touch", "fresh.txt", "fresh.txt"),
    ("_mkdir", "fresh_dir", "fresh_dir"),
])
def test_a_new_entry_appears_in_both_panes(app, tmp_path, monkeypatch,
                                           action, prompt, expected):
    _both_panes_on(app, tmp_path / "left")
    _ScriptedDialogs(monkeypatch, prompt=[prompt])

    getattr(app, action)()

    assert expected in [e.name for e in app.right.entries]


def test_a_rename_reaches_the_other_pane(app, tmp_path, monkeypatch):
    _files(app, tmp_path, before="x")
    _both_panes_on(app, tmp_path / "left")
    _point_at(app.left, "before")
    _ScriptedDialogs(monkeypatch, prompt=["after"])

    app._rename()

    names = [e.name for e in app.right.entries]
    assert "after" in names and "before" not in names


def test_a_pane_inside_a_deleted_tree_is_reloaded(app, tmp_path, monkeypatch):
    """It was left listing a directory that no longer exists."""
    write(str(tmp_path / "left" / "tree" / "inner" / "f.txt"), "f")
    app.left.refresh()
    app.right.chdir(str(tmp_path / "left" / "tree" / "inner"))
    _point_at(app.left, "tree")
    _ScriptedDialogs(monkeypatch, confirm=[True])

    app._delete()

    assert app.right.error is not None
    assert [e.name for e in app.right.entries] == [".."]


def test_a_pane_somewhere_else_is_left_alone(app, tmp_path, monkeypatch):
    """The other pane is not reloaded for a change it cannot see.

    Which matters on a remote pane, where a reload is a round trip.
    """
    _files(app, tmp_path, doomed="x")
    _point_at(app.left, "doomed")
    write(str(tmp_path / "right" / "unseen.txt"), "new")   # behind its back
    _ScriptedDialogs(monkeypatch, confirm=[True])

    app._delete()

    assert "unseen.txt" not in [e.name for e in app.right.entries]


def test_a_cancelled_delete_counts_what_actually_went(app, tmp_path,
                                                      monkeypatch,
                                                      _quiet_progress):
    """Stopping after two of four was reported as four deleted."""
    _files(app, tmp_path, a="a", b="b", c="c", d="d")
    app.left.selected = {"a", "b", "c", "d"}
    _ScriptedDialogs(monkeypatch, confirm=[True])

    real_factory = dialogs.ProgressDialog

    def cancelling(stdscr, title):
        dlg = real_factory(stdscr, title)
        dlg.cancel_after = 1          # stops the run part way
        return dlg

    monkeypatch.setattr(dialogs, "ProgressDialog", cancelling)
    app._delete()

    left = {p.name for p in (tmp_path / "left").iterdir()}
    survivors = left & {"a", "b", "c", "d"}
    assert survivors                                   # the run did stop early
    assert app.message == f"Delete cancelled -- {4 - len(survivors)} of 4 removed"


def test_a_transfer_with_nothing_selected_does_nothing(app, tmp_path,
                                                       monkeypatch):
    app.left.move_to(0)                      # the ".." entry
    _ScriptedDialogs(monkeypatch)
    opening = app.message
    app._copy()
    assert app.message == opening             # unchanged


def test_a_transfer_can_be_cancelled_at_the_prompt(app, tmp_path, monkeypatch):
    _files(app, tmp_path, a="payload")
    _point_at(app.left, "a")
    _ScriptedDialogs(monkeypatch, prompt=[None])
    app._copy()
    assert not (tmp_path / "right" / "a").exists()


def test_copying_onto_itself_is_refused(app, tmp_path, monkeypatch):
    _files(app, tmp_path, a="payload")
    _point_at(app.left, "a")
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "left")])
    app.right.set_location(app.left.fs, str(tmp_path / "left"))
    app._copy()
    assert "source and target are the same" in scripted.last_message
    assert read(str(tmp_path / "left" / "a")) == "payload"


def test_copying_onto_itself_is_refused_between_the_panes_too(app, tmp_path,
                                                              monkeypatch):
    """The panes hold two LocalFileSystem objects for the one disk.

    The guard used to ask ``same_fs``, which compares identity, so it never
    fired here -- and the copy emptied the file it was asked to copy.
    """
    _files(app, tmp_path, a="payload")
    _point_at(app.left, "a")
    assert app.left.fs is not app.right.fs
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "left")])
    app._copy()
    assert "source and target are the same" in scripted.last_message
    assert read(str(tmp_path / "left" / "a")) == "payload"


def test_copying_a_directory_into_its_own_subtree_is_refused(app, tmp_path,
                                                             monkeypatch):
    write(str(tmp_path / "left" / "tree" / "notes.txt"), "N")
    (tmp_path / "left" / "tree" / "backups").mkdir()
    app.left.refresh()
    _point_at(app.left, "tree")
    scripted = _ScriptedDialogs(
        monkeypatch, prompt=[str(tmp_path / "left" / "tree" / "backups")])
    app._copy()
    assert "into itself" in scripted.last_message
    assert not (tmp_path / "left" / "tree" / "backups" / "tree").exists()


def test_a_failing_copy_is_reported(app, tmp_path, monkeypatch):
    _files(app, tmp_path, a="payload")
    _point_at(app.left, "a")

    def explode(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(app_mod, "copy_path", explode)
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._copy()
    assert "disk full" in scripted.last_message


def test_a_copy_cancelled_mid_flight_says_so(app, tmp_path, monkeypatch,
                                             _quiet_progress):
    _files(app, tmp_path, a="one", b="two")
    app.left.selected = {"a", "b"}

    def cancel_immediately(*args, **kwargs):
        raise app_mod.OperationCancelled()

    monkeypatch.setattr(app_mod, "copy_path", cancel_immediately)
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._copy()
    assert "Copy cancelled" in app.message


def test_a_copy_cancelled_between_items(app, tmp_path, monkeypatch,
                                        _quiet_progress):
    """Cancelling between two items stops before the second is started."""
    _files(app, tmp_path, a="one", b="two")
    app.left.selected = {"a", "b"}
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])

    copied = []
    # A copy that ignores the cancel callback, so the only place the run can
    # stop is the check at the top of the loop.  It skips nothing, hence the
    # empty list every copy answers with.
    def fake_copy(*a, **k):
        copied.append(a[1])
        return []

    monkeypatch.setattr(app_mod, "copy_path", fake_copy)

    real_factory = dialogs.ProgressDialog

    def cancelling(stdscr, title):
        dlg = real_factory(stdscr, title)
        dlg.cancel_after = 0
        return dlg

    monkeypatch.setattr(dialogs, "ProgressDialog", cancelling)
    app._copy()
    assert len(copied) == 1
    assert "Copy cancelled" in app.message


def test_a_transfer_survives_a_source_it_cannot_measure(app, tmp_path,
                                                        monkeypatch):
    _files(app, tmp_path, a="payload")
    _point_at(app.left, "a")

    def explode(*args, **kwargs):
        raise OSError("cannot walk")

    monkeypatch.setattr(app_mod, "count_tree", explode)
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._copy()
    assert read(str(tmp_path / "right" / "a")) == "payload"


def test_the_progress_window_reports_bytes(app, tmp_path, monkeypatch,
                                           _quiet_progress):
    _files(app, tmp_path, a="payload")
    _point_at(app.left, "a")
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._copy()
    assert _quiet_progress[0].updates
    assert "Copy 1/1: a" in _quiet_progress[0].overall
    assert _quiet_progress[0].closed is True


# -- copy and move into an archive ---------------------------------------------

def _into_archive(app, tmp_path, members=None):
    """Put the right pane inside a zip, the way Enter on it does."""
    path = write_zip(str(tmp_path / "right" / "bundle.zip"),
                     members or {"old.txt": "old"})
    app.right.refresh()
    app.active = app.right
    _point_at(app.right, "bundle.zip")
    app._activate_entry()
    app.active = app.left
    return path


def _zip_contents(path):
    with zipfile.ZipFile(path) as zf:
        return {name: zf.read(name) for name in zf.namelist()}


@pytest.fixture
def rewrites(monkeypatch):
    calls = []
    real = ArchiveFileSystem._rewrite

    def counting(self, built):
        calls.append(self.name)
        return real(self, built)

    monkeypatch.setattr(ArchiveFileSystem, "_rewrite", counting)
    return calls


def _rewrite_fails(monkeypatch):
    def broken(self, source, built):
        raise OSError("disk full")

    monkeypatch.setattr(ArchiveFileSystem, "_rewrite_zip", broken)


def test_copying_into_the_archive_in_the_other_pane(app, tmp_path, monkeypatch,
                                                    rewrites):
    path = _into_archive(app, tmp_path)
    _files(app, tmp_path, a="one", b="two")
    app.left.selected = {"a", "b"}
    _ScriptedDialogs(monkeypatch, prompt=["/"])
    app._copy()
    contents = _zip_contents(path)
    assert (contents["a"], contents["b"], contents["old.txt"]) == \
        (b"one", b"two", b"old")
    assert {"a", "b", "old.txt"} <= {e.name for e in app.right.entries}
    assert "Copy complete: 2 item(s)" in app.message
    # Two files, one rewrite of the archive.
    assert rewrites == ["bundle.zip"]


def test_a_relative_destination_lands_inside_the_archive(app, tmp_path,
                                                        monkeypatch):
    path = _into_archive(app, tmp_path)
    _files(app, tmp_path, a="one")
    _point_at(app.left, "a")
    _ScriptedDialogs(monkeypatch, prompt=["kept"])
    app._copy()
    assert _zip_contents(path)["kept/a"] == b"one"


def test_moving_into_an_archive_removes_the_sources_once_written(
        app, tmp_path, monkeypatch):
    path = _into_archive(app, tmp_path)
    _files(app, tmp_path, a="one")
    write(str(tmp_path / "left" / "tree" / "deep.txt"), "deep")
    app.left.refresh()
    app.left.selected = {"a", "tree"}
    _ScriptedDialogs(monkeypatch, prompt=["/"])
    app._move()
    contents = _zip_contents(path)
    assert (contents["a"], contents["tree/deep.txt"]) == (b"one", b"deep")
    assert not (tmp_path / "left" / "a").exists()
    assert not (tmp_path / "left" / "tree").exists()
    assert "Move complete: 2 item(s)" in app.message


def test_a_move_into_an_archive_that_cannot_be_written_keeps_the_sources(
        app, tmp_path, monkeypatch):
    """Deleting a source before its copy is in the archive would lose it."""
    path = _into_archive(app, tmp_path)
    _files(app, tmp_path, a="one")
    _point_at(app.left, "a")
    _rewrite_fails(monkeypatch)
    scripted = _ScriptedDialogs(monkeypatch, prompt=["/"])
    app._move()
    assert read(str(tmp_path / "left" / "a")) == "one"
    assert "cannot write bundle.zip: disk full" in scripted.last_message
    assert sorted(_zip_contents(path)) == ["old.txt"]
    assert "a" not in [e.name for e in app.right.entries]


def test_a_moved_source_that_will_not_go_is_reported(app, tmp_path,
                                                     monkeypatch):
    _files(app, tmp_path, a="one")
    _point_at(app.left, "a")

    def busy(path):
        raise OSError("device busy")

    monkeypatch.setattr(app.left.fs, "delete_tree", busy)
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._move()
    assert read(str(tmp_path / "right" / "a")) == "one"
    assert "a: device busy" in scripted.last_message


def test_sync_with_an_archive_rewrites_it_once(app, tmp_path, monkeypatch,
                                               rewrites):
    path = _into_archive(app, tmp_path, {"only_archive.txt": "from the zip"})
    _files(app, tmp_path, only_left="payload", also_left="more")
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app._sync()
    contents = _zip_contents(path)
    assert (contents["only_left"], contents["also_left"]) == \
        (b"payload", b"more")
    assert read(str(tmp_path / "left" / "only_archive.txt")) == "from the zip"
    assert rewrites == ["bundle.zip"]


def _archive_on_the_left(app, tmp_path, members):
    """Put the *left* (active) pane inside a zip, as Enter on it does."""
    path = write_zip(str(tmp_path / "left" / "bundle.zip"), members)
    app.left.refresh()
    _point_at(app.left, "bundle.zip")
    app._activate_entry()
    return path


def test_deleting_tagged_files_inside_an_archive(app, tmp_path, monkeypatch,
                                                 rewrites):
    path = _archive_on_the_left(app, tmp_path,
                                {"a": "1", "b": "2", "keep": "3", "d/x": "4"})
    app.left.selected = {"a", "b", "d"}
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app._delete()
    assert sorted(_zip_contents(path)) == ["keep"]
    assert [e.name for e in app.left.entries] == ["keep"]
    assert "Deleted 3 item(s)" in app.message
    assert rewrites == ["bundle.zip"]


def test_a_delete_from_an_archive_that_cannot_be_written(app, tmp_path,
                                                         monkeypatch):
    path = _archive_on_the_left(app, tmp_path, {"a": "1", "b": "2"})
    _point_at(app.left, "a")
    _rewrite_fails(monkeypatch)
    scripted = _ScriptedDialogs(monkeypatch, confirm=[True])
    app._delete()
    assert "cannot write bundle.zip: disk full" in scripted.last_message
    assert sorted(_zip_contents(path)) == ["a", "b"]
    assert sorted(e.name for e in app.left.entries) == ["a", "b"]


def test_renaming_inside_an_archive(app, tmp_path, monkeypatch):
    path = _archive_on_the_left(app, tmp_path, {"old.txt": "body"})
    _point_at(app.left, "old.txt")
    _ScriptedDialogs(monkeypatch, prompt=["new.txt"])
    app._rename()
    assert _zip_contents(path) == {"new.txt": b"body"}
    assert app.left.current().name == "new.txt"


def test_moving_out_of_an_archive_takes_the_files_out_of_it(
        app, tmp_path, monkeypatch, rewrites):
    path = _archive_on_the_left(app, tmp_path,
                                {"a": "1", "b": "2", "keep": "3"})
    app.left.selected = {"a", "b"}
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._move()
    assert read(str(tmp_path / "right" / "a")) == "1"
    assert read(str(tmp_path / "right" / "b")) == "2"
    assert sorted(_zip_contents(path)) == ["keep"]
    assert rewrites == ["bundle.zip"]
    assert "Move complete: 2 item(s)" in app.message


def test_a_move_out_of_an_archive_that_cannot_be_rewritten_keeps_both(
        app, tmp_path, monkeypatch):
    path = _archive_on_the_left(app, tmp_path, {"a": "1"})
    _point_at(app.left, "a")
    _rewrite_fails(monkeypatch)
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._move()
    assert read(str(tmp_path / "right" / "a")) == "1"
    assert sorted(_zip_contents(path)) == ["a"]
    assert "cannot write bundle.zip: disk full" in scripted.last_message


def test_moving_between_two_places_in_one_archive_is_a_rename(
        app, tmp_path, monkeypatch, rewrites):
    path = _archive_on_the_left(app, tmp_path, {"a": "1", "dest/": ""})
    app._mirror_to_other_pane()
    app.right.chdir("/dest")
    _point_at(app.left, "a")
    _ScriptedDialogs(monkeypatch, prompt=["/dest"])
    app._move()
    assert _zip_contents(path) == {"dest/": b"", "dest/a": b"1"}
    assert rewrites == ["bundle.zip"]


# -- extract -------------------------------------------------------------------

def test_an_archive_extracts_into_a_folder_of_its_own(app, tmp_path,
                                                      monkeypatch):
    write_zip(str(tmp_path / "left" / "loose.zip"),
              {"a.txt": "A", "b/c.txt": "C"})
    app.left.refresh()
    _point_at(app.left, "loose.zip")
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._extract()
    assert "into its own folder" in scripted.prompts[0]
    assert read(str(tmp_path / "right" / "loose" / "a.txt")) == "A"
    assert read(str(tmp_path / "right" / "loose" / "b" / "c.txt")) == "C"
    assert app.message == f"Extracted to {tmp_path / 'right' / 'loose'}"
    assert "loose" in [e.name for e in app.right.entries]


def test_an_archive_that_brings_its_own_folder_is_not_nested(app, tmp_path,
                                                             monkeypatch):
    write_tar(str(tmp_path / "left" / "project.tar.gz"),
              {"project/README": "R", "project/src/a.py": "x = 1"},
              mode="w:gz")
    app.left.refresh()
    _point_at(app.left, "project.tar.gz")
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._extract()
    assert read(str(tmp_path / "right" / "project" / "README")) == "R"
    assert not (tmp_path / "right" / "project" / "project").exists()
    assert app.message == f"Extracted to {tmp_path / 'right' / 'project'}"


def test_extracted_files_keep_the_dates_in_the_archive(app, tmp_path,
                                                       monkeypatch):
    write_tar(str(tmp_path / "left" / "dated.tar"), {"old.txt": "x"})
    app.left.refresh()
    _point_at(app.left, "dated.tar")
    _ScriptedDialogs(monkeypatch, prompt=["unpacked"])   # relative: right pane
    app._extract()
    unpacked = tmp_path / "right" / "unpacked" / "dated" / "old.txt"
    assert os.path.getmtime(unpacked) == 1700000000


def test_several_tagged_archives_each_get_a_folder(app, tmp_path, monkeypatch):
    write_zip(str(tmp_path / "left" / "a.zip"), {"x": "from a"})
    write_tar(str(tmp_path / "left" / "b.tar"), {"x": "from b"})
    app.left.refresh()
    # The tagged directory and plain file are not archives: passed over.
    app.left.selected = {"a.zip", "b.tar", "file.txt", "sub"}
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._extract()
    assert "Extract 2 archives" in scripted.prompts[0]
    assert read(str(tmp_path / "right" / "a" / "x")) == "from a"
    assert read(str(tmp_path / "right" / "b" / "x")) == "from b"
    assert app.message == \
        f"Extracted 2 of 2 archives into {tmp_path / 'right'}"
    assert app.left.selected == set()


def test_extracting_again_asks_before_replacing_an_edit(app, tmp_path,
                                                        monkeypatch):
    """MC-045: the second x used to put the archive's copy over your edit."""
    write_zip(str(tmp_path / "left" / "notes.zip"),
              {"a.txt": "A", "b.txt": "B"})
    app.left.refresh()
    _point_at(app.left, "notes.zip")
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._extract()                              # nothing there: no question
    out = tmp_path / "right" / "notes"
    write(str(out / "a.txt"), "edited")
    write(str(out / "b.txt"), "edited too")

    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")],
                                menu=["Skip all"])
    app._extract()
    assert [title for title, _ in scripted.menus] == ["Extract: already there"]
    assert read(str(out / "a.txt")) == "edited"
    assert read(str(out / "b.txt")) == "edited too"
    assert app.message == f"Extracted to {out} -- 2 existing kept"

    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")],
                     menu=["Cancel"])
    app._extract()
    assert app.message == "Extract cancelled"
    assert read(str(out / "a.txt")) == "edited"

    # "All" covers every archive of the one extract.
    write_tar(str(tmp_path / "left" / "notes.tar"), {"a.txt": "from tar"})
    app.left.refresh()
    app.left.selected = {"notes.zip", "notes.tar"}
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")],
                                menu=["Overwrite all"])
    app._extract()
    assert len(scripted.menus) == 1
    assert read(str(out / "a.txt")) in ("A", "from tar")
    assert read(str(out / "b.txt")) == "B"


def test_extract_with_no_archive_says_what_it_needs(app, monkeypatch):
    _point_at(app.left, "file.txt")
    scripted = _ScriptedDialogs(monkeypatch)
    app._extract()
    assert "Point the cursor at a zip or tar archive" in scripted.last_message


def test_extract_can_be_cancelled_at_the_prompt(app, tmp_path, monkeypatch):
    write_zip(str(tmp_path / "left" / "a.zip"), {"x": "y"})
    app.left.refresh()
    _point_at(app.left, "a.zip")
    _ScriptedDialogs(monkeypatch, prompt=[None])
    app._extract()
    assert not (tmp_path / "right" / "a").exists()


def test_an_archive_that_will_not_open_does_not_stop_the_rest(app, tmp_path,
                                                              monkeypatch):
    write(str(tmp_path / "left" / "broken.zip"), "not a zip")
    write_zip(str(tmp_path / "left" / "good.zip"), {"x": "y"})
    app.left.refresh()
    app.left.selected = {"broken.zip", "good.zip"}
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._extract()
    assert read(str(tmp_path / "right" / "good" / "x")) == "y"
    assert "broken.zip: cannot open broken.zip" in scripted.last_message
    assert app.message.endswith("Extracted 1 of 2 archives into "
                                f"{tmp_path / 'right'} -- 1 problem(s)")


def test_members_that_will_not_come_out_are_listed(app, tmp_path, monkeypatch):
    write_tar(str(tmp_path / "left" / "links.tar"), {"real.txt": "R"},
              symlinks={f"gone{i}": f"/nowhere/{i}" for i in range(10)})
    app.left.refresh()
    _point_at(app.left, "links.tar")
    scripted = _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._extract()
    assert read(str(tmp_path / "right" / "links" / "real.txt")) == "R"
    title, text, error = scripted.messages[-1]
    assert (title, error) == ("Extract problems", True)
    assert text.count("links.tar: gone") == 8
    assert text.endswith("... and 2 more")
    assert app.message.endswith("-- 10 problem(s)")


def test_an_extract_cancelled_part_way_says_so(app, tmp_path, monkeypatch,
                                               _quiet_progress):
    write_zip(str(tmp_path / "left" / "a.zip"), {"x": "y"})
    app.left.refresh()
    _point_at(app.left, "a.zip")
    real_factory = dialogs.ProgressDialog

    def cancelling(stdscr, title):
        dlg = real_factory(stdscr, title)
        dlg.cancel_after = 0          # cancels inside the first archive
        return dlg

    monkeypatch.setattr(dialogs, "ProgressDialog", cancelling)
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._extract()
    assert app.message == "Extract cancelled"


def test_an_extract_cancelled_between_archives(app, tmp_path, monkeypatch,
                                               _quiet_progress):
    write_zip(str(tmp_path / "left" / "a.zip"), {"x": "y"})
    write_zip(str(tmp_path / "left" / "b.zip"), {"x": "y"})
    app.left.refresh()
    app.left.selected = {"a.zip", "b.zip"}
    unpacked = []

    # An unpack that ignores the cancel callback, so the only place the run
    # can stop is the check at the top of the loop.
    def fake_unpack(source, root, dst_fs, into, *args, **kwargs):
        unpacked.append(into)
        return []

    monkeypatch.setattr(app_mod, "copy_contents", fake_unpack)
    real_factory = dialogs.ProgressDialog

    def cancelling(stdscr, title):
        dlg = real_factory(stdscr, title)
        dlg.cancel_after = 0
        return dlg

    monkeypatch.setattr(dialogs, "ProgressDialog", cancelling)
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "right")])
    app._extract()
    assert len(unpacked) == 1
    assert app.message == "Extract cancelled"


def test_extracting_into_an_archive_in_the_other_pane(app, tmp_path,
                                                      monkeypatch, rewrites):
    path = _into_archive(app, tmp_path)
    write_tar(str(tmp_path / "left" / "src.tar"), {"a": "A", "b/c": "C"})
    app.left.refresh()
    _point_at(app.left, "src.tar")
    _ScriptedDialogs(monkeypatch, prompt=["/"])
    app._extract()
    contents = _zip_contents(path)
    assert (contents["src/a"], contents["src/b/c"]) == (b"A", b"C")
    assert rewrites == ["bundle.zip"]
    assert app.message == "Extracted to /src"


def test_extracting_into_an_archive_that_cannot_be_written(app, tmp_path,
                                                           monkeypatch):
    _into_archive(app, tmp_path)
    write_tar(str(tmp_path / "left" / "src.tar"), {"a": "A"})
    app.left.refresh()
    _point_at(app.left, "src.tar")
    _rewrite_fails(monkeypatch)
    scripted = _ScriptedDialogs(monkeypatch, prompt=["/"])
    app._extract()
    assert "cannot write bundle.zip: disk full" in scripted.last_message
    assert app.message == "Nothing extracted -- 1 problem(s)"


def test_x_extracts_and_so_do_the_menus(app, tmp_path, monkeypatch):
    write_zip(str(tmp_path / "left" / "a.zip"), {"x": "y"})
    app.left.refresh()
    _point_at(app.left, "a.zip")
    for go in (lambda: app.handle_key(ord("x")),
               lambda: app._dispatch("extract"),
               app._context_menu):
        shutil.rmtree(tmp_path / "right" / "a", ignore_errors=True)
        _ScriptedDialogs(monkeypatch, menu=["Extract archive"],
                         prompt=[str(tmp_path / "right")])
        go()
        assert read(str(tmp_path / "right" / "a" / "x")) == "y"


# -- mkdir ---------------------------------------------------------------------

def test_mkdir(app, tmp_path, monkeypatch):
    _ScriptedDialogs(monkeypatch, prompt=["newdir"])
    app._mkdir()
    assert (tmp_path / "left" / "newdir").is_dir()
    assert "Created newdir" in app.message
    assert app.left.current_name() == "newdir"


def test_mkdir_creates_intermediate_directories(app, tmp_path, monkeypatch):
    _ScriptedDialogs(monkeypatch, prompt=["a/b/c"])
    app._mkdir()
    assert (tmp_path / "left" / "a" / "b" / "c").is_dir()


def test_mkdir_can_be_cancelled(app, tmp_path, monkeypatch):
    for answer in (None, ""):
        _ScriptedDialogs(monkeypatch, prompt=[answer])
        app._mkdir()
    assert list((tmp_path / "left").iterdir())


def test_a_failing_mkdir_is_reported(app, tmp_path, monkeypatch):
    scripted = _ScriptedDialogs(monkeypatch, prompt=["file.txt"])
    app._mkdir()          # a file of that name already exists
    assert "Mkdir error" == scripted.messages[-1][0]


# -- touch ---------------------------------------------------------------------

def test_touch_creates_an_empty_file(app, tmp_path, monkeypatch):
    _ScriptedDialogs(monkeypatch, prompt=["notes.txt"])
    app._touch()
    assert read(str(tmp_path / "left" / "notes.txt")) == ""
    assert "Created notes.txt" in app.message
    assert app.left.current_name() == "notes.txt"


def test_touch_restamps_an_existing_file_without_emptying_it(app, tmp_path,
                                                             monkeypatch):
    path = tmp_path / "left" / "file.txt"
    os.utime(path, (123456.0, 123456.0))
    _ScriptedDialogs(monkeypatch, prompt=["file.txt"])
    app._touch()
    assert read(str(path)) == "left"
    assert path.stat().st_mtime > 123456.0
    assert "Touched file.txt" in app.message


def test_touch_can_be_cancelled(app, tmp_path, monkeypatch):
    before = sorted(p.name for p in (tmp_path / "left").iterdir())
    for answer in (None, ""):
        _ScriptedDialogs(monkeypatch, prompt=[answer])
        app._touch()
    assert sorted(p.name for p in (tmp_path / "left").iterdir()) == before


def test_touch_does_not_invent_the_directories_on_the_way(app, tmp_path,
                                                          monkeypatch):
    scripted = _ScriptedDialogs(monkeypatch, prompt=["a/b/c.txt"])
    app._touch()
    assert not (tmp_path / "left" / "a").exists()
    assert scripted.messages[-1][0] == "New file error"
    assert scripted.messages[-1][2] is True


def test_touch_on_a_directory_restamps_it_the_way_the_shell_does(app, tmp_path,
                                                                 monkeypatch):
    (tmp_path / "left" / "adir").mkdir()
    os.utime(tmp_path / "left" / "adir", (123456.0, 123456.0))
    app.left.refresh()
    _ScriptedDialogs(monkeypatch, prompt=["adir"])
    app._touch()
    assert (tmp_path / "left" / "adir").is_dir()
    assert (tmp_path / "left" / "adir").stat().st_mtime > 123456.0
    assert "Touched adir" in app.message


# -- delete --------------------------------------------------------------------

def test_delete_a_file_after_confirmation(app, tmp_path, monkeypatch):
    _files(app, tmp_path, doomed="x")
    _point_at(app.left, "doomed")
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app._delete()
    assert not (tmp_path / "left" / "doomed").exists()
    assert "Deleted 1 item(s)" in app.message


def test_delete_can_be_declined(app, tmp_path, monkeypatch):
    _files(app, tmp_path, keep="x")
    _point_at(app.left, "keep")
    _ScriptedDialogs(monkeypatch, confirm=[False])
    app._delete()
    assert (tmp_path / "left" / "keep").exists()


def test_delete_with_nothing_selected_does_nothing(app, monkeypatch):
    app.left.move_to(0)
    _ScriptedDialogs(monkeypatch)
    app._delete()


def test_deleting_several_items_warns_about_directories(app, tmp_path,
                                                        monkeypatch):
    _files(app, tmp_path, a="x")
    app.left.selected = {"a", "sub"}
    scripted = _ScriptedDialogs(monkeypatch, confirm=[True])
    app._delete()
    assert "Delete 2 selected items?" in scripted.messages[0][1]
    assert "removed recursively" in scripted.messages[0][1]
    assert not (tmp_path / "left" / "sub").exists()


def test_a_failing_delete_is_reported(app, tmp_path, monkeypatch):
    _files(app, tmp_path, stubborn="x")
    _point_at(app.left, "stubborn")

    def explode(path):
        raise OSError("permission denied")

    monkeypatch.setattr(app.left.fs, "delete_tree", explode)
    scripted = _ScriptedDialogs(monkeypatch, confirm=[True])
    app._delete()
    assert "permission denied" in scripted.last_message


def test_a_delete_cancelled_from_the_progress_window(app, tmp_path, monkeypatch):
    _files(app, tmp_path, a="x", b="y")
    app.left.selected = {"a", "b"}
    _ScriptedDialogs(monkeypatch, confirm=[True])

    real_factory = dialogs.ProgressDialog

    def cancelling(stdscr, title):
        dlg = real_factory(stdscr, title)
        dlg.cancel_after = 0
        return dlg

    monkeypatch.setattr(dialogs, "ProgressDialog", cancelling)
    app._delete()
    # One of the two survived because the run was stopped.
    remaining = {p.name for p in (tmp_path / "left").iterdir()}
    assert remaining & {"a", "b"}


# -- where the cursor is left after a delete -----------------------------------

def _listing(app, tmp_path, *names):
    for name in names:
        write(str(tmp_path / "left" / name), "x")
    app.left.refresh()
    return [e.name for e in app.left.entries]


def test_the_cursor_lands_on_the_next_file_down(app, tmp_path, monkeypatch):
    _listing(app, tmp_path, "a.txt", "b.txt", "c.txt")
    _point_at(app.left, "b.txt")
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app._delete()
    assert app.left.current_name() == "c.txt"


def test_deleting_the_last_file_walks_the_cursor_back_up(app, tmp_path,
                                                         monkeypatch):
    """Nothing below to land on, so the cursor takes the entry above."""
    listing = _listing(app, tmp_path, "a.txt", "b.txt", "c.txt")
    last, second_last = listing[-1], listing[-2]
    _point_at(app.left, last)
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app._delete()
    assert app.left.current_name() == second_last


def test_tagged_files_are_stepped_over_together(app, tmp_path, monkeypatch):
    """The cursor clears the whole tagged block, not just the entry under it."""
    _listing(app, tmp_path, "a.txt", "b.txt", "c.txt", "d.txt")
    _point_at(app.left, "a.txt")
    app.left.selected = {"a.txt", "b.txt", "c.txt"}
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app._delete()
    assert app.left.current_name() == "d.txt"


def test_a_delete_that_fails_leaves_the_cursor_on_something_real(app, tmp_path,
                                                                 monkeypatch):
    """The kept name was never deleted, so it is still there to land on."""
    _listing(app, tmp_path, "a.txt", "b.txt", "c.txt")
    _point_at(app.left, "b.txt")

    def explode(path):
        raise OSError("permission denied")

    monkeypatch.setattr(app.left.fs, "delete_tree", explode)
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app._delete()
    assert app.left.current_name() == "c.txt"
    assert (tmp_path / "left" / "b.txt").exists()


def test_emptying_the_directory_leaves_the_cursor_somewhere_valid(app, tmp_path,
                                                                  monkeypatch):
    import shutil

    for stale in (tmp_path / "left").iterdir():
        if stale.is_file():
            stale.unlink()
        else:
            shutil.rmtree(stale)
    _listing(app, tmp_path, "only.txt")
    app.left.selected = {"only.txt"}
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app._delete()
    # All that is left is the ".." entry, and the cursor is on it.
    assert app.left.current_name() == ".."


# -- sync ----------------------------------------------------------------------

def test_sync_copies_the_missing_files(app, tmp_path, monkeypatch):
    _files(app, tmp_path, only_left="payload")
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app._sync()
    assert read(str(tmp_path / "right" / "only_left")) == "payload"
    assert "Synchronized" in app.message


def test_sync_reports_when_there_is_nothing_to_do(app, tmp_path, monkeypatch):
    for side in ("left", "right"):
        for stale in (tmp_path / side).iterdir():
            if stale.is_file():
                stale.unlink()
            else:
                import shutil

                shutil.rmtree(stale)
    app.left.refresh()
    app.right.refresh()
    scripted = _ScriptedDialogs(monkeypatch)
    app._sync()
    assert "already in sync" in scripted.last_message
    assert app.message == "Already in sync"


def test_a_sync_cancelled_part_way_says_so(app, tmp_path, monkeypatch):
    """"Synchronized: 1 file(s) copied" for a run that was stopped reads as a
    finished job with less to do than expected."""
    _files(app, tmp_path, a="a", b="b", c="c")
    _ScriptedDialogs(monkeypatch, confirm=[True])

    real_factory = dialogs.ProgressDialog

    def cancelling(stdscr, title):
        dlg = real_factory(stdscr, title)
        dlg.cancel_after = 1      # the scan reports first; stop during the copy
        return dlg

    monkeypatch.setattr(dialogs, "ProgressDialog", cancelling)
    app._sync()

    # Four, not three: both panes carry the fixture's own file.txt, holding
    # "left" and "right" -- the same age and different sizes, so the plan has
    # something to say about those too.
    assert app.message == "Sync cancelled -- 1 of 4 file(s) copied"
    assert read(str(tmp_path / "right" / "a")) == "a"      # the one that finished
    assert not (tmp_path / "right" / "c").exists()         # never started


def test_sync_can_be_declined_at_the_preview(app, tmp_path, monkeypatch):
    _files(app, tmp_path, only_left="payload")
    _ScriptedDialogs(monkeypatch, confirm=[False])
    app._sync()
    assert not (tmp_path / "right" / "only_left").exists()
    assert "Sync cancelled" in app.message


def test_the_sync_preview_lists_the_actions_and_truncates(app, tmp_path,
                                                          monkeypatch):
    for i in range(15):
        write(str(tmp_path / "left" / f"f{i:02d}.txt"), "x")
    app.left.refresh()
    scripted = _ScriptedDialogs(monkeypatch, confirm=[False])
    app._sync()
    preview = scripted.messages[0][1]
    assert "file(s)" in preview
    assert "and " in preview and "more" in preview
    assert "'->' copy left->right" in preview


def _crowd(app, tmp_path, files=0, dirs=0):
    """Fill the left pane with more than anyone should want to sync."""
    for i in range(files):
        write(str(tmp_path / "left" / f"f{i:04d}.txt"), "x")
    for i in range(dirs):
        (tmp_path / "left" / f"d{i:04d}").mkdir()
    app.left.refresh()


def test_a_crowded_directory_is_queried_before_the_scan(app, tmp_path,
                                                        monkeypatch,
                                                        _quiet_progress):
    _crowd(app, tmp_path, files=sync_mod.LARGE_FILE_COUNT)
    scripted = _ScriptedDialogs(monkeypatch, confirm=[False])
    app._sync()

    title, text, _err = scripted.messages[0]
    assert title == "Synchronize panes"
    # The conftest pane already holds a file of its own.
    assert f"{sync_mod.LARGE_FILE_COUNT + 1:,} files" in text
    assert "Scan these two directories anyway?" in text
    assert app.message == "Sync cancelled"
    # Declining costs nothing: the expensive half never ran.
    assert _quiet_progress == []


def test_a_pane_full_of_subdirectories_is_queried_too(app, tmp_path,
                                                      monkeypatch):
    _crowd(app, tmp_path, dirs=sync_mod.LARGE_DIR_COUNT)
    scripted = _ScriptedDialogs(monkeypatch, confirm=[False])
    app._sync()
    # The conftest pane already holds one subdirectory of its own.
    assert f"{sync_mod.LARGE_DIR_COUNT + 1:,} subdirectories" in scripted.all_text
    assert app.message == "Sync cancelled"


def test_the_warning_names_both_panes_and_flags_the_big_one(app, tmp_path,
                                                            monkeypatch):
    _crowd(app, tmp_path, files=sync_mod.LARGE_FILE_COUNT)
    scripted = _ScriptedDialogs(monkeypatch, confirm=[False])
    app._sync()

    text = scripted.messages[0][1]
    assert str(tmp_path / "left") in text and str(tmp_path / "right") in text
    # Only the offending side is marked, so the user can see which one it is.
    flagged = [line for line in text.splitlines() if "<-- large" in line]
    assert len(flagged) == 1
    assert "nothing is ever deleted" in text.lower()


def test_the_sync_goes_ahead_when_the_warning_is_accepted(app, tmp_path,
                                                          monkeypatch):
    _crowd(app, tmp_path, files=sync_mod.LARGE_FILE_COUNT)
    # Once for the warning, once for the plan preview.
    _ScriptedDialogs(monkeypatch, confirm=[True, True])
    app._sync()
    assert (tmp_path / "right" / "f0000.txt").exists()
    assert "Synchronized" in app.message


def test_an_ordinary_pair_of_directories_is_not_queried(app, tmp_path,
                                                        monkeypatch):
    """The warning stays out of the way of the syncs people actually do."""
    _files(app, tmp_path, only_left="payload")
    scripted = _ScriptedDialogs(monkeypatch, confirm=[True])
    app._sync()
    # The first thing the user saw was the plan, not a question about size.
    assert "to copy:" in scripted.messages[0][1]
    assert "anyway?" not in scripted.all_text


def test_the_scan_is_shown_and_can_be_cancelled(app, tmp_path, monkeypatch,
                                                _quiet_progress):
    """The slow half reports in, and Esc during it stops the whole sync."""
    _files(app, tmp_path, only_left="payload")
    _ScriptedDialogs(monkeypatch, confirm=[True])
    app._sync()

    scan = _quiet_progress[0]
    assert scan.title == "Scanning for differences"
    assert scan.closed
    # It counted out loud while walking, with no denominator to divide by.
    assert scan.updates and all(total == 0 for _cur, total, _label in scan.updates)
    assert any("files" in label for _c, _t, label in scan.updates)


def test_a_scan_cancelled_by_the_user_copies_nothing(app, tmp_path, monkeypatch):
    def give_up(*args, **kwargs):
        raise OperationCancelled()

    _files(app, tmp_path, only_left="payload")
    monkeypatch.setattr(app_mod, "build_sync_plan", give_up)
    scripted = _ScriptedDialogs(monkeypatch, confirm=[True])
    app._sync()
    # Cancelling is not an error: no dialog, just the status line.
    assert app.message == "Sync cancelled"
    assert scripted.messages == []
    assert not (tmp_path / "right" / "only_left").exists()


def test_a_sync_that_cannot_scan_is_reported(app, monkeypatch):
    def explode(*args, **kwargs):
        raise OSError("cannot list")

    monkeypatch.setattr(app_mod, "build_sync_plan", explode)
    scripted = _ScriptedDialogs(monkeypatch)
    app._sync()
    assert "cannot list" in scripted.last_message


def test_a_sync_that_fails_mid_run_is_reported(app, tmp_path, monkeypatch):
    _files(app, tmp_path, only_left="payload")

    def explode(*args, **kwargs):
        raise OSError("connection lost")

    monkeypatch.setattr(app_mod, "execute_sync_plan", explode)
    scripted = _ScriptedDialogs(monkeypatch, confirm=[True])
    app._sync()
    assert "connection lost" in scripted.last_message


# -- view and edit -------------------------------------------------------------

def test_view_opens_the_file_under_the_cursor(app, tmp_path, monkeypatch):
    _files(app, tmp_path, readme="hello")
    _point_at(app.left, "readme")
    opened = []

    class _Viewer:
        def __init__(self, fs, path):
            opened.append(path)

        def run(self, stdscr):
            return None

    monkeypatch.setattr(app_mod, "viewer_for", _Viewer)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    app._view()
    assert opened == [str(tmp_path / "left" / "readme")]


def test_view_on_a_directory_enters_it(app, tmp_path, monkeypatch):
    _point_at(app.left, "sub")
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    app._view()
    assert app.left.path == str(tmp_path / "left" / "sub")


def test_view_with_nothing_selected_does_nothing(app, monkeypatch):
    app.left.move_to(0)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    app._view()


def test_a_viewer_that_fails_is_reported(app, tmp_path, monkeypatch):
    _files(app, tmp_path, readme="hello")
    _point_at(app.left, "readme")

    class _Broken:
        def __init__(self, fs, path):
            raise OSError("cannot read")

    monkeypatch.setattr(app_mod, "viewer_for", _Broken)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    scripted = _ScriptedDialogs(monkeypatch)
    app._view()
    assert "cannot read" in scripted.last_message


# -- view with an outside pager ------------------------------------------------

def _paging(monkeypatch, app, command="less"):
    """Point [ui] viewer at ``command`` and capture what would be run."""
    from meridian_commander import config as config_mod

    monkeypatch.setattr(config_mod, "external_viewer", lambda: command)
    ran = []
    monkeypatch.setattr(app, "_suspend_and_run",
                        lambda cmd, cwd, banner, **kw: ran.append(cmd) or 0)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    return ran


def test_a_text_file_goes_to_the_configured_pager(app, tmp_path, monkeypatch):
    _files(app, tmp_path, **{"notes.txt": "hello"})
    _point_at(app.left, "notes.txt")
    opened = []
    monkeypatch.setattr(app_mod, "viewer_for",
                        lambda fs, path: opened.append(path))
    ran = _paging(monkeypatch, app)
    app._view()
    assert ran == [["less", str(tmp_path / "left" / "notes.txt")]]
    assert opened == []                     # the built-in viewer stayed out
    assert "Viewed notes.txt" in app.message


def test_a_file_with_a_browser_of_its_own_keeps_it(app, tmp_path, monkeypatch):
    """less on a .xlsx is a screen of zip bytes; the grid wins."""
    _files(app, tmp_path, **{"book.xlsx": "not really a workbook"})
    _point_at(app.left, "book.xlsx")
    opened = []

    class _Viewer:
        def __init__(self, fs, path):
            opened.append(path)

        def run(self, stdscr):
            return None

    monkeypatch.setattr(app_mod, "viewer_for", _Viewer)
    ran = _paging(monkeypatch, app)
    app._view()
    assert opened == [str(tmp_path / "left" / "book.xlsx")]
    assert ran == []


def test_a_code_file_opens_coloured_in_the_built_in_viewer(app, tmp_path,
                                                          monkeypatch):
    _files(app, tmp_path, **{"tool.py": "def main():\n    pass\n"})
    _point_at(app.left, "tool.py")
    shown = []
    monkeypatch.setattr(Viewer, "run", lambda self, stdscr: shown.append(self))
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    app._view()
    (view,) = shown
    assert type(view) is Viewer
    assert view.language == "Python" and view.styles[0] == "KKK FFFF   "


def test_a_code_file_still_goes_to_the_configured_pager(app, tmp_path,
                                                        monkeypatch):
    """Colour is the built-in viewer's; a chosen pager still gets code."""
    _files(app, tmp_path, **{"tool.py": "pass\n"})
    _point_at(app.left, "tool.py")
    opened = []
    monkeypatch.setattr(app_mod, "viewer_for",
                        lambda fs, path: opened.append(path))
    ran = _paging(monkeypatch, app)
    app._view()
    assert ran == [["less", str(tmp_path / "left" / "tool.py")]]
    assert opened == []


def test_an_unusable_viewer_setting_falls_back_and_says_so(app, tmp_path,
                                                           monkeypatch):
    _files(app, tmp_path, **{"notes.txt": "hello"})
    _point_at(app.left, "notes.txt")
    opened = []

    class _Viewer:
        def __init__(self, fs, path):
            opened.append(path)

        def run(self, stdscr):
            return None

    monkeypatch.setattr(app_mod, "viewer_for", _Viewer)
    ran = _paging(monkeypatch, app, command="less 'unclosed")
    scripted = _ScriptedDialogs(monkeypatch)
    app._view()
    assert "[ui] viewer" in scripted.messages[-1][1]
    assert ran == []
    assert opened == [str(tmp_path / "left" / "notes.txt")]


def test_edit_opens_the_file_under_the_cursor(app, tmp_path, monkeypatch):
    _files(app, tmp_path, notes="hello")
    _point_at(app.left, "notes")
    opened = []

    class _Editor:
        def __init__(self, fs, path):
            opened.append(path)

        def run(self, stdscr):
            return None

    monkeypatch.setattr(app_mod, "Editor", _Editor)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    app._edit()
    assert opened == [str(tmp_path / "left" / "notes")]


def test_edit_refuses_a_directory(app, monkeypatch):
    _point_at(app.left, "sub")
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    app._edit()
    assert "Cannot edit a directory" in app.message


def test_edit_offers_to_create_a_new_file(app, tmp_path, monkeypatch):
    app.left.entries = []                    # nothing to edit: offer a new file
    opened = []

    class _Editor:
        def __init__(self, fs, path):
            opened.append(path)

        def run(self, stdscr):
            return None

    monkeypatch.setattr(app_mod, "Editor", _Editor)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    _ScriptedDialogs(monkeypatch, prompt=["brand-new.txt"])
    app._edit()
    assert opened == [str(tmp_path / "left" / "brand-new.txt")]


def test_declining_to_name_a_new_file(app, monkeypatch):
    app.left.entries = []
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    _ScriptedDialogs(monkeypatch, prompt=[None])
    app._edit()


def test_an_editor_that_fails_is_reported(app, tmp_path, monkeypatch):
    _files(app, tmp_path, notes="hello")
    _point_at(app.left, "notes")

    class _Broken:
        def __init__(self, fs, path):
            raise OSError("read-only")

    monkeypatch.setattr(app_mod, "Editor", _Broken)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    scripted = _ScriptedDialogs(monkeypatch)
    app._edit()
    assert "read-only" in scripted.last_message


# -- editing with an outside editor --------------------------------------------

def _external(monkeypatch, command):
    """Point [ui] editor at ``command`` without touching a real config file."""
    from meridian_commander import config as config_mod
    monkeypatch.setattr(config_mod, "external_editor", lambda: command)


def _no_built_in_editor(monkeypatch):
    """Fail loudly if the built-in editor is opened after all."""
    class _Unexpected:
        def __init__(self, fs, path):
            raise AssertionError("the built-in editor should not have opened")

    monkeypatch.setattr(app_mod, "Editor", _Unexpected)


def test_edit_hands_the_file_to_the_configured_editor(app, tmp_path,
                                                      monkeypatch):
    _files(app, tmp_path, notes="hello")
    _point_at(app.left, "notes")
    _external(monkeypatch, "vim")
    _no_built_in_editor(monkeypatch)
    calls = []
    monkeypatch.setattr(app, "_suspend_and_run",
                        lambda cmd, cwd, banner, **kw: calls.append((cmd, cwd)) or 0)

    app._edit()
    assert calls == [(["vim", str(tmp_path / "left" / "notes")],
                      str(tmp_path / "left"))]
    assert app.message == "Edited notes"


def test_the_pane_is_refreshed_after_an_outside_editor_ran(app, tmp_path,
                                                           monkeypatch):
    """It may have created the file, or changed its size."""
    app.left.entries = []
    _external(monkeypatch, "vim")
    _no_built_in_editor(monkeypatch)
    _ScriptedDialogs(monkeypatch, prompt=["brand-new.txt"])

    def run(cmd, cwd, banner, **kw):
        write(cmd[-1], "made by the editor")
        return 0

    monkeypatch.setattr(app, "_suspend_and_run", run)
    app._edit()
    assert "brand-new.txt" in [entry.name for entry in app.left.entries]


def test_a_setting_that_cannot_work_is_reported_and_the_built_in_used(
        app, tmp_path, monkeypatch):
    _files(app, tmp_path, notes="hello")
    _point_at(app.left, "notes")
    monkeypatch.delenv("EDITOR", raising=False)
    _external(monkeypatch, "$EDITOR")
    opened = []

    class _Editor:
        def __init__(self, fs, path):
            opened.append(path)

        def run(self, stdscr):
            return None

    monkeypatch.setattr(app_mod, "Editor", _Editor)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    scripted = _ScriptedDialogs(monkeypatch)

    app._edit()
    assert "does not set $EDITOR" in scripted.messages[0][1]
    assert opened == [str(tmp_path / "left" / "notes")]


def test_an_outside_editor_really_changes_the_file(app, tmp_path, monkeypatch):
    """End to end: the real suspend/resume path, and a real program.

    Everything above stubs the subprocess out, which would not notice the
    file never reaching the command's argv.  Here a shell writes it.
    """
    _files(app, tmp_path, notes="before")
    _point_at(app.left, "notes")
    _external(monkeypatch, """sh -c 'printf after > "$1"' --""")
    _no_built_in_editor(monkeypatch)
    for name in ("def_prog_mode", "endwin", "reset_prog_mode"):
        monkeypatch.setattr(curses, name, lambda: None)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    monkeypatch.setattr(os, "write", lambda fd, data: len(data))
    monkeypatch.setattr(app.stdscr, "clearok", lambda flag: None,
                        raising=False)
    monkeypatch.setattr(app.stdscr, "refresh", lambda: None, raising=False)

    app._edit()
    assert read(str(tmp_path / "left" / "notes")) == "after"
    assert app.message == "Edited notes"


def test_a_plugin_file_is_edited_with_the_configured_editor_too(app, tmp_path,
                                                                monkeypatch):
    """The configuration menu's editing goes through the same choice."""
    _external(monkeypatch, "vim")
    _no_built_in_editor(monkeypatch)
    calls = []
    monkeypatch.setattr(app, "_suspend_and_run",
                        lambda cmd, cwd, banner, **kw: calls.append(cmd) or 0)

    path = str(tmp_path / "plug.py")
    write(path, "x = 1")
    app._edit_local_file(LocalFileSystem(), path)
    assert calls == [["vim", path]]


# -- misc ----------------------------------------------------------------------

def test_help_is_shown(app, monkeypatch):
    scripted = _ScriptedDialogs(monkeypatch)
    app._help()
    assert scripted.messages[0][0] == "Help"
    assert "two-pane terminal file manager" in scripted.last_message
    assert "~" in scripted.last_message and "presets" in scripted.last_message


def test_the_sort_menu_sets_the_order(app, monkeypatch):
    _ScriptedDialogs(monkeypatch, menu=["Size"])
    app._sort_menu()
    assert app.active.sort_key == "size"
    assert "Sorted by size" in app.message


def test_the_sort_menu_can_be_cancelled(app, monkeypatch):
    before = app.active.sort_key
    _ScriptedDialogs(monkeypatch, menu=[None])
    app._sort_menu()
    assert app.active.sort_key == before


def test_go_to_path(app, tmp_path, monkeypatch):
    _ScriptedDialogs(monkeypatch, prompt=[str(tmp_path / "left" / "sub")])
    app._go_to_path()
    assert app.left.path == str(tmp_path / "left" / "sub")


def test_go_to_a_relative_path_is_measured_from_the_pane(app, tmp_path,
                                                          monkeypatch):
    """Typing a subdirectory's name is the obvious way to ask for it.

    It was measured from the process's own working directory instead --
    wherever the shell that started the application happened to be -- so it
    missed the "sub" sitting in the pane and left the pane where it was.
    """
    _ScriptedDialogs(monkeypatch, prompt=["sub"])
    app._go_to_path()
    assert app.left.path == str(tmp_path / "left" / "sub")


def test_go_to_path_can_be_cancelled(app, tmp_path, monkeypatch):
    before = app.left.path
    for answer in (None, ""):
        _ScriptedDialogs(monkeypatch, prompt=[answer])
        app._go_to_path()
    assert app.left.path == before


def test_go_to_a_path_that_will_not_open(app, tmp_path, monkeypatch):
    scripted = _ScriptedDialogs(monkeypatch,
                                prompt=[str(tmp_path / "nowhere")])
    app._go_to_path()
    assert "Cannot open" in scripted.last_message


def test_swapping_the_panes(app, tmp_path):
    left_path, right_path = app.left.path, app.right.path
    app._swap_panes()
    assert app.left.path == right_path
    assert app.right.path == left_path


def test_activating_a_directory_enters_it(app, tmp_path, monkeypatch):
    _point_at(app.left, "sub")
    app._activate_entry()
    assert app.left.path == str(tmp_path / "left" / "sub")


def test_activating_a_file_views_it(app, tmp_path, monkeypatch):
    _files(app, tmp_path, readme="hello")
    _point_at(app.left, "readme")
    opened = []

    class _Viewer:
        def __init__(self, fs, path):
            opened.append(path)

        def run(self, stdscr):
            return None

    monkeypatch.setattr(app_mod, "viewer_for", _Viewer)
    monkeypatch.setattr(curses, "curs_set", lambda n: None)
    app._activate_entry()
    assert opened


def test_closing_the_backends(app, monkeypatch):
    closed = []

    class _Backend(LocalFileSystem):
        def close(self):
            closed.append(True)

    class _Stubborn(LocalFileSystem):
        def close(self):
            raise OSError("already gone")

    class _Plugin:
        def on_exit(self):
            closed.append("plugin")

    class _BrokenPlugin:
        def on_exit(self):
            raise RuntimeError("exit failed")

    app._backends = [_Backend(), _Stubborn()]
    app.left.plugin = _Plugin()
    app.right.plugin = _BrokenPlugin()
    app._close_backends()
    assert "plugin" in closed
    assert app.left.plugin is None and app.right.plugin is None


# -- background commands (MC-027): running, showing, stopping, quitting ---------

import time  # noqa: E402

from meridian_commander import background  # noqa: E402
from meridian_commander import commands as saved_commands  # noqa: E402
from meridian_commander.app import App  # noqa: E402
from meridian_commander.archive import open_archive  # noqa: E402
from meridian_commander.commandpane import CommandPane  # noqa: E402
from meridian_commander.commands import SavedCommand  # noqa: E402
from meridian_commander.jobs import RUNNING, Job, JobQueue  # noqa: E402
from meridian_commander.jobspane import JobsPane  # noqa: E402
from meridian_commander.operations import OVERWRITE  # noqa: E402
from meridian_commander.peek import PeekPane  # noqa: E402
from meridian_commander.plugin_api import PluginContext  # noqa: E402
from meridian_commander.plugins.terminal import (  # noqa: E402
    MENU_KEY,
    TerminalPlugin,
)
from meridian_commander.viewpane import ViewPane  # noqa: E402

from command_stubs import process_gone, wait_until  # noqa: E402
from support import (  # noqa: E402
    _FakeRemoteBackend,
    terminal_text,
    with_curses_screen,
)
from test_app_draw import _LoopScreen  # noqa: E402


@pytest.fixture
def running(app, stubs, tmp_path):
    """``start(line)``: a command running from the left pane, as & starts
    one.  Every command is stopped at the end."""
    def start(line, name="cmd"):
        return app._start_command(name, line, app.left.path)

    yield start
    app.commands.stop_all(0.5)


def _shown(command) -> str:
    with command.lock:
        return terminal_text(command.screen)


def _show(app, command, panel=None):
    app.active = panel or app.left
    app._show_command(command)
    return app.active.plugin


def _untouched(command) -> bool:
    """Running, and never sent a signal (fake-signals says when it is)."""
    time.sleep(0.2)
    return command.running() and "SIGNALLED" not in _shown(command)


# -- where a command may run ---------------------------------------------------------

class _FtpLike(_FakeRemoteBackend):
    scheme = "ftp"

    def label(self) -> str:
        return "ftp://files"


@pytest.mark.parametrize("backend, label", [
    (_FakeRemoteBackend, "sftp://deploy@web1"), (_FtpLike, "ftp://files"),
])
@pytest.mark.parametrize("entry", ["Type a command...", "here"])
def test_a_remote_pane_is_refused(app, stubs, tmp_path, monkeypatch, backend,
                                  label, entry):
    saved_commands.save([SavedCommand("here", "fake-server")])
    app.left.set_location(backend(), str(tmp_path / "left"))
    scripted = _ScriptedDialogs(monkeypatch, menu=[entry])
    app.handle_key(ord("&"))
    assert scripted.messages[-1] == (
        "Background commands",
        f"This pane is {label}.\n"
        "A background command runs on this computer, so it\n"
        "starts from a local pane, or from a saved command\n"
        "that names a directory of its own.", True)
    assert scripted.prompts == [] and app.commands.commands == []
    assert scripted.menu_texts[0] == (
        "This pane is not on this computer: only a saved\n"
        "command with a directory of its own runs from it.")


def test_an_archive_pane_is_refused(app, stubs, tmp_path, monkeypatch):
    path = str(tmp_path / "left" / "bundle.zip")
    write_zip(path, {"a.txt": "a"})
    archive = open_archive(app.left.fs, path)
    app.left.set_location(archive, "/")
    scripted = _ScriptedDialogs(monkeypatch, menu=["Type a command..."])
    app.handle_key(ord("&"))
    assert scripted.last_message.startswith(f"This pane is {archive.label()}.")
    assert app.commands.commands == []
    archive.close()


def test_a_list_of_finds_hits_runs_it_in_the_directory_searched(
        app, stubs, tmp_path, monkeypatch):
    """A results list (MC-026) is a view of the directory searched, and the
    pane's directory is still that one: a command runs there, whichever hit
    the cursor is on."""
    from meridian_commander.findfiles import collect_matches

    root = str(tmp_path / "left")
    write(str(tmp_path / "left" / "sub" / "deep" / "hit.tsv"), "x")
    app.left.show_results("hit", *collect_matches(app.left.fs, root,
                                                  "hit.tsv"))
    app.left.move_to(next(i for i, e in enumerate(app.left.entries)
                          if e.name == "sub/deep/hit.tsv"))
    scripted = _ScriptedDialogs(monkeypatch, menu=["Type a command..."],
                                prompt=["pwd", None])
    app.handle_key(ord("&"))
    assert scripted.prompts[0] == f"Command to run in {root}:"
    [command] = app.commands.commands
    assert command.directory == root
    assert wait_until(lambda: root in _shown(command))
    app.commands.stop_all(0.5)


def test_a_saved_command_with_a_directory_of_its_own_runs_from_anywhere(
        app, stubs, tmp_path, monkeypatch):
    saved_commands.save([SavedCommand("site", "fake-server",
                                      str(tmp_path / "right"))])
    app.left.set_location(_FakeRemoteBackend(), str(tmp_path / "left"))
    _ScriptedDialogs(monkeypatch, menu=["site"])
    app.handle_key(ord("&"))
    [command] = app.commands.commands
    assert command.directory == str(tmp_path / "right")
    app.commands.stop_all(0.5)


def test_a_command_that_cannot_start_says_why(app, stubs, monkeypatch):
    def no_pty(directory, argv):
        raise OSError("out of pseudo-terminals")

    monkeypatch.setattr(background, "spawn", no_pty)
    scripted = _ScriptedDialogs(monkeypatch)
    assert app._start_command("web", "fake-server", app.left.path) is None
    assert scripted.messages[-1] == (
        "Background commands",
        "Could not start fake-server:\nout of pseudo-terminals", True)
    assert app.commands.commands == []


# -- the jobs list -----------------------------------------------------------------------

def _job(tmp_path):
    return Job(1, False, LocalFileSystem(), str(tmp_path / "left"),
               ["file.txt"], LocalFileSystem(), str(tmp_path / "right"),
               OVERWRITE)


def test_the_jobs_list_shows_commands_and_their_state(app, running, tmp_path,
                                                      monkeypatch):
    web = running("fake-server", name="web")
    once = running("exit 2", name="once")
    assert wait_until(once.poll)
    monkeypatch.setattr(web, "age", lambda: "3m07s")
    assert JobsPane.lines_for_command(web) == (
        "&1. running   web: fake-server",
        f"    in {app.left.path}  up 3m07s")
    # Exact times: (started + 2) - started is not always 2.0 in floating
    # point, and the display truncates to whole seconds.
    once.started, once.finished = 100.0, 102.0
    assert JobsPane.lines_for_command(once) == (
        "&2. exited (status 2) once: exit 2",
        f"    in {app.left.path}  ran 2s")
    web.viewer = object()
    assert JobsPane.lines_for_command(web)[1].endswith("  (shown)")
    web.viewer = None

    def draw(stdscr):
        real = App(stdscr, str(tmp_path / "left"), str(tmp_path / "right"))
        real.jobs = JobQueue(spawn=lambda work: None)
        real.jobs.submit(_job(tmp_path))
        real.jobs.jobs[0].state = RUNNING
        real.commands = app.commands
        real._jobs_pane()
        real.left.plugin.row = 1                     # on the command
        real.draw()
        return [stdscr.instr(row, 0).decode(errors="replace")
                for row in range(24)]

    rows = "\n".join(with_curses_screen(24, 100, draw))
    assert " 1. running   Copy file.txt" in rows
    assert "&1. running   web: fake-server" in rows
    assert "&2. exited (status 2) once: exit 2" in rows
    assert "Enter: show  k: stop  d: remove  J: close" in rows
    assert "Jobs: 1 running" in rows and "Commands: 1 running" in rows


def test_an_empty_jobs_list_mentions_commands(app, tmp_path):
    def draw(stdscr):
        real = App(stdscr, str(tmp_path / "left"), str(tmp_path / "right"))
        real._jobs_pane()
        real.draw()
        return "\n".join(stdscr.instr(row, 0).decode(errors="replace")
                         for row in range(24))

    text = with_curses_screen(24, 160, draw)
    assert ("No jobs. F5 or F6 with Background on starts one; & runs a "
            "command.") in text


def test_the_jobs_list_keys_on_a_command(app, running, tmp_path, monkeypatch):
    app.jobs = JobQueue(spawn=lambda work: None)
    app.jobs.submit(_job(tmp_path))
    web = running("fake-signals", name="web")
    assert wait_until(lambda: "ready" in _shown(web))
    app._jobs_pane()
    pane = app.left.plugin
    pane.handle_key(ord("j"))
    assert pane.selected() is web
    scripted = _ScriptedDialogs(monkeypatch, confirm=[False, False, True])
    for key in (ord("p"), ord("k"), curses.KEY_DC):  # nothing, then no twice
        assert pane.handle_key(key) is True
    assert scripted.messages[0] == ("Stop command",
                                    "Stop &1 'web'?\nfake-signals", False)
    assert web.running() and pane.selected() is web   # k did not move up
    pane.handle_key(ord("d"))
    assert app.message == "Command &1 is still running -- k stops it"
    pane.handle_key(ord("c"))                          # yes
    assert web.ended and app.message == "Command &1 'web' stopped"
    pane.handle_key(ord("k"))                          # ended: nothing asked
    assert app.message == "Command &1 has already ended"
    assert len(scripted.messages) == 3
    pane.handle_key(10)                                # shows it in the pane
    view = app.left.plugin
    assert isinstance(view, CommandPane) and view.command is web
    assert view.done and "SIGNALLED" in _shown(web)
    assert app.message.startswith("Command &1 -- Ctrl-] then q hides it")
    app.handle_key(MENU_KEY)                           # Ctrl-] q, then J
    app.handle_key(ord("q"))
    app._jobs_pane()
    pane = app.left.plugin
    assert isinstance(pane, JobsPane) and web.viewer is None
    pane.row = 1
    pane.handle_key(ord("d"))                          # ended: removed
    assert app.commands.commands == []
    assert app.message == "Command &1 'web' removed"
    pane.handle_key(ord("k"))                          # on the job: moves up
    assert pane.row == 0


def test_removing_a_command_gives_back_the_pane_showing_it(app, running):
    command = running("true")
    assert wait_until(command.poll)
    _show(app, command, app.right)
    app._remove_command(command)
    assert app.right.plugin is None and app.commands.commands == []


# -- the status line and the poll loop ------------------------------------------------

def test_the_end_of_a_command_is_on_the_status_line(app, running):
    command = running("exit 3", name="once")
    assert wait_until(command.poll)
    app._tick_plugins()
    assert app.message == ("Command &1 'once' exited (status 3) -- J shows "
                           "its screen")
    app._set_message("later")
    app._tick_plugins()
    assert app.message == "later"                    # said once


def test_the_loop_polls_while_commands_run_and_blocks_when_none_do(app,
                                                                   running):
    assert app._tick_plugins() is None
    command = running("fake-server")
    assert app._tick_plugins() == app.COMMANDS_POLL_MS
    command.stop()
    assert app._tick_plugins() is None


def test_the_status_line_counts_the_commands(app, running, tmp_path):
    running("fake-server")
    running("fake-server 8001")

    def draw(stdscr):
        real = App(stdscr, str(tmp_path / "left"), str(tmp_path / "right"))
        real.commands = app.commands
        real.draw()
        return stdscr.instr(22, 0).decode(errors="replace")

    assert "Commands: 2 running" in with_curses_screen(24, 100, draw)


# -- showing one in a pane ---------------------------------------------------------------

def test_showing_a_command_in_the_pane(app, running):
    command = running("fake-repl")
    view = _show(app, command)
    assert isinstance(view, CommandPane) and command.viewer is view
    assert app.left.plugin is view and app.active is app.left
    assert app.message == ("Command &1 -- Ctrl-] then q hides it (it keeps "
                           "running), k stops it")
    app.handle_key(ord("x"))                         # keys go to it
    assert wait_until(lambda: "x" in _shown(command))


def test_one_pane_at_a_time_it_moves_to_the_other(app, running):
    command = running("fake-signals")
    left = _show(app, command, app.left)
    right = _show(app, command, app.right)
    assert app.left.plugin is None and app.right.plugin is right
    assert command.viewer is right and left is not right
    assert _untouched(command)


def test_a_pane_that_will_not_close_keeps_it_out(app, running, monkeypatch):
    command = running("fake-server")
    app.left.plugin = PeekPane(PluginContext(app, app.left, app.right))
    monkeypatch.setattr(app.left.plugin, "may_close", lambda: False)
    app._show_command(command)
    assert isinstance(app.left.plugin, PeekPane) and command.viewer is None
    app._close_plugin(app.left)


def test_ctrl_bracket_q_hides_it_and_it_runs_on(app, running):
    command = running("fake-signals")
    assert wait_until(lambda: "ready" in _shown(command))
    _show(app, command)
    app.handle_key(MENU_KEY)
    app.handle_key(ord("q"))
    assert app.left.plugin is None and command.viewer is None
    assert app.message == "Command &1 'cmd' still running -- J shows it"
    assert _untouched(command)


def test_ctrl_bracket_k_stops_it_after_asking(app, running, monkeypatch):
    command = running("fake-server")
    view = _show(app, command)
    scripted = _ScriptedDialogs(monkeypatch, confirm=[False, True])
    app.handle_key(MENU_KEY)
    app.handle_key(ord("k"))
    assert command.running()
    app.handle_key(MENU_KEY)
    app.handle_key(ord("k"))
    assert command.ended and command.state_text() == "stopped"
    assert len(scripted.messages) == 2
    app._tick_plugins()
    assert view.done and view.status.startswith("[stopped -- ")
    app.handle_key(ord("x"))                         # any key: the listing
    assert app.left.plugin is None
    assert app.message.startswith("Command &1 'cmd' ")


@pytest.mark.parametrize("opener", ["terminal", "peek", "plugin"])
def test_opening_something_else_over_it_leaves_it_running(app, running,
                                                          monkeypatch, opener):
    command = running("fake-signals")
    assert wait_until(lambda: "ready" in _shown(command))
    _show(app, command)
    if opener == "terminal":
        monkeypatch.setenv("SHELL", "/bin/sh")
        app._open_terminal_pane()
        assert isinstance(app.left.plugin, TerminalPlugin)
        assert not isinstance(app.left.plugin, CommandPane)
    elif opener == "peek":
        app._peek()
        assert isinstance(app.left.plugin, PeekPane)
    else:
        _ScriptedDialogs(monkeypatch, menu=[0])
        app._plugin_mode()
        assert not isinstance(app.left.plugin, CommandPane)
    assert command.viewer is None
    assert _untouched(command)
    app._close_plugin(app.left)


def test_swapping_and_single_pane_leave_it_running(app, running):
    command = running("fake-signals")
    assert wait_until(lambda: "ready" in _shown(command))
    view = _show(app, command)
    app._swap_panes()
    assert app.right.plugin is view
    app._toggle_single()
    app.active = app.left
    assert app._hidden(app.right)
    app._tick_plugins()                               # ticked out of sight
    assert command.viewer is view and _untouched(command)


def test_f3_in_a_pane_and_quick_view_do_not_take_its_pane(app, running,
                                                         monkeypatch):
    # F3 hides the cursor when it is done; no curses screen has been set up
    # here (none ever is on macOS, where the screen tests skip).
    monkeypatch.setattr(curses, "curs_set", lambda visibility: 0)
    command = running("fake-signals")
    assert wait_until(lambda: "ready" in _shown(command))
    view = _show(app, command, app.left)
    app.active = app.right
    app.open_in_pane = True
    app.right.move_to(next(i for i, e in enumerate(app.right.entries)
                           if e.name == "file.txt"))
    app._view()
    assert app.left.plugin is view                    # F3 used its own pane
    assert isinstance(app.right.plugin, ViewPane)
    app._close_plugin(app.right)
    app.active = app.right
    app._quick_view()
    assert app.left.plugin is view
    assert app.message == "The other pane is busy -- close it first"
    assert _untouched(command)


def test_the_program_sees_the_panes_size_and_the_keys(tmp_path, stubs):
    """On a real screen: shown in half of it, then zoomed with Ctrl-] z."""
    def script(stdscr):
        real = App(stdscr, str(tmp_path / "left"), str(tmp_path / "right"))
        command = real._start_command("repl", "fake-repl", real.left.path)
        try:
            assert wait_until(lambda: "ready" in _shown(command))
            real._show_command(command)
            sizes = []
            for zoom in (False, True):
                if zoom:
                    real.handle_key(MENU_KEY)
                    real.handle_key(ord("z"))
                real.draw()
                for ch in "stty size":
                    real.handle_key(ord(ch))
                real.handle_key(10)
                wanted = "19 80" if zoom else "19 40"
                sizes.append(wait_until(
                    lambda wanted=wanted: wanted in _shown(command)))
            real.handle_key(3)                        # Ctrl-C reaches it
            assert wait_until(command.poll)
            real._tick_plugins()
            real.draw()
            footer = stdscr.instr(21, 0).decode(errors="replace")
            return sizes, command.state_text(), footer
        finally:
            real._close_backends()

    sizes, state, footer = with_curses_screen(24, 80, script)
    assert sizes == [True, True]
    assert state == "killed (SIGINT)"
    assert "[killed (SIGINT) -- PgUp history, any key closes]" in footer


# -- quitting ------------------------------------------------------------------------------

def test_quitting_asks_when_commands_run(app, running, monkeypatch):
    command = running("fake-server", name="web")
    scripted = _ScriptedDialogs(monkeypatch, confirm=[False, True])
    app._quit()
    assert scripted.messages[0] == (
        "Quit", "1 background command still running:\n'web'\n\n"
                "Quitting stops it.  Quit?", False)
    assert app.running is True and command.running()     # no: nothing done
    app._quit()
    assert app.running is False and len(scripted.messages) == 2
    app._close_backends()
    assert command.ended and process_gone(command.pid)


def test_quitting_names_a_few_and_stops_them_all(app, running, monkeypatch):
    started = [running("fake-server", name=f"s{n}") for n in range(5)]
    scripted = _ScriptedDialogs(monkeypatch, confirm=[True])
    app._quit()
    assert scripted.messages[0][1] == (
        "5 background commands still running:\n's0', 's1', 's2', 's3', ...\n\n"
        "Quitting stops them.  Quit?")
    app._close_backends()
    assert all(command.ended for command in started)
    assert all(process_gone(command.pid) for command in started)


def test_quitting_with_commands_and_jobs_asks_about_both(app, running,
                                                         tmp_path,
                                                         monkeypatch):
    app.jobs = JobQueue(spawn=lambda work: None)
    app.jobs.submit(_job(tmp_path))
    running("fake-server")
    scripted = _ScriptedDialogs(monkeypatch, confirm=[True], menu=["Back"])
    app._quit()
    assert scripted.menus[0][0] == "Quit"            # then the jobs' question
    assert app.running is True


def test_quitting_with_nothing_running_asks_as_before(app, monkeypatch):
    scripted = _ScriptedDialogs(monkeypatch, confirm=[True])
    app._quit()
    assert scripted.messages[0][:2] == ("Quit", "Exit Meridian Commander?")
    assert app.running is False


def _loop_app(tmp_path, keys, monkeypatch):
    monkeypatch.setattr(curses, "curs_set", lambda visibility: 0)
    return App(_LoopScreen(keys), str(tmp_path / "left"),
               str(tmp_path / "right"))


def test_ctrl_c_with_commands_running(tmp_path, stubs, monkeypatch):
    loop = _loop_app(tmp_path, [KeyboardInterrupt(), KeyboardInterrupt()],
                     monkeypatch)
    command = loop._start_command("web", "fake-server", loop.left.path)
    scripted = _ScriptedDialogs(monkeypatch, confirm=[False, True])
    loop.run()
    assert len(scripted.messages) == 2               # no, then yes: no more
    assert "Quitting stops it." in scripted.messages[1][1]
    assert command.ended and process_gone(command.pid)


def test_ctrl_c_with_commands_and_jobs(tmp_path, stubs, monkeypatch):
    loop = _loop_app(tmp_path, [KeyboardInterrupt(), KeyboardInterrupt()],
                     monkeypatch)
    loop.jobs = JobQueue(spawn=lambda work: None)
    loop.jobs.submit(_job(tmp_path))
    command = loop._start_command("web", "fake-server", loop.left.path)
    _ScriptedDialogs(monkeypatch, confirm=[True, True],
                     menu=["Back", "Cancel them and quit"])
    loop.run()
    assert command.ended


def test_an_error_in_the_loop_still_stops_the_commands(tmp_path, stubs,
                                                        monkeypatch):
    loop = _loop_app(tmp_path, [RuntimeError("boom")], monkeypatch)
    command = loop._start_command("web", "fake-server", loop.left.path)
    with pytest.raises(RuntimeError):
        loop.run()
    assert command.ended and process_gone(command.pid)


def test_closing_the_app_stops_what_is_left_and_its_children(app, running,
                                                             tmp_path):
    pidfile = tmp_path / "worker.pid"
    command = running(f"fake-workers {pidfile}")
    assert wait_until(lambda: "workers-up" in _shown(command))
    worker = int(pidfile.read_text())
    _show(app, command)
    app._close_backends()
    assert command.ended and command.state_text() == "stopped"
    assert wait_until(lambda: process_gone(worker))
    assert not background._LIVE
