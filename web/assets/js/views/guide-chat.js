// The chat of the guide. It fills in the same draft as the questions: the server checks what the assistant understood.
import { isAbort } from "../api.js";
import { h, replace } from "../dom.js";
import { number, t } from "../i18n.js";
import { button, notice } from "../ui.js";

const HELLO = `${t("Hola. Soy el asistente automático de GastroScheduler. Contame cómo funciona tu restaurante, como te salga, y voy armando la configuración.")}\n`;
const greeting = ({ hours, areas }) => HELLO + (!hours ? t("¿Qué días abrís y de qué hora a qué hora?")
  : areas.length === 0 ? t("Los días y horarios ya están cargados. ¿Qué áreas tenés y qué puestos hay en cada una?")
    : t("Esta sucursal ya tiene horarios y áreas, y eso no se cambia acá, pero podés sumar lo que falte. ¿Qué querés agregar?"));
const LIMITS = {
  messages: t("Llegaste al máximo de mensajes de esta charla."),
  budget: t("Por ahora no se puede seguir charlando."),
  off: t("El asistente no está disponible."),
};
const FEW_LEFT = 10;

/** `send(text)` answers when the draft has what was said, or fails and nothing has changed. */
export function createChat({ guide, text = "", send, onSteps, onReview }) {
  let waiting = ""; // what is being answered
  const log = h("ol", { class: "chat-log", role: "log", "aria-label": t("Charla con el asistente"), tabIndex: 0 });
  const report = h("div", { role: "alert" });
  const input = h("textarea", { rows: 2, autocomplete: "off", "aria-label": t("Tu mensaje"), data: { focusKey: "chat" } });
  const left = h("p", { class: "muted small" });
  const submit = button(t("Enviar"), { kind: "primary", "data-focus-key": "chat-send", onClick: say });
  const form = h("div", { class: "chat-form" }, input, submit);
  const end = h("div", { class: "actions" });
  const el = h("section", { class: "panel chat", "aria-label": t("Asistente") }, log, end, report, form,
    h("div", { class: "chat-notes" }, h("p", { class: "muted small" }, t("Contesta una inteligencia artificial (Claude, de Anthropic) y se puede equivocar: antes de guardar ves un resumen. No escribas nombres de personas, sueldos ni ausencias.")), left));

  input.addEventListener("keydown", (event) => { if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); say(); } });

  const bubble = (role, text, extra) => h("li", { class: ["chat-line", `is-${role}`, extra] }, h("span", { class: "sr-only" }, role === "user" ? `${t("Vos:")} ` : `${t("Asistente:")} `), h("p", null, text));

  function draw(pending = null) {
    const { messages, assistant, problems, existing } = guide();
    replace(log, bubble("assistant", greeting(existing)), messages.map((message) => bubble(message.role, message.text)), pending && [bubble("user", pending), bubble("assistant", t("Pensando…"), "is-waiting")]);
    form.hidden = !assistant.available && !pending;
    input.placeholder = messages.length > 0 || pending ? t("Escribí tu respuesta") : t("Abrimos de martes a domingo, a la noche…");
    input.maxLength = assistant.max_length || 1000;
    left.textContent = assistant.available && assistant.messages_left <= FEW_LEFT ? (assistant.messages_left === 1 ? t("Te queda 1 mensaje.") : t("Te quedan {n} mensajes.", { n: number(assistant.messages_left) })) : "";
    const complete = messages.length > 0 && problems.length === 0;
    replace(end, !pending && complete && button(t("Ver el resumen"), { kind: "primary", "data-focus-key": "chat-review", onClick: onReview }));
    if (!assistant.available && !pending) replace(report, notice("warn", h("div", { class: "stack" }, h("p", null, LIMITS[assistant.reason] ?? LIMITS.off, complete ? ` ${t("Lo que contaste ya está en el resumen.")}` : ` ${t("Lo que contaste queda: lo que falta se completa con las preguntas.")}`), !complete && h("div", null, button(t("Seguir con las preguntas"), { kind: "primary", onClick: onSteps })))));
    toEnd();
  }

  const toEnd = () => { log.scrollTop = log.scrollHeight; };

  async function say() {
    const text = input.value.trim();
    if (!text || waiting) return;
    waiting = text;
    submit.setAttribute("aria-disabled", "true");
    replace(report);
    input.value = "";
    draw(text);
    try {
      await send(text);
      waiting = "";
      draw();
    } catch (error) {
      waiting = "";
      if (isAbort(error)) return;
      if (error.name !== "ApiError") throw error;
      if (!el.isConnected) return;
      input.value = input.value.trim() ? `${text}\n${input.value}` : text; // it is not lost, and it can be sent again
      draw();
      if (guide().assistant.available) replace(report, notice("bad", h("div", { class: "stack" }, h("p", null, error.message), h("div", null, button(t("Seguir con las preguntas"), { onClick: onSteps })))));
      toEnd();
      form.scrollIntoView({ block: "nearest" });
    } finally { submit.removeAttribute("aria-disabled"); }
  }

  input.value = text;
  draw();
  return { el, draw, unsent: () => waiting || input.value, focus: () => (form.hidden ? log : input).focus({ preventScroll: true }), toEnd };
}
