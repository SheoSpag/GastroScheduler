// Small shared pieces: buttons, tags, notices and the loading / empty / error / forbidden states.
import { h, replace } from "./dom.js";
import { sentence } from "./format.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { addDays, addMonths, isIsoDate, monthLabel, mondayOf, monthOf, today, weekLabel, weekLabelLong } from "./dates.js";

export function button(label, { kind = "plain", iconName, onClick, type = "button", ...props } = {}) {
  return h("button", { type, ...props, class: ["btn", `btn-${kind}`, props.class], on: onClick ? { click: onClick } : undefined }, iconName && icon(iconName, 18), h("span", { class: "btn-label" }, label));
}

export function iconButton(label, iconName, onClick, props = {}) {
  return h("button", { type: "button", "aria-label": label, title: label, ...props, class: ["icon-btn", props.class], on: { click: onClick } }, icon(iconName));
}

export const linkButton = (label, href, kind = "plain") => h("a", { class: `btn btn-${kind}`, href }, h("span", { class: "btn-label" }, label));

/** Initials on the colour of the area; decorative, because the name is always next to it. */
export function avatar(name, tone = "tone-0", size = "") {
  const words = name.trim().split(/\s+/);
  const letters = (words[0]?.[0] ?? "?") + (words.length > 1 ? words.at(-1)[0] : words[0]?.[1] ?? "");
  return h("span", { class: ["avatar", tone, size && `avatar-${size}`], "aria-hidden": "true" }, letters.toUpperCase());
}

/** kind: good | warn | bad | info | plain, or off-vacation, off-sick, off-wish. Always with its icon and its word. */
export const status = (kind, text, iconName) => h("span", { class: ["status", kind.startsWith("off-") ? kind : `status-${kind}`] }, iconName && icon(iconName, 14), text);

/** A figure with its name. `delta`: {text, good} compares it with another period; without `good` it has no colour. */
export function metric({ label, value, unit, note, delta, href, iconName }) {
  return h(href ? "a" : "div", { class: "metric", href },
    h("span", { class: "metric-label" }, label, iconName && icon(iconName, 18)),
    h("span", { class: "metric-value" }, value, unit && h("small", null, ` ${unit}`)),
    (delta || note) && h("span", { class: "metric-note" }, delta && h("span", { class: ["delta", delta.good === true && "delta-good", delta.good === false && "delta-bad"] }, delta.text), delta && note && " ", note));
}

/** Tabs that are addresses: they can be opened apart and Back returns to the previous one. */
export const tabs = (label, items, current) => h("nav", { class: "tabs", "aria-label": label }, items.map((item) => h("a", { href: item.href, "aria-current": item.id === current ? "page" : undefined, data: { focusKey: `tab-${item.id}` } }, item.label, item.count !== undefined && h("span", { class: "tab-count" }, item.count))));

export const segmented = (label, options, current, onChange) => h("div", { class: "segmented", role: "group", "aria-label": label }, options.map((option) => h("button", { type: "button", "aria-pressed": option.id === current, data: { focusKey: `seg-${option.id}` }, on: { click: () => option.id !== current && onChange(option.id) } }, option.label)));

/** Previous week, any week from a calendar, next week, and back to this one. */
export function weekPicker(monday, onChange, { withToday = true } = {}) {
  const input = h("input", { type: "date", value: monday, tabIndex: -1, "aria-hidden": "true", min: "2000-01-03", max: "2099-12-28", on: { change: () => { if (isIsoDate(input.value)) onChange(mondayOf(input.value)); } } });
  const current = mondayOf(today());
  return h("div", { class: "week-nav" },
    h("div", { class: "week-pick", role: "group", "aria-label": t("Semana") },
      iconButton(t("Semana anterior"), "left", () => onChange(addDays(monday, -7)), { "data-focus-key": "prev" }),
      h("button", { type: "button", class: "week-pick-label", "aria-label": t("Semana del {week_label_long}. Elegir otra", { week_label_long: weekLabelLong(monday) }), data: { focusKey: "pick" }, on: { click: () => { input.value = monday; try { input.showPicker(); } catch { input.focus(); } } } }, icon("calendar", 16), weekLabel(monday), input),
      iconButton(t("Semana siguiente"), "right", () => onChange(addDays(monday, 7)), { "data-focus-key": "next" })),
    withToday && button(t("Hoy"), { class: monday === current && "is-current", "data-focus-key": "today", "aria-label": t("Hoy: ir a la semana actual"), onClick: () => onChange(current) }));
}

export function monthPicker(month, onChange) {
  const current = monthOf(today());
  return h("div", { class: "week-nav" },
    h("div", { class: "week-pick", role: "group", "aria-label": t("Mes") },
      iconButton(t("Mes anterior"), "left", () => onChange(addMonths(month, -1)), { "data-focus-key": "prev" }),
      h("span", { class: "week-pick-label" }, sentence(monthLabel(month))),
      iconButton(t("Mes siguiente"), "right", () => onChange(addMonths(month, 1)), { "data-focus-key": "next" })),
    button(t("Hoy"), { class: month === current && "is-current", "data-focus-key": "today", "aria-label": t("Hoy: ir al mes actual"), onClick: () => onChange(current) }));
}

export const cardHead = (title, extra) => h("div", { class: "card-head" }, h("h2", null, title), extra);

const areaEmoji = (style) => [style.emoji, style.turn && h("span", { class: "area-turn" }, style.turn)];

/** The emoji of an area on its colour. `alone`: its name is not next to it, so the mark has to say it. */
export const areaMark = (style, { alone = false } = {}) => h("span", { class: ["area-mark", style.tone], title: style.area?.name, ...(alone && style.area ? { role: "img", "aria-label": style.area.name } : { "aria-hidden": "true" }) }, areaEmoji(style));
/** The same, large, for the head of a card or a page: the name is always next to it. */
export const areaBadge = (style) => h("span", { class: "dept-mark", "aria-hidden": "true" }, areaEmoji(style));

/** kind: info | good | warn | bad */
export function notice(kind, content, { title, role } = {}) {
  const name = { info: "info", good: "check", warn: "alert", bad: "alert" }[kind];
  return h("div", { class: `notice notice-${kind}`, role }, icon(name), h("div", { class: "notice-body" }, title && h("p", { class: "notice-title" }, title), typeof content === "string" ? h("p", null, content) : content));
}

export function emptyState({ title, text, actions = [], level = "h2" }) {
  return h("div", { class: "state" }, h(level, { class: "state-title" }, title), text && h("p", { class: "state-text" }, text), actions.length > 0 && h("div", { class: "actions" }, actions));
}

export function errorState(error, retry) {
  if (error.status === 403) return emptyState({ title: t("No tenés permiso para ver esto"), text: error.message });
  return h("div", { class: "state", role: "alert" },
    h("h2", { class: "state-title" }, error.status === 0 ? t("Sin conexión") : t("No pudimos cargar esta pantalla")),
    h("p", { class: "state-text" }, error.message ?? t("Ocurrió un problema inesperado.")),
    retry && h("div", { class: "actions" }, button(t("Reintentar"), { kind: "primary", onClick: retry })));
}

export function skeleton(rows = 6, label = t("Cargando…")) {
  return h("div", { class: "skeleton", role: "status" }, h("span", { class: "sr-only" }, label), Array.from({ length: rows }, () => h("div", { class: "skeleton-row", "aria-hidden": "true" })));
}

export const boardSkeleton = () => h("div", null, h("div", { class: "skeleton skeleton-cards", "aria-hidden": "true" }, Array.from({ length: 4 }, () => h("div", { class: "skeleton-row" }))), skeleton(7));

/** Draws again a part of the screen. What had the focus keeps it. If it is gone, such as a deleted row, the title gets it. */
export function redrawKeepingFocus(container, draw) {
  const inside = container.contains(document.activeElement);
  const key = inside && document.activeElement.dataset.focusKey;
  draw();
  if (!inside || document.activeElement !== document.body) return;
  const same = key && container.querySelector(`[data-focus-key="${CSS.escape(key)}"]`);
  (same || document.querySelector("main h1"))?.focus({ preventScroll: true });
}

/**
 * Loads data into `container`, showing the skeleton, the error with retry, or the content.
 * Only the latest call paints: answers that arrive after another load started are dropped.
 */
export function createLoader(container, { signal, rows }) {
  let turn = 0;
  let controller = null;
  signal.addEventListener("abort", () => controller?.abort());

  return async function load(fetcher, render, { quiet = false, keep = false } = {}) {
    const mine = ++turn;
    controller?.abort();
    controller = new AbortController();
    if (!quiet) replace(container, typeof rows === "number" ? skeleton(rows) : rows());
    container.setAttribute("aria-busy", "true");
    try {
      const data = await fetcher(controller.signal);
      if (mine !== turn || signal.aborted) return;
      redrawKeepingFocus(container, () => render(data));
    } catch (error) {
      if (mine !== turn || signal.aborted || error.name === "AbortError" || error.status === 401) return;
      // A fault of the app itself also has to end the wait; it goes on to the console after that.
      const known = error.name === "ApiError";
      if (known && keep && container.childElementCount > 0) return; // Refreshing in the background: what is there is better than an error.
      replace(container, errorState(known ? error : {}, () => load(fetcher, render)));
      if (!known) throw error;
    } finally {
      if (mine === turn) container.removeAttribute("aria-busy");
    }
  };
}

/** `action`: {label, run}, for example to undo. */
export function toast(message, kind = "good", action) {
  const region = document.getElementById("toasts");
  const close = () => item.remove();
  const item = h("div", { class: `toast toast-${kind}` }, icon(kind === "good" ? "check" : "alert"), h("p", null, message), action && button(action.label, { onClick: () => { close(); action.run(); } }), iconButton(t("Cerrar aviso"), "close", close));
  region.append(item);
  while (region.children.length > 3) region.firstElementChild.remove();
  if (kind === "good") {
    let timer = setTimeout(close, action ? 9000 : 6000);
    const pause = () => clearTimeout(timer);
    const resume = () => { clearTimeout(timer); timer = setTimeout(close, 3000); };
    item.addEventListener("pointerenter", pause);
    item.addEventListener("focusin", pause);
    item.addEventListener("pointerleave", resume);
    item.addEventListener("focusout", resume);
  }
  return close;
}

export function pageHead(title, { lead, actions = [], back } = {}) {
  return h("header", { class: "page-head" }, h("div", { class: "page-head-text" }, back && h("a", { class: "crumb", href: back.href }, icon("left", 16), back.label), h("h1", { tabIndex: -1 }, title), lead && h("p", { class: "lead" }, lead)), actions.length > 0 && h("div", { class: "actions" }, actions));
}
