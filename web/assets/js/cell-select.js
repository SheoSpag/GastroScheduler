// A table of days that is walked with the arrows and in which a rectangle of cells can be chosen: dragging with the
// mouse, holding and dragging with a finger, or with Shift and the arrows. Esc leaves everything as it was.
import { h } from "./dom.js";
import { t } from "./i18n.js";
import { closeMenu } from "./menu.js";

const HOLD_MS = 400; // with a finger, less than this is scrolling
const STILL = 10; // pixels that a finger may move while it holds
const EDGE = 48;
const STEP = 10;

/**
 * `rows`: the buttons of the body, in rows. `start`: the one that the Tab key reaches first. `scroller`: what moves
 * sideways. `tell(area)`: the text next to the pointer. `choose(area, {anchor, at, done})`: what to do with them;
 * it calls `done()` when it ends, and until then they stay marked. An area is {rows: [first, last], columns: [first, last]}.
 */
export function selectable(grid, { rows, start, scroller, tell, choose }) {
  const place = new Map(rows.flatMap((row, r) => row.map((item, c) => [item, { r, c }])));
  let stop = start;
  let from = null; // where the rectangle starts, and where it is now
  let to = null;
  let marked = [];
  let choosing = false;
  let drag = null;
  const bubble = h("div", { class: "drag-hint pick-count", role: "status", hidden: true });
  stop.tabIndex = 0;

  const area = () => ({ rows: [Math.min(from.r, to.r), Math.max(from.r, to.r)], columns: [Math.min(from.c, to.c), Math.max(from.c, to.c)] });
  function mark() {
    for (const cell of marked) { cell.classList.remove("is-picked"); cell.removeAttribute("aria-selected"); }
    marked = [];
    if (!from) return;
    const { rows: [top, bottom], columns: [left, right] } = area();
    for (let r = top; r <= bottom; r++) for (let c = left; c <= right; c++) marked.push(rows[r][c].parentElement);
    for (const cell of marked) { cell.classList.add("is-picked"); cell.setAttribute("aria-selected", "true"); }
  }
  /** `x`, `y`: next to what. Never out of the window, where nobody would read it. */
  function say(x, y, more = "") {
    if (!bubble.isConnected) document.body.append(bubble);
    bubble.hidden = false;
    const text = tell(area()) + more;
    if (bubble.textContent !== text) bubble.textContent = text;
    const box = bubble.getBoundingClientRect();
    bubble.style.transform = `translate(${Math.max(8, Math.min(x, innerWidth - box.width - 8))}px, ${y - box.height < 64 ? y + 40 : y - box.height}px)`;
  }
  function clear() {
    from = to = null;
    choosing = false;
    mark();
    bubble.remove();
  }
  function ask(at) {
    choosing = true;
    bubble.remove();
    choose(area(), { anchor: rows[to.r][to.c], at, done: clear });
  }

  // With the mouse or a finger
  const under = (x, y) => {
    const view = scroller.getBoundingClientRect();
    const body = grid.tBodies[0].getBoundingClientRect();
    const names = grid.tBodies[0].rows[0].cells[0].getBoundingClientRect().right;
    const inside = document.elementFromPoint(Math.max(names + 2, Math.min(x, view.right - 2)), Math.max(body.top + 2, Math.min(y, body.bottom - 2)));
    return place.get(inside?.closest("button"));
  };
  function follow() {
    const { x, y } = drag.last;
    const next = under(x, y);
    if (next && (next.r !== to.r || next.c !== to.c)) { to = next; mark(); }
    say(x + 14, y - (drag.touch ? 36 : 8));
  }
  function scroll() {
    const { x, y } = drag.last;
    const view = scroller.getBoundingClientRect();
    const names = grid.tBodies[0].rows[0].cells[0].getBoundingClientRect().right;
    const sideways = x > Math.min(view.right, innerWidth) - EDGE ? STEP : x < names + EDGE / 2 ? -STEP : 0;
    const down = y > innerHeight - EDGE - (drag.touch ? 40 : 0) ? STEP : y < 56 + EDGE ? -STEP : 0;
    const before = [scroller.scrollLeft, window.scrollY];
    if (sideways) scroller.scrollLeft += sideways;
    if (down) window.scrollBy(0, down);
    if (before[0] !== scroller.scrollLeft || before[1] !== window.scrollY) follow();
    drag.frame = requestAnimationFrame(scroll);
  }
  function begin() {
    drag.active = true;
    from = to = drag.first;
    document.documentElement.classList.add("is-picking");
    mark();
    follow();
    drag.frame = requestAnimationFrame(scroll);
  }
  function end() {
    clearTimeout(drag.timer);
    cancelAnimationFrame(drag.frame);
    for (const [type, handler] of handlers) window.removeEventListener(type, handler, true);
    document.documentElement.classList.remove("is-picking");
    drag = null;
  }
  const cancel = () => { end(); clear(); };
  const handlers = [
    ["pointermove", (event) => {
      if (event.pointerId !== drag.id) return;
      drag.last = { x: event.clientX, y: event.clientY };
      if (drag.active) return follow();
      if (drag.touch) { if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) > STILL) cancel(); return; }
      const now = under(event.clientX, event.clientY);
      if (now && now !== drag.first) begin();
    }],
    ["pointerup", (event) => {
      if (event.pointerId !== drag.id) return;
      const { active, last } = drag;
      end();
      if (!active) return;
      // The click that follows would open the day.
      const swallow = (click) => { click.preventDefault(); click.stopPropagation(); };
      window.addEventListener("click", swallow, { capture: true, once: true });
      setTimeout(() => window.removeEventListener("click", swallow, true), 50);
      if (grid.isConnected) ask(last); else clear();
    }],
    ["pointercancel", (event) => { if (event.pointerId === drag.id) cancel(); }],
    ["blur", (event) => { if (event.target === window) cancel(); }],
    ["keydown", (event) => { if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); cancel(); } }],
  ];
  grid.addEventListener("pointerdown", (event) => {
    const first = place.get(event.target.closest("button"));
    if (drag) return void cancel(); // a second finger
    closeMenu();
    clear();
    if (!first || event.button !== 0) return;
    drag = { id: event.pointerId, first, x: event.clientX, y: event.clientY, last: { x: event.clientX, y: event.clientY }, touch: event.pointerType === "touch", active: false, frame: 0 };
    if (drag.touch) drag.timer = setTimeout(() => { begin(); navigator.vibrate?.(15); }, HOLD_MS);
    for (const [type, handler] of handlers) window.addEventListener(type, handler, true);
  });
  // Once it is choosing, the finger does not move the screen; and holding does not open the menu of the browser.
  grid.addEventListener("touchmove", (event) => { if (drag?.active && event.cancelable) event.preventDefault(); }, { passive: false });
  grid.addEventListener("contextmenu", (event) => { if (drag?.touch) event.preventDefault(); });

  // With the keyboard: one tab stop for the whole table
  grid.addEventListener("focusin", (event) => { if (place.has(event.target)) { stop.tabIndex = -1; stop = event.target; stop.tabIndex = 0; } });
  grid.addEventListener("focusout", (event) => { if (from && !choosing && !drag && !grid.contains(event.relatedTarget)) clear(); });
  grid.addEventListener("keydown", (event) => {
    const here = place.get(event.target);
    if (!here || drag || event.altKey || event.ctrlKey || event.metaKey) return;
    if (from && !choosing) {
      if (event.key === "Escape") { event.preventDefault(); return clear(); }
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); return ask(); }
    }
    const { r, c } = here;
    const next = { ArrowRight: [r, c + 1], ArrowLeft: [r, c - 1], ArrowDown: [r + 1, c], ArrowUp: [r - 1, c], Home: [r, 0], End: [r, rows[r].length - 1] }[event.key];
    if (!next) return;
    event.preventDefault();
    const target = rows[next[0]]?.[next[1]];
    if (!event.shiftKey) clear();
    if (!target) return;
    if (event.shiftKey) { from ??= here; to = place.get(target); mark(); }
    target.focus();
    if (event.shiftKey) { const box = target.getBoundingClientRect(); say(box.left, box.top - 6, t(". Enter para elegir qué cargar, Escape para cancelar")); }
  });
}
