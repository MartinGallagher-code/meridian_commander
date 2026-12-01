# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""The Git built-in plug-in: a keyboard-driven pane over the other pane's
repository.

Everything here runs against real repositories made with ``git init`` in the
test's own directory, and a bare one beside it standing in for the remote;
only the terminal's screen and the editor F4 would open are stand-ins.
"""

from __future__ import annotations

import curses
import os
import subprocess
import time
import types
import unicodedata

import pytest

from meridian_commander.plugin_api import PluginContext
from meridian_commander.plugins import discover
from meridian_commander.plugins import git_status
from meridian_commander.plugins.git_status import (
    Branch, Change, FileRow, GitStatus, GitTerminal, Task, Text,
    group_changes, parse_branches, parse_log, parse_name_status,
    parse_stashes, parse_status, printable,
)
from meridian_commander.plugins.terminal import MENU_KEY

from support import _FakeRemoteBackend, terminal_text, with_curses_screen


# -- helpers --------------------------------------------------------------------

def _git(path, *args, check=True):
    return subprocess.run(["git", *args], cwd=str(path), check=check,
                          capture_output=True, text=True)


def _init_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    for args in (["init", "-q", "-b", "main"],
                 ["config", "user.email", "t@example.com"],
                 ["config", "user.name", "Tester"],
                 ["config", "commit.gpgsign", "false"]):
        _git(path, *args)


def _commit(path, name="a.txt", text="hello\n", message="a commit"):
    (path / name).write_text(text)
    _git(path, "add", name)
    _git(path, "commit", "-qm", message)


def _porcelain(path) -> str:
    return _git(path, "status", "--porcelain=v2").stdout


def _type(plugin, text: str) -> None:
    for char in text:
        plugin.handle_key(ord(char))


def _settle(plugin, tries: int = 1000) -> None:
    """Tick until the background command and the terminal have finished."""
    for _ in range(tries):
        plugin.tick()
        if plugin.task is None and plugin.term is None:
            return
        time.sleep(0.01)
    raise AssertionError("the background command never finished")


def _point(plugin, text: str) -> None:
    """Put the cursor on the first row whose drawn text contains ``text``."""
    for index, row in enumerate(plugin.rows):
        if text in plugin._row_text(row, 200)[0]:
            plugin.cursor = index
            return
    raise AssertionError(f"no row with {text!r}")


def _rows(plugin) -> list[str]:
    return [plugin._row_text(row, 200)[0].rstrip() for row in plugin.rows]


def _paint(plugin, rows: int = 20, cols: int = 100) -> list[str]:
    def paint(stdscr):
        plugin.draw(stdscr, 0, 0, rows, cols)
        return [stdscr.instr(r, 0, cols).decode(errors="replace")
                for r in range(rows)]

    return with_curses_screen(rows + 2, cols + 2, paint)


def _config(tmp_path, text: str) -> None:
    folder = tmp_path / "config" / "meridian-commander"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "config.ini").write_text(text)


def _fresh(app, tmp_path):
    """A pane on a repository with no commit yet."""
    data = tmp_path / "fresh"
    _init_repo(data)
    app.right.chdir(str(data))
    return data, GitStatus(PluginContext(app=app, own_panel=app.left,
                                         other_panel=app.right))


@pytest.fixture
def repo(tmp_path):
    """The other pane's directory, a repository with one commit."""
    data = tmp_path / "data"
    _init_repo(data)
    _commit(data, "a.txt", "one\n", "first commit")
    return data


@pytest.fixture
def ctx(app, repo):
    app.right.chdir(str(repo))
    return PluginContext(app=app, own_panel=app.left, other_panel=app.right)


@pytest.fixture
def pane(ctx):
    plugin = GitStatus(ctx)
    yield plugin
    plugin.on_exit()


@pytest.fixture
def remote(tmp_path, repo):
    """A bare repository as ``origin``, with main pushed and tracked."""
    bare = tmp_path / "bare"
    bare.mkdir()
    _git(bare, "init", "-q", "--bare", "-b", "main")
    _git(repo, "remote", "add", "origin", str(bare))
    _git(repo, "push", "-q", "-u", "origin", "main")
    return bare


@pytest.fixture
def reloads(ctx):
    """Every reload of the file pane next door."""
    calls = []
    real = ctx.other_panel.refresh

    def refresh(*args, **kwargs):
        calls.append(True)
        return real(*args, **kwargs)

    ctx.other_panel.refresh = refresh
    return calls


# -- the git runner, in isolation --------------------------------------------------

def test_git_runner_runs_a_command(tmp_path):
    rc, out, err = git_status._git(["--version"], str(tmp_path))
    assert rc == 0
    assert "git version" in out


def test_git_runner_reports_a_missing_binary(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess, "run", boom)
    assert git_status._git(["status"], ".") == (None, "", "git not found")


def test_git_runner_reports_an_os_error(monkeypatch):
    def boom(*a, **k):
        raise OSError("no exec")

    monkeypatch.setattr(subprocess, "run", boom)
    rc, out, err = git_status._git(["status"], ".")
    assert rc is None and "no exec" in err


def _hanging_git(tmp_path, monkeypatch):
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "git").write_text("#!/bin/sh\nsleep 30\n")
    (fake / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")


def test_a_hanging_git_is_killed_and_reported(tmp_path, monkeypatch):
    """The backstop: whatever else happens, the pane comes back."""
    _hanging_git(tmp_path, monkeypatch)
    rc, out, err = git_status._git(["push"], str(tmp_path), timeout=0.5)
    assert rc is None
    assert err == "git push gave up after 0.5s -- the remote did not answer"
    rc, out, err = git_status._git(["--literal-pathspecs", "status"],
                                   str(tmp_path), timeout=0.5)
    assert err == "git status gave up after 0.5s"


def test_the_verb_is_the_first_word_that_is_not_an_option():
    assert git_status._verb(["--literal-pathspecs", "add", "--", "x"]) == "add"
    assert git_status._verb(["--version"]) == "git"


def test_what_git_said_leaves_out_its_hints():
    said = git_status._said("out line\n", "error: bad\nhint: try this\n\n")
    assert said == "error: bad out line"
    assert git_status._said("", "") == ""


def test_printable_names_cannot_break_a_line():
    assert printable("a\tb\nc\x7fd\udc80e é") == "a?b?c?d?e é"


# -- the environment git runs in ------------------------------------------------------

def test_the_environment_refuses_every_prompt():
    env = git_status._env()
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_ASKPASS"] == ""
    assert env["SSH_ASKPASS_REQUIRE"] == "never"
    assert env["GIT_EDITOR"] == "true"
    assert "BatchMode=yes" in env["GIT_SSH_COMMAND"]


def test_a_users_own_ssh_command_is_left_alone(monkeypatch):
    """Someone who set GIT_SSH_COMMAND has said how ssh should run."""
    monkeypatch.setenv("GIT_SSH_COMMAND", "ssh -i /my/key")
    assert git_status._env()["GIT_SSH_COMMAND"] == "ssh -i /my/key"


@pytest.mark.parametrize("stderr, expected", [
    ("fatal: could not read Username for 'https://x'", "credential"),
    ("terminal prompts disabled", "credential"),
    ("git@x: Permission denied (publickey).", "ssh-agent"),
    ("Host key verification failed.", "known_hosts"),
    ("some other failure", ""),
])
def test_network_failures_get_a_useful_hint(stderr, expected):
    assert expected in git_status._network_hint(stderr)


# -- parsing ------------------------------------------------------------------------

def test_parsing_the_branch_lines():
    info = parse_status("# branch.oid abc123\0# branch.head main\0"
                        "# branch.upstream origin/main\0"
                        "# branch.ab +1 -2\0")
    assert info["head"] == "main" and info["upstream"] == "origin/main"
    assert info["ahead"] == 1 and info["behind"] == 2
    assert not info["initial"] and not info["detached"]
    info = parse_status("# branch.oid (initial)\0# branch.head (detached)\0")
    assert info["initial"] and info["detached"] and info["head"] == ""


def test_parsing_a_rename_keeps_both_names():
    """With -z a rename's old name is an entry of its own, after it."""
    info = parse_status(
        "2 R. N... 100644 100644 100644 aaa bbb R100 new name.txt\0"
        "old\tname.txt\0"
        "1 .M N... 100644 100644 100644 aaa aaa a.txt\0")
    first, second = info["changes"]
    assert (first.kind, first.xy, first.path, first.orig) == \
        ("2", "R.", "new name.txt", "old\tname.txt")
    assert second.path == "a.txt"
    assert info["staged"] == 1 and info["modified"] == 1


def test_parsing_conflicts_untracked_and_what_is_not_asked_for():
    info = parse_status(
        "u UU N... 100644 100644 100644 100644 a b c both.txt\0"
        "? new file\0"
        "! ignored.log\0"
        "# branch.future something\0"
        "1 short line\0"
        "u UU too short\0"
        "2 R. N... 100644 100644 100644 aaa bbb R100 last.txt")
    assert [(c.kind, c.path) for c in info["changes"]] == \
        [("u", "both.txt"), ("?", "new file"), ("2", "last.txt")]
    assert info["changes"][2].orig == ""      # cut off: no old name
    assert info["conflicts"] == 1 and info["untracked"] == 1


ODD_NAMES = ["with space.txt", "tab\there.txt", 'quote"d.txt', "new\nline.txt",
             "ünïcødé.txt", "-starts-like-an-option.txt"]


def test_odd_names_come_back_whole_from_git_itself(tmp_path):
    """Against git, not against a string this file made up."""
    data = tmp_path / "odd"
    _init_repo(data)
    _commit(data)
    for name in ODD_NAMES:
        (data / name).write_text("x\n")
    info, why = git_status._read_status(str(data))
    assert why == ""
    # NFC both sides: a Mac's git hands back names precomposed.
    assert sorted(unicodedata.normalize("NFC", c.path)
                  for c in info["changes"]) == \
        sorted(unicodedata.normalize("NFC", name) for name in ODD_NAMES)


def test_a_file_staged_and_changed_again_is_in_two_groups():
    groups = group_changes([Change("1", "MM", "b.txt"),
                            Change("1", "A.", "a.txt"),
                            Change("u", "UU", "c.txt"),
                            Change("?", "??", "d.txt")])
    assert [row.path for row in groups["staged"]] == ["a.txt", "b.txt"]
    assert [row.path for row in groups["unstaged"]] == ["b.txt"]
    assert [row.path for row in groups["conflicted"]] == ["c.txt"]
    assert [row.path for row in groups["untracked"]] == ["d.txt"]
    assert groups["staged"][1].state == "M"
    assert groups["unstaged"][0].state == "M"
    assert groups["conflicted"][0].state == "UU"
    assert FileRow("staged", Change("2", "R.", "n", "o")).paths == ["n", "o"]


@pytest.mark.parametrize("track, expected", [
    ("", (0, 0, False)), ("gone", (0, 0, True)),
    ("ahead 2", (2, 0, False)), ("behind 3", (0, 3, False)),
    ("ahead 2, behind 3", (2, 3, False)), ("sideways 4", (0, 0, False)),
    ("ahead lots", (0, 0, False)),
])
def test_the_upstream_track(track, expected):
    assert git_status._track(track) == expected


@pytest.mark.parametrize("upstream, track, state", [
    ("", "", ""), ("origin/x", "", "="), ("origin/x", "gone", "gone"),
    ("origin/x", "ahead 2, behind 1", "+2 -1"), ("origin/x", "behind 4", "-4"),
])
def test_a_branchs_state(upstream, track, state):
    branch = Branch("refs/heads/x", "x", False, False, upstream, track, "",
                    "")
    assert branch.state == state


def test_parsing_branches():
    text = "\n".join("\0".join(fields) for fields in [
        ("*", "refs/heads/main", "main", "origin/main", "ahead 1",
         "2 days ago", "subject: with\x1cseparator"),
        (" ", "refs/heads/topic", "topic", "", "", "1 hour ago", "wip"),
        (" ", "refs/remotes/origin/HEAD", "origin", "", "", "", ""),
        (" ", "refs/remotes/origin/main", "origin/main", "", "", "", "s"),
        (" ", "refs/tags/v1", "v1", "", "", "", ""),
        ("too", "few"),
    ])
    branches = parse_branches(text)
    assert [(b.name, b.remote, b.current) for b in branches] == [
        ("main", False, True), ("topic", False, False),
        ("origin/main", True, False)]
    assert branches[0].ahead == 1
    assert branches[0].subject == "subject: with\x1cseparator"
    assert branches[0].key == "refs/heads/main"


def test_parsing_the_log_keeps_graph_lines_and_odd_subjects():
    text = ("*   \0" + "\0".join(("a" * 40, "aaaaaaa", "p1 p2", "Ann",
                                    "2 days ago", "Merge x\x85y")) + "\n"
            "|\\  \n"
            "| * \0" + "\0".join(("b" * 40, "bbbbbbb", "p1", "Bob",
                                    "3 days ago", "side")) + "\n"
            "* \0broken\n"
            "\n")
    rows = parse_log(text)
    assert [row.short for row in rows] == ["aaaaaaa", "", "bbbbbbb"]
    assert rows[0].parents == ("p1", "p2")
    assert rows[0].subject == "Merge x\x85y"
    assert rows[1].graph == "|\\" and rows[1].key == "~1"
    assert rows[2].graph == "| * " and rows[2].key == "b" * 40


def test_parsing_stashes():
    text = ("stash@{0}\x002 minutes ago\x00WIP on main: abc first\n"
            "stash@{1}\x00a day ago\x00On main: saved\n"
            "not-a-stash\x00x\x00y\n"
            "stash@{2}\x00short\n")
    stashes = parse_stashes(text)
    assert [s.ref for s in stashes] == ["stash@{0}", "stash@{1}"]
    assert stashes[1].message == "On main: saved"
    assert stashes[1].key == "stash@{1}"


def test_parsing_name_status():
    files = parse_name_status("M\0a.txt\0R087\0old.txt\0new.txt\0\0A\0b c\0"
                              "C100\0only-one")
    assert [(f.status, f.path, f.orig) for f in files] == [
        ("M", "a.txt", ""), ("R087", "new.txt", "old.txt"), ("A", "b c", "")]
    assert parse_name_status("D") == []
    assert files[0].key == "a.txt"


@pytest.mark.parametrize("info, expected", [
    ({"detached": True}, "detached HEAD"),
    ({"head": "main", "initial": True}, "no commits yet"),
    ({"head": "main", "upstream": ""}, "no upstream"),
    ({"head": "m", "upstream": "o/m", "ahead": 0, "behind": 0}, "up to date"),
    ({"head": "m", "upstream": "o/m", "ahead": 2, "behind": 0}, "2 ahead"),
    ({"head": "m", "upstream": "o/m", "ahead": 0, "behind": 3}, "3 behind"),
    ({"head": "m", "upstream": "o/m", "ahead": 2, "behind": 3}, "diverged"),
    ({"head": "", "upstream": ""}, "(unknown)"),
])
def test_the_branch_line(info, expected):
    base = {"detached": False, "initial": False, "head": "", "upstream": "",
            "ahead": 0, "behind": 0}
    base.update(info)
    assert expected in git_status._branch_text(base)


def test_the_working_tree_line():
    counts = {"conflicts": 1, "staged": 2, "modified": 3, "untracked": 4}
    text = git_status._tree_text(counts)
    assert text == "1 conflicted, 2 staged, 3 modified, 4 untracked"
    assert git_status._tree_text(dict.fromkeys(counts, 0)) == "clean"


def test_the_last_commit_row_copes_with_odd_output(monkeypatch, tmp_path):
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (1, "", ""))
    assert git_status._last_commit(str(tmp_path)) == ""
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (0, "only-one\n", ""))
    assert git_status._last_commit(str(tmp_path)) == ""


def test_the_stash_count_survives_a_git_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (1, "", ""))
    assert git_status._stash_count(str(tmp_path)) == 0


def test_the_remote_row_survives_git_failures(monkeypatch, tmp_path):
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (1, "", ""))
    assert git_status._remote_url(str(tmp_path)) == ""
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (0, "", ""))
    assert git_status._remote_url(str(tmp_path)) == ""

    def one_remote_no_url(argv, cwd, timeout=None):
        return (0, "origin\n", "") if argv == ["remote"] else (0, "  \n", "")

    monkeypatch.setattr(git_status, "_git", one_remote_no_url)
    assert git_status._remote_url(str(tmp_path)) == ""


@pytest.mark.parametrize("marker, label", [
    ("MERGE_HEAD", "merge"),
    ("CHERRY_PICK_HEAD", "cherry-pick"),
    ("REVERT_HEAD", "revert"),
    ("rebase-merge", "rebase"),
    ("rebase-apply", "rebase"),
    ("BISECT_LOG", "bisect"),
])
def test_every_half_finished_operation_is_recognised(tmp_path, marker, label):
    _init_repo(tmp_path)
    (tmp_path / ".git" / marker).write_text("")
    assert git_status._in_progress(str(tmp_path / ".git")) == label


def test_nothing_in_progress_in_a_quiet_repository(tmp_path):
    _init_repo(tmp_path)
    assert git_status._in_progress(str(tmp_path / ".git")) == ""
    assert git_status._in_progress("") == ""


def test_a_status_failure_says_why(monkeypatch, tmp_path):
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (3, "", ""))
    assert git_status._read_status(str(tmp_path)) == (None, "git exited 3")
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (128, "", "fatal: x\n"))
    assert git_status._read_status(str(tmp_path)) == (None, "fatal: x")


# -- push -------------------------------------------------------------------------

def test_push_passes_an_explicit_destination_through(tmp_path):
    argv, note = git_status._push_argv(str(tmp_path), ["origin", "main"])
    assert argv == ["push", "origin", "main"] and note is None


def test_push_sets_the_upstream_the_first_time(repo, tmp_path):
    """The longer command was the only thing that could happen next."""
    _git(repo, "remote", "add", "origin", str(tmp_path / "bare"))
    argv, note = git_status._push_argv(str(repo), [])
    assert argv == ["push", "--set-upstream", "origin", "main"]
    assert "no upstream yet" in note


def test_push_is_plain_once_an_upstream_exists(repo, remote):
    assert git_status._push_argv(str(repo), []) == (["push"], None)


def test_push_refuses_what_it_cannot_work_out(repo, monkeypatch):
    argv, why = git_status._push_argv(str(repo), [])
    assert argv is None and "No remote" in why

    _git(repo, "checkout", "-q", "--detach", "HEAD")
    argv, why = git_status._push_argv(str(repo), [])
    assert argv is None and "detached" in why
    _git(repo, "checkout", "-q", "main")

    _git(repo, "remote", "add", "alpha", "/a")
    _git(repo, "remote", "add", "beta", "/b")
    argv, why = git_status._push_argv(str(repo), [])
    assert argv is None and "say which" in why

    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (None, "", "boom"))
    argv, why = git_status._push_argv(str(repo), [])
    assert argv is None and "Could not run git" in why


# -- the text viewer and background commands ------------------------------------------

def test_text_is_cut_at_a_limit_and_made_printable(monkeypatch):
    monkeypatch.setattr(git_status, "MAX_TEXT_LINES", 3)
    text = Text("t", ["a\tb", "c\x1bd", "e", "f", "g"])
    assert text.lines == ["a       b", "c?d", "e", "... 2 more lines not shown"]


def test_a_task_runs_in_the_background_and_reports(tmp_path):
    results = []
    task = Task(["--version"], str(tmp_path), 10, "asking",
                lambda *r: results.append(r))
    while not task.poll():
        time.sleep(0.01)
    code, out, err = results[0]
    assert code == 0 and "git version" in out


def test_a_task_with_a_lot_to_say_does_not_stall(repo):
    """Output goes to a file, not a pipe nobody reads until the end."""
    for n in range(300):
        (repo / f"f{n:03}.txt").write_text("x" * 400 + "\n")
    results = []
    task = Task(["ls-files", "--others", "-z"], str(repo), 20, "listing",
                lambda *r: results.append(r))
    while not task.poll():
        time.sleep(0.01)
    assert results[0][0] == 0 and results[0][1].count("\0") == 300


def test_a_task_past_its_time_is_killed(tmp_path, monkeypatch):
    _hanging_git(tmp_path, monkeypatch)
    results = []
    task = Task(["fetch"], str(tmp_path), 0.2, "fetching",
                lambda *r: results.append(r))
    while not task.poll():
        time.sleep(0.01)
    assert results == [(None, "", "git fetch gave up after 0.2s -- the "
                                  "remote did not answer")]


def test_a_task_that_cannot_start_leaves_nothing_open(tmp_path, monkeypatch):
    opened = []
    real = git_status.tempfile.TemporaryFile

    def tracked():
        handle = real()
        opened.append(handle)
        return handle

    monkeypatch.setattr(git_status.tempfile, "TemporaryFile", tracked)
    with pytest.raises(OSError):
        Task(["status"], str(tmp_path / "no-such-directory"), 1, "x", None)
    assert opened and all(handle.closed for handle in opened)


# -- opening ------------------------------------------------------------------------

def test_without_git_it_does_not_open(ctx, monkeypatch):
    monkeypatch.setattr(git_status.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="git was not found"):
        GitStatus(ctx)


@pytest.mark.parametrize("fs", [
    _FakeRemoteBackend(),
    types.SimpleNamespace(scheme="ssh"),
    types.SimpleNamespace(scheme="ftp"),
    types.SimpleNamespace(scheme="zip"),
    types.SimpleNamespace(),
])
def test_a_pane_that_is_not_local_is_explained(app, fs):
    panel = types.SimpleNamespace(fs=fs, path="/srv/repo")
    plugin = GitStatus(PluginContext(app=app, own_panel=app.left,
                                     other_panel=panel))
    assert "local pane only" in plugin.error
    assert plugin.rows == [] and plugin.header == []
    plugin.handle_key(ord(" "))
    assert "local pane only" in plugin.status
    assert "r reads it again" in plugin.status


def test_a_directory_that_is_not_a_repository(app, tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    app.right.chdir(str(plain))
    plugin = GitStatus(PluginContext(app=app, own_panel=app.left,
                                     other_panel=app.right))
    assert "not a git repository" in plugin.error
    lines = _paint(plugin)
    assert "not a git repository" in lines[1]
    assert f"[git] changes: {plain}" in lines[0]


def test_reading_failures_are_said(pane, monkeypatch):
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (None, "", "boom"))
    pane.refresh()
    assert pane.error == "Could not run git: boom"
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (128, "", ""))
    pane.refresh()
    assert pane.error == "git exited 128"


def test_a_status_that_fails_after_the_repository_is_found(pane,
                                                           monkeypatch):
    real = git_status._git

    def no_status(argv, cwd, timeout=None):
        if argv[0] == "status":
            return 128, "", "fatal: index file corrupt\n"
        return real(argv, cwd)

    monkeypatch.setattr(git_status, "_git", no_status)
    pane.refresh()
    assert pane.error == "fatal: index file corrupt"


def test_a_git_dir_it_is_not_told_is_no_obstacle(pane, monkeypatch):
    real = git_status._git

    def root_only(argv, cwd, timeout=None):
        rc, out, err = real(argv, cwd)
        if argv[0] == "rev-parse":
            out = out.split("\n")[0]
        return rc, out, err

    monkeypatch.setattr(git_status, "_git", root_only)
    pane.refresh()
    assert pane.error == "" and "In progress" not in dict(pane.header)


def test_it_opens_on_the_changes_with_the_summary(pane, repo):
    assert pane.view == "changes" and pane.error == ""
    labels = [label for label, _ in pane.header]
    assert labels == ["Branch", "Working tree", "Last commit"]
    assert dict(pane.header)["Working tree"] == "clean"
    assert "first commit" in dict(pane.header)["Last commit"]
    assert pane.rows == []
    assert "working tree clean" in _paint(pane)[4]


def test_the_summary_names_the_remote_the_stash_and_a_merge(repo, remote,
                                                            ctx):
    _commit(repo, "f.txt", "base\n", "base")
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, "f.txt", "side\n", "side")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "f.txt", "main\n", "main")
    (repo / "a.txt").write_text("stashed\n")
    _git(repo, "stash")
    _git(repo, "merge", "side", check=False)
    plugin = GitStatus(ctx)
    header = dict(plugin.header)
    assert header["Remote"] == f"origin  {remote}"
    assert header["Stash"] == "1 entry"
    assert header["In progress"].startswith("merge -- finish it")
    assert ":merge --abort" in header["In progress"]
    assert "2 ahead" in header["Branch"]
    assert _rows(plugin) == [" Conflicted (1)", "   UU f.txt"]


def test_the_changes_are_grouped(pane, repo):
    _commit(repo, "gone.txt", "x\n", "another")
    (repo / "a.txt").write_text("staged\n")
    _git(repo, "add", "a.txt")
    (repo / "a.txt").write_text("and changed again\n")
    (repo / "gone.txt").unlink()
    (repo / "new.txt").write_text("new\n")
    pane.refresh()
    assert _rows(pane) == [
        " Staged (1)", "   M  a.txt",
        " Not staged (2)", "   M  a.txt", "   D  gone.txt",
        " Untracked (1)", "   ?? new.txt"]


def test_a_staged_rename_shows_both_names(pane, repo):
    _git(repo, "mv", "a.txt", "b.txt")
    pane.refresh()
    assert _rows(pane) == [" Staged (1)", "   R  b.txt <- a.txt"]


# -- staging --------------------------------------------------------------------------

def test_space_stages_and_unstages_a_file(pane, repo, reloads):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    _point(pane, "a.txt")
    pane.handle_key(ord(" "))
    assert pane.status == "staged a.txt"
    assert _porcelain(repo).startswith("1 M.")
    assert _rows(pane) == [" Staged (1)", "   M  a.txt"]
    assert reloads, "the other pane was never reloaded"
    _point(pane, "a.txt")
    pane.handle_key(ord(" "))
    assert pane.status == "unstaged a.txt"
    assert _porcelain(repo).startswith("1 .M")


def test_space_on_a_heading_stages_the_whole_group(pane, repo):
    (repo / "a.txt").write_text("two\n")
    (repo / "b.txt").write_text("b\n")
    (repo / "c.txt").write_text("c\n")
    pane.refresh()
    _point(pane, "Untracked")
    pane.handle_key(ord(" "))
    assert pane.status == "staged 2 files"
    _point(pane, "Not staged")
    pane.handle_key(ord(" "))
    assert pane.status == "staged 1 file"
    assert "Not staged" not in "".join(_rows(pane))
    _point(pane, "Staged (3)")
    pane.handle_key(ord(" "))
    assert pane.status == "unstaged 3 files"
    assert "Staged" not in "".join(_rows(pane))


def test_unstaging_before_the_first_commit(app, tmp_path):
    data, plugin = _fresh(app, tmp_path)
    (data / "a.txt").write_text("a\n")
    (data / "b.txt").write_text("b\n")
    _git(data, "add", ".")
    plugin.refresh()
    assert "no commits yet" in dict(plugin.header)["Branch"]
    _point(plugin, "a.txt")
    plugin.handle_key(ord(" "))
    assert plugin.status == "unstaged a.txt"
    _point(plugin, "Staged")
    plugin.handle_key(ord(" "))
    assert _rows(plugin) == [" Untracked (2)", "   ?? a.txt", "   ?? b.txt"]


def _conflict(repo):
    _commit(repo, "f.txt", "base\n", "base")
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, "f.txt", "side\n", "side")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "f.txt", "main\n", "main")
    _git(repo, "merge", "side", check=False)


def test_staging_a_conflicted_file_marks_it_resolved(repo, ctx):
    _conflict(repo)
    plugin = GitStatus(ctx)
    plugin.handle_key(ord(" "))          # the heading
    assert "resolve each conflicted file" in plugin.status
    _point(plugin, "f.txt")
    plugin.handle_key(ord(" "))
    assert plugin.status == "staged f.txt: marked resolved"
    assert _rows(plugin) == [" Staged (1)", "   M  f.txt"]


def test_a_stages_everything(pane, repo):
    (repo / "a.txt").write_text("two\n")
    (repo / "new.txt").write_text("n\n")
    pane.refresh()
    pane.handle_key(ord("a"))
    assert pane.status == "staged everything"
    assert _rows(pane) == [" Staged (2)", "   M  a.txt", "   A  new.txt"]


def test_a_file_named_like_a_pathspec_is_staged_literally(pane, repo):
    """Pathspec magic is off: ':(glob)*' is a name, not a pattern."""
    (repo / ":(glob)*").write_text("x\n")
    (repo / "other.txt").write_text("y\n")
    pane.refresh()
    _point(pane, ":(glob)*")
    pane.handle_key(ord(" "))
    assert _rows(pane) == [" Staged (1)", "   A  :(glob)*",
                           " Untracked (1)", "   ?? other.txt"]


def test_a_git_failure_while_staging_is_said(pane, repo, monkeypatch):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    _point(pane, "a.txt")
    (repo / ".git" / "index.lock").write_text("")
    pane.handle_key(ord(" "))
    assert "index.lock" in pane.status
    (repo / ".git" / "index.lock").unlink()
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None: (None, "", "gone"))
    pane.handle_key(ord(" "))
    assert pane.status == "could not run git: gone"


def test_a_failure_with_nothing_said_names_the_command(pane, repo,
                                                       monkeypatch):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    _point(pane, "a.txt")
    real = git_status._git
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None:
                        (1, "", "") if "add" in argv else real(argv, cwd))
    pane.handle_key(ord(" "))
    assert pane.status == "git add exited 1"


def test_file_keys_want_a_file(pane):
    pane.handle_key(ord(" "))
    assert pane.status == "that works on a file: put the cursor on one"
    pane.handle_key(ord("l"))
    pane.handle_key(ord("d"))
    assert pane.status == "that works on a file: Esc goes to the changes"


# -- diffs ------------------------------------------------------------------------------

def test_enter_shows_the_working_tree_diff(pane, repo):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    _point(pane, "a.txt")
    pane.handle_key(10)
    assert pane.text.title == "diff a.txt"
    assert "-one" in pane.text.lines and "+two" in pane.text.lines
    pane.handle_key(27)
    assert pane.text is None


def test_enter_on_a_staged_file_shows_the_staged_diff(pane, repo):
    (repo / "a.txt").write_text("two\n")
    _git(repo, "add", "a.txt")
    (repo / "a.txt").write_text("three\n")
    pane.refresh()
    _point(pane, "Staged")
    pane.handle_key(curses.KEY_DOWN)
    pane.handle_key(10)
    assert pane.text.title == "staged a.txt"
    assert "+two" in pane.text.lines and "+three" not in pane.text.lines


def test_enter_on_a_new_file_shows_it_as_added(pane, repo):
    (repo / "new.txt").write_text("first\nsecond\n")
    pane.refresh()
    _point(pane, "new.txt")
    pane.handle_key(10)
    assert pane.text.title == "untracked new.txt"
    assert pane.text.lines[-2:] == ["+first", "+second"]


def test_enter_on_an_untracked_directory_lists_it(pane, repo):
    (repo / "dir").mkdir()
    (repo / "dir" / "x.txt").write_text("x\n")
    (repo / "dir" / "y.txt").write_text("y\n")
    pane.refresh()
    _point(pane, "dir/")
    pane.handle_key(10)
    assert pane.text.lines == ["dir/x.txt", "dir/y.txt"]


def test_a_diff_with_nothing_in_it_says_so(pane, repo, monkeypatch):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    _point(pane, "a.txt")
    real = git_status._git
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None:
                        (0, "", "") if "diff" in argv else real(argv, cwd))
    pane.handle_key(10)
    assert pane.text.lines == ["(nothing to show)"]


def test_a_diff_git_refuses_is_said(pane, repo, monkeypatch):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    _point(pane, "a.txt")
    real = git_status._git
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None:
                        (2, "", "") if "diff" in argv else real(argv, cwd))
    pane.handle_key(10)
    assert pane.text is None and pane.status == "git exited 2"


def test_enter_on_a_heading_or_on_nothing(pane, repo):
    pane.handle_key(10)
    assert pane.status == "nothing here"
    (repo / "n.txt").write_text("n\n")
    pane.refresh()
    pane.handle_key(10)
    assert pane.status == "Space stages or unstages the whole group"


def test_the_text_viewer_scrolls(pane, repo):
    (repo / "a.txt").write_text("".join(f"line {n}\n" for n in range(100)))
    pane.refresh()
    _point(pane, "a.txt")
    pane.handle_key(10)
    text = pane.text
    for key, top in [(curses.KEY_DOWN, 1), (curses.KEY_NPAGE, 21),
                     (ord(" "), 41), (curses.KEY_UP, 40),
                     (curses.KEY_PPAGE, 20),
                     (curses.KEY_END, len(text.lines) - 1),
                     (curses.KEY_HOME, 0)]:
        pane.handle_key(key)
        assert text.top == top
    pane.handle_key(curses.KEY_RIGHT)
    pane.handle_key(curses.KEY_RIGHT)
    pane.handle_key(curses.KEY_LEFT)
    assert text.left == 8
    pane.handle_key(curses.KEY_LEFT)
    pane.handle_key(curses.KEY_LEFT)
    assert text.left == 0
    pane.wheel(-3)
    assert text.top == 3
    assert pane.handle_key(9) is None
    assert pane.handle_key(ord("x")) is True and pane.text is text
    pane.handle_key(ord("q"))
    assert pane.text is None


def test_the_text_viewer_draws_a_coloured_diff(pane, repo):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    _point(pane, "a.txt")
    pane.handle_key(10)
    lines = _paint(pane, rows=12, cols=60)
    assert "[git] diff a.txt" in lines[0]
    assert any(line.startswith("+two") for line in lines)
    assert "Esc back" in lines[-1]
    attr = GitStatus._text_attr
    theme = git_status.theme
    assert {attr(line) for line in ("+++ b/x", "--- a/x", "diff --git",
                                    "index 1..2")} == \
        {theme.attr("panelhead")}
    assert attr("+x") == theme.attr("diffadd")
    assert attr("-x") == theme.attr("diffdel")
    assert attr("@@ -1 +1 @@") == theme.attr("diffchange")
    assert attr(" context") is None


# -- discarding -----------------------------------------------------------------------

def test_d_discards_after_asking_and_names_the_file(pane, repo):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    _point(pane, "a.txt")
    pane.handle_key(ord("d"))
    assert pane.mode == "confirm"
    assert "Discard the changes to a.txt" in pane._footer()
    pane.handle_key(27)
    assert pane.status == "cancelled"
    assert (repo / "a.txt").read_text() == "two\n"
    pane.handle_key(ord("d"))
    pane.handle_key(ord("y"))
    assert (repo / "a.txt").read_text() == "one\n"
    assert pane.status == "discarded the changes to a.txt"
    assert pane.rows == []


def test_d_on_an_untracked_file_deletes_it_for_good_when_asked(pane, repo):
    (repo / "junk.txt").write_text("j\n")
    (repo / "junkdir").mkdir()
    (repo / "junkdir" / "x").write_text("x\n")
    pane.refresh()
    _point(pane, "junk.txt")
    pane.handle_key(ord("d"))
    assert "Delete untracked junk.txt for good" in pane._footer()
    pane.handle_key(10)
    assert not (repo / "junk.txt").exists()
    assert pane.status == "deleted junk.txt"
    _point(pane, "junkdir/")
    pane.handle_key(ord("d"))
    pane.handle_key(10)
    assert not (repo / "junkdir").exists()
    assert pane.status == "deleted junkdir/"


def test_d_on_an_untracked_file_uses_the_trash_when_the_app_does(
        pane, repo, app, monkeypatch):
    from meridian_commander import trash

    moved = []
    monkeypatch.setattr(trash, "move_to_trash", moved.append)
    app.use_trash = True
    (repo / "junk.txt").write_text("j\n")
    pane.refresh()
    _point(pane, "junk.txt")
    pane.handle_key(ord("d"))
    assert "Move untracked junk.txt to the trash" in pane._footer()
    pane.handle_key(10)
    assert moved == [str(repo / "junk.txt")]
    assert pane.status == "moved junk.txt to the trash"

    def refuse(path):
        raise trash.TrashUnavailable("no trash on this disk")

    monkeypatch.setattr(trash, "move_to_trash", refuse)
    pane.handle_key(ord("d"))
    pane.handle_key(10)
    assert pane.status == "junk.txt was not deleted: no trash on this disk"
    assert (repo / "junk.txt").exists()


def test_d_refuses_a_staged_or_conflicted_file(pane, repo):
    (repo / "a.txt").write_text("two\n")
    _git(repo, "add", "a.txt")
    pane.refresh()
    _point(pane, "a.txt")
    pane.handle_key(ord("d"))
    assert pane.mode == "list" and "Space unstages this one" in pane.status
    pane.rows = [FileRow("conflicted", Change("u", "UU", "a.txt"))]
    pane.cursor = 0
    pane.handle_key(ord("d"))
    assert "--ours" in pane.status


def test_a_confirmation_answered_with_tab_cancels(pane, repo):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    _point(pane, "a.txt")
    pane.handle_key(ord("d"))
    assert pane.handle_key(9) is None
    assert pane.status == "cancelled" and pane.mode == "list"
    pane.mode = "confirm"                # nothing pending: harmless
    assert pane.handle_key(10) is True


# -- editing ----------------------------------------------------------------------------

def test_e_opens_the_file_in_the_editor(pane, repo, app, monkeypatch,
                                        reloads):
    opened = []
    monkeypatch.setattr(app, "_edit_local_file",
                        lambda fs, path: opened.append((fs.scheme, path)))
    _commit(repo, "gone.txt", "g\n", "gone")
    (repo / "a.txt").write_text("two\n")
    (repo / "gone.txt").unlink()
    pane.refresh()
    _point(pane, "a.txt")
    pane.handle_key(ord("e"))
    assert opened == [("local", str(repo / "a.txt"))]
    assert reloads
    _point(pane, "gone.txt")
    pane.handle_key(ord("e"))
    assert pane.status == "gone.txt is not a file to edit"
    pane.cursor = 0
    pane.handle_key(ord("e"))
    assert "works on a file" in pane.status


# -- committing -------------------------------------------------------------------------

def test_c_with_nothing_staged_runs_nothing(pane, repo):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    pane.handle_key(ord("c"))
    assert pane.mode == "list"
    assert pane.status.startswith("nothing staged")
    pane.handle_key(ord("C"))
    assert pane.term is None and pane.status.startswith("nothing staged")


def test_c_commits_the_staged_changes_with_a_message(pane, repo, reloads):
    (repo / "a.txt").write_text("two\n")
    _git(repo, "add", "a.txt")
    pane.refresh()
    pane.handle_key(ord("c"))
    assert pane._footer() == " commit message>  "
    _type(pane, "fix the thingx")
    pane.handle_key(curses.KEY_BACKSPACE)
    pane.handle_key(curses.KEY_F5)           # not text: ignored
    assert pane._footer() == " commit message> fix the thing "
    pane.handle_key(10)
    assert pane.task is not None and pane._footer() == " committing... "
    _settle(pane)
    assert "fix the thing" in pane.status
    assert _git(repo, "log", "-1", "--format=%s").stdout == "fix the thing\n"
    assert pane.rows == [] and reloads


def test_a_commit_prompt_can_be_cleared_or_left(pane, repo):
    (repo / "a.txt").write_text("two\n")
    _git(repo, "add", "a.txt")
    pane.refresh()
    pane.handle_key(ord("c"))
    _type(pane, "abc")
    pane.handle_key(21)
    assert pane.entry == ""
    assert pane.handle_key(9) is None
    pane.handle_key(10)
    assert pane.status == "no message: nothing committed"
    pane.handle_key(ord("c"))
    _type(pane, "abc")
    pane.handle_key(27)
    assert pane.mode == "list" and pane.status == "cancelled"
    assert pane.task is None


def test_a_failing_commit_says_why(pane, repo):
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho 'lint says no' >&2\nexit 1\n")
    hook.chmod(0o755)
    (repo / "a.txt").write_text("two\n")
    _git(repo, "add", "a.txt")
    pane.refresh()
    pane.handle_key(ord("c"))
    _type(pane, "nope")
    pane.handle_key(10)
    _settle(pane)
    assert pane.status == "committing failed: lint says no"


def test_a_commit_that_prints_nothing_is_still_reported(pane):
    pane._committing(["--version"], "committing")
    pane.task.poll = lambda: True        # finished, as far as tick knows
    pane.task.done(0, "", "")
    pane.task = None
    assert pane.status == "committed"


def test_C_commits_in_the_editor_in_the_terminal(pane, repo, monkeypatch):
    editor = repo.parent / "editor.sh"
    editor.write_text("#!/bin/sh\necho 'from the editor' > \"$1\"\n")
    editor.chmod(0o755)
    monkeypatch.setenv("GIT_EDITOR", str(editor))
    (repo / "a.txt").write_text("two\n")
    _git(repo, "add", "a.txt")
    pane.refresh()
    pane.handle_key(ord("C"))
    term = pane.term
    assert isinstance(term, GitTerminal)
    assert term.argv == ["git", "commit"] and term.cwd == str(repo)
    assert term._caption() == " [git commit] "
    _settle(pane)
    assert pane.status == "commit in the terminal: done"
    assert _git(repo, "log", "-1", "--format=%s").stdout == \
        "from the editor\n"


def test_A_amends_keeping_the_message_or_replacing_it(pane, repo):
    _git(repo, "commit", "--amend", "-qm", "subject\n\nthe body")
    (repo / "a.txt").write_text("two\n")
    _git(repo, "add", "a.txt")
    pane.refresh()
    pane.handle_key(ord("A"))
    assert pane._footer() == " amend message> subject "
    pane.handle_key(10)                  # unchanged: the body stays
    _settle(pane)
    assert _git(repo, "log", "-1", "--format=%B").stdout.strip() == \
        "subject\n\nthe body"
    assert _git(repo, "show", "HEAD:a.txt").stdout == "two\n"
    pane.handle_key(ord("A"))
    pane.handle_key(21)
    _type(pane, "a new subject")
    pane.handle_key(10)
    _settle(pane)
    assert _git(repo, "log", "-1", "--format=%B").stdout.strip() == \
        "a new subject"
    assert _git(repo, "rev-list", "--count", "HEAD").stdout == "1\n"
    pane.handle_key(ord("A"))
    pane.handle_key(21)
    pane.handle_key(10)
    assert pane.status == "no message: nothing amended"


def test_A_says_when_the_commit_is_already_pushed(pane, repo, remote):
    pane.refresh()
    pane.handle_key(ord("A"))
    assert "(already on origin/main)" in pane._footer()
    pane.handle_key(27)
    _commit(repo, "b.txt", "b\n", "local only")
    pane.refresh()
    pane.handle_key(ord("A"))
    assert "already" not in pane._footer()


def test_A_before_the_first_commit_has_nothing_to_amend(app, tmp_path):
    _, plugin = _fresh(app, tmp_path)
    plugin.handle_key(ord("A"))
    assert plugin.status == "there is no commit to amend yet"


# -- branches -----------------------------------------------------------------------------

def test_b_lists_the_branches_with_their_upstreams(pane, repo, remote):
    _git(repo, "branch", "topic")
    _commit(repo, "b.txt", "b\n", "ahead")
    pane.handle_key(ord("b"))
    assert pane.view == "branches"
    names = [(row.name, row.current, row.state) for row in pane.rows]
    assert names == [("main", True, "+1"), ("topic", False, ""),
                     ("origin/main", False, "")]
    lines = _paint(pane, rows=12, cols=100)
    assert "[git] branches" in lines[0]
    assert "BRANCH" in lines[1] and "UPSTREAM" in lines[1]
    assert lines[2].startswith("* main") and "origin/main" in lines[2]
    assert "ahead" in lines[2]


def test_enter_switches_branch_and_reloads_the_file_pane(pane, repo,
                                                         reloads):
    _git(repo, "branch", "topic")
    pane.handle_key(ord("b"))
    _point(pane, "topic")
    pane.handle_key(10)
    assert pane.status == "switched to topic"
    assert _git(repo, "branch", "--show-current").stdout == "topic\n"
    assert pane.rows[pane.cursor].name == "topic" and reloads
    pane.handle_key(10)
    assert pane.status == "already on topic"


def test_enter_on_a_remote_branch_makes_a_local_one_tracking_it(
        pane, repo, remote, tmp_path):
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", str(remote), str(other))
    _git(other, "config", "user.email", "o@example.com")
    _git(other, "config", "user.name", "Other")
    _git(other, "switch", "-q", "-c", "feature")
    _commit(other, "f.txt", "f\n", "feature")
    _git(other, "push", "-q", "origin", "feature")
    _git(repo, "fetch", "-q")
    pane.handle_key(ord("b"))
    _point(pane, "origin/feature")
    pane.handle_key(10)
    assert pane.status == "switched to origin/feature"
    assert pane.rows[pane.cursor].name == "feature"
    assert pane.rows[pane.cursor].upstream == "origin/feature"


def test_n_makes_a_branch_from_head(pane, repo):
    pane.handle_key(ord("n"))
    assert pane.status == "n makes a branch from the branches list (b)"
    pane.handle_key(ord("b"))
    pane.handle_key(ord("n"))
    assert pane._footer() == " new branch>  "
    _type(pane, "-evil")
    pane.handle_key(10)
    assert pane.status == "not a branch name git would take: -evil"
    pane.handle_key(ord("n"))
    pane.handle_key(10)
    assert pane.status == "no name: no branch made"
    pane.handle_key(ord("n"))
    _type(pane, "feature/x")
    pane.handle_key(10)
    assert pane.status == "made feature/x from HEAD, and switched to it"
    assert _git(repo, "branch", "--show-current").stdout == "feature/x\n"
    assert pane.rows[pane.cursor].name == "feature/x"


def test_F8_deletes_a_merged_branch_after_asking(pane, repo):
    _git(repo, "branch", "done")
    pane.handle_key(ord("b"))
    _point(pane, "done")
    pane.handle_key(curses.KEY_F8)
    assert "Delete branch done?" in pane._footer()
    pane.handle_key(ord("n"))
    assert "done" in _git(repo, "branch").stdout
    pane.handle_key(curses.KEY_DC)
    pane.handle_key(10)
    assert pane.status == "deleted branch done"
    assert "done" not in _git(repo, "branch").stdout


def test_an_unmerged_branch_is_never_forced(pane, repo):
    _git(repo, "switch", "-q", "-c", "wip")
    _commit(repo, "w.txt", "w\n", "unmerged work")
    _git(repo, "switch", "-q", "main")
    pane.handle_key(ord("b"))
    _point(pane, "wip")
    pane.handle_key(curses.KEY_F8)
    pane.handle_key(10)
    assert pane.status == ("wip is not merged, so it was not deleted (this "
                           "pane never forces it)")
    assert "wip" in _git(repo, "branch").stdout


def test_F8_refuses_the_current_and_remote_branches(pane, repo, remote):
    pane.handle_key(ord("b"))
    _point(pane, "* main")
    pane.handle_key(curses.KEY_F8)
    assert pane.status == "you cannot delete the branch you are on"
    pane.cursor = next(i for i, row in enumerate(pane.rows) if row.remote)
    pane.handle_key(curses.KEY_F8)
    assert pane.status == ("a remote branch goes with a push: :push origin "
                           "--delete main")


def test_another_branch_deletion_failure_is_said(pane, repo, monkeypatch):
    _git(repo, "branch", "x")
    pane.handle_key(ord("b"))
    _point(pane, "  x")
    real = git_status._git

    def refuse(argv, cwd, timeout=None):
        if argv[:2] == ["branch", "-d"]:
            return 1, "", "error: something odd\n"
        return real(argv, cwd)

    monkeypatch.setattr(git_status, "_git", refuse)
    pane.handle_key(curses.KEY_F8)
    pane.handle_key(10)
    assert pane.status == "error: something odd"
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None:
                        (1, "", "") if argv[:2] == ["branch", "-d"]
                        else real(argv, cwd))
    pane.handle_key(curses.KEY_F8)
    pane.handle_key(10)
    assert pane.status == "git branch exited 1"


def test_m_merges_the_branch_under_the_cursor(pane, repo, reloads):
    _git(repo, "switch", "-q", "-c", "side")
    _commit(repo, "s.txt", "s\n", "side work")
    _git(repo, "switch", "-q", "main")
    pane.handle_key(ord("m"))
    assert pane.status == "m merges from the branches list (b)"
    pane.handle_key(ord("b"))
    _point(pane, "* main")
    pane.handle_key(ord("m"))
    assert pane.status == "that is the branch you are on"
    _point(pane, "side")
    pane.handle_key(ord("m"))
    assert "Merge side into main?" in pane._footer()
    pane.handle_key(10)
    _settle(pane)
    assert pane.status.startswith("merged side:")
    assert (repo / "s.txt").exists() and reloads


def test_a_merge_that_stops_on_conflicts_shows_them(pane, repo):
    _commit(repo, "f.txt", "base\n", "base")
    _git(repo, "switch", "-q", "-c", "side")
    _commit(repo, "f.txt", "side\n", "side")
    _git(repo, "switch", "-q", "main")
    _commit(repo, "f.txt", "main\n", "main")
    pane.handle_key(ord("b"))
    _point(pane, "side")
    pane.handle_key(ord("m"))
    pane.handle_key(10)
    _settle(pane)
    assert pane.status.startswith("merge of side stopped:")
    assert "CONFLICT" in pane.status
    assert pane.view == "changes"
    assert _rows(pane)[:2] == [" Conflicted (1)", "   UU f.txt"]
    assert dict(pane.header)["In progress"].startswith("merge")


def test_branch_keys_want_a_branch(app, tmp_path):
    _, plugin = _fresh(app, tmp_path)
    plugin.handle_key(ord("b"))
    assert plugin.rows == []
    assert "no branches yet" in _paint(plugin)[2]
    plugin.handle_key(ord("m"))
    assert plugin.status == "that works on a branch: b lists them"


def test_a_branch_listing_that_fails_is_said(pane, monkeypatch):
    real = git_status._git
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None:
                        (1, "", "fatal: bad\n") if argv[0] == "for-each-ref"
                        else real(argv, cwd))
    pane.handle_key(ord("b"))
    assert pane.rows == []
    assert pane.status == "could not list the branches: fatal: bad"


# -- the log ---------------------------------------------------------------------------

def _history(repo):
    _commit(repo, "b.txt", "b\n", "second")
    _git(repo, "switch", "-q", "-c", "side")
    _commit(repo, "s.txt", "s\n", "on the side")
    _git(repo, "switch", "-q", "main")
    _commit(repo, "m.txt", "m\n", "on main")
    _git(repo, "merge", "-q", "--no-edit", "side")
    _git(repo, "mv", "b.txt", "renamed.txt")
    _git(repo, "commit", "-qm", "rename")


def test_l_lists_the_commits_with_the_graph(pane, repo):
    _history(repo)
    pane.handle_key(ord("l"))
    assert pane.view == "log"
    subjects = [row.subject for row in pane.rows if row.sha]
    assert subjects[0] == "rename" and subjects[-1] == "first commit"
    assert set(subjects) == {"rename", "Merge branch 'side'", "on main",
                             "on the side", "second", "first commit"}
    assert any(not row.sha for row in pane.rows)    # the graph's own lines
    lines = _paint(pane, rows=16, cols=100)
    assert "COMMIT" in lines[1] and "SUBJECT" in lines[1]
    assert "rename" in lines[2] and "Tester" in lines[2]
    assert any(line.startswith("|\\") for line in lines)


def test_enter_opens_a_commit_and_its_files(pane, repo):
    _history(repo)
    pane.handle_key(ord("l"))
    pane.handle_key(10)                  # the rename
    assert pane.view == "commit"
    assert pane.detail.message[0].startswith("commit ")
    assert pane.detail.message[-1] == "rename"
    assert _rows(pane) == ["   R  renamed.txt <- b.txt"]
    assert pane._caption().endswith(f" @ {pane.detail.commit.short} ")
    lines = _paint(pane, rows=14, cols=80)
    assert "Author: Tester" in lines[2]
    assert lines[6].startswith(" Files changed (1)")
    assert "renamed.txt <- b.txt" in lines[7]
    pane.handle_key(10)
    assert pane.text.title.endswith("renamed.txt")
    assert any(line.startswith("rename from b.txt")
               for line in pane.text.lines)
    pane.handle_key(27)
    pane.handle_key(27)
    assert pane.view == "log" and pane.rows[pane.cursor].subject == "rename"
    pane.handle_key(27)
    assert pane.view == "changes"


def test_a_merge_commit_is_shown_against_its_first_parent(pane, repo):
    _history(repo)
    pane.handle_key(ord("l"))
    _point(pane, "Merge branch")
    pane.handle_key(10)
    assert _rows(pane) == ["   A  s.txt"]
    pane.handle_key(10)
    assert "+s" in pane.text.lines


def test_the_first_commit_is_shown_against_nothing(pane):
    pane.handle_key(ord("l"))
    pane.handle_key(curses.KEY_END)
    pane.handle_key(10)
    assert _rows(pane) == ["   A  a.txt"]
    pane.handle_key(10)
    assert "+one" in pane.text.lines


def test_a_commit_that_changed_nothing(pane, repo):
    _git(repo, "commit", "-q", "--allow-empty", "-m", "empty")
    pane.handle_key(ord("l"))
    pane.handle_key(10)
    assert pane.rows == [] and pane.status == "no files changed"
    pane.status = ""
    assert any("no files changed" in line for line in _paint(pane, rows=12))


def test_enter_on_a_line_of_the_graph(pane, repo):
    _history(repo)
    pane.handle_key(ord("l"))
    pane.cursor = next(i for i, row in enumerate(pane.rows) if not row.sha)
    pane.handle_key(10)
    assert pane.view == "log" and "line of the graph" in pane.status


def test_a_commit_that_cannot_be_read_is_said(pane, monkeypatch):
    pane.handle_key(ord("l"))
    real = git_status._git
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None:
                        (128, "", "fatal: bad object\n")
                        if argv[:2] == ["log", "-1"] else real(argv, cwd))
    pane.handle_key(10)
    assert pane.view == "log" and pane.status == "fatal: bad object"


def test_the_log_reads_more_at_its_end(ctx, repo, tmp_path):
    _config(tmp_path, "[plugin:git]\nlog = 2\n")
    for n in range(4):
        _commit(repo, "a.txt", f"{n}\n", f"c{n}")
    plugin = GitStatus(ctx)
    plugin.handle_key(ord("l"))
    assert [row.subject for row in plugin.rows] == ["c3", "c2"]
    plugin.handle_key(curses.KEY_DOWN)
    assert [row.subject for row in plugin.rows] == ["c3", "c2", "c1", "c0"]
    assert plugin.status == "read 4 commits"
    plugin.handle_key(curses.KEY_END)
    assert len(plugin.rows) == 5 and not plugin.log_more


def test_the_log_before_the_first_commit(app, tmp_path):
    _, plugin = _fresh(app, tmp_path)
    plugin.handle_key(ord("l"))
    assert plugin.rows == [] and plugin.log_why == "no commits yet"
    assert "no commits yet" in _paint(plugin)[2]


def test_a_log_that_fails_says_why(pane, monkeypatch):
    real = git_status._git
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None:
                        (128, "", "fatal: odd\n") if argv[:2] ==
                        ["log", "--graph"] else real(argv, cwd))
    pane.handle_key(ord("l"))
    assert pane.log_why == "fatal: odd"
    pane.log_why = ""
    assert "no commits" in _paint(pane)[2]


# -- the stash ---------------------------------------------------------------------------

def test_S_stashes_and_the_stash_list_shows_pops_and_drops(pane, repo):
    pane.handle_key(ord("S"))
    assert pane.status.startswith("nothing to stash")
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    pane.handle_key(ord("S"))
    assert pane.status == "stashed the working tree"
    assert (repo / "a.txt").read_text() == "one\n"
    (repo / "a.txt").write_text("three\n")
    pane.refresh()
    pane.handle_key(ord("S"))
    assert dict(pane.header)["Stash"] == "2 entries"
    pane.handle_key(ord("s"))
    assert [row.ref for row in pane.rows] == ["stash@{0}", "stash@{1}"]
    lines = _paint(pane, rows=10)
    assert "ENTRY" in lines[1] and "WIP on main" in lines[2]

    pane.handle_key(10)
    assert pane.text.title.startswith("stash@{0}")
    assert "+three" in pane.text.lines
    pane.handle_key(27)

    pane.handle_key(ord("p"))
    assert pane.status == "popped stash@{0}"
    assert (repo / "a.txt").read_text() == "three\n"
    assert [row.ref for row in pane.rows] == ["stash@{0}"]

    pane.handle_key(curses.KEY_F8)
    assert "Drop stash@{0} (WIP on main" in pane._footer()
    assert "cannot be got back" in pane._footer()
    pane.handle_key(27)
    assert len(pane.rows) == 1
    pane.handle_key(curses.KEY_F8)
    pane.handle_key(10)
    assert pane.status == "dropped stash@{0}" and pane.rows == []
    pane.status = ""
    assert "the stash is empty" in _paint(pane)[2]


def test_stash_keys_want_a_stash_entry(pane):
    pane.handle_key(ord("s"))
    pane.handle_key(ord("p"))
    assert pane.status == "that works on a stash entry: s lists them"
    pane.handle_key(curses.KEY_F8)
    assert pane.status.startswith("F8 deletes a branch")


def test_a_stash_list_that_fails_is_empty(pane, monkeypatch):
    real = git_status._git
    monkeypatch.setattr(git_status, "_git",
                        lambda argv, cwd, timeout=None:
                        (1, "", "") if argv[:2] == ["stash", "list"]
                        else real(argv, cwd))
    pane.handle_key(ord("s"))
    assert pane.rows == []


# -- the network --------------------------------------------------------------------------

def test_fetch_pull_and_push_against_a_real_remote(pane, repo, remote,
                                                   tmp_path, reloads):
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", str(remote), str(other))
    _git(other, "config", "user.email", "o@example.com")
    _git(other, "config", "user.name", "Other")
    _commit(other, "theirs.txt", "t\n", "theirs")
    _git(other, "push", "-q")

    pane.handle_key(ord("f"))
    assert pane._footer() == " fetching... "
    _settle(pane)
    assert pane.status.startswith("git fetch:")
    assert "1 behind" in dict(pane.header)["Branch"]

    pane.handle_key(ord("u"))
    _settle(pane)
    assert (repo / "theirs.txt").exists() and reloads

    _commit(repo, "mine.txt", "m\n", "mine")
    pane.refresh()
    pane.handle_key(ord("P"))
    _settle(pane)
    assert pane.status.startswith("git push:")
    assert _git(remote, "log", "-1", "--format=%s").stdout == "mine\n"


def test_the_first_push_of_a_branch_sets_its_upstream(pane, repo, remote):
    _git(repo, "switch", "-q", "-c", "topic")
    _commit(repo, "t.txt", "t\n", "topic")
    pane.refresh()
    pane.handle_key(ord("P"))
    _settle(pane)
    assert pane.status.startswith("git push: no upstream yet -- setting "
                                  "origin/topic;")
    assert "topic -> origin/topic" in dict(pane.header)["Branch"]


def test_push_with_nowhere_to_go_runs_nothing(pane):
    pane.handle_key(ord("P"))
    assert pane.task is None
    assert pane.status == "No remote is configured for this repository."


def test_a_network_failure_with_no_known_cause(pane, repo, tmp_path):
    _git(repo, "remote", "add", "origin", str(tmp_path / "nowhere"))
    pane.handle_key(ord("f"))
    _settle(pane)
    assert pane.status.startswith("git fetch failed:")
    assert pane.mode == "list"


def test_a_fetch_with_nothing_to_say(pane, repo, remote):
    pane.handle_key(ord("f"))
    _settle(pane)
    assert pane.status == "git fetch: done"


def _refusing_git(tmp_path, monkeypatch, message, always=False):
    """A git that fails every fetch, pull and push with ``message`` -- where
    it may not ask (the list's environment), or ``always``."""
    fake = tmp_path / "fakebin"
    fake.mkdir()
    real = subprocess.run(["sh", "-c", "command -v git"], capture_output=True,
                          text=True).stdout.strip()
    when = "true" if always else '[ "$GIT_TERMINAL_PROMPT" = 0 ]'
    (fake / "git").write_text(
        "#!/bin/sh\n"
        f"if {when}; then for a; do case $a in fetch|pull|push) "
        f"echo \"{message}\" >&2; exit 128;; esac; done; fi\n"
        f"exec {real} \"$@\"\n")
    (fake / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")


def test_a_push_that_wants_to_ask_is_offered_the_terminal(pane, repo, remote,
                                                          app, tmp_path,
                                                          monkeypatch):
    _refusing_git(tmp_path, monkeypatch,
                  "fatal: could not read Username for 'https://x'")
    # The terminal runs git as the user would: prompts allowed, whatever the
    # environment running the tests says.
    monkeypatch.delenv("GIT_TERMINAL_PROMPT", raising=False)
    _commit(repo, "b.txt", "b\n", "ahead")
    pane.refresh()
    pane.handle_key(ord("P"))
    _settle(pane)
    assert pane.mode == "confirm"
    assert "git push needs to ask something" in pane._footer()
    assert "credential" in app.message
    pane.handle_key(27)
    assert pane.status == "cancelled" and pane.term is None

    pane.handle_key(ord("P"))
    _settle(pane)
    pane.handle_key(10)
    term = pane.term
    assert isinstance(term, GitTerminal)
    assert term.argv == ["git", "push"] and term.cwd == str(repo)
    assert pane.poll_ms == term.poll_ms
    _settle(pane)
    assert pane.status == "push in the terminal: done"
    assert _git(remote, "log", "-1", "--format=%s").stdout == "ahead\n"


def test_a_network_command_that_runs_out_of_time(ctx, tmp_path, monkeypatch):
    _config(tmp_path, "[plugin:git]\ntimeout = 1\n")
    plugin = GitStatus(ctx)
    plugin.refresh()
    _hanging_git(tmp_path, monkeypatch)
    plugin.handle_key(ord("f"))
    _settle(plugin, tries=400)
    assert plugin.mode == "confirm"
    assert "gave up after 1s" in ctx.app.message
    plugin.handle_key(27)


def test_one_background_command_at_a_time(pane, repo, tmp_path):
    _git(repo, "remote", "add", "origin", str(tmp_path / "nowhere"))
    pane.handle_key(ord("f"))
    pane.handle_key(ord("u"))
    assert pane.status == "still fetching: wait for it to finish"
    pane.info["staged"] = 1
    pane.handle_key(ord("c"))
    assert pane.mode == "list" and pane.status.startswith("still fetching")
    _settle(pane)


def test_a_background_command_that_cannot_start(pane, monkeypatch):
    def refuse(*args, **kwargs):
        raise OSError(24, "Too many open files")

    monkeypatch.setattr(git_status, "Task", refuse)
    pane.handle_key(ord("f"))
    assert pane.status == "could not run git: Too many open files"


# -- the typed command line --------------------------------------------------------------

@pytest.mark.parametrize("line, argv", [
    ("log", ["log", "--oneline", "-n", "15"]),
    ("log 5", ["log", "--oneline", "-n", "5"]),
    ("log --stat -1", ["log", "--stat", "-1"]),
    ("add .", ["add", "."]),
    ("commit fix it's quoting", ["commit", "-m", "fix it's quoting"]),
    ("commit -m 'typed as git'", ["commit", "-m", "typed as git"]),
    ("unstage", ["restore", "--staged", "."]),
    ("unstage a.txt", ["restore", "--staged", "a.txt"]),
    ("pull", ["pull", "--no-edit"]),
    ("stash", ["stash", "push"]),
    ("stash -m keep", ["stash", "push", "-m", "keep"]),
    ("stash list", ["stash", "list"]),
    ("pop", ["stash", "pop"]),
    ("rev-parse --abbrev-ref HEAD", ["rev-parse", "--abbrev-ref", "HEAD"]),
    ("push origin main", ["push", "origin", "main"]),
])
def test_typed_lines_keep_the_old_verbs(pane, line, argv):
    assert pane._typed(line) == (argv, None)


@pytest.mark.parametrize("line, why", [
    ("", "type a git command"),
    ("log 0", "usage: log"),
    ("add", "usage: add <path>"),
    ("switch", "usage: switch <branch>"),
    ("commit", "usage: commit <message>"),
    ("show 'unbalanced", "cannot read that line"),
    ("push", "No remote"),
])
def test_typed_lines_that_cannot_run(pane, line, why):
    argv, said = pane._typed(line)
    assert argv is None and why in said


def test_colon_runs_a_typed_command_and_shows_its_output(pane, repo,
                                                         reloads):
    pane.handle_key(ord(":"))
    assert pane._footer() == " git>  "
    _type(pane, "log")
    pane.handle_key(10)
    _settle(pane)
    assert pane.text.title == "git log"
    assert any("first commit" in line for line in pane.text.lines)
    assert reloads
    pane.handle_key(27)

    pane.handle_key(ord(":"))
    _type(pane, "commit nothing staged here")
    pane.handle_key(10)
    _settle(pane)
    assert pane.text.lines[-1] == "(git exited 1)"
    pane.handle_key(27)

    pane.handle_key(ord(":"))
    _type(pane, "add a.txt")
    pane.handle_key(10)
    _settle(pane)
    assert pane.text.lines == ["(git add: nothing to show)"]


def test_a_typed_command_runs_where_the_other_pane_is(pane, repo):
    (repo / "sub").mkdir()
    (repo / "sub" / "x.txt").write_text("x\n")
    pane.ctx.other_panel.chdir(str(repo / "sub"))
    pane.tick()                          # it follows the other pane
    assert pane.cwd == str(repo / "sub") and pane.root == str(repo)
    pane.handle_key(ord(":"))
    _type(pane, "rev-parse --show-prefix")
    pane.handle_key(10)
    _settle(pane)
    assert pane.text.lines == ["sub/"]


def test_a_typed_push_says_it_sets_the_upstream(pane, repo, tmp_path):
    bare = tmp_path / "bare2"
    bare.mkdir()
    _git(bare, "init", "-q", "--bare", "-b", "main")
    _git(repo, "remote", "add", "origin", str(bare))
    pane.handle_key(ord(":"))
    _type(pane, "push")
    pane.handle_key(10)
    _settle(pane)
    assert pane.text.lines[0] == "no upstream yet -- setting origin/main"


def test_a_typed_command_that_cannot_run(pane):
    pane.handle_key(ord(":"))
    _type(pane, "add")
    pane.handle_key(10)
    assert pane.status == "usage: add <path>" and pane.task is None


def test_a_typed_command_that_wants_to_ask_is_offered_the_terminal(
        pane, repo, remote, tmp_path, monkeypatch):
    _refusing_git(tmp_path, monkeypatch, "Host key verification failed.",
                  always=True)
    pane.handle_key(ord(":"))
    _type(pane, "fetch origin")
    pane.handle_key(10)
    _settle(pane)
    assert pane.mode == "confirm" and pane.text is None
    pane.handle_key(ord("y"))
    assert pane.term.argv == ["git", "fetch", "origin"]
    assert pane.term.cwd == str(repo)
    term = pane.term
    for _ in range(500):
        pane.tick()
        if term.done:
            break
        time.sleep(0.01)
    assert term.exit_status == 128
    assert pane.term is term                # the failure stays until a key
    assert "Host key verification failed" in terminal_text(term.screen)
    pane.handle_key(ord("x"))
    assert pane.term is None
    assert pane.status == "fetch in the terminal failed (exit status 128)"


# -- the terminal ------------------------------------------------------------------------

def test_the_terminals_keys_and_wheel_reach_it(pane, app):
    pane._open_term(["sleep", "30"], "sleeping", "sleep")
    term = pane.term
    assert pane.handle_key(MENU_KEY) is True and term.menu
    pane.handle_key(9)                    # Ctrl-] Tab: the other pane
    assert app.active is app.right
    pane.wheel(3)
    lines = _paint(pane, rows=8, cols=40)
    assert "[sleeping]" in lines[0]
    pane.handle_key(MENU_KEY)
    assert pane.handle_key(ord("q")) is True
    assert pane.term is None
    assert pane.status == "sleep: the terminal closed"


def test_closing_the_plugin_closes_its_terminal(pane):
    pane._open_term(["sleep", "30"], "sleeping", "sleep")
    term = pane.term
    pane.on_exit()
    assert pane.term is None and term._fd is None


def test_a_terminal_that_cannot_start_says_so(pane, monkeypatch):
    import pty

    def refuse():
        raise OSError("out of ptys")

    monkeypatch.setattr(pty, "fork", refuse)
    pane._open_term(["git", "commit"], "git commit", "commit")
    assert pane.term is None
    assert pane.status == "could not start the terminal: out of ptys"


def test_poll_ms_is_none_with_no_terminal(pane):
    assert pane.poll_ms is None


# -- keys, help and closing --------------------------------------------------------------

def test_the_lists_are_a_key_apart(pane):
    for key, view in [(ord("2"), "branches"), (ord("3"), "log"),
                      (ord("4"), "stash"), (ord("1"), "changes"),
                      (ord("s"), "stash")]:
        pane.handle_key(key)
        assert pane.view == view
    assert pane.handle_key(curses.KEY_F10) is True
    assert pane.view == "changes"
    assert pane.handle_key(27) is False


def test_tab_and_the_mouse_go_to_the_application(pane):
    assert pane.handle_key(9) is None
    assert pane.handle_key(curses.KEY_MOUSE) is None


def test_the_cursor_moves(pane, repo):
    for n in range(30):
        (repo / f"f{n:02}.txt").write_text("x\n")
    pane.refresh()
    for key, cursor in [(curses.KEY_DOWN, 1), (curses.KEY_NPAGE, 11),
                        (curses.KEY_UP, 10), (curses.KEY_PPAGE, 0),
                        (curses.KEY_END, 30), (curses.KEY_HOME, 0)]:
        pane.handle_key(key)
        assert pane.cursor == cursor
    pane.wheel(-5)
    assert pane.cursor == 5
    pane.handle_key(ord("r"))
    assert pane.cursor == 5


def test_help_lists_the_keys(pane):
    pane.handle_key(ord("?"))
    assert pane.mode == "help"
    lines = _paint(pane, rows=24)
    assert "Keys" in lines[1]
    assert any("stage or unstage" in line for line in lines)
    assert "any key" in lines[-1]
    assert pane.handle_key(ord("x")) is True and pane.mode == "list"
    pane.handle_key(curses.KEY_F1)
    assert pane.handle_key(9) is None and pane.mode == "list"


# -- following the other pane, and the timer -------------------------------------------

def test_the_list_follows_the_other_pane(pane, app, tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    app.right.chdir(str(plain))
    pane.tick()
    assert "not a git repository" in pane.error
    other = tmp_path / "other"
    _init_repo(other)
    _commit(other, "o.txt", "o\n", "other's first")
    app.right.chdir(str(other))
    pane.tick()
    assert pane.root == str(other)
    assert "other's first" in dict(pane.header)["Last commit"]


def test_moving_to_another_repository_leaves_the_commit_view(pane, app,
                                                             tmp_path):
    pane.handle_key(ord("l"))
    pane.handle_key(10)
    assert pane.view == "commit"
    other = tmp_path / "other"
    _init_repo(other)
    _commit(other)
    app.right.chdir(str(other))
    pane.tick()
    assert pane.view == "log" and pane.detail is None


def test_the_timer_reads_the_repository_again(pane, repo):
    (repo / "new.txt").write_text("n\n")
    pane.tick()                           # too soon
    assert pane.rows == []
    pane._last_refresh -= 10
    pane.tick()
    assert _rows(pane) == [" Untracked (1)", "   ?? new.txt"]
    (repo / "other.txt").write_text("o\n")
    pane._cost = 4.0                      # a slow repository: less often
    pane._last_refresh -= 10
    pane.tick()
    assert len(pane.rows) == 2
    pane._cost = 4.0
    pane._last_refresh -= 20
    pane.tick()
    assert len(pane.rows) == 3


def test_the_timer_waits_while_a_prompt_or_text_is_open(pane, repo):
    (repo / "new.txt").write_text("n\n")
    pane._last_refresh -= 10
    pane.handle_key(ord(":"))
    pane.tick()
    assert pane.rows == []
    pane.handle_key(27)
    pane.text = Text("t", ["x"])
    pane.tick()
    assert pane.rows == []


# -- drawing -------------------------------------------------------------------------

def test_the_changes_draw_with_the_header_above_the_list(pane, repo):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    lines = _paint(pane, rows=12, cols=80)
    assert lines[0].startswith(" [git] changes: ")
    assert lines[1].strip().startswith("Branch")
    assert "main  (no upstream)" in lines[1]
    assert "Not staged (1)" in lines[4]
    assert "M  a.txt" in lines[5]
    assert "Space stage" in lines[-1]


def test_a_short_pane_gives_the_header_up_first(pane, repo):
    (repo / "a.txt").write_text("two\n")
    pane.refresh()
    lines = _paint(pane, rows=6, cols=40)
    assert "Branch" in lines[1]
    assert "Not staged" in lines[2] and "a.txt" in lines[3]
    lines = _paint(pane, rows=4, cols=40)
    assert "Not staged" in lines[1]


def test_long_names_are_cut_never_wrapped(pane, repo):
    long_name = "n" * 150 + ".txt"
    (repo / long_name).write_text("x\n")
    _git(repo, "branch", "b" * 60)
    pane.refresh()
    lines = _paint(pane, rows=10, cols=40)
    assert all(len(line) == 40 for line in lines)
    assert "~" in "".join(lines)
    pane.handle_key(ord("b"))
    lines = _paint(pane, rows=10, cols=40)
    assert lines[2].startswith("  bbbb") and "~" in lines[2]


def test_the_list_scrolls_to_keep_the_cursor_in_view(pane, repo):
    for n in range(40):
        (repo / f"f{n:02}.txt").write_text("x\n")
    pane.refresh()
    pane.handle_key(curses.KEY_END)
    lines = _paint(pane, rows=10, cols=60)
    assert "f39.txt" in lines[-2] and pane.scroll > 0
    pane.handle_key(curses.KEY_HOME)
    lines = _paint(pane, rows=10, cols=60)
    assert pane.scroll == 0 and "Untracked (40)" in lines[4]


def test_the_footer_names_a_command_still_running(pane, repo, tmp_path):
    _git(repo, "remote", "add", "origin", str(tmp_path / "nowhere"))
    pane.handle_key(ord("f"))
    pane.handle_key(curses.KEY_DOWN)      # a key clears the message
    assert pane._footer() == " fetching... "
    _settle(pane)


def test_a_tiny_pane_draws_nothing(pane):
    with_curses_screen(24, 62, lambda s: pane.draw(s, 0, 0, 2, 10))


def test_the_footer_says_what_is_going_on(pane):
    for view, words in [("branches", "Enter switch"),
                        ("log", "Enter open the commit"),
                        ("stash", "p pop"), ("changes", "Space stage")]:
        pane._show(view)
        assert words in pane._footer()
    pane.status = "a message"
    assert pane._footer() == " a message "


def test_the_whole_screen_draws_with_the_pane_open(repo, tmp_path,
                                                   monkeypatch):
    """Opened from the menu in a real App, on a real curses screen."""
    from meridian_commander.app import App

    from support import _ScriptedDialogs

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    (repo / "a.txt").write_text("two\n")
    _ScriptedDialogs(monkeypatch, menu=["Git"])

    def run(stdscr):
        app = App(stdscr, str(tmp_path), str(repo))
        app._plugin_mode()
        plugin = app.left.plugin
        assert isinstance(plugin, GitStatus)
        frames = []
        for key in [None, curses.KEY_DOWN, 10, 27, ord("b"), ord("l"),
                    ord("s"), 27]:
            if key is not None:
                assert app.handle_key(key) is not False
            app._tick_plugins()
            app.draw()
            frames.append("\n".join(stdscr.instr(row, 0).decode()
                                     for row in range(24)))
        app._close_plugin(app.left)
        return frames

    frames = with_curses_screen(24, 100, run)
    assert "[git] changes" in frames[0]
    assert "[git] diff a.txt" in frames[2]
    assert "[git] log" in frames[5]


# -- the plug-in menu ---------------------------------------------------------------

def test_discovery_lists_it_once_and_not_its_terminal():
    classes, errors = discover()
    names = [cls.name for cls in classes]
    assert names.count("Git") == 1
    assert GitTerminal not in classes and GitStatus in classes


def test_it_runs_on_keys_and_wants_the_timer():
    assert GitStatus.wants_timer is True
    assert GitStatus.uses_other_pane is True
    assert not hasattr(GitStatus, "process")
