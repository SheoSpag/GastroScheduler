// Sección de Ajustes, tu cuenta: datos de la sesión, correo, contraseña, tema y salir.
import { h, replace } from "../dom.js";
import { choiceField, selectField } from "../forms.js";
import { leaveSession } from "../main.js";
import { askLogout } from "../shell.js";
import { currentBranch, isOwner, startSession, store } from "../store.js";
import { button, toast } from "../ui.js";
import { patch } from "../api.js";
import { LANGUAGES, language, t, useLanguage } from "../i18n.js";
import { emailForm, legalLinks, passwordForm } from "./auth.js";
import { once } from "./portal-account.js";
import { pushField } from "./push-field.js";

export function accountSection(content) {
  const password = passwordForm({ submitLabel: "Cambiar contraseña", onDone: (me) => { startSession(me); toast("Contraseña cambiada. Las otras sesiones se cerraron."); } });
  // Without mail the new address cannot be verified, and the server does not accept the change.
  const email = store.config.email_verification && emailForm({ onDone: (address) => toast(`Mandamos un enlace a ${address}. Abrilo para terminar el cambio.`) });
  const theme = choiceField({ name: "theme", legend: "Tema", value: window.gsTheme.get(), options: [{ value: "system", label: "Como el dispositivo" }, { value: "light", label: "Claro" }, { value: "dark", label: "Oscuro" }] });
  theme.el.addEventListener("change", () => window.gsTheme.set(theme.value));

  const lang = selectField({ name: "language", label: t("Idioma"), options: LANGUAGES.map(([value, label]) => ({ value, label })), value: language(), hint: t("El de esta cuenta: el de la app y el de los correos que recibís. Cada persona elige el suyo.") });
  lang.input.addEventListener("change", () => once(lang.input, async () => {
    startSession(await patch("/auth/preferences", { language: lang.value }));
    useLanguage(lang.value);
  }));

  replace(content, h("div", { class: "columns" },
    h("div", { class: "stack-l" },
      h("section", { class: "panel" }, h("h2", null, "Tus datos"),
        h("dl", { class: "facts" },
          h("div", null, h("dt", null, "Correo"), h("dd", null, store.me.email)),
          h("div", null, h("dt", null, "Empresa"), h("dd", null, store.me.company.name)),
          h("div", null, h("dt", null, "Acceso"), h("dd", null, isOwner() ? "Dueño, ve todas las sucursales" : `Encargado de ${currentBranch()?.address ?? "una sucursal"}`))),
        lang.el, theme.el, pushField({ hint: t("Cuando alguien acepta cubrir un turno, aunque la app esté cerrada.") }),
        h("div", { class: "panel-foot" }, button("Salir", { iconName: "logout", onClick: () => askLogout(leaveSession) }), h("p", { class: "muted" }, "Cierra la sesión en todos los dispositivos."))),
      legalLinks()),
    h("div", { class: "stack-l" },
      h("section", { class: "panel" }, h("h2", null, "Cambiar contraseña"), h("p", { class: "muted" }, "Se cierran las demás sesiones; esta sigue abierta."), password.el),
      email && h("section", { class: "panel" }, h("h2", null, "Cambiar el correo"), h("p", { class: "muted" }, "Mandamos un enlace a la dirección nueva. El cambio vale cuando lo abras."), email.el))));
}
