// Sección de Ajustes, tu cuenta: datos de la sesión, contraseña, tema y salir.
import { post } from "../api.js";
import { confirmDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { choiceField } from "../forms.js";
import { leaveSession } from "../main.js";
import { currentBranch, isOwner, startSession, store } from "../store.js";
import { button, toast } from "../ui.js";
import { passwordForm } from "./auth.js";

export function accountSection(content) {
  const password = passwordForm({ submitLabel: "Cambiar contraseña", onDone: (me) => { startSession(me); toast("Contraseña cambiada. Las otras sesiones se cerraron."); } });
  const theme = choiceField({ name: "theme", legend: "Tema", value: window.gsTheme.get(), options: [{ value: "system", label: "Como el dispositivo" }, { value: "light", label: "Claro" }, { value: "dark", label: "Oscuro" }] });
  theme.el.addEventListener("change", () => window.gsTheme.set(theme.value));

  const logout = () => confirmDialog({
    title: "¿Salir de todos los dispositivos?",
    message: "Salir cierra todas las sesiones de esta cuenta, también en otros teléfonos y computadoras.",
    confirmLabel: "Salir", busyLabel: "Saliendo…",
    action: () => post("/auth/logout").catch((error) => { if (error.status !== 401) throw error; }),
  }).then((done) => { if (done) leaveSession(); });

  replace(content, h("div", { class: "columns" },
    h("section", { class: "panel" }, h("h2", null, "Tus datos"),
      h("dl", { class: "facts" },
        h("div", null, h("dt", null, "Correo"), h("dd", null, store.me.email)),
        h("div", null, h("dt", null, "Empresa"), h("dd", null, store.me.company.name)),
        h("div", null, h("dt", null, "Acceso"), h("dd", null, isOwner() ? "Dueño, ve todas las sucursales" : `Encargado de ${currentBranch()?.address ?? "una sucursal"}`))),
      theme.el,
      h("div", { class: "panel-foot" }, button("Salir", { iconName: "logout", onClick: logout }), h("p", { class: "muted" }, "Cierra la sesión en todos los dispositivos."))),
    h("section", { class: "panel" }, h("h2", null, "Cambiar contraseña"), h("p", { class: "muted" }, "Se cierran las demás sesiones; esta sigue abierta."), password.el)));
}
