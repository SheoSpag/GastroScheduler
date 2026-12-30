// Menus and small panels anchored to a button. Only one is open at a time.
import { h } from "./dom.js";
import { icon } from "./icons.js";

let current = null;
export const closeMenu = (focus = false) => current?.close(focus);

function place(el, anchor, at) {
  const box = at ? { left: at.x, right: at.x, top: at.y, bottom: at.y } : anchor.getBoundingClientRect();
  const { width, height } = el.getBoundingClientRect();
  const left = box.left + width > innerWidth - 8 ? box.right - width : box.left;
  const below = box.bottom + 4;
  const top = below + height > innerHeight - 8 && box.top - height - 4 > 8 ? box.top - height - 4 : below;
  el.style.left = `${Math.max(8, Math.min(left, innerWidth - width - 8))}px`;
  el.style.top = `${Math.max(8, Math.min(top, innerHeight - height - 8))}px`;
}

function open(el, anchor, at, onClose) {
  const again = current?.anchor === anchor;
  closeMenu();
  if (again && !at) return null; // the button that opened it also closes it
  const outside = (event) => { if (!el.contains(event.target) && !anchor.contains(event.target)) closeMenu(); };
  const away = () => closeMenu();
  // The last scroll event can arrive after the click that opened it: only a button that really moved leaves the menu behind.
  const start = anchor.getBoundingClientRect();
  const scrolled = (event) => {
    if (el.contains(event.target)) return;
    const now = anchor.getBoundingClientRect();
    if (Math.abs(now.top - start.top) > 4 || Math.abs(now.left - start.left) > 4) closeMenu();
  };
  const onKey = (event) => { if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); closeMenu(true); } };
  document.addEventListener("pointerdown", outside, true);
  window.addEventListener("resize", away);
  window.addEventListener("hashchange", away);
  window.addEventListener("scroll", scrolled, true);
  el.addEventListener("keydown", onKey);
  document.body.append(el);
  place(el, anchor, at);
  anchor.setAttribute("aria-expanded", "true");
  const api = {
    anchor,
    close(focus) {
      if (current !== api) return;
      current = null;
      document.removeEventListener("pointerdown", outside, true);
      window.removeEventListener("resize", away);
      window.removeEventListener("hashchange", away);
      window.removeEventListener("scroll", scrolled, true);
      anchor.setAttribute("aria-expanded", "false");
      el.remove();
      if (focus && anchor.isConnected) anchor.focus();
      onClose?.();
    },
  };
  current = api;
  return api;
}

/**
 * `items`: {label, icon, hint, href | run, checked, danger, disabled}, "-" for a line, or {note} for plain text.
 * `at`: {x, y} opens it where the pointer is, as a context menu. `onClose` runs before the action that was chosen.
 */
export function openMenu(anchor, items, { label, at, onClose } = {}) {
  const entries = [];
  const el = h("div", { class: "menu", role: "menu", "aria-label": label }, items.filter(Boolean).map((item) => {
    if (item === "-") return h("div", { class: "menu-sep", role: "separator" });
    if (item.note) return h("div", { class: item.class ?? "menu-note" }, item.note);
    const entry = h(item.href ? "a" : "button", {
      type: item.href ? undefined : "button", href: item.href, class: ["menu-item", item.danger && "is-danger"], tabIndex: -1,
      role: item.checked === undefined ? "menuitem" : "menuitemradio", "aria-checked": item.checked, "aria-disabled": item.disabled ? "true" : undefined,
      on: { click: () => {
        if (item.disabled) return;
        closeMenu(!item.href);
        item.run?.();
      } },
    }, item.icon && icon(item.icon, 18), h("span", { class: "grow" }, item.label, item.hint && h("small", null, item.hint)), item.checked && h("span", { class: "menu-check" }, icon("check", 16)));
    entries.push(entry);
    return entry;
  }));
  const menu = open(el, anchor, at, onClose);
  if (!menu) return;
  const step = (index) => entries[(index + entries.length) % entries.length]?.focus();
  el.addEventListener("keydown", (event) => {
    const index = entries.indexOf(document.activeElement);
    if (event.key === "ArrowDown") step(index + 1);
    else if (event.key === "ArrowUp") step(index - 1);
    else if (event.key === "Home") step(0);
    else if (event.key === "End") step(-1);
    else if (event.key === "Tab") return void closeMenu(true);
    else if (event.key.length === 1 && /\S/.test(event.key)) entries.find((entry, i) => i > index && entry.textContent.toLowerCase().startsWith(event.key.toLowerCase()))?.focus();
    else return;
    event.preventDefault();
  });
  (entries.find((entry) => entry.getAttribute("aria-checked") === "true") ?? entries[0])?.focus({ preventScroll: true });
}

/** A panel with its own content; leaving it with Tab closes it. */
export function openPopover(anchor, { label, content }) {
  const el = h("div", { class: "popover", role: "dialog", "aria-label": label, tabIndex: -1 }, content);
  if (!open(el, anchor)) return;
  el.addEventListener("focusout", (event) => { if (event.relatedTarget && !el.contains(event.relatedTarget)) closeMenu(); });
  el.addEventListener("click", (event) => { if (event.target.closest("a")) closeMenu(); });
  el.focus({ preventScroll: true });
}
