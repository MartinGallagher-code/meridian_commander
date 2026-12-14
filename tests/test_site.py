# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Martin J. Gallagher
"""The website's renderer and the checks its build makes (``site/``).

``site/render.py`` turns the cells of a ``vt.Screen`` into an SVG picture:
these feed it known bytes and look at what it drew.  ``site/build.py``
refuses to build a page that has fallen behind the app: these show each of
its refusals happening, against the real README and help, and against a
small site made here.  Taking the pictures (an sshd and a pty) and the
browser check (Playwright) run in the pages workflow, not here.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

import pytest

from meridian_commander import __version__, vt

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(REPO, "site")


def _load(name: str):
    """A module of site/, by its path, leaving sys.path and sys.modules as
    they were (its ``build`` would otherwise shadow pypa's)."""
    saved_path, saved_modules = list(sys.path), set(sys.modules)
    try:
        spec = importlib.util.spec_from_file_location(f"_site_{name}",
                                                      os.path.join(SITE, name + ".py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = saved_path
        for added in set(sys.modules) - saved_modules:
            if added in ("content", "render"):
                del sys.modules[added]
    return module


render = _load("render")
build = _load("build")
content = build.content
check_page = _load("check_page")


def screen_of(data: bytes, rows: int = 2, cols: int = 12):
    screen = vt.Screen(rows, cols)
    screen.feed(data)
    return render.cells(screen)


def picture(data: bytes, rows: int = 2, cols: int = 12, title: str = "t") -> str:
    out = render.svg(screen_of(data, rows, cols), title)
    ET.fromstring(out)              # well-formed, whatever went in
    return out


def texts(svg: str):
    """(x, fill, text, the rest of its attributes) of every <text>."""
    return [(int(x), fill, body, rest) for x, fill, rest, body in re.findall(
        r'<text x="(\d+)" y="\d+" fill="([^"]+)"([^>]*)>([^<]*)</text>', svg)]


# -- the renderer -----------------------------------------------------------------


def test_colours_are_the_ega_palette():
    out = picture(b"\x1b[34;47mAB")
    assert '<rect x="0" y="0" width="18" height="18" fill="#aaaaaa"/>' in out
    assert texts(out)[0][:3] == (0, "#0000aa", "AB")


def test_the_terminals_own_background_is_not_drawn_twice():
    out = picture(b"plain")
    assert out.count("<rect") == 1          # the canvas, and nothing else
    assert texts(out)[0][:3] == (0, render.DEFAULT_FG, "plain")


@pytest.mark.parametrize("number, expected", [
    (vt.DEFAULT, "#123456"), (0, "#000000"), (12, "#5555ff"), (15, "#ffffff"),
    (16, "#000000"), (196, "#ff0000"), (231, "#ffffff"), (232, "#080808"),
    (255, "#eeeeee"), (vt.RGB | 0xC0FFEE, "#c0ffee"),
])
def test_colour_numbers(number, expected):
    assert render.colour(number, "#123456") == expected


def test_bold_italic_underline_strike_and_dim():
    out = picture(b"\x1b[1mB\x1b[0;3mI\x1b[0;4mU\x1b[0;9mS\x1b[0;2mD")
    found = {body: rest for _, _, body, rest in texts(out)}
    assert 'font-weight="bold"' in found["B"]
    assert 'font-style="italic"' in found["I"]
    assert 'text-decoration="underline"' in found["U"]
    assert 'text-decoration="line-through"' in found["S"]
    assert 'opacity="0.6"' in found["D"]


def test_reverse_video_with_default_colours_is_black_on_grey():
    # Mono's menu and key bars: without this they drew black on black.
    out = picture(b"\x1b[7mMENU")
    assert f'width="36" height="18" fill="{render.DEFAULT_FG}"' in out
    assert texts(out)[0][1] == render.DEFAULT_BG


def test_reverse_video_swaps_named_colours():
    out = picture(b"\x1b[7;31;44mX")
    assert 'fill="#aa0000"/>' in out                 # the red, behind
    assert texts(out)[0][1] == "#0000aa"             # the blue, in front


def test_invisible_text_is_not_drawn():
    assert texts(picture(b"\x1b[8msecret")) == []


def test_wide_characters_take_two_cells():
    out = picture("漢字ab".encode())
    assert texts(out) == [(0, render.DEFAULT_FG, "漢字ab",
                           ' textLength="54" lengthAdjust="spacingAndGlyphs"')]
    assert render.text(screen_of("漢字ab".encode())).splitlines()[0] == "漢字ab"


def test_a_double_space_splits_the_text_by_column():
    # A viewer collapsing the spaces cannot shift what follows them.
    out = picture(b"ab  cd e")
    assert [(x, body) for x, _, body, _ in texts(out)] == [(0, "ab"), (36, "cd e")]


def test_box_drawing_is_strokes_not_text():
    out = picture("┌─╥═╗".encode())
    assert texts(out) == []
    paths = re.findall(r'<path d="([^"]+)" stroke="#aaaaaa"', out)
    assert len(paths) == 1                           # one path per colour
    # ┌ two, ─ one, ╥ two down and one across, ═ two, ╗ two and two.
    assert paths[0].count("M") == 2 + 1 + 3 + 2 + 4


def test_a_straight_line_has_nothing_across_it():
    # A stroke across every ═ and ║ drew the frames as ladders.
    assert "V" not in render._box(0, 0, render.BOX["═"])
    assert "H" not in render._box(0, 0, render.BOX["║"])
    assert render._box(0, 0, render.BOX["─"]) == "M0.0 9.0H9.0"


def test_a_stem_stops_at_the_near_line_of_a_double():
    # ╤ starts below both lines of the double; ╢ ends at the left one.
    assert render._box(0, 0, render.BOX["╤"]).startswith("M4.5 10.6V18.0")
    assert render._box(0, 0, render.BOX["╢"]).endswith("M0.0 9.0H2.9")


def test_shades_blocks_and_shapes():
    out = picture("░█▀▲".encode())
    assert '<pattern id="p0"' in out and 'fill="url(#p0)"' in out
    assert '<rect x="9" y="0" width="9" height="18" fill="#aaaaaa"/>' in out
    assert '<rect x="18" y="0" width="9" height="9" fill="#aaaaaa"/>' in out
    assert '<path d="M28.0 12.0L31.5 5.5L35.0 12.0Z"' in out   # ▲ in the 4th cell
    assert texts(out) == []


def test_markup_is_escaped():
    out = picture(b'<a&"b">', title='a "quoted" <title>')
    assert "&lt;a&amp;\"b\"&gt;" in out
    assert 'aria-label="a &quot;quoted&quot; &lt;title&gt;"' in out


def test_the_same_cells_give_the_same_bytes():
    data = "\x1b[44;33m╔═╡ x ╞═╗\x1b[0m░▒▓ 漢".encode()
    assert picture(data) == picture(data)


def test_the_picture_is_the_screens_size():
    out = picture(b"", rows=30, cols=96)
    assert 'viewBox="0 0 864 540" width="864" height="540"' in out


# -- what the page has to cover -----------------------------------------------------


def readme() -> str:
    with open(os.path.join(REPO, "README.md"), encoding="utf-8") as handle:
        return handle.read()


def test_every_readme_feature_is_on_the_page():
    features = build.readme_features(readme())
    assert len(features) >= 53
    assert build.check_features(features, content.MENUS) == []


def test_a_feature_added_to_the_readme_alone_is_refused():
    text = readme().replace("\n## Features\n\n", "\n## Features\n\n- **Teleport** — it moves.\n", 1)
    problems = build.check_features(build.readme_features(text), content.MENUS)
    assert problems == ["the README's feature 'Teleport' is not on the page "
                        "(add it to MENUS in site/content.py)"]


def test_a_feature_the_readme_dropped_is_refused():
    features = [name for name in build.readme_features(readme()) if name != "Presets"]
    problems = build.check_features(features, content.MENUS)
    assert len(problems) == 1 and "'Presets' is not in the README" in problems[0]


def test_a_feature_twice_is_refused():
    menus = content.MENUS + [("Again", [content.MENUS[0][1][0]])]
    problems = build.check_features(build.readme_features(readme()), menus)
    assert problems == ["the feature 'Turbo Vision looks' is on the page more than once"]


def test_no_features_section_is_refused():
    with pytest.raises(build.Failed, match="no '## Features'"):
        build.readme_features("# Nothing here\n")


@pytest.mark.parametrize("keys, tokens", [
    ("F5/5/c", ["F5", "5", "c"]), ("< / >", ["<", ">"]), ("/", ["/"]),
    ("Enter / Right", ["Enter", "Right"]), ("Space + *", ["Space", "+", "*"]),
    ("Up/Down j/k", ["Up", "Down", "j", "k"]), ("Ctrl-U", ["Ctrl-U"]),
])
def test_key_tokens(keys, tokens):
    assert build.key_tokens(keys) == tokens


def test_every_key_on_the_page_is_in_the_help():
    shown = [key for _, items in content.MENUS for _, key, _ in items]
    shown += [key for _, key, _, _ in content.TOUR]
    assert build.check_keys(shown, build.help_keys(), build.plugin_letters()) == []


def test_a_key_the_help_does_not_name_is_refused():
    problems = build.check_keys(["Ctrl-Z"], build.help_keys(), build.plugin_letters())
    assert problems == ["the page shows the key 'Ctrl-Z' ('Ctrl-Z'), which the app's F1 "
                        "help does not name"]


def test_plug_in_letters_are_the_apps():
    letters = build.plugin_letters()
    assert letters["p"] == "Processes" and letters["n"] == "Containers"
    assert build.check_plugins(content.MENUS, letters) == []
    wrong = [("Remote", [("Containers", "p p", "line")])]
    assert build.check_plugins(wrong, letters) == [
        "the feature 'Containers' says p then p, which opens 'Processes' in the app"]
    assert build.check_keys(["p ?"], set(), letters) == [
        "the page shows 'p ?', but no plug-in answers to '?'"]


def test_every_tour_picture_is_one_shots_takes():
    shots = _load("shots")
    assert set(content.PICTURES) <= set(shots.PICTURES)
    assert shots.SCHEMES == content.SCHEMES


@pytest.mark.parametrize("number, said", [
    (0, "Zero"), (9, "Nine"), (19, "Nineteen"), (20, "Twenty"), (54, "Fifty-four"),
    (99, "Ninety-nine"), (100, "100"),
])
def test_counts_are_spelled_out(number, said):
    assert build.words(number) == said


def test_the_version_is_the_apps():
    assert build.version() == __version__


# -- a build, from pictures made here ----------------------------------------------


@pytest.fixture
def shots(tmp_path):
    """What shots.py would leave: every picture in every scheme, and the run."""
    frames = [{"src": f"seq-{i:02d}.svg", "ms": 100, "caption": f"frame {i}"}
              for i in range(3)]
    for scheme in content.SCHEMES:
        folder = tmp_path / "shots" / scheme
        folder.mkdir(parents=True)
        for name in content.PICTURES + [f["src"][:-4] for f in frames]:
            (folder / f"{name}.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 18"/>')
            (folder / f"{name}.txt").write_text("text")
        (folder / "sequence.json").write_text(json.dumps(frames))
    return tmp_path / "shots"


def test_a_build(shots, tmp_path):
    out = tmp_path / "out"
    build.build(str(shots), str(out))
    page = (out / "index.html").read_text()
    assert f"Version {__version__} " in page and "{{" not in page
    assert "Fifty-three things" in page and f"{build.words(len(content.TOUR))} screens" in page
    assert json.loads(re.search(r'id="frames">(.*?)</script>', page).group(1))[0]["src"] \
        == "seq-00.svg"
    assert "{{" not in (out / "404.html").read_text()
    assert (out / ".nojekyll").exists()
    assert sorted(os.listdir(out / "shots")) == sorted(content.SCHEMES)
    # Pictures, not the text dumps beside them.
    assert not list((out / "shots").glob("*/*.txt"))
    assert build.check_site(str(out)) == []


def test_a_missing_picture_is_refused(shots, tmp_path):
    (shots / "mono" / "floorplan.svg").unlink()
    with pytest.raises(build.Failed, match="no mono/floorplan.svg"):
        build.build(str(shots), str(tmp_path / "out"))


def test_a_missing_frame_is_refused(shots, tmp_path):
    (shots / "midnight" / "seq-01.svg").unlink()
    with pytest.raises(build.Failed, match="no midnight/seq-01.svg, a frame"):
        build.build(str(shots), str(tmp_path / "out"))


def test_runs_that_differ_between_schemes_are_refused(shots, tmp_path):
    (shots / "mono" / "sequence.json").write_text(
        json.dumps([{"src": "seq-00.svg", "ms": 1, "caption": "other"}]))
    with pytest.raises(build.Failed, match="mono's recorded run differs"):
        build.build(str(shots), str(tmp_path / "out"))


def test_a_readme_feature_missing_from_the_page_stops_the_build(shots, tmp_path):
    text = readme().replace("\n## Features\n\n", "\n## Features\n\n- **Teleport** — it moves.\n", 1)
    with pytest.raises(build.Failed, match="'Teleport' is not on the page"):
        build.build(str(shots), str(tmp_path / "out"), readme=text)
    assert not (tmp_path / "out").exists()


def test_a_placeholder_nothing_fills_is_refused():
    with pytest.raises(build.Failed, match="placeholders nothing fills: NOPE"):
        build.fill("{{A}} {{NOPE}}", {"A": "a"})


# -- the link and origin check -------------------------------------------------------


def site_of(tmp_path, index: str, css: str = "") -> str:
    out = tmp_path / "site"
    (out / "shots" / "turbo").mkdir(parents=True)
    (out / "index.html").write_text(index)
    (out / "site.css").write_text(css)
    (out / "here.html").write_text('<p id="there">x</p>')
    return str(out)


@pytest.mark.parametrize("html, problem", [
    ('<a href="gone.html">x</a>', "link 'gone.html' goes nowhere"),
    ('<a href="#nowhere">x</a>', "link '#nowhere': index.html has no #nowhere"),
    ('<a href="here.html#elsewhere">x</a>', "here.html has no #elsewhere"),
    ('<a href="http://example.com/">x</a>', "link 'http://example.com/' is not https"),
    ('<a href="/other/">x</a>', "link '/other/' is outside /meridian_commander/"),
    ('<a href="{{MANUAL}}x">x</a>', "was never filled in"),
    ('<img src="https://example.com/a.png">', "<img> loads 'https://example.com/a.png' from"),
    ('<script src="//cdn.example.com/x.js"></script>', "loads '//cdn.example.com/x.js'"),
    ('<link rel="stylesheet" href="https://fonts.example.com/f.css">', "another origin"),
    ('<img srcset="a.svg 1x, https://e.com/b.svg 2x">', "loads 'https://e.com/b.svg'"),
    ('<img src="missing.svg">', "<img> 'missing.svg' goes nowhere"),
    ('<img data-shot="nope.svg" src="x">', "picture 'shots/turbo/nope.svg' goes nowhere"),
    ('<p style="background: url(https://e.com/p.png)">x</p>', "a style loads"),
])
def test_the_site_check_finds(tmp_path, html, problem):
    problems = build.check_site(site_of(tmp_path, f'<p id="top">{html}</p>'))
    assert any(problem in p for p in problems), problems


def test_the_site_check_passes_what_is_allowed(tmp_path):
    out = site_of(tmp_path, '<p id="top"><a href="#top">a</a><a href="here.html#there">b</a>'
                            '<a href="/meridian_commander/#top">c</a>'
                            '<a href="https://example.com/">d</a><a href="mailto:a@b.c">e</a>'
                            '<link rel="icon" href="data:image/svg+xml,%3Csvg x=\'1\'%3E">'
                            '<link rel="stylesheet" href="site.css"></p>',
                  css="a { background: url(data:image/png;base64,AA==) }")
    assert build.check_site(out) == []


def test_a_stylesheet_that_loads_from_elsewhere_is_refused(tmp_path):
    out = site_of(tmp_path, "<p>x</p>", css='@import "https://fonts.example.com/x.css";')
    assert build.check_site(out) == [
        "site.css loads 'https://fonts.example.com/x.css' from another origin"]


# -- the page check's server ---------------------------------------------------------


def test_the_check_serves_the_site_as_pages_does(tmp_path):
    out = tmp_path / "site"
    out.mkdir()
    (out / "index.html").write_text("home")
    (out / "404.html").write_text("lost")
    server, url = check_page.serve(str(out))
    try:
        assert url.endswith("/meridian_commander/")
        with urllib.request.urlopen(url) as answer:
            assert answer.read() == b"home"
        for missing in (url + "no/such/page", url.replace("/meridian_commander/", "/x")):
            with pytest.raises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(missing)
            assert caught.value.code == 404 and caught.value.read() == b"lost"
    finally:
        server.shutdown()
        server.server_close()
