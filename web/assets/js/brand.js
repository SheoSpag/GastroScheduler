// What the frame of every kind of account shares.
import { post } from "./api.js";
import { confirmDialog } from "./dialogs.js";
import { h } from "./dom.js";
import { t } from "./i18n.js";

export const brandMark = () => h("span", { class: "brand-mark", "aria-hidden": "true" }, h("i"), h("i"), h("i"));

export function askLogout(onLeave) {
  confirmDialog({
    title: t("¿Salir de todos los dispositivos?"), message: t("Salir cierra todas las sesiones de esta cuenta, también en otros teléfonos y computadoras."),
    confirmLabel: t("Salir"), busyLabel: t("Saliendo…"), action: () => post("/auth/logout").catch((error) => { if (error.status !== 401) throw error; }),
  }).then((done) => { if (done) onLeave(); });
}
