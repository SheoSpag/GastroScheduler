// Cuánta gente hace falta: cada área, hora por hora. El nivel del día solo propone; vale el número que está a la vista.
import { post, put } from "../api.js";
import { styleAreas } from "../area-style.js";
import { fetchBranch } from "../data.js";
import { DAYS } from "../dates.js";
import { MAX_PEAKS, hoursOfDay, openingsByDay, peaksFrom, setAt, slotsOf, staffOf, valueAt } from "../demand.js";
import { confirmDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { byName, hours, list, sentence } from "../format.js";
import { inside, t, tn } from "../i18n.js";
import { link, setLeaveGuard } from "../router.js";
import { isReadOnly, rescueWith, store } from "../store.js";
import { button, createLoader, emptyState, linkButton, notice, pageHead, toast } from "../ui.js";
import { isManagement } from "./area-dialogs.js";
import { withoutBranch } from "./common.js";
import { demandTable } from "./demand-table.js";

const LEVELS = [[1, t("Tranquilo")], [2, t("Normal")], [3, t("Intenso")]];
const NORMAL = 2;
const WEEK = [0, 1, 2, 3, 4, 5, 6];
const copy = (state) => ({ levels: [...state.levels], staff: Object.fromEntries(Object.entries(state.staff).map(([id, values]) => [id, [...values]])) });
const same = (a, b) => a.length === b.length && a.every((value, i) => value === b[i]);

/** Nobody has said yet how busy each hour is. */
export const isUnset = ({ areas, settings }) => areas.every((area) => area.peaks.length === 0) && settings.every((day) => day.level === null);

export function mount(main, { signal }) {
  const branchId = store.branchId;
  const title = t("Cuánta gente hace falta");
  if (!branchId) { replace(main, withoutBranch(title)); return null; }
  const draftKey = `demand-${branchId}`;
  const body = h("div");
  const load = createLoader(body, { signal, rows: 8 });
  replace(main, pageHead(title, { back: { label: t("Planificador"), href: link("/planificador") }, lead: t("Decí cómo es cada día y te proponemos cuánta gente hace falta a cada hora. Después corregí los números que quieras: el planificador usa los que ves acá.") }), body);

  let areas = [];
  let managementIds = new Set();
  let styles = null;
  let openings = new Map(); // area id -> openings of each day
  let closed = [];
  let saved = null;
  let state = null;
  let isProposal = false; // the first one, which appears by itself
  let recovered = false;
  let day = 0;
  let busy = false;
  const wrong = new Map(); // key of a cell -> what was typed there

  const changedAreas = () => areas.filter((area) => !same(state.staff[area.id], saved.staff[area.id]));
  const changedDays = () => WEEK.filter((d) => state.levels[d] !== saved.levels[d]);
  const isDirty = () => changedAreas().length > 0 || changedDays().length > 0 || wrong.size > 0;

  async function read(abort) {
    const data = await fetchBranch(branchId, abort);
    const open = data.settings.length > 0 && data.areas.some((area) => !isManagement(area, data.roles));
    // Without anything written, a first guess is easier to correct than a table of equal numbers.
    const proposal = isUnset(data) && open && !isReadOnly() && !store.drafts.has(draftKey) ? await post(`/branch/${branchId}/demand/proposal`, { days: WEEK.map((week_day) => ({ week_day, level: NORMAL })) }, { signal: abort }) : null;
    return { data, proposal };
  }

  function start({ data, proposal }) {
    managementIds = new Set(data.areas.filter((area) => isManagement(area, data.roles)).map((area) => area.id));
    areas = [...data.areas].sort((a, b) => managementIds.has(a.id) - managementIds.has(b.id) || a.id - b.id);
    styles = styleAreas(data.areas);
    openings = new Map(areas.map((area) => [area.id, openingsByDay(area, data.settings)]));
    const settings = new Map(data.settings.map((item) => [item.week_day, item]));
    closed = WEEK.map((d) => Boolean(settings.get(d)?.is_closed));
    saved = { levels: WEEK.map((d) => settings.get(d)?.level ?? null), staff: Object.fromEntries(areas.map((area) => [area.id, staffOf(area)])) };
    state = copy(saved);
    wrong.clear();
    if (proposal) { state.levels = WEEK.map((d) => (closed[d] ? null : NORMAL)); apply(proposal, WEEK); }
    isProposal = Boolean(proposal);
    const draft = store.drafts.get(draftKey);
    store.drafts.delete(draftKey);
    recovered = Boolean(draft);
    if (draft) { state.levels = draft.levels; for (const area of areas) if (draft.staff[area.id]) state.staff[area.id] = draft.staff[area.id]; }
    if (closed[day]) day = Math.max(0, closed.indexOf(false));
    rescueWith(body, () => { if (isDirty() && !isProposal) store.drafts.set(draftKey, copy(state)); });
    draw();
  }

  function apply(proposal, days) {
    for (const { area_id: id, stretches } of proposal) {
      const area = areas.find((item) => item.id === id);
      if (!area) continue; // created by somebody else a moment ago
      for (const d of days) for (const slot of openings.get(id)[d].flatMap(slotsOf)) setAt(state.staff[id], slot, area.minimum_staff);
      for (const stretch of stretches) for (const slot of slotsOf(stretch)) setAt(state.staff[id], slot, stretch.staff);
    }
  }

  async function propose(d, level) {
    if (busy) return;
    const before = copy(state);
    busy = true;
    try {
      const proposal = await post(`/branch/${branchId}/demand/proposal`, { days: [{ week_day: d, level }] });
      if (signal.aborted) return;
      state.levels[d] = level;
      for (const key of [...wrong.keys()]) if (key.startsWith(`${d}/`)) wrong.delete(key);
      apply(proposal, [d]);
      day = d;
      isProposal = false;
      toast(t("{day}: propuesta para un día {level}. Falta guardar.", { day: sentence(DAYS[d]), level: inside(LEVELS.find(([value]) => value === level)[1]) }), "good", { label: t("Deshacer"), run: () => { if (!signal.aborted) restore(d, before); } });
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      if (!signal.aborted) toast(error.message, "bad");
    } finally { busy = false; }
    if (!signal.aborted) draw();
  }

  /** Only that day: the others may have changed meanwhile. */
  function restore(d, before) {
    state.levels[d] = before.levels[d];
    for (const area of areas) for (const slot of openings.get(area.id)[d].flatMap(slotsOf)) setAt(state.staff[area.id], slot, valueAt(before.staff[area.id], slot));
    draw();
  }

  const report = h("div", { role: "alert" });
  const note = h("p", { class: "muted" });
  const save = button(t("Guardar"), { kind: "primary", "data-focus-key": "save", onClick: send });
  const undo = button(t("Descartar cambios"), { "data-focus-key": "undo", onClick: () => { if (busy) return; state = copy(saved); isProposal = false; recovered = false; wrong.clear(); replace(report); draw(); } });
  function watch() {
    const dirty = isDirty();
    save.disabled = undo.disabled = !dirty;
    note.textContent = !dirty ? "" : isProposal ? t("Es una propuesta: no se usa hasta que la guardes.") : t("Hay cambios sin guardar.");
    setLeaveGuard(dirty && !isProposal ? () => confirmDialog({ title: t("¿Salir sin guardar?"), message: t("Los cambios de esta pantalla se pierden."), confirmLabel: t("Salir sin guardar"), cancelLabel: t("Seguir editando"), danger: true }) : null);
  }

  const total = (d) => areas.reduce((sum, area) => sum + hoursOfDay(state.staff[area.id], openings.get(area.id)[d]), 0);

  function draw() {
    if (areas.length === 0) return replace(body, emptyState({ title: t("Todavía no hay áreas"), text: t("Cada área dice a qué hora abre y cuánta gente necesita. Creá la primera y después volvé acá."), actions: [linkButton(t("Ir a Áreas"), "#/areas", "primary")] }));
    const key = document.activeElement?.dataset?.focusKey;
    replace(body, h("div", { class: "stack-l" },
      isProposal && notice("info", t("Todavía no habías cargado cuánta gente hace falta a cada hora. Calculamos una primera idea con el mínimo y el máximo de cada área: cambiá los días tranquilos o intensos, corregí los números y guardala."), { title: t("Esto es una propuesta") }),
      recovered && notice("info", t("Recuperamos los cambios que no habías guardado antes de que terminara la sesión.")),
      h("ul", { class: "demand-days" }, WEEK.map(dayCard)),
      dayPanel()));
    watch();
    if (key) body.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function dayCard(d) {
    const level = h("select", { "aria-label": t("Cómo es el {day}", { day: DAYS[d] }), disabled: closed[d] || isReadOnly(), data: { focusKey: `level-${d}` }, on: { change: () => { const value = Number(level.value); level.value = state.levels[d] ?? ""; propose(d, value); } } },
      state.levels[d] === null && h("option", { value: "" }, closed[d] ? t("No abre") : t("Sin definir")), LEVELS.map(([value, label]) => h("option", { value }, label)));
    level.value = state.levels[d] ?? "";
    return h("li", { class: ["demand-day", d === day && "is-current"] },
      h("button", { type: "button", "aria-pressed": d === day, data: { focusKey: `day-${d}` }, on: { click: () => { day = d; draw(); } } }, h("strong", null, sentence(DAYS[d])), h("span", { data: { total: d } }, closed[d] ? t("Cerrado") : hours(total(d)))), level);
  }

  function dayPanel() {
    const rows = areas.map((area) => ({ area, staff: state.staff[area.id], openings: openings.get(area.id)[day] }));
    const head = h("div", { class: "card-head" }, h("h2", null, sentence(DAYS[day])), state.levels[day] !== null && !closed[day] && !isReadOnly() && button(t("Volver a la propuesta"), { kind: "quiet", iconName: "wand", "data-focus-key": "again", onClick: () => propose(day, state.levels[day]) }));
    const foot = h("div", { class: "panel-foot" }, save, undo, note);
    const table = demandTable({
      day, rows, styles, wrong, readOnly: isReadOnly(), onWrite: () => { isProposal = false; watch(); },
      onTotal: (sum) => { const card = body.querySelector(`[data-total="${day}"]`); if (card) card.textContent = hours(sum); },
    });
    if (!table) return h("section", { class: "panel" }, head, h("p", { class: "muted" }, closed[day] ? t("La sucursal cierra este día.") : t("Ninguna área abre este día.")), report, foot);

    const flat = rows.filter(({ area }) => area.minimum_staff === area.maximum_staff && !managementIds.has(area.id)).map(({ area }) => area);
    return h("section", { class: "panel" }, head,
      table,
      h("p", { class: "muted small" }, t("Cada número es la gente que hace falta durante esa hora. Con las flechas arriba y abajo suma o resta una persona."), rows.some(({ area }) => managementIds.has(area.id)) && ` ${t("Management puede quedar sin cubrir si falta gente; las demás áreas, no.")}`),
      flat.length > 0 && h("p", { class: "muted small" }, `${t("En {flat} el mínimo y el máximo son iguales, así que la propuesta no cambia con el día.", { flat: list(flat.map((area) => area.name)) })} `, h("a", { href: "#/areas" }, t("Cambiar el máximo"))),
      report, foot);
  }

  async function send() {
    if (busy) return;
    replace(report);
    if (wrong.size > 0) {
      const [key] = wrong.keys();
      const d = Number(key.split("/")[0]);
      if (d !== day) { day = d; draw(); }
      replace(report, notice("bad", tn(wrong.size, "Hay {n} número que no se entiende. Tienen que ser enteros, de 0 a 1000.", "Hay {n} números que no se entienden. Tienen que ser enteros, de 0 a 1000.")));
      body.querySelector(`[data-focus-key="${CSS.escape(`c-${key}`)}"]`)?.focus();
      return;
    }
    const sent = changedAreas().map((area) => ({ area_id: area.id, minimum_staff: area.minimum_staff, peaks: peaksFrom(state.staff[area.id], area.minimum_staff) }));
    const long = sent.find((item) => item.peaks.length > MAX_PEAKS);
    if (long) return void replace(report, notice("bad", t("{name} tiene demasiados cambios de cantidad en la semana. Usá el mismo número en horas seguidas.", { name: areas.find((area) => area.id === long.area_id).name })));
    busy = true;
    save.setAttribute("aria-disabled", "true");
    save.querySelector(".btn-label").textContent = t("Guardando…");
    try {
      const answer = await put(`/branch/${branchId}/demand`, { days: changedDays().map((d) => ({ week_day: d, level: state.levels[d] })), areas: sent });
      const raised = answer.filter((area) => area.maximum_staff > (areas.find((item) => item.id === area.id)?.maximum_staff ?? Infinity)).sort(byName);
      toast((raised.length > 0 ? t("Guardado. Se usa en la próxima semana que generes. Subió el máximo de {raised}.", { raised: list(raised.map((area) => t("{name} a {maximum_staff}", { name: area.name, maximum_staff: area.maximum_staff }))) }) : t("Guardado. Se usa en la próxima semana que generes.")));
      setLeaveGuard(null);
      if (!signal.aborted) reload();
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      if (!signal.aborted && error.status !== 401) replace(report, notice("bad", error.message));
    } finally {
      busy = false;
      save.removeAttribute("aria-disabled");
      save.querySelector(".btn-label").textContent = t("Guardar");
    }
  }

  const reload = (quiet = true) => load(read, start, { quiet });
  reload(false);
  return null;
}
