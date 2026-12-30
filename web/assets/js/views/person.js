// Ficha de una persona: contrato y puestos, horas de las últimas semanas, turnos que vienen y ausencias.
import { NO_AREA, styleAreas } from "../area-style.js";
import { chart } from "../charts.js";
import { buildModel, costOf, fetchWeeks, stageOf } from "../data.js";
import { DAYS_SHORT, addDays, dayNumber, mondayOf, monthShort, numericDate, shortDate, today, weekLabel, weekLabelLong } from "../dates.js";
import { h, replace } from "../dom.js";
import { hours, moneyWhole, num, plural, sentence } from "../format.js";
import { paidHours, weeklyHours } from "../hours.js";
import { icon } from "../icons.js";
import { openMenu } from "../menu.js";
import { amountOf, isSalaried } from "../pay.js";
import { setLeaveGuard, link, navigate } from "../router.js";
import { currentBranch, store } from "../store.js";
import { areaMark, avatar, button, cardHead, createLoader, emptyState, iconButton, linkButton, notice, pageHead, status, tabs } from "../ui.js";
import { roleTags, withoutBranch } from "./common.js";
import { ACCESS, MAIL_FAILED, downloadPerson, openAccessDialog, setActive } from "./access.js";
import { ESTIMATE, bonusText, openBonusesDialog, payText } from "./pay-dialogs.js";
import { openShiftDialog } from "./shift-dialog.js";
import { todayOf } from "./team.js";
import { locksPanel, openAbsenceDialog, openEmployeeDialog, preferenceText, removePerson } from "./team-dialogs.js";
import { confirmDialog } from "../dialogs.js";
import { shiftMenu } from "./week-actions.js";
import { dateOf, lockText, timeRange } from "./week-parts.js";

/** Four weeks back and three ahead of the current one. */
const BACK = 4;
const WEEKS = 8;
const back = { label: "Equipo", href: "#/equipo" };

export function mount(main, { params, signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch("Equipo")); return null; }
  let id = Number(params.id);
  let tab = params.ver ?? "resumen";
  let data = null;
  const load = createLoader(main, { signal, rows: 8 });
  const first = () => addDays(mondayOf(today()), -7 * BACK);
  const reload = (quiet = true) => load((abort) => fetchWeeks(branchId, first(), WEEKS, abort), (next) => { data = next; draw(); }, { quiet });

  function draw() {
    const person = [...data.employees, ...data.former].find((item) => item.id === id);
    setLeaveGuard(null);
    if (!person) return replace(main, pageHead("Ficha", { back }), emptyState({ title: "Esa persona no está en esta sucursal", text: "Puede que la hayan eliminado o que ahora trabaje en otra.", actions: [linkButton("Ver el equipo", "#/equipo", "primary")] }));
    document.title = `${person.name} | GastroScheduler`;
    const styles = styleAreas(data.areas);
    const roles = new Map(data.roles.map((role) => [role.id, role]));
    const models = Array.from({ length: WEEKS }, (_, i) => buildModel(addDays(first(), 7 * i), data));
    const own = (model) => model.placed.filter((item) => item.shift.employee_id === id).sort((a, b) => a.start - b.start);
    const state = todayOf(person, data.locks, data.shifts);
    const edit = () => openEmployeeDialog({ data: { ...data, styles }, branchId, reload, person });
    const upcoming = models.slice(BACK).reduce((sum, model) => sum + own(model).filter((item) => item.shift.date >= today()).length, 0);
    const locksAhead = data.locks.filter((lock) => lock.employee_id === id && lock.locked_date >= today()).length;

    replace(main,
      h("a", { class: "crumb", href: back.href }, icon("left", 16), "Equipo"),
      h("header", { class: "profile-head" }, avatar(person.name, (styles.get(roles.get(Math.min(...person.role_ids))?.area_id) ?? NO_AREA).tone, "l"),
        h("div", null, h("h1", { tabIndex: -1 }, person.name), person.role_ids.length > 0 ? roleTags(person, roles, styles, NO_AREA) : h("p", { class: "text-warn" }, "Sin puesto: no recibe turnos"), h("div", null, status(state.kind, state.text, state.icon))),
        h("div", { class: "actions" }, person.is_active && button("Cargar ausencia", { iconName: "vacation", onClick: () => openAbsenceDialog({ people: data.employees, person, branchId, reload }) }), button("Editar", { iconName: "edit", "data-focus-key": "edit", onClick: edit }),
          more(person))),
      !person.is_active && h("div", { class: "page-note" }, notice("info", h("div", { class: "stack" }, h("p", null, "No recibe turnos ni puede entrar a la app. Sus datos y su historial se conservan."), h("div", null, button("Reactivar", { onClick: async () => { if (await setActive(person, true)) reload(); } }))), { title: "Persona inactiva" })),
      tabs("Ficha", [["resumen", "Resumen"], ["turnos", "Turnos", upcoming], ["ausencias", "Ausencias", locksAhead]].map(([key, label, count]) => ({ id: key, label, count, href: link("/equipo/persona", { id, ver: key === "resumen" ? null : key }) })), tab),
      ({ turnos: shiftsTab, ausencias: locksTab }[tab] ?? summaryTab)({ person, models, own, edit }));
  }

  function more(person) {
    const anchor = iconButton(`Más acciones de ${person.name}`, "more", () => openMenu(anchor, [
      person.is_active && { label: person.access === "none" ? "Dar acceso a la app" : "Acceso a la app", icon: "key", run: () => openAccessDialog(person, { reload }) },
      { label: "Descargar sus datos", hint: "Todo lo que se guarda sobre esta persona", icon: "download", run: () => downloadPerson(person) },
      "-",
      person.is_active && { label: "Desactivar", hint: "Conserva su historial", icon: "close", run: async () => { if (await setActive(person, false)) reload(); } },
      { label: "Eliminar", icon: "trash", danger: true, run: async () => { if (await removePerson(person)) navigate("/equipo"); } },
    ], { label: `Acciones de ${person.name}` }), { "data-focus-key": "more", "aria-haspopup": "menu", "aria-expanded": "false" });
    return anchor;
  }

  function summaryTab({ person, models, own, edit }) {
    const contract = weeklyHours(person.monthly_hours);
    const total = (model) => own(model).reduce((sum, item) => sum + paidHours(item.end - item.start, person), 0);
    const current = models[BACK];
    const preferences = preferenceText(person, current.roles);
    const worked = total(current);
    return h("div", { class: "split" },
      h("div", { class: "split-col" },
        h("section", { class: "card" }, cardHead("Esta semana", h("a", { href: link("/semana", { semana: current.monday }) }, "Ver en Turnos")),
          h("div", { class: "day-cover-row" }, DAYS_SHORT.map((name, day) => {
            const item = current.byCell.get(`${id}/${day}`)?.[0];
            const lock = current.locks.get(`${id}/${dateOf(current, day)}`);
            return h("div", null, h("span", null, `${name} ${dayNumber(dateOf(current, day))}`), h("strong", null, item ? timeRange(item) : lock ? lockText(lock.lock_reason) : current.isClosed(day) ? "Cerrado" : "Libre"));
          })),
          h("p", null, h("strong", null, hours(worked)), ` de ${hours(contract)} de contrato`, worked > contract + 0.05 && h("span", { class: "text-warn" }, `, ${hours(worked - contract)} de más`), ".")),
        h("section", { class: "card" }, cardHead("Horas por semana"),
          models.every((model) => own(model).length === 0) ? h("p", { class: "muted" }, "No tiene turnos en las cuatro semanas anteriores ni en las tres próximas.")
            : chart({ caption: `Horas por semana de ${person.name}`, series: [{ name: "Horas", tone: "tone-1" }], points: models.map((model) => ({ label: `${dayNumber(model.monday)} ${monthShort(model.monday)}`, spoken: `Semana del ${weekLabel(model.monday)}`, values: [total(model)] })), format: hours, axis: num, reference: contract > 0 ? { value: contract, label: "Contrato" } : undefined }))),
      h("div", { class: "split-col" },
        h("section", { class: "card" }, cardHead("Contrato y puestos", button("Editar", { kind: "quiet", "aria-label": "Editar contrato y puestos", onClick: edit })),
          h("dl", { class: "facts" },
            h("div", null, h("dt", null, "Sucursal"), h("dd", null, currentBranch()?.address)),
            h("div", null, h("dt", null, "Horas de contrato"), h("dd", null, `${person.monthly_hours} por mes, ${hours(contract)} por semana`)),
            preferences.length > 0 && h("div", null, h("dt", null, "Preferencias"), h("dd", null, preferences.map((text) => h("div", null, text)))),
            person.is_minor && h("div", null, h("dt", null, "Edad"), h("dd", null, "16 o 17 años")))),
        payCard(person, current),
        accessCard(person),
        nextAbsence()));
  }

  function payCard(person, model) {
    const known = amountOf(person) !== null;
    const items = model.placed.filter((item) => item.shift.employee_id === id);
    const cost = items.reduce((sum, item) => sum + (costOf(model, item) ?? 0), model.costs.unassigned.get(id) ?? 0);
    const bonus = items.reduce((sum, item) => sum + (model.costs.items.get(item.shift.id)?.bonus ?? 0), 0);
    return h("section", { class: "card" }, cardHead("Paga", button("Bonos", { kind: "quiet", "aria-label": "Cambiar los bonos", "data-focus-key": "bonuses", onClick: () => openBonusesDialog(person, { reload }) })),
      h("dl", { class: "facts" },
        h("div", null, h("dt", null, isSalaried(person) ? "Sueldo fijo, bruto" : "Valor hora"), h("dd", null, payText(person) ?? "Sin cargar")),
        h("div", null, h("dt", null, "Costo de esta semana"), h("dd", null, !known ? `Hace falta ${isSalaried(person) ? "el sueldo" : "el valor hora"}` : model.isEmpty ? "La semana no tiene turnos" : moneyWhole(cost), known && bonus > 0 && h("span", { class: "cell-sub" }, `De eso, ${moneyWhole(bonus)} de bonos`)))),
      person.bonuses.length > 0 && h("ul", { class: "plain-list" }, person.bonuses.map((one) => { const text = bonusText(one, person); return h("li", { class: "line" }, h("div", { class: "grow" }, h("strong", null, text.when), h("span", { class: "cell-sub" }, text.much))); })),
      h("p", { class: "field-hint" }, ESTIMATE));
  }

  function accessCard(person) {
    if (!person.is_active) return null;
    const { text, kind } = ACCESS[person.access];
    return h("section", { class: "card" }, cardHead("Acceso a la app", button(person.access === "none" ? "Dar acceso" : "Cambiar", { kind: "quiet", "aria-label": "Cambiar el acceso a la app", "data-focus-key": "access", onClick: () => openAccessDialog(person, { reload }) })),
      h("div", null, status(kind, text)), person.mail_failed && h("p", { class: "text-warn" }, MAIL_FAILED), h("p", { class: "muted" }, person.login ? `Entra con ${person.login}.` : "Con su acceso ve sus turnos en el teléfono, pide días y recibe los avisos."));
  }

  function nextAbsence() {
    const next = data.locks.filter((lock) => lock.employee_id === id && lock.locked_date >= today()).sort((a, b) => a.locked_date.localeCompare(b.locked_date))[0];
    return h("section", { class: "card" }, cardHead("Próxima ausencia", h("a", { href: link("/equipo/persona", { id, ver: "ausencias" }) }, "Ver todas")),
      next ? h("p", null, status(`off-${next.lock_reason ?? "none"}`, lockText(next.lock_reason), next.lock_reason ?? "lock"), ` desde el ${numericDate(next.locked_date)}`) : h("p", { class: "muted" }, "No tiene días bloqueados de hoy en adelante."));
  }

  function shiftsTab({ person, models, own }) {
    const rows = models.slice(BACK).map((model) => ({ model, items: own(model).filter((item) => item.shift.date >= today()) }));
    const past = models.slice(0, BACK + 1).reverse().map((model) => ({ model, items: own(model).filter((item) => item.shift.date < today()) })).filter(({ items }) => items.length > 0);
    const context = (model) => ({ model, branchId, reload });
    const line = (model) => (item) => {
      const stage = stageOf(model, item);
      const more = iconButton(`Acciones del turno del ${shortDate(item.shift.date)}`, "more", () => shiftMenu(context(model), item, more), { "aria-haspopup": "menu", "aria-expanded": "false" });
      return h("li", { class: "line" }, areaMark(model.styleOf(item.areaId)), h("div", { class: "grow" }, h("strong", null, `${sentence(shortDate(item.shift.date))}, ${timeRange(item)}`), h("span", { class: "cell-sub" }, [model.roleName(item.shift.role_id), model.styleOf(item.areaId).area?.name, hours((item.end - item.start) / 60)].filter(Boolean).join(", "))), status(stage.kind, stage.text, stage.icon), more);
    };
    return h("div", { class: "stack-l" },
      rows.map(({ model, items }) => h("section", { class: "card" },
        cardHead(`Semana del ${weekLabelLong(model.monday)}`, person.is_active && person.role_ids.length > 0 && button("Agregar turno", { iconName: "plus", kind: "quiet", "aria-label": `Agregar turno en la semana del ${weekLabelLong(model.monday)}`, onClick: () => openShiftDialog(context(model), { employeeId: id, day: [0, 1, 2, 3, 4, 5, 6].find((day) => dateOf(model, day) >= today() && !model.byCell.has(`${id}/${day}`) && !model.locks.has(`${id}/${dateOf(model, day)}`) && !model.isClosed(day)) ?? 0 }) })),
        items.length > 0 ? h("ul", { class: "plain-list" }, items.map(line(model))) : h("p", { class: "muted" }, "Sin turnos."))),
      past.length > 0 && h("details", { class: "fold" }, h("summary", null, `Turnos de las últimas semanas (${plural(past.reduce((sum, { items }) => sum + items.length, 0), "turno", "turnos")})`), h("ul", { class: "plain-list" }, past.flatMap(({ model, items }) => [...items].reverse().map(line(model))))));
  }

  function locksTab({ person }) {
    const panel = locksPanel({ person, branchId, onChange: async () => {
      setLeaveGuard(null);
      try { data = await fetchWeeks(branchId, first(), WEEKS, signal); } catch (error) { if (error.name !== "ApiError" && error.name !== "AbortError") throw error; return; }
      const badge = main.querySelector('[data-focus-key="tab-ausencias"] .tab-count');
      if (badge) badge.textContent = data.locks.filter((lock) => lock.employee_id === id && lock.locked_date >= today()).length;
    } });
    // The list redraws itself; what was typed asks before being lost.
    panel.el.addEventListener("input", () => setLeaveGuard(panel.isDirty() || panel.isBusy() ? () => confirmDialog({ title: "¿Descartar los cambios?", message: "Los días que elegiste todavía no se bloquearon.", confirmLabel: "Descartar", cancelLabel: "Seguir editando", danger: true }) : null));
    return h("section", { class: "card" }, panel.el);
  }

  reload(false);
  return { onParams(next) {
    const other = Number(next.id) !== id;
    id = Number(next.id);
    tab = next.ver ?? "resumen";
    if (other || !data) reload(false); else if (tab === "ausencias") draw(); else reload();
  } };
}
