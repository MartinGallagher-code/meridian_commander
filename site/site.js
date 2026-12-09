// The site's one script: the clock, the colour schemes, the recorded run, the
// tour and the copy buttons.  The page reads fine without it: the first
// picture, every tour screen and every link are in the HTML.
{
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const root = document.documentElement;
  const SCHEMES = ["turbo", "midnight", "mono"];
  // Every one of the owner's sites shares the github.io origin, so the key
  // carries this project's name.
  const KEY = "meridian_commander.scheme";

  // -- the clock in the menu bar ----------------------------------------------
  const clock = $("#clock");
  const tick = () => {
    const d = new Date();
    clock.textContent = String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
    clock.dateTime = clock.textContent;
  };
  tick();
  setInterval(tick, 15000);

  // -- the recorded run ---------------------------------------------------------
  const frames = JSON.parse($("#frames").textContent);
  const glass = $("#glass"), still = $("#still"), out = $("#caption"), count = $("#count"), play = $("#play");
  const imgs = frames.map((f, i) => {
    const img = new Image(864, 540);
    img.dataset.shot = f.src;
    img.alt = f.caption;
    img.hidden = i !== 0;
    glass.appendChild(img);
    return img;
  });
  still.remove();
  let at = 0, timer = 0, playing = false;
  const show = i => {
    imgs[at].hidden = true;
    at = i;
    imgs[at].hidden = false;
    out.textContent = frames[at].caption;
    count.textContent = (at + 1) + "/" + frames.length;
  };
  const stop = () => {
    clearTimeout(timer);
    playing = false;
    play.textContent = at + 1 >= frames.length ? "Replay" : "Play";
    root.dataset.played = at + 1 >= frames.length ? "yes" : "no";
  };
  const step = () => {
    if (at + 1 >= frames.length) { stop(); return; }
    show(at + 1);
    timer = setTimeout(step, frames[at].ms);
  };
  const start = () => {
    if (at + 1 >= frames.length) show(0);
    playing = true;
    play.textContent = "Pause";
    timer = setTimeout(step, frames[at].ms);
  };
  play.addEventListener("click", () => (playing ? stop() : start()));
  $("#back").addEventListener("click", () => { stop(); show(Math.max(0, at - 1)); });
  $("#fwd").addEventListener("click", () => { stop(); show(Math.min(frames.length - 1, at + 1)); });

  // -- colour schemes, as Options > Colours does in the app ------------------
  const schemeButtons = $$("[data-set-scheme]");
  const setScheme = (name, remember) => {
    root.dataset.scheme = name;
    for (const b of schemeButtons) {
      const on = b.dataset.setScheme === name;
      if (b.hasAttribute("aria-checked")) b.setAttribute("aria-checked", on);
      if (b.hasAttribute("aria-pressed")) b.setAttribute("aria-pressed", on);
    }
    // The run and the tour are pictures of the app in the scheme chosen.
    for (const img of $$("img[data-shot]")) img.src = "shots/" + name + "/" + img.dataset.shot;
    if (remember) { try { localStorage.setItem(KEY, name); } catch (e) { /* storage refused */ } }
  };
  const opt = $("#options"), drop = $("#colours");
  const closeMenu = () => { drop.hidden = true; opt.setAttribute("aria-expanded", "false"); };
  for (const b of schemeButtons) b.addEventListener("click", () => { setScheme(b.dataset.setScheme, true); closeMenu(); });
  opt.addEventListener("click", () => {
    const open = drop.hidden;
    drop.hidden = !open;
    opt.setAttribute("aria-expanded", String(open));
    if (open) drop.querySelector("button").focus();
  });
  document.addEventListener("click", e => { if (!e.target.closest("#colours, #options")) closeMenu(); });

  let saved = "turbo";
  try { saved = localStorage.getItem(KEY) || "turbo"; } catch (e) { /* storage refused */ }
  setScheme(SCHEMES.includes(saved) ? saved : "turbo", false);
  show(0);
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) stop();
  else start();

  // -- the tour -----------------------------------------------------------------
  const slides = $("#slides"), tabs = $$("#tabs button");
  const go = i => {
    i = (i + tabs.length) % tabs.length;
    const motion = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
    slides.children[i].scrollIntoView({ behavior: motion, block: "nearest", inline: "start" });
  };
  tabs.forEach((t, i) => t.addEventListener("click", () => go(i)));
  const current = () => Math.round(slides.scrollLeft / slides.clientWidth);
  $("#prev").addEventListener("click", () => go(current() - 1));
  $("#next").addEventListener("click", () => go(current() + 1));
  slides.addEventListener("keydown", e => {
    if (e.key === "ArrowLeft") { e.preventDefault(); go(current() - 1); }
    if (e.key === "ArrowRight") { e.preventDefault(); go(current() + 1); }
  });
  const mark = () => tabs.forEach((t, i) => t.setAttribute("aria-selected", String(i === current())));
  slides.addEventListener("scroll", () => requestAnimationFrame(mark), { passive: true });
  mark();

  // -- copy buttons -------------------------------------------------------------
  for (const b of $$("[data-copy]")) {
    b.addEventListener("click", () => {
      const text = $(b.dataset.copy).textContent;
      navigator.clipboard.writeText(text).then(
        () => { b.textContent = "Copied"; setTimeout(() => (b.textContent = "Copy"), 1500); },
        () => { b.textContent = "Select it"; });
    });
  }

  // -- the key bar answers to the digits, as the app's does ------------------
  document.addEventListener("keydown", e => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.target.closest("input, textarea")) return;
    if (e.key === "Escape") { closeMenu(); return; }
    const link = $('.keybar a[data-key="' + (e.key === "0" ? "10" : e.key) + '"]');
    if (link) { e.preventDefault(); link.click(); }
  });
}
