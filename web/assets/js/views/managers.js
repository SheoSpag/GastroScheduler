// Sección de Ajustes, encargados (solo dueño): accesos por sucursal, con contraseña temporal que se muestra una única vez.
import { del, listAll, patch, post } from "../api.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { createForm, emailError, selectField, textField } from "../forms.js";
import { icon } from "../icons.js";
import { store } from "../store.js";
import { button, createLoader, emptyState, linkButton, notice, toast } from "../ui.js";

const branchOptions = () => store.branches.map((branch) => ({ value: branch.id, label: branch.address }));
/** Without a mail provider on the server nobody has to verify their address. */
const mustVerify = (manager) => store.config.email_verification && !manager.is_verified;
const addressOf = (id) => store.branches.find((branch) => branch.id === id)?.address ?? "Sucursal eliminada";

export function managersSection(content, { signal, actions }) {
  const body = h("div");
  const load = createLoader(body, { signal, rows: 4 });
  const noBranches = store.branches.length === 0;
  const add = button("Agregar encargado", { kind: "primary", iconName: "plus", "data-focus-key": "add", onClick: openCreate });
  if (!noBranches) replace(actions, add);
  replace(content, body, permissions());
  if (noBranches) {
    replace(body, emptyState({ title: "Primero hace falta una sucursal", text: "Cada encargado entra a una sucursal.", actions: [linkButton("Crear sucursal", "#/ajustes?seccion=sucursales", "primary")] }));
    return;
  }

  const reload = (quiet = true) => load((abort) => listAll("/manager/", { signal: abort }), draw, { quiet });

  function draw(managers) {
    if (!managers?.length) {
      replace(body, emptyState({ title: "Todavía no hay encargados", text: "Si alguien más arma los turnos de una sucursal, dale su propio acceso en lugar de compartir tu contraseña." }));
      return;
    }
    const key = document.activeElement?.dataset?.focusKey;
    replace(body, h("div", { class: "table-wrap" }, h("table", { class: "list-table" }, h("caption", { class: "sr-only" }, "Encargados"),
      h("thead", null, h("tr", null, ["Correo", "Sucursal", "Estado"].map((text) => h("th", { scope: "col" }, text)), h("th", { scope: "col" }, h("span", { class: "sr-only" }, "Acciones")))),
      h("tbody", null, managers.map((manager) => h("tr", { class: !manager.is_active && "is-off" },
        h("th", { scope: "row" }, manager.email),
        h("td", { "data-label": "Sucursal" }, addressOf(manager.branch_id)),
        h("td", { "data-label": "Estado" }, !manager.is_active ? h("span", { class: "text-bad" }, "Deshabilitado") : mustVerify(manager) ? "Falta que verifique su correo" : manager.must_change_password ? "Con contraseña temporal" : "Activo"),
        h("td", { class: "row-buttons" },
          store.branches.length > 1 && button("Cambiar sucursal", { kind: "quiet", "data-focus-key": `m-${manager.id}`, "aria-label": `Cambiar la sucursal de ${manager.email}`, onClick: () => openMove(manager) }),
          button("Nueva contraseña", { kind: "quiet", "aria-label": `Dar una contraseña nueva a ${manager.email}`, "data-focus-key": `p-${manager.id}`, onClick: () => reset(manager) }),
          button(manager.is_active ? "Deshabilitar" : "Habilitar", { kind: "quiet", "aria-label": `${manager.is_active ? "Deshabilitar" : "Habilitar"} a ${manager.email}`, "data-focus-key": `t-${manager.id}`, onClick: () => toggle(manager) }),
          button("Eliminar", { kind: "quiet-danger", "aria-label": `Eliminar a ${manager.email}`, onClick: () => remove(manager) }))))))));
    if (key) document.querySelector(`main [data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function openCreate() {
    const email = textField({ name: "email", label: "Correo", type: "email", inputmode: "email", autocapitalize: "none", spellcheck: "false", "data-autofocus": true });
    const branch = selectField({ name: "branch_id", label: "Sucursal", options: branchOptions(), value: store.branchId });
    const form = createForm({
      draftKey: "manager-new", fields: [email, branch], submitLabel: "Crear acceso", busyLabel: "Creando…", foot: "dialog-foot", validate: (values) => ({ email: emailError(values.email) }),
      async onSubmit(values) {
        const result = await post("/manager/", { email: values.email.trim(), branch_id: Number(values.branch_id) });
        dialog.close({ force: true });
        reload();
        showPassword(result, "Acceso creado");
      },
    });
    const dialog = openDialog({ title: "Agregar encargado", size: "s", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
  }

  function showPassword({ manager, temporary_password: password }, title) {
    const status = h("p", { role: "status", class: "muted" });
    const output = h("output", { class: "secret", tabIndex: 0, "aria-label": "Contraseña temporal" }, password);
    const copy = button("Copiar contraseña", { kind: "primary", iconName: "copy", "data-autofocus": true, onClick: async () => {
      try {
        await navigator.clipboard.writeText(password);
        status.textContent = "Copiada.";
      } catch {
        getSelection().selectAllChildren(output);
        status.textContent = "El navegador no dejó copiarla. Quedó seleccionada: copiala con el teclado.";
      }
    } });
    const dialog = openDialog({
      title, size: "s", body: h("div", { class: "stack-l" }, h("p", null, "Pasale estos datos a ", h("strong", null, manager.email), ". Al entrar va a tener que elegir su propia contraseña."), output, h("div", { class: "actions" }, copy, status),
        mustVerify(manager) && h("p", null, "También le mandamos un correo: antes de entrar tiene que abrir ese enlace para verificar la dirección."),
        notice("warn", "No se vuelve a mostrar. Si se pierde, generá una nueva."), h("div", { class: "dialog-foot" }, button("Ya la guardé", { onClick: () => dialog.close() }))),
    });
  }

  function openMove(manager) {
    const branch = selectField({ name: "branch_id", label: "Sucursal", options: branchOptions(), value: manager.branch_id });
    const form = createForm({
      onStale: reload, fields: [branch], submitLabel: "Cambiar sucursal", foot: "dialog-foot",
      async onSubmit(values) {
        if (Number(values.branch_id) !== manager.branch_id) await patch(`/manager/${manager.id}`, { branch_id: Number(values.branch_id) });
        dialog.close({ force: true });
        toast(`${manager.email} ahora maneja ${addressOf(Number(values.branch_id))}.`);
        reload();
      },
    });
    const dialog = openDialog({ title: `Sucursal de ${manager.email}`, size: "s", body: [h("p", { class: "muted" }, "Deja de ver la sucursal anterior."), form.el], isDirty: form.isDirty, isBusy: () => form.busy });
  }

  async function toggle(manager) {
    const off = manager.is_active;
    const done = await confirmDialog({
      title: off ? `¿Deshabilitar a ${manager.email}?` : `¿Habilitar a ${manager.email}?`, message: off ? "Se cierran sus sesiones y no puede volver a entrar hasta que lo habilites. No se borra nada de la sucursal." : "Va a poder entrar otra vez con su contraseña.",
      confirmLabel: off ? "Deshabilitar" : "Habilitar", danger: off, onStale: reload, action: () => patch(`/manager/${manager.id}`, { is_active: !off }),
    });
    if (done) { toast(off ? "Acceso deshabilitado." : "Acceso habilitado."); reload(); }
  }

  async function reset(manager) {
    let result = null;
    const done = await confirmDialog({
      title: `¿Dar una contraseña nueva a ${manager.email}?`, message: "La actual deja de servir y se cierran sus sesiones. Te mostramos una temporal para que se la pases.",
      confirmLabel: "Generar contraseña", busyLabel: "Generando…", onStale: reload, action: async () => { result = await post(`/manager/${manager.id}/reset-password`); },
    });
    if (done) { reload(); showPassword(result, "Contraseña nueva"); }
  }

  async function remove(manager) {
    const done = await confirmDialog({
      title: `¿Eliminar a ${manager.email}?`, message: "Pierde el acceso ahora mismo. El equipo y los turnos de la sucursal quedan como están.", confirmLabel: "Eliminar", busyLabel: "Eliminando…", danger: true,
      action: () => del(`/manager/${manager.id}`).catch((error) => { if (error.status !== 404) throw error; }),
    });
    if (done) { toast("Encargado eliminado."); reload(); }
  }

  reload(false);
}

/** What the server allows to each kind of account. */
const PERMISSIONS = [
  ["Turnos, equipo, ausencias, áreas y horarios de su sucursal", true], ["Generar y publicar la semana", true], ["Responder pedidos y escribirle al equipo", true], ["Dar acceso a la app a su equipo", true], ["Ver costos y análisis de su sucursal", true],
  ["Ver y manejar todas las sucursales", false], ["Crear y eliminar sucursales", false], ["Crear y quitar encargados", false], ["Cambiar las reglas y los datos de la empresa", false], ["Descargar todos los datos y ver la actividad", false],
];

function permissions() {
  const mark = (allowed) => h("td", null, h("span", { class: allowed ? "yes" : "no" }, icon(allowed ? "check" : "close", 18), h("span", { class: "sr-only" }, allowed ? "Sí" : "No")));
  return h("section", { class: "panel" }, h("h2", null, "Qué puede hacer cada uno"), h("table", { class: "mini-table perm-table" },
    h("thead", null, h("tr", null, h("th", { scope: "col" }, "Permiso"), h("th", { scope: "col" }, "Dueño"), h("th", { scope: "col" }, "Encargado"))),
    h("tbody", null, PERMISSIONS.map(([text, manager]) => h("tr", null, h("th", { scope: "row" }, text), mark(true), mark(manager))))),
    h("p", { class: "muted" }, "El equipo tiene su propio acceso, desde la ficha de cada persona: ve solo sus turnos publicados, sus ausencias y sus pedidos."));
}
