// Small shared pieces: buttons, tags, notices and the loading / empty / error / forbidden states.
import { h, replace } from "./dom.js";
import { icon } from "./icons.js";

export function button(label, { kind = "plain", iconName, onClick, type = "button", ...props } = {}) {
  return h("button", { type, ...props, class: ["btn", `btn-${kind}`, props.class], on: onClick ? { click: onClick } : undefined }, iconName && icon(iconName, 18), h("span", { class: "btn-label" }, label));
}

export function iconButton(label, iconName, onClick, props = {}) {
  return h("button", { type: "button", "aria-label": label, title: label, ...props, class: ["icon-btn", props.class], on: { click: onClick } }, icon(iconName));
}

export const linkButton = (label, href, kind = "plain") => h("a", { class: `btn btn-${kind}`, href }, h("span", { class: "btn-label" }, label));

export const areaCode = (style) => h("span", { class: ["area-code", style.tone], "aria-hidden": "true" }, style.code);

/** kind: info | good | warn | bad */
export function notice(kind, content, { title, role } = {}) {
  const name = { info: "info", good: "check", warn: "alert", bad: "alert" }[kind];
  return h("div", { class: `notice notice-${kind}`, role }, icon(name), h("div", { class: "notice-body" }, title && h("p", { class: "notice-title" }, title), typeof content === "string" ? h("p", null, content) : content));
}

export function emptyState({ title, text, actions = [], level = "h2" }) {
  return h("div", { class: "state" }, h(level, { class: "state-title" }, title), text && h("p", { class: "state-text" }, text), actions.length > 0 && h("div", { class: "actions" }, actions));
}

export function errorState(error, retry) {
  if (error.status === 403) return emptyState({ title: "No tenés permiso para ver esto", text: error.message });
  return h("div", { class: "state", role: "alert" },
    h("h2", { class: "state-title" }, error.status === 0 ? "Sin conexión" : "No pudimos cargar esta pantalla"),
    h("p", { class: "state-text" }, error.message ?? "Ocurrió un problema inesperado."),
    retry && h("div", { class: "actions" }, button("Reintentar", { kind: "primary", onClick: retry })));
}

export function skeleton(rows = 6, label = "Cargando…") {
  return h("div", { class: "skeleton", role: "status" }, h("span", { class: "sr-only" }, label), Array.from({ length: rows }, () => h("div", { class: "skeleton-row", "aria-hidden": "true" })));
}

/** Draws again a part of the screen. If what had the focus is gone, such as a deleted row, the title gets it. */
export function redrawKeepingFocus(container, draw) {
  const inside = container.contains(document.activeElement);
  draw();
  if (inside && document.activeElement === document.body) document.querySelector("main h1")?.focus({ preventScroll: true });
}

/**
 * Loads data into `container`, showing the skeleton, the error with retry, or the content.
 * Only the latest call paints: answers that arrive after another load started are dropped.
 */
export function createLoader(container, { signal, rows }) {
  let turn = 0;
  let controller = null;
  signal.addEventListener("abort", () => controller?.abort());

  return async function load(fetcher, render, { quiet = false } = {}) {
    const mine = ++turn;
    controller?.abort();
    controller = new AbortController();
    if (!quiet) replace(container, skeleton(rows));
    container.setAttribute("aria-busy", "true");
    try {
      const data = await fetcher(controller.signal);
      if (mine !== turn || signal.aborted) return;
      redrawKeepingFocus(container, () => render(data));
    } catch (error) {
      if (mine !== turn || signal.aborted || error.name === "AbortError" || error.status === 401) return;
      if (error.name !== "ApiError") throw error;
      replace(container, errorState(error, () => load(fetcher, render)));
    } finally {
      if (mine === turn) container.removeAttribute("aria-busy");
    }
  };
}

export function toast(message, kind = "good") {
  const region = document.getElementById("toasts");
  const close = () => item.remove();
  const item = h("div", { class: `toast toast-${kind}` }, icon(kind === "good" ? "check" : "alert"), h("p", null, message), iconButton("Cerrar aviso", "close", close));
  region.append(item);
  while (region.children.length > 3) region.firstElementChild.remove();
  if (kind === "good") {
    let timer = setTimeout(close, 6000);
    const pause = () => clearTimeout(timer);
    const resume = () => { clearTimeout(timer); timer = setTimeout(close, 3000); };
    item.addEventListener("pointerenter", pause);
    item.addEventListener("focusin", pause);
    item.addEventListener("pointerleave", resume);
    item.addEventListener("focusout", resume);
  }
}

export function pageHead(title, { lead, actions = [] } = {}) {
  return h("header", { class: "page-head" }, h("div", { class: "page-head-text" }, h("h1", { tabIndex: -1 }, title), lead && h("p", { class: "lead" }, lead)), actions.length > 0 && h("div", { class: "actions" }, actions));
}
