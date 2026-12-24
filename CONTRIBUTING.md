# Contributing to Meridian Commander

Bug reports, patches and plug-ins are all welcome. This file says what the
project expects of a change, so that neither of us finds out in review.

## Getting set up

```bash
git clone https://github.com/MartinGallagher-code/meridian_commander
cd meridian_commander
pip install -e ".[dev]"
```

The core runs on the standard library alone. The `dev` extra adds what the
checks need: `paramiko` (so the SSH and SFTP paths are exercised rather than
skipped), pytest, coverage, ruff and mypy.

## What CI will check

Run all four before opening a pull request; they are quick, and they are
what the workflow runs, beside the version check (see
[Pull requests](#pull-requests)) and the manual's build.

```bash
pytest                                  # about half a minute
coverage run -m pytest && coverage report
ruff check .
mypy meridian_commander
```

### Coverage is 100%, and the gate is real

Every statement in the package is executed by the suite, and `fail_under =
100` fails the build if that stops being true. There are no `exclude_lines`
rules and exactly one `# pragma: no cover` in the tree — the forked child of
`pty.fork()`, which `exec`s into the shell before any in-process tracer could
record it.

This is not a target to be met by adding a test that touches the line. A new
branch wants a test that would fail if the branch were wrong. If a statement
is genuinely unreachable, the right change is usually to delete it.

On Python 3.9 the suite measures 99.9% and the gate is not enforced: precise
line events arrived with PEP 626 in 3.10, and before that the tracer misses a
`break` that follows an if-block ending in its own jump.

### The website

The site at <https://martingallagher-code.github.io/meridian_commander/> is
built from `site/` by `.github/workflows/pages.yml`, which runs on every pull
request and publishes only at a release. Its pictures are the app itself, taken on a pseudo-terminal by
`site/shots.py` (the right-hand pane is a real SFTP server, an `sshd` the
script starts on 127.0.0.1), so a change to the app retakes them; a change
that breaks a step of the script, such as a key that no longer opens the
dialog it photographs, fails there.

`site/build.py` refuses a page that has fallen behind: a feature in the
README's Features list that `site/content.py` does not have (add it there,
under the README's exact name), a key the app's F1 help does not name, a link
or picture that goes nowhere, or anything loaded from another origin.
`tests/test_site.py` runs those checks and the picture renderer's tests with
the rest of the suite. To build the site yourself you need `sshd`
(`openssh-server`), Playwright for the browser check, and two folders the
pictures show, `/home/demo` and `/srv/www`, that you can write:

```bash
sudo install -d -o "$(id -u)" -g "$(id -g)" /home/demo /srv/www
python site/shots.py _shots
python site/build.py _shots _site
python site/check_page.py _site      # pip install playwright
```

### Lint and types

`ruff` runs the pycodestyle and pyflakes rules plus bugbear and two small
comprehension sets — the things that are *wrong* rather than merely
unfashionable. Import ordering and the modernising rewrites are deliberately
off; do not turn them on in a change that is about something else.

`mypy` is a ratchet. Everything it can already prove is enforced; the
categories still to be worked off are listed with counts in `[tool.mypy]` in
`pyproject.toml`. Clearing the last case in a category and deleting its line
is a welcome change on its own.

## How the tests are built

The guiding rule in `tests/support.py` is that **only the terminal and the
blocking dialogs are ever replaced**. Panels, filesystems, plug-ins and
on-disk files stay real, so an assertion is about what the application did
rather than about which mock it called.

- Filesystem logic runs against the local backend in temporary directories.
- Drawing and key loops run against a *real* curses screen on a pseudo-
  terminal, with only the keystrokes scripted. A stand-in window does not
  report the errors that overflowing a real one produces, so it would not
  catch the regressions this code is most prone to.
- Remote backends run against paramiko- and ftplib-shaped stand-ins, so the
  full fallback chains are exercised without a network.
- Office files are built as real zip archives with the part layout a producer
  writes, damage and all.

A test must not need the network, a server, or a particular machine.

### The curses screens do not run on macOS

The 378 tests that put a real curses screen on a pseudo-terminal are skipped
on macOS, where the arrangement deadlocks: Apple's ncurses blocks inside
`doupdate()` while `select()` reports the master end has nothing to drain, so
the writer waits on a reader that has been told there is nothing to read. The
other ~2,450 tests run there, and the macOS CI jobs exist for them.

This is a gap in the harness, not a known fault in the application, and it is
worth closing — it leaves the drawing code unexercised on one of the two
supported platforms. `MERIDIAN_CURSES_TESTS=1` runs them anyway if you have a
Mac and a debugger. The coverage gate is enforced on Linux only, for the same
reason.

Two explanations have been tried against CI and are wrong, so nobody need
spend a cycle on them again:

- **The drain thread gave up too early.** It does not: the faulthandler dump
  shows it idle in `select()`, being told the master has nothing to read.
  (That thread was replaced by a process in 2.0.4, for a hang on Linux;
  whether that also cures macOS has not been tried.)
- **ncurses was asking the terminal how big it was.** A fresh pty is 0×0, and
  ncurses that cannot get a size from `TIOCGWINSZ` writes the `u7`
  cursor-position query and waits for a reply nobody will send.
  `with_curses_screen` now sets the window size first — worth keeping, since a
  pty ought to have one — and macOS hangs in precisely the same place.

Note also that a hang *inside* curses cannot be caught by the per-test
timeout, because CPython's `_curses` never releases the GIL: the watchdog
thread that would kill the run never gets to execute. `faulthandler` still
works, being driven from a C thread, and the CI job's `timeout-minutes` is
the real backstop.

## Style

Match the file you are editing. Across the tree that means:

- Lines wrap around 79 columns; 100 is the enforced ceiling, not the target.
- Comments explain *why*, at the point where a reader would otherwise wonder.
  The tree is unusually heavily commented and that is deliberate — a comment
  that restates the code is worse than none, but the reason a guard exists is
  worth a sentence.
- Names are words. A variable called `l` will be sent back.

## Writing a plug-in

Plug-ins live in `meridian_commander/plugins/` in the source tree, or in
`~/.config/meridian-commander/plugins/` for your own. Subclass
`InputOutputPlugin`, give it `name` and `description`, and implement
`process()`. If its input is a vocabulary rather than free text, list its
`Command`s so `F2` offers them for a keystroke each instead of expecting the
user to remember the word. `docs/plugins.md` and `meridian_commander/
plugin_api.py` have the details.

## The contributor licence agreement

Meridian Commander is GPL-3.0-or-later, and may also be offered under
commercial licences. So that a contribution can be offered both ways, every
pull request needs its author's agreement to the
[contributor licence agreement](CLA.md). You keep the copyright in your
work. Agree by leaving this line in the pull request's description (the
template has it):

> I have read CLA.md and agree to it for this contribution and my later ones.

Once is enough: it covers your later pull requests too. A pull request
without it is not merged. If you contribute for an employer, check first
that they allow it.

## Pull requests

- Leave the contributor licence agreement's line in the description (see
  [above](#the-contributor-licence-agreement)).
- One change per pull request. A lint sweep and a new feature in the same
  branch make both harder to review.
- Describe what the change does and why the old behaviour was wrong. The
  commit history is the project's explanation of itself; a message that says
  only "fix bug" throws that away.
- Move the version, however small the change — code, tests, docs or CI.
  Patch for fixes, docs, tests and CI; minor for anything new a user can use;
  major only when something that worked stops working the way it did. Raise it
  in both `pyproject.toml` and `meridian_commander/__init__.py`, and open
  `CHANGELOG.md` with a section of its own, `## [X.Y.Z] — YYYY-MM-DD`, never an
  "Unreleased" one. `bash tests/check_version.sh origin/main` checks all three
  and that the version is greater than `main`'s, and the `version` job in CI
  runs it. If `main` moves while the pull request is open, rebase and bump
  again.
- A bump is not a release. Publishing to PyPI is a separate step that a
  maintainer takes — see [PUBLISHING.md](PUBLISHING.md) — and a version that
  is never published is fine.

## Reporting bugs

Open an issue with the terminal and `$TERM`, the Python version, how
Meridian Commander was installed, and what you did. For anything involving a
remote pane, say which backend (SFTP, SSH shell, FTP) and, if you can, what
the server is.

Security issues go to [SECURITY.md](SECURITY.md) instead — please do not open
a public issue for those.
