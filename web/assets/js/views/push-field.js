// The switch for the notices of this device, for everybody. Without them in the server, it does not appear.
import { h, replace } from "../dom.js";
import { t } from "../i18n.js";
import { pushState, turnPushOff, turnPushOn } from "../push.js";
import { store } from "../store.js";
import { notice, toast } from "../ui.js";

const WHY = () => ({
  denied: t("Este navegador tiene bloqueados los avisos de la app. Permitilos en los ajustes del sitio y volvé a esta pantalla."),
  install: t("En el iPhone hay que agregar la app a la pantalla de inicio: tocá Compartir y después «Agregar a inicio». Abrila desde ahí y activá los avisos."),
  none: t("Este navegador no puede recibir avisos con la app cerrada."),
});

export function pushField({ hint }) {
  const el = h("div", { class: "field" });
  if (!store.config.push_key) return null;
  const input = h("input", { type: "checkbox", disabled: true });
  const more = h("div");
  replace(el, h("label", { class: "toggle-row" }, input, h("span", null, t("Recibir avisos en este dispositivo"), h("span", { class: "cell-sub" }, hint))), more);

  const draw = (state) => {
    input.checked = state === "on";
    input.disabled = !["on", "off"].includes(state);
    replace(more, WHY()[state] && notice(state === "none" ? "info" : "warn", WHY()[state]));
  };
  input.addEventListener("change", async () => {
    const wanted = input.checked;
    input.disabled = true;
    try {
      if (wanted) {
        const state = await turnPushOn();
        draw(state);
        if (state === "on") toast(t("Listo: los avisos llegan a este dispositivo."));
      } else { await turnPushOff(); draw("off"); toast(t("Este dispositivo ya no recibe avisos.")); }
    } catch (error) {
      draw(wanted ? "off" : await pushState());
      toast(error.name === "ApiError" ? error.message : t("El navegador no pudo activar los avisos. Probá de nuevo más tarde."), "bad");
    }
  });
  pushState().then(draw, () => draw("none"));
  return el;
}
