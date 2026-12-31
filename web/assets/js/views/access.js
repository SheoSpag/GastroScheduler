// The access of an employee to their own shifts, and everything else about being or not being in the team.
import { del, get, patch, post } from "../api.js";
import { download } from "../csv.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { createForm, emailError, selectField, textField } from "../forms.js";
import { LANGUAGES, language as current } from "../i18n.js";
import { button, notice, toast } from "../ui.js";

export const ACCESS = {
  none: { text: "Sin acceso", kind: "plain" }, invited: { text: "Invitación sin abrir", kind: "warn" },
  active: { text: "Con acceso", kind: "good" }, disabled: { text: "Acceso cortado", kind: "bad" },
};

export const MAIL_FAILED = "No pudimos entregarle el último correo. Revisá la dirección, o pasale el enlace vos.";
const isEmail = (login) => Boolean(login?.includes("@"));

/** A text to hand over, with its button. */
function copyBox(text, label) {
  const state = h("span", { class: "muted", role: "status" });
  const input = h("input", { type: "text", readOnly: true, value: text, "aria-label": label, on: { focus: (event) => event.target.select() } });
  const copy = button("Copiar", { iconName: "copy", "aria-label": `Copiar ${label.toLowerCase()}`, onClick: async () => {
    try { await navigator.clipboard.writeText(text); state.textContent = "Copiado."; } catch {
      input.focus();
      state.textContent = document.execCommand("copy") ? "Copiado." : "Quedó seleccionado: copialo con el teclado.";
    }
  } });
  return h("div", { class: "stack" }, h("div", { class: "copy-box" }, input, copy), state);
}

export function openAccessDialog(person, { reload }) {
  const first = person.access === "none";
  const email = textField({ name: "email", label: "Correo", type: "email", inputmode: "email", autocapitalize: "none", spellcheck: "false", optional: true, value: isEmail(person.login) ? person.login : "", hint: "Con correo puede recibir avisos y recuperar su contraseña. Sin correo entra con un usuario que le damos." });
  const language = selectField({ name: "language", label: "En qué idioma lo va a ver", options: LANGUAGES.map(([value, label]) => ({ value, label })), value: current() });
  const remove = !first && button("Quitar acceso", { kind: "quiet-danger", iconName: "close", onClick: async () => {
    if (form.busy) return;
    const done = await confirmDialog({
      title: `¿Quitarle el acceso a ${person.name}?`, message: "Se cierran sus sesiones y deja de ver sus turnos. Sigue en el equipo, con todos sus datos.", confirmLabel: "Quitar acceso", busyLabel: "Quitando…", danger: true,
      action: () => del(`/employee/${person.id}/access`),
    });
    if (done) { dialog.close({ force: true }); toast(`${person.name} ya no puede entrar.`); reload(); }
  } });
  const form = createForm({
    fields: [email, language], onStale: reload, foot: "dialog-foot", secondary: remove || [], submitLabel: first ? "Crear acceso" : "Dar un enlace nuevo", busyLabel: "Creando…",
    validate: (values) => ({ email: values.email.trim() ? emailError(values.email) : null }),
    async onSubmit(values) {
      const result = await post(`/employee/${person.id}/invite`, { email: values.email.trim() || null, language: values.language });
      reload();
      setTimeout(() => show(result));
    },
  });
  const body = h("div", { class: "stack-l" },
    h("p", { class: "muted" }, "Ve en su teléfono solo sus propios turnos publicados, pide vacaciones o días libres y recibe los avisos. No ve sueldos ni datos de nadie más."),
    !first && notice(person.access === "active" ? "info" : "warn", person.access === "active" ? `Ya entra con ${person.login}. Si perdió la contraseña, un enlace nuevo le deja elegir otra: la actual deja de servir y se cierran sus sesiones.` : `Tiene una invitación para ${person.login} y todavía no eligió su contraseña. Un enlace nuevo anula el anterior.`),
    person.mail_failed && notice("warn", MAIL_FAILED),
    form.el);
  const dialog = openDialog({ title: `Acceso de ${person.name}`, body, isDirty: form.isDirty, isBusy: () => form.busy });

  function show({ login, sent, link }) {
    replace(body,
      sent ? notice("good", `Mandamos la invitación a ${login}. El enlace sirve por 7 días.`)
        : [h("p", null, `Pasale este enlace a ${person.name} por el medio que usen. Al abrirlo elige su contraseña. Sirve por 7 días y una sola vez.`), copyBox(link, "Enlace de invitación"),
          h("p", null, "Después entra siempre con ", isEmail(login) ? "su correo" : "este usuario", ": ", h("strong", null, login)),
          notice("warn", "Quien tenga el enlace puede entrar como esa persona: mandáselo solo a ella.")],
      h("div", { class: "dialog-foot" }, button("Listo", { kind: "primary", onClick: () => dialog.close({ force: true }) })));
    body.querySelector(".dialog-foot .btn")?.focus();
  }
}

export async function downloadPerson(person) {
  try { download(`datos-${person.id}.json`, JSON.stringify(await get(`/employee/${person.id}/export`), null, 2), "application/json"); toast(`Datos de ${person.name} descargados.`); } catch (error) {
    if (error.name !== "ApiError") throw error;
    toast(error.message, "bad");
  }
}

/** Resolves to true once it is done. */
export async function setActive(person, active) {
  const done = await confirmDialog({
    title: active ? `¿Reactivar a ${person.name}?` : `¿Desactivar a ${person.name}?`,
    message: active ? "Vuelve al equipo con los puestos que tenía. Si necesita entrar a la app, dale acceso de nuevo." : "Para quien ya no trabaja acá, o no por ahora.",
    points: active ? [] : ["No recibe turnos y deja de aparecer en las listas para elegir.", "Pierde el acceso a la app.", "Se conservan sus datos y su historial de turnos. Podés reactivarla cuando quieras."],
    confirmLabel: active ? "Reactivar" : "Desactivar", busyLabel: "Guardando…", danger: !active,
    action: () => patch(`/employee/${person.id}`, { is_active: active }),
  });
  if (done) toast(active ? `${person.name} volvió al equipo.` : `${person.name} quedó como persona inactiva.`);
  return done;
}
