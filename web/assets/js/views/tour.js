// The short tour over the real screens, after setting up a branch or for whoever has just been invited to run one.
// A card says what to do here and goes on to the next screen. Everything that it does not talk about is out of focus.
import { post } from "../api.js";
import { fetchBranch, sinceMonday } from "../data.js";
import { addDays, mondayOf, today } from "../dates.js";
import { h, replace } from "../dom.js";
import { list } from "../format.js";
import { t, tn } from "../i18n.js";
import { link, navigate, parseHash } from "../router.js";
import { currentBranch, store } from "../store.js";
import { button, iconButton, toast } from "../ui.js";

const KEY = () => `gs-tour-${store.me.id}`;
const SETTLE_MS = 400;
/** What the veil takes to go away. The same as in guide.css. */
const FADE_MS = 260;
const MARGIN = 10;
const RADIUS = 12;

const people = (data) => data?.employees.filter((person) => person.role_ids.length > 0).length ?? 0;

/** `target`: what it points at on that screen. `ready`: before it, going on is the second option. */
const STEPS = [
  { path: "/panel", title: (data) => (data?.areas.length ? t("Listo: tu sucursal ya está armada") : t("Un recorrido corto")), text: (data) => [
    data?.areas.length > 0 && t("{rea} ({areas}) y {puesto}.", { rea: tn(data.areas.length, "{n} área", "{n} áreas"), areas: list(data.areas.map((area) => area.name)), puesto: tn(data.roles.length, "{n} puesto", "{n} puestos") }), t("En tres pantallas te mostramos dónde se cambia y cómo sale la primera semana.")].filter(Boolean).join(" ") },
  { path: "/ajustes", params: { seccion: "horarios" }, target: ".settings-nav", title: () => t("Dónde se cambia todo"), text: () => t("Acá están el horario, las áreas con sus puestos y las reglas de los turnos. Cuánta gente hace falta a cada hora se cambia en Planificador.") },
  { path: "/equipo", target: '[data-focus-key="add"]', title: (data) => (people(data) > 0 ? tn(people(data), "Ya tenés {n} persona", "Ya tenés {n} personas") : t("Sumá a la primera persona")),
    text: (data) => (people(data) > 0 ? t("Así con el resto del equipo: seguí sumando desde este botón, ahora o más tarde. El planificador reparte los turnos entre quienes tengan un puesto y horas.") : t("Con el nombre, las horas de contrato y sus puestos alcanza. Lo que cobra y sus preferencias los podés cargar después.")),
    ready: (data) => people(data) > 0, action: (data) => people(data) > 0 ? t("Sumar a otra") : t("Abrir el formulario"), run: () => document.querySelector('main [data-focus-key="add"]')?.click() },
  // The whole of next week, unless this one starts today
  { path: "/planificador", params: () => { const monday = mondayOf(today()); return { semana: monday === today() ? monday : addDays(monday, 7) }; }, target: '[data-focus-key="generate"]', title: () => t("Generá la primera semana"), text: (data) => (people(data) < 3 ? t("Elegí la semana, mirá la revisión y generala. Con poca gente cargada va a decir en qué horas falta: sumá al equipo y probá de nuevo.") : t("Elegí la semana, mirá la revisión y generala. Queda como borrador: la corregís en Turnos y recién la ve el equipo cuando la publicás.")) },
];

const paramsOf = ({ params }) => (typeof params === "function" ? params() : params ?? {});

let card = null;
let hidden = false; // until the page is opened again
let data = null;
let watcher = null;
let marked = null;
let timer = 0;
let veil = null; // {el, hole, changing, frame}
let returning = false; // the tour itself changed the screen: whoever uses the keyboard goes on from the card

const read = () => { try { return Math.min(STEPS.length - 1, Math.max(0, Number(localStorage.getItem(KEY())) || 0)); } catch { return 0; } };
const keep = (step) => { try { if (step === null) localStorage.removeItem(KEY()); else localStorage.setItem(KEY(), String(step)); } catch { /* private mode: it starts again */ } };
let step = 0;

const isActive = () => Boolean(store.me?.tour_pending && !hidden && currentBranch());

/** From the beginning, whether or not it was seen before. */
let again = false; // it was already seen, and somebody wants to see it once more: it does not come back on its own
export function startTour({ isAgain = false } = {}) {
  again = isAgain;
  store.me.tour_pending = true;
  hidden = false;
  step = 0;
  keep(0);
}
/** Whether somebody is being shown how to add the first person. */
export const isTouring = (path) => isActive() && STEPS[step].path === path;

function unmark() {
  watcher?.disconnect();
  watcher = null;
  marked?.classList.remove("tour-target");
  marked = null;
}

export function removeTour() {
  unmark();
  dropVeil();
  clearTimeout(timer);
  card?.remove();
  card = null;
  data = null;
  document.documentElement.classList.remove("has-tour");
}

const holeOf = (box) => ({ x: Math.round(box.left - MARGIN), y: Math.round(box.top - MARGIN), w: Math.round(box.width + 2 * MARGIN), h: Math.round(box.height + 2 * MARGIN) });
/** The whole window without a rounded box. The hole also lets clicks through. */
function cutOut(hole) {
  const all = `M0 0H${innerWidth}V${innerHeight}H0Z`;
  if (!hole) return `path("${all}")`;
  const { x, y, w, h: tall } = hole;
  const r = Math.min(RADIUS, w / 2, tall / 2);
  return `path(evenodd, "${all}M${x + r} ${y}h${w - 2 * r}a${r} ${r} 0 0 1 ${r} ${r}v${tall - 2 * r}a${r} ${r} 0 0 1 ${-r} ${r}h${2 * r - w}a${r} ${r} 0 0 1 ${-r} ${-r}v${2 * r - tall}a${r} ${r} 0 0 1 ${r} ${-r}Z")`;
}

/** Follows what is marked while the page moves. To go to something else it fades out and in again. */
function showVeil() {
  if (veil) return;
  const el = h("div", { class: "tour-veil", "aria-hidden": "true", on: { click: () => card?.focus({ preventScroll: true }) } });
  document.getElementById("app").append(el);
  veil = { el, key: null, of: null, since: 0, frame: 0 };
  const follow = () => {
    if (!veil) return;
    veil.frame = requestAnimationFrame(follow);
    if (!el.isConnected) document.getElementById("app").append(el);
    const now = STEPS[step];
    // Out of the way of whoever went to another screen, or walks through the page with the keyboard
    const focused = document.activeElement;
    const elsewhere = focused && focused !== document.body && focused.tagName !== "H1" && !card?.contains(focused) && !marked?.contains(focused) && !focused.closest("dialog") && focused.matches(":focus-visible");
    const wanted = parseHash().path === now.path && !elsewhere && (!now.target || marked?.isConnected);
    const of = wanted ? marked ?? "all" : null;
    if (of !== veil.of) {
      veil.of = of;
      veil.since = performance.now();
      el.classList.remove("is-on");
    }
    // The hole only moves when nobody sees it. Asking for the opacity also makes the browser start from it.
    const isOut = Number(getComputedStyle(el).opacity) < 0.02 || performance.now() - veil.since > 2 * FADE_MS;
    if (!of || (!isOut && !el.classList.contains("is-on"))) return;
    const hole = of === "all" ? null : holeOf(of.getBoundingClientRect());
    const key = JSON.stringify([hole, innerWidth, innerHeight]);
    if (key !== veil.key) { veil.key = key; el.style.clipPath = cutOut(hole); }
    el.classList.add("is-on");
  };
  follow();
}
function dropVeil() {
  if (!veil) return;
  const { el, frame } = veil;
  cancelAnimationFrame(frame);
  veil = null;
  el.classList.remove("is-on");
  setTimeout(() => el.remove(), FADE_MS);
}

/** Points at what the step talks about, also if the screen draws it again. */
function mark() {
  unmark();
  const { path, target } = STEPS[step];
  if (!target || parseHash().path !== path) return;
  const main = document.getElementById("main");
  let found = false;
  const look = () => {
    const next = main.querySelector(target);
    if (next === marked) return;
    marked?.classList.remove("tour-target");
    marked = next;
    marked?.classList.add("tour-target");
    if (marked && !found) { found = true; marked.scrollIntoView({ block: "center" }); }
  };
  watcher = new MutationObserver(look);
  watcher.observe(main, { childList: true, subtree: true });
  look();
}

/** After each change of screen. */
export function showTour() {
  if (!isActive()) return removeTour();
  const isNew = !card;
  if (isNew) step = read();
  draw();
  const focused = document.activeElement;
  if (returning || (isNew && (!focused || focused === document.body || focused.tagName === "H1"))) card.focus({ preventScroll: true });
  returning = false;
  mark();
  showVeil();
  refresh();
}

/** After something was saved: the team may have grown. */
export function tourWrote() {
  if (!card) return;
  clearTimeout(timer);
  timer = setTimeout(refresh, SETTLE_MS);
}

async function refresh() {
  const branchId = store.branchId;
  try {
    const next = await fetchBranch(branchId, undefined, { since: sinceMonday() });
    if (!card || store.branchId !== branchId) return;
    data = next;
    draw();
  } catch (error) {
    if (error.name !== "ApiError") throw error; // it can be read without the numbers
  }
}

function go(next) {
  step = next;
  keep(step);
  const { path } = STEPS[step];
  const to = { ...paramsOf(STEPS[step]), sucursal: store.branches.length > 1 ? store.branchId : null };
  draw();
  card.focus({ preventScroll: true });
  if (parseHash().path === path) return mark();
  returning = true;
  navigate(path, to);
}

/** Until the next time that the application is opened. */
function close() {
  const inside = card?.contains(document.activeElement);
  hidden = true;
  removeTour();
  if (inside) document.querySelector("main h1")?.focus({ preventScroll: true });
}
document.addEventListener("keydown", (event) => {
  if (!card || event.key !== "Escape" || event.defaultPrevented || event.isComposing || document.querySelector("dialog[open]") || event.target.closest?.("input, textarea, select")) return;
  event.preventDefault();
  close();
});

async function finish() {
  try {
    const me = await post("/auth/tour-seen", undefined, { silent: true });
    store.me.tour_pending = me.tour_pending;
  } catch (error) {
    if (error.name !== "ApiError") throw error;
    return toast(error.message, "bad");
  }
  keep(null);
  const inside = card?.contains(document.activeElement);
  removeTour();
  if (inside) document.querySelector("main h1")?.focus({ preventScroll: true });
}

function draw() {
  const now = STEPS[step];
  const last = step === STEPS.length - 1;
  const here = parseHash().path === now.path;
  const ready = !now.ready || now.ready(data);
  const key = card?.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
  if (!card) {
    card = h("section", { class: "tour", "aria-label": t("Recorrido por la app"), tabIndex: -1 });
    document.getElementById("app").append(card);
    document.documentElement.classList.add("has-tour");
  } else if (!card.isConnected) document.getElementById("app").append(card);
  replace(card,
    h("div", { class: "tour-head" }, h("p", { class: "muted small" }, t("Recorrido, {step} de {n}", { step: step + 1, n: STEPS.length })), iconButton(again ? t("Cerrar") : t("Cerrar por ahora: sigue la próxima vez que entres"), "close", close)),
    h("h2", null, now.title(data)), h("p", { "aria-live": "polite" }, now.text(data)),
    h("div", { class: "actions" },
      !here ? h("a", { class: "btn btn-primary", href: link(now.path, paramsOf(now)), data: { focusKey: "tour-here" }, on: { click: () => { returning = true; } } }, t("Ir a esa pantalla")) : [
        now.run && button(now.action(data), { kind: ready ? "plain" : "primary", "data-focus-key": "tour-do", onClick: now.run }),
        !last && button(ready ? t("Siguiente") : t("Más tarde"), { kind: ready ? "primary" : "plain", "data-focus-key": "tour-next", onClick: () => go(step + 1) }),
        last && button(t("Terminar"), { kind: "primary", "data-focus-key": "tour-end", onClick: finish })],
      step > 0 && here && button(t("Atrás"), { kind: "quiet", "data-focus-key": "tour-back", onClick: () => go(step - 1) }),
      !last && button(t("Saltear el recorrido"), { kind: "quiet", "data-focus-key": "tour-skip", onClick: finish })));
  if (key) (card.querySelector(`[data-focus-key="${CSS.escape(key)}"]`) ?? card).focus({ preventScroll: true });
}
