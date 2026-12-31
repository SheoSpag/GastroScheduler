// Horas: what the team really worked next to what was planned, and what a manager has to approve or correct.
import { get, patch, post } from "../api.js";
import { styleAreas, NO_AREA } from "../area-style.js";
import { download, toCsv } from "../csv.js";
import { fetchBranch, fetchShifts, sinceMonday } from "../data.js";
import { addDays, dateTimeAt, isIsoDate, lastOfMonth, minutesFrom, mondayOf, monthOf, now, shortDate, timeToMinutes, today } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { createForm, selectField, textField } from "../forms.js";
import { byName, duration, sentence } from "../format.js";
import { breakMinutes } from "../hours.js";
import { inside, number, t, tn } from "../i18n.js";
import { icon } from "../icons.js";
import { link, rewrite } from "../router.js";
import { currentBranch, isOwner, store } from "../store.js";
import { dataTable } from "../table.js";
import { avatar, button, createLoader, emptyState, iconButton, linkButton, monthPicker, notice, pageHead, segmented, status, tabs, toast, weekPicker } from "../ui.js";
import { withoutBranch } from "./common.js";
import { once } from "./portal-account.js";

const LOOK_BACK = 61; // days: what the server gives at a time
const DAY = 1440;
const time = (moment) => moment?.slice(11, 16) ?? "";
const PROOFS = { location: t("Cerca de la sucursal"), network: t("Red del trabajo"), nothing: t("Sin comprobar"), manager: t("La cargó un encargado") };
/** How the arrival was marked, and the leave if it was another way. */
const howMarked = (entry) => (!entry.end_proof || entry.end_proof === entry.start_proof ? PROOFS[entry.start_proof] : t("Entrada: {start}. Salida: {end}", { start: inside(PROOFS[entry.start_proof]), end: inside(PROOFS[entry.end_proof]) }));
const signed = (minutes) => (Math.abs(minutes) < 1 ? t("Igual") : `${minutes > 0 ? "+" : "−"}${duration(Math.abs(minutes))}`);
const counts = (entry) => entry.review !== "rejected" && entry.minutes !== null;
const sum = (items, read) => items.reduce((total, item) => total + read(item), 0);

export function mount(main, { params, signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch(t("Horas"))); return null; }
  const state = { view: "semana", monday: null, month: null, tab: "personas", person: null };
  const tables = { personas: { sort: "name", descending: false, page: 0, size: 25 }, dias: { sort: "when", descending: true, page: 0, size: 25 } };
  let data = null;

  const add = button(t("Agregar horas"), { kind: "primary", iconName: "plus", "data-focus-key": "add", disabled: true, onClick: () => openTimeDialog({ data, branchId, reload }) });
  const save = button(t("Descargar"), { iconName: "download", disabled: true, onClick: exportCsv });
  const tools = h("div", { class: "toolbar" });
  const body = h("div", { class: "stack-l" });
  const load = createLoader(body, { signal, rows: 8 });
  replace(main, pageHead(t("Horas"), { lead: t("Lo que cada persona trabajó de verdad, al lado de lo que estaba planificado."), actions: [save, add] }), tools, body);

  const range = () => (state.view === "mes" ? [`${state.month}-01`, lastOfMonth(state.month)] : [state.monday, addDays(state.monday, 6)]);
  const read = async (abort) => {
    const [from, to] = range();
    const [branch, shifts, period, recent] = await Promise.all([
      fetchBranch(branchId, abort, { since: sinceMonday() }), fetchShifts(branchId, from, to, abort), get(`/branch/${branchId}/time?from=${from}&to=${to}`, { signal: abort }), get(`/branch/${branchId}/time?from=${addDays(today(), -LOOK_BACK)}&to=${today()}&open_only=true`, { signal: abort }),
    ]);
    const waiting = new Map([...recent.entries, ...period.entries].filter((entry) => entry.review === "pending" && !entry.is_running).map((entry) => [entry.id, entry]));
    return { ...branch, shifts, ...period, open: [...waiting.values()].sort((a, b) => a.started_at.localeCompare(b.started_at)), running: recent.entries.filter((entry) => entry.is_running), people: new Map([...branch.employees, ...branch.former].map((person) => [person.id, person])), styles: styleAreas(branch.areas), roleOf: new Map(branch.roles.map((role) => [role.id, role])) };
  };
  const reload = (quiet = true) => load(read, (next) => { data = next; draw(); }, { quiet });

  const addressOf = (next) => ({ sucursal: isOwner() && store.branches.length > 1 ? branchId : null, vista: next.view === "mes" ? "mes" : null, semana: next.view === "mes" || next.monday === mondayOf(today()) ? null : next.monday, mes: next.view !== "mes" || next.month === monthOf(today()) ? null : next.month, ver: next.tab === "personas" ? null : next.tab, persona: next.person });
  const go = (change) => { const next = { ...state, ...change }; rewrite("/horas", addressOf(next), { push: true }); apply(addressOf(next)); };

  function apply(next) {
    const before = data && range().join();
    const view = next.vista === "mes" ? "mes" : "semana";
    Object.assign(state, { view, monday: isIsoDate(next.semana) ? mondayOf(next.semana) : mondayOf(today()), month: isIsoDate(`${next.mes}-01`) ? next.mes : monthOf(today()), tab: next.ver === "dias" ? "dias" : "personas", person: Number(next.persona) || null });
    rewrite("/horas", addressOf(state));
    const key = document.activeElement?.dataset?.focusKey;
    replace(tools, segmented(t("Período"), [{ id: "semana", label: t("Semana") }, { id: "mes", label: t("Mes") }], view, (id) => go({ view: id })),
      view === "mes" ? monthPicker(state.month, (month) => go({ month })) : weekPicker(state.monday, (monday) => go({ monday })));
    if (key && document.activeElement === document.body) main.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
    if (!data || before !== range().join()) reload(Boolean(data)); else draw();
  }

  const nameOf = (id) => data.people.get(id)?.name ?? t("Ya no está en la sucursal");
  const toneOf = (id) => (data.styles.get(data.roleOf.get(Math.min(...(data.people.get(id)?.role_ids ?? [])))?.area_id) ?? NO_AREA).tone;
  const who = (id, href) => h("span", { class: "person" }, avatar(nameOf(id), toneOf(id), "s"), href ? h("a", { class: "row-link", href }, nameOf(id)) : h("span", null, nameOf(id)));

  function draw() {
    add.disabled = data.employees.length === 0;
    const some = data.entries.length + data.missed.length > 0;
    save.disabled = !some;
    const off = !currentBranch().clock_enabled;
    if (off && !some && data.open.length === 0) {
      return replace(body, emptyState({ title: t("Tu equipo todavía no marca sus horas"), text: t("Activá el fichaje y cada persona marca desde su teléfono cuándo entra, cuándo descansa y cuándo sale. Solo funciona si está en la sucursal."), actions: [linkButton(t("Activar el fichaje"), link("/ajustes", { seccion: "fichaje" }), "primary")] }));
    }
    replace(body,
      off && notice("info", h("p", null, t("El fichaje está apagado: el equipo no puede marcar, pero podés cargar las horas a mano."), " ", h("a", { href: link("/ajustes", { seccion: "fichaje" }) }, t("Cambiarlo en Ajustes")))),
      data.open.length > 0 && waitingCard(), data.running.length > 0 && runningCard(),
      h("div", null, tabs(t("Horas"), [{ id: "personas", label: t("Por persona"), href: link("/horas", addressOf({ ...state, tab: "personas", person: null })) }, { id: "dias", label: t("Día por día"), href: link("/horas", addressOf({ ...state, tab: "dias" })) }], state.tab),
        state.tab === "dias" ? daysTable() : peopleTable()));
  }

  /** Forgotten ones have no end: somebody has to say it before they can be approved. */
  function waitingCard() {
    const review = async (entry, value) => { await patch(`/time/${entry.id}`, { version: entry.version, review: value }); };
    return h("section", { class: "card" }, h("h2", null, tn(data.open.length, "1 fichada espera tu aprobación", "{n} fichadas esperan tu aprobación")),
      h("ul", { class: "plain-list" }, data.open.map((entry) => {
        const approve = button(t("Aprobar"), { kind: "primary", "data-focus-key": `ok-${entry.id}`, "aria-label": t("Aprobar la fichada de {name}", { name: nameOf(entry.employee_id) }), onClick: () => once(approve, async () => { await review(entry, "fine"); toast(t("Horas aprobadas.")); await reload(); }) });
        return h("li", { class: "line is-loose" }, h("div", { class: "grow" }, h("strong", null, nameOf(entry.employee_id)), h("span", { class: "cell-sub" }, `${shortDate(entry.date)}, ${time(entry.started_at)} – ${time(entry.ended_at) || "…"}`, entry.minutes !== null && `, ${duration(entry.minutes)}`), h("span", { class: "cell-sub" }, whyWaiting(entry))),
          h("div", { class: "actions" }, entry.ended_at ? approve : button(t("Completar"), { kind: "primary", "data-focus-key": `ok-${entry.id}`, onClick: () => openTimeDialog({ data, branchId, entry, reload }) }),
            entry.ended_at && button(t("Corregir"), { "aria-label": t("Corregir la fichada de {name}", { name: nameOf(entry.employee_id) }), onClick: () => openTimeDialog({ data, branchId, entry, reload }) }),
            button(t("No aprobar"), { kind: "quiet-danger", "aria-label": t("No aprobar la fichada de {name}", { name: nameOf(entry.employee_id) }), onClick: async () => {
              const done = await confirmDialog({ title: t("¿No aprobar esta fichada?"), message: t("{name}, {date}. No suma horas, y esa persona recibe un aviso.", { name: nameOf(entry.employee_id), date: shortDate(entry.date) }), confirmLabel: t("No aprobar"), danger: true, action: () => review(entry, "rejected"), onStale: () => reload() });
              if (done) { toast(t("Listo, no suma horas.")); reload(); }
            } })));
      })), data.waiting > data.open.length && h("p", { class: "muted small" }, t("Hay otras de hace más de dos meses: elegí el mes para verlas.")));
  }

  /** The same as the server looks at: 12 hours in all, or 3 after the end of the shift. */
  const isLate = (entry) => minutesFrom(entry.date, entry.ended_at) - minutesFrom(entry.date, entry.started_at) > 12 * 60 || (entry.planned_end && minutesFrom(entry.date, entry.ended_at) - minutesFrom(entry.date, entry.planned_end) > 3 * 60);
  const whyWaiting = (entry) => {
    if (!entry.ended_at) return t("No marcó la salida.");
    const reasons = [entry.start_proof === "nothing" && t("La entrada, sin comprobar que estaba en la sucursal"), entry.end_proof === "nothing" && t("la salida, sin comprobar"), !entry.planned_start && t("a esa hora no tenía un turno publicado")].filter(Boolean).map((reason) => `${sentence(reason)}.`);
    if (isLate(entry)) reasons.push(t("Marcó la salida mucho después de lo previsto. Fijate si la hora está bien."));
    return reasons.join(" ") || t("Hay que revisarla.");
  };
  /** The shift of that day, also when they arrived so early that it was not of that one. */
  const plannedFor = (entry) => (entry.planned_start ? [entry.planned_start, entry.planned_end] : data.shifts.filter((shift) => shift.employee_id === entry.employee_id && shift.date === entry.date).map((shift) => [shift.start_date_time, shift.end_date_time])[0]);
  const stateOf = (entry) => (entry.is_running ? ["info", t("Trabajando"), "clock"] : entry.review === "pending" ? ["warn", t("Por aprobar"), "clock"] : entry.review === "rejected" ? ["plain", t("No aprobada"), "close"] : entry.missing_break ? ["warn", t("Le faltó pausa"), "alert"] : ["good", t("Bien"), "check"]);

  function runningCard() {
    return h("section", { class: "card" }, h("h2", null, t("Trabajando ahora")), h("ul", { class: "now-list" }, data.running.map((entry) => {
      const pause = entry.breaks.at(-1);
      const rests = pause && !pause.ended_at;
      return h("li", null, who(entry.employee_id), h("span", { class: "muted" }, rests ? t("en pausa desde las {from}", { from: time(pause.started_at) }) : t("desde las {from}", { from: time(entry.started_at) })));
    })));
  }

  /** What was planned until now, without the breaks, to compare it with what was worked. */
  function plannedOf(id) {
    const date = today();
    const limit = now().minutes;
    return sum(data.shifts.filter((shift) => shift.employee_id === id && minutesFrom(date, shift.end_date_time) <= limit), (shift) => {
      const minutes = minutesFrom(shift.date, shift.end_date_time) - minutesFrom(shift.date, shift.start_date_time);
      return minutes - breakMinutes(minutes, data.people.get(id));
    });
  }

  const summaries = () => [...new Set([...data.employees.map((person) => person.id), ...data.entries.map((entry) => entry.employee_id), ...data.missed.map((item) => item.employee_id)])].map((id) => {
    const own = data.entries.filter((entry) => entry.employee_id === id && counts(entry));
    const missed = data.missed.filter((item) => item.employee_id === id);
    const worked = sum(own, (entry) => entry.minutes);
    const planned = plannedOf(id);
    return { id, planned, worked, difference: worked - planned, sick: sum(missed.filter((item) => item.lock_reason === "sick"), (item) => item.minutes), pending: own.filter((entry) => entry.review === "pending").length };
  }).filter((row) => row.planned + row.worked + row.sick > 0);

  function peopleTable() {
    const rows = summaries();
    if (rows.length === 0) return emptyState({ title: t("No hay horas en este período"), text: t("Aparecen cuando el equipo marca, o cuando las cargás vos.") });
    const cell = (minutes) => (minutes === 0 ? h("span", { class: "muted" }, "–") : duration(minutes));
    return h("div", { class: "stack" }, dataTable({ caption: t("Horas por persona"), state: tables.personas, count: (n) => tn(n, "{n} persona", "{n} personas"), rows, columns: [
      { key: "name", label: t("Persona"), header: true, sort: (row) => nameOf(row.id), cell: (row) => who(row.id, link("/horas", addressOf({ ...state, tab: "dias", person: row.id }))) },
      { key: "planned", label: t("Planificadas"), num: true, sort: (row) => row.planned, cell: (row) => cell(row.planned) },
      { key: "worked", label: t("Trabajadas"), num: true, sort: (row) => row.worked, cell: (row) => h("strong", null, cell(row.worked)) },
      { key: "difference", label: t("Diferencia"), num: true, sort: (row) => row.difference, cell: (row) => h("span", { class: Math.abs(row.difference) >= 30 ? "text-warn" : "muted" }, signed(row.difference)) },
      { key: "sick", label: t("Enfermedad"), num: true, sort: (row) => row.sick, cell: (row) => cell(row.sick) },
      { key: "pending", label: t("Por aprobar"), num: true, extra: true, sort: (row) => row.pending, cell: (row) => (row.pending > 0 ? number(row.pending) : h("span", { class: "muted" }, "–")) },
    ] }), h("p", { class: "muted small" }, t("Lo planificado y lo trabajado van sin las pausas. Lo planificado cuenta los turnos que ya terminaron, y lo trabajado incluye lo que falta aprobar."), rows.some((row) => row.sick > 0) && ` ${t("La enfermedad cuenta los turnos publicados de esos días, con la pausa si se paga.")}`));
  }

  function daysTable() {
    const people = [...new Set([...data.entries, ...data.missed].map((item) => item.employee_id))].map((id) => ({ id, name: nameOf(id) })).sort(byName);
    if (state.person && !people.some((person) => person.id === state.person) && data.people.has(state.person)) people.push({ id: state.person, name: nameOf(state.person) });
    const pick = h("select", { "aria-label": t("Elegir persona"), class: state.person && "is-set", data: { focusKey: "person" }, on: { change: () => go({ person: Number(pick.value) || null }) } }, h("option", { value: "" }, t("Todas las personas")), people.map((person) => h("option", { value: person.id, selected: person.id === state.person }, person.name)));
    const own = (item) => !state.person || item.employee_id === state.person;
    const rows = [...data.entries.filter(own).map((entry) => ({ id: entry.employee_id, when: entry.started_at, date: entry.date, entry })), ...data.missed.filter(own).map((item) => ({ id: item.employee_id, when: item.date, date: item.date, item }))];
    return h("div", null, h("div", { class: "toolbar" }, pick), rows.length === 0 ? emptyState({ title: t("No hay horas en este período"), text: t("Aparecen cuando el equipo marca, o cuando las cargás vos.") })
      : dataTable({ caption: t("Horas día por día"), state: tables.dias, count: (n) => tn(n, "{n} día", "{n} días"), rows, columns: [
        { key: "name", label: t("Persona"), header: true, sort: (row) => nameOf(row.id), cell: (row) => who(row.id) },
        { key: "when", label: t("Día"), sort: (row) => row.when, cell: (row) => shortDate(row.date) },
        { key: "planned", label: t("Planificado"), extra: true, cell: ({ entry }) => (entry && plannedFor(entry) ? plannedFor(entry).map(time).join(" – ") : h("span", { class: "muted" }, entry ? t("Sin turno") : "–")) },
        { key: "real", label: t("Trabajado"), cell: ({ entry, item }) => (entry ? h("span", null, `${time(entry.started_at)} – ${time(entry.ended_at) || "…"}`, entry.break_minutes > 0 && h("span", { class: "cell-sub" }, t("{rested} de pausa", { rested: duration(entry.break_minutes) })), entry.missing_break && entry.review === "pending" && h("span", { class: "cell-sub text-warn" }, t("Le faltó pausa"))) : item.lock_reason === "sick" ? t("Enfermedad") : t("No vino")) },
        { key: "minutes", label: t("Horas"), num: true, sort: ({ entry, item }) => entry?.minutes ?? item?.minutes ?? 0, cell: ({ entry, item }) => (item ? h("span", { class: "muted" }, duration(item.minutes)) : entry.minutes === null ? "–" : h("strong", { class: entry.review === "rejected" && "is-struck" }, duration(entry.minutes))) },
        { key: "state", label: t("Estado"), cell: ({ entry }) => entry && h("span", null, status(...stateOf(entry)), h("span", { class: "cell-sub" }, howMarked(entry)), entry.note && h("span", { class: "cell-sub" }, entry.note)) },
        { key: "edit", label: t("Acciones"), hidden: true, className: "row-actions", cell: ({ id, entry }) => entry && iconButton(t("Corregir las horas de {name}, {date}", { name: nameOf(id), date: shortDate(entry.date) }), "edit", () => openTimeDialog({ data, branchId, entry, reload }), { "data-focus-key": `edit-${entry.id}` }) },
      ] }));
  }

  function exportCsv() {
    const [from, to] = range();
    const rows = [[t("Fecha"), t("Persona"), t("Entrada planificada"), t("Salida planificada"), t("Entrada"), t("Salida"), t("Pausa (min)"), t("Horas"), t("Tipo"), t("Estado"), t("Cómo se marcó"), t("Nota")]];
    const all = [...data.entries.map((entry) => ({ order: entry.started_at, entry })), ...data.missed.map((item) => ({ order: item.date, item }))].sort((a, b) => a.order.localeCompare(b.order));
    for (const { entry, item } of all) {
      rows.push(entry ? [entry.date, nameOf(entry.employee_id), ...(plannedFor(entry) ?? [null, null]).map(time), time(entry.started_at), time(entry.ended_at), entry.break_minutes, counts(entry) ? entry.minutes / 60 : "", t("Trabajo"), entry.review === "pending" && entry.missing_break ? `${t("Por aprobar")}. ${t("Le faltó pausa")}` : stateOf(entry)[1], howMarked(entry), entry.note ?? ""]
        : [item.date, nameOf(item.employee_id), "", "", "", "", "", item.minutes / 60, item.lock_reason === "sick" ? t("Enfermedad") : t("No vino"), "", "", ""]);
    }
    download(`${t("horas")}-${from}-${to}.csv`, toCsv(rows));
    toast(t("Planilla descargada. Tiene datos personales: guardala en un lugar seguro."));
  }

  apply(params);
  return { onParams: apply };
}

/** Writing hours by hand, or correcting those that somebody marked. */
function openTimeDialog({ data, branchId, entry, reload }) {
  const people = data.employees.map((person) => ({ value: person.id, label: person.name }));
  const person = selectField({ name: "employee_id", label: t("Persona"), options: [{ value: "", label: t("Elegí una persona") }, ...people], value: "" });
  const date = textField({ name: "date", label: t("Día"), type: "date", value: entry ? entry.started_at.slice(0, 10) : today(), max: today() });
  const from = textField({ name: "started_at", label: t("Entrada"), type: "time", value: time(entry?.started_at) });
  const to = textField({ name: "ended_at", label: t("Salida"), type: "time", value: time(entry?.ended_at), optional: entry?.is_running });
  const note = textField({ name: "note", label: t("Nota"), optional: true, value: entry?.note ?? "", maxlength: 500, hint: t("Esa persona no la ve en la app, pero tiene derecho a pedir una copia.") });

  const finished = (entry?.breaks ?? []).filter((item) => item.ended_at);
  const list = h("div", { class: "stack" });
  let rows = [];
  const addRow = (start = "", end = "") => {
    const a = h("input", { type: "time", value: start, "aria-label": t("Empieza la pausa") });
    const b = h("input", { type: "time", value: end, "aria-label": t("Termina la pausa") });
    const row = { a, b, el: h("div", { class: "peak-times" }, a, h("span", null, t("a")), b, iconButton(t("Quitar la pausa"), "trash", () => { rows = rows.filter((item) => item !== row); row.el.remove(); more.focus(); })) };
    rows.push(row);
    list.append(row.el);
    return row;
  };
  const more = button(t("Agregar una pausa"), { iconName: "plus", onClick: () => addRow().a.focus() });
  for (const item of finished) addRow(time(item.started_at), time(item.ended_at));
  const breakError = h("p", { class: "field-error", hidden: true });
  // Whoever is resting now ends that break on their own.
  const isResting = finished.length < (entry?.breaks.length ?? 0);
  const breaks = { name: "breaks", el: h("fieldset", { class: "field choices", hidden: isResting }, h("legend", null, t("Pausas")), list, breakError, h("div", null, more)), get input() { return rows.find((row) => !row.a.value || !row.b.value)?.a ?? more; },
    get value() { return rows.map(({ a, b }) => [a.value, b.value]); }, set value(next) { rows = []; list.replaceChildren(); for (const [a, b] of next ?? []) addRow(a, b); },
    setError(message) { breakError.hidden = !message; replace(breakError, message && [icon("alert", 16), h("span", null, message)]); } };

  /** Hours of the clock after `start`: what is before it, is of the next day. */
  const after = (start, text) => { const minutes = timeToMinutes(text); return minutes < start ? minutes + DAY : minutes; };
  const bodyOf = (values) => {
    const start = timeToMinutes(values.started_at);
    const end = values.ended_at ? after(start, values.ended_at) : null;
    return {
      started_at: dateTimeAt(values.date, start), ended_at: end === null ? null : dateTimeAt(values.date, end),
      breaks: values.breaks.map(([a, b]) => { const first = after(start, a); return { started_at: dateTimeAt(values.date, first), ended_at: dateTimeAt(values.date, after(first, b)) }; }).sort((a, b) => a.started_at.localeCompare(b.started_at)),
      note: values.note.trim() || null,
    };
  };

  const form = createForm({
    fields: [...(entry ? [] : [person]), date, from, to, breaks, note], foot: "dialog-foot", submitLabel: entry ? t("Guardar") : t("Agregar horas"),
    onStale: (error) => { dialog.close({ force: true }); toast(error.message, "bad"); reload(); },
    layout: [entry && h("p", null, h("strong", null, data.people.get(entry.employee_id)?.name), entry.planned_start && h("span", { class: "cell-sub" }, t("Turno de {from} a {to}", { from: time(entry.planned_start), to: time(entry.planned_end) }))), !entry && person.el, date.el, h("div", { class: "field-row" }, from.el, to.el), breaks.el, note.el,
      h("p", { class: "muted small" }, entry ? t("Si cambiás la hora, esa persona recibe un aviso.") : t("Esa persona recibe un aviso y las ve en su app."))],
    validate: (values) => ({
      employee_id: entry || values.employee_id ? null : t("Elegí una persona."), date: isIsoDate(values.date) ? null : t("Elegí el día."),
      started_at: values.started_at ? null : t("Escribí la hora de entrada."), ended_at: values.ended_at || entry?.is_running ? (values.ended_at && values.ended_at === values.started_at ? t("Tiene que ser distinta de la entrada.") : null) : t("Escribí la hora de salida."),
      breaks: values.breaks.some(([a, b]) => !a || !b) ? t("Completá las dos horas de cada pausa.") : null,
    }),
    async onSubmit(values) {
      const next = bodyOf(values);
      if (entry) {
        const same = (a, b) => (a ?? "").slice(0, 16) === (b ?? "").slice(0, 16);
        const sameBreaks = finished.length === next.breaks.length && finished.every((item, i) => same(item.started_at, next.breaks[i].started_at) && same(item.ended_at, next.breaks[i].ended_at));
        await patch(`/time/${entry.id}`, { version: entry.version, ...(same(entry.started_at, next.started_at) ? {} : { started_at: next.started_at }), ...(next.ended_at === null || same(entry.ended_at, next.ended_at) ? {} : { ended_at: next.ended_at }), ...(sameBreaks || isResting ? {} : { breaks: next.breaks }), ...(next.note === (entry.note ?? null) ? {} : { note: next.note }) });
      } else await post(`/branch/${branchId}/time`, { ...next, employee_id: Number(values.employee_id) });
      dialog.close({ force: true });
      toast(entry ? t("Horas guardadas.") : t("Horas agregadas."));
      reload();
    },
  });
  const dialog = openDialog({ title: entry ? t("Corregir las horas") : t("Agregar horas"), body: form.el, isDirty: form.isDirty, isBusy: () => form.busy, focus: () => (entry ? (entry.ended_at ? from.input : to.input) : person.input) });
}
