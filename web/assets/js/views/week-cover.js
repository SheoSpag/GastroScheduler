// Turnos, cobertura: how many people there are at each moment. The week by area and, under it, one day hour by hour.
// Every column is a working day drawn to scale: what goes past midnight stays in the evening it belongs to.
import { DAY_MINUTES, DAYS_SHORT, dayNumber, fullDate } from "../dates.js";
import { h } from "../dom.js";
import { hours, sentence } from "../format.js";
import { t } from "../i18n.js";
import { areaMark } from "../ui.js";
import { staffRange } from "./area-dialogs.js";
import { openCoverageDialog, openShiftDialog } from "./shift-dialog.js";
import { bar, coverageStrip, coverageText, dateOf, dayStrip, position, spokenRange, ticks, timeRange } from "./week-parts.js";
import { enableArrows } from "./week-grid.js";

const WEEK = [0, 1, 2, 3, 4, 5, 6];
const gapText = (cell) => (cell.missing > 0 ? t("Faltan {hours}", { hours: hours(cell.missing) }) : cell.over ? t("Sobre el máximo") : cell.required === 0 ? t("Sin mínimo") : t("Cubierta"));

/** `wide`: there is room for the whole week. */
export function renderCoverage(context, { wide }) {
  const { model } = context;
  const midnight = { midnight: `${position(model.axis, DAY_MINUTES)}%` };
  return h("div", { class: "cover-view" }, wide ? weekTable(context, midnight) : dayStrip(context), dayCard(context, midnight),
    h("p", { class: "cover-key" }, h("span", null, h("i", { class: "key-staff" }), t("Gente que hay")), h("span", null, h("i", { class: "key-missing" }), t("Gente que falta para el mínimo")), h("span", null, t("La altura es la cantidad de personas"))));
}

function weekTable(context, midnight) {
  const { model, day: chosen } = context;
  const laneClass = (day) => ["lane", dateOf(model, day) === model.today && "is-today", model.isClosed(day) && "is-closed", day === chosen && "is-chosen"];
  const table = h("table", { class: "week-grid cover-grid", role: "grid", "aria-label": t("Cobertura de la semana"), vars: midnight },
    h("thead", null, h("tr", null, h("th", { scope: "col", class: "corner" }, t("Área")), WEEK.map((day) => h("th", { scope: "col", class: laneClass(day) },
      h("button", { type: "button", class: "day-open", "aria-pressed": day === chosen, "aria-label": t("Ver {full_date} hora por hora", { full_date: fullDate(dateOf(model, day)) }), data: { focusKey: `day-${day}` }, on: { click: () => context.selectDay(day) } }, h("span", { class: "day-name" }, DAYS_SHORT[day], " ", h("strong", null, dayNumber(dateOf(model, day)))), model.isClosed(day) ? h("span", { class: "closed-tag" }, t("Cerrado")) : ticks(model.axis)))))),
    h("tbody", { class: ["cover", model.isEmpty && "is-blank"] }, model.areas.map((area) => {
      const style = model.styleOf(area.id);
      return h("tr", { class: style.tone }, h("th", { scope: "row" }, h("span", { class: "row-name" }, areaMark(style), h("span", { class: "clip" }, area.name)), h("span", { class: "row-sub" }, staffRange(area))), WEEK.map((day) => {
        const cell = model.coverage.get(area.id)[day];
        if (!cell.open) return h("td", { class: laneClass(day) }, h("span", { class: "sr-only" }, t("No abre")));
        return h("td", { class: laneClass(day) }, h("button", {
          type: "button", class: ["cover-cell", cell.missing > 0 && "is-short"], data: { focusKey: `v-${area.id}-${day}` },
          "aria-label": t("{name}, {full_date}: {coverage}. Ver detalle", { name: area.name, full_date: fullDate(dateOf(model, day)), coverage: coverageText(area, cell) }), on: { click: () => openCoverageDialog(context, area, day) },
        }, coverageStrip(model.axis, area, cell, day), cell.missing > 0 ? h("span", { class: "short-tag" }, gapText(cell)) : cell.over && h("span", { class: "over-tag" }, gapText(cell))));
      }));
    })));
  enableArrows(table);
  return h("div", { class: "grid-box" }, table);
}

/** Each area with its people as bars over the same hours. */
function dayCard(context, midnight) {
  const { model, day } = context;
  const title = h("h2", { class: "day-title" }, sentence(fullDate(dateOf(model, day))));
  if (model.isClosed(day)) return h("section", { class: "day-lines" }, title, h("p", { class: "day-closed" }, t("La sucursal está cerrada este día.")));
  return h("section", { class: ["day-lines", model.isEmpty && "is-blank"], vars: midnight }, title,
    h("div", { class: "hour-row is-axis" }, h("span"), h("div", { class: "day-axis" }, ticks(model.axis, 2))),
    model.areas.map((area) => {
      const cell = model.coverage.get(area.id)[day];
      const style = model.styleOf(area.id);
      const own = model.placed.filter((item) => item.day === day && item.areaId === area.id).sort((a, b) => a.start - b.start || a.end - b.end);
      return h("div", { class: ["hour-area", style.tone] },
        h("button", { type: "button", class: ["hour-row", "hour-head", cell.missing > 0 && "is-short"], disabled: !cell.open, "aria-label": t("{name}: {coverage}. Ver detalle", { name: area.name, coverage: coverageText(area, cell) }), on: { click: () => openCoverageDialog(context, area, day) } },
          h("span", { class: "hour-name" }, areaMark(style), h("span", { class: "clip" }, area.name), h("span", { class: cell.missing > 0 ? "short-tag" : "cover-ok" }, cell.open ? gapText(cell) : t("No abre"))), h("span", { class: "track" }, coverageStrip(model.axis, area, cell, day))),
        own.map((item) => {
          const name = model.employees.get(item.shift.employee_id).name;
          return h("button", { type: "button", class: "hour-row", "aria-label": t("{name}: {spoken_range}, {role}. Editar", { name, spoken_range: spokenRange(item), role: model.roleName(item.shift.role_id) }), on: { click: () => openShiftDialog(context, { shift: item.shift }) } },
            h("span", { class: "hour-name" }, h("span", { class: "clip" }, name), h("span", { class: "muted nowrap" }, timeRange(item))), h("span", { class: "track" }, bar(model.axis, item).el));
        }));
    }));
}
