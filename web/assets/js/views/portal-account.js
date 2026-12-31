// The account of an employee: language, notices by email, password and their own data.
import { get, patch, post } from "../api.js";
import { download } from "../csv.js";
import { h, replace } from "../dom.js";
import { checkField, choiceField, selectField } from "../forms.js";
import { LANGUAGES, language, t, useLanguage } from "../i18n.js";
import { leaveSession } from "../main.js";
import { askLogout } from "../brand.js";
import { startSession, store } from "../store.js";
import { button, pageHead, toast } from "../ui.js";
import { emailForm, legalLinks, passwordForm } from "./auth.js";
import { pushField } from "./push-field.js";

/** Runs an action of a button once at a time, and shows its error. */
export async function once(target, action) {
  if (target.getAttribute("aria-disabled") === "true") return;
  target.setAttribute("aria-disabled", "true");
  try { await action(); } catch (error) {
    if (error.name !== "ApiError") throw error;
    toast(error.message, "bad");
  } finally { target.removeAttribute("aria-disabled"); }
}

export function mount(main) {
  const { me } = store;
  const hasEmail = me.email.includes("@");
  const save = async (change) => startSession(await patch("/auth/preferences", change));

  const lang = selectField({ name: "language", label: t("Idioma"), options: LANGUAGES.map(([value, label]) => ({ value, label })), value: language() });
  lang.input.addEventListener("change", () => once(lang.input, async () => {
    await save({ language: lang.value });
    useLanguage(lang.value);
  }));
  const mails = checkField({ name: "mails", label: t("Avisarme por correo cuando cambien mis turnos o respondan un pedido"), value: hasEmail && me.email_notifications, hint: !hasEmail ? t("Para recibir avisos por correo, agregá primero una dirección.") : me.is_verified ? null : t("Todavía no verificaste tu dirección, así que no te mandamos correos.") });
  mails.input.disabled = !hasEmail;
  mails.input.addEventListener("change", async () => {
    const wanted = mails.value;
    await once(mails.input, async () => { await save({ email_notifications: wanted }); toast(t("Guardado.")); });
    mails.value = store.me.email_notifications;
  });
  const verify = hasEmail && !me.is_verified && store.config.email_verification && button(t("Mandar el enlace de verificación"), { onClick: () => once(verify, async () => { await post("/auth/resend-my-verification"); toast(t("Listo, el correo está en camino.")); }) });
  const theme = choiceField({ name: "theme", legend: t("Tema"), value: window.gsTheme.get(), options: [["system", t("Como el dispositivo")], ["light", t("Claro")], ["dark", t("Oscuro")]].map(([value, label]) => ({ value, label: label })) });
  theme.el.addEventListener("change", () => window.gsTheme.set(theme.value));

  const password = passwordForm({ submitLabel: t("Cambiar contraseña"), onDone: (next) => { startSession(next); toast(t("Contraseña cambiada. Las otras sesiones se cerraron.")); } });
  const email = store.config.email_verification && emailForm({ onDone: (address) => toast(t("Mandamos un enlace a {email}. Abrilo para terminar el cambio.", { email: address })) });
  const data = button(t("Descargar mis datos"), { iconName: "download", onClick: () => once(data, async () => download("gastroscheduler.json", JSON.stringify(await get("/me/export"), null, 2), "application/json")) });
  const fact = (name, value) => h("div", null, h("dt", null, name), h("dd", null, value));

  replace(main, pageHead(t("Mi cuenta")), h("div", { class: "stack-l" },
    h("section", { class: "panel" }, h("h2", null, t("Tus datos")), h("dl", { class: "facts" }, fact(t("Nombre"), me.employee_name), fact(t("Empresa"), me.company.name), fact(t("Entrás con"), me.email)), verify),
    h("section", { class: "panel" }, h("h2", null, t("Preferencias")), lang.el, pushField({ hint: t("Turnos nuevos, cambios y pedidos para cubrir, aunque la app esté cerrada.") }), mails.el, theme.el),
    h("details", { class: "panel fold-panel" }, h("summary", null, t("Cambiar contraseña")), password.el),
    email && h("details", { class: "panel fold-panel" }, h("summary", null, t("Cambiar el correo")), h("p", { class: "muted" }, t("Mandamos un enlace a la dirección nueva. El cambio vale cuando lo abras.")), email.el),
    h("section", { class: "panel" }, h("h2", null, t("Tus datos personales")), h("p", { class: "muted" }, t("Descargá tus turnos, horas, ausencias, pedidos y avisos. No trae lo que cobrás ni las notas internas: eso pedíselo a tu empresa, que es la responsable de tus datos, igual que corregir o borrar algo.")), h("div", null, data)),
    h("div", null, button(t("Salir"), { iconName: "logout", onClick: () => askLogout(leaveSession) })),
    legalLinks()));
  return null;
}
