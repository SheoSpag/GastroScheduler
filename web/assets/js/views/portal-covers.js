// Shifts that somebody is asked to cover. It never says who is missing, nor why.
import { get, post } from "../api.js";
import { today, addDays } from "../dates.js";
import { h, replace } from "../dom.js";
import { sentence } from "../format.js";
import { day, inside, t } from "../i18n.js";
import { icon } from "../icons.js";
import { button, toast } from "../ui.js";

const DISMISSED = "gs-covers-seen";
const read = () => { try { return new Set(JSON.parse(localStorage.getItem(DISMISSED) ?? "[]")); } catch { return new Set(); } };

/** {el, refresh, isMissing}: whether it has never been read. */
export function coverCards({ signal, onSeen = () => {} }) {
  const el = h("div", { class: "stack" });
  let items = [];
  let isRead = false;
  const refresh = async () => {
    try { items = await get("/me/covers", { signal }); } catch (error) {
      if (error.name !== "ApiError" && error.name !== "AbortError") throw error;
      return;
    }
    isRead = true;
    draw();
    if (items.some((item) => item.status === "open")) onSeen();
  };

  async function answer(item, value, target) {
    if (target.getAttribute("aria-disabled") === "true") return;
    for (const one of el.querySelectorAll("button")) one.setAttribute("aria-disabled", "true");
    try {
      const next = await post(`/me/covers/${item.id}/answer`, { answer: value });
      items = items.map((one) => (one.id === item.id ? next : one));
      toast(value === "yes" ? t("Le avisamos a tu encargado que podés.") : t("Listo, anotamos que no podés."));
      draw();
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      toast(error.message, "bad");
      await refresh();
      draw();
    }
  }

  function hide(item) {
    try { localStorage.setItem(DISMISSED, JSON.stringify([...read(), item.id].slice(-50))); } catch { /* private mode: it comes back */ }
    items = items.filter((one) => one !== item);
    draw();
  }

  function draw() {
    const hidden = read();
    const hadFocus = el.contains(document.activeElement);
    replace(el, items.filter((item) => item.status === "open" || !hidden.has(item.id)).map(card));
    if (hadFocus && document.activeElement === document.body) (el.querySelector("button") ?? document.querySelector("main h1, main h2"))?.focus({ preventScroll: true });
  }

  function card(item) {
    const when = item.date === today() ? t("Hoy") : item.date === addDays(today(), 1) ? t("Mañana") : null;
    const date = when ? `${when}, ${inside(day(item.date))}` : sentence(day(item.date));
    const isOpen = item.status === "open";
    const title = item.status === "confirmed" ? t("Vas a cubrir este turno") : item.status === "closed" ? t("Ya no hace falta que vengas") : item.answer === "yes" ? t("Dijiste que podés cubrir") : item.answer === "no" ? t("Dijiste que no podés cubrir") : t("¿Podés cubrir este turno?");
    return h("section", { class: ["cover-card", `is-${item.status}`, isOpen && !item.answer && "is-new"] },
      h("h2", null, icon(item.status === "confirmed" ? "check" : item.status === "closed" ? "info" : "team", 20), title),
      h("p", { class: "cover-when" }, h("strong", null, date), h("span", null, `${item.start_date_time.slice(11, 16)} – ${item.end_date_time.slice(11, 16)}`)),
      h("p", null, [item.role, item.area !== item.role && item.area].filter(Boolean).join(", "), h("span", { class: "cell-sub" }, item.branch)),
      isOpen && item.answer === "yes" && h("p", { class: "muted" }, t("Todavía no está confirmado: tu encargado elige y te avisa.")),
      item.status === "confirmed" && h("p", { class: "muted" }, t("Ya está en tu semana.")),
      item.status === "closed" && h("p", { class: "muted" }, t("Tu encargado ya no busca a nadie para este turno. Gracias por ofrecerte.")),
      isOpen ? h("div", { class: "actions" },
        item.answer !== "yes" && button(t("Sí, puedo"), { kind: "primary", iconName: "check", onClick: (event) => answer(item, "yes", event.currentTarget) }),
        item.answer !== "no" && button(item.answer === "yes" ? t("Al final no puedo") : t("No puedo"), { onClick: (event) => answer(item, "no", event.currentTarget) }))
        : h("div", { class: "actions" }, button(t("Entendido"), { kind: "quiet", onClick: () => hide(item) })));
  }

  refresh();
  return { el, refresh, isMissing: () => !isRead };
}
