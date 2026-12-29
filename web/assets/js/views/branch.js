// Sucursal: horario semanal, sucursales y datos de la empresa.
import { del, get, patch, post, put } from "../api.js";
import { DAYS } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace, uid } from "../dom.js";
import { list, sentence } from "../format.js";
import { choiceField, createForm, required, textField } from "../forms.js";
import { span } from "../hours.js";
import { refreshScreen, updateBranches } from "../main.js";
import { link, navigate, setLeaveGuard } from "../router.js";
import { currentBranch, isOwner, rescueWith, store } from "../store.js";
import { button, createLoader, emptyState, iconButton, notice, pageHead, redrawKeepingFocus, toast } from "../ui.js";

const MODES = [["open", "Con horario"], ["free", "Sin restricción"], ["closed", "Cerrado"]];
const short = (time) => time.slice(0, 5);
const addressError = (value) => required(value) ?? (value.trim().length < 3 ? "Escribí al menos 3 caracteres." : value.trim().length > 255 ? "Puede tener hasta 255 caracteres." : null);

export function mount(main, { signal }) {
  const branch = currentBranch();
  const hoursSection = branch && hoursEditor(branch, signal);
  const head = h("div", null, pageHead("Sucursal", { lead: branch?.address }));
  // Editing the list must not mount the screen again: the hours above may have unsaved changes.
  const list = branch && isOwner() && h("section", { class: "panel" });
  const redraw = () => { replace(head, pageHead("Sucursal", { lead: currentBranch().address })); redrawKeepingFocus(list, () => drawBranches(list, redraw)); };
  if (list) drawBranches(list, redraw);
  replace(main,
    head,
    !branch && emptyState(isOwner() ? { title: "Empecemos por tu primera sucursal", text: "Con la dirección alcanza. Después cargás los horarios, las áreas y el equipo.", actions: [button("Agregar sucursal", { kind: "primary", iconName: "plus", onClick: () => openBranchDialog(null, refreshScreen) })] } : { title: "Todavía no tenés sucursal", text: "Pedile al dueño que te asigne una." }),
    hoursSection,
    isOwner() && h("div", { class: "columns" }, list, companySection()));
  return null;
}

function hoursEditor(branch, signal) {
  const body = h("div");
  const section = h("section", { class: "panel hours-panel", "aria-labelledby": "hours-title" }, h("h2", { id: "hours-title" }, "Horario semanal"),
    h("p", { class: "muted" }, "Si cierra más temprano de lo que abre, cierra al día siguiente: 18:00 a 02:00. Sin restricción quiere decir que ese día la sucursal no limita a las áreas."), body);
  const load = createLoader(body, { signal, rows: 7 });
  let rows = [];
  let busy = false;

  const isDirty = () => rows.some((row) => row.changed());
  function watch() {
    const dirty = isDirty();
    save.disabled = undo.disabled = !dirty;
    state.textContent = dirty ? "Hay cambios sin guardar." : "";
    setLeaveGuard(dirty ? () => confirmDialog({ title: "¿Salir sin guardar el horario?", message: "Los cambios de esta pantalla se pierden.", confirmLabel: "Salir sin guardar", cancelLabel: "Seguir editando", danger: true }) : null);
  }

  const state = h("p", { class: "muted" });
  const report = h("div", { role: "alert" });
  const save = button("Guardar horario", { kind: "primary", disabled: true, onClick: saveHours });
  const undo = button("Descartar cambios", { disabled: true, onClick: () => { if (!busy) { for (const row of rows) row.reset(); replace(report); watch(); } } });

  function dayRow(settings) {
    let saved = read(settings);
    const day = DAYS[settings.week_day];
    const mode = h("select", { "aria-label": `${sentence(day)}: cómo abre` }, MODES.map(([value, label]) => h("option", { value }, label)));
    const time = (label) => h("input", { type: "time", "aria-label": `${sentence(day)}: ${label}` });
    const [opening, closing] = [time("apertura"), time("cierre")];
    const errorId = uid("e");
    const error = h("p", { class: "field-error", id: errorId, hidden: true });
    const next = h("span", { class: "next-day" });
    const rail = h("span", { class: "rail", "aria-hidden": "true" }, h("i"), h("i"));
    const times = h("div", { class: "day-times" }, opening, h("span", { "aria-hidden": "true" }, "a"), closing, next);

    function read(item) {
      const same = item.opening === item.closing;
      return { mode: item.is_closed ? "closed" : same ? "free" : "open", opening: same ? "" : short(item.opening), closing: same ? "" : short(item.closing) };
    }
    const value = () => ({ mode: mode.value, opening: opening.value, closing: closing.value });
    function draw() {
      times.hidden = mode.value !== "open";
      const both = mode.value === "open" && opening.value && closing.value && opening.value !== closing.value;
      const range = mode.value === "free" ? [0, 1440] : both ? span(opening.value, closing.value) : null;
      next.textContent = range && range[1] > 1440 ? "del día siguiente" : "";
      rail.classList.toggle("is-empty", !range);
      // The rail covers from 00:00 to 06:00 of the next day; the second piece marks what falls after midnight.
      const total = 1800;
      for (const [piece, from, to] of [[rail.children[0], range?.[0] ?? 0, Math.min(range?.[1] ?? 0, 1440)], [rail.children[1], 1440, Math.max(1440, Math.min(range?.[1] ?? 1440, total))]]) {
        piece.style.setProperty("--start", `${(from / total) * 100}%`);
        piece.style.setProperty("--width", `${((to - from) / total) * 100}%`);
      }
      setError(null);
    }
    function setError(text) {
      error.hidden = !text;
      error.textContent = text ?? "";
      for (const input of [opening, closing]) {
        if (text) { input.setAttribute("aria-invalid", "true"); input.setAttribute("aria-describedby", errorId); } else { input.removeAttribute("aria-invalid"); input.removeAttribute("aria-describedby"); }
      }
    }
    function set(v) { mode.value = v.mode; opening.value = v.opening; closing.value = v.closing; draw(); }

    const row = {
      day: settings.week_day, value, set, setError, opening,
      changed: () => { const v = value(); return v.mode !== saved.mode || (v.mode === "open" && (v.opening !== saved.opening || v.closing !== saved.closing)); },
      reset: () => set(saved),
      accept: (item) => { saved = read(item); set(saved); },
      problem: () => (mode.value !== "open" ? null : !opening.value || !closing.value ? "Escribí la apertura y el cierre." : opening.value === closing.value ? "Apertura y cierre no pueden ser iguales. Si abre sin límite de horario, elegí Sin restricción." : null),
      body: () => { const v = value(); return v.mode === "closed" ? { is_closed: true } : v.mode === "free" ? { is_closed: false, opening: "00:00:00", closing: "00:00:00" } : { is_closed: false, opening: `${v.opening}:00`, closing: `${v.closing}:00` }; },
      el: h("li", { class: "day-row" }, h("span", { class: "day-row-name" }, sentence(day)), mode, times, rail, iconButton(`Copiar el horario del ${day} a otros días`, "copy", () => copyFrom(row)), error),
    };
    mode.addEventListener("change", () => { draw(); watch(); if (mode.value === "open" && !opening.value) opening.focus(); });
    for (const input of [opening, closing]) input.addEventListener("input", () => { draw(); watch(); });
    set(saved);
    return row;
  }

  function copyFrom(row) {
    const problem = row.problem();
    if (problem) { row.setError(problem); row.opening.focus(); return; }
    const targets = choiceField({ name: "days", legend: `Copiar el ${DAYS[row.day]} a`, multiple: true, value: [], options: rows.filter((item) => item !== row).map((item) => ({ value: item.day, label: sentence(DAYS[item.day]) })) });
    const all = button("Marcar todos", { kind: "quiet", onClick: () => { targets.value = rows.map((item) => item.day); } });
    const form = createForm({
      fields: [targets], layout: [targets.el, all], submitLabel: "Copiar", foot: "dialog-foot", validate: (values) => ({ days: values.days.length ? null : "Marcá al menos un día." }),
      onSubmit(values) {
        for (const item of rows) if (values.days.includes(String(item.day))) item.set(row.value());
        dialog.close({ force: true });
        watch();
        toast("Copiado. Falta guardar el horario.");
      },
    });
    const dialog = openDialog({ title: "Copiar horario", size: "s", body: form.el });
  }

  async function saveHours() {
    if (busy) return;
    replace(report);
    const changed = rows.filter((row) => row.changed());
    const wrong = changed.filter((row) => { row.setError(row.problem()); return row.problem(); });
    if (wrong.length > 0) { wrong[0].opening.focus(); return; }
    busy = true;
    save.setAttribute("aria-disabled", "true");
    save.querySelector(".btn-label").textContent = "Guardando…";
    const failed = [];
    try {
      for (const row of changed) {
        try { row.accept(await patch(`/branch/${branch.id}/settings/${row.day}`, row.body())); } catch (error) {
          if (error.name !== "ApiError") throw error;
          if (error.status === 401) return;
          failed.push({ row, message: error.message });
        }
      }
    } finally {
      busy = false;
      save.removeAttribute("aria-disabled");
      save.querySelector(".btn-label").textContent = "Guardar horario";
    }
    if (signal.aborted) return;
    watch();
    if (failed.length > 0) replace(report, notice("bad", `No se pudo guardar ${list(failed.map((item) => DAYS[item.row.day]))}. ${[...new Set(failed.map((item) => item.message))].join(" ")}${failed.length < changed.length ? " Los demás días sí se guardaron." : ""}`));
    else { toast("Horario guardado."); (section.querySelector("select") ?? section).focus(); }
  }

  load((abort) => get(`/branch/${branch.id}/settings/`, { signal: abort }), (settings) => {
    rows = [...(settings ?? [])].sort((a, b) => a.week_day - b.week_day).map(dayRow);
    const draftKey = `hours-${branch.id}`;
    const draft = store.drafts.get(draftKey);
    store.drafts.delete(draftKey);
    for (const row of rows) if (draft?.[row.day]) row.set(draft[row.day]);
    rescueWith(section, () => { if (isDirty()) store.drafts.set(draftKey, Object.fromEntries(rows.filter((row) => row.changed()).map((row) => [row.day, row.value()]))); });
    replace(body, draft && notice("info", "Recuperamos los cambios que no habías guardado antes de que terminara la sesión."), h("ul", { class: "day-rows" }, rows.map((row) => row.el)), report, h("div", { class: "panel-foot" }, save, undo, state));
    watch();
  });
  return section;
}

function drawBranches(section, redraw) {
  replace(section, h("h2", null, "Sucursales"),
    h("ul", { class: "plain-list" }, store.branches.map((item) => h("li", { class: "line" },
      h("div", { class: "grow" }, item.id === store.branchId ? h("strong", null, item.address) : h("a", { href: link("/sucursal", { sucursal: item.id }) }, item.address), item.id === store.branchId && h("span", { class: "cell-sub" }, "La que estás viendo")),
      iconButton(`Editar ${item.address}`, "edit", () => openBranchDialog(item, redraw), { "data-focus-key": `b-${item.id}` }), iconButton(`Eliminar ${item.address}`, "trash", () => removeBranch(item, redraw))))),
    h("div", { class: "panel-foot" }, button("Agregar sucursal", { iconName: "plus", "data-focus-key": "add-branch", onClick: () => openBranchDialog(null, redraw) })));
}

function openBranchDialog(branch, redraw) {
  const address = textField({ name: "address", label: "Dirección", value: branch?.address ?? "", maxlength: 255, placeholder: "Av. Corrientes 1234, CABA", autocomplete: "street-address", "data-autofocus": true });
  const form = createForm({
    draftKey: `branch-${branch?.id ?? "new"}`, fields: [address], submitLabel: branch ? "Guardar" : "Agregar sucursal", foot: "dialog-foot", validate: (values) => ({ address: addressError(values.address) }),
    async onSubmit(values) {
      const text = values.address.trim();
      const saved = branch ? await patch(`/branch/${branch.id}`, { address: text }) : await post("/branch/", { address: text, company_id: store.me.company.id });
      const first = store.branches.length === 0;
      updateBranches([...store.branches.filter((item) => item.id !== saved.id), saved]);
      dialog.close({ force: true });
      toast(branch ? "Sucursal guardada." : "Sucursal agregada. Ahora cargá sus horarios.");
      redraw();
      if (!branch && !first) navigate("/sucursal", { sucursal: saved.id });
    },
  });
  const dialog = openDialog({ title: branch ? "Editar sucursal" : "Agregar sucursal", size: "s", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
}

async function removeBranch(branch, redraw) {
  const done = await confirmDialog({
    title: "¿Eliminar esta sucursal?", message: branch.address,
    points: ["Se borran su equipo, sus áreas, sus puestos y sus horarios.", "Se borran todos sus turnos, los pasados y los futuros.", "Sus encargados pierden el acceso: se borran sus cuentas.", "No se puede deshacer."],
    acknowledge: "Entiendo que se borra todo lo de esta sucursal.", confirmLabel: "Eliminar sucursal", busyLabel: "Eliminando…", danger: true,
    action: () => del(`/branch/${branch.id}`).catch((error) => { if (error.status !== 404) throw error; }),
  });
  if (!done) return;
  const wasCurrent = branch.id === store.branchId;
  updateBranches(store.branches.filter((item) => item.id !== branch.id));
  toast("Sucursal eliminada.");
  if (!wasCurrent) return redraw();
  setLeaveGuard(null);
  refreshScreen();
}

function companySection() {
  const name = textField({ name: "name", label: "Nombre", value: store.me.company.name, maxlength: 120, autocomplete: "organization", hint: "Sale en la hoja impresa." });
  const form = createForm({
    draftKey: "company", fields: [name], submitLabel: "Guardar nombre", kind: "plain", validate: (values) => ({ name: required(values.name) }),
    async onSubmit(values) {
      const company = await put(`/company/${store.me.company.id}`, { name: values.name.trim() });
      store.me.company = { id: company.id, name: company.name };
      name.value = company.name;
      toast("Nombre de la empresa guardado.");
    },
  });
  return h("section", { class: "panel" }, h("h2", null, "Empresa"), form.el);
}
