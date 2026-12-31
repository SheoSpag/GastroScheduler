// The sheet for the kitchen wall: one landscape A4, readable in black and white. It leaves out hours,
// wages and the reason why somebody is away.
import { DAYS, dayNumber, monthShort, numericDate, weekLabelLong } from "../dates.js";
import { h, replace } from "../dom.js";
import { list, sentence } from "../format.js";
import { t } from "../i18n.js";
import { currentBranch, store } from "../store.js";
import { areaMark } from "../ui.js";
import { dateOf, timeRange } from "./week-parts.js";

export function buildPrintSheet(model) {
  const week = [0, 1, 2, 3, 4, 5, 6];
  const people = model.people.filter((person) => !person.gone || model.byCell.size > 0);
  const area = model.areaId && model.styleOf(model.areaId).area;
  // Millimetres left for each person on the page; beyond that the table flows onto a second sheet.
  const row = Math.max(5.6, Math.min(13, 158 / Math.max(people.length, 1)));
  replace(document.getElementById("print"),
    h("header", { class: "print-head" },
      h("h1", null, t("Semana del {week_label_long}", { week_label_long: weekLabelLong(model.monday) })),
      h("p", null, `${store.me.company.name}, ${currentBranch()?.address ?? ""}`, area && h("strong", null, ` ${t("Solo {name}", { name: area.name })}`))),
    h("table", { class: ["print-table", row < 8.5 && "is-dense"], vars: { row: `${row}mm` } },
      h("thead", null, h("tr", null, h("th", null, t("Persona")), week.map((day) => h("th", null, `${sentence(DAYS[day])} ${dayNumber(dateOf(model, day))}`, h("span", null, ` ${monthShort(dateOf(model, day))}`), model.isClosed(day) && h("em", null, ` ${t("Cerrado")}`))))),
      h("tbody", null, people.map((person) => h("tr", null, h("th", null, person.name), week.map((day) => {
        const all = model.byCell.get(`${person.id}/${day}`) ?? [];
        const items = all.filter((item) => !model.areaId || item.areaId === model.areaId);
        const elsewhere = [...new Set(all.filter((item) => !items.includes(item)).map((item) => model.styleOf(item.areaId).area?.name ?? t("otra área")))];
        return h("td", { class: model.isClosed(day) && all.length === 0 ? "print-closed" : "" }, items.length > 0
          ? items.map((item) => h("div", { class: ["print-shift", model.styleOf(item.areaId).tone] }, h("strong", null, timeRange(item)), h("span", null, areaMark(model.styleOf(item.areaId)), " ", model.roleName(item.shift.role_id))))
          : elsewhere.length > 0 ? h("span", { class: "print-off" }, t("En {elsewhere}", { elsewhere: list(elsewhere) }))
          : !model.isClosed(day) && h("span", { class: "print-off" }, t("Franco")));
      }))))),
    h("footer", { class: "print-foot" },
      h("p", null, model.areas.map((item) => h("span", { class: "print-key" }, areaMark(model.styleOf(item.id)), ` ${item.name}`))),
      h("p", null, t("Los horarios que pasan la medianoche terminan al día siguiente. Impreso el {numeric_date}.", { numeric_date: numericDate(model.today) }))));
}
