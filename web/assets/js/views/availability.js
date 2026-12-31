// Disponibilidad: el mes de cada persona, con sus ausencias confirmadas y los días en que ya tiene turno.
import { NO_AREA, styleAreas } from "../area-style.js";
import { fetchBranch, fetchShifts } from "../data.js";
import { DAYS_SHORT, addDays, dayNumber, fullDate, isIsoDate, lastOfMonth, monthLabel, monthOf, today, weekday } from "../dates.js";
import { h, replace } from "../dom.js";
import { byName, fold } from "../format.js";
import { t, tn } from "../i18n.js";
import { icon } from "../icons.js";
import { openMenu } from "../menu.js";
import { selectable } from "../cell-select.js";
import { link, rewrite } from "../router.js";
import { isOwner, store } from "../store.js";
import { dataTable } from "../table.js";
import { avatar, button, createLoader, emptyState, iconButton, linkButton, monthPicker, pageHead, status, tabs } from "../ui.js";
import { blockDays, countText, freeDays } from "./absences.js";
import { withoutBranch } from "./common.js";
import { fetchRequests, requestsView } from "./requests.js";
import { openLockDialog } from "./shift-dialog.js";
import { freeRange, openAbsenceDialog, rangeText, rangesOf } from "./team-dialogs.js";
import { LOCK_TEXT, lockText } from "./week-parts.js";

export function mount(main, { params, signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch(t("Disponibilidad"))); return null; }

  const state = { month: null, tab: "calendario", area: null, query: "", reason: "", when: "proximas" };
  const table = { sort: "from", descending: false, page: 0, size: 25 };
  let data = null;
  let loaded = {};
  /** The list also shows old absences; the calendar only needs its month. */
  const since = () => (state.tab === "ausencias" ? "2000-01-01" : `${state.month}-01`);

  const add = button(t("Cargar ausencia"), { kind: "primary", iconName: "plus", "data-focus-key": "add", disabled: true, onClick: () => openAbsenceDialog({ people: data.employees, branchId, reload }) });
  const search = h("input", { type: "search", placeholder: t("Buscar persona"), "aria-label": t("Buscar persona"), autocomplete: "off", on: { input: () => { state.query = search.value; table.page = 0; drawBody(); } } });
  const tabSlot = h("div");
  const picker = h("div");
  const areaPick = h("select", { "aria-label": t("Filtrar por área"), on: { change: () => { state.area = Number(areaPick.value) || null; table.page = 0; drawBody(); } } });
  const reasonPick = h("select", { "aria-label": t("Filtrar por motivo"), on: { change: () => { state.reason = reasonPick.value; table.page = 0; reasonPick.classList.toggle("is-set", Boolean(state.reason)); drawBody(); } } }, h("option", { value: "" }, t("Todos los motivos")), Object.entries(LOCK_TEXT).map(([id, text]) => h("option", { value: id }, text)));
  const whenPick = h("select", { "aria-label": t("Filtrar por fecha"), on: { change: () => { state.when = whenPick.value; table.page = 0; table.descending = state.when === "pasadas"; drawBody(); } } }, [["proximas", t("De hoy en adelante")], ["pasadas", t("Anteriores")], ["", t("Todas")]].map(([id, text]) => h("option", { value: id }, text)));
  const tools = h("div", { class: "toolbar" }, picker, h("div", { class: "search-box" }, icon("search", 18), search), areaPick, reasonPick, whenPick);
  const body = h("div");
  const load = createLoader(body, { signal, rows: 9 });
  const loadAffected = createLoader(body, { signal, rows: 4 });
  replace(main, pageHead(t("Disponibilidad"), { lead: t("Una ausencia cargada acá es un día confirmado: esa persona no recibe turnos, ni a mano ni al generar. El resto de los días está disponible."), actions: [add] }), tabSlot, tools, body);

  const fetchMonth = async (abort) => {
    const from = `${state.month}-01`;
    const [branch, shifts, requests] = await Promise.all([fetchBranch(branchId, abort, { since: since() }), fetchShifts(branchId, from, lastOfMonth(state.month), abort), fetchRequests(branchId, abort)]);
    const affected = state.tab === "pedidos" ? await fetchAffected(requests, abort) : null;
    return { ...branch, shifts, requests, affected, styles: styleAreas(branch.areas), roleOf: new Map(branch.roles.map((role) => [role.id, role])) };
  };
  /** The shifts on the days that somebody asks for, which may be in another month. Only the requests need them. */
  const fetchAffected = async (requests, abort) => {
    const asked = requests.filter((item) => item.status === "pending");
    return asked.length === 0 ? [] : fetchShifts(branchId, asked.map((item) => item.first_date).sort()[0], asked.map((item) => item.last_date).sort().at(-1), abort);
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
    replace(tabSlot, tabs(t("Disponibilidad"), [{ id: "calendario", label: t("Calendario"), href: link("/disponibilidad", addressOf({ ...state, tab: "calendario" })) }, { id: "ausencias", label: t("Ausencias"), count: upcoming, href: link("/disponibilidad", addressOf({ ...state, tab: "ausencias" })) },
      { id: "pedidos", label: t("Pedidos"), count: pending, href: link("/disponibilidad", addressOf({ ...state, tab: "pedidos" })) }], state.tab));
    replace(areaPick, h("option", { value: "" }, t("Todas las áreas")), data.areas.map((area) => h("option", { value: area.id, selected: area.id === state.area }, area.name)));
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
      if (!data.affected) return void loadAffected((abort) => fetchAffected(data.requests, abort), (affected) => { data.affected = affected; if (state.tab === "pedidos") drawBody(); });
      const byId = new Map([...data.employees, ...data.former].map((person) => [person.id, person]));
      return replace(body, requestsView({ requests: data.requests, reload, toneOf: (id) => (byId.has(id) ? toneOf(byId.get(id)) : "tone-0"), shiftsOn: (request) => data.affected.filter((shift) => shift.employee_id === request.employee.id && shift.date >= request.first_date && shift.date <= request.last_date) }));
    }
    if (data.employees.length === 0) return replace(body, emptyState({ title: t("Todavía no hay nadie en el equipo"), text: t("Cuando sumes personas vas a poder cargar sus vacaciones, licencias y francos."), actions: [linkButton(t("Ir a Equipo"), "#/equipo", "primary")] }));
    const people = shownPeople();
    if (people.length === 0) return replace(body, emptyState({ title: t("Nadie coincide con los filtros"), actions: [button(t("Quitar los filtros"), { onClick: () => { search.value = state.query = ""; state.area = null; draw(); search.focus(); } })] }));
    const scroll = body.querySelector(".avail-scroll")?.scrollLeft ?? 0;
    const key = document.activeElement?.dataset?.focusKey;
    replace(body, state.tab === "calendario" ? calendarOf(people) : absencesOf(people));
    const grid = body.querySelector(".avail-scroll");
    if (grid && scroll > 0) grid.scrollLeft = scroll; // even writing a 0 makes the browser measure the whole table
    if (key && document.activeElement === document.body) main.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function calendarOf(people) {
    const days = [];
    for (let day = `${state.month}-01`; day <= lastOfMonth(state.month); day = addDays(day, 1)) days.push(day);
    const locks = new Map(data.locks.map((lock) => [`${lock.employee_id}/${lock.locked_date}`, lock]));
    const shifts = new Map();
    for (const shift of data.shifts) shifts.set(`${shift.employee_id}/${shift.date}`, [...(shifts.get(`${shift.employee_id}/${shift.date}`) ?? []), shift]);
    const now = today();
    const about = days.map((day) => ({ day, name: fullDate(day), classes: [weekday(day) > 4 && "is-weekend", weekday(day) === 0 && "is-monday", day === now && "is-today"] }));
    const pickOf = (person, day) => ({ person, day, lock: locks.get(`${person.id}/${day}`), shifts: shifts.get(`${person.id}/${day}`) ?? [] });

    const cell = (person, { day, name, classes }) => {
      const { lock, shifts: own } = pickOf(person, day);
      const same = (other) => other && other.lock_reason === lock.lock_reason;
      const ends = lock ? [(!same(locks.get(`${person.id}/${addDays(day, -1)}`)) || day === days[0]) && "from", (!same(locks.get(`${person.id}/${addDays(day, 1)}`)) || day === days.at(-1)) && "to"] : [];
      const spoken = `${person.name}, ${name}: ${lock ? lockText(lock.lock_reason) : t("disponible")}${own.map((shift) => t(", con turno de {start_date_time} a {end_date_time}", { start_date_time: shift.start_date_time.slice(11, 16), end_date_time: shift.end_date_time.slice(11, 16) })).join("")}`;
      return h("td", { class: [...classes, lock && `is-off off-${lock.lock_reason ?? "none"}`, ...ends, own.length > 0 && "has-shift"] },
        h("button", { type: "button", tabIndex: -1, data: { focusKey: `d-${person.id}-${day}` }, title: `${spoken}${lock?.note ? `. ${lock.note}` : ""}`, "aria-label": `${spoken}. ${lock ? t("Ver") : t("Bloquear")}` }, lock && icon(lock.lock_reason ?? "lock", 15)));
    };

    const grid = h("table", { class: "avail", role: "grid", "aria-multiselectable": "true", "aria-label": t("Disponibilidad de {month}", { month: monthLabel(state.month) }) },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, tn(people.length, "{n} persona", "{n} personas")), about.map(({ day, name, classes }) => h("th", { scope: "col", class: classes, "aria-label": name }, DAYS_SHORT[weekday(day)].slice(0, 2), h("strong", null, dayNumber(day)))))),
      h("tbody", null, people.map((person) => h("tr", null, h("th", { scope: "row" }, h("span", { class: "person" }, avatar(person.name, toneOf(person), "s"), h("a", { class: "row-link clip", href: link("/equipo/persona", { id: person.id, ver: "ausencias" }) }, person.name))), about.map((one) => cell(person, one))))),
      h("tfoot", null, h("tr", null, h("th", { scope: "row" }, t("Disponibles")), about.map(({ day, classes }) => h("td", { class: classes }, people.filter((person) => !locks.has(`${person.id}/${day}`)).length)))));
    const rows = [...grid.tBodies[0].rows].map((row) => [...row.querySelectorAll("td button")]);
    const scroller = h("div", { class: "avail-scroll" }, grid);

    grid.addEventListener("click", (event) => {
      const item = event.target.closest("td button");
      const r = rows.findIndex((row) => row.includes(item));
      if (r < 0) return;
      const { person, day, lock } = pickOf(people[r], days[rows[r].indexOf(item)]);
      if (lock) openLockDialog({ reload, model: { monday: null } }, lock, person);
      else openAbsenceDialog({ people: data.employees, person, branchId, reload, from: day });
    });
    const picksIn = ({ rows: [top, bottom], columns: [left, right] }) => people.slice(top, bottom + 1).flatMap((person) => days.slice(left, right + 1).map((day) => pickOf(person, day)));
    selectable(grid, {
      rows, scroller, start: rows[0][Math.max(0, days.indexOf(today()))], tell: (area) => countText(picksIn(area)),
      choose(area, { anchor, at, done }) {
        const picks = picksIn(area);
        const blocked = picks.filter((pick) => pick.lock).length;
        openMenu(anchor, [
          { note: countText(picks) },
          ...Object.entries(LOCK_TEXT).map(([reason, label]) => ({ label, icon: reason, run: () => blockDays({ branchId, picks, reason, reload }) })),
          ...(blocked > 0 ? ["-", { label: blocked === 1 ? t("Liberar el día bloqueado") : t("Liberar {blocked} días bloqueados", { blocked }), icon: "trash", run: () => freeDays({ branchId, picks, reload }) }] : []),
        ], { label: t("Qué cargar: {count}", { count: countText(picks) }), at, onClose: done });
      },
    });
    return h("div", null, scroller,
      h("div", { class: "avail-key" }, Object.entries(LOCK_TEXT).map(([id, text]) => h("span", { class: `off-${id}` }, h("i", null, icon(id, 14)), text)), h("span", null, h("i", { class: "dot" }), t("Tiene turno ese día")), h("span", null, t("Elegí un día para cargar o cambiar una ausencia. Para varios días o personas, mantené apretado y arrastrá."))));
  }

  function absencesOf(people) {
    const rows = people.flatMap((person) => rangesOf(data.locks.filter((lock) => lock.employee_id === person.id)).map((range) => ({ person, range })))
      .filter(({ range }) => (!state.reason || range.reason === state.reason) && (state.when === "" || (state.when === "proximas") === (range.to >= today())));
    if (rows.length === 0) return emptyState({ title: data.locks.length === 0 ? t("Todavía no hay ausencias cargadas") : t("No hay ausencias con estos filtros"), text: t("Cargá vacaciones, licencias por enfermedad o un franco pedido para que esos días no reciban turnos."), actions: [button(t("Cargar ausencia"), { onClick: () => add.click() })] });
    const stage = (range) => (range.to < today() ? ["plain", t("Terminada")] : range.from <= today() ? ["info", t("En curso")] : ["plain", t("Próxima")]);
    return dataTable({ caption: t("Ausencias"), state: table, count: (n) => tn(n, "{n} ausencia", "{n} ausencias"), rows, columns: [
      { key: "name", label: t("Persona"), header: true, sort: ({ person }) => person.name, cell: ({ person }) => h("span", { class: "person" }, avatar(person.name, toneOf(person), "s"), h("a", { class: "row-link", href: link("/equipo/persona", { id: person.id, ver: "ausencias" }) }, person.name)) },
      { key: "reason", label: t("Motivo"), sort: ({ range }) => lockText(range.reason), cell: ({ range }) => status(`off-${range.reason ?? "none"}`, lockText(range.reason), range.reason ?? "lock") },
      { key: "from", label: t("Días"), sort: ({ range }) => range.from, cell: ({ range }) => rangeText(range) },
      { key: "days", label: t("Cantidad"), num: true, sort: ({ range }) => range.locks.length, cell: ({ range }) => tn(range.locks.length, "{n} día", "{n} días") },
      { key: "stage", label: t("Estado"), sort: ({ range }) => stage(range)[1], cell: ({ range }) => status(...stage(range)) },
      { key: "note", label: t("Nota"), cell: ({ range }) => range.note || h("span", { class: "muted" }, t("Sin nota")) },
      { key: "free", label: t("Acciones"), hidden: true, className: "row-actions", cell: ({ person, range }) => iconButton(t("Liberar a {name}, {range}", { name: person.name, range: rangeText(range) }), "trash", () => freeRange({ person, range, branchId, reload })) },
    ] });
  }

  apply(params);
  return { onParams: apply };
}
