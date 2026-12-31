// Secciones de Ajustes: horario semanal y sucursales.
import { del, get, patch, post } from "../api.js";
import { DAYS } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { list } from "../format.js";
import { createForm, required, textField } from "../forms.js";
import { t } from "../i18n.js";
import { refreshScreen, updateBranches } from "../main.js";
import { link, navigate, setLeaveGuard } from "../router.js";
import { currentBranch, rescueWith, store } from "../store.js";
import { button, createLoader, emptyState, iconButton, notice, redrawKeepingFocus, toast } from "../ui.js";
import { createHoursEditor, dayOf, sameDay, settingsOf } from "./hours-editor.js";

const addressError = (value) => required(value) ?? (value.trim().length < 3 ? t("Escribí al menos 3 caracteres.") : value.trim().length > 255 ? t("Puede tener hasta 255 caracteres.") : null);

/** The section of the weekly hours; on its own because it is the only one with unsaved changes to protect. */
export function hoursSection(content, { signal }) {
  replace(content, hoursEditor(currentBranch(), signal));
}

export function branchesSection(content, { actions }) {
  const panel = h("section", { class: "panel" });
  const redraw = () => redrawKeepingFocus(panel, () => drawBranches(panel, redraw));
  replace(actions, button(t("Agregar sucursal"), { kind: "primary", iconName: "plus", "data-focus-key": "add-branch", onClick: () => openBranchDialog(null, redraw) }));
  drawBranches(panel, redraw);
  replace(content, panel);
}

function hoursEditor(branch, signal) {
  const body = h("div");
  const section = h("section", { class: "panel hours-panel", "aria-label": t("Horario semanal") }, body);
  const load = createLoader(body, { signal, rows: 7 });
  let editor = null;
  let saved = [];
  let busy = false;

  const changedDays = () => editor.days().filter((day, index) => !sameDay(day, saved[index]));
  function watch() {
    const dirty = changedDays().length > 0;
    save.disabled = undo.disabled = !dirty;
    state.textContent = dirty ? t("Hay cambios sin guardar.") : "";
    setLeaveGuard(dirty ? () => confirmDialog({ title: t("¿Salir sin guardar el horario?"), message: t("Los cambios de esta pantalla se pierden."), confirmLabel: t("Salir sin guardar"), cancelLabel: t("Seguir editando"), danger: true }) : null);
  }

  const state = h("p", { class: "muted", role: "status" });
  const report = h("div", { role: "alert" });
  const save = button(t("Guardar horario"), { kind: "primary", disabled: true, onClick: saveHours });
  const undo = button(t("Descartar cambios"), { disabled: true, onClick: () => { if (!busy) { editor.set(saved); replace(report); watch(); } } });

  async function saveHours() {
    if (busy || !editor.check()) return;
    replace(report);
    const changed = changedDays();
    busy = true;
    save.setAttribute("aria-disabled", "true");
    save.querySelector(".btn-label").textContent = t("Guardando…");
    const failed = [];
    try {
      for (const day of changed) {
        try {
          const answer = dayOf(await patch(`/branch/${branch.id}/settings/${day.week_day}`, settingsOf(day)));
          saved = saved.map((item) => (item.week_day === day.week_day ? answer : item));
        } catch (error) {
          if (error.name !== "ApiError") throw error;
          if (error.status === 401) return;
          failed.push({ day, message: error.message });
        }
      }
    } finally {
      busy = false;
      save.removeAttribute("aria-disabled");
      save.querySelector(".btn-label").textContent = t("Guardar horario");
    }
    if (signal.aborted) return;
    watch();
    if (failed.length > 0) replace(report, notice("bad", (failed.length < changed.length ? t("No se pudo guardar {failed}. {reason} Los demás días sí se guardaron.", { failed: list(failed.map((item) => DAYS[item.day.week_day])), reason: [...new Set(failed.map((item) => item.message))].join(" ") }) : t("No se pudo guardar {failed}. {reason}", { failed: list(failed.map((item) => DAYS[item.day.week_day])), reason: [...new Set(failed.map((item) => item.message))].join(" ") }))));
    else { toast(t("Horario guardado.")); section.querySelector(".hours-name")?.focus({ preventScroll: true }); }
  }

  load((abort) => get(`/branch/${branch.id}/settings/`, { signal: abort }), (settings) => {
    saved = [...(settings ?? [])].sort((a, b) => a.week_day - b.week_day).map(dayOf);
    const draftKey = `hours-${branch.id}`;
    const draft = store.drafts.get(draftKey);
    store.drafts.delete(draftKey);
    editor = createHoursEditor(saved.map((day) => draft?.[day.week_day] ?? day), { onChange: watch });
    rescueWith(section, () => { const changed = changedDays(); if (changed.length > 0) store.drafts.set(draftKey, Object.fromEntries(changed.map((day) => [day.week_day, day]))); });
    replace(body, draft && notice("info", t("Recuperamos los cambios que no habías guardado antes de que terminara la sesión.")), editor.el, report, h("div", { class: "panel-foot" }, save, undo, state));
    watch();
  });
  return section;
}

function drawBranches(section, redraw) {
  if (store.branches.length === 0) return replace(section, emptyState({ title: t("Empecemos por tu primera sucursal"), text: t("Con la dirección alcanza. Después la guía te ayuda con los horarios, las áreas y los puestos.") }));
  replace(section, h("ul", { class: "plain-list" }, store.branches.map((item) => h("li", { class: "line" },
      h("div", { class: "grow" }, item.id === store.branchId ? h("strong", null, item.address) : h("a", { href: link("/ajustes", { sucursal: item.id, seccion: "sucursales" }) }, item.address), item.id === store.branchId && h("span", { class: "cell-sub" }, t("La que estás viendo"))),
      iconButton(t("Editar {address}", { address: item.address }), "edit", () => openBranchDialog(item, redraw), { "data-focus-key": `b-${item.id}` }), iconButton(t("Eliminar {address}", { address: item.address }), "trash", () => removeBranch(item, redraw))))));
}

function openBranchDialog(branch, redraw) {
  const address = textField({ name: "address", label: t("Dirección"), value: branch?.address ?? "", maxlength: 255, placeholder: t("Av. Corrientes 1234, CABA"), autocomplete: "street-address", "data-autofocus": true });
  const form = createForm({
    draftKey: `branch-${branch?.id ?? "new"}`, fields: [address], submitLabel: branch ? t("Guardar") : t("Agregar sucursal"), foot: "dialog-foot", validate: (values) => ({ address: addressError(values.address) }),
    async onSubmit(values) {
      const text = values.address.trim();
      const saved = branch ? await patch(`/branch/${branch.id}`, { address: text }) : await post("/branch/", { address: text, company_id: store.me.company.id });
      updateBranches([...store.branches.filter((item) => item.id !== saved.id), saved]);
      dialog.close({ force: true });
      toast(branch ? t("Sucursal guardada.") : t("Sucursal agregada. Ahora la preparamos."));
      redraw();
      if (!branch) navigate("/guia", { sucursal: saved.id });
    },
  });
  const dialog = openDialog({ title: branch ? t("Editar sucursal") : t("Agregar sucursal"), size: "s", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
}

async function removeBranch(branch, redraw) {
  const done = await confirmDialog({
    title: t("¿Eliminar esta sucursal?"), message: branch.address,
    points: [t("Se borran su equipo, sus áreas, sus puestos y sus horarios."), t("Se borran todos sus turnos, los pasados y los futuros."), t("Se borran las horas marcadas acá, también las de quienes se pasaron a otra sucursal. En Alemania hay que guardarlas al menos dos años: descargalas antes desde Horas."), t("Sus encargados pierden el acceso: se borran sus cuentas."), t("No se puede deshacer.")],
    acknowledge: t("Entiendo que se borra todo lo de esta sucursal."), confirmLabel: t("Eliminar sucursal"), busyLabel: t("Eliminando…"), danger: true,
    action: () => del(`/branch/${branch.id}`).catch((error) => { if (error.status !== 404) throw error; }),
  });
  if (!done) return;
  const wasCurrent = branch.id === store.branchId;
  updateBranches(store.branches.filter((item) => item.id !== branch.id));
  toast(t("Sucursal eliminada."));
  if (!wasCurrent) return redraw();
  setLeaveGuard(null);
  refreshScreen();
}
