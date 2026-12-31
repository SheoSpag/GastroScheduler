// What this person really worked, as they marked it or as a manager wrote it.
import { get } from "../api.js";
import { addMonths, dayNumber, lastOfMonth, monthOf, today } from "../dates.js";
import { h, replace } from "../dom.js";
import { duration, sentence } from "../format.js";
import { day, t, tn } from "../i18n.js";
import { rewrite } from "../router.js";
import { createLoader, emptyState, iconButton, pageHead, status } from "../ui.js";

const isMonth = (text) => /^\d{4}-(0[1-9]|1[0-2])$/.test(text ?? "");
const time = (moment) => moment?.slice(11, 16) ?? "…";
export const REVIEW = { pending: ["warn", t("Sin aprobar"), "clock"], rejected: ["bad", t("No aprobada"), "close"] };

export function mount(main, { params, signal }) {
  let month = null;
  const picker = h("div", { class: "portal-tools" });
  const body = h("div");
  const load = createLoader(body, { signal, rows: 6 });
  replace(main, pageHead(t("Mis horas"), { lead: t("Lo que marcaste al entrar y al salir. Si algo no está bien, decíselo a tu encargado: puede corregirlo.") }), picker, body);

  function apply(next) {
    month = isMonth(next.mes) ? next.mes : monthOf(today());
    rewrite("/mis-horas", { mes: month === monthOf(today()) ? null : month });
    const key = document.activeElement?.dataset?.focusKey;
    const move = (n) => { rewrite("/mis-horas", { mes: addMonths(month, n) }, { push: true }); apply({ mes: addMonths(month, n) }); };
    replace(picker, h("div", { class: "week-pick", role: "group", "aria-label": t("Mes") },
      iconButton(t("Mes anterior"), "left", () => move(-1), { "data-focus-key": "prev" }),
      h("span", { class: "week-pick-label", "aria-live": "polite" }, sentence(day(`${month}-01`, { month: "long", year: "numeric" }))),
      iconButton(t("Mes siguiente"), "right", () => move(1), { "data-focus-key": "next", disabled: month >= monthOf(today()) })));
    if (key) picker.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
    const range = `from=${month}-01&to=${lastOfMonth(month)}`;
    load(async (abort) => Promise.all([get(`/me/time?${range}`, { signal: abort }), get(`/me/absences?${range}`, { signal: abort })]), draw, { quiet: body.childElementCount > 0 });
  }

  function draw([entries, absences]) {
    const missed = absences.filter((item) => item.missed_minutes);
    if (entries.length + missed.length === 0) return replace(body, emptyState({ title: t("No hay horas en este mes"), text: t("Aparecen acá cuando marcás la entrada y la salida.") }));
    const counted = entries.filter((entry) => entry.review !== "rejected" && entry.minutes !== null);
    const total = counted.reduce((sum, entry) => sum + entry.minutes, 0);
    const waiting = counted.filter((entry) => entry.review === "pending").length;
    const sick = missed.filter((item) => item.lock_reason === "sick").reduce((sum, item) => sum + item.missed_minutes, 0);
    const rows = [...entries.map((entry) => ({ date: entry.date, order: entry.started_at, entry })), ...missed.map((item) => ({ date: item.locked_date, order: item.locked_date, item }))].sort((a, b) => a.order.localeCompare(b.order));
    replace(body, h("div", { class: "stack-l" },
      h("dl", { class: "hours-sum" }, h("div", null, h("dt", null, t("Trabajaste")), h("dd", null, duration(total))),
        sick > 0 && h("div", null, h("dt", null, t("Enfermedad")), h("dd", null, duration(sick)))),
      waiting > 0 && h("p", { class: "muted" }, tn(waiting, "Incluye 1 día que tu encargado todavía tiene que aprobar.", "Incluye {n} días que tu encargado todavía tiene que aprobar.")),
      h("ol", { class: "my-week" }, rows.map(({ date, entry, item }) => h("li", { class: entry && "has-shift" },
        h("div", { class: "my-day" }, h("span", null, day(date, { weekday: "short" })), h("strong", null, dayNumber(date)), h("span", { class: "sr-only" }, day(date, { month: "long" }))),
        entry ? h("div", { class: "grow" }, h("strong", { class: "my-time" }, `${time(entry.started_at)} – ${time(entry.ended_at)}`),
          h("span", { class: "cell-sub" }, entry.is_running ? t("Trabajando ahora") : entry.minutes === null ? t("Falta la salida") : t("{worked} de trabajo", { worked: duration(entry.minutes) }), entry.break_minutes > 0 && `, ${t("{rested} de pausa", { rested: duration(entry.break_minutes) })}`))
          : h("div", { class: "grow" }, h("span", null, item.lock_reason === "sick" ? t("Enfermedad") : t("No viniste")), h("span", { class: "cell-sub" }, t("{hours} que ibas a trabajar", { hours: duration(item.missed_minutes) }))),
        entry && REVIEW[entry.review] && status(...REVIEW[entry.review]))))));
  }

  apply(params);
  return { onParams: apply };
}
