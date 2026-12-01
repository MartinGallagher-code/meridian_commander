# Plug-ins

Press **`p`** (or F11) to put the active pane into **plug-in mode**: a menu
lists the discovered plug-ins and the chosen one takes over that pane. Each
plug-in answers to a letter in that menu (just like the presets menu), so once
the list is familiar, opening one is `p` then a single keystroke rather than a
walk down the list. The
plug-in can see the **opposite pane** — its filesystem (local or remote), its
directory and entries — so it can do work on whatever you have open next to
it. `Esc` closes the plug-in and returns the pane to its file listing; `Tab`
still switches panes while a plug-in is open.

## Commands without typing (`F2`)

Most plug-ins take a small vocabulary — `follow`, `verify`, `zip`, `trim` —
rather than free text. Press **`F2`** inside one and it lists what it can do,
each entry on its own letter, with a one-line description. Pick one and it
runs; nothing is typed.

Commands that need more ask for it the same way rather than making you spell it
out:

- a **file** argument (`tail`, `verify`) offers the other pane's
  listing, with an *everything* row for the commands that also work bare;
- a **fixed choice** (`case lower|upper|title`) offers the choices;
- a **column** (`col`, `drop`, `split`) offers the table's own column names,
  read from the file you have selected;
- free text that only you know — a commit message, a rename pattern — puts the
  verb on the input line and leaves the rest to you.

Typing still works exactly as it always did; the menu just builds the same line
for you. Plug-ins whose input is genuinely free text (Find, Grep, JSON push,
Run remote script) have no menu, and the five that run on keys
(Terminal, Processes, Containers, Git, Provost data) never needed one.

## Built-in plug-ins

- **Terminal** — the in-pane terminal (also on the `t` key); a shell in the
  pane's directory, local or over the pane's SSH connection, on a terminal
  emulator that runs vim, less and htop. See *The terminal in a pane* in the
  usage guide.
- **Processes** — a process browser and killer for the pane's host, local or
  over the pane's SSH connection. Auto-refreshing; sort with `c`/`m`/`t`/`p`/
  `n`/`u`, filter with `/`, and kill the process under the cursor with
  `F8`/`k`/`Del` (choosing TERM, KILL, HUP or INT).
- **Containers** — Podman or Docker on this machine: the downloaded images
  and the containers, running ones first (`a` adds the stopped ones), one key
  apart (`i` and `c`). `Enter` opens a shell inside a running container in
  the pane's terminal, `p` pulls an image by name, `f` searches the
  registries, `s` starts or stops a container, `R` restarts it and `F8`
  removes a container or an image after asking. `registry =` in `config.ini`
  sends short names to your own registry. Auto-refreshing; filter with
  `/`, sort with `o`. Local panes only. See
  [Containers](usage.md#containers-podman-and-docker) in the usage guide.
- **Find in other pane** — recursively search the other pane's directory by
  glob pattern (works on remote panes too).
- **Grep in other pane** — the content-search sibling of Find: recursively
  search the other pane's *files* for text (case-insensitive) or a `re:`
  regular expression, reporting `path:line: match`. Skips binary files and
  works on remote panes too.
- **Compare panes** — diff this pane's directory tree against the other's,
  listing what is only-left, only-right, or differs (by name+size+time, or
  `hash` to compare contents). The *seeing* half of the `s` sync.
- **Disk usage** — size each item under the other pane, biggest-first with a
  bar (an `ncdu`-lite); works over SFTP/SSH too.
- **Find duplicates** — group files with identical contents under the other
  pane (size buckets first, then hash to confirm), and say how much is
  recoverable.
- **Normalise text** — batch-fix line endings (`lf`/`crlf`), tabs (`untabs`),
  trailing space (`trim`) and final newline in the other pane's tagged files,
  with `preview`. Only `lf` and `crlf` change a file's line endings; the other
  rules give back whatever the file arrived with.
- **Tail file** — show the end of a file, once (`tail`) or streaming as it
  grows (`follow`, like `tail -f`), from whichever pane it lives on.
- **Inspect file** — identify the other pane's cursor file from its magic
  bytes and show an offset/hex/ASCII dump of its start.
- **Git** — the other pane's repository on keys, as four lists one key
  apart. **Changes** opens on a summary — branch, upstream, how far ahead or
  behind, the last commit, the stash, and a warning when a merge or rebase is
  half-finished — over the changed files, grouped as conflicted, staged, not
  staged and untracked: `Space` stages or unstages the file (or a whole
  group), `a` stages everything, `Enter` shows its diff, `d` discards its
  changes after asking, `e` edits it, `c` commits with a message, `C` commits
  in the editor and `A` amends. **Branches** (`b`): `Enter` switches, `n`
  makes one, `m` merges, `F8` deletes (never forced). **Log** (`l`): `Enter`
  opens a commit, with its files and each one's diff. **Stash** (`s`): show,
  pop, drop, and `S` stashes. `f`, `u` and `P` fetch, pull and push in the
  background, and offer the pane's terminal when git needs to ask for a
  credential or passphrase; the first push of a branch sets its upstream.
  `:` takes any git command, the old typed words included. Every change
  reloads the file pane next door. Local panes only. See
  [Git](usage.md#git-a-repository-on-keys) in the usage guide.
- **Provost data** — browse a [provost](https://pypi.org/project/provost/)
  store from the other pane's location: datasets as aligned, scrollable,
  filterable tables; the capture log (`l`), each capture with its metadata and
  original output; and `s` on a dataset row to see the exact captured input
  behind its `#N` index (provost's provenance). The store is found the way
  provost finds it — the pane's directory (or any parent, including the store
  you are standing inside), a controlled parent's `.provost`, or `~/.provost` —
  and read through the pane's filesystem, so remote stores browse like local
  ones. It **follows the other pane**: browse to a controlled directory and the
  view switches to that instance, exactly as running `provost` there would;
  `r` catches up immediately. Moving somewhere with no store keeps the current
  one rather than closing the view. `store =` under `[plugin:provost]` in
  `config.ini` pins it to one place.
- **Multi-rename** — rename the other pane's tagged files in bulk by one rule:
  `replace`, `prefix`, `suffix`, `case` or a `number` template. Prefix a rule
  with `preview` to see the mapping first; a rule that would collide two names
  or overwrite an existing file is refused in full. A rule that only *reorders*
  the set's own names — renumbering a run of files, or swapping two — is
  allowed, and the moves are ordered so none writes over a file that has not
  moved yet.
- **Make archive** — pack the other pane's tagged files and directories into a
  `zip`, `tar` or `tgz` beside them (the counterpart to browsing *into* an
  archive). Works on remote panes.
- **Checksum / verify** — hash the other pane's tagged files (`sha256`, `sha1`,
  `md5`, `sha512`), `write` a `SHA256SUMS`-style file, or `verify` files
  against one, reporting `OK`/`FAILED`/`missing`.
- **SSH doctor** — scan `~/.ssh`, classify each private key's format, and flag
  the legacy ones OpenSSL 3.0 may refuse to load; show what `ssh-add -l`
  reports; and `convert` a key to the modern OpenSSH format (automatically for
  an unencrypted key, backing the original up first; by handing you the
  `ssh-keygen` line for an encrypted one).
- **JSON push** — delivers each line of input as JSON to a TCP listener on a
  remote server (via an SSH channel, so the listener can stay on loopback)
  and shows the reply.
- **Run remote script** — on each input, copies a configured local script to
  a remote directory over SSH, runs it with the input as arguments, and shows
  its output.
- **Profile table**, **Clean table**, **Build dataset** — the data plug-ins
  for CSV/TSV/JSON-lines files; see the [data tools tutorial](DATA_TOOLS.md)
  for a step-by-step walkthrough.

## Writing a plug-in

Drop a `.py` file into `~/.config/meridian-commander/plugins/` (or into
`meridian_commander/plugins/` inside the source tree — both are scanned, plus
any extra directories listed in the config file). A complete plug-in is:

```python
from meridian_commander.plugin_api import InputOutputPlugin

class Shout(InputOutputPlugin):
    name = "Shout"
    description = "Uppercase whatever you type"
    prompt = "say> "

    def process(self, line):
        return [line.upper()]
```

`InputOutputPlugin` provides the classic two-part layout: a scrolling output
area on top and an input line at the bottom; `process()` is called on Enter,
and `self.print(...)` emits output at any time. The plug-in context is at
`self.ctx` — `ctx.other_fs`, `ctx.other_path`, `ctx.other_entries()`,
`ctx.refresh_other()` give access to the opposite pane. For full control of
drawing and keys, subclass `PanePlugin` instead.

With [one pane on screen](usage.md#one-pane-at-a-time), a plug-in is shown
beside the other pane for as long as it is open, so it never works on a pane
the user cannot see. A plug-in that has no use for the other pane can say so,
and have the single pane to itself:

```python
class Uptime(InputOutputPlugin):
    uses_other_pane = False
```

Leave it out and the plug-in gets both panes, which is always safe; nothing
else about the contract changes.

A plug-in that takes every key, as the terminal does, can still offer the
application's own pane keys from a menu of its own: `ctx.focus_other()` moves
the keyboard to the other pane (`Tab`), and `ctx.toggle_single()` switches
between one pane and two (`z`). One pane turned on with `toggle_single()` is
the plug-in's zoom, and goes back to two when the plug-in closes.

A plug-in holding work that is not saved can ask before it is closed from
outside: the application calls `may_close()` before it quits and before
something else is opened in the pane, and a plug-in that answers `False` stays
open. The built-in editor in a pane uses it to ask *Discard them?*; the default
answers `True`. It is not asked when the plug-in closes itself.

```python
def may_close(self) -> bool:
    return not self.dirty or dialogs.confirm(
        self.ctx.app.stdscr, "Unsaved", "Discard the changes?")
```

A plug-in that takes typing can show the terminal's cursor where the typing
goes. After each frame the application asks the active pane's plug-in for
`screen_cursor()`, and shows the cursor at the `(row, column)` it returns —
screen coordinates, the ones `draw()` is given — or keeps it hidden for
`None`, which is what the default returns. The editor in a pane uses it. The
name is taken, so do not use it for anything else; `cursor` is free, and the
built-in process and container lists keep their selected row in it. An
answer that is not a pair of ints, a place off the screen, or an exception,
means no cursor.

```python
def draw(self, stdscr, y, x, h, w):
    self.origin = (y, x)
    ...

def screen_cursor(self):
    return self.origin[0] + 1 + self.line, self.origin[1] + self.column
```

The [API reference](api.md) documents `PluginContext`, `PanePlugin` and
`InputOutputPlugin` in full.
