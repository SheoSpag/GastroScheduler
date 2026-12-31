// What the company says to the team, and what has changed for this person. Opening it marks everything as read.
import { get } from "../api.js";
import { addDays, momentParts } from "../dates.js";
import { h, replace } from "../dom.js";
import { day, t } from "../i18n.js";
import { icon } from "../icons.js";
import { link } from "../router.js";
import { createLoader, emptyState, pageHead } from "../ui.js";
import { markRead, news } from "./portal.js";

const short = (iso) => day(iso, { day: "numeric", month: "short" });
const when = (utc) => day(momentParts(utc).date, { day: "numeric", month: "long" });

/** kind -> [text, address, icon] */
function describe({ kind, data }) {
  if (data.week_start) {
    const values = { first: short(data.week_start), last: short(addDays(data.week_start, 6)) };
    return [kind === "schedule_changed" ? t("Cambiaron tus turnos del {first} al {last}", values) : t("Se publicaron tus turnos del {first} al {last}", values), link("/mis-turnos", { semana: data.week_start }), "week"];
  }
  if (kind.startsWith("cover_")) {
    const values = { day: short(data.start.slice(0, 10)), from: data.start.slice(11, 16), to: data.end.slice(11, 16), area: data.area };
    return [kind === "cover_asked" ? t("Preguntan si podés cubrir {area} el {day} de {from} a {to}", values) : kind === "cover_confirmed" ? t("Cubrís {area} el {day} de {from} a {to}", values) : t("Ya no hace falta cubrir {area} el {day} de {from} a {to}", values), kind === "cover_closed" ? null : "#/mis-turnos", "team"];
  }
  if (kind === "time_changed") return [t("Tu encargado cambió tus horas del {day}", { day: short(data.date) }), link("/mis-horas", { mes: data.date.slice(0, 7) }), "clock"];
  if (kind === "announcement") return [t("Aviso nuevo: {title}", data), null, "bell"];
  const values = { first: short(data.first), last: short(data.last) };
  return [kind === "request_approved" ? t("Aprobaron tu pedido del {first} al {last}", values) : t("No aprobaron tu pedido del {first} al {last}", values), "#/mis-pedidos", "calendar"];
}

export function mount(main, { signal }) {
  const body = h("div", { class: "stack-l" });
  const load = createLoader(body, { signal, rows: 5 });
  replace(main, pageHead(t("Avisos")), body);
  load(async (abort) => Promise.all([get("/me/announcements", { signal: abort }), news.load(abort)]), ([announcements, items]) => {
    replace(body,
      h("section", { class: "stack" }, h("h2", null, t("Avisos del equipo")), announcements.length === 0 ? emptyState({ title: t("No hay avisos por ahora"), level: "p" })
        : h("ul", { class: "my-cards" }, announcements.map((item) => h("li", { class: "card" }, h("div", { class: "card-head" }, h("h3", null, item.title), h("span", { class: "muted small" }, when(item.created_at))), h("p", { class: "my-text" }, item.body))))),
      h("section", { class: "stack" }, h("h2", null, t("Novedades")), items.length === 0 ? h("p", { class: "muted" }, t("Todavía no hay novedades."))
        : h("ul", { class: "plain-list card" }, items.map((item) => {
          const [text, href, name] = describe(item);
          return h("li", { class: "line" }, icon(name, 18), h("div", { class: "grow" }, href ? h("a", { href }, text) : text, h("span", { class: "cell-sub" }, when(item.created_at))), !item.read_at && h("span", { class: "status status-info" }, t("Nuevo")));
        }))));
    // Only what was on screen: if it fails, it is still new the next time.
    markRead().catch((error) => { if (error.name !== "ApiError") throw error; });
  });
  return null;
}
