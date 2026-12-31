// The hours of a week as one bar for each day, all on the same scale: from 06:00 to 06:00 of the next day, or wider if
// some day needs it. The ends are dragged, moved with the arrows or written. It knows nothing of the server.
import { DAYS, DAY_MINUTES, clock, timeToMinutes } from "../dates.js";
import { openDialog } from "../dialogs.js";
import { h, replace, setVars, uid } from "../dom.js";
import { list, sentence } from "../format.js";
import { choiceField, createForm } from "../forms.js";
import { span } from "../hours.js";
import { t, tn } from "../i18n.js";
import { icon } from "../icons.js";
import { button, iconButton, segmented, toast } from "../ui.js";

const STEP = 15;
const SHORTEST = 30; // what dragging leaves at least
const USUAL = { opening: 11 * 60, closing: 23 * 60 }; // for the first day that gets hours
const VIEW = { from: 6 * 60, to: 30 * 60 };
const EXTEND_MS = 400;
const MODES = [{ id: "open", label: t("Con horario") }, { id: "free", label: t("Según cada área") }, { id: "closed", label: t("Cerrado") }];
const TIME = /^([01]\d|2[0-3]):[0-5]\d$/;

/** A day of the editor: `mode` open, free (each area has its own hours) or closed; `closing` goes on after 24:00. */
export function dayOf(settings) {
  const own = span(settings.opening, settings.closing);
  return { week_day: settings.week_day, mode: settings.is_closed ? "closed" : own ? "open" : "free", opening: own?.[0] ?? null, closing: own?.[1] ?? null };
}
/** The same day as the server keeps it. */
export const settingsOf = (day) => (day.mode === "closed" ? { is_closed: true } : day.mode === "free" ? { is_closed: false, opening: "00:00:00", closing: "00:00:00" } : { is_closed: false, opening: `${clock(day.opening)}:00`, closing: `${clock(day.closing)}:00` });
export const sameDay = (a, b) => a.mode === b.mode && (a.mode !== "open" || (a.opening === b.opening && a.closing === b.closing));

/** "8 h 30 min" */
export function lengthText(minutes) {
  const [hours, rest] = [Math.floor(minutes / 60), minutes % 60];
  return [hours > 0 && t("{hours} h", { hours }), rest > 0 && t("{rest} min", { rest })].filter(Boolean).join(" ");
}
const closingText = (day, minutes) => (minutes > DAY_MINUTES ? t("{clock} del {day}", { clock: clock(minutes), day: DAYS[(day.week_day + 1) % 7] }) : clock(minutes));
/** "18:00 a 02:00 del martes, 8 h" */
export const hoursText = (day) => t("{clock} a {closing}, {length}", { clock: clock(day.opening), closing: closingText(day, day.closing), length: lengthText(day.closing - day.opening) });

/** "Lunes a viernes", "Lunes y jueves", "Todos los días" */
export function daysText(days) {
  const sorted = [...days].sort((a, b) => a - b);
  if (sorted.length === 7) return t("Todos los días");
  const together = sorted.length > 2 && sorted.at(-1) - sorted[0] === sorted.length - 1;
  return sentence(together ? t("{day2} a {day}", { day2: DAYS[sorted[0]], day: DAYS[sorted.at(-1)] }) : list(sorted.map((day) => DAYS[day])));
}

/** `initial`: the seven days, as `dayOf` returns them. `onChange()` runs after each change, also while dragging. */
export function createHoursEditor(initial, { onChange }) {
  let days = initial.map((day) => ({ ...day }));
  const picked = new Set();
  let view = VIEW;
  let drag = null;
  let error = null;

  const axis = h("div", { class: "hours-scale", "aria-hidden": "true" });
  const strip = h("div", { class: "hours-strip", role: "group", "aria-label": t("Días elegidos") });
  const rows = days.map((_, index) => createRow(index));
  const el = h("div", { class: "hours-editor" }, strip, h("div", { class: "hours-row hours-head" }, axis), h("ul", { class: "hours-days" }, rows.map((row) => row.el)));

  // --- What changes ---
  const withHours = (day) => day.opening !== null;
  /** The hours of the closest day that has them: those before first. */
  function nearby(index) {
    for (let far = 1; far < 7; far++) for (const other of [days[index - far], days[index + far]]) if (other?.mode === "open") return { opening: other.opening, closing: other.closing };
    return USUAL;
  }
  function setMode(index, mode, times) {
    const day = days[index];
    if (day.mode === mode) return;
    const hours = mode === "open" && !withHours(day) ? times ?? nearby(index) : {};
    days[index] = { ...day, ...hours, mode, before: day.mode };
  }
  function toggle(index) {
    const day = days[index];
    if (day.mode !== "closed") setMode(index, "closed");
    else setMode(index, day.before ?? (withHours(day) || days.some((other) => other.mode === "open") ? "open" : "free"));
    changed();
  }
  /** What is done to one of the chosen days is done to all of them that have hours. */
  function setHours(index, hours) {
    const group = picked.has(index) ? [...picked].filter((other) => days[other].mode === "open") : [index];
    for (const other of group) days[other] = { ...days[other], ...hours };
    changed({ typing: false });
  }
  function changed({ typing = false } = {}) {
    error = null;
    draw();
    if (typing) drawResult(); else drawStrip();
    onChange();
  }

  // --- The scale ---
  const at = (minutes) => `${((minutes - view.from) / (view.to - view.from)) * 100}%`;
  function fit() {
    const open = days.filter((day) => day.mode === "open");
    view = { from: Math.min(VIEW.from, ...open.map((day) => Math.floor(day.opening / 60) * 60)), to: Math.max(VIEW.to, ...open.map((day) => Math.ceil(day.closing / 60) * 60)) };
  }
  function draw() {
    if (!drag) fit();
    const marks = [];
    for (let minutes = Math.ceil(view.from / 180) * 180; minutes <= view.to; minutes += 180) marks.push(h("span", { class: [minutes % 360 !== 0 && "is-minor", minutes === DAY_MINUTES && "is-midnight"], vars: { at: at(minutes) } }, clock(minutes)));
    replace(axis, h("em", { vars: { at: at((DAY_MINUTES + view.to) / 2) } }, t("día siguiente")), marks);
    setVars(el, { midnight: at(DAY_MINUTES), hour: `${(60 / (view.to - view.from)) * 100}%` });
    for (const row of rows) row.draw();
  }

  // --- One day ---
  function createRow(index) {
    const { week_day: weekDay } = days[index];
    const title = sentence(DAYS[weekDay]);
    const name = h("button", { type: "button", class: "hours-name", title: t("Elegir este día para cambiarlo junto con otros"), on: { click: () => { if (!picked.delete(index)) picked.add(index); error = null; draw(); drawStrip(); } } }, title);
    const handle = (edge, label) => h("span", {
      class: `hours-end is-${edge}`, role: "slider", tabIndex: 0, "aria-label": `${title}: ${label}`, data: { edge },
      on: { keydown: (event) => nudge(index, edge, event) },
    });
    const ends = { opening: handle("opening", t("apertura")), closing: handle("closing", t("cierre")) };
    const inside = h("span", { class: "hours-bar-text", "aria-hidden": "true" });
    const bar = h("div", { class: "hours-bar" }, ends.opening, inside, ends.closing);
    const set = button(t("Poner horario"), { kind: "quiet", "aria-label": t("Poner horario al {day}", { day: DAYS[weekDay] }), onClick: () => { setMode(index, "open"); changed(); ends.opening.focus(); } });
    const other = h("div", { class: "hours-other" });
    const track = h("div", { class: "hours-track" }, bar, other);
    const text = h("span");
    const write = h("button", { type: "button", class: "hours-text", title: t("Escribir la hora"), on: { click: () => { picked.clear(); picked.add(index); error = null; draw(); drawStrip(); strip.querySelector("input")?.focus(); } } }, text, icon("edit", 14));
    const note = h("p", { class: "hours-text" }, t("Vale el horario de cada área. Las que no tienen uno abren las 24 horas."));
    const open = h("button", { type: "button", class: "switch", role: "switch", "aria-label": t("{title}: abierto", { title }), on: { click: () => toggle(index) } });
    bar.addEventListener("pointerdown", (event) => grab(index, bar, track, event));

    return {
      name, write,
      el: h("li", { class: "hours-row" }, name, track, h("div", { class: "hours-say" }, write, note), h("div", { class: "hours-do" }, iconButton(t("Copiar el horario del {day} a otros días", { day: DAYS[weekDay] }), "copy", () => copyFrom(index)), open)),
      draw() {
        const day = days[index];
        const isOpen = day.mode === "open";
        this.el.classList.toggle("is-closed", day.mode === "closed");
        name.setAttribute("aria-pressed", String(picked.has(index)));
        open.setAttribute("aria-checked", String(day.mode !== "closed"));
        track.className = `hours-track is-${day.mode}`;
        bar.hidden = write.hidden = !isOpen;
        note.hidden = day.mode !== "free";
        other.hidden = isOpen;
        if (day.mode === "free") { if (!set.isConnected) replace(other, t("Según cada área"), set); } else replace(other, day.mode === "closed" && t("Cerrado"));
        if (!isOpen) return;
        setVars(bar, { start: at(day.opening), width: `${((day.closing - day.opening) / (view.to - view.from)) * 100}%` });
        inside.textContent = `${clock(day.opening)} – ${clock(day.closing)}`;
        text.textContent = hoursText(day);
        for (const edge of ["opening", "closing"]) {
          const [low, high] = limits(day, edge);
          ends[edge].setAttribute("aria-valuemin", low);
          ends[edge].setAttribute("aria-valuemax", high);
          ends[edge].setAttribute("aria-valuenow", day[edge]);
          ends[edge].setAttribute("aria-valuetext", closingText(day, day[edge]));
        }
      },
    };
  }

  // --- With the keyboard and the pointer ---
  /** It opens on its own day, and never for 24 hours or more. */
  const limits = (day, edge, shortest = STEP) => (edge === "opening" ? [Math.max(0, day.closing - DAY_MINUTES + STEP), Math.min(DAY_MINUTES - STEP, day.closing - shortest)] : [day.opening + shortest, day.opening + DAY_MINUTES - STEP]);
  const within = (value, [low, high]) => Math.max(low, Math.min(high, value));

  function nudge(index, edge, event) {
    const day = days[index];
    const [low, high] = limits(day, edge);
    const by = { ArrowRight: STEP, ArrowUp: STEP, ArrowLeft: -STEP, ArrowDown: -STEP, PageUp: 60, PageDown: -60 }[event.key];
    if (event.altKey || event.ctrlKey || event.metaKey || (!by && event.key !== "Home" && event.key !== "End")) return;
    event.preventDefault();
    // From 10:20 it goes to 10:30 or 10:15, and not to 10:35.
    const next = by ? (by > 0 ? Math.floor(day[edge] / STEP) : Math.ceil(day[edge] / STEP)) * STEP + by : event.key === "Home" ? low : high;
    setHours(index, { opening: day.opening, closing: day.closing, [edge]: within(next, [low, high]) });
  }

  function grab(index, bar, track, event) {
    if (drag || event.button !== 0) return;
    const edge = event.target.closest(".hours-end")?.dataset.edge ?? null;
    if (!edge && event.pointerType === "touch") return; // a finger on the bar scrolls the screen
    event.preventDefault();
    const day = days[index];
    const box = () => track.getBoundingClientRect();
    const minutesAt = (x) => view.from + ((x - box().left) / box().width) * (view.to - view.from);
    const { opening, closing } = day;
    // With a finger, 15 minutes are three pixels.
    const step = box().width / ((view.to - view.from) / 60) < 20 ? 30 : STEP;
    drag = { before: [...days], off: minutesAt(event.clientX) - (edge ? day[edge] : opening), x: event.clientX, frame: 0 };
    bar.setPointerCapture(event.pointerId);
    bar.classList.add("is-held");
    document.documentElement.classList.add("is-resizing");
    if (edge) bar.querySelector(`.is-${edge}`).focus({ preventScroll: true });

    const place = () => {
      const wanted = Math.round((minutesAt(drag.x) - drag.off) / step) * step;
      const length = closing - opening;
      const next = edge ? { opening, closing, [edge]: within(within(wanted, limits(day, edge, SHORTEST)), [view.from, view.to]) }
        : (() => { const start = within(wanted, [Math.max(0, view.from), Math.min(DAY_MINUTES - STEP, view.to - length)]); return { opening: start, closing: start + length }; })();
      if (next.opening !== days[index].opening || next.closing !== days[index].closing) setHours(index, next);
    };
    // Held against the edge, the scale grows: some open at 05:00.
    const grow = setInterval(() => {
      const { left, right } = box();
      if (drag.x < Math.max(left - 12, 6) && view.from > 0 && edge !== "closing") view = { ...view, from: view.from - 60 };
      else if (drag.x > Math.min(right + 12, innerWidth - 6) && view.to < 2 * DAY_MINUTES && edge !== "opening") view = { ...view, to: view.to + 60 };
      else return;
      place();
      draw();
    }, EXTEND_MS);
    const move = (moved) => { if (moved.pointerId === event.pointerId) { drag.x = moved.clientX; place(); } };
    const end = (cancelled) => {
      clearInterval(grow);
      for (const [type, handler] of handlers) window.removeEventListener(type, handler, true);
      bar.classList.remove("is-held");
      document.documentElement.classList.remove("is-resizing");
      if (cancelled) days = drag.before;
      drag = null;
      changed();
    };
    const handlers = [
      ["pointermove", move],
      ["pointerup", (up) => { if (up.pointerId === event.pointerId) end(false); }],
      ["pointercancel", (gone) => { if (gone.pointerId === event.pointerId) end(true); }],
      ["keydown", (key) => { if (key.key === "Escape") { key.preventDefault(); key.stopPropagation(); end(true); } }],
    ];
    for (const [type, handler] of handlers) window.addEventListener(type, handler, true);
  }

  // --- The chosen days: written, and several at once ---
  const result = h("p", { class: "hours-result", role: "status" });
  const errorText = h("p", { class: "field-error", id: uid("e") });
  const time = (edge, label) => {
    const input = h("input", { type: "time", id: uid("f"), data: { focusKey: `time-${edge}` }, on: { input: () => typed(false), change: () => typed(true) } });
    return { input, el: h("div", { class: "hours-time" }, h("label", { htmlFor: input.id }, label), input) };
  };
  const [abre, cierra] = [time("opening", t("Abre")), time("closing", t("Cierra"))];

  const chosen = () => [...picked].sort((a, b) => a - b).map((index) => days[index]);
  /** What is not finished is only said once the field is left. */
  function typed(finished) {
    const [opening, closing] = [abre.input.value, cierra.input.value];
    if (!TIME.test(opening) || !TIME.test(closing)) return fail(finished ? t("Escribí la apertura y el cierre.") : null, "unfinished");
    if (opening === closing) return fail(t("Apertura y cierre no pueden ser iguales. Si ese día no tiene horario propio, elegí Según cada área."));
    const hours = { opening: timeToMinutes(opening), closing: span(opening, closing)[1] };
    for (const index of picked) if (days[index].mode === "open") days[index] = { ...days[index], ...hours };
    changed({ typing: true });
  }
  function fail(text, silent) {
    error = text ?? silent;
    drawResult(text);
  }
  function drawResult(text = null) {
    errorText.textContent = text ?? "";
    errorText.hidden = !text;
    for (const { input } of [abre, cierra]) {
      if (text) { input.setAttribute("aria-invalid", "true"); input.setAttribute("aria-describedby", errorText.id); } else { input.removeAttribute("aria-invalid"); input.removeAttribute("aria-describedby"); }
    }
    const open = chosen().filter((day) => day.mode === "open");
    const same = open.every((day) => sameDay(day, open[0]));
    // "del martes" only makes sense for one day.
    result.textContent = open.length === 0 || error ? "" : !same ? t("Tienen horarios distintos. Si cambiás uno, quedan todos iguales.")
      : open.length === 1 ? hoursText(open[0]) : (open[0].closing > DAY_MINUTES ? t("{clock} a {clock2} del día siguiente, {length}", { clock: clock(open[0].opening), clock2: clock(open[0].closing), length: lengthText(open[0].closing - open[0].opening) }) : t("{clock} a {clock2}, {length}", { clock: clock(open[0].opening), clock2: clock(open[0].closing), length: lengthText(open[0].closing - open[0].opening) }));
    return same;
  }
  function drawStrip() {
    const key = strip.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
    const now = chosen();
    strip.classList.toggle("is-on", now.length > 0);
    if (now.length === 0) {
      replace(strip, h("p", null, t("Arrastrá los extremos de cada barra. Para cambiar varios días juntos, elegí sus nombres.")), button(t("Elegir todos"), { kind: "quiet", "data-focus-key": "all", onClick: () => { days.forEach((_, index) => picked.add(index)); error = null; draw(); drawStrip(); } }));
    } else {
      const open = now.filter((day) => day.mode === "open");
      const same = drawResult();
      abre.input.value = open.length > 0 && same ? clock(open[0].opening) : "";
      cierra.input.value = open.length > 0 && same ? clock(open[0].closing) : "";
      const mode = now.every((day) => day.mode === now[0].mode) ? now[0].mode : null;
      replace(strip,
        h("strong", null, daysText(now.map((day) => day.week_day))),
        segmented(t("Cómo abren"), MODES, mode, (next) => { const times = open[0] && { opening: open[0].opening, closing: open[0].closing }; for (const index of picked) setMode(index, next, times); changed(); }),
        open.length > 0 && [abre.el, cierra.el, result],
        h("div", { class: "hours-strip-end" }, picked.size < 7 && button(t("Elegir todos"), { kind: "quiet", "data-focus-key": "all", onClick: () => { days.forEach((_, index) => picked.add(index)); draw(); drawStrip(); } }), button(t("Listo"), { "data-focus-key": "done", onClick: () => { const first = Math.min(...picked); picked.clear(); error = null; draw(); drawStrip(); rows[first].name.focus({ preventScroll: true }); } })),
        errorText);
    }
    if (key) (strip.querySelector(`[data-focus-key="${CSS.escape(key)}"]`) ?? strip.querySelector("button"))?.focus({ preventScroll: true });
  }

  function copyFrom(index) {
    const from = days[index];
    const targets = choiceField({ name: "days", legend: t("Copiar el {day} a", { day: DAYS[from.week_day] }), multiple: true, value: [], options: days.filter((day) => day !== from).map((day) => ({ value: day.week_day, label: sentence(DAYS[day.week_day]) })) });
    const all = button(t("Marcar todos"), { kind: "quiet", onClick: () => { targets.value = days.map((day) => day.week_day); } });
    const form = createForm({
      fields: [targets], layout: [h("p", { class: "muted" }, from.mode === "open" ? hoursText(from) : MODES.find((mode) => mode.id === from.mode).label), targets.el, all], submitLabel: t("Copiar"), foot: "dialog-foot", validate: (values) => ({ days: values.days.length ? null : t("Marcá al menos un día.") }),
      onSubmit(values) {
        days = days.map((day) => (values.days.includes(String(day.week_day)) ? { ...day, mode: from.mode, ...(from.mode === "open" && { opening: from.opening, closing: from.closing }) } : day));
        dialog.close({ force: true });
        changed();
        toast(tn(values.days.length, "Copiado a {n} día. Falta guardar.", "Copiado a {n} días. Falta guardar."));
      },
    });
    const dialog = openDialog({ title: t("Copiar horario"), size: "s", body: form.el });
  }

  draw();
  drawStrip();
  return {
    el,
    days: () => days.map((day) => ({ ...day })),
    /** Something else decides the days: what was saved, or what is discarded. */
    set(next) { days = next.map((day) => ({ ...day })); error = null; draw(); drawStrip(); },
    /** False if what is being written is not finished; it says why and takes the focus there. */
    check() {
      if (!error) return true;
      typed(true);
      if (!error) return true;
      (TIME.test(abre.input.value) ? cierra : abre).input.focus();
      return false;
    },
  };
}
