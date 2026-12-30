// Análisis: qué costaron, cuánto rindieron y cómo se repartieron las semanas. Sale de los turnos guardados.
import { bars, chart } from "../charts.js";
import { download, toCsv } from "../csv.js";
import { buildModel, fetchWeeks, metricsOf } from "../data.js";
import { DAYS, DAYS_SHORT, addDays, dayNumber, isIsoDate, mondayOf, monthShort, numericDate, today, weekLabel } from "../dates.js";
import { h, replace } from "../dom.js";
import { hours, moneyCents, moneyShort, moneyWhole, num, percent, plural, sentence } from "../format.js";
import { paidHours, weeklyHours } from "../hours.js";
import { link, rewrite } from "../router.js";
import { isOwner, store } from "../store.js";
import { boardSkeleton, button, createLoader, emptyState, linkButton, metric, notice, pageHead, tabs, toast, weekPicker } from "../ui.js";
import { costGaps, deltaText, jumpToShifts, withoutBranch } from "./common.js";

const PERIODS = [4, 8, 12];
const TABS = [["resumen", "Resumen"], ["costo", "Costo laboral"], ["productividad", "Cobertura"], ["equipo", "Equipo"]];

export function mount(main, { params, signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch("Análisis")); return null; }

  const state = { monday: null, weeks: 4, tab: "resumen" };
  let data = null;
  let loaded = "";
  let models = [];

  const picker = h("div");
  const period = h("select", { "aria-label": "Período", on: { change: () => apply({ ...state, weeks: Number(period.value) }, true) } }, PERIODS.map((weeks) => h("option", { value: weeks }, `${weeks} semanas`)));
  const exportButton = button("Descargar planilla", { iconName: "download", disabled: true, onClick: exportCsv });
  const tabSlot = h("div");
  const body = h("div");
  const load = createLoader(body, { signal, rows: boardSkeleton });
  replace(main, pageHead("Análisis", { lead: "Los números salen de los turnos guardados, el valor hora y los mínimos que tienen hoy las áreas.", actions: [exportButton] }),
    h("div", { class: "toolbar" }, h("div", { class: "field-inline" }, period), h("span", { class: "muted" }, "hasta la semana del"), picker), tabSlot, body);

  const addressOf = (next) => ({ sucursal: isOwner() && store.branches.length > 1 ? branchId : null, semana: next.monday, semanas: next.weeks === 4 ? null : next.weeks, ver: next.tab === "resumen" ? null : next.tab });
  const read = (next) => ({ monday: isIsoDate(next.semana) ? mondayOf(next.semana) : store.week?.monday ?? mondayOf(today()), weeks: PERIODS.includes(Number(next.semanas)) ? Number(next.semanas) : 4, tab: TABS.some(([id]) => id === next.ver) ? next.ver : "resumen" });

  function apply(next, push = false) {
    Object.assign(state, next);
    rewrite("/analisis", addressOf(state), { push });
    period.value = String(state.weeks);
    const key = document.activeElement?.dataset?.focusKey;
    replace(picker, weekPicker(state.monday, (monday) => { store.week = { monday, day: 0 }; apply({ ...state, monday }, true); }));
    replace(tabSlot, tabs("Análisis", TABS.map(([id, label]) => ({ id, label, href: link("/analisis", addressOf({ ...state, tab: id })) })), state.tab));
    if (key) main.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
    const wanted = `${state.monday}/${state.weeks}`;
    if (data && loaded === wanted) return draw();
    // Twice the period: the second half is compared with the first one.
    load((abort) => fetchWeeks(branchId, addDays(state.monday, -7 * (state.weeks * 2 - 1)), state.weeks * 2, abort), (result) => { data = result; loaded = wanted; draw(); }, { quiet: Boolean(data) });
  }

  const sum = (items, key) => items.reduce((total, item) => total + item[key], 0);
  function totalsOf(metricsList) {
    const [worked, cost, required, missing, over] = ["hours", "cost", "required", "missing", "over"].map((key) => sum(metricsList, key));
    const priced = metricsList.reduce((total, item) => total + (item.costPerHour ? item.cost / item.costPerHour : 0), 0);
    const weeksOfPeople = sum(metricsList, "people");
    return { hours: worked, cost, over, coverage: required > 0 ? 1 - missing / required : null, average: weeksOfPeople > 0 ? worked / weeksOfPeople : null, costPerHour: priced > 0 ? cost / priced : null };
  }

  function draw() {
    const all = Array.from({ length: state.weeks * 2 }, (_, i) => buildModel(addDays(state.monday, -7 * (state.weeks * 2 - 1 - i)), data));
    models = all.slice(state.weeks);
    const metrics = models.map(metricsOf);
    const used = models.filter((model) => !model.isEmpty);
    exportButton.disabled = used.length === 0;
    if (used.length === 0) return replace(body, emptyState({ title: "Este período no tiene turnos", text: "Elegí otra semana o generá una: los gráficos aparecen con los primeros turnos guardados.", actions: [jumpToShifts({ branchId, monday: state.monday, signal, onJump: (monday) => apply({ ...state, monday }, true) }), linkButton("Abrir el planificador", link("/planificador", { semana: state.monday }))] }));

    // Weeks without shifts are left out of the averages: they are weeks nobody loaded, not weeks without work.
    const now = totalsOf(metrics.filter((_, i) => !models[i].isEmpty));
    const oldModels = all.slice(0, state.weeks).filter((model) => !model.isEmpty);
    const before = oldModels.length === used.length ? totalsOf(oldModels.map(metricsOf)) : null;
    const unpriced = new Set(used.flatMap((model) => model.placed.map((item) => model.employees.get(item.shift.employee_id)).filter((person) => !person.gone && typeof person.hourly_wage !== "number").map((person) => person.id))).size;
    const gone = new Set(used.flatMap((model) => model.placed.map((item) => item.shift.employee_id).filter((id) => model.employees.get(id).gone))).size;
    const isAboutCost = state.tab === "resumen" || state.tab === "costo";
    const context = { metrics, used, now, before, unpriced, gone };

    replace(body,
      isAboutCost && unpriced + gone > 0 && h("div", { class: "stack-l" }, notice(unpriced > 0 ? "warn" : "info", h("p", null, `El costo no está completo. ${costGaps({ unpriced, gone })} `, unpriced > 0 && h("a", { href: "#/equipo" }, "Cargar el valor hora en Equipo"))), h("div")),
      { resumen: overview, costo: cost, productividad: coverage, equipo: team }[state.tab](context));
  }

  const versus = (now, before, write, good) => (before ? { delta: deltaText(now, before, write, good), note: "que el período anterior" } : {});
  const kpis = {
    cost: ({ now, before, unpriced, gone }) => metric({ label: "Costo laboral", value: now.cost > 0 ? moneyWhole(now.cost) : "–", iconName: "money", note: now.cost > 0 ? undefined : unpriced > 0 ? "Falta el valor hora" : gone > 0 ? "Hay turnos de gente que ya no está" : "El valor hora cargado es 0", ...(now.cost > 0 && before?.cost > 0 ? versus(now.cost, before.cost, moneyWhole, false) : {}) }),
    hours: ({ now, before, used }) => metric({ label: "Horas trabajadas", value: num(now.hours), unit: "h", iconName: "clock", note: `En ${plural(used.length, "semana", "semanas")} con turnos`, ...(before ? versus(now.hours, before.hours, hours) : {}) }),
    coverage: ({ now, before }) => metric({ label: "Cobertura del mínimo", value: now.coverage === null ? "–" : percent(now.coverage), iconName: "check", note: now.coverage === null ? "Ningún área tiene mínimo" : undefined, ...(before?.coverage != null && now.coverage !== null ? versus(now.coverage * 100, before.coverage * 100, (value) => `${num(value)} puntos`, true) : {}) }),
    average: ({ now, before }) => metric({ label: "Horas por persona", value: num(now.average ?? 0), unit: "h por semana", iconName: "user", ...(before ? versus(now.average, before.average, hours) : {}) }),
    over: ({ now, before }) => metric({ label: "Sobre el contrato", value: num(now.over), unit: "h", iconName: "alert", note: "Horas por encima del contrato semanal", ...(before ? versus(now.over, before.over, hours, false) : {}) }),
    rate: ({ now, before }) => metric({ label: "Costo por hora", value: now.costPerHour === null ? "–" : moneyCents(now.costPerHour), iconName: "chart", ...(now.costPerHour !== null && before?.costPerHour ? versus(now.costPerHour, before.costPerHour, moneyCents, false) : {}) }),
  };
  const cards = (context, names) => h("div", { class: ["metrics", names.length === 6 && "is-six"] }, names.map((name) => kpis[name](context)));
  const weekPoint = (model, values) => ({ label: `${dayNumber(model.monday)} ${monthShort(model.monday)}`, spoken: `Semana del ${weekLabel(model.monday)}`, values });
  const box = (title, content, wide = false) => h("section", { class: ["card", wide && "is-wide"] }, h("h2", null, title), content);
  const last = () => models.findLast((model) => !model.isEmpty);
  const lengthOf = (item) => (item.end - item.start) / 60;
  const costOf = (model, item) => paidHours(item.end - item.start, model.employees.get(item.shift.employee_id)) * (model.employees.get(item.shift.employee_id).hourly_wage ?? 0);

  const costTrend = ({ metrics }) => chart({ caption: "Costo laboral por semana", kind: "line", series: [{ name: "Costo", tone: "tone-1" }], format: moneyWhole, axis: moneyShort, points: models.map((model, i) => weekPoint(model, [model.isEmpty ? null : metrics[i].cost])) });
  const areaSeries = () => [...data.areas.map((area) => ({ id: area.id, name: area.name, tone: last().styleOf(area.id).tone })), ...(models.some((model) => model.placed.some((item) => !item.areaId)) ? [{ id: null, name: "Sin área", tone: "tone-0" }] : [])];
  const hoursByArea = () => { const series = areaSeries(); return chart({ caption: "Horas por área y semana", kind: "stack", series, format: hours, axis: num, points: models.map((model) => weekPoint(model, series.map((area) => model.placed.filter((item) => item.areaId === area.id).reduce((total, item) => total + lengthOf(item), 0)))) }); };
  const coverageByDay = ({ used }) => chart({
    caption: "Cobertura del mínimo por día de la semana", kind: "group", max: 1, series: [{ name: "Cubierto", tone: "tone-1" }], format: percent,
    points: DAYS.map((name, day) => {
      const cells = used.flatMap((model) => data.areas.map((area) => model.coverage.get(area.id)[day]));
      const required = sum(cells, "required");
      return { label: sentence(DAYS_SHORT[day]), spoken: sentence(name), values: [required > 0 ? 1 - sum(cells, "missing") / required : null], note: required > 0 ? `${hours(sum(cells, "missing"))} sin cubrir de ${hours(required)}` : "No abre o no tiene mínimo" };
    }),
  });
  /** The last week with shifts against the one before it, day by day. */
  function weekVersus() {
    const model = last();
    const previous = buildModel(addDays(model.monday, -7), data);
    const by = (one, day) => (one.isEmpty ? null : one.placed.filter((item) => item.day === day).reduce((total, item) => total + costOf(one, item), 0));
    return chart({ caption: `Costo por día, semana del ${weekLabel(model.monday)} contra la anterior`, kind: "group", format: moneyWhole, axis: moneyShort, series: [{ name: `Semana del ${numericDate(previous.monday)}`, soft: true }, { name: `Semana del ${numericDate(model.monday)}`, tone: "tone-1" }], points: DAYS.map((name, day) => ({ label: sentence(DAYS_SHORT[day]), spoken: sentence(name), values: [by(previous, day), by(model, day)] })) });
  }
  function perPerson({ used }, value, text, mark) {
    const people = new Map(used.flatMap((model) => [...data.employees, ...model.people]).map((person) => [person.id, person]));
    const total = (person) => used.reduce((all, model) => all + model.placed.filter((item) => item.shift.employee_id === person.id).reduce((some, item) => some + value(model, item), 0), 0) / used.length;
    const rows = [...people.values()].map((person) => ({ person, total: total(person) })).sort((a, b) => b.total - a.total);
    return bars(rows.map(({ person, total: amount }) => ({ label: person.name, href: person.gone ? undefined : link("/equipo/persona", { id: person.id }), value: amount, tone: "tone-1", mark: person.gone ? undefined : mark?.(person), over: !person.gone && mark && amount > mark(person) + 0.05, text: text(amount, person) })));
  }
  const hoursPerPerson = (context) => h("div", { class: "stack" }, h("div", { class: "legend" }, h("span", { class: "tone-1" }, h("i"), "Promedio por semana"), h("span", null, h("b"), "Contrato")), perPerson(context, (_, item) => lengthOf(item), (amount, person) => (person.gone ? hours(amount) : `${hours(amount)} de ${num(weeklyHours(person.monthly_hours))}`), (person) => weeklyHours(person.monthly_hours)));

  const overview = (context) => [cards(context, ["cost", "hours", "coverage", "average", "over", "rate"]), h("div", { class: "charts" },
    context.now.cost > 0 && box("Costo por semana", costTrend(context)), box("Horas por área", hoursByArea()),
    data.areas.length > 0 && box("Cobertura por día", coverageByDay(context)), context.now.cost > 0 && box("Última semana contra la anterior", weekVersus()),
    box("Horas por persona", hoursPerPerson(context), true))];

  function cost(context) {
    if (!(context.now.cost > 0)) return context.unpriced === 0 ? emptyState({ title: "No hay costos para mostrar", text: context.gone > 0 ? "Hay turnos de gente que ya no está en la sucursal, y su valor hora no se conoce acá." : "El valor hora cargado de quienes trabajaron es 0." }) : emptyState({ title: "Falta el valor hora", text: "Con el valor hora de cada persona se calcula el costo de cada semana, por área y por día.", actions: [linkButton("Ir a Equipo", "#/equipo", "primary")] });
    const series = areaSeries();
    return [cards(context, ["cost", "rate", "hours"]), h("div", { class: "charts" }, box("Costo por semana", costTrend(context)),
      box("Costo por área", chart({ caption: "Costo por área y semana", kind: "stack", series, format: moneyWhole, axis: moneyShort, points: models.map((model) => weekPoint(model, series.map((area) => model.placed.filter((item) => item.areaId === area.id).reduce((total, item) => total + costOf(model, item), 0)))) })),
      box("Última semana contra la anterior", weekVersus(), true),
      box("Costo semanal por persona", perPerson(context, costOf, (amount, person) => (typeof person.hourly_wage === "number" ? moneyWhole(amount) : person.gone ? "Sin dato" : "Sin valor hora")), true))];
  }

  function coverage(context) {
    const rows = data.areas.map((area) => {
      const cells = context.used.flatMap((model) => model.coverage.get(area.id));
      const [required, missing] = [sum(cells, "required"), sum(cells, "missing")];
      return { area, required, missing, share: required > 0 ? 1 - missing / required : null };
    });
    return [cards(context, ["coverage", "hours", "average"]), h("div", { class: "charts" }, box("Cobertura por día", coverageByDay(context)), box("Horas por área", hoursByArea()),
      box("Cobertura por área", h("table", { class: "mini-table" }, h("thead", null, h("tr", null, h("th", { scope: "col" }, "Área"), ["Horas del mínimo", "Sin cubrir", "Cobertura"].map((text) => h("th", { scope: "col", class: "num" }, text)))),
        h("tbody", null, rows.map(({ area, required, missing, share }) => h("tr", null, h("th", { scope: "row" }, h("a", { href: link("/areas/detalle", { id: area.id }) }, area.name)), h("td", { class: "num" }, hours(required)), h("td", { class: ["num", missing > 0 && "text-bad"] }, hours(missing)), h("td", { class: "num" }, share === null ? "Sin mínimo" : percent(share)))))), true))];
  }

  const team = (context) => [cards(context, ["average", "over", "hours"]), h("div", { class: "charts" }, box("Horas por persona, promedio semanal", hoursPerPerson(context), true))];

  function exportCsv() {
    const rows = [["Semana", "Turnos", "Personas", "Horas", "Horas de contrato", "Horas sobre el contrato", "Horas del mínimo", "Horas sin cubrir", "Cobertura (%)", "Costo"]];
    for (const model of models.filter((one) => !one.isEmpty)) {
      const item = metricsOf(model);
      rows.push([model.monday, item.shifts, item.people, item.hours, item.contracted, item.over, item.required, item.missing, item.coverage === null ? "" : item.coverage * 100, item.cost]);
    }
    download(`analisis-${state.monday}-${state.weeks}-semanas.csv`, toCsv(rows));
    toast("Planilla descargada.");
  }

  apply(read(params));
  return { onParams: (next) => apply(read(next)) };
}
