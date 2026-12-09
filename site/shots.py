# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""Take the website's pictures from the running app.

    python site/shots.py OUT [SCHEME ...]

Every picture is the real program: it runs on a pseudo-terminal against a
fixture tree, what it writes goes through its own terminal emulator
(:mod:`meridian_commander.vt`), and :mod:`render` draws the cells as an SVG.
So the pictures are retaken on every build and cannot fall behind the app.
Each one is taken in all three colour schemes, into ``OUT/turbo``,
``OUT/midnight`` and ``OUT/mono``, beside a ``.txt`` of its text and a
``sequence.json`` for the recorded run the first screen plays.

The right-hand pane is a real SFTP location.  The script starts a private
``sshd`` on a free port of 127.0.0.1, running as whoever runs the script (so
it needs no root and can log in only as that user), and the pane reaches it
through an alias, ``web01``, in the fixture home's ``~/.ssh/config``.

**What it needs:**

- ``/usr/sbin/sshd`` and ``ssh-keygen`` (Debian and Ubuntu: openssh-server);
- paramiko (``pip install -e ".[ssh]"``);
- ``/home/demo`` and ``/srv/www``, empty or made by this script before, and
  writable, so the panes' captions read as they would on a real machine::

      sudo install -d -o "$USER" /home/demo /srv/www

  The script fills both with fixtures and clears them again next time.  It
  refuses to touch either if it holds anything it did not put there.

Everything that could differ between runs is pinned: the fixtures' contents
and dates, the clock in the menu bar (14:06), the terminal's size, the locale
and the time zone.  A step that does not reach the screen it expects, or a
traceback anywhere, stops the run with the screen it got.
"""

from __future__ import annotations

import fcntl
import getpass
import json
import math
import os
import pty
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import termios
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [HERE, REPO, os.path.join(REPO, "tests")]

from content import SCHEMES  # noqa: E402
import render  # noqa: E402
from dc_examples import EXAMPLES  # noqa: E402

from meridian_commander import vt  # noqa: E402

ROWS, COLS = 30, 96
HOME = "/home/demo"
WWW = "/srv/www"
PROJECT = f"{HOME}/projects/webapp"
CONFIG = f"{HOME}/.config"
#: 2026-08-16 14:06 UTC: the clock in every picture, and the fixtures' "now".
STAMP = 1786889160
#: Left in the fixture home, so a later run knows it may clear it.
MARK = ".meridian-site-fixture"

DOWN, UP, RIGHT, LEFT = "\x1b[B", "\x1b[A", "\x1b[C", "\x1b[D"
ESC, ENTER, TAB = "\x1b", "\r", "\t"


class Failed(SystemExit):
    """A step did not get the screen it expected."""


# -- the fixture tree ------------------------------------------------------


def _png(path: str, width: int, height: int, pixel) -> None:
    """Write an RGB PNG with the standard library alone."""
    raw = b"".join(b"\0" + bytes(c for x in range(width) for c in pixel(x, y))
                   for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body)))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    with open(path, "wb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                     + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _harbour(x: int, y: int) -> tuple[int, int, int]:
    """A harbour at dusk: sky, sun, hills, a lighthouse and the water."""
    horizon = 70
    if y < horizon:
        t = y / horizon
        r, g, b = int(28 + 220 * t), int(30 + 110 * t), int(90 + 30 * t)
        if (x - 128) ** 2 + (y - 58) ** 2 < 13 ** 2:
            r, g, b = 255, 214, 120
        hill = horizon - 14 - 10 * math.sin(x / 23.0) - 6 * math.sin(x / 9.0)
        if y > hill and x < 110:
            r, g, b = 40, 58, 52
        if 36 <= x <= 41 and 30 <= y < horizon - 8:
            r, g, b = (236, 236, 228) if (y // 6) % 2 else (200, 40, 40)
        if 34 <= x <= 43 and 25 <= y < 30:
            r, g, b = 255, 240, 160
        return r, g, b
    t = (y - horizon) / (112 - horizon)
    r, g, b = int(30 + 20 * t), int(60 + 10 * t), int(110 - 30 * t)
    if abs(x - 128) < 18 - 14 * t and (y + x // 3) % 4 == 0:
        r, g, b = 250, 190, 110
    return r, g, b


TIDES_PY = '''"""Tide times for the harbour page."""

import datetime as dt
from dataclasses import dataclass

HIGH_WATER = 12.42  # hours between high tides


@dataclass
class Tide:
    when: dt.datetime
    height: float
    high: bool = True


def next_tides(start, count=4):
    """The next ``count`` tides after ``start``, alternating high and low."""
    tides = []
    for i in range(count):
        when = start + dt.timedelta(hours=HIGH_WATER / 2 * i)
        tides.append(Tide(when, 4.8 if i % 2 == 0 else 0.6, i % 2 == 0))
    return tides


if __name__ == "__main__":
    for tide in next_tides(dt.datetime(2026, 8, 16, 6, 12)):
        print(f"{tide.when:%H:%M}  {tide.height:4.1f} m  {'high' if tide.high else 'low'}")
'''

NOTES_MD = """# Release notes

Ship **1.4** on *Friday*.

- [x] Move the tide tables to `/srv/www/data`
- [ ] Rotate the TLS certificate
- [ ] Check `nginx.conf` on web01

| Host | Role | Disk |
| --- | --- | ---: |
| web01 | front | 61% |
| web02 | front | 58% |
| db01 | primary | 74% |

See [the runbook](https://example.com/runbook).
"""

FILES = {
    f"{PROJECT}/index.html":
        "<!doctype html>\n<title>Harbour Lights</title>\n"
        "<link rel=stylesheet href=assets/style.css>\n<main id=app></main>\n"
        "<script src=src/app.js></script>\n",
    f"{PROJECT}/NOTES.md": NOTES_MD,
    f"{PROJECT}/requirements.txt": "flask==3.1.0\ngunicorn==23.0.0\nrequests==2.32.3\n",
    f"{PROJECT}/CHANGELOG.md": "# Changelog\n\n## 1.4 - 2026-08-14\n\n- Tide tables.\n",
    f"{PROJECT}/src/tides.py": TIDES_PY,
    f"{PROJECT}/src/app.js":
        "const app = document.getElementById('app');\n"
        "fetch('data/tides.json').then(r => r.json()).then(show);\n",
    f"{PROJECT}/data/tides.json":
        '[{"when": "06:12", "height": 4.8}, {"when": "12:25", "height": 0.6}]\n',
    f"{PROJECT}/tests/test_tides.py":
        "from src.tides import next_tides\n\n\ndef test_four():\n"
        "    assert len(next_tides(None.__class__)) == 4\n",
    f"{PROJECT}/deploy/nginx.conf":
        "server {\n    listen 443 ssl;\n    server_name harbour.example;\n"
        "    root /srv/www;\n}\n",
    f"{PROJECT}/deploy/release.sh":
        "#!/bin/sh\nset -eu\nrsync -a --delete dist/ web01:/srv/www/\n",
    f"{PROJECT}/layout/iad1.dc": EXAMPLES["small"][0],
    f"{PROJECT}/assets/style.css":
        "body { font: 16px system-ui; }\nmain { max-width: 70ch; }\n" * 30,
    f"{WWW}/index.html": "<!doctype html>\n<title>Harbour Lights</title>\n",
    f"{WWW}/CHANGELOG.txt": "1.3 - 2026-07-30\n",
    f"{WWW}/assets/style.css": "body { font: 16px system-ui; }\n",
    f"{WWW}/src/app.js": "const app = document.getElementById('app');\n",
}


#: Every name the fixtures leave in the web root, the copies included.
WWW_NAMES = {"index.html", "CHANGELOG.txt", "assets", "src", "NOTES.md"}


def _claim() -> None:
    """Empty the two fixture roots, if they are ours to empty.

    ``/home/demo`` is ours if it is empty or holds the mark a run left.  The
    web root keeps no mark, since the SFTP pane would list it: it is ours if
    it is empty, or if the home is ours and it holds only fixture names.
    """
    for root in (HOME, WWW):
        if not os.path.isdir(root):
            raise Failed(f"{root} does not exist.  Make it first:\n"
                         f'    sudo install -d -o "$USER" {HOME} {WWW}')
    home, www = os.listdir(HOME), os.listdir(WWW)
    if home and MARK not in home:
        raise Failed(f"{HOME} holds files this script did not put there; "
                     "it will not clear them.  Use an empty directory.")
    if www and not (MARK in home and set(www) <= WWW_NAMES):
        raise Failed(f"{WWW} holds files this script did not put there; "
                     "it will not clear them.  Use an empty directory.")
    for root, names in ((HOME, home), (WWW, www)):
        for name in names:
            path = os.path.join(root, name)
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
            else:
                os.unlink(path)
    with open(os.path.join(HOME, MARK), "w") as handle:
        handle.write("Made by meridian_commander's site/shots.py, which clears "
                     f"this directory and {WWW} each time it runs.\n")


def build_fixtures(ssh_port: int, scheme: str, key: str) -> None:
    """Lay the fixture tree out afresh, with fixed contents and dates."""
    _claim()
    for path, body in FILES.items():
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as handle:
            handle.write(body)
    _png(f"{PROJECT}/assets/harbour.png", 192, 112, _harbour)
    os.chmod(f"{PROJECT}/deploy/release.sh", 0o755)
    # Dates spread over the three weeks before the clock, the web root's a
    # little older, so the listings read like a project in progress.
    day = 86400
    walk = sorted(os.walk(PROJECT)) + sorted(os.walk(WWW))
    for i, (folder, dirs, files) in enumerate(walk):
        for j, name in enumerate(sorted(dirs + files)):
            path = os.path.join(folder, name)
            when = STAMP - (20 - (i * 3 + j) % 17) * day + (i * 7 + j * 13) % 600 * 60
            if path.startswith(WWW):
                when -= 9 * day
            os.utime(path, (when, when))
    # The way to web01: an alias, a key, and a preset that uses them.
    ssh = f"{HOME}/.ssh"
    os.makedirs(ssh, mode=0o700)
    shutil.copy(key, f"{ssh}/id_ed25519")
    os.chmod(f"{ssh}/id_ed25519", 0o600)
    with open(f"{ssh}/config", "w") as handle:
        handle.write(f"Host web01\n    HostName 127.0.0.1\n    Port {ssh_port}\n"
                     f"    User {getpass.getuser()}\n"
                     f"    IdentityFile {ssh}/id_ed25519\n")
    # /etc/bash.bashrc sets its own prompt, so the shell's has to come after.
    with open(f"{HOME}/.bashrc", "w") as handle:
        handle.write("PS1='demo@harbour:\\w\\$ '\n")
    app = f"{CONFIG}/meridian-commander"
    os.makedirs(app)
    with open(f"{app}/config.ini", "w") as handle:
        handle.write(f"[ui]\nscheme = {scheme}\n")
    with open(f"{app}/presets.ini", "w") as handle:
        handle.write(f"[www]\nscheme = sftp\nhost = web01\npath = {WWW}\n")


# -- web01: a private sshd -------------------------------------------------


class Server:
    """An sshd on 127.0.0.1 that only the fixture key can log in to."""

    def __init__(self) -> None:
        sshd = shutil.which("sshd") or "/usr/sbin/sshd"
        if not os.path.exists(sshd) or not shutil.which("ssh-keygen"):
            raise Failed("sshd and ssh-keygen are needed for the SFTP pane "
                         "(Debian and Ubuntu: apt-get install openssh-server)")
        self.dir = tempfile.mkdtemp(prefix="meridian-site-sshd-")
        for name in ("host", "client"):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "",
                            "-C", f"meridian-site-{name}",
                            "-f", os.path.join(self.dir, name)], check=True)
        self.key = os.path.join(self.dir, "client")
        shutil.copy(self.key + ".pub", os.path.join(self.dir, "authorized_keys"))
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        config = os.path.join(self.dir, "sshd_config")
        with open(config, "w") as handle:
            handle.write(
                f"Port {self.port}\nListenAddress 127.0.0.1\n"
                f"HostKey {self.dir}/host\nPidFile {self.dir}/sshd.pid\n"
                f"AuthorizedKeysFile {self.dir}/authorized_keys\n"
                "PasswordAuthentication no\nKbdInteractiveAuthentication no\n"
                "UsePAM no\nStrictModes no\nPermitRootLogin prohibit-password\n"
                "Subsystem sftp internal-sftp\n")
        if os.geteuid() == 0:
            # Run as root, sshd separates privileges into this directory.
            os.makedirs("/run/sshd", mode=0o755, exist_ok=True)
        self.process = subprocess.Popen([sshd, "-D", "-e", "-f", config],
                                        stderr=subprocess.PIPE)
        deadline = time.time() + 10
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise Failed("sshd stopped: " + self.process.stderr.read().decode())
            try:
                socket.create_connection(("127.0.0.1", self.port), 0.2).close()
                return
            except OSError:
                time.sleep(0.1)
        raise Failed("sshd did not start listening")

    def stop(self) -> None:
        self.process.terminate()
        self.process.wait(5)
        shutil.rmtree(self.dir, ignore_errors=True)


# -- driving the app -------------------------------------------------------

#: Run the app with the clock stopped at STAMP.
LAUNCH = f"""
import runpy, sys, time
_strftime = time.strftime
def strftime(fmt, t=None):
    return _strftime(fmt, time.localtime({STAMP}) if t is None else t)
time.strftime = strftime
sys.argv = ["meridian", *sys.argv[1:]]
runpy.run_module("meridian_commander", run_name="__main__")
"""


class Session:
    """One run of the app on a pseudo-terminal, read through ``vt.Screen``."""

    def __init__(self, server: Server, scheme: str, left: str = PROJECT,
                 remote: bool = True) -> None:
        build_fixtures(server.port, scheme, server.key)
        env = {
            "TERM": "xterm-256color", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
            "HOME": HOME, "XDG_CONFIG_HOME": CONFIG, "TZ": "UTC",
            "PATH": "/usr/local/bin:/usr/bin:/bin", "PYTHONPATH": REPO,
            "ESCDELAY": "25", "USER": "demo", "LOGNAME": "demo",
            "SHELL": "/bin/bash",
        }
        pid, fd = pty.fork()
        if pid == 0:                                    # pragma: no cover
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
            os.chdir(left)
            os.execve(sys.executable, [sys.executable, "-c", LAUNCH, left, HOME], env)
        self.pid, self.fd = pid, fd
        self.screen = vt.Screen(ROWS, COLS)
        self.wait("10Quit")
        if remote:
            self.connect()

    def connect(self) -> None:
        """Point the right-hand pane at web01:/srv/www, from the preset."""
        self.send(TAB)
        self.send("b", "www")
        self.send("w", "@web01:/srv/www")
        self.wait("CHANGELOG.txt")
        self.send(TAB)

    def pump(self, quiet: float = 0.35, limit: float = 8.0) -> None:
        """Read what the app writes until it is quiet for ``quiet`` seconds."""
        end = time.time() + limit
        last = time.time()
        while time.time() < end:
            ready, _, _ = select.select([self.fd], [], [], 0.05)
            if ready:
                try:
                    data = os.read(self.fd, 65536)
                except OSError:
                    return
                if not data:
                    return
                self.screen.feed(data)
                reply = self.screen.take_replies()
                if reply:
                    os.write(self.fd, reply)
                last = time.time()
            elif time.time() - last > quiet:
                return

    def text(self) -> str:
        return render.text(render.cells(self.screen))

    def wait(self, marker: str, limit: float = 15.0) -> None:
        """Read until ``marker`` is on the screen, then until it settles."""
        end = time.time() + limit
        while time.time() < end:
            self.pump(quiet=0.2, limit=0.5)
            if "Traceback" in self.text():
                raise Failed("the app wrote a traceback:\n" + self.text())
            if marker in self.text():
                self.pump(quiet=0.4, limit=3)
                return
        raise Failed(f"never saw {marker!r} on the screen:\n{self.text()}")

    def send(self, keys: str, marker: str | None = None) -> None:
        """Type ``keys``; then wait for ``marker``, or until the app is quiet."""
        if self.screen.app_cursor:
            # curses asks for application cursor keys: ESC O A, not ESC [ A.
            for normal, application in (("\x1b[A", "\x1bOA"), ("\x1b[B", "\x1bOB"),
                                        ("\x1b[C", "\x1bOC"), ("\x1b[D", "\x1bOD")):
                keys = keys.replace(normal, application)
        os.write(self.fd, keys.encode())
        if marker:
            self.wait(marker)
        else:
            self.pump()

    def snap(self):
        if "Traceback" in self.text():
            raise Failed("the app wrote a traceback:\n" + self.text())
        return render.cells(self.screen)

    def close(self) -> None:
        try:
            os.kill(self.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        os.waitpid(self.pid, 0)
        os.close(self.fd)


# -- the pictures ----------------------------------------------------------

#: name: (caption, what the screen must show)
PICTURES = {
    "panes": "Two panes: a project on the local disk, and the web root on web01 over SFTP, "
             "with two files tagged in yellow",
    "menu": "The menu bar open on Command, each entry with its red accelerator and its key",
    "copy": "F5 with two files tagged: the copy dialog, with its shadow, sending them to "
            "web01 over SFTP",
    "sync": "F9 between the project and web01: every copy the sync would make, with its "
            "direction and reason, before anything is written",
    "viewer": "F3 on a Python file: the viewer colours it by its syntax",
    "shell": "t: a shell inside the pane, in the pane's directory",
    "find": "f: every file under the project whose name holds \"tide\"",
    "markdown": "F3 on NOTES.md: Markdown rendered with real terminal attributes, "
                "its table aligned",
    "image": "F3 on a PNG: the picture drawn in half-blocks, two pixels to a cell",
    "floorplan": "F3 on a .dc layout: the floor plan, drawn rack by rack",
}


def take(server: Server, scheme: str, out: str) -> list[dict]:
    """Every picture in ``scheme``, into ``out``; returns the sequence."""
    os.makedirs(out, exist_ok=True)

    def save(name: str, rows, title: str) -> None:
        with open(os.path.join(out, name + ".svg"), "w") as handle:
            handle.write(render.svg(rows, title))
        with open(os.path.join(out, name + ".txt"), "w") as handle:
            handle.write(render.text(rows) + "\n")

    # The recorded run: tag two files and copy them to web01.
    s = Session(server, scheme)
    frames: list[dict] = []

    def frame(ms: int, caption: str) -> None:
        name = f"seq-{len(frames):02d}"
        save(name, s.snap(), caption)
        frames.append({"src": name + ".svg", "ms": ms, "caption": caption})

    frame(1600, "Two panes: a project on this machine, and the web root on web01 over SFTP.")
    for _ in range(8):              # past the six folders to index.html
        s.send(DOWN)
        frame(150, "Down the listing.")
    s.send(" ")
    frame(650, "Space tags index.html.")
    s.send(" ")
    frame(900, "Space again tags NOTES.md. The footer adds up what is tagged.")
    save("panes", s.snap(), PICTURES["panes"])
    s.send("5", "Copy")
    frame(2400, "5 (or F5): copy the two tagged files to web01.")
    save("copy", s.snap(), PICTURES["copy"])
    # web01 already has an index.html, an older one: nothing is replaced
    # without asking.
    s.send(ENTER, "already there")
    frame(3000, "web01 already has an index.html, an older one. Nothing is replaced "
                "without asking: o overwrites it.")
    s.send("o")
    s.pump(limit=6, quiet=0.8)
    # The server stamps the copies with the real time, which the app's pinned
    # clock cannot reach: give them the pictures' "now", and reload the panes.
    for name in ("index.html", "NOTES.md"):
        os.utime(f"{WWW}/{name}", (STAMP, STAMP))
    s.send("\x12")                  # Ctrl-R
    s.send(TAB, "5 items")          # web01: assets, src and three files
    frame(2600, "Done. Tab to web01: NOTES.md is new there, and index.html is the "
                "newer copy.")
    s.close()

    s = Session(server, scheme)
    s.send(ESC)
    s.send(RIGHT * 2)
    s.send(DOWN * 2, "Presets")
    save("menu", s.snap(), PICTURES["menu"])
    s.close()

    s = Session(server, scheme)
    s.send("9", "Sync")
    s.pump(limit=6, quiet=1.0)
    save("sync", s.snap(), PICTURES["sync"])
    s.close()

    s = Session(server, scheme, f"{PROJECT}/src")
    s.send(DOWN * 2)
    s.send("3", "HIGH_WATER")
    save("viewer", s.snap(), PICTURES["viewer"])
    s.close()

    s = Session(server, scheme)
    s.send("t", "demo@harbour")
    s.send("cat deploy/nginx.conf\r", "root /srv/www")
    s.send("wc -l src/*.py NOTES.md\r", "total")
    save("shell", s.snap(), PICTURES["shell"])
    s.close()

    s = Session(server, scheme)
    s.send("f")
    s.send("tide\r", "test_tides.py")
    save("find", s.snap(), PICTURES["find"])
    s.close()

    s = Session(server, scheme)
    s.send(DOWN * 9)
    s.send("3", "Release notes")
    save("markdown", s.snap(), PICTURES["markdown"])
    s.close()

    s = Session(server, scheme, f"{PROJECT}/assets")
    s.send(DOWN)
    s.send("3")
    s.pump(limit=5, quiet=1.0)
    save("image", s.snap(), PICTURES["image"])
    s.close()

    s = Session(server, scheme, f"{PROJECT}/layout")
    s.send(DOWN)
    s.send("3")
    s.pump(limit=5, quiet=1.0)
    save("floorplan", s.snap(), PICTURES["floorplan"])
    s.close()

    with open(os.path.join(out, "sequence.json"), "w") as handle:
        json.dump(frames, handle, indent=1)
        handle.write("\n")
    return frames


def main(argv: list[str]) -> int:
    if len(argv) < 2 or not set(argv[2:]) <= set(SCHEMES):
        print("usage: python site/shots.py OUT [SCHEME ...]", file=sys.stderr)
        return 2
    out, schemes = argv[1], argv[2:] or SCHEMES
    server = Server()
    try:
        for scheme in schemes:
            started = time.time()
            take(server, scheme, os.path.join(out, scheme))
            print(f"{scheme}: {len(PICTURES)} pictures and the sequence "
                  f"in {time.time() - started:.0f}s", flush=True)
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
