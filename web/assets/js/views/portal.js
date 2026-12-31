// The frame of what an employee sees. It is made for a phone: one column, and the sections at the thumb.
import { get, post } from "../api.js";
import { h, replace } from "../dom.js";
import { t } from "../i18n.js";
import { icon } from "../icons.js";
import { brandMark } from "../shell.js";
import { store } from "../store.js";

/** The hours only where people mark them. */
const sections = () => [["/mis-turnos", t("Turnos"), "week"], ...(store.me.clock_enabled ? [["/mis-horas", t("Horas"), "clock"]] : []), ["/mis-pedidos", t("Pedidos"), "calendar"], ["/mis-avisos", t("Avisos"), "bell"], ["/mi-cuenta", t("Cuenta"), "user"]];

/** What is new for this person: the last notifications, shared by the screens and the count of the menu. */
export const news = { items: [], load: async (signal) => { news.items = await get("/me/notifications", { signal }); drawCount(); return news.items; } };
export const unread = () => news.items.filter((item) => !item.read_at);
export async function markRead() {
  if (unread().length === 0) return;
  await post("/me/notifications/read");
  news.items = news.items.map((item) => ({ ...item, read_at: item.read_at ?? new Date().toISOString() }));
  drawCount();
}

let count = null;
function drawCount() {
  if (!count) return;
  const total = unread().length;
  replace(count, total > 0 && [h("span", { class: "sr-only" }, `${t("Nuevo")}: `), total > 9 ? "9+" : total]);
  count.hidden = total === 0;
}

/** Same shape as `buildShell`. */
export function buildPortal() {
  const main = h("main", { id: "main", tabIndex: -1 });
  count = h("span", { class: "badge-count", hidden: true });
  const root = h("div", { class: "portal" },
    h("header", { class: "portal-top" }, h("a", { class: "portal-brand", href: "#/mis-turnos" }, brandMark(), h("span", { class: "clip" }, store.me.company.name)), h("span", { class: "portal-who clip" }, store.me.employee_name)),
    h("nav", { class: "portal-nav", "aria-label": t("Secciones") }, h("ul", null, sections().map(([path, text, name]) => h("li", null, h("a", { href: `#${path}`, data: { path } }, h("span", { class: "portal-icon" }, icon(name, 22), path === "/mis-avisos" && count), h("span", null, text)))))),
    main);
  drawCount();
  return {
    root, main,
    mark(path) {
      for (const a of root.querySelectorAll("a[data-path]")) if (a.dataset.path === path) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    },
  };
}
