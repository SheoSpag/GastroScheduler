// The same week as a list: one row per shift, to sort, read out or check against something else.
import { costOf, stageOf } from "../data.js";
import { shortDate } from "../dates.js";
import { h } from "../dom.js";
import { hours, moneyWhole, sentence } from "../format.js";
import { t, tn } from "../i18n.js";
import { dataTable } from "../table.js";
import { areaMark, avatar, iconButton, status } from "../ui.js";
import { openShiftDialog } from "./shift-dialog.js";
import { shiftMenu } from "./week-actions.js";
import { timeRange } from "./week-parts.js";

export function renderList(context, state) {
  const { model } = context;
  const shown = new Set(model.people.map((person) => person.id));
  const person = (item) => model.employees.get(item.shift.employee_id);
  const length = (item) => (item.end - item.start) / 60;
  const cost = (item) => costOf(model, item);
  const columns = [
    { key: "who", label: t("Persona"), header: true, sort: (item) => person(item).name, cell: (item) => h("span", { class: "person" }, avatar(person(item).name, model.toneOf(person(item)), "s"), h("button", { type: "button", class: "row-link", data: { focusKey: `c-${person(item).id}-${item.day}` }, "aria-label": t("Editar el turno de {name}, {short_date}", { name: person(item).name, short_date: shortDate(item.shift.date) }), on: { click: () => openShiftDialog(context, { shift: item.shift }) } }, person(item).name)) },
    { key: "when", label: t("Día"), sort: (item) => item.start, cell: (item) => h("span", { class: "nowrap" }, sentence(shortDate(item.shift.date))) },
    { key: "time", label: t("Horario"), sort: (item) => item.start - item.day * 1440, cell: (item) => h("strong", { class: "nowrap" }, timeRange(item)) },
    { key: "role", label: t("Puesto"), sort: (item) => model.roleName(item.shift.role_id), cell: (item) => h("span", { class: "tag" }, areaMark(model.styleOf(item.areaId)), model.roleName(item.shift.role_id)) },
    { key: "area", label: t("Área"), extra: true, sort: (item) => model.styleOf(item.areaId).area?.name ?? "", cell: (item) => model.styleOf(item.areaId).area?.name ?? "" },
    { key: "hours", label: t("Horas"), num: true, sort: length, cell: (item) => hours(length(item)) },
    { key: "cost", label: t("Costo"), num: true, wide: true, sort: cost, cell: (item) => (cost(item) === null ? h("span", { class: "muted" }, person(item).gone ? t("Sin dato") : t("Sin cargar")) : moneyWhole(cost(item))) },
    { key: "stage", label: t("Estado"), sort: (item) => stageOf(model, item).text, cell: (item) => { const stage = stageOf(model, item); return h("span", { title: model.problems.get(item.shift.id)?.join("; ") }, status(stage.kind, stage.text, stage.icon)); } },
    { key: "more", label: t("Acciones"), hidden: true, className: "row-actions", cell: (item) => { const more = iconButton(t("Acciones del turno de {name}, {short_date}", { name: person(item).name, short_date: shortDate(item.shift.date) }), "more", () => shiftMenu(context, item, more), { "aria-haspopup": "menu", "aria-expanded": "false" }); return more; } },
  ];
  return dataTable({ caption: t("Turnos de la semana"), columns, rows: model.placed.filter((item) => model.matches(item) && shown.has(item.shift.employee_id)), state, count: (n) => tn(n, "{n} turno", "{n} turnos") });
}
