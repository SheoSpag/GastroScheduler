// Panel: el estado de la sucursal en una pantalla. Qué pasa hoy, qué falta en la semana y cuánto cuesta.
import { alertsOf, mutedKinds } from "../alerts.js";
import { chart } from "../charts.js";
import { buildModel, fetchWeeks, metricsOf } from "../data.js";
import { DAYS, addDays, dayNumber, fullDate, isIsoDate, longDate, mondayOf, monthShort, now, today, weekLabel, weekLabelLong, weekday } from "../dates.js";
import { h, replace } from "../dom.js";
import { hours, moneyCents, moneyShort, moneyWhole, num, percent, plural, sentence } from "../format.js";
import { icon } from "../icons.js";
import { followPulse, openCovers } from "../pulse.js";
import { link, rewrite } from "../router.js";
import { alertRow } from "../shell.js";
import { currentBranch, isOwner, store } from "../store.js";
import { boardSkeleton, button, cardHead, createLoader, emptyState, linkButton, metric, notice, weekPicker } from "../ui.js";
import { costGaps, deltaText, jumpToShifts } from "./common.js";
import { coverBoard } from "./cover.js";
import { areaKey, miniWeek } from "./mini-week.js";
import { needsSetup, onboarding, openGuideOnce } from "./onboarding.js";
import { openAnnouncementDialog } from "./announcements.js";
import { openShiftDialog } from "./shift-dialog.js";
import { openAbsenceDialog, openEmployeeDialog } from "./team-dialogs.js";
import { askGenerate, countsOf, generationPanel, isGenerating, onGenerationChange } from "./week-generate.js";
import { dateOf } from "./week-parts.js";

/** The week on screen and the seven before it, which is what the cost trend shows. */
const WEEKS = 8;
const PEOPLE = 9;

function greeting() {
  const hour = now().minutes / 60;
  return hour < 5 ? "Buenas noches" : hour < 13 ? "Buen día" : hour < 20 ? "Buenas tardes" : "Buenas noches";
}

export function mount(main, { params, signal }) {
  if (store.branches.length === 0) {
    replace(main, h("h1", { class: "sr-only" }, "Panel"), isOwner() ? onboarding(null) : emptyState({ title: "Todavía no tenés sucursal", text: "Pedile al dueño que te asigne una." }));
    return null;
  }
  const branchId = store.branchId;
  const weekOf = (next) => (isIsoDate(next.semana) ? mondayOf(next.semana) : store.week?.monday ?? mondayOf(today()));
  let monday = null;
  let model = null;

  const picker = h("div");
  const generate = button("Generar semana", { kind: "primary", iconName: "wand", "data-focus-key": "generate", disabled: true, onClick: () => askGenerate({ branchId, monday, ...countsOf(model) }) });
  const board = coverBoard({ reload: () => reload() });
  const panel = h("div", { class: "week-panel" });
  const body = h("div");
  const load = createLoader(body, { signal, rows: boardSkeleton });
  replace(main, h("header", { class: "week-head" },
    h("div", null, h("h1", { tabIndex: -1 }, `${greeting()}, ${store.me.company.name}`), h("p", { class: "lead" }, `${sentence(fullDate(today()))}. ${currentBranch().address}`)),
    h("div", { class: "actions" }, picker, generate)), board.el, panel, body);
  board.show(openCovers());
  followPulse(() => board.show(openCovers()), signal);

  const reload = (quiet = true) => { const week = monday; return load((abort) => fetchWeeks(branchId, addDays(week, -7 * (WEEKS - 1)), WEEKS, abort), draw, { quiet }); };

  function apply(week, push = false) {
    const same = week === monday;
    monday = week;
    store.week = { monday, day: store.week?.monday === monday ? store.week.day : monday === mondayOf(today()) ? weekday(today()) : 0 };
    rewrite("/panel", { sucursal: isOwner() && store.branches.length > 1 ? branchId : null, semana: monday === mondayOf(today()) ? null : monday }, { push });
    const key = document.activeElement?.dataset?.focusKey;
    replace(picker, weekPicker(monday, (next) => apply(next, true)));
    if (key) picker.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus();
    drawPanel();
    if (!same) reload(Boolean(model));
  }

  function drawPanel() {
    generate.setAttribute("aria-disabled", String(isGenerating(branchId, monday)));
    replace(panel, generationPanel({ branchId, monday, model, reload }));
  }

  function draw(data) {
    const models = Array.from({ length: WEEKS }, (_, i) => buildModel(addDays(monday, -7 * (WEEKS - 1 - i)), data));
    model = models.at(-1);
    const setup = needsSetup(data) && data.shifts.length === 0;
    generate.disabled = setup;
    generate.classList.toggle("btn-primary", model.isEmpty);
    drawPanel();
    if (setup) { if (data.areas.length === 0) openGuideOnce(branchId, signal); return replace(body, onboarding(data)); }

    const totals = models.map(metricsOf);
    replace(body,
      model.isEmpty && h("div", { class: "stack-l" }, notice("info", h("div", { class: "stack" }, h("p", null, "Generala desde el planificador, que antes revisa si el equipo alcanza, o cargá los turnos a mano."),
        h("div", { class: "actions" }, linkButton("Abrir el planificador", link("/planificador", { semana: monday }), "primary"), jumpToShifts({ branchId, monday, signal, onJump: (week) => apply(week, true) }))), { title: `La semana del ${weekLabel(monday)} todavía no tiene turnos` }), h("div")),
      metrics(data, models, totals),
      h("div", { class: "board" },
        h("div", { class: "board-col" }, weekCard(), costCard(models, totals)),
        h("div", { class: "board-col" }, alertCard(), quickCard(data), figures(totals))));
  }

  function metrics(data, models, totals) {
    const previous = models.at(-2);
    const [before, now] = totals.slice(-2);
    const compare = !previous.isEmpty && !model.isEmpty;
    const isNow = monday === mondayOf(today());
    const day = weekday(today());
    const workingOn = (one, d) => new Set(one.placed.filter((item) => item.day === d).map((item) => item.shift.employee_id)).size;
    const away = (one, d) => new Set([...one.locks.values()].filter((lock) => lock.lock_reason !== "wish" && (d === undefined || lock.locked_date === dateOf(one, d))).map((lock) => lock.employee_id)).size;
    const week = link("/semana", { semana: monday });
    return h("div", { class: "metrics" },
      isNow
        ? metric({ label: "Trabajan hoy", value: num(workingOn(model, day)), unit: `de ${plural(data.employees.length, "persona", "personas")}`, href: week, iconName: "team", ...(compare ? { delta: deltaText(workingOn(model, day), workingOn(previous, day), num), note: `que el ${DAYS[day]} pasado` } : { note: "Sin semana anterior para comparar" }) })
        : metric({ label: "Con turnos en la semana", value: num(now.people), unit: `de ${plural(data.employees.length, "persona", "personas")}`, href: week, iconName: "team", ...(compare ? { delta: deltaText(now.people, before.people, num), note: "que la semana anterior" } : { note: "Sin semana anterior para comparar" }) }),
      metric({ label: isNow ? "Ausentes hoy" : "Ausentes en la semana", value: num(away(model, isNow ? day : undefined)), unit: "con licencia", href: link("/disponibilidad", { mes: monday.slice(0, 7) }), iconName: "vacation", delta: deltaText(away(model, isNow ? day : undefined), away(previous, isNow ? day : undefined), num), note: isNow ? `que el ${DAYS[day]} pasado` : "que la semana anterior" }),
      metric({ label: "Horas sin cubrir", value: model.isEmpty ? "–" : num(now.missing), unit: model.isEmpty ? undefined : "h", href: week, iconName: "alert", ...(model.isEmpty ? { note: "La semana no tiene turnos" } : compare ? { delta: deltaText(now.missing, before.missing, hours, false), note: "que la semana anterior" } : { note: now.missing === 0 ? "Todos los mínimos cubiertos" : `En ${plural(now.shortDays, "día", "días")} de la semana` }) }),
      metric({ label: "Horas de la semana", value: num(now.hours), unit: "h", href: link("/analisis", { semana: monday }), iconName: "clock", ...(compare ? { delta: deltaText(now.hours, before.hours, hours), note: "que la semana anterior" } : { note: `${hours(now.contracted)} de contrato` }) }));
  }

  function weekCard() {
    return h("section", { class: "card" }, cardHead(`Semana del ${weekLabelLong(monday)}`, h("a", { href: link("/semana", { semana: monday }) }, "Abrir en Turnos")), miniWeek(model, { limit: PEOPLE }),
      h("div", { class: "card-head" }, areaKey(model), model.people.length > PEOPLE && h("a", { href: link("/semana", { semana: monday }) }, `Ver las ${model.people.length} personas`)));
  }

  function costCard(models, totals) {
    const now = totals.at(-1);
    const before = totals.at(-2);
    const some = totals.some((item) => item.cost > 0);
    const compare = now.cost > 0 && before.cost > 0;
    const delta = compare && deltaText(now.cost, before.cost, moneyWhole, false);
    return h("section", { class: "card" }, cardHead("Costo laboral", h("a", { href: link("/analisis", { semana: monday, ver: "costo" }) }, "Ver análisis")),
      h("div", null, h("p", { class: "metric-value" }, now.cost > 0 ? moneyWhole(now.cost) : "–"),
        h("p", { class: "metric-note" }, delta ? [h("span", { class: ["delta", delta.good === true && "delta-good", delta.good === false && "delta-bad"] }, delta.text), " que la semana anterior"] : now.cost > 0 ? "En sueldos esta semana" : model.isEmpty ? "La semana no tiene turnos" : now.unpriced > 0 ? "Cargá cuánto gana cada persona para verlo" : costGaps(now) ?? "Sin costo esta semana",
          now.cost > 0 && costGaps(now) && `. ${costGaps(now)}`)),
      some && chart({ caption: "Costo laboral por semana", series: [{ name: "Costo", tone: "tone-1" }], height: 170, format: moneyWhole, axis: moneyShort,
        points: models.map((one, i) => ({ label: `${dayNumber(one.monday)} ${monthShort(one.monday)}`, spoken: `Semana del ${weekLabel(one.monday)}`, values: [one.isEmpty ? null : totals[i].cost] })) }));
  }

  function figures(totals) {
    const now = totals.at(-1);
    const row = (name, value) => h("div", null, h("dt", null, name), h("dd", null, value));
    return h("section", { class: "card" }, h("h2", null, "Indicadores"), h("dl", { class: "facts figures" },
      row("Cobertura del mínimo", model.isEmpty || now.coverage === null ? "–" : percent(now.coverage)),
      row("Horas por persona", now.average === null ? "–" : hours(now.average)),
      row("Costo por hora", now.costPerHour === null ? "–" : moneyCents(now.costPerHour)),
      row("Uso del contrato", now.use === null ? "–" : percent(now.use)),
      row("Sobre el contrato", hours(now.over))));
  }

  function alertCard() {
    const muted = mutedKinds();
    const all = alertsOf(model);
    const alerts = all.filter((alert) => !muted.has(alert.kind));
    const away = [...model.locks.values()].filter((lock) => lock.lock_reason !== "wish");
    const people = new Set(away.map((lock) => lock.employee_id)).size;
    return h("section", { class: "card" }, cardHead("Para revisar", h("a", { href: link("/ajustes", { seccion: "avisos" }) }, "Elegir avisos")),
      h("ul", { class: "alert-list" }, alerts.slice(0, 6).map(alertRow),
        alerts.length === 0 && alertRow({ level: "good", icon: "check", title: "Nada pendiente", text: all.length > 0 ? `Hay ${plural(all.length, "aviso", "avisos")} de los que elegiste no ver.` : "Los mínimos están cubiertos y ningún turno tiene conflictos.", href: all.length > 0 ? link("/ajustes", { seccion: "avisos" }) : link("/semana", { semana: monday }) }),
        people > 0 && alertRow({ level: "info", icon: "vacation", title: `${plural(people, "persona", "personas")} con licencia en la semana`, text: "Vacaciones o enfermedad ya cargadas.", href: link("/disponibilidad", { mes: monday.slice(0, 7) }) })),
      alerts.length > 6 && h("p", { class: "muted small" }, `Y ${plural(alerts.length - 6, "aviso más", "avisos más")}. Los ves todos en `, h("a", { href: link("/semana", { semana: monday }) }, "Turnos"), "."));
  }

  function quickCard(data) {
    const context = { model, branchId, reload };
    const day = monday === mondayOf(today()) ? weekday(today()) : 0;
    const action = (label, name, run) => h("li", null, h("button", { type: "button", data: { focusKey: `quick-${name}` }, on: { click: run } }, icon(name, 18), label));
    return h("section", { class: "card" }, h("h2", null, "Acciones rápidas"), h("ul", { class: "quick" },
      action("Agregar un turno", "plus", () => openShiftDialog(context, { day })),
      action("Cargar una ausencia", "vacation", () => openAbsenceDialog({ people: data.employees, branchId, reload })),
      action("Sumar a alguien al equipo", "user", () => openEmployeeDialog({ data: { ...data, styles: model.styles }, branchId, reload })),
      action("Escribirle al equipo", "team", () => openAnnouncementDialog({ branchId, reload: () => {} })),
      h("li", null, h("a", { href: link("/planificador", { semana: monday }) }, icon("wand", 18), "Planificar la semana")),
      h("li", null, h("a", { href: link("/semana", { semana: addDays(monday, 7) }) }, icon("week", 18), `Ver la semana del ${longDate(addDays(monday, 7))}`))));
  }

  onGenerationChange((change) => {
    if (signal.aborted || change.branchId !== branchId || change.monday !== monday) return false;
    drawPanel();
    if (change.finished) reload();
    return true;
  });

  apply(weekOf(params));
  return { onParams: (next) => apply(weekOf(next)) };
}
