# Usage

```bash
meridian-commander                 # left pane here, right pane in your home directory
meridian-commander /etc /var/log   # left pane in /etc, right pane in /var/log
meridian-commander /etc            # left pane in /etc, right pane in your home directory
```

With no arguments the **left pane opens in the current directory** — you `cd`
somewhere, type `meridian`, and the directory you were already thinking about is
the one under the cursor. The right pane starts at your home directory, so the
pair is "here" and "somewhere to put things" rather than the same directory
twice. Press **`~`** in either pane to send it home, and **`Ctrl-G`** to go to a
path you type.

## Connecting to a remote location

Press **F2** in the pane you want to change and choose **SFTP**, **SSH (shell)**
or **FTP**. You will be asked for host, username, port and credentials:

Meridian reads your **`~/.ssh/config`**, so you can enter a **host alias**
(with its `HostName`, `User`, `Port`, `IdentityFile`, `ProxyJump`/`ProxyCommand`
all applied) or a `user@host` string, and leave username, port, key file and
password **blank** — it authenticates through your **SSH agent** and default
keys (`~/.ssh/id_*`) just like the `ssh` command. In other words, if `ssh mybox`
works in your shell, typing `mybox` here works too.

**`ProxyJump` is native and alias-aware**: given

```
Host A
    HostName a.example.com
    User usera
Host B
    HostName b.internal
    ProxyJump A
```

connecting to `B` first connects to `A` (with *A's* user, port and keys),
opens a tunnel through it, and reaches `B` — entirely inside the app, no
external `ssh` process. Chains (`ProxyJump A,B`) and `user@host:port` hop
specs work; jump hops authenticate via your agent/keys (a hop's password
cannot be prompted mid-connection).

- **SFTP** authenticates with your SSH agent / default keys / a per-host
  `IdentityFile` (or an explicit key file or password if you supply one), and
  browses through the SFTP subsystem.
- **SSH (shell)** authenticates the same way but does not use SFTP at all — it
  drives `ls`/`mkdir`/`rm`/`mv` over the SSH channel. Use it when a server
  allows SSH login but has SFTP disabled. File contents are transferred with a
  fallback chain — `cat`, then `dd`, then the raw **scp protocol** — so viewing
  and editing work even on restricted appliance shells that answer
  `Command 'cat' not supported` (most embedded SSH servers still implement
  scp). The method that works is remembered for the rest of the session.
- **FTP** prefers the modern `MLSD` listing command and automatically falls
  back to parsing classic `LIST` output on older servers that don't support it
  (which otherwise answer `500 Unknown command`). Log in anonymously by leaving
  the defaults, or supply a username and password.

Once connected, that pane behaves exactly like a local one — navigate, view,
edit, and copy/move/sync to and from it.

**Host keys** are checked against your `~/.ssh/known_hosts` (and the system
file). A server you have never connected to is trusted on first use and its key
is pinned to `known_hosts`; a server whose key has **changed** since — the thing
host-key checking exists to catch — is refused with a clear message telling you
how to clear the old key once you understand why it changed (`ssh-keygen -R
<host>`). If `~/.ssh` is read-only, connecting still works — the key is trusted
for the session but simply not saved. Keys that fail with the OpenSSL 3.0
*digital envelope routines::unsupported* error are diagnosed and fixed by the
**SSH doctor** plug-in (below).

## Presets — saved locations

Press **`b`** for the preset list. It shows every saved location and offers
**Save this location as a preset…** and **Delete a preset…**.

A preset remembers a pane's *connection and directory*, so a place you visit
often is two keystrokes away instead of a trip through the connect dialog.
Choosing one points the active pane at it; combine with `=` to bring the other
pane along.

**Going back** is `<`, and `>` goes forward again (also **Command ▸ Back**
and **Forward**). Each pane keeps its own history of where it has been, so
after `=` has pointed the other pane at this one, `Tab` and `<` put it back
where it was — the message after `=` says so. Every change of place is a step:
going into and out of a directory, `Ctrl-G`, a preset, `F2`, `=`, and going
into an archive or back out of one. A step remembers the connection as well as
the directory, and lands with the cursor on the entry it was on.

A place that can no longer be opened — a directory deleted since, a
connection that has dropped — is passed over for the one before it. An
archive the pane left is closed when the last pane leaves it, and going back
into it opens it again, as it is now. Going somewhere new after going back
gives up the way forward, as in a browser; a pane remembers its last hundred
places.

- **Every preset has a letter**, shown down the left of the list. Pressing it
  opens that preset there and then — no arrowing down, no Enter — so a saved
  location really is `b` and one keystroke:

  ```
  ┌───────────────── Presets ──────────────────┐
  │ p  photos    --  local:/srv/photos         │
  │ w  work      --  sftp://deploy@web1:/srv   │
  │ a  www-logs  --  sftp://deploy@web1:/log   │
  │ s  Save this location as a preset...       │
  │ d  Delete a preset...                      │
  │ c  Cancel                                  │
  └────────────────────────────────────────────┘
  ```

  The letter is the preset's own initial wherever that is free — `w` for
  `work` — and the next free letter otherwise, which is why `www-logs` above
  answers to `a`. `j` and `k` are never handed out, because they still move the
  highlight, and `s`/`d`/`c` are reserved so **Save**, **Delete** and **Cancel**
  keep their letters whatever your presets are called. Arrow keys and Enter work
  as before, and a list longer than the alphabet leaves the last few without a
  letter rather than giving one to two of them.
- Opening a preset **reuses a connection that is already open** in either pane,
  so a saved remote location appears instantly and without authenticating a
  second time.
- **Passwords are never saved.** A remote preset reconnects the way `ssh`
  would — your agent, `~/.ssh/config` and default keys — and you are asked for
  a password only if that fails.
- If a preset's directory has since disappeared, the pane opens that location's
  home directory instead of going nowhere.
- The list is **alphabetical**, in the menu and in the file, so a preset stays
  where you last saw it. Saving over an existing one leaves it in place rather
  than moving it to the bottom, and a hand-edited file is re-sorted the next
  time the app writes it.

Presets live in `~/.config/meridian-commander/presets.ini` (one section each,
`$XDG_CONFIG_HOME` honoured), which is plain text and safe to edit by hand:

```ini
[www]
scheme = sftp
host = web1
username = deploy
port = 22
path = /srv/www
```

## Archives

Press **Enter** on an archive and the pane goes into it:

```
+- zip:project.zip:/src -----------+- local:/home/user/out -----------+
| Name                Size  Modify | Name                Size  Modify |
| ..                               | ..                               |
| main.py               9  Jul 28  |                                  |
| util.py               4  Jul 28  |                                  |
+----------------------------------+----------------------------------+
 zip:project.zip -- change it like a directory; Backspace to leave
```

It is not a viewer but a **filesystem**, so everything that already works
between panes keeps working: list, sort, tag, and `F5` files or whole subtrees
out to the other pane — local or remote — and `F6` moves them out of it.
Backspace at the archive's root steps back out to the directory holding it,
with the cursor on the file.

`.zip`, `.jar`, `.whl`, `.egg`, and `.tar` with any of gzip, bzip2 or xz
compression. A bare `.gz` is one compressed file rather than a tree, so it is
left alone.

**Extracting a whole archive** is `x` on it (or **File ▸ Extract archive**,
or the right-click menu), with no need to go inside: it unpacks into the other
pane, and with several archives tagged it unpacks them all. Each lands in a
folder of its own under the directory you give, named after the archive —
unless everything in it is already inside one folder, which is then the folder
that lands, so `project.zip` holding `project/` arrives as `project/` and not
`project/project/`. Files keep the dates the archive gives them. A member that
will not come out — a symlink in a tar pointing somewhere outside it, a device
node — is listed when the rest are done, rather than stopping them.

**Changing an archive** works the same way as changing a directory. Open the
archive in one pane and `F5`/`F6` from the other add files to it — a file of
the same name is replaced — and inside it `F8` deletes, `r` renames, and `F7`
(new directory), `n` (new file), saving from the editor and extracting into
the pane with `x` all work as they do anywhere else; so does the Multi-rename
plug-in. Neither format can be changed in place, so the archive is rewritten,
and that is done carefully:

- **Once per operation.** Copying a hundred files in, or deleting a hundred
  tagged ones, rewrites the archive once, at the end, not a hundred times.
- **Never half-done.** The new archive is built beside the old one and
  renamed over it, so a failure leaves the original exactly as it was. It
  keeps the original's permissions, its compression (a `.tar.gz` stays
  gzipped), and members the pane does not show (below).
- **A move waits for the write.** The sources of a move are deleted only once
  the archive has been written, so a rewrite that fails loses nothing. Moving
  files *out* of an archive takes them out of it the same way, after they
  have landed.
- **Untouched members stay as they were.** A rename keeps a member's contents,
  date and mode, and a member nothing happened to keeps even the name it was
  stored under. A folder that a delete leaves empty stays in the archive as an
  empty folder rather than vanishing with its last file.
- **A remote archive** is rebuilt on this machine and uploaded over the
  original; if the upload fails, the finished archive is kept locally and the
  message says where.

A rename onto a name that is already there is refused rather than deleting
what was there. A file on disk marked read-only is not rewritten either,
though its directory would allow it.

Two details worth knowing:

- **Directories are implied.** An archive stores paths, not a tree, and often
  holds `a/b/c.txt` with no entry for `a/`. The missing directories are
  reconstructed from the member names.
- **Unsafe members are refused.** A member whose name contains `..` would
  escape the destination when copied out, so it is dropped — and *counted in
  the pane header*, rather than disappearing quietly. It is still carried
  across when the archive is rewritten: adding a file is not a way to lose
  part of an archive.

A local archive is opened in place, so browsing a multi-gigabyte tar costs
nothing; one on a remote pane has to be fetched whole first (both formats need
to seek), which is capped and refused with a message above the cap.

## Documents

`F3` on a `.docx` or `.docm` shows the document as text, wrapped to the
terminal:

```
Quarterly Report
================
Revenue grew across every region this year, with the North
leading and the South trailing behind.

Detail
------
  * a bullet
    * a nested one
  1. then a numbered item

  Region  Revenue
  ------  -------
  North   1234.5
```

Headings are ruled, list items indented by depth, and tables laid out as
aligned columns — structure carried by layout, so the ordinary viewer's
scrolling and smart-case search work on it unchanged.

A list's marker comes from the document's `numbering.xml`, because in a real
Word document a bullet and a numbered item are both style *ListParagraph* and
nothing else tells them apart. The numbers themselves are this reader's own
count: Word's restart rules depend on state a linear reader does not keep, so a
list that restarts mid-document is numbered straight through here.

Headers, footers, footnotes, comments and tracked changes are skipped, and
character formatting is dropped — this shows what the document *says*. Legacy
`.doc`, like `.xls`, is a different format entirely and stays in the text
viewer.

## PDF

`F3` on a `.pdf` shows one page at a time. There are no lines in a PDF — a page
is a program that paints glyphs at coordinates — so the lines are rebuilt from
where the glyphs landed:

- runs are grouped into lines by **baseline**, then ordered by x;
- **spaces are inferred from the gaps**, because plenty of producers emit one
  draw call per word (or per kerning pair) with no space characters anywhere
  in the file;
- a gap wide enough to be a column break becomes several spaces, so **columns
  stay side by side** rather than interleaving into nonsense.

Encoding is where extraction usually goes wrong. A string in a content stream
holds character codes in the *font's own* encoding, and a subset font commonly
numbers its glyphs from 1 in the order they appear. The font's `/ToUnicode`
CMap is the only way back; without it a subset font yields confident mojibake.
That CMap, `/Differences` arrays and WinAnsi are all followed. A composite font
with no CMap at all emits **nothing** rather than a guess.

The object layer handles what modern files actually contain: cross-reference
streams and `/ObjStm` object streams (without which a PDF made this century
looks almost empty), incremental updates, linearised files, and Flate, LZW,
ASCII85, ASCIIHex and RunLength with PNG and TIFF predictors. A file whose
cross-reference table is wrong — hand-edited, truncated — is recovered by
scanning for the objects. Encrypted files are reported as such rather than
producing rubbish.

A **scanned page** has no text at all, only one large image. Those pages say so
and offer `i`, which opens the picture in the image viewer; `DCTDecode` images
are JPEGs and go straight to the JPEG decoder.

## Images

`F3` on an image draws it — with the terminal's **real pixels** where that is
possible, and half-block characters everywhere else.

### Real pixels: Sixel and kitty

A terminal that speaks a graphics protocol is handed the actual bitmap, at the
terminal's own resolution and in its own colours. Two protocols cover the
field, and Meridian picks whichever the terminal has:

| Protocol | Terminals | What it costs |
| --- | --- | --- |
| **kitty** | kitty, Ghostty, Konsole, WezTerm | nothing — raw RGB goes over as-is |
| **Sixel** | xterm, foot, mlterm, WezTerm, mintty, contour, iTerm2, Windows Terminal | a 256-colour palette |

kitty is preferred where both are available, because it takes RGB directly and
so neither quantises nor pays for a palette. Both are written from the same
decoded buffer the half-block renderer uses, in the standard library alone —
`base64` is the only import either needs, and there is no `img2sixel` or
Pillow anywhere near it.

`g` switches between the real pixels and the half-blocks at any time, so the
two are always comparable on the same picture. The footer names whichever is
drawing.

**Detection is from the environment**, not by asking the terminal: a query
means writing an escape and reading the reply, which races with curses over
the same input and hangs outright on a terminal that answers neither way.
`MERIDIAN_GRAPHICS` overrides it — `off` forces half-blocks, `sixel` or
`kitty` forces a protocol:

```bash
MERIDIAN_GRAPHICS=off meridian        # never use graphics
MERIDIAN_GRAPHICS=sixel meridian      # a terminal we guessed wrong about
```

Sizing needs the terminal's cell size in pixels, from `TIOCGWINSZ`. Terminals
that do not report it get an assumed 8×16 cell and the footer says so, since a
picture that looks stretched should explain itself rather than read as a
decoding bug.

The catch worth knowing: **curses cannot see any of this.** The escape
sequences go straight to the terminal after curses has flushed, so the picture
is wiped whenever curses repaints those cells — which is why it is redrawn on
every pass rather than kept alive, and why redrawing is also how the previous
frame gets cleaned up.

### Half-blocks: the universal fallback

A terminal cell is about twice as tall as it is
wide, so one cell means one squashed pixel; writing `▀` (upper half block)
instead gives **two** pixels per cell — the foreground paints the top half and
the background the bottom. An 80×24 terminal becomes 80×48 square pixels.

Colours are quantised to the xterm-256 palette (the 6×6×6 cube plus its 24
greys — the greys matter, or midtones visibly step), and curses colour pairs
are allocated lazily as the picture needs them. On a terminal without 256
colours it falls back to a ten-step luminance ramp, which reads line art,
diagrams and screenshots perfectly well.

| Format | How |
| --- | --- |
| PNG | full decode: every colour type and bit depth, Adam7 interlace, alpha |
| GIF | full decode, including animation — `n`/`p` step the frames |
| BMP, PNM | full decode |
| JPEG | **DC coefficients only**, giving the image at 1/8 scale |
| WebP, AVIF, HEIC, TIFF, ICO | named and measured, not drawn |

The JPEG approach is worth explaining. A full decoder in pure Python runs an
inverse DCT per 8×8 block per component — three million of them for a 12
megapixel photo — to produce an image the terminal then throws 99% of away.
Each block's DC coefficient *is* that block's mean, so reading DC alone gives
the picture at exactly 1/8 scale with no IDCT at all, which is still more
pixels than a terminal can show. Baseline, extended sequential and progressive
files all work, as do restart markers, chroma subsampling, CMYK, and EXIF
orientation (phone photos are rarely stored upright).

Transparency is composited against a checkerboard, the way image editors show
it. Keys: arrows or `hjkl` pan, `+`/`-` zoom (up to 8×), `f` fits, `n`/`p`
step animation frames, `c` toggles colour and ASCII, `g` switches between real
pixels and half-blocks, `q` quits.

## Markdown

`F3` on a `.md` shows it rendered rather than raw:

```
Meridian Commander
==================

[image: PyPI][1] [image: CI][2]

A two-pane terminal file manager, in pure Python with no required
dependencies.  Press F3 to view a file, and see the website[3].

  • Local and remote panes
    • SFTP, SSH shell and FTP
  • ☑ archives browsable as directories

│ Nothing is deleted; you get a preview first.

  Format  Reader
  ──────  ───────
  xlsx    xlsx.py

Links
  [1] https://pypi.org/project/meridian-commander/
```

Three things do the work, in order of how much they contribute: **the markers
go away** (`**bold**` becoming bold text is most of the effect); **terminal
attributes** carry inline emphasis — bold, italic, reverse for code, dim for
struck-out text and underline for link text; and **layout** carries structure.

**Links are numbered, not inlined.** A URL in the middle of a sentence is
unreadable, and there is no way to make text clickable that curses can drive,
so the destinations are listed at the end the way `lynx` and `w3m` do it.
Reference definitions (`[label]: url`) resolve, and a linked badge —
`[![alt](img)](url)`, the commonest thing in a README — reads as one item.

**Press `r` for the source.** A renderer you cannot turn off is one you have
to trust.

Tables and code blocks keep their shape when wrapping is on: reflowing a
table destroys the thing being shown, so those lines are left whole and
horizontal scrolling reaches the rest.

This is a **pragmatic subset, not CommonMark** — that specification is
enormous because its edge cases are, and claiming compliance would be wrong in
ways you would have to discover. Headings (both styles), lists including
nested and task lists, blockquotes, fenced code, tables with alignment,
thematic breaks, front matter, hard breaks, escapes and the inline spans are
covered. Anything unrecognised is shown as the plain text it is, never
swallowed.

## Presentations

`F3` on a `.pptx` or `.pptm` shows one slide per screen:

```
 Slides: deck.pptx -- 2/3
Agenda
======
  * Why panes
    * Remote locations
      * Plug-ins, café — dash

Notes
-----
  Mention the grid browser.

 Agenda  Tab slide  [t]notes  [/]find  n/N  [q]uit
```

Slides are discrete, so this is paged rather than scrolled: moving between
slides is the main gesture and scrolling only matters for a slide with more on
it than fits. Titles are ruled, bullets indented by their outline level,
tables laid out as aligned columns, and long lines wrapped to the terminal.

**Slide order comes from the deck, not the file names.** A presentation stores
its running order in `sldIdLst`; reordering slides in PowerPoint leaves
`slide1.xml` where it always was. Reading by file name would show a reordered
deck in the wrong order.

Placeholder text inherited from a layout or master is not pulled in, so a slide
shows what was typed on *it*, and slide numbers and dates — fields rather than
content — stay out of the notes. Images, charts, animations and geometry are
ignored. Shapes are read in the order the file lists them, which is usually but
not always reading order; there is no layout engine here to do better.

## Spreadsheets

`F3` on a file whose name ends `.xlsx` or `.xlsm` opens a full-screen grid
instead of the text viewer:

```
 Sheet: quarterly.xlsx -- Sales (1/2)
    A      B          C          D          E         F
  1 Region Q1 Revenue Q2 Revenue Opened     Manager   Notes
  2 North      1234.5    1402.75 2023-03-15 Ada       steady growth
  3 South         -98          0 2024-12-31 Grace     under review
  4 East      88123.5      91002 2020-01-01 Alan
  5 West           42        7.5 2019-06-30 Katherine new territory this year

 B3  -98  Tab sheet  F2 save  [/]find  n/N  [w]idth  [q]uit
```

It is full-screen rather than in-pane on purpose: half of an 80-column terminal
is about 39 columns, which is two or three spreadsheet columns.

**No dependency.** An `.xlsx` is a zip archive of XML, so `zipfile` and
`xml.etree` are the whole of it — spreadsheets open on a machine with nothing
installed, and on a remote pane the file arrives through the same `open_read`
as any other. Values are shown the way the spreadsheet shows them: shared and
inline strings, numbers, booleans, cached formula results, and date serials
rendered through the workbook's number formats (including the 1904 date system
and Excel's phantom 29 February 1900).

**Legacy `.xls` is not supported.** Despite the name it is an unrelated
format — a compound-document binary, not zipped XML — with no standard-library
path, so reading it would mean a third-party dependency. Such files stay in the
text viewer, where they look like the binary they are.

Styling, charts, images and merged-cell geometry are ignored; this is a reader
for looking at data. Very large workbooks are capped (50,000 rows and 1,024
columns per sheet) and the title says `[truncated]` when a cap was hit. The
whole file has to be read before anything can be shown — a zip's index lives at
its end, so a partial read parses as nothing — which is why an oversized
workbook is refused outright rather than shown in part.

**Saving a sheet.** `F2` (or `Ctrl-S`) saves the sheet on the screen — not the
others — as a tab-separated file, offering `quarterly.Sales.tsv` for the sheet
Sales of `quarterly.xlsx`. Name it `.csv` for a quoted CSV instead (or `.psv`
for pipes). The values are written as the grid shows them, every row as wide
as the widest, since a spreadsheet's short row is only empty cells. The rest —
the name offered, the checks, where the file goes, a cell a `.tsv` cannot hold
(named by its reference, `B7`), a sheet past the caps — is as for
[a table's view](#saving-the-view).

## Tables (TSV and CSV)

`F3` on a file whose name ends `.tsv`, `.csv`, `.tab` or `.psv` (in any letter
case) opens a full-screen table instead of the text viewer. The text viewer
expands tabs to every fourth column, which lines a TSV up only while every cell
is shorter than four characters; the table sizes each column from its values:

```
 Table: cities.tsv -- 5 rows -- 5 columns, tab
    city   country   population  area_km2 note
  1 Lisbon Portugal      545923    100.05 coastal
  2 Oslo   Norway        709037    454    fjord
  3 Kyoto  Japan        1463723    827.83 京都
  4!Lima   Peru        10092000   2672.3
  5 Porto  Portugal      231800     41.42 bridges

 city: Lisbon  Enter row  [f]ilter  =/! value  Bksp/0 unfilter  [s]ort  F2 save
```

- **The file's own header** is the column names, and stays put while the rows
  scroll. `H` reads the first line as data instead, for a file with no header;
  the columns are then numbered.
- **Columns line up in terminal cells**, not characters, so a CJK name or an
  emoji takes the two columns it really occupies. Numbers are right-aligned,
  and in a column of numbers the decimal points line up.
- **Neighbouring columns are drawn in different colours**, so the eye can follow
  one down a long file; `c` turns that off and on. Without colour the columns
  alternate plain and bold.
- **Honest about the file.** The title gives the row and column counts and the
  delimiter it used. A row with more or fewer fields than the first line is
  marked with `!` beside its number rather than silently padded, and the footer
  says how many fields it has.
- **Comment lines at the top are set aside.** The suite's own tools open a
  results file with `#` lines saying which run it came from; read as the table,
  the first of them would be the header. Blank lines and `#` lines at the top
  are left out of the table instead, the title counts them (`2 comment lines
  above (#)`), and `#` shows them. A last `#` line that has as many fields as
  the line after it is a header written as a comment (VCF's `#CHROM`) and stays
  the header. A `#` line further down is an ordinary row.

**Filtering.** `f` asks for a filter and keeps only the rows that match:

- A word on its own matches any cell, with the same smart case as `/` (all
  lower case ignores case; a capital makes it exact).
- `column op value` looks at one column, named as its header says (case does
  not matter). The operators are `=`, `!=`, `<`, `>`, `<=`, `>=`, `~`
  (contains) and `!~` (does not contain). When the value is a number the cell
  is compared as one, so `gbps < 10` keeps 9.5 and drops 10 — and a blank cell
  never meets a numeric comparison. Quote a value to keep its spaces:
  `name = " fig "`. `price =` keeps the rows where the price is blank.
- **Quick filter:** `=` on a cell keeps the rows holding exactly that value in
  that column, and `!` hides them — a drill-down in two keys.
- Filters stack, each narrowing the last. The title shows them with the count,
  `37 of 1,204 rows: status = FAIL, gbps < 10`. `Backspace` drops the last one
  and `0` clears them all, which brings back every row in the file's order.

**Sorting.** `s` sorts by the cursor's column: ascending, then descending, then
back. A column of numbers sorts as numbers (9 before 10), anything else as
text ignoring case, and blank cells go last either way. Sorting by a second
column keeps the first as the tie-break, as a spreadsheet does. The header
marks the sorted column with ▲ or ▼, and the sort is stable, so rows that tie
keep their order.

**A row as a record.** `Enter` shows the cursor's row one field per line,
`name : value`, with long values wrapped rather than cut and a line break inside
a quoted CSV cell shown as one. A thirty-column row is readable on an
eighty-column screen this way. `↑`/`↓` step to the neighbouring rows (of those
the filters keep, in the order shown), `PgUp`/`PgDn` scroll a long record, and
`Enter` or `q` returns to the table.

**Freezing columns.** `F` freezes the cursor's column and every column left of
it at the left edge: panning right then moves only the columns after them, so a
host name stays beside the fortieth column of its row. A rule (`│`) marks where
the frozen columns end, and `F` again unfreezes them. The frozen columns may
take up to two-thirds of the screen, so there is always room to pan the rest; `F`
further right than that says it is too wide, and if the screen later shrinks the
frozen columns that no longer fit are left out.

**Hiding columns.** `-` hides the cursor's column, and `+` brings back every
hidden one. The title counts them (`26 columns (3 hidden)`). Hidden columns are
skipped by the arrows, `Home`/`End` and `/`, and left out of a row's record,
which ends by naming them (`(hidden: note, area; + shows them)`). Filters and
sort keys on a hidden column keep working.

**A column summary.** `i` summarises the cursor's column over the rows the filters
keep:

```
 Column: price -- numbers -- 4 rows -- fruit.tsv
 Holds     numbers
 Rows      4
 Empty     1
 Distinct  3 values
 Minimum   0.25
 Maximum   10.5
 Mean      4.583333333
 Median    3

 Most frequent: Enter keeps the rows holding one, ! hides them
  1  3
  1  10.5
  1  0.25
```

- **What it holds:** numbers, dates (ISO 8601, `2026-11-10` or with a time),
  text, or nothing. A column counts as numbers exactly when `s` would sort it as
  numbers, so the two never disagree.
- **How many rows, how many empty, and how many different values.**
- **For numbers:** the minimum, maximum, mean and median, and a histogram of ten
  equal ranges, its bars scaled to the screen (`PgDn` scrolls to it on a short
  one).
- **The ten most frequent values**, with their counts. They are counted exactly
  as written, so `Paris` and `paris` are two. `↑`/`↓` pick one; `Enter` (or `=`)
  goes back to the table keeping only the rows holding it, and `!` hides them
  instead — the same filters `=` and `!` make in the table.

`←`/`→` summarise the neighbouring columns, and `q`, `Esc` or `i` return to the
table.

**Reading.** TSV, `.tab` and `.psv` are split on their delimiter and nothing
else: a `"` in a TSV cell is just a character, as the format says. A `.csv`
goes through Python's `csv` module, so a quoted comma or line break stays in
its cell, and its delimiter — comma, semicolon, tab or pipe — is taken from the
first line, since a CSV exported in much of Europe uses semicolons. A
byte-order mark is dropped and bytes that are not UTF-8 are shown as `�`. The
read stops at 50,000 rows or 16 MB, whichever comes first, at a row boundary,
and the title then says `[truncated]`; on a remote pane that keeps a large file
quick to open. The file arrives through the pane's own backend, so tables open
on SFTP, SSH and FTP panes and inside archives too.

`/`, `n`/`N`, `w`, `g`/`G`, the arrows and `hjkl` mean what they mean in the
spreadsheet grid; `/` searches the rows the filters keep, in the order shown.

### Saving the view

`F2` (or `Ctrl-S`, the editor's save keys) saves what the table shows as a file
of its own:

- the rows the filters keep, in the order the sort put them;
- the columns not hidden, in their order;
- the header row while it is shown (with `H` off, there is none to save).

Frozen columns only change how the grid scrolls, so they are saved where they
are, and the `#` comment lines above the table are left out. Cells are written
as the file has them, not as they are drawn: a number keeps all its digits, a
control character stays itself, and a short row stays short. With no filter,
sort or hidden column, the file comes back cell for cell.

It asks for the name with one already filled in: `results.view.tsv` beside
`results.tsv`, or `results.view2.tsv` when that is taken, so `Enter` alone
never replaces anything. `Esc` cancels and writes nothing. A name without a
directory goes beside the file; one with a directory goes there. The name's
extension sets the format, so typing `results.view.csv` also converts:

- **`.tsv` and `.tab`** are tab-separated, and **`.psv`** pipe-separated,
  without quoting, as the table reads them: a `"` in a cell stays a `"`. A
  cell holding the delimiter or a line break — which a quoted CSV cell can —
  cannot be written that way, so the save is refused, naming the first such
  cell (`row 12, column note, holds a line break`) and suggesting `.csv`.
- **`.csv`** goes through Python's `csv` module, so a comma, a quote or a line
  break stays in its cell. A `.csv` saved from a `.csv` keeps that file's
  delimiter, so a semicolon CSV stays one; from anything else it is
  comma-separated.
- **Any other name** keeps the format of the file being browsed.

An existing file is replaced only after a yes, and the file being browsed is
never written over, by any name — a link to it, or another spelling of it on a
disk that ignores case. Afterwards the footer says what was written,
`wrote 1,204 rows × 7 columns to results.view.tsv`, and the pane listing that
directory shows the new file: at once when the table is in a pane
([Viewing and editing in a pane](#viewing-and-editing-in-a-pane)), or as soon
as it closes. `F2` in the full view that `Enter` opens from
[Quick view](#quick-view) works the same way.

**Where it goes.** The file is written through the pane's own backend, so a
view saves on an SFTP, SSH or FTP pane as on a local one, and a write that
fails — a remote close that fails included, which is where SFTP and FTP really
send — says why in the footer and leaves the table as it was. Inside an
archive, where a new file would mean rewriting the whole archive, or in a local
directory you cannot write to, the other pane's directory is offered instead:
the prompt has the whole path, and a line saying why. When that cannot be
written either, nothing is offered and the footer says so. A remote
directory's permissions cannot be known without writing to it, so there the
write is tried, and refused if the server refuses it.

**A table read only in part.** A table marked `[truncated]` — past 50,000 rows
or 16 MB — can still be saved, but only the rows that were read: the prompt
says so, and how many, and the footer says it again after the save
(`wrote 812 rows × 7 columns to results.view.tsv, from the first 50,000 rows
only: the file goes on`).

## Datacenter floor plans (`.dc`)

`F3` on a `.dc` layout — the plain-text format of
[datacenter_visualization](https://pypi.org/project/datacenter-layout-viewer/)
(`dcviz`) — draws the floor the file describes rather than its text. The
format is compact on purpose: ranges and nesting multiply, so the eight lines
of dcviz's own example are 504 servers and switches, and its `mega.dc` is a
quarter of a million elements in 45 lines. Reading the source does not tell
you what stands on the floor; this does.

It opens on the whole site. Each room (hall, pod — any container) is a line
of its own with its rows under it, and every rack is a cell, filled as far as
the rack is full and coloured by what it mostly holds:

```
 Floor: small.dc -- IAD1  [plan]
DH1  Data Hall 1  row: 6  rack: 32  node: 592
  A  ▒▒ ▄▄ ▄▄ ▄▄ ▄▄ ▄▄
  B  ▄▄ ▄▄ ▄▄ ▄▄ ▄▄ ▄▄
  E  ██ ██ ██ ██
DH2  Data Hall 2  row: 2  rack: 16  node: 496
  A  ▆▆ ▆▆ ▆▆ ▆▆ ▆▆ ▆▆ ▆▆ ▆▆
MDF  Meet-Me Room  row: 1  rack: 4  node: 4
  S1 ▁▁ ▁▁ ▁▁ ▁▁

 role: ██ server 1,040  ██ tor 48  ██ spine 4
 rack R01  IAD1/DH1/A/R01  42U, 21U used  holds node: 21  line 14
 u=42  ^region=us-east  ^tier=3  +standard  ^+compute  ^+hall-a  ^+prod
 arrows move  Enter in  Bksp out  [c]olour: role  [q]uit
```

`Enter` zooms in towards the cursor — a room, then a **row**, its racks
standing side by side on one floor as columns of U-slots, two U to a cell in
half-blocks and as tall as each rack is, then one **rack**, U by U, U1 at the
bottom, every device in its `at=` or auto-filled slot with its id beside it:

```
 Floor: dual-plane.dc -- LAB > DH1 > P1 > A > R01  [rack]
 24 |████████████████| tora
 23 >████████████████< torb
 22 |                |
 ...
 16 |████████████████| s8
 15 |████████████████|
 14 |████████████████| s7
```

- **Walking the floor.** The arrows (or `hjkl`) move the cursor. On a plan
  they move between racks and rows; at row zoom `←`/`→` walk along the racks
  and `↑`/`↓` step to the row beside it, keeping your place; at rack zoom
  `↑`/`↓` go from device to device and `←`/`→` walk on to the next rack, at
  the same height. `Backspace` (or `Esc`) zooms back out, keeping the cursor on
  what you were looking at; `Esc` at the top closes, as `q` does anywhere.
- **The inspector**, under the floor, is the element under the cursor: its
  kind, id and name, its path, its U-slot (or a rack's height and how much of
  it is used), how many elements of each kind it holds, and the line of the
  file that made it — then its attributes and tags, its own first and those it
  inherits marked `^`.
- **`c` colours** the devices by `role=`, by tag (a device's own first tag,
  or the nearest one it inherits — `+switch`, `+compute`), by `model=`, or not
  at all. The legend names the ten commonest with their counts; the rest share
  one colour and are counted together, and devices with nothing set are
  counted apart. Colour pairs come from the one allocator the image viewer and
  the terminal pane share; should they run out, the cells left without one are
  drawn in letters and the footer says so.
- **Without 256 colours** — or under the mono scheme — the same floor is drawn
  in letters, one per kind of device, as the legend shows: on a plan a capital
  for a full rack, a small letter for one partly filled and `.` for an empty
  one; in a rack `.` for an empty slot.
- **A device above its rack** — an `at=` copied from a taller rack — is drawn
  where it is, with `!` beside its U numbers, rather than inside. A rack with
  nothing in it opens on its empty slots.
- **Large layouts** open: only a screen is drawn, so `mega.dc`'s quarter of a
  million elements is read once (about half a second) and costs a screenful
  after that. Wide rows scroll, `<` and `>` marking more to either side.

**What is read.** Meridian reads the layout itself, in Python, so a `.dc`
opens on SFTP, SSH and FTP panes and inside archives with no Node and no
dcviz installed. It reads everything that decides what the floor holds, by
dcviz's rules: indentation nesting (a tab counts four spaces), every range
form (`R[01..20]`, `u[1..40x2]`, `A..H`, `[web|db]`, `r[1..2]-[a|b]`,
`R[1..4,7..10]`), placeholders with their widths (`{id}`, `{i:3}`, `{room}`,
`{parent}` …), `{seq}` and its `seq=` scopes, `if=` conditions, attribute and
tag inheritance, `model` lines (whose `u=` and tags every `model=` device
takes), `title` lines, and rack slotting — `u=`, `at=` and the auto-fill. It is
tested against dcviz's own example files, element for element. `net` and
`link` lines describe the cables, not the floor, and are passed over; so are
the keys that only arrange dcviz's canvas (`cols`, `dir`, `gap`, `align`,
`w`).

**What is not read is said.** Whatever dcviz itself would refuse — a range
that cannot expand, a number out of its range, a placeholder with nothing to
name, a slipped indent that leaves a `node` holding lines — is counted in the
footer, with the first of them named (`! 2 not read: line 9: …`), since the
floor drawn is then not quite the one written. So are this reader's own
limits: a million elements at most, 200 levels of nesting, and a 4 MiB file.

**Which `.dc` files.** `.dc` is also the extension of `dc` calculator scripts,
so a `.dc` is drawn as a floor only when it opens like a layout: its first line
that is neither blank nor a `#` comment starts with `dc`, `title` or `model`
— the test dcviz makes. Only the first 8 KiB are read to decide. Any other
`.dc` opens as it always did, in the text viewer or your pager.

## Popping up from the shell, and taking the shell with you

A file manager is most useful a keystroke away: `Ctrl-O` from your prompt,
browse, `F10`, and the shell is now in the directory you ended up in. That
last part is the trick, and it needs the shell's help — no program can change
its parent shell's directory, because nothing on Unix can reach into another
process and `chdir` it. What happens instead is that the *shell* starts
Meridian, and Meridian tells it where to go:

```console
$ meridian --printwd=/tmp/wd     # on exit, writes the active pane's directory
```

The shell function that reads that file is printed for you, so there is
nothing to copy out of this page and keep in step:

```bash
eval "$(meridian --shell-init bash)"                            # ~/.bashrc
eval "$(meridian --shell-init zsh)"                             # ~/.zshrc
meridian --shell-init fish > ~/.config/fish/conf.d/meridian.fish
```

That binds **`Ctrl-O`**, the key Midnight Commander uses for the same idea. In
bash it replaces readline's `operate-and-get-next`; bind a different key in
the snippet if you use it.

**Nothing is written when the pane you quit from is not local.** An SFTP or
FTP pane is a connection and an archive pane is a file inside one, and no
shell can `cd` to either, so the file stays empty and the snippet leaves you
where you were. Quitting with `Ctrl-C` likewise chooses no directory.

One difference between the shells is worth knowing. bash and fish call the
function from a key binding directly; zsh instead *types* the command at your
prompt (`bindkey -s`), because a zsh `zle` widget keeps hold of the terminal
while it runs — a full-screen program launched from inside one draws its first
frame and then never sees a keystroke. Typing the line hands the terminal over
the ordinary way, at the cost of replacing whatever you had half-typed and
leaving an entry in your history.

## Editing with your own editor

`F4` opens the built-in editor, which is deliberately small: it is sized for a
config file or a quick correction, not for a day's work. If you would rather
use your own, **Options > Editor** offers `vi`, `vim`, `nano`, `$EDITOR` — or
`Other...` for any command line you like, `emacs -nw` and `code --wait`
included. Choosing *Built-in editor* on the same menu puts it back.

The choice is remembered in `[ui] editor` (see
[Configuration](configuration.md)), and `$EDITOR` is expanded when the editor
is launched rather than when the setting is read, so it follows the
environment you started the app in.

The app hands over the whole terminal while the editor runs, exactly as `!`
and `t` do, and takes it back when the editor exits.

**On a remote pane** — SFTP, SSH, FTP — there is no file on this machine for
an editor to open, so the file is fetched to a private temporary directory
(mode `0700`), edited there, and written back **only if it changed**: quitting
with `:q` costs no upload. Two limits follow from that:

- A file over 8 MB is refused rather than fetched, the same ceiling the
  built-in editor applies.
- If the write-back fails — the connection dropped, or an archive could not be
  rewritten — the temporary copy is deliberately **kept**, and the message
  tells you where it is. Nothing you typed is thrown away.

With **Options ▸ View and edit in a pane** ticked, the editor runs in a pane
instead of taking the terminal — see
[Viewing and editing in a pane](#viewing-and-editing-in-a-pane).

## Making, renaming and comparing files

**`n` — new file.** Asks for a name and creates it, empty, in the active
pane's directory: the `touch` you would otherwise drop to a shell for. A name
that is already there is **restamped, never emptied** — `touch` has always
meant "make sure this exists and mark it as of now", and losing a file's
contents to a mistyped name would be an unpleasant way to learn otherwise.
Unlike `F7`, it does not invent the directories on the way: `n` with `a/b.txt`
where `a` does not exist is an error, as it is at a shell.

**`r` — rename.** The file under the cursor, with its current name filled in
so a small correction is a small edit. (To rename many at once, `p` offers the
*Multi-rename* plug-in.)

**`D` — compare files side by side.** Takes the file each pane is offering —
the tagged one, or the one under the cursor — and shows them in two columns
that scroll **as one**: the two files are aligned line for line first, so a
row holds a line from each side, or a line facing a shaded **gap** where the
other file has nothing. Changed lines are marked `!`, lines only on the left
`-`, lines only on the right `+`. `n`/`N` jump to the next and previous
*block* of differences (a rewritten paragraph is one difference, not six),
arrows scroll, `l` turns the line numbers off, `q` closes. The footer counts
the differences, or says `identical`.

It is built in rather than a call out to `vimdiff`, which buys one thing that
matters here: both files are read through their pane's connection, so a local
file compares against an SFTP, SSH, FTP or inside-an-archive one with nothing
fetched to disk first. Each side is read up to 8 MB.

**`K` — join two tables.** Takes the table each pane is offering, as `D`
takes its files, and puts them side by side above the rows they make joined
on columns you pick in each — see [Joining two tables](#joining-two-tables).

**`h` — head and tail, in the pane.** The active pane stops being a listing and
becomes the two ends of whatever the **other** pane's cursor is on: the first
and last lines with a rule between them saying how many were skipped. It
**follows that cursor** — move down the other pane's listing and this pane
shows the next file — which is the point of it being a pane rather than a
window: looking into ten files costs ten arrow keys, and the listing you are
choosing from never loses its place.

The count sizes itself to the pane, so both ends are on screen at once however
tall the pane is. `+`/`-` pin it to more or fewer lines (arrows, PgUp/PgDn,
Home/End then scroll the overflow), `r` re-reads a file that has grown, and
`Esc` — or `h` again — gives the pane back to its listing. The file is streamed
once and only the two ends are held, so peeking at a multi-gigabyte log costs
what peeking at a short one does, on a remote pane as much as a local one.

## Joining two tables

**`K`** — or **Command ▸ Join two tables on their columns** — takes the file
each pane is offering, the tagged one or the one under the cursor, and opens
the two side by side with the rows they make together underneath:

```
 File A: people.tsv -- 4 rows -- 2 colum File B: orders.csv -- 4 rows -- 2 colum
     1:id name                               1:uid item
  1     1 ann                             1      2 pen
  2     2 bob                             2      2 ink
  3     2 bo                              3      1 cup
  4     3 cy                              4      9 hat

 id: 1  Tab next  [m]ark join column  [o uid: 1  Tab next  [m]ark join column  [
 Joined on A.id = B.uid -- 5 rows -- matching rows only, exact text -- 4 columns
     A.id A.name   B.uid B.item
  1     1 ann          1 cup
  2     2 bob          2 pen
  3     2 bob          2 ink
  4     2 bo           2 pen
  5     2 bo           2 ink

 A.id: 1  Tab next  [o] rows  [e] match  [z]oom  F2 save  F1 keys  [q]uit
```

**File A**, top left, is always the left pane's file and **File B**, top
right, the right pane's, whichever pane is active — as `D` keeps the left
pane's file on the left. Both must be tables the table browser opens (`.tsv`,
`.csv`, `.tab`, `.psv`), but not the same kind: a TSV joins a CSV, and a file
on an SFTP pane joins one inside a zip. A pane offering no single table — on
a directory, with two files tagged, listing find results — is refused with
the reason, as `D` refuses it.

**Picking the columns.** In File A and in File B, **`m`** marks the cursor's
column as a join column, and `m` again unmarks it. Mark more than one to join
on several: they pair up **in the order you marked them**, A's first with B's
first, A's second with B's second, and a row matches only when every pair
does. Each marked column's header shows its place in the pairing (`1:id`,
`1:uid`), and the output's title says it in full: `Joined on A.id = B.uid`.
Until both files have the same number of columns marked, the bottom half says
what to do instead.

**The output** is every combination of an A row and a B row that match: a
value found twice in A and three times in B gives six rows, in A's order and,
within each A row, B's. Its columns are all of A's and then all of B's, each
named for its file — `A.id`, `B.id` — so two columns of the same name stay
apart in the grid, in a filter and in a saved file. To leave some out, hide
them with `-` in the output: `F2` saves only the columns shown.

- **`o`** — which rows are kept: *matching rows only*; *matching rows, and
  every row of A*, an A row with no match getting a blank B side; or
  *matching rows, and every row of A and B*, the unmatched B rows after the
  rest, in B's order.
- **`e`** — how strict a match is: *exact text*; *any case, spaces trimmed*
  (`Ann ` matches `ann`); or *any case, spaces trimmed, numbers by value*
  (`7`, `7.0` and `007` are one value). Numbers are compared exactly, not as
  floating point, so two twenty-digit identifiers that differ in the last
  digit stay apart.
- **A blank key matches nothing.** A row whose join cells are all empty is
  not matched with every other such row — in a results file blank is the
  commonest value of all, and those combinations are rows nobody wants. Such
  rows are kept only where unmatched rows are, and the title counts them.

**The three regions are table browsers.** **`Tab`** and **`Shift-Tab`** move
the keyboard between them; the one with the keyboard has the bright title and
footer. Each keeps all of the table browser's keys — `f`, `=`/`!` and
`Backspace` to filter, `s` to sort, `Enter` for the row as a record, `i` for
a column's summary, `F` to freeze, `-`/`+` to hide and show, `/` to find —
and the output follows what the two files show: it is made from the rows each
one keeps, in the order shown, so filtering File A down to one city joins just
those rows, and sorting it reorders the output. Moving the output's cursor
moves File A's and File B's to the rows that output row came from. **`z`**
zooms the region with the keyboard to the whole screen and back, **`F1`**
lists these keys, and **`q`** (or `Esc`) goes back to the panes.

**Saving.** `F2` in the output saves the joined rows, the columns shown and
the header, as `F2` does in the table browser: beside File A, offered as
`people-orders.joined.tsv`, in the format its name asks for. `F2` in File A or
File B saves that file's view.

**Limits.** Each file is read as the table browser reads it, up to 16 MB and
50,000 rows, and a file only partly read says so in its own title and the
output's. The output holds at most 50,000 rows as well: a join that would make
more stops there, without making the rest, and its title says it was cut
short. On an 80x24 terminal each file has its quarter and the output the
bottom half; a terminal smaller than 40x10 says so, and `z` still shows one
region at a time on it.

## One pane at a time

Press **`z`** — or tick **Options ▸ Single pane** — and the active pane fills
the desktop. The other pane is not closed: its location, connection, history,
tags and any plug-in stay exactly as they were, and a terminal in it keeps
gathering output, ready for when it comes back. The right-hand end of the hint
line says it is there and where it is (`right pane hidden: sftp://web1:/srv`).
`z` again brings both back.

- **`Tab` flips to the hidden pane**, at full width, like switching tabs; the
  one you left is now the hidden one. **`Ctrl-U`** swaps the two and brings the
  hidden one out in the same way.
- **Copy, move, extract and sync use the hidden pane without showing it, and
  name it first.** `F5`/`F6` ask *Copy 'notes.txt' to the hidden pane, local:*
  with its directory filled in below, `x` asks the same, and `F9`'s
  confirmation marks the hidden side `(hidden pane)`. `D` compares the two
  panes' files full-screen, as it always does, and `=` says where it has sent
  the hidden pane.
- **Anything that works in both panes brings both back while it runs:**
  `h` (head + tail of the other pane's file, which you steer from the other
  pane), a plug-in that works on the other pane — Grep, Find, the table tools,
  and any of your own unless it says otherwise — and `Ctrl-]` then `Tab` from a
  terminal, which keeps the shell in view beside the pane it handed the
  keyboard to until you come back to it. When it closes, or you return, it is one pane again. A
  terminal, or a plug-in that has no use for the other pane (Processes, SSH
  doctor), has the whole width to itself.
- **In a terminal, it is `Ctrl-]` then `z`**, because `z` itself goes to the
  shell. The terminal is zoomed to the full width — all 80 columns of an
  80-column screen — and the program is told its new size, as when the window
  is resized, so vim, less and top redraw to fit. `Ctrl-]` `z` again brings
  both panes back. Closing the terminal ends a zoom made this way and gives
  the pane's listing back beside the other pane; one that `z` or the menu has
  since turned off and on again stays.

To start this way every time, set `[ui] panes = 1` in the
[configuration](configuration.md).

## Viewing and editing in a pane

`F3` and `F4` normally take the whole terminal until you close them. Tick
**Options ▸ View and edit in a pane** (or set `[ui] open_in = pane` in the
[configuration](configuration.md#ui-open_in--f3-and-f4-in-a-pane)) and they
open in a pane instead, so the file manager is one key away while you read or
edit.

- **It opens alone, at full width**, with the menu bar, the hint line and the
  F-key bar still there. It is [single mode](#one-pane-at-a-time), turned on
  for the view: the hint line says which pane is out of sight.
- **`z` shows two panes**: the file on one side, the listing it came from on
  the other. `z` again goes back to the file alone. In the editor, where `z`
  is a letter to type, it is **`Ctrl-]` then `z`**, as in the terminal, and
  that works in every viewer too.
- **`Ctrl-]` then `Tab` gives the listing the keyboard**, with the view kept in
  sight beside it; **`Tab`** in the listing comes back. The listing moves,
  opens and copies as usual, and **`F3` on the next file there shows it in the
  same view**, keeping the panes as they are. `Ctrl-]` then `q` closes, as the
  view's own keys do.
- **Every viewer keeps its own keys**: search (`/`, `n`, `N`), wrap, line
  numbers and colour, PDF and slide paging with `Tab`, sheet tabs, table
  filters and sorting, the floor plan's zoom, image pan and zoom. Search and
  filter prompts open over the screen as they always did. A picture is drawn
  in half-blocks, as [quick view](#quick-view) draws it; `Enter` (or `g`) shows
  it full-screen with its real pixels.
- **It keeps its place**: the scroll position, a search, the editor's cursor
  and unsaved text all survive every switch.
- **Closing puts everything back**: `q` or `Esc` in a viewer, `F10` or
  `Ctrl-Q` in the editor. The pane gets its listing back as it was, the panes
  go back to what they were before `F3` (one, if you had pressed `z` before),
  and the keyboard returns to the listing the file came from.
- **The view opens in the other pane**, as quick view does, so the two-pane
  view puts the listing you were browsing beside it. When the other pane is
  running something of its own — a terminal, a plug-in — it opens in this one
  instead, for that once; with both panes busy it opens full-screen.
- **An outside pager or editor opens in a pane too.** With **Options ▸ Viewer**
  or **Editor** set to `less`, `vim` or `$EDITOR`, the program runs in the
  pane's [terminal](#the-terminal-in-a-pane), alone at full width, and the
  pane closes when it exits; `Ctrl-]` then `z` and `Ctrl-]` then `Tab` work as
  in the terminal. A remote file is fetched to a private copy and written back
  when it changed, exactly as [full-screen](#editing-with-your-own-editor). A
  program that will not start, or exits with an error, leaves its pane open
  saying so until you press a key.
- **Unsaved edits are never lost without asking.** Quitting (`F10`, `q` or
  `Ctrl-C` from the other pane, or **File ▸ Exit**), or opening something else
  over the editor, asks first whether to discard them. Deleting, moving,
  renaming or copying over the file from the other pane is refused while it is
  open with changes not saved — and while an outside editor is still running
  on it, since what it holds cannot be seen from outside.

**Options ▸ Configuration** still opens `config.ini` full-screen: it has to
know the edit is finished before it can say it was saved.

## Finding what is taking up the space

Press **`u`** and the pane stops saying `<DIR>`: every subdirectory shows what
is under it, and the `Modify time` column becomes a **`Share` bar** scaled to
the biggest thing in *this* directory — files included, so a single huge
archive stands out as clearly as an overgrown folder.

There is no total and no separate report, because the answer to "where has my
disk gone?" is a path, not a number. Follow the longest bar down with `Enter`,
and the pane measures the directory you land in; `Backspace` comes back up.
When you find it, you are standing in it, with the usual `F8` and `F5` to hand.

The walk runs **between keystrokes**, in slices of about 15 ms, so the pane
keeps answering the keyboard while it counts: a key pressed at the worst
moment waits one slice, which nobody perceives as lag. A slice rather than a
number of directories is what lets the same code suit both backends — a local
listing costs microseconds and an SFTP one is a network round trip, so a fixed
count would be far too slow for one or far too unresponsive for the other. A directory still being
counted shows its running total in the dimmer colour; when it settles, that is
the final figure. Totals are remembered as you move about, so walking back up a
tree you have already measured costs nothing, and **`Ctrl-R`** (reload) is what
throws them away and measures again.

It is per-pane, like the hidden-file toggle: measure one side while the other
stays an ordinary listing. Symlinked directories are counted as the link
rather than followed — following would count the target twice, and a loop for
ever — so they keep saying `<DIR>`.

## Code and configuration files in colour

`F3` on a script or a configuration file colours it by its syntax, the way an
editor would: keywords, strings, comments, numbers, the names a `def` or a
`class` defines, configuration keys, and markers such as decorators, section
headers, YAML anchors and tags each get a colour of their own from the scheme.
A commented-out line, a string that never closes, or which key a value belongs
to can then be seen at a glance.

| Language | Known by |
| --- | --- |
| Python | `.py`, `.pyi`, `.pyw`, or a `#!` line naming `python` or `pypy` |
| Shell | `.sh`, `.bash`, `.zsh`, `.ksh`, `.bashrc`, `.profile`, `.zshrc` and the other shell dotfiles, or a `#!` line naming `sh`, `bash`, `zsh`, `dash` or `ksh` |
| YAML | `.yml`, `.yaml` |
| JSON | `.json`, `.jsonc` (with `//` and `/* */` comments), `.json5`, `.jsonl`, `.ndjson`, `.geojson` |
| TOML | `.toml`, `Pipfile`, `Cargo.lock`, `poetry.lock` |
| INI | `.ini`, `.cfg`, `.conf`, `.cnf`, systemd's `.service`/`.socket`/`.timer`, `.desktop`, `.gitconfig`, `.editorconfig` and the like |

Suffixes are matched in any letter case, and `/usr/bin/env` is looked through
on a `#!` line, so `#!/usr/bin/env python3` is Python. Everything else — a
`.txt`, a log, a script in a language not listed — is drawn exactly as before.

- **`c` turns the colour off**, and on again. The footer shows `[c]olour`
  whenever there is colour to turn off.
- **Search, wrapping, line numbers and sideways scrolling** work as on any
  file, each colour staying on its own characters; search matches are drawn
  over the colour.
- **Multi-line constructs** are followed from line to line: Python's
  triple-quoted strings, shell here-documents and quotes nested in `$(...)`,
  YAML's `|` and `>` block scalars, TOML's multi-line strings and arrays. One
  that never closes colours the rest of the file as the language would read
  it, and nothing worse.
- **A file over 2 MiB opens plain**, at once, with `[plain: over 2 MiB]` in
  the title, so a generated file or a log with a code suffix does not hold up
  `F3`.
- **Remote panes** are coloured the same as local ones.

The colours are the scheme's own (see [Look and feel](look-and-feel.md)):
`mono`, or a terminal without colour, shows keywords in bold and comments dim.
The built-in editor (`F4`) does not colour yet.

## Viewing with your own pager

`F3` opens the built-in viewer, and for a text file **Options ▸ Viewer** can
point it at `less`, `less -R`, `more`, `$PAGER` — or `Other...` for any command
line you like, `bat --paging=always` included. *Built-in viewer* on the same
menu puts it back. The choice is remembered in `[ui] viewer`, and `$PAGER` is
expanded when the pager is launched rather than when the setting is read.

It applies to **plain text only**. A spreadsheet, table (TSV or CSV), document,
deck, PDF, image, markdown file or `.dc` layout keeps the browser built for it,
whatever the setting says (a `dc` calculator script is text, and goes to the
pager): a
pager handed a `.xlsx` shows you the bytes of a zip file, and choosing a pager
is an answer about text rather than a request to give up the other viewers.
Code and configuration files *are* text, so the pager gets them — without the
built-in viewer's colours; `bat --paging=always` colours them its own way.

The rest matches `F4`: the terminal is handed over while the pager runs, and on
a remote pane the file is fetched to a private temporary copy (mode `0700`,
8 MB ceiling) and read there. Nothing is written back — a pager has nothing to
send — so the copy is removed however the pager exits. With **Options ▸ View
and edit in a pane** ticked, the pager runs in a pane instead — see
[Viewing and editing in a pane](#viewing-and-editing-in-a-pane).

## The terminal in a pane

`t` turns the active pane into a terminal running your shell in the pane's
directory; the other pane goes on working. On a local pane the shell runs on
a pty of its own; on an SFTP or SSH pane it is an interactive shell on the
connection the pane already has, so there is no second login. (An FTP pane
has no shell to offer.)

It is a terminal emulator, not a line printer: colours (the sixteen, the 256
and 24-bit), bold, underline and reverse, cursor addressing, scroll regions,
the line-drawing characters, wide characters, and the alternate screen that
full-screen programs draw on. So `ls --color`, `git diff`, coloured prompts
and **vim, less, man, top and htop** all work in the pane, and when vim or
less exits the shell's screen comes back as it was. The shell is told
`TERM=xterm-256color` — what the emulator implements, and an entry nearly
every host has; if a remote host has never heard of it, set `TERM` to
`xterm` there.

**Keys.** Every key goes to the program, including F1–F12, `PgUp`/`PgDn`,
`Esc`, `Tab` (completion), and the arrows, `Home` and `End` with `Ctrl`, `Alt`
or `Shift`, which vim and the shell use to move a word at a time. One key is
the terminal's own, **`Ctrl-]`**, which opens a small menu in the pane's
footer:

| After `Ctrl-]` | |
|---|---|
| `Tab` | switch to the other pane; the shell keeps running, and `Tab` or a click comes back |
| `z` | zoom: the terminal at the full width ([one pane at a time](#one-pane-at-a-time)), and `z` again for both panes; the program is told its new size |
| `q` | close the terminal |
| `PgUp` or `[` | scroll back through what has gone off the top |
| `Ctrl-]` | send a `Ctrl-]` to the program |
| `Esc`, anything else | close the menu |

While scrolled back, `PgUp`/`PgDn`, the arrows and `Home` move through the
history, and any other key returns to the live screen without being sent.
The mouse wheel scrolls back too (a full-screen program such as less keeps no
history in the pane, so there it does nothing), and a click on the other pane
switches to it. Exiting the shell (`exit`, `Ctrl-D`) closes the terminal.

**Colours.** The terminal is drawn on your outer terminal's own background —
usually black — rather than the pane's blue, because `ls --color` paints
directories blue and every program's colour scheme assumes the terminal's own
background. Colours come down to what the outer terminal has: 24-bit colour
to the nearest of 256, and on a 16- or 8-colour terminal to the nearest of
those. When curses runs out of colour pairs (an attribute can name only 255)
a colour takes the nearest pair already made.

**`Esc` is prompt.** curses waits after `Esc` to see whether a key's sequence
follows, a whole second by default; Meridian sets 25 ms, so leaving insert
mode in vim does not lag. An `ESCDELAY` in your environment is left as it is.

A pane is half the screen, and a few programs assume 80 columns. `!` hands a
program the whole real terminal instead: full width, true colour and the
outer terminal's own mouse handling.

## Running commands in the background

`&` runs a command in the background: `python3 -m http.server` serving the
directory you are browsing, a dev server, `tail -f`, a watcher. It runs in a
directory you choose and goes on running while both panes keep working, and
its terminal keeps collecting what it writes, so you can look at it in a pane
whenever you want and leave it again without stopping it. (A command in a `t`
pane holds that pane for as long as it runs, and closing the pane ends it;
`!` holds the whole screen.)

`&` (or **Command ▸ Background commands…**) opens the commands menu:

```
┌──────────────── Background commands ────────────────┐
│ Blank directory: /home/me/site                      │
│                                                     │
│ b  docs  --  make livehtml  (in /home/me/docs)      │
│ h  http  --  python3 -m http.server 8000            │
│ t  Type a command...                                │
│ a  Add...                                           │
│ e  Edit...                                          │
│ d  Delete...                                        │
│ c  Cancel                                           │
└─────────────────────────────────────────────────────┘
```

- **A saved command** starts at once, by its letter, as a preset opens with
  `b`. It runs in its own directory if it names one, and otherwise in the
  active pane's directory — the menu shows which that is. If it is running
  already you are asked whether to show it, start another, or cancel.
- **Type a command…** asks for a command line and runs it in the active
  pane's directory. (In a pane listing find's hits, that is the directory
  searched, whichever hit the cursor is on.) Then it offers to save it to the list (`Esc` says no),
  under a name and with a directory — the one it ran in, which you can clear
  so that it runs wherever the active pane is.
- **Add…**, **Edit…** and **Delete…** keep the list: a name, a command line
  and an optional directory, one prompt each. Edit changes an entry in
  place, renaming included, and Delete asks first. A name cannot be empty,
  contain `[` or `]`, or be `DEFAULT`, as with presets.

The command line is run by your shell (`$SHELL -c`, or `/bin/sh -c`), so
pipes, `&&` and `$VARS` work as they do at a prompt. Each command gets a
terminal of its own — a pty, `TERM=xterm-256color`, the emulator the `t`
terminal uses — in a process group of its own. Its output is read on a thread
of its own, so a command that writes a lot (a server logging every request)
never stops on a full terminal, whether or not anything shows it, and even
while a dialog, the editor or the full-screen shell has the screen. The
terminal keeps its screen and the last 2,000 lines of history.

**Commands run on this computer.** From an SFTP, SSH, FTP or archive pane,
Type a command… and a saved command without a directory of its own are
refused, with a message saying so; a saved command that names a directory
runs from any pane.

**Seeing one.** Running commands are listed in the jobs list (`J`), after the
copies and moves, numbered `&1`, `&2`… with their state — running, stopped,
`exited (status N)` — and where they run. `Enter` on one shows its terminal
in the pane, at the pane's size (the program is told, and redraws to fit).
There it is the `t` terminal: every key goes to the program, `Ctrl-C`
included, and **`Ctrl-]`** opens the menu in the footer:

| After `Ctrl-]` | |
|---|---|
| `q` | hide the terminal: the pane gets its listing back, and the command keeps running |
| `k` | stop the command, after asking |
| `Tab`, `z`, `PgUp` | the other pane, zoom, scroll back, as in the `t` terminal |

A command is shown in one pane at a time; asking for it in the other pane
moves it there. Nothing that closes a pane stops it: `Ctrl-]` `q`, opening a
terminal, a plug-in or head + tail over it, swapping the panes, single pane.

**Stopping one** — `k` in the jobs list or `Ctrl-]` then `k` in its terminal,
after a confirmation — ends its whole process group: `SIGTERM`, then
`SIGKILL` for anything still there two seconds later. So the children it
started, a server's workers or the steps of `make serve`, go with it.

**When one ends**, by itself or stopped, the status line says so with its
exit status, and it stays in the jobs list, `exited (status N)` or `stopped`,
with its last screen and its history still there to read (`Enter`, then
`PgUp` or the wheel). `d` in the jobs list removes it; starting it again
replaces it. One that fails at once — the port is taken, the program is not
there — shows why on its screen. The status line counts the commands
running, beside the jobs.

**Quitting** with commands still running asks first, naming them; yes stops
every one, as above, and nothing Meridian started is left running after it
exits. Commands do not outlive Meridian, and are not started again when it
starts.

The list lives in `~/.config/meridian-commander/commands.ini` — see
[Configuration](configuration.md#commandsini--saved-background-commands).

## Containers: Podman and Docker

**Containers** (`p`, then `l`) puts this machine's Podman or Docker in the
active pane: what you have downloaded, what is running, a way to download
more, and a way into a running container. It runs the `podman` or `docker`
command line, the same commands you would type, and nothing else: no SDK and
no talking to a socket, so it sees exactly what your own `podman` or
`docker` sees.

It works on **local panes only**. An SFTP, SSH, FTP or archive pane is
refused with a message, and nothing is run.

**Two lists, one key apart.**

- **Containers** (`c`, where it opens): name, status, image and published
  ports. The running ones are listed; `a` adds the stopped ones, and `a`
  again hides them.
- **Images** (`i`): repository, tag, short ID, age and size — what
  `podman images` or `docker images` lists. An image with two names is
  listed under each.

The lists refresh by themselves every few seconds and keep the cursor on the
same container or image (by its ID) as they do. `/` filters (on the name,
the image, the ID or the status; `Esc` clears it), `o` sorts by the next
column and `O` reverses the order. `r` refreshes at once. `?` lists every
key.

**Getting into a container.** `Enter` on a running container opens a shell
inside it — `podman exec -it ID sh` — in the pane's own terminal, the one
`t` opens. It has all that terminal's keys: `Ctrl-]` then `Tab` for the
other pane, `z` to zoom, `q` to close, `PgUp` to scroll back. Leaving the
shell (`exit`, `Ctrl-D`) brings the list back. On a stopped container it says
so instead (`s` starts it). If the container has no `sh` — a distroless or
`scratch` image — or the shell ends with an error, the engine's message stays
on the screen until you press a key.

**Downloading.** `p` asks for an image name in the pane's footer
(`quay.io/podman/hello`, `alpine:3.20`, `docker.io/library/nginx`) and pulls
it in the pane's terminal, with the engine's own progress. When it ends, the
images list comes back with the new image under the cursor. If the pull
fails — a name that does not exist, no network, a short name with no
registry to look in — the error stays on the screen until you press a key.
Podman asks *which registry* a short name should come from when more than one
could serve it; that question is asked in the terminal, where you can answer
it. With [your own registry](#your-own-registry) set, a short name is pulled
from there instead.

**Finding something to download.** `f` asks for a search term and lists what
the registries return, name and description, in their own order. `Enter` on
a result pulls it; `Esc` goes back to the images. Podman searches the
registries named under `unqualified-search-registries` in
`/etc/containers/registries.conf` (or `~/.config/containers/registries.conf`);
when none is named it finds nothing, so name the registry in the term:
`quay.io/alpine`. Docker searches Docker Hub only. With
[your own registry](#your-own-registry) set, a term with no registry in it
searches there.

**Managing.** Each of these asks first in the footer, naming the item by its
name and ID; `Enter` or `y` goes ahead, `Esc` (or any other key) cancels. The
result is shown in the footer and on the status line.

| Key | On | Does |
|---|---|---|
| `s` | a container | start it if it is stopped, stop it if it is running |
| `R` | a container | restart it |
| `F8`, `Del` | a container | remove it — refused while it is running: stop it first |
| `F8`, `Del` | an image | remove it; an image listed under several names loses only the name under the cursor |

These run in the background, so the list stays usable while a container takes
its ten seconds to stop. Nothing is ever forced and nothing deletes in bulk:
when the engine refuses — an image a container still uses — its message is
what you see.

**Which engine.** Podman if it is installed, otherwise Docker; `engine =` under
[`[plugin:containers]`](configuration.md#plugincontainers--podman-or-docker)
chooses one. With neither installed the plug-in does not open, and says so.
If the engine is installed but cannot be reached, the pane shows the engine's
own message and that `r` retries, and stops refreshing by itself until you
do. That happens while Podman's virtual machine is stopped on macOS
(`podman machine start`), while Docker's daemon is not running, or when you
have no permission on Docker's socket (join the `docker` group, or run
Docker rootless). Every listing has a time limit, so a daemon that has hung
cannot freeze the file manager.

**Rootless and rootful.** The lists are what *your* `podman` or `docker`
sees. Rootless Podman lists only your own images and containers;
`sudo podman` keeps a separate set, which this pane does not show.

**Safe with any name.** Every command is run as a list of arguments, never
through a shell, and containers and images are acted on by their IDs. A name
you type is pulled only if it is an image name (letters, digits and
`._/:@+-`, starting with a letter or digit), so nothing typed can run a
command or be read as an option; a search term is passed after `--` for the
same reason. With a registry set, the name is checked as typed and again
with the registry in front of it.

### Your own registry

`registry =` under
[`[plugin:containers]`](configuration.md#plugincontainers--podman-or-docker)
names a registry of your own, such as `yard.example.lan:5000/team`. Then:

- `p` on a short name — one whose first part is not a registry, such as
  `myapp:1.2` or `team/app` — pulls it from there:
  `yard.example.lan:5000/team/myapp:1.2`. A name that names a registry
  (`quay.io/podman/hello`, `localhost/mybox`, `host:5000/app`) is pulled
  exactly as typed, so `docker.io/library/alpine` still reaches Docker Hub.
- `f` on a term with no registry in it searches
  `yard.example.lan:5000/team/term`. `Enter` on a result pulls it from the
  registry it was found in.
- The caption says `registry yard.example.lan:5000/team`, and the `pull>` and
  `find>` prompts show where a short name is going (`-> yard…/myapp:1.2`)
  before `Enter` sends it there.

A name counts as naming a registry the way the engines decide it: the part
before the first `/` has a `.` or a `:` in it, or is `localhost`. Log in
outside Meridian, with `podman login` or `docker login`; until then the
registry's "unauthorized" is what the pull or search shows. Searching a
private registry depends on what it offers: Podman falls back to its
catalogue, which may need permission to read, and Docker uses the old search
API, which most private registries do not serve. Either way, a registry that
refuses a search shows its own reason, not "nothing found".

A registry with no certificate, or a self-signed one, needs `tls_verify =
false` for Podman, which then passes `--tls-verify=false` on pulls and
searches from that registry and no other. Docker takes this from
`insecure-registries` in its daemon's `daemon.json` instead, and is never
passed the option. Writing `http://` in the address does not turn checking
off.

## Git: a repository on keys

**Git** (`p`, then `g`) puts the repository the *other* pane is in into the
active pane, as lists with a cursor: what has changed, the branches, the log
and the stash. Single keys act on the row under the cursor, so staging a
file, reading its diff and committing never means typing a command. It runs
this machine's `git` in that repository, and follows the other pane: browse
into another repository and the lists switch to it.

It works on **local panes only**. With the other pane on SFTP, SSH, FTP or an
archive, or in a directory that is not in a repository, the pane says so, and
comes to life as soon as the other pane moves into one.

**Four lists, one key apart.** `?` (or `F1`) lists every key.

- **Changes** (where it opens; `Esc` or `1` from the others): a header with
  the branch and its upstream, how far ahead or behind, the remote, the last
  commit, the stash, and a warning when a merge, rebase, cherry-pick, revert
  or bisect is half-finished; then every changed file, grouped as
  *Conflicted*, *Staged*, *Not staged* and *Untracked*. A file staged and
  changed again is in both groups, one row each.
- **Branches** (`b` or `2`): local and remote branches, the current one
  marked `*`, each with its upstream, how far ahead (`+2`) or behind (`-1`)
  it is (`=` when level, `gone` when the upstream was deleted), and its last
  commit.
- **Log** (`l` or `3`): this branch's commits with the graph, short hash,
  subject, author and age. It reads the newest 200 and reads further when
  the cursor reaches the end.
- **Stash** (`s` or `4`): the stash entries, newest first.

**Staging and committing**, in the changes list:

| Key | Does |
|---|---|
| `Space` | stage the file, or unstage it on a staged row; on a group's heading, the whole group. On a conflicted file, marks it resolved |
| `a` | stage everything, new files included |
| `Enter` | the file's diff: the staged diff on a staged row, the working-tree diff otherwise; a new file is shown as all added, an untracked directory as the files in it |
| `d` | discard the file's unstaged changes, after asking (below) |
| `e` | open the file in the editor `F4` would use |
| `c` | commit what is staged with a one-line message typed in the footer |
| `C` | commit in your editor, in the pane's terminal, for a longer message |
| `A` | amend the last commit: the footer offers its subject; `Enter` on it unchanged keeps the whole message, body and all, and anything else replaces it. The footer warns when the commit is already on the upstream |

`c` and `C` with nothing staged say so and run nothing. A diff opens over the
list, coloured by line; the arrows, `PgUp`/`PgDn` and `Space` scroll it,
`Left`/`Right` move sideways, and `Esc` (or `q`) goes back.

**Branches.** `Enter` switches to the branch under the cursor; on a remote
branch it makes a local one of the same name that follows it. `n` makes a new
branch from HEAD and switches to it (the name is checked with git first). `m`
merges the branch under the cursor into the current one, after asking; if it
stops on conflicts, the changes list comes back with them under
*Conflicted*. `F8` (or `Del`) deletes a branch after asking, with
`git branch -d`: one that is not merged is refused and stays, since this pane
never forces it. The branch you are on cannot be deleted, and a remote branch
is deleted by a push, which the footer spells out.

**The log.** `Enter` on a commit opens it: its message, author and date, and
the files it changed. `Enter` on a file shows its diff in that commit; `Esc`
goes back to the log, with the cursor on the same commit. A merge is shown
against the branch it was merged into.

**The stash.** `Enter` shows an entry's diff, `p` pops it (a pop that
conflicts leaves the entry where it was), and `F8` drops it after asking.
`S`, from any list, stashes the changes to tracked files; untracked files
stay where they are.

**Fetch, pull and push.** `f` fetches, `u` pulls and `P` pushes, from any
list, in the background: the lists stay usable, and the footer says what is
running. The first push of a branch sets its upstream on `origin` (or the
only remote) and says so. Nothing they run can stop and wait for a password
or a passphrase: git is told not to ask, and each has a time limit. When one
fails because git wanted to ask something — a typed credential, an ssh key
with a passphrase, a host key not yet trusted — or because it ran out of
time, the footer offers to **run the same command in the pane's terminal**,
where git can ask and you can answer. The list comes back when it ends; if it
failed, its message stays until you press a key. A setup that never needs to
ask — an ssh agent, a credential helper — just works in the background.

**Discarding.** `d` asks first, naming the file, and only then acts:

- on a *not staged* row, the file goes back to its staged (or last
  committed) version: `git restore`. git cannot undo this.
- on an *untracked* file or directory, it is moved to the trash when `F8`
  uses the trash, and deleted for good otherwise; the question says which.
- on a *staged* row, it does nothing: `Space` unstages the file first.
- on a *conflicted* file, it does nothing: edit it (`e`), or take one side
  with `:checkout --ours -- FILE` (or `--theirs`).

**Typing a command.** `:` opens a `git>` line in the footer for anything the
keys do not cover; type the command without `git`. It runs in the other
pane's directory, in the background, and its output opens over the list. The
words the plug-in took before it had keys still mean what they meant:
`log` (or `log 5`) for the last commits one line each, `add PATH`,
`unstage [PATH]`, `commit A MESSAGE` (the rest of the line is the message),
`switch BRANCH`, `stash` to stash and `pop` to pop, and `push` with the same
first-push rule as `P`. Anything else goes to git as typed: `:rebase main`,
`:tag v1.2`, `:push origin --delete old`.

**Refreshing.** Every action reads the repository again and reloads the file
pane next door, which a switch, a pull or a pop can have changed from under
it. The lists are also read every few seconds, at once when the other pane
moves, and less often in a repository slow enough that reading it takes a
noticeable time. `r` reads at once. The interval, the time limit and how
many commits the log reads are under
[`[plugin:git]`](configuration.md#plugingit--the-git-pane).

**Safe with any name.** Every command is a list of arguments, never a shell
line. A file from the list reaches git only after `--`, with git's pathspec
patterns switched off, so a file called `-f` or `:(glob)*` is just a name.
Names with spaces, tabs, quotes, newlines or non-ASCII characters are read
exactly (git's `-z` output) and shown on one line, an unprintable character
as `?`.

## Searching a pane by name

In a pane almost every key is a hotkey — `d` deletes, `q` quits, `8` is `F8` —
so you cannot simply type a name to get to it. **`/`** (or **Command ▸ Search
by name**) turns on a search mode in which you can: until it ends, every
character you type is part of a name, the letters and digits that are hotkeys
included, and none of them does anything else.

- **Each character moves the cursor to the first entry whose name contains
  what you have typed**, counting from the top of the listing, so
  directories come first. A pattern all in lowercase ignores case, as the
  viewers' `/` does; one with a capital in it means it. `..` never matches.
  `Backspace` takes the last character off, and the cursor goes back to the
  first match of what is left.
- **`↓`/`↑` (or `Ctrl-N`/`Ctrl-P`) go to the next and previous match**,
  wrapping round at either end.
- **The pane's bottom frame shows the search**: `/ rep  2 of 5`, or
  `/ repx  not found` in the error colour, when the last character matched
  nothing; the cursor then stays on the last match, and `Backspace` takes you
  back. In a narrow pane the start of the pattern is trimmed, so what you
  just typed and the count stay in view.
- **`Insert` tags the match and goes on to the next one**, so one search can
  tag everything it finds. (`Space` is part of the name, since names have
  spaces.)
- **`/` again, or `Esc`, ends the search** and leaves the cursor where it is.
  **`Enter`, `Tab`, the F-keys and the other keys that are not text end it and
  then do what they always do**: `Enter` opens what the search found, `F5`
  copies it, `F8` deletes it. A mouse click ends it too. The F-keys' digit
  and letter aliases do not: inside the search they are part of the name.

It searches the listing the pane already has, so a remote or in-archive pane
is searched without asking the server again. In a pane running a terminal or
a plug-in, `/` goes to it as before: the Processes and provost browser
plug-ins keep their own `/`, which hides what does not match rather than
jumping to it.

### Filtering a pane

**`F`** (or **Command ▸ Filter…**) asks for a pattern, and the pane then shows
only the names that match it, and `..`, with the cursor on the first match.

- **Text matches anywhere in the name**, with the search's smart case: all
  lowercase ignores case, a capital means it. **`*`, `?` or `[` make it a
  glob**, matched against the whole name: `*.tsv`, `run_?.tsv`, `run_[12]*`.
- **Files and directories alike** are filtered.
- **The caption names it**: `[*.tsv: 120 hidden]`, and `, 2 tagged` when tags
  are among what it hides.
- **It hides, it does not untag.** A tag on a hidden entry is kept, and `F5`,
  `F6` and `F8` say how many of their items are not on the screen —
  *Copy 5 items (2 not shown) to:* — so nothing goes anywhere unseen without
  your being told.
- **`F` with an empty pattern shows everything again**, and so does leaving the
  directory: one filter per pane, for the directory it was set in. Reload
  (`Ctrl-R`), sort (`Ctrl-T`) and hidden files (`.`) keep it.

It works on the listing the pane already has, so a remote or in-archive pane
filters without asking the server again. `F` in a file pane is the filter; in
the table browser, which owns its pane, `F` freezes columns as before.

### Tagging by pattern

Midnight Commander's three keys, over what the pane shows:

- **`+`** asks for a pattern, pre-filled with `*`, and tags every name that
  matches it — so `+` then `Enter` tags every file. **`\`** asks the same way
  and untags what matches. **`-`** untags everything, and **`*`** inverts the
  tags. All three are also in the **File** menu.
- **Patterns** follow the filter's rule: `*`, `?` or `[` make a glob matched
  against the whole name (`*.tsv`, `run_?.tsv`), plain text matches anywhere
  in the name, and a pattern all in lowercase ignores case.
- **Files only**, under the field and on by default (`Ctrl-F` flips it), leaves
  directories out, so `*.tsv` does not take a directory called `old.tsv`
  with it.
- **A pattern that matches nothing** says so and changes nothing. `..` is never
  tagged, and with a filter on, the names it hides keep the tags they had.

### Permissions, owner and group

**`a`** (or **File ▸ Attributes…**) shows the permissions of the entry under
the cursor, or of the tagged entries, and changes them.

- **Nine boxes and an octal number**, two views of one value: the arrows (or
  `Tab`) move between the boxes and `Space` flips one, and typing octal digits
  sets all nine at once — the last three typed count, so `7`, `5`, `5` is
  `755`. Each follows the other as you go.
- **Tagged entries that disagree** show the bits they share as they are and
  the others as `[~]`, mixed, and as `?` in the octal. A mixed bit left alone
  stays each entry's own; flipping it sets it for all of them.
- **Owner and group** are shown, and `o` and `g` change them where the pane
  can: on a local or SSH pane by name, on SFTP by number, which is all SFTP
  takes. Only root may give a file away, and a group must be one of your own;
  a refusal is named at the end rather than hidden.
- **`r` changes everything under a tagged directory too**, after asking as a
  delete does. The walk does not follow symbolic links it meets, as
  `chmod -R` does not; the change can be cancelled, and what would not change
  is listed at the end.
- **FTP and archives** cannot change a mode, and say so.

**Options ▸ Long listing** adds a mode and an owner column to every pane, and
is remembered (`[ui] listing`, see [Configuration](configuration.md)).

### Quick view

**`Ctrl-Q`** (or **Command ▸ Quick view**) turns the *other* pane into the
viewer `F3` would open for the file under the cursor, and moving the cursor
shows the next file there — paging through a results directory one TSV or plot
after another, without opening and closing each. `Ctrl-Q` again gives the pane
back, at the place it was showing.

- **Every viewer**: text, Markdown, documents, decks, spreadsheets, TSV and
  CSV tables, PDFs, images and `.dc` floor plans. A directory shows how many entries it holds
  and what its files add up to; a file that will not open says why.
- **Images are drawn in half-blocks** in the quick view. A Sixel or kitty
  picture is written past curses, and curses repaints only what it thinks has
  changed, so its pixels could stay on the screen when the cursor moves on.
  `Enter` opens the full viewer, with the real pixels.
- **Remote panes do not fetch on every arrow key.** A remote file is fetched
  once the cursor has rested on it for a moment. A file a viewer has to read
  whole is fetched only up to a size (2 MiB remote, 32 MiB local); past it the
  pane says how large it is, and `Tab` then `Enter` loads it. Text is read only
  as far as a pane can use.
- **The keyboard stays in the listing.** `Tab` moves into the quick view, where
  the arrows and page keys scroll a text view, `Enter` opens the full viewer
  and `Esc` closes; `Tab` comes back. In single mode (`z`) both panes show
  while it is on. A pane already running something — a terminal, a plug-in —
  is not taken over.

`h` is its smaller sibling: head and tail of the file, in the pane you are in.

### Deleting to the trash

On a local pane **`F8`** asks **Move to trash**, **Delete permanently** or
**Cancel**. The trash is the desktop's own, so its window lists what went in
and can restore it:

- **Linux and the BSDs** follow the FreeDesktop.org specification: the trash in
  your home for anything on the same disk; on another disk, that disk's
  `.Trash/<uid>` when it has a proper shared one, or `.Trash-<uid>` at its top
  — a move to another disk would be a copy and a delete, which is what a trash
  is not. Each item gets an info file with where it came from and when, and a
  name already in the trash is never written over.
- **macOS** uses `~/.Trash`. Finder's **Put Back** reads metadata only Finder
  writes, so an item trashed here can be dragged back but not put back.
- **An item on a disk with no usable trash** is not deleted behind your back:
  you are asked whether to delete it permanently or skip it.
- **Remote panes and archives** have no trash: `F8` there asks the plain
  question, and says that it cannot be undone.

**Options ▸ Trash on delete** turns this off, so `F8` deletes permanently as it
used to; it is remembered as `[ui] trash` (see [Configuration](configuration.md)).

#### Looking in the trash

**`T`** (**Command ▸ Trash folder**, or **Trash folder** on the right-click
menu) points the pane at the trash, and **`<`** brings it back to where it was.
The status line says which directory it opened. It is the trash `F8` uses from
where the pane is:

- **Linux and the BSDs:** the trash's `files/` directory. On the disk your home
  is on, that is `$XDG_DATA_HOME/Trash/files` (`~/.local/share/Trash/files`
  unless `XDG_DATA_HOME` says otherwise). From a pane on another disk — a USB
  stick, a second drive — it is that disk's own trash, if anything has been
  trashed there, and the home trash if not.
- **macOS:** `~/.Trash`.
- **From a remote pane or an archive,** the pane switches to this computer's
  home trash, as a local preset would, and `<` takes it back to the server or
  the archive. Nothing on a server or inside an archive is treated as a trash.

Looking never leaves anything behind on another disk: a USB stick that has
never had anything trashed on it is not given a `.Trash-<uid>` because you
looked. A home trash that does not exist yet is made (`files/` and `info/`,
mode 0700), as `F8` would make it, so the pane opens on an empty trash.

In the trash the usual keys work: view (`F3`), compare (`D`), copy out (`F5`).
The names are the trash's, not the originals — a second `a.txt` is `a.2.txt`
here (`a 2.txt` on macOS) — and where each item came from is recorded only in
the trash's `info/*.trashinfo` files, on Linux and the BSDs.

- **`F8` in the trash** offers only **Delete permanently** (and **Cancel**):
  moving an item to the trash it is already in would only rename it there. An
  item at the top of `files/` goes with its `.trashinfo`, so the desktop's
  trash window does not list something that is no longer there.
- **Moving something out by hand** (`F6` to the other pane) is a manual
  restore: the item goes, but its `.trashinfo` stays behind in `info/`. Putting
  an item back where it came from, and emptying the trash, are not done here;
  use the desktop's trash window for those.
- **If the trash cannot be listed** the pane stays where it was, and the
  message says why. On macOS a terminal without **Full Disk Access** can be
  refused a listing of `~/.Trash` ("Operation not permitted"); the message then
  says to allow it in **System Settings ▸ Privacy & Security ▸ Full Disk
  Access** and restart the terminal.

### Opening with the system's application

**`w`** (**File ▸ Open with system app**) hands the file under the cursor to the
desktop, which opens it with whatever application it associates with that kind
of file: `open` on macOS, `xdg-open` on Linux and the BSDs, and `wslview` under
WSL when it is installed. It does not wait for the application, and nothing it
prints reaches the screen. The built-in viewers stay on `F3`.

- **A directory** on a local pane opens in the system's file browser. On a
  remote pane there is nothing local to open, and `w` says so.
- **A file on a server or inside an archive** is copied first, into a directory
  of its own under one private (mode 0700) directory made for this run, and
  that copy is opened. Changes to the copy are **not** sent back — use `F4`
  with your own editor for that (see [Editing with your own editor](#editing-with-your-own-editor)).
- **The copies are removed when Meridian exits.** An application still holding
  one open at that moment may lose it, so save anything worth keeping
  somewhere else first.
- **With no desktop** — Linux with neither `DISPLAY` nor `WAYLAND_DISPLAY` set,
  as over SSH, or no opener installed — nothing is run, and the status line
  says why.

## Finding files, and working on what was found

**`f`** (or **File ▸ Find files…**) asks for a name and searches the pane's
whole tree for it, on any backend — local, SFTP, SSH, FTP or inside an
archive. Plain text matches anywhere in a name; `*`, `?` or `[` make a glob.
The search can be cancelled, and it stops at 2,000 hits and says so. The hits
open in a list where `F3` (or `v`) views one, `F4` (or `e`) edits one, and
`Enter` (or `g`) takes the pane to the directory a hit is in, with the cursor
on it.

### Sending the hits to the pane

**`p`** in that list — or **Command ▸ Find files to pane…**, which skips the
list — puts every hit in the pane, as Midnight Commander's *panelize* does.
Each is listed by its path below the directory searched, and the caption says
what was looked for, how many were found and where:

```
╔═══╡ Find '*.tsv': 3 found under local:/data/runs ╞══════════════╗
║ Name                                             Size  Modify time║
║ ..                                              <DIR>      ?      ║
║ notes.tsv                                         512 Nov 16 10:02║
║ run_07/out/results.tsv                            40K Nov 15 18:40║
║ run_08/out/results.tsv                            41K Nov 15 19:12║
```

`(truncated)` follows the count when the search stopped at its 2,000. A path
too long for the pane loses its middle, so the run it is in and the file's
own name both stay in view: `run_07/o~sults.tsv`.

Everything the pane does with a name then works on the file itself, wherever
in the tree it is:

- **Tags, the filter and the search match the whole path.** `+` with
  `run_07*` tags everything found under `run_07`, and `*.tsv` every `.tsv`
  (a `*` matches across `/`). `\`, `-`, `*`, `Insert`/`Space`, `F` and `/`
  are as in a directory, and a tag a filter hides is still copied.
- **`F3`, `F4`, `Ctrl-Q`, `h`, `w`, `a`, `x` and `Enter`** — view, edit, quick
  view, head + tail, open with, attributes, extract, and run, open the archive
  or go into the directory — act on the hit, not on a file of the same name
  in the directory searched.
- **`F5` and `F6` keep each hit's path below the directory searched.**
  `run_07/out/results.tsv` copied to `/backup` lands at
  `/backup/run_07/out/results.tsv`, and the directories it needs are made, so
  run trees whose every run has the same file names stay apart. The question
  before replacing a file, kept permissions and links copied as links are as
  they are anywhere else, and **Background** works too.
- **`l`** makes links the same way: at each hit's path under the target.
- **`r`** renames a hit where it is: the prompt offers its own name, and a new
  name with a `/` in it is refused rather than moving the file.
- **`n` and `F7`** are offered the directory of the hit under the cursor, so
  what they make lands beside it, and it joins the list. A name is taken from
  the directory searched, as anywhere else.
- **A hit inside a tagged directory goes with that directory** rather than
  being copied, moved or deleted again on its own.
- **What `F6` and `F8` remove leaves the list** — to the trash or for good —
  and the cursor holds its place, as it does in a directory.

**The list is a snapshot, and `Ctrl-R` checks it.** Every hit is asked about
again and those no longer there leave it; the rest show their new size, time
and mode. It is one listing for each directory that holds hits, not a round
trip for each hit, so 2,000 hits on a server cost as many requests as the
directories they are in. It does not search again — what has appeared since is
not added; `f` again does that. A change made from the other pane, or outside
Meridian, shows at the next `Ctrl-R`.

**Leaving it.** `<`, `Backspace`, or `Enter` on `..` bring back the directory
searched, with the cursor on the way to the hit it was on: `run_07` for
`run_07/out/results.tsv`. Anything else that moves the pane — `Enter` on a
directory, `~`, `T`, `Ctrl-G`, `F2`, a preset, or `=` in the other pane —
leaves it too.

**Back and forward skip the list.** It is a view of the directory it was found
under, not a place of its own, so it is never recorded in the pane's history:
`<` from where the list took you returns to the directory searched, not to the
list, and making the list records nothing. `f` and then `p` make it again.

**What refuses it**, with a message rather than misreading it: `F9`, which
walks two directories and promises never to delete; `D`; `u`, the directory
sizes (a setting that was on waits for the directory to come back); and a
plug-in that works on the other pane, while that pane holds a list — the Grep
and table tools would take a hit's path for a name in a directory.

## Key bindings

Keys are read decoded, so anywhere text is typed — the editor, a rename or
mkdir prompt, a plug-in's input line, the shell in a pane — takes whatever the
terminal sends, accents and non-Latin scripts included, and stores exactly the
character that was typed. (Column arithmetic still counts one column per
character, so a script whose glyphs are two columns wide draws a little wide of
where it should.)

| Key | Action | Key | Action |
| --- | --- | --- | --- |
| `Tab` | switch active pane | `F1` | help: every key, in sections (see below) |
| `↑`/`↓` `j`/`k` | move cursor | `F2` | open / connect location |
| `PgUp`/`PgDn` | page | `F3` | view (`.md`, `.xlsx`, `.docx`, `.pptx`, `.dc`) |
| `Home`/`End` | first / last | `F4` | edit file |
| `Enter` / `→` | enter dir / view file | `F5` | copy to other pane (asks before replacing) |
| `Backspace` / `←` | parent directory | `F6` | move to other pane |
| `Insert` / `Space` | tag file | `F7` | make directory |
| `n` | new (empty) file here | `r` | rename the file under the cursor |
| `a` | permissions, owner and group (see below) | `l` | link in the other pane; on a link, change its target |
| `x` | extract the archive into the other pane | `/` | search this pane by name (see above) |
| `F` | filter: show only the names matching a pattern (see above) | | |
| `D` | compare both panes' files | `h` | head + tail of the other pane's file, in this pane |
| `K` | join both panes' tables on columns picked in each (see above) | | |
| `Ctrl-Q` | quick view: the other pane shows the cursor's file (see below) | | |
| `+` / `\` | tag / untag the names matching a pattern | `F8` | delete: to the trash on a local pane, or permanently (see below) |
| `-` / `*` | untag all / invert the tags | `w` | open with the system's application (see above) |
| `Ctrl-U` | swap panes | `F9` | synchronize panes; while auto-sync runs, stop it |
| | | `Shift-F9` / `S` | auto-sync: keep both panes in step until stopped (see [Auto-sync](transfers.md#auto-sync-keeping-the-panes-in-step)) |
| `Ctrl-R` | reload panes | `F10` | quit |
| `Ctrl-G` | go to path | `Ctrl-T` | change sort order: name, natural name (`run_2` before `run_10`), extension, size, time |
| `Esc` | the menu bar | `Alt+F`/`C`/`O`/`H` | a menu by name |
| `~` | home directory (this pane) | `=` | other pane: same location |
| `T` | the trash, in this pane (see above) | | |
| `<` / `>` | back / forward through this pane's history | `J` | background jobs: pause, resume, cancel (see [In the background](transfers.md#in-the-background)); on a command, `Enter` shows it, `k` stops it, `d` removes an ended one |
| `b` | presets: saved locations | `&` | background commands: start a saved one, type one, add, edit, delete (see [above](#running-commands-in-the-background)) |
| `.` | show/hide hidden files | `t` | terminal inside this pane (see above) |
| `u` | directory sizes in this pane | `z` | single pane: this one at full width, the other kept |
| `p` / F11 | plug-in mode (this pane) | `!` | full-screen shell |
| `f` | find files (browsable results) | `p` in the results | the hits in this pane, to tag, copy, move and delete (see above) |
| `C` | configuration menu | `Ctrl-]` | in the terminal: its menu — `Tab` other pane, `z` zoom, `q` close, `PgUp` scroll back; in a background command's terminal `q` hides it and `k` stops it |
| `Options ▸ Editor` | F4 opens your editor | `Options ▸ Viewer` | F3 opens your pager |
| `Options ▸ Single pane` | the same as `z`, ticked while on | `Options ▸ View and edit in a pane` | F3 and F4 open in a pane (see above) |

**F-key aliases** (for terminals that swallow function keys): press the digit
`1`–`0` for `F1`–`F10`, or the mnemonic letter — `?`/`1` help, `o` open/connect,
`v` view, `e` edit, `c` copy, `m` move, `d` delete, `s` sync, `q` quit;
`S` for `Shift-F9`, auto-sync.

**Mouse**: click to select and focus a pane, double-click to open a
file/directory, scroll wheel to move through the listing, **click the menu bar**
to open a menu, and **right-click** for a context menu of actions.

In the **menus and dialogs**: `Tab`/arrows move, the red letter of a caption
chooses it outright, `Enter` accepts and `Esc` closes. In a drop-down, `←`/`→`
walk to the neighbouring menu without closing the bar.

**The help** (`F1`, `1`, `?`, or **Help ▸ Contents**) lists every key in titled
sections: moving around, tagging, working on files, panes and views, the
viewers by file type, background work, the Options menu, the function keys
with their aliases, and the mouse. On a terminal 151 columns wide or more the
sections are laid out in two columns side by side, split where it evens their
heights out and never in the middle of a section; on a narrower one they are
one column. Whatever does not fit scrolls: `↑`/`↓` (or `j`/`k`) a row,
`PgUp`/`PgDn` a page, `Home`/`End` to either end. A scrollbar down the right
and the footer (`49/75` — the last row in view, of all of them) show where you
are. `Esc` or `Enter` closes it; any other key leaves it open.

A **message** works the same way when it is taller than the screen: it
scrolls, with a scrollbar and its position in the footer, and `Esc` or `Enter`
closes it. A message that fits closes with any key, as it always has.

In the **viewer**: `/` (or F7) searches — smart case (a lowercase pattern is
case-insensitive), matches highlighted, `n`/`N` next/previous with wrap-around;
`l` toggles line numbers, `w` toggles wrapping, `c` turns a code file's
colour off and on, arrows/PgUp/PgDn scroll, `Q` quits. Wrapping breaks at spaces and keeps the file's own line numbering, so a
paragraph occupying six rows is still one numbered line to search and jump to.
In the **Markdown viewer**: everything the text viewer does, plus `r` to
switch between the rendered view and the file as it was written.
In the **PDF viewer**: `Tab`/`Shift-Tab` (or `[`/`]`, `←`/`→`) page through,
arrows/PgUp/PgDn scroll a long page, `/` searches the whole document with
`n`/`N`, `i` opens a scanned page's image, `q` quits.
In the **floor plan** (`.dc`): arrows or `hjkl` move rack by rack and row by
row, `Enter` zooms in (site, room, row, rack), `Backspace` or `Esc` zooms out
(`Esc` at the top closes), `c` colours by role, tag, model or not at all, `q`
quits.
In the **image viewer**: arrows or `hjkl` pan, `+`/`-` zoom and `f` fits,
`n`/`p` (or Space) step animation frames, `c` switches between colour
half-blocks and the ASCII ramp, `g` between the terminal's real pixels
(Sixel/kitty) and half-blocks, `q` quits.
In the **slide browser**: `Tab`/`Shift-Tab` (or `←`/`→`, `[`/`]`, Space)
change slide, arrows/PgUp/PgDn scroll a slide that overflows, `t` shows the
speaker notes, `/` searches every slide's title, body and notes with `n`/`N`,
`q` quits.
In the **spreadsheet grid**: arrows/`hjkl` move a cell at a time, `PgUp`/`PgDn`
page, `g`/`G` jump to the first/last row, `Home`/`End` to the first/last column,
`Tab`/`Shift-Tab` (or `]`/`[`) change sheet, `/` searches the sheet with the
same smart case and `n`/`N`, `w` cycles the column-width limit, `q` quits. The
footer shows the cursor's cell reference and its value in full, which is where
to look when a column is too narrow for what is in it.
In the **table browser** (TSV, CSV): the spreadsheet grid's movement, `/`,
`n`/`N` and `w`, plus `f` to filter, `=`/`!` to keep or hide the rows holding
the cursor's value, `Backspace` to drop the last filter and `0` to clear them,
`s` to sort by the cursor's column (again for descending, again for neither),
`Enter` for the row as a record (`↑`/`↓` step rows, `Enter`/`q` return), `i`
for a summary of the cursor's column (`↑`/`↓` pick a value, `Enter`/`=` keep its
rows, `!` hide them, `←`/`→` other columns), `F` to freeze the columns up to the
cursor's, `-` to hide a column and `+` to show them all, `H` to read the first
line as data, `c` for the column colours, `#` for the comment lines above the
table, `q` quits.
In the **join screen** (`K`): `Tab`/`Shift-Tab` move between File A, File B
and the output, `m` marks or unmarks a join column in File A or File B, `o`
chooses which rows are kept, `e` how strict a match is, `z` zooms, `F1` lists
the keys, `q` returns to the panes; every table browser key works in each.
In the **terminal pane** (`t`): every key goes to the program. `Ctrl-]` then
`Tab` switches to the other pane, `z` zooms the terminal to the full width and
back, `q` closes the terminal, `PgUp` (or `[`)
scrolls back — then `PgUp`/`PgDn`/arrows/`Home` move through the history and
any other key returns — and `Ctrl-]` sends a `Ctrl-]` to the program. The
mouse wheel scrolls back too.
In a **background command's terminal** (`&`, then `Enter` in `J`): the same,
except that `Ctrl-]` then `q` hides it and leaves it running, and `Ctrl-]`
then `k` stops it.
In the **editor**: `F2` / `Ctrl-S` / `Ctrl-O` save, `F10` / `Ctrl-Q` quit,
`Ctrl-Y` / `Ctrl-K` delete a line, `Ctrl-L` toggles line numbers. Esc does
not quit — only `q`-style keys and `F10` leave the app, so a stray Esc never
throws you out.

## Running inside VS Code's integrated terminal

VS Code intercepts some control keys before they reach terminal programs:
`Ctrl-K` is a chord prefix (`terminal.integrated.allowChords`), and keys bound
to workbench commands in `terminal.integrated.commandsToSkipShell` (on some
platforms `Ctrl-Q`) never arrive. Every editor command therefore has a
VS Code-safe alias — use **`F2` to save, `F10` to quit, `Ctrl-Y` to delete a
line** and you'll never notice the difference. If you prefer the control-key
bindings, add this to your VS Code `settings.json`:

```json
{
  "terminal.integrated.allowChords": false,
  "terminal.integrated.commandsToSkipShell": ["-workbench.action.quit"]
}
```
