# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""Open the built site in a browser, as Pages serves it, and check it.

Usage::

    python site/check_page.py OUT [SCREENS]

``OUT`` is what ``site/build.py`` made.  It is served from 127.0.0.1 under
``/meridian_commander/``, the folder Pages puts it in, with ``404.html`` for
anything missing, and opened in Chromium through Playwright at 1440 and 390
pixels wide in each colour scheme.  Any of these fails the check:

- an error in the console, an uncaught exception, or a request that fails;
- a request to anywhere but the local server: the page loads nothing from
  another origin;
- a picture that does not load, or one from another scheme's folder;
- the page scrolling sideways;
- the recorded run not playing to its last frame, or playing when the reader
  asked for reduced motion;
- Options ▸ Colours not changing the scheme, the pictures and the stored
  choice;
- the 404 page not answering 404 with its styles.

With ``SCREENS``, a screenshot of each page and width is written there.
"""

from __future__ import annotations

import functools
import http.server
import os
import sys
import threading
from typing import List, Tuple
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from content import SCHEMES  # noqa: E402

BASE = "/meridian_commander/"
WIDTHS = ((1440, 900), (390, 844))
KEY = "meridian_commander.scheme"


class Failed(SystemExit):
    """The check found problems: its message lists them."""


class _Pages(http.server.SimpleHTTPRequestHandler):
    """A folder served under BASE, with 404.html for anything missing."""

    def translate_path(self, path: str) -> str:
        path = urlsplit(path).path
        if path.startswith(BASE):
            return super().translate_path("/" + path[len(BASE):])
        # Under a file, so it cannot exist, and open() says so with an
        # OSError, which becomes the 404 page.
        return os.path.join(self.directory, "404.html", "missing")

    def send_error(self, code: int, message=None, explain=None) -> None:
        page = os.path.join(self.directory, "404.html")
        if code != 404 or not os.path.isfile(page):
            super().send_error(code, message, explain)
            return
        with open(page, "rb") as handle:
            body = handle.read()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


def serve(out: str) -> Tuple[http.server.ThreadingHTTPServer, str]:
    handler = functools.partial(_Pages, directory=out)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}{BASE}"


def watch(page, origin: str, problems: List[str], where: str,
          missing: str = "") -> None:
    """Record every console error, exception, failed or foreign request.

    ``missing`` is an address expected to answer 404, which Chromium logs.
    """
    def console(m) -> None:
        if m.type != "error" or (missing and m.location.get("url") == missing):
            return
        problems.append(f"{where}: console error: {m.text}")
    page.on("console", console)
    page.on("pageerror", lambda e: problems.append(f"{where}: exception: {e}"))
    page.on("requestfailed", lambda r: problems.append(
        f"{where}: request failed: {r.url} ({r.failure})"))

    def route(r) -> None:
        if r.request.url.startswith(origin) or r.request.url.startswith("data:"):
            r.continue_()
        else:
            problems.append(f"{where}: tried to load {r.request.url} from another origin")
            r.abort()
    page.route("**/*", route)


SIDEWAYS = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
BROKEN = """() => [...document.images].filter(i => !i.complete || !i.naturalWidth)
                                  .map(i => i.getAttribute('src'))"""
SHOT_SRCS = "() => [...document.querySelectorAll('img[data-shot]')].map(i => i.src)"


def check_index(browser, url: str, origin: str, scheme: str, size: Tuple[int, int],
                screens: str, problems: List[str]) -> None:
    where = f"index.html, {scheme}, {size[0]}px"
    context = browser.new_context(viewport={"width": size[0], "height": size[1]})
    context.add_init_script(f"localStorage.setItem({KEY!r}, {scheme!r})")
    page = context.new_page()
    watch(page, origin, problems, where)
    page.goto(url, wait_until="load")
    if page.evaluate("document.documentElement.dataset.scheme") != scheme:
        problems.append(f"{where}: the stored scheme was not applied")
    srcs = page.evaluate(SHOT_SRCS)
    stray = [s for s in srcs if f"/shots/{scheme}/" not in s]
    if stray or not srcs:
        problems.append(f"{where}: pictures not from shots/{scheme}/: {stray or 'none'}")
    # The run plays to its end on its own: about ten seconds of frames.
    try:
        page.wait_for_selector("html[data-played=yes]", state="attached", timeout=30000)
    except Exception:
        problems.append(f"{where}: the recorded run did not play to its last frame")
    page.wait_for_load_state("networkidle")
    broken = page.evaluate(BROKEN)
    if broken:
        problems.append(f"{where}: pictures that did not load: {broken}")
    wide = page.evaluate(SIDEWAYS)
    if wide > 0:
        problems.append(f"{where}: the page scrolls sideways by {wide}px")
    if screens:
        page.screenshot(path=os.path.join(screens, f"index-{scheme}-{size[0]}.png"),
                        full_page=True)
    context.close()


def check_colours(browser, url: str, origin: str, problems: List[str]) -> None:
    """Options ▸ Colours ▸ Mono, from turbo, at desktop width."""
    where = "index.html, Options > Colours"
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    watch(page, origin, problems, where)
    page.goto(url, wait_until="load")
    page.click("#options")
    page.click("#colours [data-set-scheme=mono]")
    if page.evaluate("document.documentElement.dataset.scheme") != "mono":
        problems.append(f"{where}: choosing Mono did not change the scheme")
    if any("/shots/mono/" not in s for s in page.evaluate(SHOT_SRCS)):
        problems.append(f"{where}: the pictures did not change to mono")
    if page.evaluate(f"localStorage.getItem({KEY!r})") != "mono":
        problems.append(f"{where}: the choice was not remembered")
    if page.is_visible("#colours"):
        problems.append(f"{where}: the menu stayed open")
    # The tour moves on with Next.
    page.click("#next")
    page.wait_for_timeout(800)
    if page.get_attribute("#tabs button:nth-child(2)", "aria-selected") != "true":
        problems.append("index.html: Next did not move the tour to its second screen")
    context.close()


def check_still(browser, url: str, origin: str, problems: List[str]) -> None:
    """With reduced motion asked for, the run waits for Play."""
    where = "index.html, reduced motion"
    context = browser.new_context(viewport={"width": 1440, "height": 900},
                                  reduced_motion="reduce")
    page = context.new_page()
    watch(page, origin, problems, where)
    page.goto(url, wait_until="load")
    page.wait_for_timeout(2500)
    if page.text_content("#count") != "1/" + str(page.evaluate(
            "JSON.parse(document.getElementById('frames').textContent).length")):
        problems.append(f"{where}: the run moved on its own")
    if page.text_content("#play") != "Play":
        problems.append(f"{where}: the run is not waiting for Play")
    context.close()


def check_missing(browser, url: str, origin: str, screens: str,
                  problems: List[str]) -> None:
    for width, height in WIDTHS:
        where = f"404.html, {width}px"
        context = browser.new_context(viewport={"width": width, "height": height})
        page = context.new_page()
        watch(page, origin, problems, where, missing=url + "no/such/page")
        response = page.goto(url + "no/such/page", wait_until="networkidle")
        if response is None or response.status != 404:
            problems.append(f"{where}: a missing page answered "
                            f"{response.status if response else 'nothing'}, not 404")
        if not page.is_visible("text=File not found"):
            problems.append(f"{where}: the 404 page does not say File not found")
        if page.evaluate("getComputedStyle(document.body).fontFamily").find("monospace") < 0:
            problems.append(f"{where}: the 404 page has no styles")
        wide = page.evaluate(SIDEWAYS)
        if wide > 0:
            problems.append(f"{where}: the page scrolls sideways by {wide}px")
        if screens:
            page.screenshot(path=os.path.join(screens, f"404-{width}.png"))
        context.close()


def check(out: str, screens: str = "") -> None:
    from playwright.sync_api import sync_playwright
    if not os.path.isfile(os.path.join(out, "index.html")):
        raise Failed(f"{out} has no index.html: run site/build.py first")
    if screens:
        os.makedirs(screens, exist_ok=True)
    problems: List[str] = []
    server, url = serve(out)
    origin = url[:-len(BASE)]
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            for scheme in SCHEMES:
                for size in WIDTHS:
                    check_index(browser, url, origin, scheme, size, screens, problems)
            check_colours(browser, url, origin, problems)
            check_still(browser, url, origin, problems)
            check_missing(browser, url, origin, screens, problems)
            browser.close()
    finally:
        server.shutdown()
    if problems:
        raise Failed("the page check failed:\n  " + "\n  ".join(problems))


def main(argv: List[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__.strip().split("\n\n")[1].strip(), file=sys.stderr)
        return 2
    check(argv[1], argv[2] if len(argv) == 3 else "")
    print(f"{argv[1]}: the page and the 404 page are clean in "
          f"{len(SCHEMES)} schemes at {' and '.join(str(w) for w, _ in WIDTHS)}px")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
