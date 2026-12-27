# Changelog

Notable changes to Meridian Commander, newest first.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the version numbers follow [Semantic Versioning](https://semver.org/).

Releases before this file existed are reconstructed from the commit history,
so they group what shipped rather than reproducing every commit. Dates are the
day the version was cut.

From 1.5.0 on, every pull request into `main` moves the version and adds its
own section here, so not every version below is published to PyPI.

## [2.0.4] — 2026-12-24

The tests only; the program is unchanged.

### Fixed

- **The test suite no longer hangs now and then on Linux.** (MC-047) A CI job
  sometimes stopped inside `curses.initscr()` until its 15 minutes ran out.
  On a curses that has already started, `initscr()` repaints the last screen
  while holding the GIL, and the thread that emptied the pseudo-terminal
  could not run, so once the terminal's buffer was full each waited for the
  other. A process empties it now.

## [2.0.3] — 2026-12-23

### Fixed

- **A move between two disks works when both panes share one backend.**
  (MC-044) A background move between two local panes, and a foreground one
  after `=`, was always a rename, which the system refuses from one disk to
  another (`Invalid cross-device link`). It is now a copy followed by deleting
  the source, with the same questions, permissions and links as a move between
  two different panes; the source stays if the copy fails or is cancelled. A
  move the system can rename is still a rename.
- **A copy or move onto a link to its own source is refused.** (MC-044) On the
  local disk, a target that was a symbolic or hard link to the source emptied
  it when it was opened for writing, and a move then deleted it.
- **Extract (`x`) asks before it replaces a file.** (MC-045) Extracting an
  archive a second time used to put its files over your edits without a word.
  It now asks with the copy's own dialog and choices, and the status line says
  how many existing files were kept.
- **Choosing something from the Options menu keeps the comments in
  `config.ini`.** (MC-046) Only the setting's own line changes; the whole file
  used to be rewritten without its comments. A choice made before there is a
  file writes the commented defaults with it. A file with an error that keeps
  the setting from being changed safely is now left alone, and the status line
  says the choice could not be saved.
- **`--help` and the full-screen shell's refusal name SSH.** (MC-046) Both
  spoke of SFTP alone, though SSH panes work too.

## [2.0.2] — 2026-12-17

### Changed

- **`CLAUDE.md` no longer links the private ticket board.** (ST-049) The
  line that linked it now says the board is private and that only public
  things are linked. Nothing in the program changes.

## [2.0.1] — 2026-12-15

### Added

- **A contributor licence agreement, `CLA.md`.** (MC-043) Meridian
  Commander is GPL-3.0-or-later and may also be offered under commercial
  licences, so every pull request now needs its author's agreement to it,
  which lets a contribution be offered both ways; contributors keep their
  copyright. It is shared_tools' `templates/CLA.md`, unchanged.
  `CONTRIBUTING.md` says how to agree, the pull request template carries
  the line that agrees, the README's *Contributing* section links it, and
  the sdist ships it beside `CONTRIBUTING.md`. Nothing the program does
  changed.

## [2.0.0] — 2026-12-14

### Removed

- **Fifteen plug-ins are gone from the plug-in menu (`p`).** (MC-042)
  Build dataset, Checksum / verify, Clean table, Disk usage, Find
  duplicates, Git, Grep in other pane, Inspect file, Multi-rename, Normalise
  text, Profile table, Provost data, Run remote script, Tail file and
  Terminal. Seven stay: Compare panes, Containers, Find in other pane, JSON
  push, Make archive, Processes and SSH doctor. This is a major version
  because each of the fifteen worked in 1.31 and now does not exist.
  - **The terminal itself stays.** `t` still opens a terminal in the pane,
    and the background commands (`&`), a program run in a pane and a
    container's shell are all still built on it; it is only no longer an
    entry in the plug-in menu.
  - **Their settings go too.** A new `config.ini` no longer has
    `[plugin:run_remote_script]`, `[plugin:csv_profile]`,
    `[plugin:csv_clean]` or `[plugin:csv_build]`; such sections in an
    existing file are left alone and ignored. A user plug-in that imported
    one of the removed modules, or the private `plugins._tabular` helpers,
    fails to load and is listed as such in the menu.
  - **The `data` extra and pandas are gone**: only the data plug-ins used
    them. `pip install "meridian-commander[data]"` now installs the app with
    a warning that there is no such extra.
  - **The manual loses** the data tools tutorial, the Git section of the
    usage guide and its `[plugin:git]` settings; the README and the website
    lose the Git feature.

### Changed

- **Every plug-in answers to a letter of its own name, highlighted in it.**
  The plug-in menu draws each letter inside the plug-in's name, as the menu
  bar draws its hot letters, instead of in a column down the left. A name
  whose initial is taken gets the first letter of a later word, and failing
  that another letter it has, rather than whatever the alphabet had spare
  (in 1.31, `l` for Containers and `y` for Terminal). The seven:
  Compare panes `o` (was `h`), Containers `n` (was `l`), Find in other pane
  `f` (was `o`), JSON push `u`, Make archive `m`, Processes `p` and SSH
  doctor `s`. `c` is still Cancel's.
- **The menu's descriptions are whole.** Each row was cut at 56 columns
  wherever that fell ("…on this pane's ho"); the built-ins' descriptions are
  rewritten to fit, and one of your own that is too long is cut at a word,
  with "...".

## [1.31.2] — 2026-12-12

### Changed

- **The README and the manual point to the book.** (MC-039)
  *Meridian Commander: A Guide and Reference*, a guide by task and the full
  reference built as a paperback and an eBook, is in the books repository
  (`meridian-commander/`), pinned to 1.31.1. The README's links at the top and
  the manual's "Elsewhere" list now name it. Nothing in the app changed.

## [1.31.1] — 2026-12-09

### Changed

- **A new website, in the app's own Turbo Vision look.** (MC-038)
  <https://martingallagher-code.github.io/meridian_commander/> is now the
  program's desktop: a grey menu bar with a clock, the shaded blue desktop,
  framed windows with hard shadows, and the F-key bar, whose digits work as
  they do in the app. Options ▸ Colours switches the whole page, pictures
  included, between turbo, midnight and mono, and remembers the choice.
  - **Every picture is the running app**, taken by `site/shots.py` when the
    site is published: the app on a pseudo-terminal, against a fixture
    project, read back through its own terminal emulator and drawn cell by
    cell as SVG. The right-hand pane is a real SFTP server (an `sshd` the
    script starts on 127.0.0.1), and the clock and dates are pinned, so the
    same commit gives the same pictures. Nine screens in the tour (menus,
    copy, sync, the viewer, a terminal in a pane, find, Markdown, an image
    and a floor plan), and a recorded run that tags two files and copies
    them to the server, asking before it replaces one, plays in the first
    screen.
  - **All 54 features** in the README's list are on the page, grouped as the
    app's menus are, each with the key that does it. `site/build.py` refuses
    to build when a README feature is missing from the page, a key is not
    one the app's F1 help names (or a plug-in's letter), a link or picture
    goes nowhere, or anything would load from another origin.
  - **Published at each release**: `.github/workflows/pages.yml` runs after
    `publish.yml` has published to PyPI, so the site shows the version pip
    installs. On every pull request it takes the pictures, builds the site
    and checks it in Chromium at 1440 and 390 pixels in each scheme, without
    publishing.
  - **The manual** on Read the Docs gets the same look: Turbo C++'s help
    window over its theme (`docs/_static/tv.css`), the dial as its logo and
    favicon, and the site's own picture of the panes on its front page.
  - The hand-made site (`docs/index.html`, `docs/style.css`) and its ten
    PNGs from before 1.3.0 (`docs/assets/`, 1.9 MB) are gone, and the
    manual's sources are no longer published on the website.

## [1.31.0] — 2026-12-01

### Changed

- **The Git plug-in runs on keys.** It was a prompt to type git's verbs
  into; it is now a pane of lists with a cursor, the way Containers and
  Processes work, over the repository the other pane is in. (MC-037)
  - **Changes**, where it opens: the summary it already had (branch,
    upstream, ahead/behind, remote, last commit, stash, a half-finished
    merge or rebase) over every changed file, grouped as conflicted, staged,
    not staged and untracked. `Space` stages or unstages the file under the
    cursor (on a heading, the whole group; on a conflicted file, marks it
    resolved), `a` stages everything, `Enter` shows its diff (staged or not,
    as the row is; a new file as all added), `d` discards its changes after
    a question that names it, `e` opens it in the editor. `c` commits what is
    staged with a one-line message, `C` commits in the editor in the pane's
    terminal, and `A` amends the last commit, keeping its message unless you
    change the subject, and warning when it is already pushed.
  - **Branches** (`b`): local and remote, with upstream and ahead/behind.
    `Enter` switches (a remote branch gets a local one following it), `n`
    makes one from HEAD, `m` merges one into the current branch, and `F8`
    deletes one after asking, with `git branch -d` only: an unmerged branch
    is refused, never forced.
  - **Log** (`l`): the commits with the graph. `Enter` opens one, with its
    message and the files it changed; `Enter` on a file shows its diff in
    that commit. It reads 200 commits and more when the cursor reaches the
    end.
  - **Stash** (`s`): `Enter` shows an entry, `p` pops it, `F8` drops it
    after asking; `S` stashes, from anywhere.
  - `f`, `u` and `P` fetch, pull and push **in the background**, so the
    lists stay usable, with the same rules as before: git is never left
    waiting for a prompt, each has a time limit, and the first push of a
    branch sets its upstream and says so. When one fails because git wanted
    to ask something (a credential, a passphrase, an unknown host key) or ran
    out of time, the pane offers to run it again **in the pane's terminal**,
    where git can ask. That was the one thing the old plug-in said it could
    not do.
  - `:` takes a typed git command, and the words the plug-in took before
    (`log 5`, `add .`, `commit a message`, `unstage`, `stash`, `pop`,
    `push`) still mean what they meant; anything else goes to git as typed.
    The `F2` menu is gone with the prompt it filled in.
  - Every change reloads the file pane next door, and the lists are read
    again every few seconds and whenever the other pane moves.
  - A file name from the list reaches git after `--` with pathspec patterns
    off, and names are read with `-z`, so spaces, tabs, quotes, newlines and
    names like `-f` or `:(glob)*` are handled exactly.
  - `[plugin:git]` in `config.ini` sets the refresh interval, the time
    limit, and how many commits the log reads at a time.

## [1.30.0] — 2026-11-25

### Changed

- **A missing `paramiko` now says exactly how to install it.** Connecting
  over SFTP or SSH, or running an SSH plug-in, on a Python without
  `paramiko` used to say "pip install paramiko", and on many machines that
  `pip` belongs to a different Python from the one running Meridian, so the
  install succeeded and the error stayed. The message now gives the command
  for the right Python by its full path, on a line of its own --
  `/usr/local/bin/python3 -m pip install paramiko`, the path quoted when it
  has a space -- and says to connect again afterwards. A `paramiko`
  installed while Meridian runs is found on the next connect, without a
  restart. (MC-035)
- **The install instructions lead with SSH.** The README and the manual's
  installation page give `pip install "meridian-commander[ssh]"` first, as
  the install to use, and describe plain `pip install meridian-commander` as
  local and FTP only; the manual gains *Adding SSH support later*.
  `paramiko` stays optional: a plain install still needs nothing beyond the
  standard library, and the `ssh` and `sftp` extras are unchanged. A test
  now fails if `paramiko` is ever listed outside those extras. (MC-035)

## [1.29.0] — 2026-11-24

### Added

- **Auto-sync** (`Shift-F9`, `S`, or **Command ▸ Auto-sync panes**) keeps the
  two panes in step until it is stopped. It refuses what `F9` refuses (find
  results, one directory inside the other) and an archive, asks first about
  a pane that looks large, and starts with an ordinary `F9` pass, plan and
  all. Then it checks both trees every 2 seconds (10 when either pane is
  remote; both set under `[autosync]` in `config.ini`), on a thread and
  connections of its own, so the panes stay usable. A file new or changed
  on one side is copied to the other, keeping its time, once it has held
  still for two checks; when only one side changed, that side wins, and
  when both did the newer wins and the other goes to the trash. A file
  deleted or renamed on one side, which the last check saw on both, goes to
  the trash on the other side once it has been gone for two checks -- the
  desktop's trash on a local pane, `~/.meridian-trash/<date>/<its path>` on
  a remote one -- and never on the first check; a folder emptied that way,
  and gone from the other side, is removed. A trash inside a synced folder
  is left out. Failures are counted on the bar, not retried until the file
  changes, and read in full in `J`; a dropped connection is dialled again at
  each check, with nothing copied or deleted meanwhile; a side whose folder
  is suddenly empty (an unmounted disk) is not mirrored. While it runs an
  AUTO-SYNC bar on the status line says what is kept in step and how it is
  going, both pane frames take a colour of their own, and the function
  bar's `9` reads **Stop**. It stops on `F9` or `Shift-F9`, `c` in `J`,
  either pane changing directory or connection, and quitting (a copy under
  way is given five seconds, then cancelled and removed), and the status
  line says why. `F9`'s one-off sync is unchanged. (MC-034)

## [1.28.0] — 2026-11-24

### Added

- **Join two tables** (`K`, or **Command ▸ Join two tables on their
  columns**). The table each pane is offering opens side by side -- File A,
  the left pane's, top left; File B, the right pane's, top right -- above the
  rows they make joined, across the bottom half. `m` marks the cursor's column
  as a join column in either file; several pair up in the order marked, each
  header shows its place (`1:id`), and the output's title says the pairing
  (`Joined on A.id = B.uid`). The output is every combination of matching
  rows (a value twice in A and three times in B gives six), its columns A's
  and then B's, named `A.…` and `B.…`. `o` keeps the matches only, or those
  and every row of A, or those and every row of both; `e` matches the exact
  text, or ignoring case and spaces at either end, or that and numbers by
  value (`7` = `7.0` = `007`, compared exactly). A row whose join cells are
  all blank matches nothing. All three regions are table browsers, so each
  filters, sorts, shows a record or a summary and saves (`F2`) as any table
  does; the output is made from the rows each file shows, in their order, so
  a filter in File A narrows the join, and the files' cursors follow the
  output's to the rows it came from. `Tab`/`Shift-Tab` move between them, `z`
  zooms one to the whole screen, `F1` lists the keys. A join past 50,000 rows
  stops there and says so, as does a file only partly read; a terminal
  smaller than 40x10 says it is too small. Build dataset's `join <key>` is
  unchanged. (MC-033)

## [1.27.0] — 2026-11-23

### Changed

- **The help (`F1`) shows all of itself.** It was one block of text, and the
  message box it was shown in kept only the lines that fitted on the screen:
  on an 80x24 terminal, 17 of its 143 lines, with nothing to say the rest
  existed. It is now laid out in titled sections (moving around, tagging,
  working on files, panes and views, the viewers by file type, background
  work, the Options menu, the function keys and their aliases, the mouse),
  in two columns side by side on a terminal 151 columns wide or more and one
  column below that. Whatever does not fit scrolls: `↑`/`↓` or `j`/`k`,
  `PgUp`/`PgDn` and `Home`/`End`, with a scrollbar and the position in the
  footer. `Esc` or `Enter` closes it; every other key leaves it open, so a key
  pressed to scroll never throws it away. Every key and fact it gave before
  is still there, and `Ctrl-T`, which was listed twice, is listed once.
  (MC-032)
- **A message taller than the screen scrolls** instead of being cut off. The
  same keys move it, a scrollbar and the footer show where it is, and `Esc`
  or `Enter` closes it. A message that fits looks and closes as before, with
  any key. (MC-032)

## [1.26.0] — 2026-11-17

### Added

- **Your own registry for Containers.** `registry =` under
  `[plugin:containers]` in `config.ini` names a container registry of your
  own, such as `yard.example.lan:5000/team`, written either as the engines
  take it or as a URL (`https://…/`, whose scheme and trailing `/` are
  dropped). With it set, a short name typed at `p` (`myapp:1.2`, `team/app`)
  is pulled from that registry, and a term typed at `f` is searched there; a
  name that names a registry (`quay.io/podman/hello`, `localhost/x`,
  `host:5000/x`) still goes exactly where it says, by the engines' own rule.
  The caption names the registry, and the `pull>` and `find>` prompts show
  where a short name is going before `Enter` sends it. After the pull, the
  images list comes back on the image from that registry, not a same-named
  one from another. Left empty, the default, nothing changes. (MC-031)
- `tls_verify = false` under `[plugin:containers]`, for a registry on plain
  HTTP or with a self-signed certificate: Podman is passed
  `--tls-verify=false` on pulls and searches from that registry and no
  other. Docker is never passed it; its daemon's `insecure-registries`
  decides. An `http://` in the address never turns checking off by itself.
  (MC-031)

### Changed

- A `registry` that is not an address (spaces, a leading `-`, a query
  string, a capital letter in the path, a port out of range, a `;` comment
  after the value) stops Containers from opening, with a message naming the
  setting, as a bad `engine` does. So does a host with no dot and no port,
  such as `yard`, which the engines would take for a Docker Hub account.
  (MC-031)
- With a registry set, a Docker search result is pulled from the registry
  it was found in: Docker names results by their path there (`team/app`),
  which on its own would have meant the configured registry or Docker Hub.
  A search that the registry answers with a complaint and no results shows
  the complaint, not "nothing found". (MC-031)

## [1.25.1] — 2026-11-16

### Fixed

- Opening the **Processes** plug-in ended the program with `TypeError: 'int'
  object is not callable`, and so did opening **Containers**. Since 1.21.0
  each frame asked the active pane's plug-in where the terminal's cursor
  goes by calling any attribute named `cursor`, the hook the editor in a
  pane answers. Both lists keep their selected row in `cursor`, so the
  first frame called `0()`, outside the guard a plug-in's `draw()` has.
  Both open and redraw again, from local and SSH panes. (MC-030)
- The hook is now `PanePlugin.screen_cursor()`, declared on the base class
  with a default of `None` and documented for plug-in authors, and `cursor`
  is the plug-in's own again. A hook that is missing, is not a method or
  raises, an answer that is not a pair of ints, and a place off the screen
  all mean no cursor now, instead of an end to the program. The editor in a
  pane places and hides the cursor as before. (MC-030)

## [1.25.0] — 2026-11-16

### Added

- **Save the table's view as a file** (`F2`, or `Ctrl-S`, in the table
  browser). What the screen shows is written as a new file: the rows the
  filters keep, in the sort's order, the columns not hidden, and the header
  row while it is shown. Frozen columns are saved in place, the `#` comment
  lines above the table are left out, and cells are written as the file has
  them, not as drawn. It asks for the name with one filled in —
  `results.view.tsv` beside `results.tsv`, numbered (`results.view2.tsv`)
  when taken — and `Esc` cancels. The name's extension sets the format:
  `.tsv`/`.tab` tab-separated and `.psv` pipe-separated, unquoted, as the
  browser reads them; `.csv` through the `csv` module, so a comma, quote or
  line break stays in its cell (a `.csv` saved from a semicolon CSV keeps
  its semicolons); any other name keeps the source's format. A cell a
  `.tsv`/`.tab`/`.psv` cannot hold — its delimiter or a line break, which a
  CSV cell can have — is not mangled: the save is refused, naming the first
  such cell by row number and column name, and `.csv` is suggested. An
  existing file is replaced only after a yes, and the file being browsed is
  never written over, by any name (a link to it included). The footer then
  says what was written ("wrote 1,204 rows × 7 columns to
  results.view.tsv"), and the pane listing that directory shows the file —
  at once when the table is in a pane, or when it closes, full-screen or
  opened from quick view. (MC-029)
- The file goes through the pane's own backend, so a view saves on SFTP, SSH
  and FTP panes as on local ones; a write that fails, a remote close that
  fails included, says why and leaves the table on the same view. Inside an
  archive (a new file would rewrite the whole archive) or a local directory
  you cannot write to, the other pane's directory is offered instead, with
  the whole path and a line saying why; if that cannot be written either, it
  says so. A table read only in part (`[truncated]`) can still be saved: the
  prompt says only the rows read can be, and how many, and the footer
  repeats it. (MC-029)
- **The same key in the spreadsheet grid** saves the sheet on the screen —
  not the others — as `<book>.<sheet>.tsv` (or `.csv`, `.psv`, by the name
  given), with the values as the grid shows them and every row as wide as
  the widest; a cell a `.tsv` cannot hold is named by its reference
  (`B7`). (MC-029)
- `dialogs.prompt` takes `notes`: lines said under the field, which the save
  prompt uses for the truncated-table and other-pane caveats.

### Changed

- The table browser's footer reads `=/! value` rather than `=/! this value`,
  so `F2 save` still fits on an 80-column screen beside a short cell.
- `derive_output_path` (the `name.tag.ext` sibling, numbered if taken) and
  `write_bytes` (a write whose failed close counts as a failure) moved from
  `plugins/_tabular` and `plugins/_io` to the new core module `saveview`, so
  the browsers need not import a plug-in module; the plug-ins hand them on
  under their old names, so nothing that calls them changed.

## [1.24.0] — 2026-11-16

### Added

- **Commands in the background** (`&`, or **Command ▸ Background commands…**).
  A long-running command — `python3 -m http.server`, a dev server,
  `tail -f`, a watcher — runs in a directory you choose while both panes keep
  working. The menu lists the saved commands alphabetically, each with a
  letter of its own as the presets have, and starts one at once in its own
  directory, or in the active pane's when it names none; then **Type a
  command…**, which runs a command line in the active pane's directory and
  offers to save it, and **Add…**, **Edit…** (in place, renaming included)
  and **Delete…** (after asking). The command line is run by your shell, so
  pipes, `&&` and `$VARS` work. In a pane listing find's hits (1.22.0) the
  active pane's directory is the one searched. (MC-027)
- Each command has a terminal of its own, a pty in a process group of its
  own, whose output is read on a thread of its own — so a command that writes
  a lot never stops on a full terminal, whether a pane shows it or not, or a
  dialog, the editor or the full-screen shell has the screen. Its screen and
  the last 2,000 lines of history are kept. (MC-027)
- Running commands are listed in the jobs list (`J`) after the copies and
  moves, numbered `&1`, `&2`, with their state and directory. `Enter` shows
  one's terminal in the pane, at the pane's size, with the `t` terminal's
  emulator, keys and `Ctrl-]` menu: `Ctrl-]` `q` hides it again and leaves it
  running, `Ctrl-]` `k` (or `k` in the list) stops it after asking. Stopping
  ends the whole process group — `SIGTERM`, then `SIGKILL` two seconds later —
  so a server's workers go with it. A command is shown in one pane at a time;
  asking for it in the other pane moves it. (MC-027)
- An ended command stays listed as `exited (status N)`, `killed (SIG…)` or
  `stopped`, with its last screen and history still readable, until `d`
  removes it or it is started again; the status line says when one ends, and
  counts those running beside the jobs. (MC-027)
- **Quitting** with commands running asks first, naming them, and stops them
  all; so does an exception or `Ctrl-C` on the way out, with an `atexit`
  safety net besides, so nothing Meridian started is left running after it.
  (MC-027)
- Saved commands live in `~/.config/meridian-commander/commands.ini`
  (`$XDG_CONFIG_HOME` honoured), handled as `presets.ini` is: one section
  each, alphabetical and re-sorted on the next write, `%` taken literally, bad
  names refused. It starts empty, with `python3 -m http.server 8000` as an
  example in its header, and is created readable by its owner only. (MC-027)
- Commands run on this computer: from an SFTP, SSH, FTP or archive pane, a
  typed command, or a saved one without a directory of its own, is refused
  with a message saying so. (MC-027)

### Fixed

- The terminal in a pane (`t`), and the outside pagers and editors run in
  one, no longer hand the program a `LINES` or `COLUMNS` that only the C
  library held. GNU readline, once anything in the process imports it,
  exports both into the environment where Python's `os.environ` never sees
  them, so removing them there missed them, and the program was pinned to
  that size (24×80) instead of following the pane. They are now unset in
  the child as well. Background commands start the same way. (MC-027)

### Changed

- The pty the terminal plug-in starts its program on is forked by
  `plugins.terminal.spawn()`, which the background commands use too, and its
  size set by `plugins.terminal.set_size()`. No change in behaviour.
- `App.run()` closes the backends however its loop ends, an exception
  included.

## [1.23.0] — 2026-11-16

### Added

- **Containers**, a built-in plug-in for Podman and Docker (`p`, then `l`).
  In a local pane it lists the downloaded images (repository, tag, short ID,
  age, size) and the containers (name, status, image, ports) — the running
  ones, and the stopped ones too on `a` — one key apart (`i` and `c`),
  refreshing by itself and keeping the cursor on the same item by its ID.
  `Enter` on a running container opens a shell inside it (`exec -it ID sh`)
  in the pane's own terminal, with the terminal's `Ctrl-]` menu, zoom and
  scrollback, and leaving the shell brings the list back. `p` pulls an image
  by name in that terminal, with the engine's progress, and puts the new
  image under the cursor; `f` searches the registries and `Enter` pulls a
  result. `s` starts or stops a container, `R` restarts it, and `F8`/`Del`
  removes a container or an image, each asking first with the item's name
  and ID; they run in the background, so a ten-second stop does not freeze
  the screen. Nothing is forced and nothing deletes in bulk: a running
  container is refused with "stop it first", an image with several names
  loses only the one under the cursor, and an engine's refusal is shown as
  it gave it. `/` filters, `o` and `O` sort, `?` lists the keys. Podman is
  used when both are installed; `[plugin:containers] engine = auto | podman
  | docker` chooses, and `refresh`, `timeout` and `search_limit` are read
  too. With neither installed it does not open and says why; an engine that
  cannot be reached shows its own message and that `r` retries, and every
  listing has a time limit. Commands are argument lists, never shell lines,
  and act on IDs; a typed name is pulled only if it is an image name, and a
  search term goes after `--`. SFTP, SSH, FTP and archive panes are refused.
  Standard library only, as before. (MC-028)

### Changed

- **Seven plug-ins answer to a different letter in the `p` menu**, because
  Containers takes `l` (each plug-in gets its own initial when it is free,
  then the next spare letter in order): Find in other pane `l` → `o`, Grep in
  other pane `o` → `q`, JSON push `q` → `u`, Multi-rename `u` → `v`, Profile
  table `v` → `w`, Provost data `w` → `x`, and Terminal `x` → `y` (`t` still
  opens the terminal directly). A test now pins every letter, so the next
  change to them has to say so here too.

## [1.22.0] — 2026-11-16

### Added

- **Find's hits in a pane** — Midnight Commander's *panelize*. `p` in the
  Find files list, or **Command ▸ Find files to pane…** (which skips the
  list), lists every hit in the pane by its path below the directory searched
  — `run_07/out/results.tsv` — under a caption naming the pattern, the count
  and the place, with `(truncated)` when find stopped at its 2,000. The pane's
  own keys then work on the real files: tagging (`Insert`/`Space`, `+`, `\`,
  `-`, `*`), the filter and the search, on the whole path; `F3`, `F4`,
  `Ctrl-Q`, `h`, `w`, `a`, `l`, `r`, `x` and `Enter`; `n` and `F7`, offered the
  hit's directory, whose new file joins the list; `F8`, to the trash or for
  good; and `F5`/`F6`, in the background too, which keep each hit's path
  under the target and make the directories it needs, so run trees whose every
  run has the same file names stay apart. A hit inside a tagged directory goes
  with it. What a move or `F8` removes leaves the list, the cursor holding its
  place. `Ctrl-R` checks the list — one listing for each directory that holds
  hits, not a round trip for each — and drops what has gone, without
  searching again. `<`, `Backspace`, `..` or any move gives the pane a
  directory again; back and forward skip the list, which is never recorded as
  a place. `F9`, `D`, `u`, and a plug-in that works on the other pane, refuse
  it with a message. Local, SFTP, SSH and FTP panes and archives alike.
  (MC-026)
- `Panel.path_of()`, the one way from a listed name to a path, and
  `Panel.show_results()`, `leave_results()`, `recheck()` and `reload()`;
  `util.truncate_middle()`.

### Changed

- Every action that reached an entry — 18 places in `app.py`, and more in the
  panel, quick view and head + tail — asks `Panel.path_of()` instead of joining
  the pane's directory and the name itself, and a typed name goes through
  `Panel.resolve()`. A test fails if one joins them by hand again. Nothing
  changes in a directory. (MC-026)
- A program `Enter` runs starts in the directory its file is in: the pane's,
  as before, unless it is a find result.

### Fixed

- A footer too long for its pane — a long name under the cursor in a narrow
  pane — was written over the frame's bottom-right corner.

## [1.21.0] — 2026-11-13

### Added

- **`F3` and `F4` can open in a pane** (**Options ▸ View and edit in a pane**,
  or `[ui] open_in = pane`; full-screen stays the default). The viewer or the
  editor opens in the other pane, alone at full width; `z` in a viewer, or
  `Ctrl-]` then `z` anywhere, shows two panes — the file beside the listing it
  came from — and back. `Ctrl-]` then `Tab` gives the listing the keyboard and
  `Tab` comes back; `F3` on the next file there shows it in the same view,
  keeping the panes as they are. Closing it gives the pane its listing back,
  puts the panes back as they were before `F3`, and returns the keyboard to
  the listing. When the other pane is busy with a terminal or a plug-in it
  opens in this one, and with both busy, full-screen. All nine viewers keep
  their own keys in a pane; a picture is drawn in half-blocks there, and
  `Enter` or `g` shows it full-screen with its pixels. An outside pager or
  editor (**Options ▸ Viewer**/**Editor**) runs in the pane's terminal and
  closes with it, a remote file on a private copy written back when it
  changed. (MC-025)
- **Unsaved edits in a pane are asked about** before the application quits
  (`F10`, `q`, `Ctrl-C`, **File ▸ Exit**) and before something else is opened
  over them, and `F5`, `F6`, `F8` and `r` refuse to copy over, move, delete or
  rename a file open with changes not saved, or open in an outside editor
  still running. (MC-025)
- `PanePlugin.may_close()`: a plug-in may ask before it is closed from outside,
  and answer `False` to stay open. `config.open_in_pane()` and
  `save_open_in()`; `extedit.Session`, the fetch, run and write-back of an
  outside program cut into steps a pane can wait on.

### Changed

- Every viewer keeps its keys in `handle_key(key, stdscr, height, width)`, and
  `run()` is a thin loop over it (`util.run_full_screen`), so the same keys
  drive a viewer full-screen and in a pane. No change in behaviour.
- The terminal plug-in can run a given program instead of the shell, keeps
  its exit status, and reports a program that cannot be run on its own screen.

## [1.20.0] — 2026-11-13

### Added

- **`T` points a pane at the trash** (also **Command ▸ Trash folder** and
  **Trash folder** on the right-click menu), and `<` brings it back. It is the
  trash `F8` uses from where the pane is: on Linux and the BSDs the trash's
  `files/` directory — `$XDG_DATA_HOME/Trash/files`, or the disk's own
  `.Trash/<uid>` or `.Trash-<uid>` from a pane on another disk that has one —
  and `~/.Trash` on macOS. From a remote pane or an archive it switches to
  this computer's home trash, as a local preset would. Looking makes a home
  trash that is not there yet (mode 0700, as `F8` would) but never creates
  anything on another disk. A trash that cannot be listed leaves the pane
  where it was, with the reason; on macOS a refusal says how to give the
  terminal Full Disk Access. (MC-024)
- `trash.trash_location()`, `trash_root()`, `info_file()` and `forget()`:
  where to look, whether a directory is in a trash, and an item's
  `.trashinfo`, with no side effects beyond the home trash.

### Changed

- **`F8` inside the trash offers only Delete permanently**, and an item at the
  top of `files/` goes with its `.trashinfo`. Before, **Move to trash** there
  renamed the item inside the trash (`a.txt` to `a.2.txt`) and left its old
  record describing nothing. (MC-024)
- A pane that cannot go where it was asked now keeps the reason in
  `Panel.failure`; `Panel.error` loses it when the rollback lists the old
  place again.

## [1.19.0] — 2026-11-12

### Added

- **A floor plan browser for `.dc` datacenter layouts.** `F3` on a layout
  written for datacenter_visualization draws the floor it describes rather
  than its text: the whole site, a line of cells per row with every rack
  filled as far as it is full and coloured by what it mostly holds; `Enter`
  zooms in to a row of racks standing side by side in half-blocks, then to one
  rack, U by U, every device in its slot and named. The arrows walk the floor
  rack by rack and row by row, `Backspace`/`Esc` zoom back out, an inspector
  shows the element under the cursor (path, slot, what it holds, attributes
  and tags, inherited ones marked `^`), and `c` colours by role, tag, model or
  not at all, with a legend. Without 256 colours the floor is drawn in
  letters. Quick view (`Ctrl-Q`) shows it too. (MC-023)
- **Meridian reads `.dc` itself** (`meridian_commander/dclayout.py`): nesting,
  every range form, placeholders and their widths, `{seq}` and `seq=`, `if=`,
  inheritance, `model` lines and rack slotting, by dcviz's rules and held to
  dcviz's own answers on its example files element for element. No Node or
  dcviz is needed, so layouts open on SFTP, SSH and FTP panes and in archives.
  `net` and `link` lines are passed over; anything the reader cannot read is
  counted and the first of it named in the footer, never drawn wrong. A
  quarter of a million elements (dcviz's `mega.dc`) opens in about half a
  second, and only a screen is drawn.

### Changed

- A `.dc` file is claimed by its content as well as its name: only one that
  opens like a layout (its first real line starts `dc`, `title` or `model`)
  gets the floor plan, and a `dc` calculator script opens as text, in the
  built-in viewer or your pager, as before. The decision reads the first
  8 KiB. `browsers.has_own_browser` now takes the pane's file system and the
  path rather than a bare name, so the pager rule and `F3` cannot disagree.

## [1.18.0] — 2026-11-10

### Added

- **Copies and moves in the background.** The `F5`/`F6` prompt has a
  **Background** switch (`Ctrl-B`): choose once what to do with targets
  already there (overwrite, overwrite if older, skip) and the panes stay
  usable while the job runs. The status line shows jobs, bytes and speed;
  `J` (**Command ▸ Jobs in this pane**) lists them to pause, resume, cancel or
  read their errors. Jobs between the same two places run one at a time; a
  remote side gets its own connection; archives are left to the foreground.
  Quitting with jobs left asks whether to wait or cancel them. (MC-020)

### Changed

- A copy cancelled part-way through a file now removes that file rather than
  leaving a truncated one behind, in the foreground as in the background.

## [1.17.0] — 2026-11-10

### Added

- **`w` opens the file under the cursor with the system's application**
  (**File ▸ Open with system app**): `open` on macOS, `xdg-open` on Linux,
  `wslview` under WSL. It starts detached, with its output sent nowhere. A
  file on a server or inside an archive is copied into a private (0700)
  directory for this run first, and the copies are removed when Meridian
  exits; edits to a copy are not sent back. A local directory opens in the
  file browser. With no desktop (no `DISPLAY` or `WAYLAND_DISPLAY` on Linux,
  or no opener installed) nothing is run and the status line says why.
  (MC-019)

## [1.16.0] — 2026-11-10

### Added

- **`F8` on a local pane offers the trash.** It asks **Move to trash**,
  **Delete permanently** or **Cancel**. On Linux the trash follows the
  FreeDesktop.org specification — the home trash for the same disk, the
  disk's own `.Trash/<uid>` or `.Trash-<uid>` for another, an info file with
  the original path and date, and names never written over — so the
  desktop's trash can restore what went in; on macOS it is `~/.Trash`, from
  which Finder cannot "Put Back". An item with no usable trash is asked
  about: delete permanently, or skip. **Options ▸ Trash on delete** and
  `[ui] trash = no` turn it off. (MC-018)

### Changed

- **`F8` on a remote pane or in an archive says "This cannot be undone."**
  Nothing else about it changed. (MC-018)

## [1.15.0] — 2026-11-10

### Added

- **`l` makes symbolic links** (also **File ▸ Link…**): one in the other pane
  to the entry under the cursor, or to each tagged one, relative by default
  (`Ctrl-R` in the prompt makes it absolute), with the name editable. On a
  link, `l` changes its target. Both panes must be on one machine; FTP and
  archives say links are not supported there; an existing name is asked about
  and a directory in the way is refused. (MC-017)

## [1.14.0] — 2026-11-10

### Added

- **A natural name order** in the `Ctrl-T` menu: runs of digits compare as
  numbers, so `run_2` comes before `run_10` and `run_100`, and the rest
  compares case-folded as the name order does. Ties fall back to the plain
  name, so `file01` and `file1` always come out the same way round.
  Directories stay first. It is a choice beside the name order, not a
  replacement for it. (MC-016)

## [1.13.0] — 2026-11-10

### Added

- **Quick view: `Ctrl-Q` shows the file under the cursor in the other pane**,
  in the viewer `F3` would open — text, Markdown, documents, decks, sheets,
  tables, PDFs and images — and follows the cursor as it moves. A directory
  shows a summary and a file that will not open says why. Remote files are
  fetched once the cursor settles; a file a viewer reads whole is fetched only
  up to 2 MiB remote or 32 MiB local before it waits to be asked; text is read
  only as far as a pane can use. `Tab` moves into it to scroll, `Enter` opens
  the full viewer, `Ctrl-Q` gives the pane back as it was; single mode shows
  both panes while it is on. Images are drawn in half-blocks there, so no
  Sixel or kitty pixels are left behind when the cursor moves on. Also on
  **Command ▸ Quick view**. (MC-015)

### Changed

- **`Viewer.LIMIT`** is the cap on how much of a file the text viewer reads,
  a class attribute where it was a module constant, so a smaller viewer can
  read less. (MC-015)

## [1.12.0] — 2026-11-10

### Added

- **`a` shows and changes permissions, owner and group** (also **File ▸
  Attributes…**). Nine `rwx` boxes and the octal number, kept in step: the
  arrows and `Space` flip a box, octal digits set all nine. Tagged entries
  that disagree show their mixed bits as `[~]` (and `?` in octal), which stay
  each entry's own unless changed. `o` and `g` change the owner and group where
  the pane can — by name locally and over SSH, by number over SFTP; `r` goes
  on under tagged directories, after asking, without following the links it
  meets, and can be cancelled. Whatever refuses is named at the end. FTP and
  archives say they cannot. (MC-014)
- **Options ▸ Long listing** adds a mode (`-rwxr-xr-x`) and an owner column to
  the panes, remembered as `[ui] listing = long`. In a narrow pane the time
  gives way first. (MC-014)
- **`FileSystem.chown`** with `can_chown`, and `owner` and `group` on
  `DirEntry`: local and SSH listings give names, SFTP gives numbers. (MC-014)

## [1.11.0] — 2026-11-10

### Changed

- **`+` asks for a pattern.** It tagged everything at once; it now asks, as
  Midnight Commander's does, pre-filled with `*`, so tagging every file is
  `+` then `Enter` — and only files, unless the **Files only** switch
  (`Ctrl-F`, on by default) is turned off. `\` untags by pattern instead of
  being a second "untag all"; `-` still untags everything. (MC-013)

### Added

- **Tag and untag by pattern, and invert the tags** — `+`, `\` and `*`, also
  in the File menu. A pattern is a glob or plain text with the search's smart
  case; one that matches nothing says so and changes nothing. They act on
  what the pane shows, never on `..`, and leave a filter's hidden names as
  they were. (MC-013)

## [1.10.0] — 2026-11-10

### Added

- **`F` filters a pane.** It asks for a pattern and the pane then shows only
  the names that match it, and `..`, with the cursor on the first match. Text
  matches anywhere in the name with the search's smart case; `*`, `?` or `[`
  make it a glob. Files and directories alike are filtered, the caption names
  the pattern and how many entries it hides, and an empty pattern or leaving
  the directory clears it; reload, sort and hidden files keep it. It works on
  the listing already in memory, so a remote pane filters without a round
  trip. Also on **Command ▸ Filter…**. (MC-012)
- **A filter hides; it does not untag.** A tag on a hidden entry is kept and
  counted in the caption, `F5`, `F6` and `F8` say how many of their items are
  not shown, and the footer's tagged total includes them. (MC-012)

### Changed

- **`F9`'s "this looks too big" check counts what a filter hides**, since the
  sync walks the whole directory whatever the pane shows. (MC-012)

## [1.9.0] — 2026-11-10

### Fixed

- **`F5` and `F6` no longer replace a file without asking.** A copy or move
  onto a file that was already there wrote over it with no question, a rename
  (`r`, or a move within one filesystem) did the same, every copy came out
  with the default mode — a script copied to a server was no longer
  executable — and a symbolic link arrived as the file it pointed at.
  (MC-011)

### Added

- **Overwrite, skip, or overwrite if older — once or for all.** An existing
  target stops the transfer with both files' sizes and times and asks:
  Overwrite (`o`), Overwrite all (`a`), Overwrite if older (`i`), Overwrite
  all older (`l`), Skip (`s`), Skip all (`n`) or Cancel (`c`, `Esc`). "Older"
  means older by more than sync's two seconds, and an age that cannot be read
  keeps what is there. A directory that is already there is merged, its files
  asked about one by one; a move that skipped anything keeps its source; `r`
  asks before taking a name another file has. `F9` does not ask. (MC-011)
- **Copies keep their permissions.** The nine `rwx` bits travel with each file
  and with each directory the copy makes (set-user-ID and set-group-ID do
  not); a **Keep permissions** switch under the destination field, `Ctrl-P`,
  turns it off for one transfer. FTP and archives cannot take a mode, and the
  status line says how many files arrived without one. (MC-011)
- **Symbolic links are copied as links** wherever both sides can hold one
  (local, SFTP, SSH), with the same target, relative or absolute, dangling or
  not. Where the far side cannot, a link to a file is copied as the file and
  a link to a directory is left, and both are named. (MC-011)
- **`FileSystem.chmod`, `symlink` and `readlink`**, with `can_chmod` and
  `can_symlink` saying which backends have them, for plug-ins too. (MC-011)

### Changed

- **SSH and FTP listings keep each file's mode.** The `ls -l` parser read the
  permission column and threw it away, so an SSH pane could not tell an
  executable from any other file the way an SFTP pane can: `Enter` on an
  executable without a `#!` line there now runs it, as it does on SFTP.
- **A local link that points nowhere is described by itself.** `stat` on one
  answered "no such file", as if nothing were there; it now reports the link,
  as the SFTP backend always has, so a copy can reproduce it and a rename
  knows it is in the way.

## [1.8.0] — 2026-11-10

### Added

- **The viewer colours code and configuration files by their syntax.** `F3`
  on Python, shell (sh, bash, zsh, ksh), YAML, JSON (with JSONC's comments),
  TOML or an INI/`.conf`/`.cfg` file colours its keywords and builtins,
  strings, comments, numbers and constants, the names `def` and `class`
  define, keys and shell variables, and decorators, section headers, YAML
  anchors, aliases, tags and markers -- each in a colour of the scheme's own.
  A file is known by its suffix (in any case), its name (`.bashrc`,
  `Pipfile`, `.gitconfig`) or its `#!` line, `/usr/bin/env` looked through,
  so a script with no suffix is coloured too. Triple-quoted strings,
  here-documents, quotes nested inside `$(...)`, YAML block scalars and
  TOML's multi-line strings and arrays are followed across lines; one that
  never closes colours the rest of the file and nothing worse. Search,
  wrapping, line numbers and sideways scrolling work as on any file, search
  matches drawn over the colour. Any other file is drawn exactly as before.
  The lexers are in a new module, `highlight.py`, standard library only.
- **`c` turns a code file's colour off, and on again.** The footer shows
  `[c]olour` where there is colour to turn off.
- **Seven theme roles for code** (`synkeyword`, `syncomment`, `synstring`,
  `synnumber`, `synname`, `synkey`, `synmark`), with colours in `turbo` and
  `midnight` that stay distinct from one another and from plain text even on
  an eight-colour terminal, and a monochrome fallback: keywords and defined
  names bold, comments dim.
- **A code file over 2 MiB opens plain**, at once, with `[plain: over 2 MiB]`
  in the title, rather than holding up `F3` while it is coloured.
- With an outside pager chosen (**Options ▸ Viewer**), code files go to it
  as before, as plain text without the built-in viewer's colours; the F1
  help and the manual now say so.

## [1.7.0] — 2026-11-10

### Added

- **The table browser finds its way across a wide file.** `F` freezes the
  cursor's column and those left of it at the left edge, behind a rule, so a
  host name stays in view while the other columns pan past; `F` again
  unfreezes. The frozen columns may take up to two-thirds of the screen.
  `-` hides the cursor's column and `+` brings every hidden one back: hidden
  columns are skipped by the arrows and by `/`, counted in the title, and
  left out of a row's record, which names them. `i` summarises the cursor's
  column over the rows the filters keep: what it holds (numbers, ISO dates,
  text), how many rows are empty and how many values distinct; the minimum,
  maximum, mean, median and a ten-range histogram for numbers; and the ten
  most frequent values, where `Enter` keeps the rows holding one and `!`
  hides them. A column counts as numbers in the summary exactly when the
  sort treats it as numbers. (MC-008)

## [1.6.0] — 2026-11-10

### Added

- **`F3` on a TSV or CSV opens a table browser.** The text viewer expanded
  tabs to every fourth column, so a results file lined up only while every
  cell was under four characters, and a CJK cell was out by its double width
  as well. `.tsv`, `.csv`, `.tab` and `.psv` now open in a full-screen table:
  the file's own header pinned over columns sized in terminal cells, numbers
  right-aligned on their decimal points, and neighbouring columns in
  different colours (`c` turns them off). `f` filters by a word or by
  `column op value` (`= != < > <= >= ~ !~`, numbers compared as numbers), and
  filters stack; `=`/`!` keep or hide the rows holding the cursor's value;
  `s` sorts, stably, by the cursor's column; `Enter` shows a row as a record,
  one field per line. TSV is split on tabs without quoting, CSV goes through
  the `csv` module with its delimiter taken from the first line, `#` comment
  lines at the top are set aside rather than read as the header (`#` shows
  them), rows with the wrong number of fields are marked, and the read
  stops at 50,000 rows or 16 MB with `[truncated]` in the title. It works on
  remote panes and inside archives, and the configured pager no longer takes
  these files, as it does not take a spreadsheet. (MC-007)

## [1.5.0] — 2026-11-10

### Changed

- CI's Python 3.9 Linux job runs on `ubuntu-24.04`: `ubuntu-latest` became
  Ubuntu 26.04 in November 2026, and `setup-python` has no Python 3.9 for
  it, so the job stopped before installing anything.
- **Licensing and attribution are now identical across every repository in
  the suite.** The notice said the same thing eleven slightly different ways —
  different badge text, different `--version` wording, five styles of file
  header, and in places a different holder or even a different licence. All of
  it is now one form:
  - **Holder:** `Martin J. Gallagher` everywhere (several places said
    "Martin Gallagher", dropping the middle initial).
  - **Licence:** `GPL-3.0-or-later` everywhere, with `LICENSE` and
    `LICENSES/GPL-3.0-or-later.txt` the same verbatim FSF text in every repo.
  - **File headers:** the two-line SPDX pair
    (`SPDX-License-Identifier` then `SPDX-FileCopyrightText`), replacing the
    `Copyright (C) …` variants and the long inline GPL notices.
  - **`--version`:** the same five-line GNU-style block under every tool's own
    name and version.
  - **README:** the same licence badge and the same `## License` section.
  - **REUSE:** a `REUSE.toml` of the same shape in every repo; `reuse lint`
    passes in all of them.
- **The in-pane terminal's keys belong to the program.** F10 used to close
  the terminal and PgUp/PgDn to scroll it, so htop and mc could not be quit
  and less, vim and man could not page. Now every key goes to the program,
  and **`Ctrl-]`** opens the terminal's own menu in the pane's footer: `Tab`
  switches to the other pane (until now `Ctrl-]` did that on its own), `q`
  closes the terminal, `PgUp` scrolls back, and `Ctrl-]` again sends a
  literal `Ctrl-]`. The mouse wheel scrolls the history rather than sending
  PgUp/PgDn. Shown in the pane's footer, the in-app help, the README and
  the manual.
- **`Esc` no longer lags.** curses waits a whole second after `Esc` by
  default to see whether a key's sequence follows; Meridian now sets 25 ms,
  so leaving insert mode in vim in the terminal pane, or closing a dialog,
  is immediate. An `ESCDELAY` in the environment is left as the user set it.
- **Every change moves the version.** A pull request now raises the version
  in `pyproject.toml` and `meridian_commander/__init__.py` and opens this file
  with its own numbered, dated section, instead of adding to an "Unreleased"
  one that waited for a release; 1.5.0 numbers everything merged since 1.4.0.
  `tests/check_version.sh` checks that the two places and this file agree, and
  a new `version` job in CI fails a pull request whose version is not greater
  than its base branch's. Publishing to PyPI is unchanged, and still a
  person's step. (shared_tools BN-002)

### Added

- **`Ctrl-]` `z` zooms the terminal in a pane to the full width.** vim,
  less, top and htop want all the room there is, and the pane terminal had
  half the width; single mode (`z`) gave it the whole width, but from inside
  the terminal `z` goes to the shell, so getting there took `Ctrl-]` `Tab`,
  `z`, `Tab`. Now `z` is in the terminal's own `Ctrl-]` menu and does what
  `z` does in a file pane: the terminal gets every column (80 on an
  80-column screen, the menu bar, footer, hint line and F-key bar staying
  where they are), the program is told its new size and redraws to fit, and
  `Ctrl-]` `z` again brings both panes back. `Ctrl-]` `Tab` still goes to the
  other pane with the shell kept beside it, and coming back zooms it again.
  Closing the terminal ends a zoom made this way. Plug-ins get the same
  service as `ctx.toggle_single()`. In the menu's footer, the in-app help,
  the README and the manual. (MC-006)

- **`/` searches a pane by name.** Every letter in a pane is a hotkey, so
  there was no way to type a name and get to it. `/` now turns on a search
  mode in which typing is a name: the cursor jumps to the first entry whose
  name contains it (smart case, as in the viewers), `↓`/`↑` or
  `Ctrl-N`/`Ctrl-P` step to the next and previous match with wrap-around,
  and the pane's footer shows the pattern and `2 of 5`, or `not found` in
  the error colour. `Insert` tags the match and moves on; `Enter`, `Tab`,
  the F-keys and the mouse end the search and act as usual; `/` or `Esc`
  ends it in place. No hotkey runs while it is on, the F-keys' digit and
  letter aliases included. It is also **Command ▸ Search by name**, and is
  in the in-app help, the README and the manual.
- **One pane at a time.** `z`, or **Options ▸ Single pane** (ticked while
  on), gives the active pane the whole desktop and keeps the other in
  reserve: its location, connection, history, tags and any plug-in are left
  as they were, and a terminal in it goes on gathering output. The hint line
  says the hidden pane is there and where it is, `Tab` flips to it at full
  width and `Ctrl-U` brings it out. Nothing acts on it unseen: `F5`, `F6` and
  `x` name it in their prompt (*Copy 'notes.txt' to the hidden pane, local:*),
  `F9` marks it `(hidden pane)` in its confirmation, and `=` says where it
  sent it. Anything that works in both panes shows both while it runs, then
  goes back to one: `h`, `Ctrl-]` then `Tab` from a terminal, and every
  plug-in that works on the other pane. A plug-in can set
  `uses_other_pane = False` to have the single pane to itself, as Processes,
  SSH doctor, JSON push, Run remote script and the terminal do; one that
  does not say gets both panes, so user plug-ins work unchanged.
  `[ui] panes = 1` in `config.ini` starts in single mode. (MC-003)

- **The terminal in a pane is a real terminal.** `t` used to give a
  line-printer that dropped colours and cursor movement, so `ls --color`
  lost its colours and vim, less, man, top and htop came out garbled — the
  manual sent you to `!` for them. It now runs a terminal emulator
  (`meridian_commander/vt.py`, standard library only) that implements what
  `xterm-256color` promises: cursor addressing, scroll regions, insert and
  delete of characters and lines, every erase, the sixteen, 256 and 24-bit
  colours with bold, dim, italic, underline, blink and reverse, the
  alternate screen (so vim and less leave the shell's screen as it was), DEC
  line drawing, wide and combining characters, application cursor and keypad
  modes, and the replies programs wait for (cursor position, device
  attributes). The shell is told `TERM=xterm-256color`, locally and over
  SSH. F1–F12, PgUp/PgDn, Home/End, Insert/Delete and Shift-Tab reach the
  program as xterm sends them. The terminal is drawn on the outer terminal's
  own background (usually black), not the pane's blue, on which `ls`
  directories were invisible. Recorded vim, less and top sessions render as
  tmux renders them, and the protections against a `cat` of a binary file
  stay: unterminated sequences are bounded, an unterminated OSC is abandoned
  at a control character, and a flood of output is taken a slice per poll so
  Ctrl-C still gets through. While output flows the pane polls every 10 ms
  instead of 120, so typing echoes at once. (MC-002)

- **Extract an archive in one key.** `x` on a `.zip` or `.tar` (or with
  several tagged) unpacks it into the other pane — also **File ▸ Extract
  archive** and the right-click menu. Each archive lands in a folder of its
  own, named after it, unless everything in it is already inside one folder,
  which is then the folder that lands: `project.zip` arrives as `project/`,
  not `project/project/`, and a zip of loose files does not scatter them
  through a directory that already has things in it. Files keep the dates the
  archive gives them, and a member that will not come out — a tar's symlink to
  somewhere outside it, a device node — is listed at the end instead of
  stopping the rest.
- **Archives can be changed like directories.** With an archive open in the
  other pane, `F5` and `F6` add to it, and a file of the same name is
  replaced; inside one, `F8` deletes, `r` renames, and `F7`, `n`, saving from
  the editor, the Multi-rename plug-in and unpacking into it with `x` all
  work. Neither format can be changed in place, so the archive is rewritten —
  once per operation however many files it touches, built beside the
  original and renamed over it, so a failure halfway leaves the original as
  it was. Its compression, its permissions and members the pane does not show
  are kept, and a member nothing happened to keeps its stored name, date and
  mode. A move deletes its sources only after the copies have been written,
  in either direction, so a write that fails loses nothing. A remote archive
  is rebuilt here and uploaded, and if the upload fails the finished archive
  is kept locally and the message says where.
- **Back and forward through a pane's history.** `<` returns a pane to where
  it was before, and `>` goes forward again (also **Command ▸ Back** and
  **Forward**). Each pane keeps its own history, and every change of place is
  a step — directories, `Ctrl-G`, presets, `F2`, `=`, and going into or out of
  an archive — remembered with its connection and the entry the cursor was on.
  So the panes can be made equal with `=` for a moment and the other pane
  sent back where it was with `<`. A place that is gone is passed over, and
  an archive that was closed is opened again.
- **The Git plug-in opens on a summary, and can push.** The pane used to be a
  prompt that echoed `git`: everything it knew, it knew because you had typed
  a command. It now leads with the state of the repository — branch, upstream,
  how far ahead or behind, what is staged and what is not, the last commit,
  the stash, and a warning when a merge or rebase is half-finished — with the
  changed files under it, redrawn after every command that can change it.
  `switch` (with the branches offered in the F2 menu), `stash` and `pop` join
  the existing verbs, and switching or pulling now reloads the file pane next
  door instead of leaving it showing a tree that no longer exists.
- **`fetch`, `pull` and `push` in the Git plug-in.** They were left out because
  `git` can stop dead waiting for a credential a line-oriented pane cannot
  type, which is a real failure but a fixable one: the prompts are switched
  off so git reports the problem instead of waiting for it, every network
  command runs under a timeout so an unanticipated hang still ends in a
  message, and the common failures come back with a line saying what to do.
  `push` on a branch with no upstream sets one rather than printing the longer
  command for you to retype.
- **A `CLAUDE.md` for Claude Code sessions.** It puts work here on the shared
  ticket board in `shared_tools`, and lists the checks and how to bundle the
  repository. It is not part of the package (`MANIFEST.in` leaves it out).

### Fixed

- **Ctrl- and Alt-arrows did nothing in the terminal pane.** curses reports
  Ctrl-Left, Alt-Left (Option-Left on a Mac) and the rest under numbers it
  hands out when it starts, from the outer terminal's terminfo entry, and the
  terminal had no entry for any of them, so they were dropped: moving a word
  at a time did nothing in vim or at the shell prompt. The terminal now looks
  those numbers up by name when it opens and sends each key as xterm does
  (`ESC [1;5D` for Ctrl-Left) — the arrows, `Home` and `End` with any of
  `Shift`, `Alt` and `Ctrl`, and `Ins`, `Del`, `PgUp` and `PgDn` likewise. A
  terminal that names none of them (screen, vt100) sends its own bytes for
  them, and those reach the program as they came.
- **The mouse wheel did not scroll the terminal pane back,** though the help
  and the manual said it did, and a click on the other pane did not switch to
  it. The terminal took every mouse report as a key it had nothing to send for,
  so the application's mouse handling never ran. Mouse reports now go to the
  application, and one that arrives while scrolled back no longer drops the
  view to the live screen as "any other key" did.
- **An image with many colours was drawn partly in the wrong ones.** On
  ncurses 6 `COLOR_PAIRS` is 65,536 and the image viewer handed out pair
  numbers that high, but a curses attribute holds only eight bits of pair:
  `color_pair(300)` is pair 44, so cells past the 255th pair showed whatever
  an earlier pair held. Pairs now stop at 255, and the image viewer and the
  terminal pane draw from one shared allocator, so neither re-colours the
  other's cells; when they run out the viewer reuses its own first pair, not
  the theme's pair 1.
- **A typed relative path was measured from the wrong directory.** "Go to
  directory" and the `F5`/`F6` destination resolved what you typed against the
  *process's* working directory — wherever the shell that started the
  application happened to be — rather than against the pane. So typing `sub`
  into "Go to directory" looked for a sibling of that, missed the subdirectory
  sitting in the pane, and left the pane where it was; and clearing the
  destination field to type `backup` wrote the copy next to that same launch
  directory, where the pane would never show it. Both now resolve against the
  pane, which is what every other typed name in the application already did
  (rename, make directory, new file, edit-new-file all join to their pane).

- **An FTP download nobody finished reading held a thread for ever.** Chunks
  cross from the transfer thread through a bounded queue, which is what keeps a
  large file from being held in memory — and which means a reader that stops
  early leaves that thread blocked in `put` on a full queue, with nobody left
  to empty it. Stopping early is the common case rather than the exception: a
  cancelled copy, a viewer taking only its first megabytes, "Inspect file"
  taking 256 bytes of whatever the cursor happens to be on. Closing now empties
  the queue and raises out of the callback, so the transfer ends and the thread
  goes. It does not wait while doing it — a server that has stopped sending
  must not be able to wedge the close. (The control connection is still left
  mid-transfer by an abort; that part is inherent, and untestable from here
  without a real server.)

- **A symlink whose name contained `" -> "` was listed under the wrong name.**
  `ls -l` writes `name -> target` and quotes neither half, so a link called
  `weird -> name` comes out as `weird -> name -> target.txt` and splitting at
  the first arrow answered `weird` — a name no file has, which anything acting
  on it would then miss. The size field settles it: for a symlink that is the
  target's length in bytes, and only the real arrow leaves a tail that long.
  (In *bytes*: counting characters is wrong the moment a name is not ASCII, and
  a fuzz over real `ls` output caught exactly that on the first attempt at this
  fix.) A size that lines up with nothing still falls back to the old reading.

- **Typing an accented character corrupted the file.** Keys were read with
  `getch`, which answers in *bytes*: in a UTF-8 terminal one press of `é` is
  two of them, each became a Latin-1 character of its own, and the editor
  saved *those* — so typing `café` wrote `caf\xc3\x83\xc2\xa9`, four bytes
  where two were typed, and the file came back double-encoded. The same bytes
  reached a plug-in's input line and the shell running in a pane. Keys now go
  through `get_wch`, which decodes the sequence before anything else sees it.
  Nothing about the existing key protocol changes: a decoded character below
  U+0100 comes back as the same number `getch` gave, so every `Esc`, `Tab` and
  accelerator letter means what it did — and `é` now arrives whole through that
  same path. From U+0100 up, which collides with `curses.KEY_MIN`, the
  character comes through as itself.
- **A rename or mkdir prompt would not accept a non-ASCII name.** It took
  characters 32 to 126 only, so the bytes of `é` were dropped and the name
  could not be typed at all. It takes every typed character now — which is the
  name a file may actually have.

- **A 620-byte GIF decoded to 480 MB.** The pixel cap bounds one canvas, which
  is the whole allocation for a still image — but an animation holds a full
  canvas per frame, and the frame count was capped separately at 64. A screen
  descriptor saying 2000x2000 and forty one-pixel frames therefore fitted in
  620 bytes and asked for 480 MB; at the caps it would have been 7.7 GB. The
  frame count now comes out of the same pixel budget, so a large canvas gets
  fewer frames (and says it was truncated, as it already did) while a small one
  is unchanged.
- **A PDF stream was expanded before its size was checked.** `zlib.decompress`
  takes no bound, so the "decompresses to more than the limit" test could only
  be made over the corpse of the allocation it was meant to prevent — and
  deflate reaches about 1000:1, so a stream well inside the 64 MB file cap could
  ask for tens of gigabytes. The cap is now applied as the bytes are produced,
  through a `decompressobj` with a `max_length`; RunLength (128:1 from two
  bytes) and LZW stop the same way. A truncated stream still yields whatever
  did decompress, which is what it did before.

- **`cat` on a binary file could hang the Terminal plug-in.** Its screen model
  had no bound on three things binary output supplies freely. A cursor-right
  escape with a large parameter (`ESC[100000000C`) moved the column that far,
  and the next printable character padded the line out to match — a hundred
  million characters from twelve bytes of input. An unterminated `CSI`
  accumulated the rest of the file as its parameters, one string concatenation
  per byte, so it was quadratic as well as unbounded. And an unterminated `OSC`
  swallowed everything that followed it, for the rest of the session. A cursor
  *jump* is now capped (printing still grows a line freely), CSI parameters
  stop at 64 bytes with the sequence still swallowed to its final byte, and an
  OSC is abandoned at a control character, which is what a real terminal does.

- **Sync left two different files alone when their timestamps matched.** Files
  on both sides were compared by modification time only: same age within the
  two-second tolerance meant "already in sync", whatever the sizes. A 25-byte
  file opposite a 5-byte one of the same name and stamp was reported as nothing
  to do. Backends report times far more coarsely than two seconds — an `ls -l`
  listing gives minutes — so "same age" is a bucket, not an identity. A size
  difference now settles it, copying left to right, which is the preference the
  planner already applies when neither side reports a time at all.

- **Nothing in a `tar czf out.tgz .` archive could be read.** A member name is
  tidied before it goes into the tree — a leading `./` or `/` dropped, `.`
  components removed — and the tidied path was then also used as the name to
  ask the archive for. Those are different names: `./readme.txt` is shown at
  `/readme.txt` and stored as `./readme.txt`, so the listing was right and
  every open failed with "filename 'readme.txt' not found". Packing the current
  directory is the ordinary way to make a tar, so this was most tarballs.
  The name a member is shown at and the name it is stored under are now kept
  apart.
- **"SSH doctor" would convert a key outside `~/.ssh`.** The typed name was
  joined onto `~/.ssh`, which throws the directory away entirely when what
  follows is absolute, and `..` walks out of it — so `convert
  /etc/ssl/private/server.key` was carried out on a file the plug-in never
  listed and does not claim to touch, and carrying it out means rewriting that
  file in place. Only a plain name, of a file directly in `~/.ssh`, is
  accepted.

- **`/dev` over SSH listed as almost empty.** A device node has no size: `ls`
  prints its major and minor numbers in that column instead (`1, 3`), which the
  listing parser could not match, so it dropped the line — and a dropped line
  is a file that is not there, with nothing said. The parser's own type
  characters have always included `b` and `c`, so this was a case it meant to
  handle. `stat` reads the same output, so navigating straight to `/dev/null`
  failed too.
- **A server with a non-English locale listed every directory as empty.** `ls`
  writes the month in the server's `LC_TIME`, and the parser wanted exactly
  three letters: `janv.` is five and `9月` is two, so on a French or Japanese
  account no line matched and no file appeared. The month is now matched as a
  token; only the date parse needs it to be English, and that already reports
  an unknown age rather than a wrong one.
- **One old file lost the whole zip.** A zip entry stores a DOS date, which
  begins in 1980; "Make archive" passed a file's timestamp through unchecked,
  so anything stamped earlier — restored from old media, or `touch -t`ed —
  came out of `struct` as `ushort format requires 0 <= number <= 65535`, after
  every tagged file had been read and with no archive written. Dates outside
  what the format holds are clamped to its ends.

- **"Normalise text" rewrote the line endings of a Windows file asked only to
  have its trailing spaces stripped.** All four line rules shared one working
  form — the file taken apart on `\n` — because `trim` cannot reach the
  whitespace in front of a `\r\n` until the `\r` is out of the way. Only `lf`
  and `crlf` were asked to change the endings, so `trim` and `finalnl` now put
  back whatever the file arrived with (CRLF, a lone CR, or LF). The rule
  writes in place, so this was every line of a `.bat` changed by a command
  that said it had stripped trailing space.
- **`keep` with no columns named wrote a file of blank lines.** An empty
  column list resolved to no columns at all, and "keep none of them" was
  carried out: the output had no header and one empty row per input row, and
  the plug-in reported it as a success ("keep (400 -> 400 rows)"). Naming no
  column is a typo rather than an instruction, and `drop` and `keep` now say
  so; so does a `drop` that would leave the table with no columns.
- **`tail 0` in "Profile table" showed the whole table.** `rows[-0:]` is
  `rows[0:]`, so asking for no rows printed every one of them. Asking for
  none now shows none, a negative count is refused rather than silently
  slicing from the wrong end, and `tail` of more rows than the table has
  shows all of them (it used to drop the first few).

- **The editor rewrote every line ending in a file from Windows.** Lines are
  normalised to `\n` on the way in, which is right for editing, and saved the
  same way, which was not: typing one character into a `.bat` — or any file on
  a Samba share, or anything checked out with CRLF — rewrote every line in it.
  The file's own line ending is remembered and put back. (Converting endings
  deliberately is what the "Normalise text" plug-in is for.)
- **A plug-in's output area grew without limit.** The terminal plug-in has
  always trimmed its scrollback; this one never did — and `follow` on a busy
  log is *meant* to run for as long as you watch it, printing every new line
  into a list nothing ever shortened. It now keeps the last 2,000 lines, as
  the terminal does.

- **The editor drew its cursor in the wrong column on a tab-indented line.**
  A tab is one character in the buffer and up to four columns on the screen;
  the row was drawn with the tabs expanded and the cursor placed by counting
  characters, so in a Makefile — or any tab-indented C — the cursor sat three
  columns left of the character it was pointing at, and further left with
  every tab in front of it. Horizontal scrolling was measured the same wrong
  way. Both now go through the expanded line.
- **Shrinking the terminal far enough killed the application — while it was
  saying the terminal was too small.** The message is eighteen characters and
  went straight into the window, so in a four-column terminal `addstr` raised
  and took the whole application with it. It goes through the same painter as
  everything else now, which trims to the width.
- **Any dialog on a one-row terminal did the same.** The room left over for a
  centred window is negative there, and `newwin` refuses a negative size. The
  application will not *draw* a screen that small, but its keys still work, so
  `F7` or an error message could still ask for a dialog and end the session on
  a traceback. The window is clamped to at least one cell.

- **A GIF frame inherited the previous frame's transparency, delay and
  disposal.** The spec is explicit that a Graphic Control Extension applies to
  the one image that follows it, and the decoder carried its fields forward
  instead: a frame written without an extension of its own drew nothing where
  the previous frame's transparent index fell, ran at the previous frame's
  speed, and had the canvas cleared under it when the previous frame asked for
  that. Found by decoding 500 randomised animations against a reference
  painter; all 500 agree now.
- **Cancelling a sync during a file gave an error dialog with nothing in it.**
  `copy_file` polls the same cancel callback every chunk and raises when it
  trips, and `F9` treated that as a failure: `Sync error`, with the empty text
  of an `OperationCancelled`. Pressing Esc during the one file big enough to be
  worth cancelling was exactly when it happened. A cancel is a stop rather than
  a failure now, and a run that was stopped says how far it got — `Sync
  cancelled -- 1 of 3 file(s) copied` — instead of reporting itself finished.

- **Leaving an archive both panes were in broke it for the other one.** `=`
  points both panes at one filesystem object, and stepping out of the archive
  in one pane closed it — leaving the other pane listing an archive whose every
  file then failed to open with `'NoneType' object has no attribute
  'extractfile'`. The archive is closed by whichever pane leaves it last now,
  and a closed one says so plainly if anything still asks it for a file.
- **A write that failed as it was sent was reported as a success.** The
  plug-in write helper swallowed errors from `close()` — which is exactly
  where a remote write fails, since that is when the bytes are flushed — so
  "Normalise text" said `changed a.txt` for a file it had emptied, and
  `write`, "Make archive" and the CSV tools all reported files that never
  arrived. Failures on the way out are heard now; the read side, where a
  close error costs nothing, is unchanged.
- **`join` shifted every column right of a gap.** A row whose trailing empty
  fields were left out of the file — which is ordinary CSV — is shorter than
  the header, and the joined columns were appended straight onto it: an
  `amount` landed under `city`, in a written file, reported as a clean
  `2/2 rows matched`. Short rows are padded to the header first.

- **The other pane kept showing files that had gone, and missed ones that had
  arrived.** Only the pane doing the work was reloaded, so with both panes on
  one directory — which is what `=` makes, and what a preset reusing a
  connection makes — a deleted file stayed listed in the other pane (`Enter` on
  it then failed, and `F5` offered to copy something that was no longer there)
  and a file made with `n` or `F7` never appeared there at all. Delete, touch,
  mkdir and rename now reload the other pane when the change reached it: the
  same directory, or a directory inside something that was just deleted. A pane
  somewhere else, or on another backend, is left alone, so a remote pane costs
  no round trip for a change on this machine.
- **A cancelled delete reported everything as deleted.** Stopping after two of
  ten still said "Deleted 10 item(s)" — the count came from what was asked for
  rather than from what went. It now counts what was actually removed and says
  the run was cancelled.
- **`verify` gave a clean bill of health for a sums file it had only partly
  read.** The read is capped, and the cap was applied silently: a `SHA256SUMS`
  past it reported "2 OK" for six files, with nothing to say the other four
  were never looked at — in the one tool whose whole job is to be sure. It now
  drops the cut final line (whose name is not any file's, and would have been
  reported as missing) and says in the summary that the rest was not checked.

- **Copying a file onto itself emptied it.** The destination is opened for
  writing, which truncates it, and the read that follows then finds nothing to
  copy. There was a guard, but it asked `same_fs` — which compares *identity*,
  the right question for "can this move be a rename?" and the wrong one here,
  because each pane builds its own `LocalFileSystem`. Between the two panes it
  never fired, so pointing the other pane at the same directory (or typing the
  source's own path at the `F5` prompt) destroyed the file it was asked to
  copy. Copy, move and sync now compare where the paths *are*, not which
  object they came through.
- **Copying a directory into its own subtree never finished.** The walk kept
  finding the copy it was making, one level deeper each time, writing until
  the disk filled — `F5` on a project directory into its own `backups/` was
  enough. It is refused now, by name, before anything is written. `F9` between
  a directory and one inside it is refused for the same reason: every file
  under the inner one is in both indexes under two different names, so the
  "merge" copied the inner tree into itself and back up into the outer one.
- **A byte-order mark made the first column of a CSV unaddressable.** A
  spreadsheet exporting UTF-8 writes one, and decoding left it as the first
  character of the first header cell: the column called `id` arrived as
  `\ufeffid`, so `drop id`, `filter id == 1` and every other verb that takes a
  column reported "no such column: 'id'" for a perfectly ordinary file. A
  leading mark is now dropped, where it always was a marker rather than
  content.

- **Multi-rename could destroy a file and report success.** A rule that moves
  names *among* the tagged set is allowed — that is what makes renumbering and
  swapping work — but the moves were carried out in the order the plan was
  built. `a.txt -> n1.txt` together with `n1.txt -> n2.txt` is a safe *set*,
  since no two files end up sharing a name, and fatal in that order: the first
  rename writes over `n1.txt` before the second can move it. Two files went in,
  one came out, and the plug-in said "Renamed 2 file(s)". The moves are now
  ordered so none lands on a file that has not moved yet, and a true cycle (a
  swap) is broken by parking one file under a name nothing uses, so swapping
  two names now works instead of losing one of them.
- **A `%` anywhere in the config or presets file was fatal.** Both files are
  read with `configparser`, whose interpolation treats `%` as the start of a
  substitution — but every value in them is a literal. Saving a preset for a
  directory called `100%complete` raised `ValueError` straight out of the Save
  dialog, and since the main loop does not catch it, the file manager exited on
  a traceback. A viewer of `less -Ps%f` or an editor of `vim -c "set
  titlestring=%f"` did the same on the way in, from the lookup `F3` and `F4`
  do on every keystroke. Both files are now parsed with interpolation off, so a
  `%` is just a character.
- **Key codes were still being typed as text in three more places.** The same
  defect fixed in the editor last release, found by grepping for what it
  actually is rather than for the line that expressed it: the process browser's
  filter, the provost browser's filter, and — worst — the terminal running in a
  pane, which encoded an unbound key code as a character and *sent it to the
  shell*, where the next Enter would have run it. Resizing the window was
  enough to do it. All five places now ask one helper, `util.typed_char`,
  whether a key is text.

- **Deleting a symlink on an SFTP pane deleted the directory it pointed at.**
  The listing had it right — the pane drew it as a link — but `stat` on that
  backend followed the link and then reported `is_symlink=False`, and
  `delete_tree` believes `stat`. Told a link to a directory was a plain
  directory, it listed it, deleted everything it found and emptied the target,
  which typically belongs to somebody else entirely. `stat` now asks `lstat`
  first, so the link flag is the truth and the rest of the answer still
  describes the target (a symlinked directory is still enterable, a symlinked
  file still readable). A plain file still costs one round trip; only a link
  pays for the second.
- **One symlinked directory could stop a copy or a sync dead.** A link to a
  directory is not a directory — the walk does not descend into one, or it
  would copy the target twice and loop for ever on a link to an ancestor — and
  it was therefore treated as a file. Opening one for reading is an
  `IsADirectoryError`, which escaped `copy_path` and took everything the walk
  had not yet reached with it; in a sync it ended the run at whichever file the
  plan reached first, sometimes before anything at all was copied. Both now
  leave symlinked directories alone and finish the rest of the tree. There is
  no way to *make* a symlink through the filesystem interface, so `F5` says
  which ones it left rather than turning them into empty directories, and an
  `F6` move across filesystems that could not reproduce one keeps its source
  instead of deleting a link it failed to copy.
- **Resizing the terminal typed a character into the file being edited.** The
  editor inserted any key above ASCII as text, and from `KEY_MIN` up those
  numbers are not characters but *key codes*: a resize, a mouse report,
  Shift-Up, an unbound function key. `KEY_RESIZE` arrived as 410 and put `ƚ`
  in the buffer, marked it unsaved, and would have saved it there. The same
  line was in the plug-in input widget, where it fed junk to the command about
  to be run. Both now stop at the top of the character range.

- **Directory sizes could show one machine's totals for another's directory.**
  The measured totals were cached by path alone, and a path is not unique
  across connections: `/etc` here and `/etc` on a server are different
  directories with the same name. Pointing a pane at another backend — `F2`
  to connect, leaving an archive — left the old figures in place, so the new
  listing quietly showed the previous one's. The cache now belongs to the
  connection it was measured through and is dropped when that changes.
- **A pane showing sizes redrew a large listing twelve times slower than one
  without.** The bars' scale was found by scanning every entry on every
  frame; in a directory of 20,000 files that was 2.4 ms a frame against 0.2,
  which is felt as soon as an arrow key is held down. Totals only grow, so
  the scale is now carried forward and the scan happens once per listing.
- **A plug-in that closed itself never got its `on_exit`.** The base class
  promises the call, and it is where a plug-in releases a pty or an SSH
  channel, but it was only made on the way out of the application: a plug-in
  closing itself (`F10` in the terminal), or being replaced by another in the
  same pane, was simply dropped. The built-in terminal called `on_exit`
  itself and so leaked nothing; anything written to the documented contract
  would have. All four paths now go through one routine that keeps the
  promise.

- **`u` was counting at a sixtieth of the speed it can.** The walk was paced
  at eight directory listings per 120 ms poll, so a tree it can size in 0.04
  seconds took 33 on screen: 67 listings a second against the fifty thousand
  the same code manages unpaced. The slice is now a *time* box — work for
  about 15 ms, then hand the keyboard back — and the loop offers a pane that
  is still counting a poll every 5 ms rather than the 120 ms a terminal
  plug-in is happy to wait. The same 2,221-directory tree now finishes in
  0.06 s, in two poll cycles. A time box also retires the guess: a fixed
  count cannot suit both a local listing (microseconds) and an SFTP one (a
  network round trip), while a slice fits whatever the backend can do in it.
- **The coverage gate failed every November and December.** The test for an
  `ls -l` time that must be last year's built its stamp two months ahead of
  the real clock, which from November is next January: that parses as a date
  already past, so the branch it is named for never ran and coverage fell to
  99.9%. The test now pins the clock and checks the exact year it gets back,
  so it covers the branch on any date and fails if the branch is wrong.

### Added

- **`u` shows what each subdirectory is holding**, in the listing itself: the
  `<DIR>` marker becomes a real total and the `Modify time` column becomes a
  bar scaled to the biggest entry here, files included. Deliberately no total
  and no separate report — the answer to "where has the space gone?" is a
  path, so you follow the longest bar down with `Enter` and end up standing in
  it. The walk happens between keystrokes, in slices of about 15 ms, so the
  pane keeps answering the keyboard while it counts (it matters most on a
  remote pane, where each listing is a round trip); a directory still being
  counted shows its running figure in the dimmer colour. Totals are kept as
  you move around, so walking back up a measured tree is free, and `Ctrl-R`
  is what forgets them.

- **`Options > Viewer` points `F3` at your own pager** — `less`, `less -R`,
  `more`, `$PAGER`, or any command line you name — remembered in
  `[ui] viewer`, with *Built-in viewer* on the same menu to put it back. It
  applies to plain text only: a spreadsheet, document, deck, PDF, image or
  markdown file keeps the browser built for it, because a pager handed a
  `.xlsx` shows the bytes of a zip file. On a remote pane the file is fetched
  to a private temporary copy and read there, and nothing is written back --
  a pager has nothing to send, so the copy does not outlive it.

- **`n` makes an empty file** where you are standing, and `r` renames the one
  under the cursor — `touch` and `mv` without leaving for a shell. A name that
  already exists is **restamped, never emptied**, so a mistyped name cannot
  cost you a file's contents; unlike `F7` it does not invent the directories
  on the way, which is what `touch a/b` does at a shell too. Both are on
  `File`, in the right-click menu, and work on every backend: a remote pane
  restamps over SFTP or with the server's own `touch`, and a read-only archive
  says so rather than half-doing it.
- **`D` compares both panes' files side by side.** The two files are aligned
  line for line first, so a screen row holds a line from each side or a line
  facing a shaded gap, and the pair scrolls **as one** — nothing to fall out
  of step, which is where two independently scrolled views go wrong as soon as
  the files differ in length. Changed lines are marked `!`, one-sided lines
  `+`/`-`, and `n`/`N` jump between *blocks* of differences rather than rows.
  Built in rather than a call out to `vimdiff`: both sides are read through
  their own pane's connection, so a local file compares against an SFTP, SSH,
  FTP or in-archive one with nothing fetched to disk first.
- **`h` turns a pane into the head and tail of the other pane's file**, with a
  rule between them saying how many lines were skipped — the two ends of a log
  without `head`, `tail` and a shell to run them in. It stays *in the pane*
  and **follows the other pane's cursor**, so looking into ten files costs ten
  arrow keys rather than ten windows opened and closed, and the listing you
  are choosing from keeps its place. The count sizes itself to the pane so
  both ends are on screen at once; `+`/`-` pin it larger or smaller and scroll
  the overflow, `r` re-reads a file that has grown, and `Esc` gives the pane
  back to its listing. The file is streamed once, keeping only the first lines
  and a rolling window of the last, so peeking at a multi-gigabyte log costs
  what peeking at a short one does.
- **`Ctrl-O` from your shell, and the shell follows you back.** `--printwd`
  writes the active pane's directory on exit, and `--shell-init bash|zsh|fish`
  prints the function and key binding that reads it — so browsing ends with
  your prompt in the directory you navigated to. Nothing is written when the
  pane was SFTP, FTP or an archive: no shell can `cd` to those, so it leaves
  you where you were rather than guessing.

## [1.4.0] — 2026-08-27

### Added

- **`F4` can hand the file to your own editor.** `Options > Editor` points it
  at `vi`, `vim`, `nano`, `$EDITOR` or any command line you name, remembered
  in `[ui] editor`; blank keeps the built-in editor, which stays the default.
  On a remote pane the file is fetched to a private temporary copy, edited,
  and written back only if it changed — and if that write-back fails, the copy
  is kept and the message says where, so the work is not lost.
- A tag pushed for a version already on PyPI is now a no-op with a notice
  rather than a failure. `PUBLISHING.md` asks for exactly that — the
  `[release]` route publishes without leaving a tag — and a tag that records
  a release which already happened has nothing to upload. An intentional
  publish that cannot succeed still stops loudly.
- A **Provost data plug-in**: browse a provost store's datasets, its log and
  the sources behind each row. Its pane browser follows the other pane to
  whichever store that pane is standing in.
- **Run files from the panels** — `Enter` on a script or an executable runs
  it, rather than trying to view it.
- Seven more plug-ins: compare, du, dupes, normalise, tail, inspect and git.
- Five plug-ins before those, alongside real SSH host-key checking.
- A **Processes** plug-in: browse and kill processes, locally or over SSH.
- **Read the Docs** integration, so the manual builds on every push.
- `ruff` and `mypy` gates in CI, and a `lint` job to run them.
- Python 3.10 and 3.11 in the test matrix, and two macOS jobs — every version
  and platform the package's own classifiers promise.

### Changed

- **Plug-ins offer a keystroke command menu** instead of expecting a
  remembered word. Fourteen of them were small CLIs behind a prompt, each with
  its own vocabulary; `F2` now lists what a plug-in accepts and takes one key
  per command.
- `--version` reports the right copyright name, and the wording is consistent
  with the rest of the application.
- **The manual is the manual.** The README had grown to 1,211 lines and held
  the whole reference — usage, key bindings, configuration, architecture —
  while the Sphinx site linked back to it for "the complete feature guide".
  Two copies of the plug-in and installation chapters existed and had already
  drifted apart in wording. The reference now lives on
  [Read the Docs](https://meridian-commander.readthedocs.io/) as
  `usage`, `look-and-feel`, `configuration`, `transfers` and `development`
  pages; the README keeps the tour, the feature list and installation, and
  points at the rest. A CI job builds the manual with `-W`, so a broken
  cross-reference fails rather than shipping.

### Fixed

- A wedged curses screen no longer hangs the entire test run. The pseudo-
  terminal drain treated an empty read as end-of-file and retired itself while
  the terminal was still live, so a later screen large enough to fill the
  buffer blocked inside curses for good. Tests now carry a timeout and CI jobs
  a `timeout-minutes`, so a hang fails instead of waiting.
- A duplicated key in the PDF fallback width table, a `raise` inside an
  `except` that dropped the exception chain, and three locals assigned and
  never read.
- Four tests in `test_app_draw.py` passed only because a test earlier in the
  same file had left a curses screen initialised behind them; run on their
  own, all four failed. They stub the two globals the loop reaches for and
  now stand alone.
- The coverage gate no longer depends on a race. A terminal's shell exiting
  is noticed either by the pty master reporting `EIO` or by `waitpid` seeing
  the child, whichever wins on the day; one test reached whichever path won,
  so the losing branch was covered by luck, and the luck ran out on `main`
  at 99.9%. The `waitpid` branch now has a test that picks the winner.
- **A dropped SSH connection is reported as one.** `get_transport()` answers
  `None` once the connection has gone, and four call sites dereferenced it
  immediately — both scp paths and both ends of the ProxyJump chain — so an
  idle timeout or a suspended laptop surfaced as `AttributeError: 'NoneType'
  object has no attribute 'open_session'`. They now raise a `FileSystemError`
  that names the connection and says to reopen the pane with `F2`. The JSON
  push plug-in had the same hole between its redial and its channel.

### Known limitation

- The 378 tests that drive a real curses screen on a pseudo-terminal are
  skipped on macOS, where that arrangement deadlocks inside Apple's ncurses.
  The rest of the suite runs there, and the coverage gate stays on Linux.
  See `CURSES_SCREENS` in `tests/support.py`.

## [1.3.0] — 2026-08-13

### Added

- **The 1991 face.** A grey menu bar with a clock, a shaded blue desktop, each
  pane a framed window — double-line for the active one, single for the other
  — with its path in the caption and a scrollbar down its edge; dialogs in grey
  with red accelerators, green buttons and drop shadows; and the F-key bar
  along the bottom. Three schemes: `turbo`, `midnight` and `mono`.

## [1.2.0] — 2026-08-10

### Added

- **Colour images in the terminal**, drawn as half-blocks — or as real pixels
  where the terminal can show them (sixel). Decoders for PNG, GIF, BMP and
  Netpbm, written against the standard library, plus a JPEG decoder that reads
  DC coefficients for a 1/8-scale preview.
- **PDF browsing**: page text, and the images on a scanned page.
- **`.xlsx` workbooks** in a full-screen grid, **`.docx` documents**,
  **`.pptx` presentations** a slide at a time, and **rendered Markdown**.
- **Zip and tar archives browsable as directories.**
- **Presets** — saved locations, local or remote, each reachable by its own
  letter from the preset list.
- Home-directory jump (`~`) and mirror-location (`=`) keys.
- Data plug-ins: profile, clean and build CSV/TSV datasets.
- Viewer search, and a find-files result list you can browse.
- A website with real screenshots, deployed to GitHub Pages.

### Changed

- A copy from an SFTP pane to the same server writes down a second channel, so
  the read and the write cannot contend.
- The sync scan is interruptible, and asks before syncing a directory that
  looks too big to sync.
- After deleting, the cursor stays where the files were instead of springing
  back to the top.
- The left pane opens where the command was run.
- The build refuses a setuptools too old to read `pyproject.toml`, rather than
  silently installing a package called `UNKNOWN` with no `meridian` command.

### Fixed

- Two sixel bugs a real decoder found, and three Adam7 passes in the PNG
  decoder.
- Dialogs are clamped to the terminal height, and `<DIR>` is no longer
  truncated in listings.

## [1.1.0] — 2026-07-23

### Added

- **SSH-config support**, including alias-aware native ProxyJump.
- A GNU-style `--version` with copyright.
- A pane divider, and a terminal laid out in line with the file panes.

### Changed

- Packaging requires `setuptools>=61`, the first that reads PEP 621 metadata.

## [1.0.0] — 2026-07-22

The first release under the name Meridian Commander.

### Added

- Two independent panes over local, **SFTP**, **SSH (shell)** and **FTP**
  locations, with copy and move working across any pair of them.
- Bidirectional directory sync, comparing both panes and copying the newest
  version of each file in whichever direction is needed.
- A built-in viewer and editor, an in-pane pseudo-terminal, a configuration
  file editable from inside the application, and a pane plug-in system.

<!--
Every release so far was cut by merging with "[release]" in the commit
message, which publishes to PyPI but leaves no tag behind, so these link to
the release commit rather than to a "v1.2.0" that does not exist. Tagging each
release would make these ordinary compare links and give the repository the
same history PyPI already has; see PUBLISHING.md.

1.4.0 is the first to link to a tag rather than a commit, because PUBLISHING.md
asks for this one to be cut by pushing "v1.4.0". Those two links resolve once
that tag exists; cutting it the "[release]" way instead would leave them
pointing at nothing.

1.5.0 and later link to tags in the same way. Every pull request now moves the
version, so not every version is published or tagged, and the link of one
that never is points at nothing; its section above still says what changed.
-->

[2.0.4]: https://github.com/MartinGallagher-code/meridian_commander/compare/v2.0.3...v2.0.4
[2.0.3]: https://github.com/MartinGallagher-code/meridian_commander/compare/v2.0.2...v2.0.3
[2.0.2]: https://github.com/MartinGallagher-code/meridian_commander/compare/v2.0.1...v2.0.2
[2.0.1]: https://github.com/MartinGallagher-code/meridian_commander/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.31.2...v2.0.0
[1.31.2]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.31.1...v1.31.2
[1.31.1]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.31.0...v1.31.1
[1.31.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.30.0...v1.31.0
[1.30.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.29.0...v1.30.0
[1.29.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.28.0...v1.29.0
[1.28.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.27.0...v1.28.0
[1.27.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.26.0...v1.27.0
[1.26.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.25.1...v1.26.0
[1.25.1]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.25.0...v1.25.1
[1.25.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.24.0...v1.25.0
[1.24.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.23.0...v1.24.0
[1.23.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.22.0...v1.23.0
[1.22.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.21.0...v1.22.0
[1.21.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.20.0...v1.21.0
[1.20.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.19.0...v1.20.0
[1.19.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.18.0...v1.19.0
[1.18.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.17.0...v1.18.0
[1.17.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.16.0...v1.17.0
[1.16.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.15.0...v1.16.0
[1.15.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.14.0...v1.15.0
[1.14.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.13.0...v1.14.0
[1.13.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.12.0...v1.13.0
[1.12.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.11.0...v1.12.0
[1.11.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.10.0...v1.11.0
[1.10.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.9.0...v1.10.0
[1.9.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/MartinGallagher-code/meridian_commander/compare/552dc66...v1.4.0
[1.3.0]: https://github.com/MartinGallagher-code/meridian_commander/commit/552dc66
[1.2.0]: https://github.com/MartinGallagher-code/meridian_commander/commit/7c6792d
[1.1.0]: https://github.com/MartinGallagher-code/meridian_commander/commit/b49bd6f
[1.0.0]: https://github.com/MartinGallagher-code/meridian_commander/commit/be40a0d
