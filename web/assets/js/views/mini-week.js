// The week in small, only to read: one line per person with the hours. The panel and the planner use it.
import { DAYS_SHORT, clock, dayNumber } from "../dates.js";
import { h } from "../dom.js";
import { hours } from "../format.js";
import { t } from "../i18n.js";
import { icon } from "../icons.js";
import { areaMark } from "../ui.js";
import { coverageText, dateOf, lockText, timeRange } from "./week-parts.js";

export function miniWeek(model, { limit = Infinity } = {}) {
  const today = (day) => dateOf(model, day) === model.today && "is-today";
  return h("table", { class: "mini-week" }, h("caption", { class: "sr-only" }, t("Turnos de la semana")),
    h("thead", null, h("tr", null, h("th", { scope: "col" }, h("span", { class: "sr-only" }, t("Persona"))), DAYS_SHORT.map((name, day) => h("th", { scope: "col", class: today(day) }, `${name} `, h("strong", null, dayNumber(dateOf(model, day))))))),
    h("tbody", null,
      !model.isEmpty && h("tr", { class: "is-cover" }, h("th", { scope: "row" }, t("Cobertura")), DAYS_SHORT.map((_, day) => coverCell(model, day))),
      model.people.slice(0, limit).map((person) => h("tr", null, h("th", { scope: "row", class: "clip", title: person.name }, person.name), DAYS_SHORT.map((_, day) => personCell(model, person, day))))));
}

function coverCell(model, day) {
  if (model.isClosed(day)) return h("td", null, h("span", { class: "muted" }, t("Cerrado")));
  const short = model.areas.filter((area) => model.coverage.get(area.id)[day].missing > 0);
  if (short.length === 0) return h("td", null, h("span", { class: "text-good" }, icon("check", 16), h("span", { class: "sr-only" }, t("Cubierta"))));
  const missing = short.reduce((sum, area) => sum + model.coverage.get(area.id)[day].missing, 0);
  return h("td", { title: short.map((area) => `${area.name}: ${coverageText(area, model.coverage.get(area.id)[day])}`).join("\n") }, h("span", { class: "text-bad" }, `−${hours(missing)}`, h("span", { class: "sr-only" }, ` ${t("sin cubrir")}`)));
}

function personCell(model, person, day) {
  const item = model.byCell.get(`${person.id}/${day}`)?.[0];
  if (item) return h("td", { class: ["is-shift", model.styleOf(item.areaId).tone], title: `${timeRange(item)}, ${model.roleName(item.shift.role_id)}` }, clock(item.start), h("span", { class: "to" }, `–${clock(item.end)}`));
  const lock = model.locks.get(`${person.id}/${dateOf(model, day)}`);
  if (lock) return h("td", { class: ["is-off", `off-${lock.lock_reason ?? "none"}`], title: lockText(lock.lock_reason) }, icon(lock.lock_reason ?? "lock", 14), h("span", { class: "sr-only" }, lockText(lock.lock_reason)));
  return h("td", { class: model.isClosed(day) && "is-closed" }, h("span", { class: "sr-only" }, model.isClosed(day) ? t("Cerrado") : t("Sin turno")));
}

export const areaKey = (model) => h("div", { class: "mini-key" }, model.data.areas.map((area) => h("span", null, areaMark(model.styleOf(area.id)), area.name)));
