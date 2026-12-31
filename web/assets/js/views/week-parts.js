// Pieces shared by the grid and the day view: positions on the time axis, coverage strips and texts.
import { DAY_MINUTES, DAYS, DAYS_SHORT, addDays, clock, dayNumber, longDate } from "../dates.js";
import { h } from "../dom.js";
import { hours, plural } from "../format.js";
import { peaksOf } from "../hours.js";

export const LOCK_TEXT = { wish: "Franco pedido", vacation: "Vacaciones", sick: "Enfermedad" };
/** The API allows a block without a reason. */
export const lockText = (reason) => LOCK_TEXT[reason] ?? "Bloqueado";

/** Percentage of the axis for some minutes after midnight of that column's day. */
export function position(axis, minutes) {
  return Math.min(100, Math.max(0, ((minutes - axis.start) / (axis.end - axis.start)) * 100));
}

export function bar(axis, item) {
  const base = item.day * DAY_MINUTES;
  const start = position(axis, item.start - base);
  const end = position(axis, item.end - base);
  const midnight = position(axis, DAY_MINUTES);
  return {
    start, end,
    el: h("span", { class: "bar", vars: { start: `${start}%`, width: `${end - start}%` } },
      item.end - base > DAY_MINUTES && h("span", { class: "bar-night", vars: { width: `${((end - Math.max(midnight, start)) / (end - start)) * 100}%` } })),
  };
}

export const timeRange = (item) => `${clock(item.start)}–${clock(item.end)}`;

/** "18:00 a 02:00 del sábado" */
export function spokenRange(item) {
  const next = Math.floor(item.end / DAY_MINUTES) > item.day && item.end % DAY_MINUTES !== 0;
  return `${clock(item.start)} a ${clock(item.end)}${next ? ` del ${DAYS[(item.day + 1) % 7]}` : ""}`;
}

/** Hour marks that fit the axis. */
export function ticks(axis, step = 6) {
  const marks = [];
  for (let at = Math.ceil(axis.start / (step * 60)) * step * 60; at < axis.end; at += step * 60) if (at > axis.start || axis.start % (step * 60) === 0) marks.push(at);
  return h("span", { class: "ticks", "aria-hidden": "true" }, marks.map((at) => h("span", { class: ["tick", at === DAY_MINUTES && "tick-midnight", position(axis, at) < 6 && "tick-first"], vars: { at: `${position(axis, at)}%` } }, (at / 60) % 24)));
}

/** Staff along the day against the minimum: solid = present, hatched red = missing. */
export function coverageStrip(axis, area, cell, day) {
  const top = Math.max(1, ...cell.segments.map((segment) => Math.max(segment.needed, segment.count)));
  const base = day * DAY_MINUTES;
  return h("span", { class: "strip", "aria-hidden": "true" }, cell.segments.map((segment) => {
    const start = position(axis, segment.start - base);
    const end = position(axis, segment.end - base);
    const missing = Math.max(0, segment.needed - segment.count);
    return h("span", { class: "strip-part", vars: { start: `${start}%`, width: `${end - start}%` } },
      missing > 0 && h("span", { class: "strip-missing", vars: { height: `${(missing / top) * 100}%` } }),
      segment.count > 0 && h("span", { class: "strip-staff", vars: { height: `${(segment.count / top) * 100}%` } }));
  }));
}

export function coverageText(area, cell) {
  if (!cell.open) return "no abre";
  if (cell.missing > 0) return `faltan ${hours(cell.missing)} para llegar al mínimo${peaksOf(area).length > 0 ? "" : ` de ${plural(area.minimum_staff, "persona", "personas")}`}`;
  if (cell.required === 0 && !cell.over) return "sin mínimo de personas";
  return cell.over ? `mínimo cubierto, por momentos supera el máximo de ${area.maximum_staff}` : "mínimo cubierto";
}

export const dateOf = (model, day) => addDays(model.monday, day);

/** The hours that are missing on a day, and the areas where. */
export function missingOn(model, day) {
  const short = model.isEmpty ? [] : model.areas.filter((area) => model.coverage.get(area.id)[day].missing > 0);
  return { hours: short.reduce((sum, area) => sum + model.coverage.get(area.id)[day].missing, 0), areas: short };
}

/** The seven days to choose one, where the week does not fit. */
export const dayStrip = ({ model, day, selectDay }) => h("div", { class: "day-strip", role: "group", "aria-label": "Elegir día" }, DAYS.map((name, d) => {
  const isShort = !model.isClosed(d) && missingOn(model, d).hours > 0;
  return h("button", {
    type: "button", class: ["day-pick", dateOf(model, d) === model.today && "is-today", model.isClosed(d) && "is-closed"], "aria-pressed": d === day, data: { focusKey: `day-${d}` },
    "aria-label": `${name} ${longDate(dateOf(model, d))}${model.isClosed(d) ? ", cerrado" : isShort ? ", falta gente" : ""}`, on: { click: () => selectDay(d) },
  }, h("span", null, DAYS_SHORT[d]), h("strong", null, dayNumber(dateOf(model, d))), h("span", { class: "day-flag", "aria-hidden": "true" }, isShort && "!"));
}));
