// What an employee opens the application for: when they work next, and their week or their month.
import { get } from "../api.js";
import { addDays, addMonths, clock, dayNumber, isIsoDate, lastOfMonth, minutesFrom, mondayOf, monthOf, monthOfWeek, momentParts, now, today, weekDays, weekday } from "../dates.js";
import { h, replace } from "../dom.js";
import { day, number, shortDay, t } from "../i18n.js";
import { icon } from "../icons.js";
import { link, rewrite } from "../router.js";
import { button, createLoader, iconButton, notice, segmented } from "../ui.js";
import { clockCard } from "./portal-clock.js";
import { coverCards } from "./portal-covers.js";
import { markRead, news, unread } from "./portal.js";

const ABSENCE = { vacation: t("Vacaciones"), sick: t("Enfermedad"), wish: t("Franco pedido") };
const AHEAD = 60;
const FRESH = 60_000;
const upper = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const range = (shift) => `${shift.start_date_time.slice(11, 16)} – ${shift.end_date_time.slice(11, 16)}`;
const minutesOf = (shift) => minutesFrom(shift.date, shift.end_date_time) - minutesFrom(shift.date, shift.start_date_time);

const changedDates = () => unread().filter((item) => item.kind === "schedule_changed").flatMap((item) => item.data.dates ?? []);

export function mount(main, { params, signal }) {
  const state = { view: "semana", monday: null };
  let next = null;
  const hero = h("div");
  const changes = h("div");
  const tools = h("div", { class: "portal-tools" });
  const body = h("div");
  const loadTop = createLoader(hero, { signal, rows: 2 });
  const loadBody = createLoader(body, { signal, rows: 7 });
  const card = clockCard({ signal });
  const covers = coverCards({ signal });
  replace(main, h("h1", { class: "sr-only" }, t("Mis turnos")), covers.el, changes, card.el, hero, tools, body);

  const read = (values) => ({ view: values.vista === "mes" ? "mes" : "semana", monday: mondayOf(isIsoDate(values.semana) ? values.semana : today()) });
  const address = (value) => ({ vista: value.view === "mes" ? "mes" : null, semana: value.monday === mondayOf(today()) ? null : value.monday });

  let loadedAt = 0;
  let marked = "";
  const refreshTop = (options) => loadTop(async (abort) => {
    if (loadedAt && card.isMissing()) card.refresh(); // it could not be read either
    loadedAt = Date.now();
    const [shifts] = await Promise.all([get(`/me/shifts?from=${addDays(today(), -1)}&to=${addDays(today(), AHEAD)}`, { signal: abort }), news.load(abort)]);
    return shifts;
  }, (shifts) => {
    const { date, minutes } = now();
    next = shifts.find((shift) => minutesFrom(date, shift.end_date_time) > minutes) ?? null;
    replace(hero, nextCard(next, date, minutes));
    drawChanges();
    const marks = changedDates().join();
    if (marks !== marked) { marked = marks; apply(state); } // the days that changed are marked
  }, options);
  refreshTop();
  // On a phone the application stays open for days: coming back to it has to show what is published now.
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && Date.now() - loadedAt > FRESH) { refreshTop({ quiet: true, keep: true }); covers.refresh(); apply(state); } }, { signal });

  function drawChanges() {
    const fresh = unread().filter((item) => item.kind.startsWith("schedule_") && addDays(item.data.week_start, 6) >= today());
    if (fresh.length === 0) return replace(changes);
    const changed = fresh.some((item) => item.kind === "schedule_changed");
    // A week that is new has no days that change.
    const days = [...new Set(fresh.filter((item) => !changed || item.kind === "schedule_changed").flatMap((item) => item.data.dates ?? []))].filter((date) => date >= today()).sort();
    replace(changes, notice(changed ? "warn" : "info", h("div", { class: "stack" },
      changed && days.length > 0 && h("p", null, t("Días que cambian: {days}.", { days: days.map(shortDay).join(", ") })),
      h("div", { class: "actions" }, h("a", { class: "btn btn-plain", href: link("/mis-turnos", { semana: mondayOf(days[0] ?? fresh[0].data.week_start) }) }, t("Ver la semana")), button(t("Entendido"), { kind: "quiet", onClick: dismiss }))),
    { title: changed ? t("Cambiaron tus turnos") : t("Hay turnos nuevos") }));
  }
  async function dismiss() {
    try { await markRead(); } catch (error) { if (error.name !== "ApiError") throw error; return; }
    replace(changes);
    apply(state);
  }

  function nextCard(shift, date, minutes) {
    if (!shift) return h("section", { class: "next-shift is-none" }, h("h2", null, t("No tenés turnos publicados de acá en adelante")), h("p", null, t("Cuando se publique una semana nueva, la vas a ver acá.")));
    const isNow = minutesFrom(date, shift.start_date_time) <= minutes;
    const when = shift.date === date ? t("Hoy") : shift.date === addDays(date, 1) ? t("Mañana") : null;
    const nextDay = shift.end_date_time.slice(0, 10) > shift.date;
    return h("section", { class: "next-shift" },
      h("h2", null, isNow ? t("Estás en turno") : t("Próximo turno")),
      h("p", { class: "next-day-name" }, when ? `${when}, ${day(shift.date)}` : upper(day(shift.date))),
      h("p", { class: "next-time" }, range(shift)),
      nextDay && h("p", null, t("termina al día siguiente")),
      h("p", { class: "next-where" }, h("strong", null, shift.role || shift.area), shift.role && `, ${shift.area}`, h("br"), shift.branch),
      shift.break_minutes > 0 && h("p", { class: "next-break" }, icon("clock", 16), t("Incluye {minutes} minutos de pausa", { minutes: shift.break_minutes })));
  }

  function go(change) {
    const wanted = { ...state, ...change };
    rewrite("/mis-turnos", address(wanted), { push: true });
    apply(wanted);
  }

  function apply(wanted) {
    const same = wanted.view === state.view && wanted.monday === state.monday;
    Object.assign(state, wanted);
    const { view, monday } = state;
    const key = document.activeElement?.dataset?.focusKey;
    const isMonth = view === "mes";
    const month = monthOfWeek(monday);
    const move = (n) => go({ monday: isMonth ? mondayOf(`${addMonths(month, n)}-04`) : addDays(monday, 7 * n) });
    const label = isMonth ? upper(day(`${month}-01`, { month: "long", year: "numeric" })) : `${day(monday, { day: "numeric", month: "short" })} – ${day(addDays(monday, 6), { day: "numeric", month: "short", year: "numeric" })}`;
    replace(tools, segmented(t("Vista"), [{ id: "semana", label: t("Semana") }, { id: "mes", label: t("Mes") }], view, (id) => go({ view: id })),
      h("div", { class: "week-pick", role: "group", "aria-label": isMonth ? t("Mes") : t("Semana") },
        iconButton(isMonth ? t("Mes anterior") : t("Semana anterior"), "left", () => move(-1), { "data-focus-key": "prev" }),
        h("button", { type: "button", class: "week-pick-label", title: t("Hoy"), "aria-live": "polite", data: { focusKey: "now" }, on: { click: () => go({ monday: mondayOf(today()) }) } }, label),
        iconButton(isMonth ? t("Mes siguiente") : t("Semana siguiente"), "right", () => move(1), { "data-focus-key": "next" })));
    if (key) tools.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });

    const from = isMonth ? mondayOf(`${month}-01`) : monday;
    const to = isMonth ? addDays(mondayOf(lastOfMonth(month)), 6) : addDays(monday, 6);
    const query = `from=${from}&to=${to}`;
    loadBody(async (abort) => {
      const [shifts, weeks, absences] = await Promise.all([get(`/me/shifts?${query}`, { signal: abort }), get(`/me/weeks?${query}`, { signal: abort }), get(`/me/absences?${query}`, { signal: abort })]);
      return { from, to, month, shifts, weeks: new Map(weeks.map((week) => [week.week_start, week])), absences: new Map(absences.map((item) => [item.locked_date, item.lock_reason])), changed: new Set(changedDates()) };
    }, (data) => replace(body, isMonth ? monthTable(data) : weekList(data)), { quiet: body.childElementCount > 0, keep: same });
  }

  const absenceText = (reason) => (ABSENCE[reason] ?? t("Bloqueado"));

  function weekList({ from, shifts, weeks, absences, changed }) {
    const published = weeks.get(from);
    const minutes = shifts.reduce((sum, shift) => sum + minutesOf(shift), 0);
    return h("div", { class: "stack-l" },
      !published && shifts.length === 0 && notice("info", t("Lo que ves puede cambiar. Te avisamos cuando esté."), { title: t("Esta semana todavía no está publicada") }),
      h("ol", { class: "my-week" }, weekDays(from).map((date) => {
        const own = shifts.filter((shift) => shift.date === date);
        return h("li", { class: [date === today() && "is-today", own.length > 0 && "has-shift"] },
          h("div", { class: "my-day" }, h("span", null, day(date, { weekday: "short" })), h("strong", null, dayNumber(date)), h("span", { class: "sr-only" }, day(date, { month: "long" }))),
          h("div", { class: "grow" },
            own.map((shift) => h("div", null, h("strong", { class: "my-time" }, range(shift)), h("span", { class: "cell-sub" }, [shift.role, shift.area].filter(Boolean).join(", ")), shift.break_minutes > 0 && h("span", { class: "cell-sub" }, t("Incluye {minutes} minutos de pausa", { minutes: shift.break_minutes })))),
            own.length === 0 && h("span", { class: "muted" }, absences.has(date) ? absenceText(absences.get(date)) : published ? t("Libre") : t("Sin publicar"))),
          changed.has(date) && h("span", { class: "status status-warn" }, icon("alert", 14), t("Cambió")));
      })),
      published && h("p", { class: "my-total" }, h("strong", null, `${t("Total de la semana")}: `), shifts.length === 1 ? t("{hours} h en 1 turno", { hours: number(minutes / 60) }) : t("{hours} h en {count} turnos", { hours: number(minutes / 60), count: shifts.length }),
        h("span", { class: "cell-sub" }, t("Publicada el {when}", { when: publishedOn(published.published_at) }))));
  }

  function publishedOn(utc) {
    const { date, minutes } = momentParts(utc);
    return `${day(date, { day: "numeric", month: "long" })}, ${clock(minutes)}`;
  }

  function monthTable({ from, to, month, shifts, weeks, absences, changed }) {
    const rows = [];
    for (let monday = from; monday <= to; monday = addDays(monday, 7)) rows.push(monday);
    const of = (date) => shifts.filter((shift) => shift.date === date);
    return h("table", { class: "my-month" }, h("caption", { class: "sr-only" }, day(`${month}-01`, { month: "long", year: "numeric" })),
      h("thead", null, h("tr", null, weekDays(from).map((date) => h("th", { scope: "col", abbr: day(date, { weekday: "long" }) }, day(date, { weekday: "short" }))))),
      h("tbody", null, rows.map((monday) => h("tr", null, weekDays(monday).map((date) => {
        const own = of(date);
        const spoken = `${day(date)}: ${own.length > 0 ? own.map(range).join(", ") : absences.has(date) ? absenceText(absences.get(date)) : weeks.has(monday) ? t("Libre") : t("Sin publicar")}${changed.has(date) ? `. ${t("Cambió")}` : ""}`;
        return h("td", { class: [monthOf(date) !== month && "is-out", date === today() && "is-today", own.length > 0 && "has-shift", weekday(date) > 4 && "is-weekend"] },
          h("a", { href: link("/mis-turnos", { semana: monday === mondayOf(today()) ? null : monday }), "aria-label": spoken },
            h("span", { class: "my-num" }, dayNumber(date), changed.has(date) && h("i", { class: "my-dot" })),
            own.map((shift) => h("span", { class: "my-short" }, h("b", null, shift.start_date_time.slice(11, 16)), h("b", null, shift.end_date_time.slice(11, 16)))),
            own.length === 0 && absences.has(date) && icon(absences.get(date) ?? "lock", 16)));
      })))));
  }

  apply(read(params));
  return { onParams: (values) => { refreshTop({ quiet: true, keep: true }); apply(read(values)); } };
}
