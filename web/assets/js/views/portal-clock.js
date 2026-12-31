// Marking that one starts working, stops for a while and leaves. To start or leave they have to be at the branch: the
// server knows it by the network, or by where the telephone says it is. If neither works, a manager says.
import { get, post } from "../api.js";
import { minutesFrom } from "../dates.js";
import { confirmDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { duration } from "../format.js";
import { t } from "../i18n.js";
import { icon } from "../icons.js";
import { LocationError, locate } from "../location.js";
import { store } from "../store.js";
import { button, errorState, notice, toast } from "../ui.js";

const TICK_MS = 20_000;
const NEEDS_PLACE = "Your location is needed to know that you are at the branch";
/** What a manager can solve: the rest are mistakes of another kind. */
const CAN_ASK = new Set([NEEDS_PLACE, "Your telephone does not know well enough where it is", "You are not on the network of the branch", "You are too far from the branch"]);
const at = (time) => time.slice(11, 16);

/** Too long at work: they may have gone home without saying it. The server has a manager look at it too. */
const LONG = 12 * 60;
const LATE = 3 * 60;
/** Whether what was sent is done, when the answer got lost on its way. */
const isDone = { start: (entry) => Boolean(entry), end: (entry) => !entry, break: (entry) => Boolean(entry && resting(entry)), resume: (entry) => Boolean(entry && !resting(entry)) };
const resting = (entry) => { const last = entry.breaks.at(-1); return last && !last.ended_at ? last : null; };

/** {el, refresh, isMissing}. The element is empty where the time clock is not in use. */
export function clockCard({ signal, onChange = () => {} }) {
  const el = h("div");
  if (!store.me.clock_enabled) return { el, refresh: async () => {}, isMissing: () => false };
  let state = null;
  let readAt = 0;
  let problem = null; // {message, action} of the last try
  let busy = "";
  let retried = false; // the button that had the focus is gone

  const keep = (next) => { state = next; readAt = Date.now(); };
  const refresh = async () => {
    try { keep(await get("/me/clock", { signal })); } catch (error) {
      if (error.name !== "ApiError" && error.name !== "AbortError") throw error;
      if (!state && !signal.aborted && error.name === "ApiError" && error.status !== 401) replace(el, errorState(error, () => { retried = true; return refresh(); }));
      return;
    }
    draw();
  };
  const timer = setInterval(() => { if (state?.entry && document.visibilityState === "visible") draw(); }, TICK_MS);
  signal.addEventListener("abort", () => clearInterval(timer));

  /** Sends it; only if the network does not say it, asks the telephone where it is. */
  async function mark(action, { ask = false } = {}) {
    if (busy) return;
    busy = action;
    problem = null;
    let late = false; // it has to be approved
    draw();
    const done = () => {
      toast({ start: t("Entrada marcada. ¡Buen turno!"), end: late ? t("Salida anotada. Tu encargado la tiene que aprobar.") : t("Salida marcada. ¡Hasta la próxima!"), break: t("Pausa empezada."), resume: t("Pausa terminada.") }[action]);
      onChange();
    };
    const send = (body) => post(`/me/clock/${action}`, body);
    const needsPlace = action === "start" || action === "end";
    try {
      if (!needsPlace) keep(await send());
      else if (ask) keep(await send({ ask: true }));
      else if (state.by_network) {
        keep(await send({}).catch(async (error) => { if (error.code !== NEEDS_PLACE) throw error; return send(await locate()); }));
      } else keep(await send(await locate()));
      late = state.has_to_be_approved;
      done();
    } catch (error) {
      if (error.name !== "ApiError" && !(error instanceof LocationError)) throw error;
      if (error.status === 0) {
        const next = await get("/me/clock", { signal }).catch(() => null);
        if (next && isDone[action](next.entry)) { keep(next); late = ask; return void done(); }
      }
      problem = { action, message: error.message, canAsk: error instanceof LocationError || CAN_ASK.has(error.code) };
      if (error.status === 409 && !problem.canAsk) await refresh(); // it was marked from another device
    } finally {
      busy = "";
      if (!signal.aborted) draw();
    }
  }

  async function leave() {
    const done = await confirmDialog({ title: t("¿Terminaste de trabajar?"), message: t("Se marca la salida con la hora de ahora."), confirmLabel: t("Marcar salida"), cancelLabel: t("Todavía no") });
    if (done) mark("end");
  }

  function draw() {
    if (!state) return;
    const { entry, shift } = state;
    if (!entry && !state.enabled) return void replace(el); // it was turned off
    const key = el.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
    const label = (text, action) => (busy === action ? t("Un momento…") : text);
    const act = (text, action, options) => button(label(text, action), { ...options, "aria-disabled": busy ? "true" : undefined, "data-focus-key": `clock-${action}` });
    replace(el, h("section", { class: ["clock-card", entry && (resting(entry) ? "is-resting" : "is-running")], "aria-label": t("Fichaje") },
      entry ? running(entry, act) : state.last ? left(act) : waiting(shift, act),
      problem && h("div", { role: "alert" }, notice("warn", h("div", { class: "stack" }, h("p", null, problem.message),
        problem.canAsk && [h("p", null, problem.action === "start" ? t("Si ya estás trabajando, pedí que te lo aprueben: queda anotada la hora de ahora y tu encargado la revisa.") : t("Si ya terminaste, pedí que te lo aprueben: queda anotada la hora de ahora y tu encargado la revisa.")),
          h("div", { class: "actions" }, button(t("Probar de nuevo"), { "data-focus-key": "clock-again", onClick: () => mark(problem.action) }), button(t("Pedir aprobación"), { "data-focus-key": "clock-ask", onClick: () => mark(problem.action, { ask: true }) }))]),
      { title: problem.action === "start" ? t("No se marcó la entrada") : problem.action === "end" ? t("No se marcó la salida") : t("No se guardó") })))); 
    // Not on the button that starts another day: one more Enter would press it
    if (key || retried) (el.querySelector(`[data-focus-key="${CSS.escape(key ?? "")}"]`) ?? el.querySelector("h2"))?.focus({ preventScroll: true });
    retried = false;
  }

  function left(act) {
    return [
      h("div", null, h("h2", { tabIndex: -1, "data-focus-key": "clock-title" }, t("Ya marcaste la salida")), h("p", null, t("Trabajaste de {from} a {to}. Si volvés a trabajar, marcá la entrada de nuevo.", { from: at(state.last.started_at), to: at(state.last.ended_at) }))),
      act(t("Marcar entrada"), "start", { iconName: "clock", class: "is-big", onClick: () => mark("start") }),
    ];
  }

  function waiting(shift, act) {
    return [
      h("div", null, h("h2", { tabIndex: -1, "data-focus-key": "clock-title" }, t("¿Ya llegaste?")),
        h("p", null, shift ? t("Tu turno es de {from} a {to}, {where}.", { from: at(shift.start_date_time), to: at(shift.end_date_time), where: shift.role || shift.area }) : state.is_early ? t("Todavía falta para tu turno. Si marcás la entrada ahora, tu encargado la tiene que aprobar.") : t("Ahora no tenés un turno publicado. Si marcás la entrada, tu encargado la tiene que aprobar."))),
      act(t("Marcar entrada"), "start", { kind: "primary", iconName: "clock", class: "is-big", onClick: () => mark("start") }),
      h("p", { class: "clock-note" }, state.by_location ? (state.by_network ? t("Sirve estar conectado al wifi del trabajo o estar cerca de la sucursal. Tu ubicación se usa solo en ese momento y no se guarda.") : t("Tenés que estar en la sucursal. Tu ubicación se usa solo en ese momento y no se guarda.")) : t("Tenés que estar conectado al wifi del trabajo.")),
    ];
  }

  function running(entry, act) {
    // The clock of the server, which is the one that counts
    const date = state.now.slice(0, 10);
    const minutes = minutesFrom(date, state.now) + (Date.now() - readAt) / 60_000;
    const since = (time) => Math.max(0, minutes - minutesFrom(date, time));
    const pause = resting(entry);
    const rested = entry.breaks.reduce((sum, item) => sum + (item.ended_at ? minutesFrom(date, item.ended_at) - minutesFrom(date, item.started_at) : 0), 0);
    const isForgotten = since(entry.started_at) > LONG || (entry.planned_end && minutes - minutesFrom(date, entry.planned_end) > LATE);
    const worked = Math.max(0, since(entry.started_at) - rested - (pause ? since(pause.started_at) : 0));
    return [
      h("div", null, h("h2", { tabIndex: -1, "data-focus-key": "clock-title" }, pause ? t("Estás en pausa") : t("Estás trabajando")),
        h("p", { class: "clock-time" }, pause ? duration(since(pause.started_at)) : duration(worked)),
        h("p", null, pause ? t("Pausa desde las {from}. Trabajaste {worked}.", { from: at(pause.started_at), worked: duration(worked) })
          : rested > 0 ? t("Desde las {from}, con {rested} de pausa.", { from: at(entry.started_at), rested: duration(rested) }) : t("Desde las {from}.", { from: at(entry.started_at) })),
        entry.review === "pending" && h("p", { class: "clock-pending" }, icon("clock", 16), t("Tu encargado tiene que aprobar esta entrada.")),
        isForgotten && h("p", { class: "clock-pending" }, icon("alert", 16), t("¿Te olvidaste de marcar la salida? Marcala ahora y decile a tu encargado a qué hora terminaste: puede corregirla."))),
      h("div", { class: "clock-actions" },
        pause ? act(t("Terminar la pausa"), "resume", { kind: "primary", class: "is-big", onClick: () => mark("resume") }) : act(t("Empezar una pausa"), "break", { class: "is-big", onClick: () => mark("break") }),
        act(t("Marcar salida"), "end", { kind: pause ? "plain" : "primary", iconName: "logout", class: "is-big", onClick: () => leave() })),
    ];
  }

  refresh();
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && !busy) refresh(); }, { signal });
  return { el, refresh, isMissing: () => !state };
}

