// Análisis: qué costaron, cuánto rindieron y cómo se repartieron las semanas. Sale de los turnos guardados.
import { bars, chart } from "../charts.js";
import { download, toCsv } from "../csv.js";
import { buildModel, costOf, fetchWeeks, metricsOf } from "../data.js";
import { DAYS, DAYS_SHORT, addDays, dayNumber, isIsoDate, mondayOf, monthShort, numericDate, today, weekLabel } from "../dates.js";
import { h, replace } from "../dom.js";
import { hours, moneyCents, moneyShort, moneyWhole, num, percent, sentence } from "../format.js";
import { weeklyHours } from "../hours.js";
import { t, tn } from "../i18n.js";
import { amountOf } from "../pay.js";
import { link, rewrite } from "../router.js";
import { isOwner, store } from "../store.js";
import { boardSkeleton, button, createLoader, emptyState, linkButton, metric, notice, pageHead, tabs, toast, weekPicker } from "../ui.js";
import { costGaps, deltaText, jumpToShifts, withoutBranch } from "./common.js";
import { ESTIMATE } from "./pay-dialogs.js";

const PERIODS = [4, 8, 12];
const TABS = [["resumen", t("Resumen")], ["costo", t("Costo laboral")], ["productividad", t("Cobertura")], ["equipo", t("Equipo")]];

export function mount(main, { params, signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch(t("Análisis"))); return null; }

  const state = { monday: null, weeks: 4, tab: "resumen" };
  let data = null;
  let loaded = "";
  let models = [];

  const picker = h("div");
  const period = h("select", { "aria-label": t("Período"), on: { change: () => apply({ ...state, weeks: Number(period.value) }, true) } }, PERIODS.map((weeks) => h("option", { value: weeks }, t("{weeks} semanas", { weeks }))));
  const exportButton = button(t("Descargar planilla"), { iconName: "download", disabled: true, onClick: exportCsv });
  const tabSlot = h("div");
  const body = h("div");
  const load = createLoader(body, { signal, rows: boardSkeleton });
  replace(main, pageHead(t("Análisis"), { lead: t("Los números salen de los turnos guardados, lo que gana cada persona y los mínimos que tienen hoy las áreas."), actions: [exportButton] }),
    h("div", { class: "toolbar" }, h("div", { class: "field-inline" }, period), h("span", { class: "muted" }, t("hasta la semana del")), picker), tabSlot, body);

  const addressOf = (next) => ({ sucursal: isOwner() && store.branches.length > 1 ? branchId : null, semana: next.monday, semanas: next.weeks === 4 ? null : next.weeks, ver: next.tab === "resumen" ? null : next.tab });
  const read = (next) => ({ monday: isIsoDate(next.semana) ? mondayOf(next.semana) : store.week?.monday ?? mondayOf(today()), weeks: PERIODS.includes(Number(next.semanas)) ? Number(next.semanas) : 4, tab: TABS.some(([id]) => id === next.ver) ? next.ver : "resumen" });

  function apply(next, push = false) {
    Object.assign(state, next);
    rewrite("/analisis", addressOf(state), { push });
    period.value = String(state.weeks);
    const key = document.activeElement?.dataset?.focusKey;
    replace(picker, weekPicker(state.monday, (monday) => { store.week = { monday, day: 0 }; apply({ ...state, monday }, true); }));
    replace(tabSlot, tabs(t("Análisis"), TABS.map(([id, label]) => ({ id, label, href: link("/analisis", addressOf({ ...state, tab: id })) })), state.tab));
    if (key) main.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
    const wanted = `${state.monday}/${state.weeks}`;
    if (data && loaded === wanted) return draw();
    // Twice the period: the second half is compared with the first one.
    load((abort) => fetchWeeks(branchId, addDays(state.monday, -7 * (state.weeks * 2 - 1)), state.weeks * 2, abort), (result) => { data = result; loaded = wanted; draw(); }, { quiet: Boolean(data) });
  }

  const sum = (items, key) => items.reduce((total, item) => total + item[key], 0);
  function totalsOf(metricsList) {
    const [worked, cost, unassigned, priced, required, missing, over] = ["hours", "cost", "unassigned", "pricedHours", "required", "missing", "over"].map((key) => sum(metricsList, key));
    const weeksOfPeople = sum(metricsList, "people");
    return { hours: worked, cost, unassigned, over, coverage: required > 0 ? 1 - missing / required : null, average: weeksOfPeople > 0 ? worked / weeksOfPeople : null, costPerHour: priced > 0 ? (cost - unassigned) / priced : null };
  }

  function draw() {
    const all = Array.from({ length: state.weeks * 2 }, (_, i) => buildModel(addDays(state.monday, -7 * (state.weeks * 2 - 1 - i)), data));
    models = all.slice(state.weeks);
    const metrics = models.map(metricsOf);
    const used = models.filter((model) => !model.isEmpty);
    exportButton.disabled = used.length === 0;
    if (used.length === 0) return replace(body, emptyState({ title: t("Este período no tiene turnos"), text: t("Elegí otra semana o generá una: los gráficos aparecen con los primeros turnos guardados."), actions: [jumpToShifts({ branchId, monday: state.monday, signal, onJump: (monday) => apply({ ...state, monday }, true) }), linkButton(t("Abrir el planificador"), link("/planificador", { semana: state.monday }))] }));

    // Weeks without shifts are left out of the averages: they are weeks nobody loaded, not weeks without work.
    const now = totalsOf(metrics.filter((_, i) => !models[i].isEmpty));
    const oldModels = all.slice(0, state.weeks).filter((model) => !model.isEmpty);
    const before = oldModels.length === used.length ? totalsOf(oldModels.map(metricsOf)) : null;
    const unpriced = new Set(used.flatMap((model) => model.placed.map((item) => model.employees.get(item.shift.employee_id)).filter((person) => !person.gone && amountOf(person) === null).map((person) => person.id))).size;
    const baseless = Math.max(...metrics.map((item) => item.baseless));
    const gone = new Set(used.flatMap((model) => model.placed.map((item) => item.shift.employee_id).filter((id) => model.employees.get(id).gone))).size;
    const isAboutCost = state.tab === "resumen" || state.tab === "costo";
    const context = { metrics, used, now, before, unpriced, gone, baseless };

    replace(body,
      isAboutCost && unpriced + gone + baseless > 0 && h("div", { class: "stack-l" }, notice(unpriced + baseless > 0 ? "warn" : "info", h("p", null, `${t("El costo no está completo. {cost_gaps}", { cost_gaps: costGaps({ unpriced, gone, baseless }) })} `, unpriced + baseless > 0 && h("a", { href: "#/equipo" }, t("Completarlo en Equipo")))), h("div")),
      { resumen: overview, costo: cost, productividad: coverage, equipo: team }[state.tab](context));
  }

  const versus = (now, before, write, good) => (before ? { delta: deltaText(now, before, write, good), note: t("que el período anterior") } : {});
  const kpis = {
    cost: ({ now, before, unpriced, gone }) => metric({ label: t("Costo laboral"), value: now.cost > 0 ? moneyWhole(now.cost) : "–", iconName: "money", note: now.cost > 0 ? (now.unassigned > 0 ? t("{money_whole} sin asignar a un turno", { money_whole: moneyWhole(now.unassigned) }) : undefined) : unpriced > 0 ? t("Falta cargar cuánto gana cada persona") : gone > 0 ? t("Hay turnos de gente que ya no está") : t("Lo que se cargó que ganan es 0"), ...(now.cost > 0 && before?.cost > 0 ? versus(now.cost, before.cost, moneyWhole, false) : {}) }),
    hours: ({ now, before, used }) => metric({ label: t("Horas trabajadas"), value: num(now.hours), unit: t("h"), iconName: "clock", note: tn(used.length, "En {n} semana con turnos", "En {n} semanas con turnos"), ...(before ? versus(now.hours, before.hours, hours) : {}) }),
    coverage: ({ now, before }) => metric({ label: t("Cobertura del mínimo"), value: now.coverage === null ? "–" : percent(now.coverage), iconName: "check", note: now.coverage === null ? t("Ningún área tiene mínimo") : undefined, ...(before?.coverage != null && now.coverage !== null ? versus(now.coverage * 100, before.coverage * 100, (value) => t("{value} puntos", { value: num(value) }), true) : {}) }),
    average: ({ now, before }) => metric({ label: t("Horas por persona"), value: num(now.average ?? 0), unit: t("h por semana"), iconName: "user", ...(before ? versus(now.average, before.average, hours) : {}) }),
    over: ({ now, before }) => metric({ label: t("Sobre el contrato"), value: num(now.over), unit: t("h"), iconName: "alert", note: t("Horas por encima del contrato semanal"), ...(before ? versus(now.over, before.over, hours, false) : {}) }),
    rate: ({ now, before }) => metric({ label: t("Costo por hora"), value: now.costPerHour === null ? "–" : moneyCents(now.costPerHour), iconName: "chart", ...(now.costPerHour !== null && before?.costPerHour ? versus(now.costPerHour, before.costPerHour, moneyCents, false) : {}) }),
  };
  const cards = (context, names) => h("div", { class: ["metrics", names.length === 6 && "is-six"] }, names.map((name) => kpis[name](context)));
  const weekPoint = (model, values) => ({ label: `${dayNumber(model.monday)} ${monthShort(model.monday)}`, spoken: t("Semana del {week}", { week: weekLabel(model.monday) }), values });
  const box = (title, content, wide = false) => h("section", { class: ["card", wide && "is-wide"] }, h("h2", null, title), content);
  const last = () => models.findLast((model) => !model.isEmpty);
  const lengthOf = (item) => (item.end - item.start) / 60;
  const spent = (model, items) => items.reduce((total, item) => total + (costOf(model, item) ?? 0), 0);
  const unassignedOf = (model) => [...model.costs.unassigned.values()].reduce((total, amount) => total + amount, 0);

  const costTrend = ({ metrics }) => chart({ caption: t("Costo laboral por semana"), kind: "line", series: [{ name: t("Costo"), tone: "tone-1" }], format: moneyWhole, axis: moneyShort, points: models.map((model, i) => weekPoint(model, [model.isEmpty ? null : metrics[i].cost])) });
  const areaSeries = () => [...data.areas.map((area) => ({ id: area.id, name: area.name, tone: last().styleOf(area.id).tone })), ...(models.some((model) => model.placed.some((item) => !item.areaId)) ? [{ id: null, name: t("Sin área"), tone: "tone-0" }] : [])];
  const hoursByArea = () => { const series = areaSeries(); return chart({ caption: t("Horas por área y semana"), kind: "stack", series, format: hours, axis: num, points: models.map((model) => weekPoint(model, series.map((area) => model.placed.filter((item) => item.areaId === area.id).reduce((total, item) => total + lengthOf(item), 0)))) }); };
  const coverageByDay = ({ used }) => chart({
    caption: t("Cobertura del mínimo por día de la semana"), kind: "group", max: 1, series: [{ name: t("Cubierto"), tone: "tone-1" }], format: percent,
    points: DAYS.map((name, day) => {
      const cells = used.flatMap((model) => data.areas.map((area) => model.coverage.get(area.id)[day]));
      const required = sum(cells, "required");
      return { label: sentence(DAYS_SHORT[day]), spoken: sentence(name), values: [required > 0 ? 1 - sum(cells, "missing") / required : null], note: required > 0 ? t("{hours} sin cubrir de {hours2}", { hours: hours(sum(cells, "missing")), hours2: hours(required) }) : t("No abre o no tiene mínimo") };
    }),
  });
  /** The last week with shifts against the one before it, day by day. */
  function weekVersus() {
    const model = last();
    const previous = buildModel(addDays(model.monday, -7), data);
    const by = (one, day) => (one.isEmpty ? null : spent(one, one.placed.filter((item) => item.day === day)));
    const unassigned = [previous, model].map((one) => (one.isEmpty ? null : unassignedOf(one)));
    return chart({ caption: t("Costo por día, semana del {week} contra la anterior", { week: weekLabel(model.monday) }), kind: "group", format: moneyWhole, axis: moneyShort, series: [{ name: t("Semana del {numeric_date}", { numeric_date: numericDate(previous.monday) }), soft: true }, { name: t("Semana del {numeric_date}", { numeric_date: numericDate(model.monday) }), tone: "tone-1" }], points: [...DAYS.map((name, day) => ({ label: sentence(DAYS_SHORT[day]), spoken: sentence(name), values: [by(previous, day), by(model, day)] })), ...(unassigned.some((amount) => amount > 0) ? [{ label: t("Sin día"), spoken: t("Sueldo fijo de quienes no trabajaron"), values: unassigned }] : [])] });
  }
  /** `rest(model, person)`: what is theirs without being of any shift. */
  function perPerson({ used }, value, text, mark, rest = () => 0) {
    const people = new Map(used.flatMap((model) => [...data.employees, ...model.people]).map((person) => [person.id, person]));
    const total = (person) => used.reduce((all, model) => all + model.placed.filter((item) => item.shift.employee_id === person.id).reduce((some, item) => some + value(model, item), rest(model, person)), 0) / used.length;
    const rows = [...people.values()].map((person) => ({ person, total: total(person) })).sort((a, b) => b.total - a.total);
    return bars(rows.map(({ person, total: amount }) => ({ label: person.name, href: person.gone ? undefined : link("/equipo/persona", { id: person.id }), value: amount, tone: "tone-1", mark: person.gone ? undefined : mark?.(person), over: !person.gone && mark && amount > mark(person) + 0.05, text: text(amount, person) })));
  }
  const hoursPerPerson = (context) => h("div", { class: "stack" }, h("div", { class: "legend" }, h("span", { class: "tone-1" }, h("i"), t("Promedio por semana")), h("span", null, h("b"), t("Contrato"))), perPerson(context, (_, item) => lengthOf(item), (amount, person) => (person.gone ? hours(amount) : t("{hours} de {weekly_hours}", { hours: hours(amount), weekly_hours: num(weeklyHours(person.monthly_hours)) })), (person) => weeklyHours(person.monthly_hours)));

  const overview = (context) => [cards(context, ["cost", "hours", "coverage", "average", "over", "rate"]), h("div", { class: "charts" },
    context.now.cost > 0 && box(t("Costo por semana"), costTrend(context)), box(t("Horas por área"), hoursByArea()),
    data.areas.length > 0 && box(t("Cobertura por día"), coverageByDay(context)), context.now.cost > 0 && box(t("Última semana contra la anterior"), weekVersus()),
    box(t("Horas por persona"), hoursPerPerson(context), true))];

  function cost(context) {
    if (!(context.now.cost > 0)) return context.unpriced === 0 ? emptyState({ title: t("No hay costos para mostrar"), text: context.gone > 0 ? t("Hay turnos de gente que ya no está en la sucursal, y acá no se sabe cuánto gana.") : t("Lo que se cargó que ganan quienes trabajaron es 0.") }) : emptyState({ title: t("Falta cargar cuánto gana cada persona"), text: t("Con el valor hora o el sueldo de cada persona se calcula el costo de cada semana, por área y por día."), actions: [linkButton(t("Ir a Equipo"), "#/equipo", "primary")] });
    // What has no area has its own colour in the chart: together they are the cost of the week.
    const series = [...areaSeries(), ...(context.now.unassigned > 0 ? [{ id: "unassigned", name: t("Sin asignar"), soft: true }] : [])];
    return [cards(context, ["cost", "rate", "hours"]), h("p", { class: "muted" }, ESTIMATE, context.now.unassigned > 0 && ` ${t("Lo que está sin asignar es el sueldo fijo de quienes no tuvieron turnos en una semana.")}`), h("div", { class: "charts" }, box(t("Costo por semana"), costTrend(context)),
      box(t("Costo por área"), chart({ caption: t("Costo por área y semana"), kind: "stack", series, format: moneyWhole, axis: moneyShort, points: models.map((model) => weekPoint(model, series.map((area) => (area.id === "unassigned" ? unassignedOf(model) : spent(model, model.placed.filter((item) => item.areaId === area.id)))))) })),
      box(t("Última semana contra la anterior"), weekVersus(), true),
      box(t("Costo semanal por persona"), perPerson(context, (model, item) => costOf(model, item) ?? 0, (amount, person) => (person.gone ? t("Sin dato") : amountOf(person) === null ? t("Sin cargar") : moneyWhole(amount)), undefined, (model, person) => model.costs.unassigned.get(person.id) ?? 0), true))];
  }

  function coverage(context) {
    const rows = data.areas.map((area) => {
      const cells = context.used.flatMap((model) => model.coverage.get(area.id));
      const [required, missing] = [sum(cells, "required"), sum(cells, "missing")];
      return { area, required, missing, share: required > 0 ? 1 - missing / required : null };
    });
    return [cards(context, ["coverage", "hours", "average"]), h("div", { class: "charts" }, box(t("Cobertura por día"), coverageByDay(context)), box(t("Horas por área"), hoursByArea()),
      box(t("Cobertura por área"), h("table", { class: "mini-table" }, h("thead", null, h("tr", null, h("th", { scope: "col" }, t("Área")), [t("Horas del mínimo"), t("Sin cubrir"), t("Cobertura")].map((text) => h("th", { scope: "col", class: "num" }, text)))),
        h("tbody", null, rows.map(({ area, required, missing, share }) => h("tr", null, h("th", { scope: "row" }, h("a", { href: link("/areas/detalle", { id: area.id }) }, area.name)), h("td", { class: "num" }, hours(required)), h("td", { class: ["num", missing > 0 && "text-bad"] }, hours(missing)), h("td", { class: "num" }, share === null ? t("Sin mínimo") : percent(share)))))), true))];
  }

  const team = (context) => [cards(context, ["average", "over", "hours"]), h("div", { class: "charts" }, box(t("Horas por persona, promedio semanal"), hoursPerPerson(context), true))];

  function exportCsv() {
    const rows = [[t("Semana"), t("Turnos"), t("Personas"), t("Horas"), t("Horas de contrato"), t("Horas sobre el contrato"), t("Horas del mínimo"), t("Horas sin cubrir"), t("Cobertura (%)"), t("Costo"), t("De eso, sin asignar")]];
    for (const model of models.filter((one) => !one.isEmpty)) {
      const item = metricsOf(model);
      rows.push([model.monday, item.shifts, item.people, item.hours, item.contracted, item.over, item.required, item.missing, item.coverage === null ? "" : item.coverage * 100, item.cost, item.unassigned]);
    }
    download(`analisis-${state.monday}-${state.weeks}-semanas.csv`, toCsv(rows));
    toast(t("Planilla descargada."));
  }

  apply(read(params));
  return { onParams: (next) => apply(read(next)) };
}
