# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""Built-in plugin: git for the other pane's repository, on keys.

Point the other pane at a git repository and the pane shows it as lists with
a cursor, and single keys act on the row under the cursor.  Four lists, one
key apart:

* **changes** (the default) -- a header with the branch, upstream, how far
  ahead or behind, the last commit, the stash and any half-finished merge or
  rebase, then every changed file in groups: conflicted, staged, not staged
  and untracked.  ``Space`` stages or unstages the file (on a group's
  heading, the whole group), ``a`` stages everything, ``Enter`` shows the
  file's diff, ``d`` discards its changes after asking, ``e`` edits it.
  ``c`` commits what is staged with a one-line message, ``C`` commits in the
  editor, in the pane's terminal, and ``A`` amends the last commit;
* **branches** (``b``) -- local and remote, with upstream and ahead/behind:
  ``Enter`` switches, ``n`` makes a new one from HEAD, ``m`` merges the one
  under the cursor into the current one, ``F8`` deletes one (asking first,
  and never forcing);
* **log** (``l``) -- the commits on this branch with the graph: ``Enter``
  opens one, with its message and the files it changed, each one's diff an
  ``Enter`` away;
* **stash** (``s``) -- ``Enter`` shows an entry, ``p`` pops it, ``F8`` drops
  it (asking first), and ``S``, anywhere, stashes the working tree.

Everywhere, ``f`` fetches, ``u`` pulls and ``P`` pushes, in the background so
the list stays usable, and ``:`` takes a typed git command for anything the
keys do not cover -- the verbs this plug-in took before it had keys
(``log 5``, ``add .``, ``commit a message``, ``unstage``, ``pop``) still mean
what they meant.  ``r`` reads the repository again; it is also read after
every action, on a timer, and whenever the other pane moves.

It runs this machine's ``git`` in the other pane's repository, so it only
works on a **local** pane.  Every command is an argv list, never a shell line,
and a path from the list only ever reaches git after ``--`` with pathspec
magic switched off, so no file name can be read as an option or a pattern.

Why nothing here waits for a prompt
-----------------------------------
git can stop dead waiting for a credential, a passphrase or a commit message
on a terminal it has not got.  Commands the list runs itself never ask: the
prompts are switched off (:func:`_env`), so git fails and says why instead,
and each runs under a time limit, so even a hang nothing anticipated ends in
a message rather than a dead pane.  When a push, pull or fetch fails because
it wanted to ask something, the pane offers to run the same command in its
own terminal -- the one ``t`` opens -- where git can ask and be answered, and
the list comes back when it ends.

Configure it in ``config.ini``::

    [plugin:git]
    # seconds between automatic refreshes
    refresh = 5
    # seconds a push, pull, fetch, commit or typed command may take
    timeout = 120
    # commits the log lists before it reads more
    log = 200
"""

from __future__ import annotations

import curses
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time

from .. import theme
from ..config import plugin_settings
from ..plugin_api import PanePlugin
from ..util import truncate, typed_char
from .containers import EngineTerminal

DEFAULTS = {
    "refresh": 5,      # seconds between automatic refreshes
    "timeout": 120,    # seconds a background command may take
    "log": 200,        # commits read into the log at a time
}

#: Seconds a background command may run before it is killed, unless the
#: configuration says otherwise.  Generous: a big first push over a slow link
#: is slow but not stuck, and the point of the limit is only that the pane
#: always comes back.
NETWORK_TIMEOUT = DEFAULTS["timeout"]
#: Seconds a read of the repository -- status, log, a diff -- may take.
READ_SECONDS = 30
#: Commits ``:log`` lists with no count, as the typed ``log`` always did.
DEFAULT_LOG = 15
#: Lines of output or diff kept for the viewer; the rest is counted.
MAX_TEXT_LINES = 20000

#: The verbs that talk to a remote.
NETWORK = frozenset({"fetch", "pull", "push"})

#: ``.git`` entries that mean an operation is half-finished, and what to call
#: it.  Checked in this order: a rebase that hit a conflict has MERGE_HEAD as
#: well, and "rebase" is the more useful of the two answers.
IN_PROGRESS = (
    ("rebase-merge", "rebase"),
    ("rebase-apply", "rebase"),
    ("CHERRY_PICK_HEAD", "cherry-pick"),
    ("REVERT_HEAD", "revert"),
    ("MERGE_HEAD", "merge"),
    ("BISECT_LOG", "bisect"),
)

#: The groups of the changes list, in the order they are shown.
GROUPS = (
    ("conflicted", "Conflicted"),
    ("staged", "Staged"),
    ("unstaged", "Not staged"),
    ("untracked", "Untracked"),
)

#: The lists, in the order the digit keys name them, and their captions.
VIEWS = ("changes", "branches", "log", "stash")
VIEW_TITLES = {"changes": "changes", "branches": "branches", "log": "log",
               "stash": "stash", "commit": "commit"}

#: A stash entry as ``stash list`` names it; only such a name is passed back.
STASH_REF = re.compile(r"stash@\{[0-9]+\}\Z")

#: The stash subcommands, so ``:stash list`` is not read as ``stash push
#: list`` -- a bare ``stash`` with anything else still pushes, as it did.
STASH_VERBS = frozenset({"list", "show", "pop", "apply", "drop", "clear",
                         "push", "save", "branch", "create", "store"})

#: What ``for-each-ref`` is asked for, NUL-separated so no subject can be
#: mistaken for a field.
BRANCH_FORMAT = "%00".join((
    "%(HEAD)", "%(refname)", "%(refname:short)", "%(upstream:short)",
    "%(upstream:track,nobracket)", "%(committerdate:relative)", "%(subject)"))
#: What ``log --graph`` is asked for: the graph comes before the first NUL.
LOG_FORMAT = "%x00%H%x00%h%x00%P%x00%an%x00%cr%x00%s"
STASH_FORMAT = "%gd%x00%cr%x00%gs"

#: Control characters and lone surrogates (a file name that is not UTF-8):
#: shown as "?", so one name can never break a line of the pane.
_UNPRINTABLE = re.compile("[\x00-\x1f\x7f\ud800-\udfff]")

#: What each question asked first does on a yes.
CONFIRMED = {"discard": "_discard", "delete-file": "_delete_file",
             "branch-delete": "_delete_branch", "merge": "_merge",
             "drop": "_drop", "term": "_retry_in_terminal"}

#: The keys, for ``?`` and F1.
HELP = (
    ("b l s", "branches / log / stash; Esc or 1 back to the changes"),
    ("1-4", "changes, branches, log, stash"),
    ("Enter", "changes: the diff; branches: switch; log: open the"),
    ("", "commit; stash: show the entry"),
    ("Space", "stage or unstage the file (or the whole group)"),
    ("a", "stage everything"),
    ("d", "discard the file's changes (asks first)"),
    ("e", "edit the file"),
    ("c / C", "commit the staged changes: a message here / the editor"),
    ("A", "amend the last commit"),
    ("n / m", "branches: new branch from HEAD / merge into this one"),
    ("p", "stash: pop the entry"),
    ("S", "stash the working tree"),
    ("F8, Del", "delete the branch, or drop the stash entry (asks)"),
    ("f u P", "fetch / pull / push, in the background"),
    (":", "type a git command (without 'git')"),
    ("r", "read the repository again"),
    ("Tab", "the other pane"),
    ("Esc", "back, and from the changes: close"),
)


def printable(text: str) -> str:
    """``text`` with control characters and undecodable bytes as ``?``."""
    return _UNPRINTABLE.sub("?", text)


# -- the rows ----------------------------------------------------------------------

class Change:
    """One entry of ``status --porcelain=v2``.

    ``kind`` is the entry's own letter: ``1`` an ordinary change, ``2`` a
    rename or copy (``orig`` is the name it had), ``u`` a conflict, ``?``
    untracked.  ``xy`` is the index and working-tree state, ``.`` for none.
    """

    __slots__ = ("kind", "xy", "path", "orig")

    def __init__(self, kind: str, xy: str, path: str, orig: str = "") -> None:
        self.kind = kind
        self.xy = xy
        self.path = path
        self.orig = orig


class GroupRow:
    """A group's heading in the changes list: the row ``Space`` stages the
    whole group from."""

    __slots__ = ("group", "count")

    def __init__(self, group: str, count: int) -> None:
        self.group = group
        self.count = count

    @property
    def key(self) -> str:
        return self.group


class FileRow:
    """A changed file, in one group.  A file staged and changed again is in
    two groups, one row each, and ``Space`` on each does that row's half."""

    __slots__ = ("group", "change")

    def __init__(self, group: str, change: Change) -> None:
        self.group = group
        self.change = change

    @property
    def key(self) -> str:
        return f"{self.group}\0{self.change.path}"

    @property
    def path(self) -> str:
        return self.change.path

    @property
    def state(self) -> str:
        """The letter that matters for this row's group."""
        xy = self.change.xy
        if self.group == "staged":
            return xy[0]
        if self.group == "unstaged":
            return xy[1]
        return xy

    @property
    def paths(self) -> list[str]:
        """The names to hand git: a rename is undone by both."""
        change = self.change
        return [change.path, change.orig] if change.orig else [change.path]


class Branch:
    """A local or remote-tracking branch, as ``for-each-ref`` lists it."""

    __slots__ = ("ref", "name", "remote", "current", "upstream", "ahead",
                 "behind", "gone", "age", "subject")

    def __init__(self, ref: str, name: str, remote: bool, current: bool,
                 upstream: str, track: str, age: str, subject: str) -> None:
        self.ref = ref
        self.name = name
        self.remote = remote
        self.current = current
        self.upstream = upstream
        self.ahead, self.behind, self.gone = _track(track)
        self.age = age
        self.subject = subject

    @property
    def key(self) -> str:
        return self.ref

    @property
    def state(self) -> str:
        """``+2 -1``, ``=``, ``gone`` or "" (no upstream)."""
        if self.gone:
            return "gone"
        if not self.upstream:
            return ""
        bits = []
        if self.ahead:
            bits.append(f"+{self.ahead}")
        if self.behind:
            bits.append(f"-{self.behind}")
        return " ".join(bits) or "="


class Commit:
    """A line of ``log --graph``: a commit, or (with no ``sha``) a line that
    is only graph."""

    __slots__ = ("graph", "sha", "short", "parents", "author", "age",
                 "subject", "index")

    def __init__(self, graph: str, sha: str = "", short: str = "",
                 parents: tuple[str, ...] = (), author: str = "",
                 age: str = "", subject: str = "", index: int = 0) -> None:
        self.graph = graph
        self.sha = sha
        self.short = short
        self.parents = parents
        self.author = author
        self.age = age
        self.subject = subject
        self.index = index

    @property
    def key(self) -> str:
        return self.sha or f"~{self.index}"


class Stash:
    """A stash entry."""

    __slots__ = ("ref", "age", "message")

    def __init__(self, ref: str, age: str, message: str) -> None:
        self.ref = ref
        self.age = age
        self.message = message

    @property
    def key(self) -> str:
        return self.ref


class CommitFile:
    """A file a commit changed: its status letter(s), name and old name."""

    __slots__ = ("status", "path", "orig")

    def __init__(self, status: str, path: str, orig: str = "") -> None:
        self.status = status
        self.path = path
        self.orig = orig

    @property
    def key(self) -> str:
        return self.path


class Detail:
    """The commit open in the commit view."""

    def __init__(self, commit: Commit, message: list[str],
                 files: list[CommitFile]) -> None:
        self.commit = commit
        self.message = message
        self.files = files


class Text:
    """Output or a diff, shown over the list until ``Esc``."""

    def __init__(self, title: str, lines: list[str]) -> None:
        self.title = title
        if len(lines) > MAX_TEXT_LINES:
            more = len(lines) - MAX_TEXT_LINES
            lines = lines[:MAX_TEXT_LINES] + [f"... {more} more lines not "
                                              f"shown"]
        self.lines = [printable(line.expandtabs(8)) for line in lines]
        self.top = 0
        self.left = 0


# -- parsing --------------------------------------------------------------------

def parse_status(text: str) -> dict:
    """Branch, counts and changes from ``status --porcelain=v2 --branch -z``.

    ``-z`` because it is the form that survives every file name: entries end
    in NUL rather than newline, names are never quoted, and a rename's old
    name comes as an entry of its own rather than after a tab a name could
    also contain.
    """
    info: dict = {"head": "", "upstream": "", "ahead": 0, "behind": 0,
                  "initial": False, "detached": False, "staged": 0,
                  "modified": 0, "untracked": 0, "conflicts": 0,
                  "changes": []}
    fields = text.split("\0")
    index = 0
    while index < len(fields):
        line = fields[index]
        index += 1
        if line.startswith("# branch.oid "):
            info["initial"] = line[13:].strip() == "(initial)"
        elif line.startswith("# branch.head "):
            head = line[14:].strip()
            info["detached"] = head == "(detached)"
            info["head"] = "" if info["detached"] else head
        elif line.startswith("# branch.upstream "):
            info["upstream"] = line[18:].strip()
        elif line.startswith("# branch.ab "):
            for field in line[12:].split():
                if field.startswith("+"):
                    info["ahead"] = int(field[1:])
                elif field.startswith("-"):
                    info["behind"] = int(field[1:])
        elif line[:2] in ("1 ", "2 "):
            # "1 XY sub mH mI mW hH hI path"; a rename ("2") has a score
            # before the path, and its old name is the next entry.
            parts = line.split(" ", 9 if line[0] == "2" else 8)
            if len(parts) < (10 if line[0] == "2" else 9):
                continue
            orig = ""
            if line[0] == "2":
                orig = fields[index] if index < len(fields) else ""
                index += 1
            change = Change(line[0], parts[1], parts[-1], orig)
            info["staged"] += change.xy[0] != "."
            info["modified"] += change.xy[1] != "."
            info["changes"].append(change)
        elif line.startswith("u "):
            parts = line.split(" ", 10)
            if len(parts) == 11:
                info["conflicts"] += 1
                info["changes"].append(Change("u", parts[1], parts[10]))
        elif line.startswith("? "):
            info["untracked"] += 1
            info["changes"].append(Change("?", "??", line[2:]))
        # "! " (ignored) is never asked for, and anything a later git adds
        # is skipped rather than misread.
    return info


def group_changes(changes: list[Change]) -> dict[str, list[FileRow]]:
    """The changes, by the group each half of them belongs to."""
    groups: dict[str, list[FileRow]] = {name: [] for name, _ in GROUPS}
    for change in changes:
        if change.kind == "u":
            groups["conflicted"].append(FileRow("conflicted", change))
        elif change.kind == "?":
            groups["untracked"].append(FileRow("untracked", change))
        else:
            if change.xy[0] != ".":
                groups["staged"].append(FileRow("staged", change))
            if change.xy[1] != ".":
                groups["unstaged"].append(FileRow("unstaged", change))
    for rows in groups.values():
        rows.sort(key=lambda row: row.path)
    return groups


def _track(text: str) -> tuple[int, int, bool]:
    """``(ahead, behind, gone)`` from ``%(upstream:track,nobracket)``."""
    if text.strip() == "gone":
        return 0, 0, True
    ahead = behind = 0
    for part in text.split(","):
        words = part.split()
        if len(words) == 2 and words[1].isdigit():
            if words[0] == "ahead":
                ahead = int(words[1])
            elif words[0] == "behind":
                behind = int(words[1])
    return ahead, behind, False


def parse_branches(text: str) -> list[Branch]:
    """Parse ``for-each-ref --format=BRANCH_FORMAT``: local branches, then
    remote ones, without the remotes' ``HEAD`` pointers."""
    found = []
    for line in text.split("\n"):
        parts = line.split("\0")
        if len(parts) != 7:
            continue
        head, ref, name, upstream, track, age, subject = parts
        if ref.startswith("refs/heads/"):
            remote = False
        elif ref.startswith("refs/remotes/") and not ref.endswith("/HEAD"):
            remote = True
        else:
            continue
        found.append(Branch(ref, name, remote, head == "*", upstream, track,
                            age, subject))
    return found


def parse_log(text: str) -> list[Commit]:
    """Parse ``log --graph --format=LOG_FORMAT``.

    Split on newline alone: ``splitlines`` also splits on characters a
    commit subject can contain, and would cut the commit in two.
    """
    rows: list[Commit] = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        graph, sep, rest = line.partition("\0")
        if not sep:
            rows.append(Commit(graph.rstrip(), index=len(rows)))
            continue
        fields = rest.split("\0")
        if len(fields) != 6:
            continue
        sha, short, parents, author, age, subject = fields
        rows.append(Commit(graph, sha, short, tuple(parents.split()), author,
                           age, subject, len(rows)))
    return rows


def parse_stashes(text: str) -> list[Stash]:
    """Parse ``stash list --format=STASH_FORMAT``."""
    found = []
    for line in text.split("\n"):
        parts = line.split("\0")
        if len(parts) == 3 and STASH_REF.match(parts[0]):
            found.append(Stash(*parts))
    return found


def parse_name_status(text: str) -> list[CommitFile]:
    """Parse ``diff-tree --name-status -z``: a rename or copy is followed by
    its old name, then its new one."""
    fields = text.split("\0")
    found = []
    index = 0
    while index < len(fields):
        status = fields[index]
        index += 1
        if not status:
            continue
        if status[0] in "RC":
            if index + 1 >= len(fields):
                break
            orig, path = fields[index], fields[index + 1]
            index += 2
            found.append(CommitFile(status, path, orig))
        elif index < len(fields):
            found.append(CommitFile(status, fields[index]))
            index += 1
    return found


# -- running git ------------------------------------------------------------------

def _env() -> dict:
    """The environment git is run in: one that can never stop and ask.

    Every one of these turns a question git might put to a terminal into an
    error it reports instead.  The list has no way to answer a password
    prompt, so a prompt means a pane wedged until the time limit; the pane's
    terminal, which can answer one, runs git in the ordinary environment.
    """
    env = dict(os.environ)
    # No username/password prompt on the terminal.
    env["GIT_TERMINAL_PROMPT"] = "0"
    # No graphical askpass helper either, on any platform.
    env["GIT_ASKPASS"] = ""
    env["SSH_ASKPASS_REQUIRE"] = "never"
    # No editor for a merge or commit message.  ``true`` exits 0 having
    # written nothing, which git reads as "the message is fine as it is".
    env["GIT_EDITOR"] = "true"
    # BatchMode stops ssh asking for a key passphrase or about an unknown
    # host key.  setdefault: a user who has set GIT_SSH_COMMAND themselves
    # has said how ssh should run, and that is not ours to overrule.
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    return env


def _verb(argv: list[str]) -> str:
    """The git command in ``argv``: its first word that is not an option."""
    return next((word for word in argv if not word.startswith("-")), "git")


def _gave_up(argv: list[str], seconds: float) -> str:
    verb = _verb(argv)
    text = f"git {verb} gave up after {seconds:g}s"
    if verb in NETWORK:
        text += " -- the remote did not answer"
    return text


def _git(argv, cwd, timeout: float | None = READ_SECONDS):
    """Run ``git argv`` in ``cwd``; ``(rc, stdout, stderr)`` or ``(None, '', why)``.

    Decoded with ``surrogateescape``, so a file name that is not UTF-8 comes
    back as the same bytes when it is handed to git again.
    """
    try:
        done = subprocess.run(["git"] + argv, cwd=cwd, capture_output=True,
                              encoding="utf-8", errors="surrogateescape",
                              env=_env(), timeout=timeout,
                              stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return None, "", "git not found"
    except subprocess.TimeoutExpired:
        return None, "", _gave_up(argv, timeout or 0)
    except OSError as exc:
        return None, "", str(exc)
    return done.returncode, done.stdout, done.stderr


def _network_hint(err: str) -> str:
    """A line of advice for the network failures that have a known cause."""
    low = err.lower()
    if "could not read username" in low or "terminal prompts disabled" in low:
        return ("(this repository wants a typed credential -- the pane's "
                "terminal can ask for it)")
    if "permission denied (publickey)" in low or "batch mode" in low:
        return ("(ssh could not authenticate without asking -- start an "
                "ssh-agent and add your key, or answer in the terminal)")
    if "host key verification failed" in low:
        return ("(the host is not in known_hosts -- the terminal can ask "
                "whether to trust it)")
    return ""


def _said(out: str, err: str) -> str:
    """What git said, on one line: its lines joined, hints left out."""
    lines = [line.strip() for line in (err + "\n" + out).split("\n")]
    return " ".join(line for line in lines
                    if line and not line.startswith("hint:"))


class Task:
    """A git command running in the background: the list goes on being drawn
    and used while it runs, and :meth:`poll` says when it has finished.

    Copied in shape from the Containers plug-in's, with two differences: it
    runs in the repository with the prompt-free environment, and what git
    prints goes to temporary files rather than pipes, so a command with a
    lot to say (a typed ``log``) cannot fill a pipe nobody is reading and
    stall until the time limit.
    """

    def __init__(self, argv: list[str], cwd: str, seconds: float, what: str,
                 done) -> None:
        self.argv = argv
        self.what = what               # "pushing main", for the footer
        self.done = done               # called with (returncode, out, err)
        self.seconds = seconds
        self.deadline = time.monotonic() + seconds
        self._out = tempfile.TemporaryFile()
        self._err = tempfile.TemporaryFile()
        try:
            self.proc = subprocess.Popen(
                ["git"] + argv, cwd=cwd, env=_env(),
                stdin=subprocess.DEVNULL, stdout=self._out, stderr=self._err)
        except OSError:
            self._close()
            raise

    def poll(self) -> bool:
        """Whether it has finished; if so, ``done`` has been called."""
        if self.proc.poll() is None:
            if time.monotonic() < self.deadline:
                return False
            self.proc.kill()
            self.proc.wait()
            self._close()
            self.done(None, "", _gave_up(self.argv, self.seconds))
            return True
        out, err = self._read(self._out), self._read(self._err)
        self._close()
        self.done(self.proc.returncode, out, err)
        return True

    @staticmethod
    def _read(handle) -> str:
        handle.seek(0)
        return handle.read().decode("utf-8", "replace")

    def _close(self) -> None:
        self._out.close()
        self._err.close()


class GitTerminal(EngineTerminal):
    """git in the pane's terminal, in the repository, with the ordinary
    environment: the place a credential, a passphrase or a commit message
    can be typed.  A clean exit brings the list back; a failure stays on the
    screen until a key, so git's reason can be read."""

    name = ""          # not a plug-in of its own
    description = ""

    def __init__(self, ctx, argv: list[str], title: str, cwd: str) -> None:
        self.cwd = cwd
        super().__init__(ctx, argv, title)

    def _launch(self) -> None:
        self._start_local(self.cwd, self.argv)


# -- reading the repository ------------------------------------------------------

def _read_status(cwd: str):
    """``(info, '')`` from ``status --porcelain=v2``, or ``(None, why)``.

    Porcelain v2 rather than the short format because it is the one designed
    to be read by a program: the branch, its upstream and the ahead/behind
    counts arrive as their own labelled lines instead of having to be picked
    back out of a ``## main...origin/main [ahead 2]`` header.
    """
    rc, out, err = _git(["status", "--porcelain=v2", "--branch", "-z"], cwd)
    if rc is None:
        return None, f"Could not run git: {err}"
    if rc != 0:
        first = err.strip().splitlines()
        return None, (first[0] if first else f"git exited {rc}")
    return parse_status(out), ""


def _branch_text(info: dict) -> str:
    """The branch line: where HEAD is, and how it stands against upstream."""
    if info["detached"]:
        return "(detached HEAD)"
    head = info["head"] or "(unknown)"
    if info["initial"]:
        return f"{head}  (no commits yet)"
    if not info["upstream"]:
        return f"{head}  (no upstream)"
    text = f"{head} -> {info['upstream']}"
    if info["ahead"] and info["behind"]:
        return (f"{text}  diverged: {info['ahead']} ahead, "
                f"{info['behind']} behind")
    if info["ahead"]:
        return f"{text}  {info['ahead']} ahead"
    if info["behind"]:
        return f"{text}  {info['behind']} behind"
    return f"{text}  up to date"


def _tree_text(info: dict) -> str:
    """"clean", or what is staged, changed, untracked and conflicted."""
    bits = []
    for count, label in ((info["conflicts"], "conflicted"),
                         (info["staged"], "staged"),
                         (info["modified"], "modified"),
                         (info["untracked"], "untracked")):
        if count:
            bits.append(f"{count} {label}")
    return ", ".join(bits) if bits else "clean"


def _last_commit(cwd: str) -> str:
    """``sha  when  subject`` for HEAD, or "" when there is no commit yet."""
    rc, out, _ = _git(["log", "-1", "--format=%h%x00%cr%x00%s"], cwd)
    if rc != 0:
        return ""
    parts = out.strip().split("\0")
    if len(parts) != 3:
        return ""
    sha, when, subject = parts
    return f"{sha}  {when}  {subject}"


def _remote_url(cwd: str) -> str:
    """The push URL of ``origin`` (or of the only remote), or "".

    Named rather than assumed: a pane that says it is about to push should
    say where to, and "origin" alone does not answer that.
    """
    rc, out, _ = _git(["remote"], cwd)
    if rc != 0:
        return ""
    remotes = out.split()
    if not remotes:
        return ""
    name = "origin" if "origin" in remotes else remotes[0]
    rc, out, _ = _git(["remote", "get-url", "--push", name], cwd)
    if rc != 0 or not out.strip():
        return ""
    return f"{name}  {out.strip()}"


def _stash_count(cwd: str) -> int:
    rc, out, _ = _git(["stash", "list"], cwd)
    if rc != 0:
        return 0
    return len([line for line in out.splitlines() if line.strip()])


def _in_progress(git_dir: str) -> str:
    """"merge", "rebase", ... when one is half-finished, else "".

    The state a user most needs the pane to volunteer: a conflicted merge
    looks like an ordinary dirty tree in a file listing, and every command
    behaves oddly until it is finished or abandoned.
    """
    if not git_dir:
        return ""
    for entry, label in IN_PROGRESS:
        if os.path.exists(os.path.join(git_dir, entry)):
            return label
    return ""


def _push_argv(cwd: str, args: list[str]):
    """``(argv, note)`` for ``push``, or ``(None, message)`` to refuse.

    A branch with no upstream is the ordinary state of a branch pushed for
    the first time, and plain ``git push`` answers it with an instruction to
    type a longer command.  The longer command is the only thing that was
    ever going to happen next, so the plug-in runs it -- and says so,
    because setting an upstream is a change to the repository's
    configuration and should not be silent.
    """
    if args:
        return ["push"] + args, None
    info, why = _read_status(cwd)
    if info is None:
        return None, why
    if info["upstream"]:
        return ["push"], None
    if info["detached"]:
        return None, "HEAD is detached -- switch to a branch before pushing."
    rc, out, _ = _git(["remote"], cwd)
    remotes = out.split() if rc == 0 else []
    if not remotes:
        return None, "No remote is configured for this repository."
    if len(remotes) > 1 and "origin" not in remotes:
        return None, ("Several remotes and no 'origin' -- say which: "
                      f":push {remotes[0]} {info['head']}")
    remote = "origin" if "origin" in remotes else remotes[0]
    head = info["head"]
    return (["push", "--set-upstream", remote, head],
            f"no upstream yet -- setting {remote}/{head}")


# -- the plug-in ----------------------------------------------------------------

class GitStatus(PanePlugin):
    name = "Git"
    description = "Stage, diff, commit, branch, stash, push and pull, on keys"
    wants_timer = True     # auto-refresh, background commands, the terminal

    def on_start(self) -> None:
        if shutil.which("git") is None:
            raise RuntimeError("git was not found on this machine's PATH. "
                               "Install it to use the Git plug-in.")
        self.cfg = plugin_settings("git", DEFAULTS)
        self.view = "changes"          # changes, branches, log, stash, commit
        self.rows: list = []
        self.cursor = 0
        self.scroll = 0
        #: "list", "confirm", "prompt" or "help".
        self.mode = "list"
        self.prompt_kind = ""          # commit, amend, branch or command
        self.entry = ""                # what is being typed at a prompt
        self.amend_from = ""           # the subject an amend prompt began with
        self.pending: tuple | None = None    # (verb, subject) to confirm
        self.status = ""
        self.error = ""                # why there is nothing to list
        self.cwd = ""                  # the other pane's directory, as read
        self.root = ""                 # the repository's top level
        self.info: dict | None = None
        self.header: list[tuple[str, str]] = []
        self.branches: list[Branch] = []
        self.commits: list[Commit] = []
        self.log_why = ""              # why the log is empty
        self.log_limit = int(self.cfg["log"])
        self.log_more = False          # the log may go on past what is read
        self.stashes: list[Stash] = []
        self.detail: Detail | None = None
        self.text: Text | None = None
        self.task: Task | None = None
        self.term: GitTerminal | None = None
        self.after_term = ""           # what the terminal was for
        self._last_refresh = 0.0
        self._cost = 0.0               # seconds the last read took
        self.refresh()

    # -- reading -------------------------------------------------------------
    def _is_local(self) -> bool:
        return getattr(self.ctx.other_fs, "scheme", "") == "local"

    def refresh(self, anchor: str | None = None) -> None:
        """Read the repository the other pane is in, keeping the cursor on
        the same row where it is still there (or putting it on ``anchor``)."""
        started = time.monotonic()
        self._read()
        self._rebuild(anchor)
        self._last_refresh = time.monotonic()
        self._cost = self._last_refresh - started

    def _fail(self, why: str) -> None:
        self.error = why
        self.info = None
        self.header = []
        self.root = ""

    def _read(self) -> None:
        self.cwd = self.ctx.other_path
        if not self._is_local():
            self._fail("Git works on a local pane only: point the other pane "
                       "at a repository on this machine.")
            return
        rc, out, err = _git(["rev-parse", "--show-toplevel",
                             "--absolute-git-dir"], self.cwd)
        if rc is None:
            self._fail(f"Could not run git: {err}")
            return
        if rc != 0:
            lines = err.strip().splitlines()
            self._fail(lines[0] if lines else f"git exited {rc}")
            return
        lines = out.split("\n")
        root = lines[0]
        git_dir = lines[1] if len(lines) > 1 else ""
        info, why = _read_status(root)
        if info is None:
            self._fail(why)
            return
        if root != self.root:          # another repository: start afresh
            self.log_limit = int(self.cfg["log"])
            if self.view == "commit":
                self.view, self.detail = "log", None
        self.root, self.error, self.info = root, "", info
        self.header = self._summary(info, git_dir)
        if self.view == "branches":
            self.branches = self._read_branches()
        elif self.view == "log":
            self._read_log()
        elif self.view == "stash":
            self.stashes = self._read_stashes()

    def _summary(self, info: dict, git_dir: str) -> list[tuple[str, str]]:
        """The header's rows: only the ones with something to say."""
        root = self.root
        rows = [("Branch", _branch_text(info))]
        remote = _remote_url(root)
        if remote:
            rows.append(("Remote", remote))
        rows.append(("Working tree", _tree_text(info)))
        last = _last_commit(root)
        if last:
            rows.append(("Last commit", last))
        stashes = _stash_count(root)
        if stashes:
            rows.append(("Stash", f"{stashes} "
                                  f"{'entry' if stashes == 1 else 'entries'}"))
        busy = _in_progress(git_dir)
        if busy:
            rows.append(("In progress", f"{busy} -- finish it, or abort it "
                                        f"with :{busy} --abort"))
        return rows

    def _read_branches(self) -> list[Branch]:
        rc, out, err = _git(["for-each-ref", f"--format={BRANCH_FORMAT}",
                             "refs/heads", "refs/remotes"], self.root)
        if rc != 0:
            self.status = f"could not list the branches: {_said('', err)}"
            return []
        return parse_branches(out)

    def _read_log(self) -> None:
        rc, out, err = _git(["log", "--graph", "--no-color",
                             f"--format={LOG_FORMAT}", "-n",
                             str(self.log_limit)], self.root)
        if rc != 0:
            self.commits = []
            self.log_more = False
            assert self.info is not None
            self.log_why = ("no commits yet" if self.info["initial"]
                            else _said("", err))
            return
        self.commits = parse_log(out)
        self.log_why = ""
        self.log_more = (sum(1 for row in self.commits if row.sha)
                         >= self.log_limit)

    def _read_stashes(self) -> list[Stash]:
        rc, out, _ = _git(["stash", "list", f"--format={STASH_FORMAT}"],
                          self.root)
        return parse_stashes(out) if rc == 0 else []

    # -- the visible list ----------------------------------------------------
    def _changes_rows(self) -> list:
        assert self.info is not None     # there is no error, so it was read
        groups = group_changes(self.info["changes"])
        rows: list = []
        for name, _ in GROUPS:
            if groups[name]:
                rows.append(GroupRow(name, len(groups[name])))
                rows.extend(groups[name])
        return rows

    def _rows_for_view(self) -> list:
        if self.error:
            return []
        if self.view == "branches":
            return list(self.branches)
        if self.view == "log":
            return list(self.commits)
        if self.view == "stash":
            return list(self.stashes)
        if self.view == "commit":
            assert self.detail is not None
            return list(self.detail.files)
        return self._changes_rows()

    def _rebuild(self, anchor: str | None = None) -> None:
        """The rows of the current list, the cursor on ``anchor`` -- by
        default the row it is on now -- if that is still listed."""
        if anchor is None and self.cursor < len(self.rows):
            anchor = self.rows[self.cursor].key
        self.rows = self._rows_for_view()
        self.cursor = min(self.cursor, max(0, len(self.rows) - 1))
        if anchor is not None:
            for index, row in enumerate(self.rows):
                if row.key == anchor:
                    self.cursor = index
                    break

    def _show(self, view: str, anchor: str | None = None) -> None:
        """Switch to another list, with the cursor at the top (or on
        ``anchor``), reading what it shows."""
        if view != self.view:
            self.view = view
            self.rows = []
            self.cursor = self.scroll = 0
        self.refresh(anchor)

    def _current(self):
        return self.rows[self.cursor] if self.cursor < len(self.rows) else None

    def _move(self, step: int) -> None:
        self.cursor = max(0, min(len(self.rows) - 1, self.cursor + step))
        if (self.view == "log" and self.log_more and step > 0
                and self.cursor == len(self.rows) - 1):
            # The end of what was read: read further, as a pager would.
            self.log_limit += int(self.cfg["log"])
            self._read_log()
            self._rebuild()
            self.status = (f"read {sum(1 for row in self.rows if row.sha)} "
                           f"commits")

    # -- the timer -----------------------------------------------------------
    def tick(self) -> None:
        """Pump the terminal, finish background commands, and read the
        repository again on the configured cadence -- at once when the other
        pane has moved.  A slow repository is read less often, so a status
        that takes a second is not taken every few."""
        if self.task is not None and self.task.poll():
            self.task = None
        if self.term is not None:
            self.term.tick()
            if self.term.wants_close:
                self._close_term()
            return
        if self.mode != "list" or self.text is not None:
            return
        if self.ctx.other_path != self.cwd:
            self.cursor = self.scroll = 0
            self.refresh()
            return
        every = max(float(self.cfg["refresh"]), 5 * self._cost)
        if time.monotonic() - self._last_refresh >= every:
            self.refresh()

    @property
    def poll_ms(self) -> int | None:
        """The terminal's quicker polls while it is busy."""
        return self.term.poll_ms if self.term is not None else None

    def wheel(self, lines: int) -> None:
        """The mouse wheel: the terminal's history, the text, or the list."""
        if self.term is not None:
            self.term.wheel(lines)
        elif self.text is not None:
            self._scroll_text(-lines)
        else:
            self._move(-lines)

    # -- keys ----------------------------------------------------------------
    def handle_key(self, key: int | str):
        if self.term is not None:
            result = self.term.handle_key(key)
            if result is False:          # closed: Ctrl-] q, or a key after
                self._close_term()       # a failure was read
                return True
            return result
        if key == curses.KEY_MOUSE:
            # The application's: it turns the wheel into wheel() and a click
            # on the other pane into focus.
            return None
        if self.mode == "confirm":
            return self._confirm_key(key)
        if self.mode == "prompt":
            return self._entry_key(key)
        if self.mode == "help":
            self.mode = "list"           # any key: back to the list
            return None if key == 9 else True
        if self.text is not None:
            return self._text_key(key)
        return self._list_key(key)

    def _list_key(self, key: int | str):
        self.status = ""
        if key == 9:                     # Tab: let the app switch panes
            return None
        if key in (27, curses.KEY_F10):
            if self.view == "commit":
                anchor = self.detail.commit.key if self.detail else None
                self.detail = None
                self._show("log", anchor)
                return True
            if self.view != "changes":
                self._show("changes")
                return True
            self.on_exit()
            return False
        if key == curses.KEY_UP:
            self._move(-1)
        elif key == curses.KEY_DOWN:
            self._move(1)
        elif key == curses.KEY_PPAGE:
            self._move(-10)
        elif key == curses.KEY_NPAGE:
            self._move(10)
        elif key == curses.KEY_HOME:
            self.cursor = 0
        elif key == curses.KEY_END:
            self._move(len(self.rows))
        elif key in (10, 13, curses.KEY_ENTER):
            self._enter()
        elif key in (ord("1"), ord("2"), ord("3"), ord("4")):
            self._show(VIEWS[int(chr(key)) - 1])
        elif key in (ord("b"), ord("l"), ord("s")):
            self._show({"b": "branches", "l": "log", "s": "stash"}[chr(key)])
        elif key == ord("r"):
            self.refresh()
        elif key in (ord("?"), curses.KEY_F1):
            self.mode = "help"
        elif self.error:
            self.status = f"{self.error} -- r reads it again"
        else:
            self._action_key(key)
        return True

    def _action_key(self, key: int | str) -> None:
        """A key that acts on the repository; there is one to act on."""
        if key == ord(" "):
            self._stage()
        elif key == ord("a"):
            self._change(["add", "-A"], "staged everything")
        elif key == ord("d"):
            self._ask_discard()
        elif key == ord("e"):
            self._edit()
        elif key == ord("c"):
            self._ask_commit()
        elif key == ord("C"):
            self._commit_in_editor()
        elif key == ord("A"):
            self._ask_amend()
        elif key == ord("n"):
            self._ask_branch()
        elif key == ord("m"):
            self._ask_merge()
        elif key == ord("p"):
            self._pop()
        elif key == ord("S"):
            self._stash()
        elif key in (curses.KEY_F8, curses.KEY_DC):
            self._ask_delete()
        elif key == ord("f"):
            self._network(["fetch"], "fetching")
        elif key == ord("u"):
            self._network(["pull", "--no-edit"], "pulling")
        elif key == ord("P"):
            self._push()
        elif key == ord(":"):
            self._prompt("command")

    def _text_key(self, key: int | str):
        """A key while output or a diff is shown."""
        if key == 9:
            return None
        if key in (27, curses.KEY_F10, curses.KEY_F3, ord("q")):
            self.text = None
        elif key == curses.KEY_UP:
            self._scroll_text(-1)
        elif key == curses.KEY_DOWN:
            self._scroll_text(1)
        elif key == curses.KEY_PPAGE:
            self._scroll_text(-20)
        elif key in (curses.KEY_NPAGE, ord(" ")):
            self._scroll_text(20)
        elif key == curses.KEY_HOME:
            self._scroll_text(-len(self.text.lines))
        elif key == curses.KEY_END:
            self._scroll_text(len(self.text.lines))
        elif key == curses.KEY_LEFT:
            self.text.left = max(0, self.text.left - 8)
        elif key == curses.KEY_RIGHT:
            self.text.left += 8
        return True

    def _scroll_text(self, step: int) -> None:
        text = self.text
        assert text is not None
        text.top = max(0, min(len(text.lines) - 1, text.top + step))

    def _prompt(self, kind: str, entry: str = "") -> None:
        if kind != "branch" and self.task is not None:
            self.status = f"still {self.task.what}: wait for it to finish"
            return
        self.mode = "prompt"
        self.prompt_kind = kind
        self.entry = entry

    def _entry_key(self, key: int | str):
        """A key at the prompt in the footer."""
        if key == 9:
            return None
        if key == 27:                    # Esc: nothing is run
            self.mode = "list"
            self.status = "cancelled"
            return True
        if key in (10, 13, curses.KEY_ENTER):
            self.mode = "list"
            {"commit": self._commit, "amend": self._amend,
             "branch": self._new_branch,
             "command": self._command}[self.prompt_kind](self.entry)
            return True
        if key in (curses.KEY_BACKSPACE, 127, 8):
            self.entry = self.entry[:-1]
        elif key == 21:                  # Ctrl-U clears
            self.entry = ""
        else:
            char = typed_char(key)
            if char is not None:
                self.entry += char
        return True

    # -- asking first --------------------------------------------------------
    def _ask(self, verb: str, subject) -> None:
        self.pending = (verb, subject)
        self.mode = "confirm"

    def _question(self) -> str:
        assert self.pending is not None
        verb, subject = self.pending
        if verb == "discard":
            return f"Discard the changes to {printable(subject.path)} that " \
                   f"are not staged?"
        if verb == "delete-file":
            where = ("Move untracked" if self._trash() else
                     "Delete untracked")
            tail = (" to the trash" if self._trash() else
                    " for good (git never had it)")
            return f"{where} {printable(subject.path)}{tail}?"
        if verb == "branch-delete":
            return f"Delete branch {printable(subject.name)}?"
        if verb == "merge":
            onto = self.info["head"] if self.info else "HEAD"
            return (f"Merge {printable(subject.name)} into "
                    f"{printable(onto or 'HEAD')}?")
        if verb == "drop":
            return f"Drop {subject.ref} ({printable(subject.message)})? " \
                   f"It cannot be got back."
        argv, _ = subject                # "term": run it where git can ask
        return f"git {argv[0]} needs to ask something: run it in the " \
               f"terminal?"

    def _confirm_key(self, key: int | str):
        pending, self.pending = self.pending, None
        self.mode = "list"
        if key == 9:
            self.status = "cancelled"
            return None
        if pending is None:
            return True
        if key in (10, 13, curses.KEY_ENTER, ord("y"), ord("Y")):
            verb, subject = pending
            getattr(self, CONFIRMED[verb])(subject)
        else:                            # Esc, n, anything else
            self.status = "cancelled"
        return True

    # -- running git ---------------------------------------------------------
    def _say(self, text: str) -> None:
        """A result: in the footer, and in full on the status line."""
        self.status = text
        self.ctx.set_status(f"Git: {text}")

    def _changed(self, anchor: str | None = None) -> None:
        """After anything that changes the tree or HEAD: read it again, and
        reload the listing next door, which a switch or a pull can have
        replaced from under it."""
        self.refresh(anchor)
        self.ctx.refresh_other()

    def _change(self, argv: list[str], done: str,
                anchor: str | None = None) -> bool:
        """Run a quick local command that changes the repository, here and
        now; the paths in it are literal.  Whether it worked."""
        rc, out, err = _git(["--literal-pathspecs"] + argv, self.root)
        if rc is None:
            self._say(f"could not run git: {err}")
            return False
        if rc != 0:
            self._say(_said(out, err) or f"git {argv[0]} exited {rc}")
            self._changed()
            return False
        self._say(done)
        self._changed(anchor)
        return True

    def _start(self, argv: list[str], what: str, done, cwd: str = "") -> None:
        """Run ``argv`` in the background; ``done(rc, out, err)`` after."""
        if self.task is not None:
            self.status = f"still {self.task.what}: wait for it to finish"
            return
        try:
            self.task = Task(argv, cwd or self.root,
                             float(self.cfg["timeout"]), what, done)
        except OSError as exc:
            self._say(f"could not run git: {exc.strerror or exc}")
            return
        self.status = f"{what}..."

    # -- the changes ---------------------------------------------------------
    def _file(self) -> FileRow | None:
        row = self._current()
        if isinstance(row, FileRow):
            return row
        self.status = ("that works on a file: put the cursor on one"
                       if self.view == "changes" else
                       "that works on a file: Esc goes to the changes")
        return None

    def _stage(self) -> None:
        row = self._current()
        if isinstance(row, GroupRow):
            self._stage_group(row.group)
            return
        if not isinstance(row, FileRow):
            self._file()
            return
        name = printable(row.path)
        if row.group == "staged":
            self._unstage(row.paths, f"unstaged {name}")
        elif row.group == "conflicted":
            self._change(["add", "--", row.path],
                         f"staged {name}: marked resolved")
        else:
            self._change(["add", "--"] + row.paths, f"staged {name}")

    def _unstage(self, paths: list[str], done: str) -> None:
        # With no commit yet there is no HEAD to restore from: taking the
        # file out of the index is what unstaging means then.
        assert self.info is not None
        if self.info["initial"]:
            argv = ["rm", "--cached", "-r", "-q", "--"] + paths
        else:
            argv = ["restore", "--staged", "--"] + paths
        self._change(argv, done)

    def _stage_group(self, group: str) -> None:
        assert self.info is not None
        rows = group_changes(self.info["changes"])[group]
        paths = [path for row in rows for path in row.paths]
        count = f"{len(rows)} file{'s' if len(rows) != 1 else ''}"
        if group == "conflicted":
            self.status = ("resolve each conflicted file, then Space on it "
                           "marks it resolved")
        elif group == "staged":
            self._unstage(paths, f"unstaged {count}")
        else:
            self._change(["add", "--"] + paths, f"staged {count}")

    def _ask_discard(self) -> None:
        row = self._file()
        if row is None:
            return
        if row.group == "untracked":
            self._ask("delete-file", row)
        elif row.group == "unstaged":
            self._ask("discard", row)
        elif row.group == "staged":
            self.status = ("d discards changes that are not staged: Space "
                           "unstages this one first")
        else:
            self.status = ("a conflicted file: e edits it, or :checkout "
                           "--ours (or --theirs) -- FILE takes a side")

    def _discard(self, row: FileRow) -> None:
        self._change(["restore", "--"] + [row.path],
                     f"discarded the changes to {printable(row.path)}")

    def _trash(self) -> bool:
        return bool(getattr(self.ctx.app, "use_trash", False))

    def _delete_file(self, row: FileRow) -> None:
        """An untracked file or directory: to the trash when the application
        uses one (as F8 does), otherwise deleted."""
        path = os.path.join(self.root, row.path.rstrip("/"))
        name = printable(row.path)
        try:
            if self._trash():
                from .. import trash
                trash.move_to_trash(path)
                done = f"moved {name} to the trash"
            elif os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
                done = f"deleted {name}"
            else:
                os.remove(path)
                done = f"deleted {name}"
        except Exception as exc:         # OSError, or the trash refusing
            self._say(f"{name} was not deleted: {exc}")
            return
        self._say(done)
        self._changed()

    def _edit(self) -> None:
        row = self._file()
        if row is None:
            return
        path = os.path.join(self.root, row.path)
        if not os.path.isfile(path):
            self.status = f"{printable(row.path)} is not a file to edit"
            return
        # The editor F4 opens, as the user has set it up.
        self.ctx.app._edit_local_file(self.ctx.other_fs, path)
        self._changed()

    # -- diffs and text -------------------------------------------------------
    def _show_text(self, title: str, argv: list[str], cwd: str = "",
                   ok=(0,)) -> None:
        rc, out, err = _git(argv, cwd or self.root)
        if rc not in ok:
            self._say(_said(out, err) or f"git exited {rc}")
            return
        lines = out.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        self.text = Text(title, lines or ["(nothing to show)"])

    def _enter(self) -> None:
        row = self._current()
        if row is None:
            self.status = "nothing here"
        elif isinstance(row, GroupRow):
            self.status = "Space stages or unstages the whole group"
        elif isinstance(row, FileRow):
            self._diff(row)
        elif isinstance(row, Branch):
            self._switch(row)
        elif isinstance(row, Commit):
            self._open_commit(row)
        elif isinstance(row, Stash):
            self._show_text(f"{row.ref}  {row.message}",
                            ["stash", "show", "-p", "--no-color", row.ref])
        else:
            self._commit_file_diff(row)

    def _diff(self, row: FileRow) -> None:
        name = printable(row.path)
        if row.group == "untracked":
            if row.path.endswith("/"):
                self._show_text(f"untracked {name}",
                                ["--literal-pathspecs", "ls-files",
                                 "--others", "--exclude-standard", "--",
                                 row.path])
                return
            # The whole file, as added; diff --no-index exits 1 when the two
            # differ, which here they always do.
            self._show_text(f"untracked {name}",
                            ["diff", "--no-index", "--no-color", "--",
                             os.devnull, row.path], ok=(0, 1))
            return
        argv = ["--literal-pathspecs", "diff", "--no-color"]
        if row.group == "staged":
            argv.append("--cached")
        self._show_text(f"{'staged' if row.group == 'staged' else 'diff'} "
                        f"{name}", argv + ["--"] + row.paths)

    # -- commits ---------------------------------------------------------------
    def _nothing_staged(self) -> bool:
        assert self.info is not None
        if self.info["staged"]:
            return False
        self.status = ("nothing staged: Space stages the file under the "
                       "cursor, a stages everything")
        return True

    def _ask_commit(self) -> None:
        if not self._nothing_staged():
            self._prompt("commit")

    def _commit(self, message: str) -> None:
        if not message.strip():
            self.status = "no message: nothing committed"
            return
        self._committing(["commit", "-m", message], "committing")

    def _committing(self, argv: list[str], what: str) -> None:
        def done(code, out, err):
            if code == 0:
                first = (out.strip().splitlines() or ["committed"])[0]
                self._say(first)
            else:
                self._say(f"{what} failed: {_said(out, err) or code}")
            self._changed()

        self._start(argv, what, done)

    def _commit_in_editor(self) -> None:
        if not self._nothing_staged():
            self._open_term(["git", "commit"], "git commit", "commit")

    def _ask_amend(self) -> None:
        assert self.info is not None
        if self.info["initial"]:
            self.status = "there is no commit to amend yet"
            return
        rc, out, _ = _git(["log", "-1", "--format=%s"], self.root)
        self.amend_from = out.strip() if rc == 0 else ""
        self._prompt("amend", self.amend_from)

    def _amend(self, message: str) -> None:
        if not message.strip():
            self.status = "no message: nothing amended"
            return
        # The subject left as it was keeps the whole message, body and all;
        # a changed one replaces it.
        if message == self.amend_from:
            argv = ["commit", "--amend", "--no-edit"]
        else:
            argv = ["commit", "--amend", "-m", message]
        self._committing(argv, "amending")

    def _pushed(self) -> str:
        """The upstream HEAD is already on, or "" -- an amend rewrites what
        someone may have fetched, and the prompt says so."""
        info = self.info
        if info and info["upstream"] and not info["ahead"]:
            return info["upstream"]
        return ""

    def _open_commit(self, row: Commit) -> None:
        if not row.sha:
            self.status = "a line of the graph: the commits are on the others"
            return
        rc, out, err = _git(["log", "-1", "--no-color",
                             "--format=commit %H%nAuthor: %an <%ae>%nDate:   "
                             "%ad%n%n%B", row.sha], self.root)
        if rc != 0:
            self._say(_said(out, err) or f"git exited {rc}")
            return
        message = out.rstrip("\n").split("\n")
        rc, out, err = _git(["diff-tree", "-r", "-z", "-M", "--name-status",
                             "--no-commit-id"] + self._against(row), self.root)
        files = parse_name_status(out) if rc == 0 else []
        self.detail = Detail(row, message, files)
        self._show("commit")
        if not files:
            self.status = "no files changed"

    @staticmethod
    def _against(row: Commit) -> list[str]:
        """What a commit is compared with: its first parent, or nothing at
        all for a root commit.  A merge is shown against the branch it was
        merged into, as ``log --first-parent`` would."""
        if row.parents:
            return [row.parents[0], row.sha]
        return ["--root", row.sha]

    def _commit_file_diff(self, row: CommitFile) -> None:
        assert self.detail is not None
        commit = self.detail.commit
        paths = [row.path] + ([row.orig] if row.orig else [])
        self._show_text(f"{commit.short}  {printable(row.path)}",
                        ["--literal-pathspecs", "diff-tree", "-p", "-M",
                         "--no-color", "--no-commit-id"]
                        + self._against(commit) + ["--"] + paths)

    # -- branches ---------------------------------------------------------------
    def _branch(self) -> Branch | None:
        row = self._current()
        if isinstance(row, Branch):
            return row
        self.status = "that works on a branch: b lists them"
        return None

    def _switch(self, row: Branch) -> None:
        if row.current:
            self.status = f"already on {printable(row.name)}"
            return
        if row.remote:
            # A local branch of the same name, following this one.
            argv = ["switch", "--track", "--", row.name]
            anchor = f"refs/heads/{row.name.partition('/')[2]}"
        else:
            argv = ["switch", "--", row.name]
            anchor = row.key
        self._change(argv, f"switched to {printable(row.name)}", anchor)

    def _ask_branch(self) -> None:
        if self.view != "branches":
            self.status = "n makes a branch from the branches list (b)"
            return
        self._prompt("branch")

    def _new_branch(self, name: str) -> None:
        name = name.strip()
        if not name:
            self.status = "no name: no branch made"
            return
        rc, _, _ = _git(["check-ref-format", "--branch", name], self.root)
        if rc != 0:
            self.status = f"not a branch name git would take: {printable(name)}"
            return
        self._change(["switch", "-c", name],
                     f"made {printable(name)} from HEAD, and switched to it",
                     f"refs/heads/{name}")

    def _ask_merge(self) -> None:
        if self.view != "branches":
            self.status = "m merges from the branches list (b)"
            return
        row = self._branch()
        if row is None:
            return
        if row.current:
            self.status = "that is the branch you are on"
            return
        self._ask("merge", row)

    def _merge(self, row: Branch) -> None:
        def done(code, out, err):
            if code == 0:
                self._say(f"merged {printable(row.name)}: "
                          f"{_said(out, '') or 'done'}")
            else:
                self._say(f"merge of {printable(row.name)} stopped: "
                          f"{_said(out, err) or code}")
                self.view = "changes"
                self.rows, self.cursor = [], 0
            self._changed()

        self._start(["merge", "--no-edit", "--", row.name],
                    f"merging {row.name}", done)

    def _delete_branch(self, row: Branch) -> None:
        rc, out, err = _git(["branch", "-d", "--", row.name], self.root)
        if rc == 0:
            self._say(f"deleted branch {printable(row.name)}")
        elif "not fully merged" in err:
            self._say(f"{printable(row.name)} is not merged, so it was not "
                      f"deleted (this pane never forces it)")
        else:
            self._say(_said(out, err) or f"git branch exited {rc}")
        self._changed()

    # -- the stash ----------------------------------------------------------------
    def _stash_row(self) -> Stash | None:
        row = self._current()
        if isinstance(row, Stash):
            return row
        self.status = "that works on a stash entry: s lists them"
        return None

    def _pop(self) -> None:
        row = self._stash_row()
        if row is not None:
            self._change(["stash", "pop", row.ref], f"popped {row.ref}")

    def _stash(self) -> None:
        assert self.info is not None
        if not (self.info["staged"] or self.info["modified"]):
            self.status = ("nothing to stash: no changes to tracked files "
                           "(untracked ones stay where they are)")
            return
        self._change(["stash", "push"], "stashed the working tree",
                     "stash@{0}")

    def _ask_delete(self) -> None:
        row = self._current()
        if isinstance(row, Branch):
            if row.current:
                self.status = "you cannot delete the branch you are on"
            elif row.remote:
                name = row.name.partition("/")
                self.status = (f"a remote branch goes with a push: :push "
                               f"{name[0]} --delete {name[2]}")
            else:
                self._ask("branch-delete", row)
        elif isinstance(row, Stash):
            self._ask("drop", row)
        else:
            self.status = "F8 deletes a branch (b) or drops a stash entry (s)"

    def _drop(self, row: Stash) -> None:
        self._change(["stash", "drop", row.ref], f"dropped {row.ref}")

    # -- the network ----------------------------------------------------------------
    def _push(self) -> None:
        argv, note = _push_argv(self.root, [])
        if argv is None:
            self.status = note
            return
        self._network(argv, "pushing", note)

    def _network(self, argv: list[str], what: str,
                 note: str | None = None) -> None:
        def done(code, out, err):
            said = _said(out, err)
            if code == 0:
                self._say(f"git {argv[0]}: {note + '; ' if note else ''}"
                          f"{said or 'done'}")
                self._changed()
            elif not self._offer_terminal(argv, "", code, err):
                self._say(f"git {argv[0]} failed: {said or code}")
                self._changed()

        self._start(argv, what, done)

    def _offer_terminal(self, argv: list[str], cwd: str, code, err) -> bool:
        """When git failed for want of asking something -- or ran out of
        time, which may be the same thing -- offer to run it again in the
        pane's terminal, where it can ask.  Whether it was offered."""
        hint = _network_hint(err)
        if not hint and code is not None:
            return False
        self.ctx.set_status(f"Git: {argv[0]} failed: {_said('', err)} "
                            f"{hint}".strip())
        self._ask("term", (argv, cwd))
        return True

    def _retry_in_terminal(self, subject) -> None:
        argv, cwd = subject
        self._open_term(["git"] + argv, "git " + " ".join(argv), argv[0],
                        cwd)

    # -- the typed command line -----------------------------------------------------
    def _typed(self, line: str):
        """``(argv, None)`` for a typed line, or ``(None, why)``.

        The verbs the plug-in took before it had keys keep their meaning, so
        ``log 5``, ``add .``, ``commit a message``, ``unstage`` and ``pop``
        do what they always did; anything else is handed to git as typed.
        """
        words = line.split(None, 1)
        if not words:
            return None, "type a git command, without 'git'"
        verb = words[0]
        rest = words[1] if len(words) > 1 else ""
        if verb == "commit" and rest and not rest.startswith("-"):
            # A message, quotes and all: as it always was.
            return ["commit", "-m", rest], None
        try:
            args = shlex.split(rest)
        except ValueError as exc:
            return None, f"cannot read that line: {exc}"
        if verb == "log" and (not args or args[0].isdigit()):
            count = args[0] if args else str(DEFAULT_LOG)
            if int(count) < 1:
                return None, "usage: log [positive number]"
            return ["log", "--oneline", "-n", count] + args[1:], None
        if verb in ("add", "switch") and not args:
            return None, f"usage: {verb} <{'path' if verb == 'add' else 'branch'}>"
        if verb == "commit" and not args:
            return None, "usage: commit <message>"
        if verb == "unstage":
            return ["restore", "--staged"] + (args or ["."]), None
        if verb == "pull":
            # --no-edit: a merge commit would otherwise want an editor.
            return ["pull", "--no-edit"] + args, None
        if verb == "push":
            argv, note = _push_argv(self.cwd, args)
            return argv, note
        if verb == "stash" and not (args and args[0] in STASH_VERBS):
            return ["stash", "push"] + args, None
        if verb == "pop":
            return ["stash", "pop"] + args, None
        return [verb] + args, None

    def _command(self, line: str) -> None:
        argv, why = self._typed(line.strip())
        if argv is None:
            self.status = why
            return
        typed = line.strip()

        def done(code, out, err):
            if code != 0 and self._offer_terminal(argv, self.cwd, code, err):
                return
            lines = out.splitlines() + err.splitlines()
            if code != 0:
                lines.append(f"(git exited {code})")
            if not lines:
                lines.append(f"(git {argv[0]}: nothing to show)")
            if why:                      # push's note: an upstream is set
                lines.insert(0, why)
            self.text = Text(f"git {typed}", lines)
            self._changed()

        self._start(argv, f"git {argv[0]}", done, self.cwd)

    # -- the terminal ---------------------------------------------------------
    def _open_term(self, argv: list[str], title: str, purpose: str,
                   cwd: str = "") -> None:
        try:
            self.term = GitTerminal(self.ctx, argv, title, cwd or self.root)
        except OSError as exc:
            self._say(f"could not start the terminal: {exc.strerror or exc}")
            return
        self.after_term = purpose

    def _close_term(self) -> None:
        """The terminal has finished, or been closed: the list comes back,
        read again."""
        term, purpose = self.term, self.after_term
        self.term, self.after_term = None, ""
        assert term is not None
        term.on_exit()
        status = term.exit_status
        if status is None:
            self._say(f"{purpose}: the terminal closed")
        elif status == 0:
            self._say(f"{purpose} in the terminal: done")
        else:
            self._say(f"{purpose} in the terminal failed (exit status "
                      f"{status})")
        self._changed()

    # -- closing -------------------------------------------------------------
    def on_exit(self) -> None:
        # A background command is left to finish: a push stopped half-way is
        # worse than one allowed to end.
        if self.term is not None:
            self.term.on_exit()
            self.term = None

    # -- drawing -------------------------------------------------------------
    def _caption(self) -> str:
        where = self.root or self.cwd
        text = f" [git] {VIEW_TITLES[self.view]}: {printable(where)}"
        if self.view == "commit" and self.detail is not None:
            text += f" @ {self.detail.commit.short}"
        return text + " "

    def _columns(self, row) -> list[tuple[str, int]]:
        """The cells of a row (or of the header, for None), each with the
        width it wants; 0 takes what is left.  What matters most comes
        first, so half the screen still shows it."""
        if self.view == "branches":
            if row is None:
                return [("  BRANCH", 26), ("+/-", 7), ("UPSTREAM", 20),
                        ("LAST COMMIT", 0), ("WHEN", 16)]
            mark = "* " if row.current else "  "
            return [(mark + printable(row.name), 26), (row.state, 7),
                    (printable(row.upstream), 20), (printable(row.subject), 0),
                    (row.age, 16)]
        if self.view == "log":
            width = max((len(r.graph) for r in self.rows), default=0) + 8
            if row is None:
                return [("COMMIT", width), ("SUBJECT", 0), ("AUTHOR", 16),
                        ("WHEN", 16)]
            return [(printable(row.graph + row.short), width),
                    (printable(row.subject), 0), (printable(row.author), 16),
                    (row.age, 16)]
        if row is None:                  # the stash
            return [("ENTRY", 10), ("MESSAGE", 0), ("WHEN", 16)]
        return [(row.ref, 10), (printable(row.message), 0), (row.age, 16)]

    @staticmethod
    def _line(cells: list[tuple[str, int]], width: int) -> str:
        # The column that takes what is left keeps a useful width even when
        # nothing is left: the line is cut at the pane's edge instead.
        fixed = sum(size + 1 for _, size in cells if size)
        rest = max(24, width - fixed)
        return " ".join(truncate(text, size or rest).ljust(size or rest)
                        for text, size in cells)[:width]

    def _row_text(self, row, width: int) -> tuple[str, int | None]:
        """A row as drawn, and its colour (None: the pane's own)."""
        if isinstance(row, GroupRow):
            label = dict(GROUPS)[row.group]
            return f" {label} ({row.count})", theme.attr("panelhead")
        if isinstance(row, FileRow):
            state = row.state.replace(".", " ")
            text = f"   {state:<2} {printable(row.path)}"
            if row.change.orig:
                text += f" <- {printable(row.change.orig)}"
            colour = {"staged": "diffadd", "conflicted": "panelerror"}.get(
                row.group, "diffdel")
            return truncate(text, width), theme.attr(colour)
        if isinstance(row, CommitFile):
            text = f"   {row.status[:1]:<2} {printable(row.path)}"
            if row.orig:
                text += f" <- {printable(row.orig)}"
            return truncate(text, width), None
        if isinstance(row, Commit) and not row.sha:
            return printable(row.graph), None
        return self._line(self._columns(row), width), None

    def _head_lines(self) -> list[tuple[str, int | None]]:
        """What sits between the caption and the list."""
        if self.view == "changes" and self.header:
            width = max(len(label) for label, _ in self.header)
            return [(f"  {label.ljust(width)}  {printable(value)}",
                     theme.attr("panelinfo")) for label, value in self.header]
        if self.view == "commit" and self.detail is not None:
            lines: list[tuple[str, int | None]] = [
                (f"  {printable(line)}", theme.attr("panelinfo"))
                for line in self.detail.message]
            count = len(self.detail.files)
            lines.append((f" Files changed ({count})",
                          theme.attr("panelhead")))
            return lines
        return []

    def _footer(self) -> str:
        if self.mode == "confirm" and self.pending is not None:
            return f" {self._question()} Enter/y=yes  Esc=no "
        if self.mode == "prompt":
            label = {"commit": "commit message", "branch": "new branch",
                     "amend": "amend message", "command": "git"}[
                         self.prompt_kind]
            pushed = self._pushed() if self.prompt_kind == "amend" else ""
            if pushed:
                label += f" (already on {printable(pushed)})"
            return f" {label}> {self.entry} "
        if self.status:
            return f" {printable(self.status)} "
        if self.task is not None:
            return f" {self.task.what}... "
        return {
            "changes": " ? keys  Space stage  Enter diff  d discard  c commit"
                       "  b/l/s lists  f/u/P fetch/pull/push  : git  Esc"
                       " close ",
            "branches": " ? keys  Enter switch  n new  m merge  F8 delete"
                        "  Esc changes ",
            "log": " ? keys  Enter open the commit  Esc changes ",
            "stash": " ? keys  Enter show  p pop  F8 drop  S stash"
                     "  Esc changes ",
            "commit": " ? keys  Enter the file's diff  Esc the log ",
        }[self.view]

    def _empty(self) -> tuple[str, int | None]:
        """What the list area says when there is nothing in it."""
        if self.error:
            return f"  ! {printable(self.error)}", theme.attr("panelerror")
        if self.view == "branches":
            return "  no branches yet -- the first commit makes one", None
        if self.view == "log":
            return f"  {printable(self.log_why) or 'no commits'}", None
        if self.view == "stash":
            return "  the stash is empty -- S stashes the working tree", None
        if self.view == "commit":
            return "  no files changed", None
        return "  nothing to commit, working tree clean", None

    def draw(self, stdscr, y: int, x: int, h: int, w: int) -> None:
        if self.term is not None:
            self.term.draw(stdscr, y, x, h, w)
            return
        if h < 3:
            return
        if self.text is not None:
            self._draw_text(stdscr, y, x, h, w)
            return
        self.put(stdscr, y, x, w, self._caption(), theme.attr("keybar"))
        footer_y = y + h - 1
        self.put(stdscr, footer_y, x, w, self._footer(), theme.attr("keybar"))
        top = y + 1
        if self.mode == "help":
            self.put(stdscr, top, x, w, " Keys", theme.attr("panelhead"))
            for row in range(h - 3):
                text = ""
                if row < len(HELP):
                    keys, what = HELP[row]
                    text = f"  {keys:<8} {what}"
                self.put(stdscr, top + 1 + row, x, w, text)
            self.put(stdscr, footer_y, x, w, " any key: back to the list ",
                     theme.attr("keybar"))
            return
        space = h - 2                    # between caption and footer
        head = [] if self.error else self._head_lines()
        # The header gives way first: the list keeps three rows if it can.
        head = head[:max(0, space - 3)]
        for index, (text, attr) in enumerate(head):
            self.put(stdscr, top + index, x, w, text, attr)
        top += len(head)
        space -= len(head)
        if self.view in ("branches", "log", "stash") and not self.error \
                and space > 1:
            self.put(stdscr, top, x, w, self._line(self._columns(None), w),
                     theme.attr("panelhead"))
            top += 1
            space -= 1
        self._draw_rows(stdscr, top, x, space, w)

    def _draw_rows(self, stdscr, top: int, x: int, rows: int, w: int) -> None:
        # rows is at least one: the header gives way before the list does.
        if self.cursor < self.scroll:
            self.scroll = self.cursor
        if self.cursor >= self.scroll + rows:
            self.scroll = self.cursor - rows + 1
        visible = self.rows[self.scroll:self.scroll + rows]
        for row in range(rows):
            if row < len(visible):
                text, attr = self._row_text(visible[row], w)
                if self.scroll + row == self.cursor:
                    attr = theme.attr("panelcursor")
                self.put(stdscr, top + row, x, w, text, attr)
            elif row == 0:
                text, attr = self._empty()
                self.put(stdscr, top, x, w, text, attr)
            else:
                self.put(stdscr, top + row, x, w, "")

    def _draw_text(self, stdscr, y: int, x: int, h: int, w: int) -> None:
        text = self.text
        assert text is not None
        self.put(stdscr, y, x, w, f" [git] {printable(text.title)} ",
                 theme.attr("keybar"))
        rows = h - 2
        for row in range(rows):
            index = text.top + row
            line = text.lines[index] if index < len(text.lines) else ""
            self.put(stdscr, y + 1 + row, x, w, line[text.left:],
                     self._text_attr(line))
        last = min(len(text.lines), text.top + rows)
        self.put(stdscr, y + h - 1, x, w,
                 f" {text.top + 1}-{last} of {len(text.lines)}  Up/Down "
                 f"PgUp/PgDn Left/Right  Esc back ", theme.attr("keybar"))

    @staticmethod
    def _text_attr(line: str) -> int | None:
        """A diff line's colour: added, removed, a hunk, a file's header."""
        if line.startswith(("+++", "---", "diff ", "index ")):
            return theme.attr("panelhead")
        if line.startswith("+"):
            return theme.attr("diffadd")
        if line.startswith("-"):
            return theme.attr("diffdel")
        if line.startswith("@@"):
            return theme.attr("diffchange")
        return None
