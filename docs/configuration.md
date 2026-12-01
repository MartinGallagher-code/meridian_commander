# Configuration

Press **`C`** for the configuration menu:

- **Edit configuration** opens `~/.config/meridian-commander/config.ini` in the
  built-in editor (created with commented defaults on first use). `[ui] scheme`
  is the colour scheme; `[ui] editor` is the external editor `F4` should use
  (blank for the built-in one — see below); `[ui] panes` is how many panes
  are on screen at start (below); `[ui] open_in` is `pane` for `F3` and `F4`
  to open in a pane (below); `[ui] listing` is `long` for the mode and
  owner columns (below); `[autosync]` says how often auto-sync looks
  (below); plug-ins read their settings from
  `[plugin:<name>]` sections; `[plugins] dirs` adds extra plug-in directories.
- **Edit a plug-in file** lists every discovered plug-in file (built-in and
  user) and opens the chosen one in the editor.
- **Open user plug-in folder in this pane** jumps the pane to
  `~/.config/meridian-commander/plugins/` so you can manage plug-ins like any
  other files.

Saved locations are kept separately, in
`~/.config/meridian-commander/presets.ini` — see
[Presets](usage.md#presets--saved-locations). They are written by the app (`b`) rather
than by hand, which is why they are not part of `config.ini`. The saved
background commands (`&`) have a file of their own for the same reason,
`commands.ini` ([below](#commandsini--saved-background-commands)).

## `[ui] panes` — starting with one pane

`2`, the default, starts with the two panes side by side. `1` starts with the
active pane at full width and the other kept out of sight, as **`z`** gives
you while running — see [One pane at a time](usage.md#one-pane-at-a-time):

```ini
[ui]
panes = 1
```

Only `1` does this; anything else, blank included, is two panes. `z` and
**Options ▸ Single pane** change it for the session and do not write the file,
the way the hidden-files toggle does not.

## `[ui] open_in` — F3 and F4 in a pane

`screen`, the default, has `F3` and `F4` take the whole terminal until they
close, as they always have. `pane` opens the viewer or the editor in a pane
instead, alone at full width, with `z` (or `Ctrl-]` then `z`) to show the
listing beside it — see
[Viewing and editing in a pane](usage.md#viewing-and-editing-in-a-pane):

```ini
[ui]
open_in = pane
```

Only `pane` does this; anything else, blank included, is full-screen. It covers
the built-in viewer and editor, and an outside pager or editor set below,
which then runs in the pane's terminal. **Options ▸ View and edit in a pane**
switches it and writes the file, since it is a standing preference rather than
a layout for the moment.

## `[ui] trash` — whether F8 offers the trash

`yes`, the default, has `F8` on a local pane offer **Move to trash** first;
`no` has it delete permanently, as it did before the trash existed:

```ini
[ui]
trash = no
```

**Options ▸ Trash on delete** switches it and writes the file. Remote panes and
archives have no trash either way. See
[Deleting to the trash](usage.md#deleting-to-the-trash).

## `[autosync]` — how often auto-sync looks

Auto-sync (`Shift-F9`) checks both directories every `interval` seconds when
both panes are on this machine, and every `remote_interval` seconds when either
is remote, where each check walks both trees over the network:

```ini
[autosync]
interval = 2
remote_interval = 10
```

Neither goes below half a second; a value that is blank or not a number is the
default. It is read when auto-sync starts. See
[Auto-sync](transfers.md#auto-sync-keeping-the-panes-in-step).

## `[ui] listing` — the mode and owner columns

`short`, the default, lists each entry's name, size and time. `long` adds its
mode (`-rwxr-xr-x`) and its owner, between the size and the time:

```ini
[ui]
listing = long
```

**Options ▸ Long listing** switches it while running, and does write the file,
so the choice outlasts the session. Where a pane is too narrow for every
column — two panes on an 80-column terminal — the time gives way first, so
names keep their room. The owner is a name on a local, SSH or FTP pane and a
number on an SFTP one, which is all SFTP says.

## `[ui] editor` — using vi, vim or your own editor

Blank, the default, means `F4` opens the built-in editor. Set it to a command
line in shell syntax and `F4` hands the file to that instead:

```ini
[ui]
editor = vim
```

`vi`, `nano`, `emacs -nw` and `code --wait` all work, as does `$EDITOR` to
follow the environment. Anything the shell would split, this splits the same
way, so an `EDITOR` of `code --wait` arrives as a command and its argument
rather than one impossible filename. A setting that cannot work — unbalanced
quotes, or `$EDITOR` when nothing sets it — is reported when you press `F4`,
and the built-in editor is used for that edit.

**Options > Editor** sets this from inside the app, and warns straight away if
the command you chose is not on your `PATH`. See
[Editing with your own editor](usage.md#editing-with-your-own-editor) for what
happens on a remote pane.

A `%` in a value is an ordinary character, here, in `presets.ini` and in
`commands.ini`: a pager of `less -Ps%f`, an editor of
`vim -c "set titlestring=%f"`, a saved location under
`/srv/reports/100%complete` and a command `printf '%s\n' *` all mean what they
say. The files are read with INI interpolation switched off, since every value
in them is a literal rather than a template.

## `commands.ini` — saved background commands

The commands `&` offers ([Running commands in the
background](usage.md#running-commands-in-the-background)) live in
`~/.config/meridian-commander/commands.ini`, `$XDG_CONFIG_HOME` honoured. The
app writes it (**Add…**, **Edit…**, **Delete…**, and saving a typed command),
and it is plain text, safe to edit by hand — one section per command:

```ini
[http]
command = python3 -m http.server 8000
directory =

[docs]
command = make -C docs livehtml
directory = ~/src/project
```

- `command` is a command line, run by your shell (`$SHELL -c`), so pipes,
  `&&` and `$VARS` work.
- `directory` is where it runs; `~` is your home. Blank (or left out) means
  the active pane's directory when it is started, which must then be a local
  pane. A directory that is not there is reported when the command is
  started, rather than the command running somewhere else.
- The section name is what the menu shows, and what its letter comes from.
  It cannot contain `[` or `]`, or be `DEFAULT`.

The file starts empty, with `python3 -m http.server 8000` as an example in
its comment header. Commands are kept in alphabetical order, in the menu and
in the file, so each keeps its letter; a hand-edited file is re-sorted the
next time the app writes it. Since a command line can carry a token, the
file is created readable only by you. It runs what it says with the same
trust as `config.ini`, and nothing in it runs until you pick it.

A `%` in a value is an ordinary character, here and in `presets.ini`: a pager
of `less -Ps%f`, an editor of `vim -c "set titlestring=%f"` and a saved
location under `/srv/reports/100%complete` all mean what they say. Both files
are read with INI interpolation switched off, since every value in them is a
literal rather than a template.

## `[plugin:git]` — the Git pane

The [Git](usage.md#git-a-repository-on-keys) plug-in reads three settings,
shown here with their defaults:

```ini
[plugin:git]
# seconds between automatic refreshes of the lists
refresh = 5
# seconds a fetch, pull, push, commit, merge or typed command may take
timeout = 120
# commits the log reads at a time
log = 200
```

A repository that takes a noticeable time to read is refreshed less often
than `refresh` says: never more often than every five times as long as the
last read took. Reading the repository (the status, a branch list, a diff)
has a time limit of its own, 30 seconds.

## `[plugin:containers]` — Podman or Docker

The [Containers](usage.md#containers-podman-and-docker) plug-in reads six
settings, shown here with their defaults:

```ini
[plugin:containers]
# auto: Podman if it is installed, otherwise Docker; or podman, or docker
engine = auto
# seconds between automatic refreshes of the lists
refresh = 3
# seconds a listing or a registry search may take
timeout = 10
# how many results a registry search asks for
search_limit = 25
# your own registry, where short names are pulled from and searched;
# empty: the engine's own choice (Podman's registries.conf, Docker Hub)
registry =
# false: Podman does not check that registry's certificate
tls_verify = true
```

Comments go on lines of their own: a `;` after a value is part of the value.
An `engine` that is not installed stops the plug-in from opening, with a
message naming it.

`registry` is the address of a registry of your own: `host`, `host:port` or
`host:port/path`, such as `yard.example.lan:5000/team`. It may be written as a
URL, `https://yard.example.lan:5000/team/`: the scheme and a trailing `/` are
dropped. With it set, a short name typed at `p` is pulled from it, and a term
typed at `f` is searched there; a name that names a registry still goes where
it says ([Your own registry](usage.md#your-own-registry)). A value that is not
an address stops the plug-in from opening, with a message naming the setting;
so does a host with no `.` and no port, such as `yard`, which the engines would
take for a Docker Hub account (write `yard:5000`, or the host's full name).
IPv6 addresses are not accepted.

`tls_verify = false` (also `no`, `off` or `0`) is for a registry served over
plain HTTP or with a self-signed certificate. It makes Podman skip the check
for that registry only, by passing `--tls-verify=false` on its pulls and
searches. Docker is never passed it: list the registry under
`insecure-registries` in Docker's `/etc/docker/daemon.json` instead. An
`http://` in `registry` does not turn checking off on its own. Starting, stopping, restarting and removing are not bound
by `timeout`: they run in the background and may take up to two minutes,
since stopping waits out the container's grace period.
