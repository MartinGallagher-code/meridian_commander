# Plug-ins

Press **`p`** (or F11) to put the active pane into **plug-in mode**: a menu
lists the discovered plug-ins and the chosen one takes over that pane. Each
plug-in answers to a letter of its own name, highlighted in it the way the
menu bar highlights its letters: its initial where that is free, otherwise
the first letter of a later word, otherwise another letter it has (`c` is
Cancel's). So once the list is familiar, opening one is `p` then a single
keystroke rather than a walk down the list. The built-ins answer to:

| Letter | Plug-in |
| --- | --- |
| `o` | Compare panes |
| `n` | Containers |
| `f` | Find in other pane |
| `u` | JSON push |
| `m` | Make archive |
| `p` | Processes |
| `s` | SSH doctor |

A plug-in of your own takes its letter by the same rule, so adding one can
move a built-in's. The
plug-in can see the **opposite pane** — its filesystem (local or remote), its
directory and entries — so it can do work on whatever you have open next to
it. `Esc` closes the plug-in and returns the pane to its file listing; `Tab`
still switches panes while a plug-in is open.

## Commands without typing (`F2`)

Some plug-ins take a small vocabulary — `zip`, `hash`, `convert` — rather than
free text. Press **`F2`** inside one and it lists what it can do, each entry
on its own letter, with a one-line description. Pick one and it runs; nothing
is typed.

Commands that need more ask for it the same way rather than making you spell it
out. A plug-in you write can declare that a command takes:

- a **file** argument, offered from the other pane's listing, with an
  *everything* row for a command that also works bare;
- a **fixed choice** (`case lower|upper|title`), offered as the choices;
- something only the plug-in knows, such as a table's column names, offered
  from `command_options`;
- free text that only you know — a key's file name — which puts the verb on
  the input line and leaves the rest to you.

Typing still works exactly as it always did; the menu just builds the same line
for you. Plug-ins whose input is genuinely free text (Find, JSON push) have no
menu, and the two that run on keys (Processes, Containers) never needed one.

## Built-in plug-ins

Seven ship with the app. (The in-pane terminal is not one of them: it opens
on the `t` key; see *The terminal in a pane* in the usage guide.)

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
- **Compare panes** — diff this pane's directory tree against the other's,
  listing what is only-left, only-right, or differs (by name+size+time, or
  `hash` to compare contents). The *seeing* half of the `s` sync.
- **Make archive** — pack the other pane's tagged files and directories into a
  `zip`, `tar` or `tgz` beside them (the counterpart to browsing *into* an
  archive). Works on remote panes.
- **SSH doctor** — scan `~/.ssh`, classify each private key's format, and flag
  the legacy ones OpenSSL 3.0 may refuse to load; show what `ssh-add -l`
  reports; and `convert` a key to the modern OpenSSH format (automatically for
  an unencrypted key, backing the original up first; by handing you the
  `ssh-keygen` line for an encrypted one).
- **JSON push** — delivers each line of input as JSON to a TCP listener on a
  remote server (via an SSH channel, so the listener can stay on loopback)
  and shows the reply.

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
