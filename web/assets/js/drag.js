// Moving things with the pointer: a copy follows it and the places under it say whether they take it.
import { h } from "./dom.js";

const START = 6; // pixels before a click becomes a drag
const EDGE = 60;

/**
 * `source` and `target` are selectors inside `root`. `check(from, to, copy)` returns {ok, text} for the place
 * under the pointer; `drop(from, to, copy)` does it. Mouse and pen only: with a finger, dragging is scrolling.
 */
export function draggable(root, { source, target, check, drop }) {
  root.addEventListener("pointerdown", (down) => {
    const from = down.target.closest(source);
    if (!from || down.button !== 0 || down.pointerType === "touch") return;
    let ghost = null;
    let hint = null;
    let over = null;
    let last = down;
    let scroller = 0;

    const mark = (cell, copy) => {
      over?.classList.remove("is-target", "is-refused");
      over = cell;
      if (!cell) { hint.hidden = true; return; }
      const answer = check(from, cell, copy);
      cell.classList.add(answer.ok ? "is-target" : "is-refused");
      hint.hidden = !answer.text;
      hint.textContent = answer.text ?? "";
    };
    const follow = (event) => {
      const box = ghost.getBoundingClientRect();
      ghost.style.transform = `translate(${event.clientX - box.width / 2}px, ${event.clientY - 14}px)`;
      hint.style.transform = `translate(${Math.min(event.clientX + 14, innerWidth - 300)}px, ${event.clientY + box.height - 4}px)`;
      const cell = document.elementFromPoint(event.clientX, event.clientY)?.closest(target);
      mark(cell && root.contains(cell) ? cell : null, event.ctrlKey || event.metaKey);
    };
    const scroll = () => {
      const by = last.clientY < EDGE + 56 ? -12 : last.clientY > innerHeight - EDGE ? 12 : 0;
      if (by) { window.scrollBy(0, by); follow(last); }
      scroller = requestAnimationFrame(scroll);
    };
    const start = () => {
      const { width, height } = from.getBoundingClientRect();
      ghost = from.cloneNode(true);
      ghost.removeAttribute("aria-label");
      ghost.setAttribute("aria-hidden", "true");
      ghost.classList.add("drag-ghost");
      ghost.style.width = `${width}px`;
      ghost.style.height = `${height}px`;
      hint = h("div", { class: "drag-hint", hidden: true, "aria-hidden": "true" });
      document.body.append(ghost, hint);
      from.classList.add("is-source");
      document.documentElement.classList.add("is-dragging");
      scroller = requestAnimationFrame(scroll);
    };
    const move = (event) => {
      last = event;
      if (!ghost && Math.hypot(event.clientX - down.clientX, event.clientY - down.clientY) < START) return;
      if (!ghost) start();
      event.preventDefault();
      follow(event);
    };
    const end = () => {
      cancelAnimationFrame(scroller);
      for (const [type, handler] of handlers) window.removeEventListener(type, handler, true);
      over?.classList.remove("is-target", "is-refused");
      from.classList.remove("is-source");
      document.documentElement.classList.remove("is-dragging");
      ghost?.remove();
      hint?.remove();
    };
    const up = (event) => {
      const to = over;
      const dragged = Boolean(ghost);
      end();
      if (!dragged) return;
      // The click that follows would open the editor.
      const swallow = (click) => { click.preventDefault(); click.stopPropagation(); };
      window.addEventListener("click", swallow, { capture: true, once: true });
      setTimeout(() => window.removeEventListener("click", swallow, true), 0);
      if (to) drop(from, to, event.ctrlKey || event.metaKey);
    };
    const key = (event) => {
      if (event.key === "Escape") { event.preventDefault(); end(); }
      else if (ghost && (event.key === "Control" || event.key === "Meta")) mark(over, event.type === "keydown");
    };
    const handlers = [["pointermove", move], ["pointerup", up], ["pointercancel", end], ["blur", (event) => event.target === window && end()], ["keydown", key], ["keyup", key]];
    for (const [type, handler] of handlers) window.addEventListener(type, handler, true);
  });
}
