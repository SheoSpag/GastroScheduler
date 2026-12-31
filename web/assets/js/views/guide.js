// The guide that sets up a branch: a few questions, or a chat, that fill in a draft; its summary, always in sight; and
// one button that saves all of it. The draft is kept on the server after each answer, so it can be left and resumed.
import { ApiError, get, isStale, post, put } from "../api.js";
import { fetchBranch, sinceMonday } from "../data.js";
import { h, replace } from "../dom.js";
import { createForm, required, textField } from "../forms.js";
import { t } from "../i18n.js";
import { icon } from "../icons.js";
import { refreshScreen, updateBranches } from "../main.js";
import { refreshPulse } from "../pulse.js";
import { link, navigate, rewrite, setLeaveGuard } from "../router.js";
import { currentBranch, isOwner, rescueWith, store, updateSettings } from "../store.js";
import { button, createLoader, emptyState, linkButton, notice, status, toast } from "../ui.js";
import { createChat } from "./guide-chat.js";
import { STEPS, markBelongsTo, problemText, reviewStep, summaryOf } from "./guide-steps.js";
import { startTour } from "./tour.js";

const SAVE_AFTER = 700;
const wide = window.matchMedia("(min-width: 1000px)");
const addressError = (value) => required(value) ?? (value.trim().length < 3 ? t("Escribí al menos 3 caracteres.") : null);

export function mount(main, { params, signal }) {
  if (!isOwner()) {
    replace(main, emptyState({ level: "h1", title: t("La guía es para el dueño"), text: t("Configura la sucursal por primera vez. Vos podés ver el recorrido por la app."), actions: [linkButton(t("Ir al panel"), "#/panel", "primary")] }));
    return null;
  }
  if (!store.branchId) return welcome(main);

  const branchId = store.branchId;
  const path = `/branch/${branchId}/guide`;
  const draftKey = `guide-${branchId}`;
  const body = h("div", { class: "guide" });
  const load = createLoader(body, { signal, rows: 7 });
  replace(main, body);

  let guide = null;
  let draft = null;
  let steps = [];
  let step = null;
  let view = null; // what the step on screen offers: {el, check()}
  let chat = null;
  let talking = false;
  let waiting = false; // for the assistant: nobody else writes the draft meanwhile
  let base = null; // what the branch already has
  let wanted = params.paso ?? null;

  // --- Keeping the answers ---
  let dirty = false;
  let timer = 0;
  let saving = null;
  let stopped = false; // another tab went on with it
  const state = h("p", { class: "guide-saved muted small", role: "status" });

  function touch() {
    dirty = true;
    state.textContent = "";
    clearTimeout(timer);
    timer = setTimeout(flush, SAVE_AFTER);
    setLeaveGuard(async () => { await flush(); return true; });
    drawSide();
  }

  /** Saves what is pending. False if it could not. */
  async function flush() {
    clearTimeout(timer);
    while (saving) await saving;
    if (!dirty || stopped) return !stopped;
    dirty = false;
    saving = put(path, { version: guide.version, step: talking ? null : step, status: "open", draft }, { silent: true }).then((answer) => {
      guide = { ...guide, version: answer.version, status: answer.status, problems: answer.problems, assistant: answer.assistant };
      state.textContent = t("Tus respuestas quedan guardadas.");
      if (!dirty) setLeaveGuard(null);
      return true;
    }, (error) => {
      if (error.name !== "ApiError") throw error;
      if (isStale(error)) return conflict();
      dirty = true;
      state.textContent = error.status === 401 ? "" : t("Todavía no se guardó: {message}", { message: error.message });
      return false;
    }).finally(() => { saving = null; });
    const done = await saving;
    if (done && !signal.aborted) drawSide();
    return done;
  }

  function conflict() {
    stopped = true;
    setLeaveGuard(null);
    if (!signal.aborted) replace(body, emptyState({ level: "h1", title: t("La guía cambió en otro lado"), text: t("Alguien siguió con ella en otra pestaña u otro dispositivo. Abrila de nuevo para ver las últimas respuestas."), actions: [button(t("Abrir de nuevo"), { kind: "primary", onClick: refreshScreen })] }));
    return false;
  }

  /** What the owner says to the assistant. The answer brings the draft with what it understood. */
  async function send(text) {
    if (!(await flush())) throw new ApiError(0, null);
    waiting = true;
    drawFrame();
    drawSide();
    try {
      guide = await post(`${path}/messages`, { version: guide.version, text }, { silent: true, signal });
      draft = guide.draft;
    } catch (error) {
      if (error.name === "ApiError" && isStale(error)) conflict();
      // It may have reached a limit
      else if (error.name === "ApiError" && error.status) guide = { ...guide, assistant: (await get(path, { signal }).catch(() => guide)).assistant };
      throw error;
    } finally {
      waiting = false;
      if (!signal.aborted && !stopped) { drawFrame(); drawSide(); }
    }
  }

  // --- What the steps use ---
  const context = {
    signal, branchId,
    said: null, // closes the last message of a step, which has no use in the others
    get draft() { return draft; },
    get existing() { return guide.existing; },
    get templates() { return guide.templates; },
    get problems() { return guide.problems; },
    /** The weekly hours of the branch, if it already has them. */
    get settings() { return base.settings; },
    touch,
    isSuggested: (mark) => draft.suggested.includes(mark),
    /** Somebody looked at it or changed it: it is not a suggestion any more. */
    settle(...marks) { draft.suggested = draft.suggested.filter((mark) => !marks.includes(mark)); },
    redraw: () => drawStep(),
    go: (id) => go(id),
    once: (control, report, run) => once(control, report, run),
    preview: (options = {}) => post(`${path}/preview`, { draft, ...options }, { silent: true, signal }),
    /** Fills in what is missing of one step, or of all, with usual values that stay marked. */
    async suggest(section = null) {
      const { draft: full, problems } = await context.preview({ complete: true });
      merge(full, section);
      if (!section) guide.problems = problems;
      touch();
    },
  };

  function merge(full, section) {
    const marks = section ? full.suggested.filter((mark) => markBelongsTo(mark, section, full)) : full.suggested;
    if (!section) return void (draft = { ...full, unclear: draft.unclear });
    const own = new Map(draft.days.map((day) => [day.week_day, day]));
    const lead = (area) => area.is_management;
    if (section === "days") draft.days = full.days.map((day) => ({ ...day, level: own.get(day.week_day)?.level ?? null }));
    if (section === "demand") draft.days = full.days.map((day) => ({ ...(own.get(day.week_day) ?? { week_day: day.week_day, mode: null, opening: null, closing: null, rush: [] }), level: day.level }));
    if (section === "areas") draft.areas = [...full.areas.filter((area) => !lead(area)), ...draft.areas.filter(lead)];
    if (section === "management") { draft.has_management = full.has_management; draft.areas = [...draft.areas.filter((area) => !lead(area)), ...full.areas.filter(lead)]; }
    if (section === "rules") draft.rules = full.rules;
    draft.suggested = [...new Set([...draft.suggested, ...marks])];
  }

  // --- The screen ---
  const heading = h("h1", { tabIndex: -1 });
  const lead = h("p", { class: "lead" });
  const pane = h("div", { class: "guide-pane" });
  const side = h("details", { class: "guide-side", open: wide.matches });
  const follow = () => { side.open = wide.matches; };
  wide.addEventListener("change", follow);
  signal.addEventListener("abort", () => { wide.removeEventListener("change", follow); clearTimeout(timer); });
  const switcher = h("div", { class: "actions" });

  const reload = () => load(async (abort) => {
    const [answer, data] = await Promise.all([get(path, { signal: abort }), fetchBranch(branchId, abort, { since: sinceMonday() })]);
    return { answer, data };
  }, start);

  function start({ answer, data }) {
    guide = answer;
    base = data;
    draft = guide.draft;
    const kept = store.drafts.get(draftKey);
    store.drafts.delete(draftKey);
    // Written just before the session ended, if nobody went on with it meanwhile
    if (kept && kept.version === guide.version) { draft = kept.draft; dirty = true; }
    rescueWith(body, () => { const text = chat?.unsent(); if (dirty || text) store.drafts.set(draftKey, { version: guide.version, draft, text }); });
    steps = STEPS.filter((item) => item.id === "review" || item.applies(guide.existing));
    chat = guide.assistant.available || guide.messages.length > 0 ? createChat({ guide: () => guide, text: kept?.text, send, onSteps: () => go(guide.problems[0]?.section ?? "review"), onReview: () => go("review") }) : null;
    replace(body, h("header", { class: "guide-head" }, h("div", null, heading, lead), switcher), h("div", { class: "guide-columns" }, pane, side));
    const first = steps.some((item) => item.id === wanted) ? wanted : steps.some((item) => item.id === guide.step) ? guide.step : steps[0].id;
    // Whoever was answering the questions goes on with them. And a branch that already works has little to talk about
    const works = guide.existing.hours && guide.existing.areas.length > 0;
    talking = Boolean(chat) && guide.assistant.available && !steps.some((item) => item.id === wanted) && guide.step === null && (!works || guide.messages.length > 0);
    show(first, { push: false });
    if (guide.status === "new") dirty = true; // from now on it has been seen
    if (dirty) flush();
  }

  const nothingLeft = () => guide.existing.hours && guide.existing.areas.length > 0 && guide.existing.rules && guide.existing.has_management;

  function show(id, { push = true } = {}) {
    context.said?.();
    context.said = null;
    step = id;
    rewrite("/guia", { sucursal: store.branches.length > 1 ? branchId : null, paso: talking ? null : step }, { push });
    drawFrame();
    drawStep();
    drawSide();
  }

  /** So that it goes on from here next time. */
  function keepPlace() {
    if (!stopped) { dirty = true; flush(); }
  }

  async function go(id) {
    if (waiting) return;
    talking = false;
    show(id);
    keepPlace();
    window.scrollTo(0, 0);
    heading.focus({ preventScroll: true });
  }

  function talk() {
    talking = true;
    chat.draw();
    show(step);
    keepPlace();
    window.scrollTo(0, 0);
    chat.focus();
    chat.toEnd();
  }

  function drawFrame() {
    const named = t("Preparemos {name}", { name: store.me.company.name });
    const position = steps.findIndex((item) => item.id === step);
    replace(heading, talking || position === 0 ? named : steps[position].title);
    replace(lead, talking ? t("Contalo con tus palabras. No se guarda nada en la app hasta que confirmes el resumen.")
      : position === 0 ? t("Son {n} pasos cortos. No se guarda nada en la app hasta que confirmes el resumen, y si algo no lo sabés te proponemos un valor.", { n: steps.length }) : t("Paso {position} de {n}. {address}.", { position: position + 1, n: steps.length, address: currentBranch().address }));
    const key = switcher.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
    replace(switcher,
      chat && !talking && guide.assistant.available && button(guide.messages.length > 0 ? t("Volver a la charla") : t("Contárselo al asistente"), { "data-focus-key": "talk", onClick: talk }),
      talking && button(t("Prefiero responder preguntas"), { "data-focus-key": "steps", "aria-disabled": waiting, onClick: () => go(step) }),
      guide.status !== "done" && button(t("Saltear la guía"), { kind: "quiet", "data-focus-key": "skip", "aria-disabled": waiting, onClick: skip }));
    if (key) switcher.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function drawStep() {
    if (talking) { view = null; return void replace(pane, chat.el); }
    const key = pane.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
    const position = steps.findIndex((item) => item.id === step);
    const current = steps[position];
    if (step === "review") {
      view = reviewStep(context, { steps, apply, nothingLeft: nothingLeft() && draft.areas.length === 0 });
      replace(pane, view.el);
    } else {
      view = current.draw(context);
      const report = h("div", { role: "alert" });
      const next = button(position === steps.length - 2 ? t("Ver el resumen") : t("Seguir"), { kind: "primary", "data-focus-key": "next", onClick: () => advance(report, next) });
      const guess = button(t("No sé, sugerime algo"), { kind: "quiet", iconName: "wand", "data-focus-key": "guess", onClick: () => once(guess, report, async () => { await context.suggest(step); drawStep(); }) });
      replace(pane, h("section", { class: "panel guide-step", "aria-label": current.title }, current.question && h("div", { class: "guide-ask" }, h("h2", null, current.question), current.help && h("p", { class: "muted" }, current.help)),
        view.el, report, h("div", { class: "panel-foot" }, next, position > 0 && button(t("Atrás"), { "data-focus-key": "back", onClick: () => go(steps[position - 1].id) }), guess, state)));
    }
    if (key) pane.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  /** One request at a time for each button, and its error next to it. */
  async function once(control, report, run) {
    if (control.getAttribute("aria-disabled") === "true") return;
    control.setAttribute("aria-disabled", "true");
    replace(report);
    try { await run(); } catch (error) {
      if (error.name === "AbortError") return;
      if (error.name !== "ApiError") throw error;
      if (!signal.aborted) replace(report, notice("bad", error.message));
    } finally { control.removeAttribute("aria-disabled"); }
  }

  const missingIn = (section) => guide.problems.filter((problem) => problem.section === section);

  function advance(report, control) {
    return once(control, report, async () => {
      if (view.check && !view.check()) return;
      dirty = true;
      if (!(await flush()) || signal.aborted) return;
      const missing = missingIn(step);
      const following = steps[steps.findIndex((item) => item.id === step) + 1].id;
      if (missing.length === 0) return go(following);
      const fill = button(t("Completar con lo sugerido"), { kind: "primary", onClick: () => once(fill, report, async () => { await context.suggest(step); drawStep(); }) });
      replace(report, notice("warn", h("div", { class: "stack" }, h("ul", { class: "points" }, missing.map((problem) => h("li", null, problemText(problem, draft)))),
        h("div", { class: "actions" }, fill, button(t("Seguir igual"), { onClick: () => go(following) }))), { title: t("Falta algo de este paso") }));
      report.scrollIntoView({ block: "nearest" });
    });
  }

  function drawSide() {
    if (!guide || !side.isConnected && !pane.isConnected) return;
    side.hidden = !talking && step === "review";
    const position = steps.findIndex((item) => item.id === step);
    const parts = STEPS.filter((item) => item.id !== "review").map((item) => ({ item, ...summaryOf(item.id, context) }));
    const known = parts.filter((part) => part.state !== "missing").length;
    const ready = known === parts.length;
    const key = side.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
    replace(side, h("summary", null, h("strong", null, t("Así va quedando")), h("span", { class: "muted" }, talking ? t("{known} de {n}", { known, n: parts.length }) : t("Paso {position} de {n}", { position: position + 1, n: steps.length })), icon("down", 16)),
      h("ol", { class: "guide-parts" }, parts.map(({ item, text, state: how }) => {
        const own = steps.includes(item);
        const inside = [h("span", { class: ["guide-dot", `is-${how}`], "aria-hidden": "true" }, how === "ready" && icon("check", 14)), h("span", { class: "guide-part" }, h("strong", null, item.title, how === "suggested" && status("info", t("Sugerido"))), h("span", null, text))];
        return h("li", null, own ? h("button", { type: "button", "aria-disabled": waiting ? "true" : undefined, "aria-current": !talking && item.id === step ? "step" : undefined, data: { focusKey: `part-${item.id}` }, on: { click: () => go(item.id) } }, inside) : h("div", null, inside));
      })),
      (talking || ready) && h("div", { class: "guide-end" }, button(t("Ver el resumen"), { kind: ready ? "primary" : "plain", "data-focus-key": "review", "aria-disabled": waiting, onClick: () => go("review") })));
    if (key) side.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  // --- The end ---
  async function skip() {
    if (waiting) return;
    clearTimeout(timer);
    while (saving) await saving;
    if (stopped) return;
    try {
      await put(path, { version: guide.version, step: talking ? null : step, status: "skipped", draft }, { silent: true });
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      if (isStale(error)) return void conflict();
      return void toast(error.message, "bad");
    }
    dirty = false;
    setLeaveGuard(null);
    toast(t("Guía salteada. La podés abrir de nuevo desde el panel o desde Ajustes."));
    navigate("/panel");
  }

  async function apply() {
    if (!(await flush())) return;
    await post(`${path}/apply`, { version: guide.version, draft });
    dirty = false;
    setLeaveGuard(null);
    // The rules and the tour are of the session
    const me = await get("/auth/me");
    updateSettings(me.settings);
    store.me.tour_pending = me.tour_pending;
    refreshPulse();
    startTour(); // its first card says that it is done
    navigate("/panel");
  }

  reload();
  return {
    onParams(next) {
      wanted = next.paso ?? null;
      if (!guide || stopped || waiting) return;
      talking = Boolean(chat) && !wanted && guide.assistant.available;
      show(steps.some((item) => item.id === wanted) ? wanted : talking ? step : steps[0].id, { push: false });
      keepPlace();
    },
  };
}

/** Without any branch: the address is all it needs. */
function welcome(main) {
  const address = textField({ name: "address", label: t("¿Dónde queda?"), value: "", maxlength: 255, placeholder: t("Av. Corrientes 1234, CABA"), autocomplete: "street-address", hint: t("La dirección es el nombre de la sucursal en la app. Si después abrís otra, cada una tiene su equipo y sus turnos."), "data-autofocus": true });
  const form = createForm({
    draftKey: "branch-new", fields: [address], submitLabel: t("Empezar"), busyLabel: t("Creando la sucursal…"), validate: (values) => ({ address: addressError(values.address) }),
    async onSubmit(values) {
      const saved = await post("/branch/", { address: values.address.trim(), company_id: store.me.company.id });
      updateBranches([...store.branches, saved]);
      refreshScreen();
    },
  });
  replace(main, h("div", { class: "guide" }, h("header", { class: "guide-head" }, h("div", null, h("h1", { tabIndex: -1 }, t("Preparemos {name}", { name: store.me.company.name })), h("p", { class: "lead" }, t("Unas preguntas sobre cómo funciona tu restaurante y la app queda lista para armar la primera semana.")))),
    h("section", { class: "panel is-narrow" }, form.el), h("p", null, h("a", { href: link("/ajustes", { seccion: "sucursales" }) }, t("Prefiero configurarlo por mi cuenta")))));
  return null;
}
