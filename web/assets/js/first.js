// Classic script in <head>. The server writes it, and theme.js, inside the page: this way they do not wait for any
// file (see app/web.py). While the modules arrive, it asks for what this browser is going to need: the
// screens of this kind of account, its language, and the same data that this address asked for the last time.
// Only addresses are kept, with ids and dates. Never an answer.
(function () {
  const KEY = "gs-first";
  const SCREENS = 6; // addresses whose requests are remembered
  const FRESH = 15 * 1000;
  const LISTEN = 6 * 1000;
  const mine = document.currentScript;
  const folder = mine.dataset.folder;
  const lists = { managers: mine.dataset.managers, employees: mine.dataset.employees };
  const announced = new Set();
  const asked = new Map();
  const heard = [];
  let screen = null;
  let timer = null;

  function read() {
    try { return JSON.parse(localStorage.getItem(KEY)) ?? {}; } catch { return {}; }
  }
  function write(value) {
    try { localStorage.setItem(KEY, JSON.stringify(value)); } catch { /* private mode */ }
  }
  function preload(files) {
    for (const file of files) {
      const href = folder + file;
      if (announced.has(href)) continue;
      announced.add(href);
      const link = document.createElement("link");
      link.rel = "modulepreload";
      link.href = href;
      document.head.append(link);
    }
  }
  const day = () => new Date().toDateString();

  /** What the first screen asked for is what it will ask for the next time. Data changes with the day, so its dates do too. */
  function finish() {
    clearTimeout(timer);
    if (screen === null) return;
    const saved = read();
    const own = heard.filter((path) => !path.startsWith("/auth/") && path !== "/branch/?skip=0&limit=500");
    const screens = (saved.day === day() && saved.screens) || {};
    delete screens[screen];
    const kept = Object.entries({ ...screens, [screen]: own.slice(0, 12) }).slice(-SCREENS);
    screen = null;
    write({ ...saved, day: day(), always: heard.filter((path) => !own.includes(path)), screens: Object.fromEntries(kept) });
  }

  window.gsFirst = {
    /** This browser is of somebody who plans. */
    planning: () => read().side === "managers",
    /** The screens of this kind of account, "managers" or "employees", all at once. */
    side(name) {
      if (read().side !== name) write({ side: name });
      preload((lists[name] ?? "").split(" ").filter(Boolean));
    },
    /** The answer that was asked for in advance, or null. Each one is used once. */
    take(path) {
      if (screen !== null && !heard.includes(path)) heard.push(path);
      const item = asked.get(path);
      asked.delete(path);
      return item && Date.now() - item.at < FRESH ? item.answer : null;
    },
    /** Something was written: what was read before does not count. */
    stop() { asked.clear(); finish(); },
    /** Nobody is in any more. */
    forget() {
      asked.clear();
      screen = null;
      try { localStorage.removeItem(KEY); } catch { /* private mode */ }
    },
  };

  const saved = read();
  // The link of an invitation is a key: it is not written down.
  screen = /[?&]token=/.test(location.hash) ? null : location.hash;
  timer = setTimeout(finish, LISTEN);
  // What comes after somebody touches something belongs to another screen.
  for (const name of ["pointerdown", "keydown"]) addEventListener(name, finish, { once: true, capture: true });
  // The data before the files: those are usually in this browser already.
  const paths = !saved.side ? [] : [...(saved.always ?? []), ...((saved.day === day() && saved.screens?.[screen]) || [])];
  for (const path of new Set(paths)) {
    if (!/^\/(auth|branch|me)\/[\w/?=&.:-]*$/.test(path)) continue;
    const answer = fetch(path, { headers: { Accept: "application/json" }, credentials: "same-origin", cache: "no-store", priority: "high" });
    answer.catch(() => {}); // whoever wants it asks again
    asked.set(path, { answer, at: Date.now() });
  }
  let language = null;
  try { language = localStorage.getItem("gs-lang"); } catch { /* private mode */ }
  if (/^(de|en|tr|it)$/.test(language)) preload([`lang/${language}.js`]);
  if (saved.side) window.gsFirst.side(saved.side);
})();
