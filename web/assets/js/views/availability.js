// Disponibilidad: el mes de cada persona, con sus ausencias confirmadas y los días en que ya tiene turno.
import { NO_AREA, styleAreas } from "../area-style.js";
import { fetchBranch, fetchShifts } from "../data.js";
import { DAYS_SHORT, addDays, dayNumber, fullDate, isIsoDate, lastOfMonth, monthLabel, monthOf, today, weekday } from "../dates.js";
import { h, replace } from "../dom.js";
import { byName, fold, plural } from "../format.js";
import { icon } from "../icons.js";
import { link, rewrite } from "../router.js";
import { isOwner, store } from "../store.js";
import { dataTable } from "../table.js";
import { avatar, button, createLoader, emptyState, iconButton, linkButton, monthPicker, pageHead, status, tabs, toast } from "../ui.js";
import { withoutBranch } from "./common.js";
import { fetchRequests, requestsView } from "./requests.js";
import { openLockDialog } from "./shift-dialog.js";
import { freeRange, openAbsenceDialog, rangeText, rangesOf } from "./team-dialogs.js";
import { LOCK_TEXT, lockText } from "./week-parts.js";

export function mount(main, { params, signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch("Disponibilidad")); return null; }

  const state = { month: null, tab: "calendario", area: null, query: "", reason: "", when: "proximas" };
  const table = { sort: "from", descending: false, page: 0, size: 25 };
  let data = null;
  let loaded = {};
  /** The list also shows old absences; the calendar only needs its month. */
  const since = () => (state.tab === "ausencias" ? "2000-01-01" : `${state.month}-01`);

  const add = button("Cargar ausencia", { kind: "primary", iconName: "plus", "data-focus-key": "add", disabled: true, onClick: () => openAbsenceDialog({ people: data.employees, branchId, reload }) });
  const search = h("input", { type: "search", placeholder: "Buscar persona", "aria-label": "Buscar persona", autocomplete: "off", on: { input: () => { state.query = search.value; table.page = 0; drawBody(); } } });
  const tabSlot = h("div");
  const picker = h("div");
  const areaPick = h("select", { "aria-label": "Filtrar por área", on: { change: () => { state.area = Number(areaPick.value) || null; table.page = 0; drawBody(); } } });
  const reasonPick = h("select", { "aria-label": "Filtrar por motivo", on: { change: () => { state.reason = reasonPick.value; table.page = 0; reasonPick.classList.toggle("is-set", Boolean(state.reason)); drawBody(); } } }, h("option", { value: "" }, "Todos los motivos"), Object.entries(LOCK_TEXT).map(([id, text]) => h("option", { value: id }, text)));
  const whenPick = h("select", { "aria-label": "Filtrar por fecha", on: { change: () => { state.when = whenPick.value; table.page = 0; table.descending = state.when === "pasadas"; drawBody(); } } }, [["proximas", "De hoy en adelante"], ["pasadas", "Anteriores"], ["", "Todas"]].map(([id, text]) => h("option", { value: id }, text)));
  const tools = h("div", { class: "toolbar" }, picker, h("div", { class: "search-box" }, icon("search", 18), search), areaPick, reasonPick, whenPick);
  const body = h("div");
  const load = createLoader(body, { signal, rows: 9 });
  replace(main, pageHead("Disponibilidad", { lead: "Una ausencia cargada acá es un día confirmado: esa persona no recibe turnos, ni a mano ni al generar. El resto de los días está disponible.", actions: [add] }), tabSlot, tools, body);

  const fetchMonth = async (abort) => {
    const from = `${state.month}-01`;
    const [branch, shifts, requests] = await Promise.all([fetchBranch(branchId, abort, { since: since() }), fetchShifts(branchId, from, lastOfMonth(state.month), abort), fetchRequests(branchId, abort)]);
    // Those on the days that somebody asks for may be in another month.
    const asked = requests.filter((item) => item.status === "pending");
    const [first, last] = [asked.map((item) => item.first_date).sort()[0], asked.map((item) => item.last_date).sort().at(-1)];
    const affected = asked.length > 0 ? await fetchShifts(branchId, first, last, abort) : [];
    return { ...branch, shifts, requests, affected, styles: styleAreas(branch.areas), roleOf: new Map(branch.roles.map((role) => [role.id, role])) };
  };
  const reload = (quiet = true) => { const asked = { month: state.month, since: since() }; return load(fetchMonth, (next) => { data = next; loaded = asked; draw(); }, { quiet }); };

  const addressOf = (next) => ({ sucursal: isOwner() && store.branches.length > 1 ? branchId : null, mes: next.month === monthOf(today()) ? null : next.month, ver: next.tab === "calendario" ? null : next.tab });

  function apply(next) {
    state.month = isIsoDate(`${next.mes}-01`) ? next.mes : monthOf(today());
    state.tab = ["ausencias", "pedidos"].includes(next.ver) ? next.ver : "calendario";
    rewrite("/disponibilidad", addressOf(state));
    const key = document.activeElement?.dataset?.focusKey;
    replace(picker, monthPicker(state.month, (month) => { rewrite("/disponibilidad", addressOf({ ...state, month }), { push: true }); apply({ mes: month }); }));
    if (key && document.activeElement === document.body) main.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus();
    const ready = data && loaded.month === state.month;
    if (ready) draw();
    if (!ready || loaded.since > since()) reload(Boolean(data));
  }

  function draw() {
    add.disabled = data.employees.length === 0;
    const calendar = state.tab === "calendario";
    picker.hidden = !calendar;
    reasonPick.hidden = whenPick.hidden = calendar;
    tools.hidden = data.employees.length === 0 || state.tab === "pedidos";
    const pending = data.requests.filter((item) => item.status === "pending").length;
    const upcoming = data.employees.reduce((sum, person) => sum + rangesOf(data.locks.filter((lock) => lock.employee_id === person.id && lock.locked_date >= today())).length, 0);
    replace(tabSlot, tabs("Disponibilidad", [{ id: "calendario", label: "Calendario", href: link("/disponibilidad", addressOf({ ...state, tab: "calendario" })) }, { id: "ausencias", label: "Ausencias", count: upcoming, href: link("/disponibilidad", addressOf({ ...state, tab: "ausencias" })) },
      { id: "pedidos", label: "Pedidos", count: pending, href: link("/disponibilidad", addressOf({ ...state, tab: "pedidos" })) }], state.tab));
    replace(areaPick, h("option", { value: "" }, "Todas las áreas"), data.areas.map((area) => h("option", { value: area.id, selected: area.id === state.area }, area.name)));
    drawBody();
  }

  const shownPeople = () => {
    const wanted = fold(state.query.trim());
    return [...data.employees].sort(byName).filter((person) => (!wanted || fold(person.name).includes(wanted)) && (!state.area || person.role_ids.some((id) => data.roleOf.get(id)?.area_id === state.area)));
  };
  const toneOf = (person) => (data.styles.get(data.roleOf.get(Math.min(...person.role_ids))?.area_id) ?? NO_AREA).tone;

  function drawBody() {
    if (!data) return;
    areaPick.classList.toggle("is-set", Boolean(state.area));
    if (state.tab === "pedidos") {
      const byId = new Map([...data.employees, ...data.former].map((person) => [person.id, person]));
      return replace(body, requestsView({ requests: data.requests, reload, toneOf: (id) => (byId.has(id) ? toneOf(byId.get(id)) : "tone-0"), shiftsOn: (request) => data.affected.filter((shift) => shift.employee_id === request.employee.id && shift.date >= request.first_date && shift.date <= request.last_date) }));
    }
    if (data.employees.length === 0) return replace(body, emptyState({ title: "Todavía no hay nadie en el equipo", text: "Cuando sumes personas vas a poder cargar sus vacaciones, licencias y francos.", actions: [linkButton("Ir a Equipo", "#/equipo", "primary")] }));
    const people = shownPeople();
    if (people.length === 0) return replace(body, emptyState({ title: "Nadie coincide con los filtros", actions: [button("Quitar los filtros", { onClick: () => { search.value = state.query = ""; state.area = null; draw(); search.focus(); } })] }));
    const scroll = body.querySelector(".avail-scroll")?.scrollLeft ?? 0;
    const key = document.activeElement?.dataset?.focusKey;
    replace(body, state.tab === "calendario" ? calendarOf(people) : absencesOf(people));
    const grid = body.querySelector(".avail-scroll");
    if (grid) grid.scrollLeft = scroll;
    if (key && document.activeElement === document.body) main.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function calendarOf(people) {
    const days = [];
    for (let day = `${state.month}-01`; day <= lastOfMonth(state.month); day = addDays(day, 1)) days.push(day);
    const locks = new Map(data.locks.map((lock) => [`${lock.employee_id}/${lock.locked_date}`, lock]));
    const shifts = new Map(data.shifts.map((shift) => [`${shift.employee_id}/${shift.date}`, shift]));
    const classOf = (day) => [weekday(day) > 4 && "is-weekend", weekday(day) === 0 && "is-monday", day === today() && "is-today"];
    const context = { reload, model: { monday: null } };

    const cell = (person, day) => {
      const lock = locks.get(`${person.id}/${day}`);
      const shift = shifts.get(`${person.id}/${day}`);
      const same = (other) => other && other.lock_reason === lock?.lock_reason;
      const ends = lock && [(!same(locks.get(`${person.id}/${addDays(day, -1)}`)) || dayNumber(day) === 1) && "from", (!same(locks.get(`${person.id}/${addDays(day, 1)}`)) || day === days.at(-1)) && "to"];
      const spoken = `${person.name}, ${fullDate(day)}: ${lock ? lockText(lock.lock_reason) : "disponible"}${shift ? `, con turno de ${shift.start_date_time.slice(11, 16)} a ${shift.end_date_time.slice(11, 16)}` : ""}`;
      return h("td", { class: [...classOf(day), lock && `is-off off-${lock.lock_reason ?? "none"}`, ...(ends || []), shift && "has-shift"] },
        h("button", { type: "button", tabIndex: -1, data: { focusKey: `d-${person.id}-${day}` }, title: `${spoken}${lock?.note ? `. ${lock.note}` : ""}`, "aria-label": `${spoken}. ${lock ? "Ver" : "Bloquear"}`, on: { click: () => (lock ? openLockDialog(context, lock, person) : openAbsenceDialog({ people: data.employees, person, branchId, reload, from: day })) } }, icon(lock ? lock.lock_reason ?? "lock" : "plus", 15)));
    };

    const grid = h("table", { class: "avail", role: "grid", "aria-label": `Disponibilidad de ${monthLabel(state.month)}` },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, plural(people.length, "persona", "personas")), days.map((day) => h("th", { scope: "col", class: classOf(day), "aria-label": fullDate(day) }, DAYS_SHORT[weekday(day)].slice(0, 2), h("strong", null, dayNumber(day)))))),
      h("tbody", null, people.map((person) => h("tr", null, h("th", { scope: "row" }, h("span", { class: "person" }, avatar(person.name, toneOf(person), "s"), h("a", { class: "row-link clip", href: link("/equipo/persona", { id: person.id, ver: "ausencias" }) }, person.name))), days.map((day) => cell(person, day))))),
      h("tfoot", null, h("tr", null, h("th", { scope: "row" }, "Disponibles"), days.map((day) => h("td", { class: classOf(day) }, people.filter((person) => !locks.has(`${person.id}/${day}`)).length)))));
    arrows(grid);
    return h("div", null, h("div", { class: "avail-scroll" }, grid),
      h("div", { class: "avail-key" }, Object.entries(LOCK_TEXT).map(([id, text]) => h("span", { class: `off-${id}` }, h("i", null, icon(id, 14)), text)), h("span", null, h("i", { class: "dot" }), "Tiene turno ese día"), h("span", null, "Elegí un día libre para cargar una ausencia, o uno bloqueado para cambiarlo.")));
  }

  /** One tab stop for the whole month; the arrows move through it. */
  function arrows(grid) {
    const rows = [...grid.tBodies[0].rows].map((row) => [...row.querySelectorAll("button")]);
    const start = Math.max(0, rows[0].findIndex((item) => item.dataset.focusKey.endsWith(today())));
    let stop = rows[0][start];
    stop.tabIndex = 0;
    grid.addEventListener("focusin", (event) => { const item = event.target.closest("button"); if (item) { stop.tabIndex = -1; stop = item; stop.tabIndex = 0; } });
    grid.addEventListener("keydown", (event) => {
      const r = rows.findIndex((row) => row.includes(event.target));
      if (r < 0) return;
      const c = rows[r].indexOf(event.target);
      const target = { ArrowRight: rows[r][c + 1], ArrowLeft: rows[r][c - 1], ArrowDown: rows[r + 1]?.[c], ArrowUp: rows[r - 1]?.[c], Home: rows[r][0], End: rows[r].at(-1) };
      if (!(event.key in target)) return;
      event.preventDefault();
      target[event.key]?.focus();
    });
  }

  function absencesOf(people) {
    const rows = people.flatMap((person) => rangesOf(data.locks.filter((lock) => lock.employee_id === person.id)).map((range) => ({ person, range })))
      .filter(({ range }) => (!state.reason || range.reason === state.reason) && (state.when === "" || (state.when === "proximas") === (range.to >= today())));
    if (rows.length === 0) return emptyState({ title: data.locks.length === 0 ? "Todavía no hay ausencias cargadas" : "No hay ausencias con estos filtros", text: "Cargá vacaciones, licencias por enfermedad o un franco pedido para que esos días no reciban turnos.", actions: [button("Cargar ausencia", { onClick: () => add.click() })] });
    const stage = (range) => (range.to < today() ? ["plain", "Terminada"] : range.from <= today() ? ["info", "En curso"] : ["plain", "Próxima"]);
    return dataTable({ caption: "Ausencias", state: table, one: "ausencia", many: "ausencias", rows, columns: [
      { key: "name", label: "Persona", header: true, sort: ({ person }) => person.name, cell: ({ person }) => h("span", { class: "person" }, avatar(person.name, toneOf(person), "s"), h("a", { class: "row-link", href: link("/equipo/persona", { id: person.id, ver: "ausencias" }) }, person.name)) },
      { key: "reason", label: "Motivo", sort: ({ range }) => lockText(range.reason), cell: ({ range }) => status(`off-${range.reason ?? "none"}`, lockText(range.reason), range.reason ?? "lock") },
      { key: "from", label: "Días", sort: ({ range }) => range.from, cell: ({ range }) => rangeText(range) },
      { key: "days", label: "Cantidad", num: true, sort: ({ range }) => range.locks.length, cell: ({ range }) => plural(range.locks.length, "día", "días") },
      { key: "stage", label: "Estado", sort: ({ range }) => stage(range)[1], cell: ({ range }) => status(...stage(range)) },
      { key: "note", label: "Nota", cell: ({ range }) => range.note || h("span", { class: "muted" }, "Sin nota") },
      { key: "free", label: "Acciones", hidden: true, className: "row-actions", cell: ({ person, range }) => iconButton(`Liberar a ${person.name}, ${rangeText(range)}`, "trash", async () => { let freed = false; const done = await freeRange(person, range, () => { freed = true; }); if (done) toast(`Liberado: ${person.name}, ${rangeText(range)}.`); if (done || freed) reload(); }) },
    ] });
  }

  apply(params);
  return { onParams: apply };
}
