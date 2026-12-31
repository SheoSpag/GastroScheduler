// The people that each area needs in each hour of one day, to read them and to correct them.
import { DAYS, clock } from "../dates.js";
import { SLOT, columnsOf, hoursOfDay, setAt, slotsOf, valueAt } from "../demand.js";
import { h } from "../dom.js";
import { integerError } from "../forms.js";
import { hours } from "../format.js";
import { t } from "../i18n.js";
import { areaMark } from "../ui.js";

/**
 * `rows`: [{area, staff, openings}], with `staff` for the whole week and `openings` of that day; what is written goes
 * straight into `staff`. `wrong`: Map where what is not a number stays, by cell, with the day first in its key.
 * `onWrite(area)` runs after each change and `onTotal(hours)` when the hours of the day change. Null if nothing opens.
 */
export function demandTable({ day, rows, styles, wrong, readOnly = false, onWrite, onTotal }) {
  const columns = columnsOf(rows);
  if (columns.length === 0) return null;
  const most = Math.max(1, ...rows.flatMap(({ staff, openings }) => openings.flatMap(slotsOf).map((slot) => valueAt(staff, slot))));
  const sums = columns.map((column) => h("td", { data: { sum: column.start } }));
  const dayTotal = h("td", { class: "num" });
  const drawSums = () => {
    columns.forEach((column, i) => { sums[i].textContent = rows.reduce((sum, { staff, openings }) => { const slots = openings.flatMap(slotsOf).filter((slot) => slot >= column.start && slot < column.end); return sum + (slots.length > 0 ? valueAt(staff, slots[0]) : 0); }, 0); });
    const total = rows.reduce((sum, { staff, openings }) => sum + hoursOfDay(staff, openings), 0);
    dayTotal.textContent = hours(total);
    onTotal?.(total);
  };

  function cell({ area, staff, openings }, column, { x, y, onChange }) {
    const slots = openings.flatMap(slotsOf).filter((slot) => slot >= column.start && slot < column.end);
    if (slots.length === 0) return h("td", { class: "is-shut" }, h("span", { class: "sr-only" }, t("No abre")));
    const key = `${day}/${area.id}/${column.start}`;
    const input = h("input", { type: "text", inputmode: "numeric", maxlength: 4, autocomplete: "off", value: wrong.get(key) ?? valueAt(staff, slots[0]), readOnly, "aria-label": t("{name}, {clock} a {clock2}", { name: area.name, clock: clock(column.start * SLOT), clock2: clock(column.end * SLOT) }), data: { x, y, focusKey: `c-${key}` } });
    const el = h("td", null, input);
    const shade = () => el.style.setProperty("--fill", `${Math.round((Math.min(valueAt(staff, slots[0]), most) / most) * 42)}%`);
    function write(text) {
      const error = integerError(text, 0, 1000);
      if (error) { wrong.set(key, text); input.setAttribute("aria-invalid", "true"); } else {
        wrong.delete(key);
        input.removeAttribute("aria-invalid");
        for (const slot of slots) setAt(staff, slot, Number(text));
        shade();
        onChange();
      }
      onWrite(area);
    }
    if (wrong.has(key)) input.setAttribute("aria-invalid", "true");
    input.addEventListener("focus", () => input.select());
    input.addEventListener("input", () => write(input.value.trim()));
    input.addEventListener("keydown", (event) => {
      const step = { ArrowUp: 1, ArrowDown: -1 }[event.key];
      const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
      if (step && !input.readOnly) {
        event.preventDefault();
        input.value = Math.min(1000, Math.max(0, valueAt(staff, slots[0]) + step));
        write(input.value);
        input.select();
      } else if (move && input.selectionEnd - input.selectionStart === input.value.length) {
        const row = [...input.closest("tr").querySelectorAll("input")];
        const next = row[row.indexOf(input) + move];
        if (next) { event.preventDefault(); next.focus(); }
      } else if (event.key === "Enter") {
        const below = [...input.closest("table").querySelectorAll(`input[data-x="${x}"]`)].find((other) => Number(other.dataset.y) > y);
        if (below) { event.preventDefault(); below.focus(); }
      }
    });
    shade();
    return el;
  }

  const table = h("table", { class: "demand-grid" }, h("caption", { class: "sr-only" }, t("Personas que hacen falta el {day}, por área y hora", { day: DAYS[day] })),
    h("thead", null, h("tr", null, h("th", { scope: "col" }, t("Área")), columns.map((column) => h("th", { scope: "col" }, clock(column.start * SLOT))), h("th", { scope: "col", class: "num" }, t("En el día")))),
    h("tbody", null, rows.map((row, y) => {
      const sum = h("td", { class: "num" }, hours(hoursOfDay(row.staff, row.openings)));
      const onChange = () => { sum.textContent = hours(hoursOfDay(row.staff, row.openings)); drawSums(); };
      return h("tr", { class: styles.get(row.area.id).tone }, h("th", { scope: "row" }, h("span", { class: "area-name" }, areaMark(styles.get(row.area.id)), h("span", null, row.area.name))), columns.map((column, x) => cell(row, column, { x, y, onChange })), sum);
    })),
    h("tfoot", null, h("tr", null, h("th", { scope: "row" }, t("Entre todas")), sums, dayTotal)));
  drawSums();
  return h("div", { class: "demand-scroll", tabIndex: 0, role: "region", "aria-label": t("Personas por hora, {day}", { day: DAYS[day] }) }, table);
}
