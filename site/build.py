# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""Assemble the site from its sources and the pictures shots.py took.

Usage::

    python site/build.py SHOTS OUT

``SHOTS`` is the folder ``site/shots.py`` wrote: one folder per colour scheme,
each with every picture and the recorded run's ``sequence.json``.  ``OUT`` is
made afresh and holds the site as Pages serves it, under
``https://martingallagher-code.github.io/meridian_commander/``.

It refuses to finish, listing every problem, when:

- a feature in the README's Features list is missing from the page, or the
  page names one the README no longer has (``content.MENUS``);
- a key the page shows is not a key the app's F1 help names;
- a link, anchor or picture goes nowhere, in any scheme;
- anything would be loaded from another origin (scripts, styles, fonts,
  pictures: everything the page needs is in ``OUT``);
- a picture the page names was not taken, or the schemes' recorded runs differ.
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from typing import Dict, Iterable, List, Optional, Set, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [HERE, REPO]

import content  # noqa: E402

#: The manual, on Read the Docs.
MANUAL = "https://meridian-commander.readthedocs.io/en/latest/"
#: Where Pages serves the site: the 404 page names its files from here.
BASE = "/meridian_commander/"
#: Copied from site/ as they are, or with {{...}} filled in.
STATIC = ("site.css", "site.js")
PAGES = ("index.html", "404.html")
#: Attributes that make the browser fetch something, by tag.
LOADS = {
    "img": ("src", "srcset"), "script": ("src",), "link": ("href",),
    "source": ("src", "srcset"), "iframe": ("src",), "video": ("src", "poster"),
    "audio": ("src",), "embed": ("src",), "object": ("data",), "input": ("src",),
    "track": ("src",), "image": ("href",), "use": ("href",),
}
_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


class Failed(SystemExit):
    """The build stopped: its message lists every problem found."""


# -- what the page has to cover ------------------------------------------------


def version() -> str:
    """The app's version, as ``meridian_commander/__init__.py`` writes it."""
    with open(os.path.join(REPO, "meridian_commander", "__init__.py")) as handle:
        found = re.search(r'^__version__ = "([^"]+)"', handle.read(), re.M)
    if not found:
        raise Failed("no __version__ in meridian_commander/__init__.py")
    return found.group(1)


def commit() -> str:
    """The commit the pictures were taken at, short."""
    sha = os.environ.get("GITHUB_SHA", "")
    if not sha:
        try:
            sha = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], check=True,
                                 capture_output=True, text=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return "unknown"
    return sha[:7]


def readme_features(text: str) -> List[str]:
    """The name of every bullet in the README's Features list, in order."""
    start = text.find("\n## Features\n")
    if start < 0:
        raise Failed("README.md has no '## Features' section")
    end = text.find("\n## ", start + 1)
    body = text[start:] if end < 0 else text[start:end]
    return re.findall(r"^- \*\*(.+?)\*\*", body, re.M)


def check_features(readme: List[str],
                   menus: List[Tuple[str, List[content.Feature]]]) -> List[str]:
    """Every README feature on the page once, and nothing the README lacks."""
    problems = []
    names = [name for _, items in menus for name, _, _ in items]
    for name in readme:
        if name not in names:
            problems.append(f"the README's feature {name!r} is not on the page "
                            "(add it to MENUS in site/content.py)")
    for name in names:
        if name not in readme:
            problems.append(f"the page's feature {name!r} is not in the README's Features "
                            "list (renamed or removed there?)")
    for name in sorted({n for n in names if names.count(n) > 1}):
        problems.append(f"the feature {name!r} is on the page more than once")
    return problems


def key_tokens(keys: str) -> List[str]:
    """``"F5/5/c"`` → F5 5 c; ``"< / >"`` → < >; ``"/"`` stays a key."""
    words = keys.split()
    found = []
    for word in words:
        if word == "/" and len(words) > 1:
            continue                    # "Enter / Right": the slash separates
        if "/" in word and word != "/":
            found.extend(part for part in word.split("/") if part)
        else:
            found.append(word)
    return found


def help_keys() -> Set[str]:
    """Every key the app's F1 help names."""
    from meridian_commander import helptext
    return {token for section in helptext.SECTIONS
            for keys, _ in section.entries for token in key_tokens(keys)}


def plugin_letters() -> Dict[str, str]:
    """The letter each built-in plug-in answers to after ``p``, as the app
    gives them on a fresh install (plug-ins of your own can move them)."""
    from meridian_commander import dialogs, plugins
    saved = plugins.plugin_dirs
    plugins.plugin_dirs = lambda: [plugins.builtin_plugin_dir()]  # type: ignore
    try:
        classes, _ = plugins.discover()
    finally:
        plugins.plugin_dirs = saved  # type: ignore
    letters = dialogs.accelerators([cls.name for cls in classes], reserved="c")
    return dict(zip(letters, (cls.name for cls in classes)))


def _plugin_key(keys: str) -> Optional[str]:
    """``"p g"``, which opens a plug-in by its letter, gives ``g``."""
    words = keys.split()
    return words[1] if len(words) == 2 and words[0] == "p" else None


def check_plugins(menus: List[Tuple[str, List[content.Feature]]],
                  letters: Dict[str, str]) -> List[str]:
    """A feature that is a plug-in names the letter that opens it."""
    problems = []
    for _, items in menus:
        for name, keys, _ in items:
            letter = _plugin_key(keys)
            if letter is not None and letters.get(letter) != name:
                problems.append(f"the feature {name!r} says p then {letter}, which opens "
                                f"{letters.get(letter, 'no plug-in')!r} in the app")
    return problems


def check_keys(shown: Iterable[str], known: Set[str], letters: Dict[str, str],
               allowed: Optional[Dict[str, str]] = None) -> List[str]:
    """Each key the page shows is one the help names, a plug-in's letter after
    ``p``, or an allowed word."""
    allowed = content.NOT_HELP_KEYS if allowed is None else allowed
    problems = []
    for keys in shown:
        letter = _plugin_key(keys)
        if letter is not None:
            if letter not in letters:
                problems.append(f"the page shows {keys!r}, but no plug-in answers to "
                                f"{letter!r}")
            continue
        for token in key_tokens(keys):
            if token not in known and token not in allowed:
                problems.append(f"the page shows the key {token!r} ({keys!r}), which the "
                                "app's F1 help does not name")
    return problems


# -- the page ----------------------------------------------------------------------


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def menus_html() -> str:
    out = []
    for title, items in content.MENUS:
        rows = "".join(
            f'<div class="feat"><div class="row"><span>{_esc(name)}</span>'
            f'<span><kbd>{_esc(key)}</kbd></span></div><p>{_esc(line)}</p></div>'
            for name, key, line in items)
        out.append(f'<section class="menu" aria-label="{_esc(title)}">'
                   f'<h3>{_esc(title)}</h3>{rows}</section>')
    return "".join(out)


def tour_html() -> Tuple[str, str]:
    tabs = "".join(
        f'<button type="button" role="tab"><kbd>{_esc(key)}</kbd> {_esc(title)}</button>'
        for _, key, title, _ in content.TOUR)
    slides = "".join(
        f'<figure class="slide"><img src="shots/{content.SCHEMES[0]}/{name}.svg" '
        f'data-shot="{name}.svg" alt="{_esc(title)}: {_esc(text)}" width="864" height="540">'
        f'<figcaption><h3>{_esc(title)}</h3><p>{_esc(text)}</p>'
        f'<p>Key: <kbd>{_esc(key)}</kbd></p></figcaption></figure>'
        for name, key, title, text in content.TOUR)
    return tabs, slides


def fill(template: str, values: Dict[str, str]) -> str:
    """Put each ``{{NAME}}`` in; one that is left over is a mistake."""
    for name, value in values.items():
        template = template.replace("{{" + name + "}}", value)
    left = sorted(set(re.findall(r"\{\{(\w+)\}\}", template)))
    if left:
        raise Failed("the template has placeholders nothing fills: " + ", ".join(left))
    return template


_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
         "fourteen fifteen sixteen seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def words(number: int) -> str:
    """``54`` → ``Fifty-four``, for a count at the start of a sentence."""
    if not 0 <= number < 100:
        return str(number)
    if number < 20:
        said = _ONES[number]
    else:
        said = _TENS[number // 10 - 2] + ("-" + _ONES[number % 10] if number % 10 else "")
    return said.capitalize()


def page_values(frames: list, ver: str, sha: str) -> Dict[str, str]:
    tabs, slides = tour_html()
    return {
        "VERSION": _esc(ver), "COMMIT": _esc(sha), "MANUAL": MANUAL,
        "MENUS": menus_html(), "TABS": tabs, "SLIDES": slides,
        "SCREENS": words(len(content.TOUR)),
        "FEATURES": words(sum(len(items) for _, items in content.MENUS)),
        # Inside <script>, "</" would end it early.
        "FRAMES": json.dumps(frames, ensure_ascii=False).replace("</", "<\\/"),
    }


# -- the pictures -------------------------------------------------------------------


def load_shots(shots: str) -> Tuple[list, List[str]]:
    """The recorded run, once all the schemes agree on it, and what is wrong."""
    problems = []
    runs = {}
    for scheme in content.SCHEMES:
        folder = os.path.join(shots, scheme)
        for name in content.PICTURES:
            if not os.path.isfile(os.path.join(folder, name + ".svg")):
                problems.append(f"no {scheme}/{name}.svg: shots.py did not take it")
        try:
            with open(os.path.join(folder, "sequence.json")) as handle:
                runs[scheme] = json.load(handle)
        except (OSError, ValueError) as error:
            problems.append(f"{scheme}/sequence.json: {error}")
            continue
        for frame in runs[scheme]:
            if not os.path.isfile(os.path.join(folder, frame["src"])):
                problems.append(f"no {scheme}/{frame['src']}, a frame of the recorded run")
    first = runs.get(content.SCHEMES[0], [])
    for scheme, run in runs.items():
        if run != first:
            problems.append(f"{scheme}'s recorded run differs from "
                            f"{content.SCHEMES[0]}'s: one list of frames plays them all")
    if not first and not problems:
        problems.append("the recorded run has no frames")
    return first, problems


# -- checking what was built --------------------------------------------------------


class _Page(HTMLParser):
    """The ids, links, loads and keys of one page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: Set[str] = set()
        self.links: List[str] = []
        self.loads: List[Tuple[str, str]] = []
        self.shots: List[str] = []
        self.styles: List[str] = []
        self.kbd: List[str] = []
        self._kbd: Optional[List[str]] = None
        self._style = False

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        values = {name: value or "" for name, value in attrs}
        if "id" in values:
            self.ids.add(values["id"])
        if tag == "a" and "href" in values:
            self.links.append(values["href"])
        for name in LOADS.get(tag, ()):
            if name == "srcset" and values.get(name):
                # "a.svg 1x, b.svg 2x": a URL, then a size, then a comma.
                self.loads.extend((tag, part.split()[0])
                                  for part in values[name].split(",") if part.strip())
            elif values.get(name):
                self.loads.append((tag, values[name].strip()))
        if "data-shot" in values:
            self.shots.append(values["data-shot"])
        if "style" in values:
            self.styles.append(values["style"])
        if tag == "kbd":
            self._kbd = []
        if tag == "style":
            self._style = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "kbd" and self._kbd is not None:
            self.kbd.append("".join(self._kbd).strip())
            self._kbd = None
        if tag == "style":
            self._style = False

    def handle_data(self, data: str) -> None:
        if self._kbd is not None:
            self._kbd.append(data)
        if self._style:
            self.styles.append(data)


def _read_page(path: str) -> _Page:
    page = _Page()
    with open(path, encoding="utf-8") as handle:
        page.feed(handle.read())
    page.close()
    return page


def _foreign(url: str) -> bool:
    """A URL the browser would fetch from somewhere other than the site."""
    if url.startswith("//"):
        return True
    return bool(_SCHEME.match(url)) and not url.lower().startswith("data:")


def check_site(out: str) -> List[str]:
    """Every link, anchor and picture in ``out`` resolves, and nothing loads
    from another origin."""
    problems: List[str] = []
    pages: Dict[str, _Page] = {}
    for folder, _, files in os.walk(out):
        for name in files:
            if name.endswith(".html"):
                path = os.path.join(folder, name)
                pages[os.path.relpath(path, out)] = _read_page(path)

    def target(page: str, url: str) -> Tuple[Optional[str], str]:
        path, _, anchor = url.partition("#")
        if path.startswith("/"):
            if not path.startswith(BASE):
                return None, anchor
            rel = path[len(BASE):]
        elif path:
            rel = os.path.normpath(os.path.join(os.path.dirname(page), path))
        else:
            rel = page
        full = os.path.join(out, rel)
        if rel in ("", ".") or rel.endswith("/") or os.path.isdir(full):
            rel = os.path.join(rel, "index.html") if rel not in ("", ".") else "index.html"
        return os.path.normpath(rel), anchor

    def resolve(page: str, url: str, what: str) -> None:
        if "{{" in url:
            problems.append(f"{page}: {what} {url!r} was never filled in")
            return
        rel, anchor = target(page, url)
        if rel is None:
            problems.append(f"{page}: {what} {url!r} is outside {BASE}")
        elif not os.path.isfile(os.path.join(out, rel)):
            problems.append(f"{page}: {what} {url!r} goes nowhere")
        elif anchor and rel in pages and anchor not in pages[rel].ids:
            problems.append(f"{page}: {what} {url!r}: {rel} has no #{anchor}")

    for name, page in sorted(pages.items()):
        for url in page.links:
            if url.startswith(("https://", "mailto:")):
                continue
            if _foreign(url):
                problems.append(f"{name}: link {url!r} is not https")
                continue
            resolve(name, url, "link")
        for tag, url in page.loads:
            if _foreign(url):
                problems.append(f"{name}: <{tag}> loads {url!r} from another origin")
            elif not url.startswith("data:"):
                resolve(name, url, f"<{tag}>")
        for shot in page.shots:
            for scheme in content.SCHEMES:
                resolve(name, f"shots/{scheme}/{shot}", "picture")
        for style in page.styles:
            problems.extend(_css_loads(f"{name}: a style", style))
    for folder, _, files in os.walk(out):
        for name in files:
            if name.endswith(".css"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as handle:
                    problems.extend(_css_loads(os.path.relpath(path, out), handle.read()))
    return problems


def _css_loads(where: str, css: str) -> List[str]:
    found = re.findall(r"""url\(\s*['"]?([^'")\s]+)|@import\s+['"]([^'"]+)""", css)
    return [f"{where} loads {url!r} from another origin"
            for pair in found for url in pair if url and _foreign(url)]


# -- putting it together --------------------------------------------------------------


def build(shots: str, out: str, readme: Optional[str] = None) -> None:
    """Make ``out`` from ``shots`` and ``site/``, or raise :class:`Failed`."""
    if readme is None:
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as handle:
            readme = handle.read()
    letters = plugin_letters()
    problems = check_features(readme_features(readme), content.MENUS)
    problems += check_plugins(content.MENUS, letters)
    frames, missing = load_shots(shots)
    problems += missing
    if problems:
        raise Failed("the site was not built:\n  " + "\n  ".join(problems))
    ver = version()
    values = page_values(frames, ver, commit())
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    for name in PAGES:
        with open(os.path.join(HERE, name), encoding="utf-8") as handle:
            page = fill(handle.read(), values)
        with open(os.path.join(out, name), "w", encoding="utf-8") as handle:
            handle.write(page)
    for name in STATIC:
        shutil.copy(os.path.join(HERE, name), os.path.join(out, name))
    for scheme in content.SCHEMES:
        os.makedirs(os.path.join(out, "shots", scheme))
        for name in sorted(os.listdir(os.path.join(shots, scheme))):
            if name.endswith(".svg"):
                shutil.copy(os.path.join(shots, scheme, name),
                            os.path.join(out, "shots", scheme, name))
    # Pages would otherwise run Jekyll over the folder.
    open(os.path.join(out, ".nojekyll"), "w").close()

    index = _read_page(os.path.join(out, "index.html"))
    problems += check_keys(index.kbd, help_keys(), letters)
    problems += check_site(out)
    with open(os.path.join(out, "index.html"), encoding="utf-8") as handle:
        if f"Version {ver} " not in handle.read():
            problems.append(f"index.html does not show the version, {ver}")
    if problems:
        raise Failed("the site was built, but it is wrong:\n  " + "\n  ".join(problems))


def main(argv: List[str]) -> int:
    if len(argv) != 3:
        print(__doc__.strip().split("\n\n")[1].strip(), file=sys.stderr)
        return 2
    build(argv[1], argv[2])
    pictures = sum(len(files) for _, _, files in os.walk(os.path.join(argv[2], "shots")))
    print(f"built {argv[2]}: {pictures} pictures, version {version()}, commit {commit()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
