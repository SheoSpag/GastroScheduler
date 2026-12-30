// The questions of the guide, one step each, and the summary of all of them. They reuse the editors of the rest of the app.
import { styleAreas } from "../area-style.js";
import { DAYS, DAY_MINUTES, clock } from "../dates.js";
import { hoursOfDay, openingsByDay, peaksFrom, setAt, slotsOf, staffOf } from "../demand.js";
import { h, replace, uid } from "../dom.js";
import { choiceField, daysField, integerError, textField } from "../forms.js";
import { fold, hours, list, num, plural, sentence } from "../format.js";
import { rules, span } from "../hours.js";
import { icon } from "../icons.js";
import { link } from "../router.js";
import { areaBadge, button, iconButton, notice, segmented, status, toast } from "../ui.js";
import { describeHours, openAreaDialog, staffRange } from "./area-dialogs.js";
import { ruleFields } from "./company.js";
import { demandTable } from "./demand-table.js";
import { createHoursEditor, daysText, hoursText, settingsOf } from "./hours-editor.js";

const WEEK = [0, 1, 2, 3, 4, 5, 6];
const LEVELS = [{ id: 1, label: "Tranquilo" }, { id: 2, label: "Normal" }, { id: 3, label: "Intenso" }];
const MIDNIGHT = "00:00:00";
const MAX_RUSH = 3;

const place = (area) => area.name || "un área sin nombre";
const plainAreas = (draft) => draft.areas.filter((area) => !area.is_management);
const leadAreas = (draft) => draft.areas.filter((area) => area.is_management);
const dayIn = (draft, number) => draft.days.find((day) => day.week_day === number);
const freeKey = (draft) => { const used = new Set(draft.areas.map((area) => area.key)); let n = 1; while (used.has(`a${n}`)) n += 1; return `a${n}`; };

/** What the server says that is missing, in words. */
export function problemText({ code, key }, draft) {
  const area = place(draft.areas.find((item) => item.key === key) ?? { name: "" });
  const day = DAYS[Number(key)];
  return {
    days_missing: "Qué días abrís y a qué hora.", day_missing: `Si abrís el ${day}.`, hours_missing: `A qué hora abrís y cerrás el ${day}.`, always_closed: "Todos los días figuran cerrados.",
    areas_missing: "Al menos un área, como Cocina o Salón.", too_many: "Son demasiadas áreas: sacá alguna.", name_missing: "Hay un área sin nombre.", name_taken: `Ya hay otra área que se llama ${area}.`,
    staff_missing: `Cuánta gente trabaja a la vez en ${area}.`, staff_order: `En ${area}, el máximo tiene que ser 1 o más y no puede ser menor que el mínimo.`, roles_missing: `Al menos un puesto en ${area}.`, role_repeated: `En ${area} hay un puesto repetido.`,
    area_hours: `Una de las dos horas de ${area}.`, peaks_wrong: `Las franjas de ${area} tienen que ir en punto o y media.`, management_missing: "Si siempre tiene que haber alguien a cargo del turno.", management_area: "Qué puesto está a cargo del turno.",
    level_missing: "Qué días son tranquilos y cuáles intensos.", rules_missing: "Las reglas de los turnos.", rules_wrong: "Las reglas tienen un valor que no se puede usar.",
  }[code] ?? "Falta un dato.";
}

/** Whether a suggestion belongs to a step. */
export function markBelongsTo(mark, section, draft) {
  const [kind, key] = mark.split(":");
  if (kind === "area" || kind === "staff" || kind === "roles") return section === (draft.areas.find((area) => area.key === key)?.is_management ? "management" : "areas");
  return { day: "days", management: "management", level: "demand", rules: "rules" }[kind] === section;
}
const marksOf = (draft, section) => draft.suggested.filter((mark) => markBelongsTo(mark, section, draft));

/** What was proposed in this step and nobody has confirmed. */
function suggestions(context, section, text) {
  const marks = marksOf(context.draft, section);
  if (marks.length === 0) return null;
  return notice("info", h("div", { class: "stack" }, h("p", null, text(marks)), h("div", null, button("Está bien así", { "data-focus-key": "agree", onClick: () => { context.settle(...marks); context.touch(); context.redraw(); } }))), { title: "Sugerido: revisalo" });
}

// --- Days and hours ---

/** "Martes a jueves de 11:00 a 23:00": equal days read as one. */
function dayGroups(draft) {
  const groups = new Map();
  for (const day of [...draft.days].sort((a, b) => a.week_day - b.week_day)) {
    if (!day.mode) continue;
    const text = day.mode === "closed" ? "cerrado" : day.mode === "free" ? "según cada área" : day.opening && day.closing ? `${day.opening.slice(0, 5)} a ${day.closing.slice(0, 5)}` : "falta la hora";
    groups.set(text, [...(groups.get(text) ?? []), day.week_day]);
  }
  return [...groups].map(([text, days]) => `${daysText(days)}: ${text}`);
}

const forEditor = (day) => {
  const own = day.mode === "open" && day.opening && day.closing ? span(day.opening, day.closing) : null;
  return { week_day: day.week_day, mode: day.mode === "open" && !own ? "closed" : day.mode, opening: own?.[0] ?? null, closing: own?.[1] ?? null };
};

function daysStep(context) {
  const { draft } = context;
  const el = h("div", { class: "stack-l" });
  const full = () => WEEK.every((number) => { const day = dayIn(draft, number); return day?.mode && (day.mode !== "open" || (day.opening && day.closing && day.opening !== day.closing)); });

  function put(days) {
    draft.days = days.map((day) => {
      const { is_closed: closed, opening = null, closing = null } = settingsOf(day);
      return { level: null, rush: [], ...dayIn(draft, day.week_day), week_day: day.week_day, mode: day.mode, opening: day.mode === "open" && !closed ? opening : null, closing: day.mode === "open" ? closing : null };
    });
  }

  function starter() {
    const days = daysField({ name: "days", legend: "Días que abrís", value: [] });
    const opening = textField({ name: "opening", label: "Abre", type: "time", value: "" });
    const closing = textField({ name: "closing", label: "Cierra", type: "time", value: "", hint: null });
    const error = h("p", { class: "field-error", role: "alert", hidden: true });
    const say = (text) => { error.hidden = !text; replace(error, text && [icon("alert", 16), h("span", null, text)]); return !text; };
    const build = () => {
      const own = opening.value && closing.value && span(opening.value, closing.value);
      if (!say(days.value.length === 0 ? "Marcá los días que abrís." : !opening.value || !closing.value ? "Escribí a qué hora abre y a qué hora cierra." : !own ? "Apertura y cierre no pueden ser iguales." : null)) { (days.value.length === 0 ? days : opening.value ? closing : opening).input.focus(); return false; }
      context.settle(...WEEK.map((number) => `day:${number}`));
      put(WEEK.map((number) => (days.value.includes(number) ? { week_day: number, mode: "open", opening: own[0], closing: own[1] } : { week_day: number, mode: "closed" })));
      return true;
    };
    replace(el, days.el, h("div", { class: "field-row" }, opening.el, closing.el), h("p", { class: "field-hint" }, "Si cierra después de la medianoche, poné esa hora igual: 02:00 es del día siguiente. Si algún día es distinto, lo cambiás en el paso que sigue."), error,
      h("div", { class: "actions" }, button("Armar la semana", { "data-focus-key": "build", onClick: () => { if (build()) { context.touch(); context.redraw(); } } }), button("Cada área tiene su propio horario", { kind: "quiet", "data-focus-key": "free", onClick: () => { put(WEEK.map((number) => ({ week_day: number, mode: "free" }))); context.touch(); context.redraw(); } })));
    // Whoever goes straight on has answered it too
    return () => { if (days.value.length === 0 && !opening.value && !closing.value) return true; if (!build()) return false; context.touch(); return true; };
  }

  if (draft.days.every((day) => !day.mode)) return { el, check: starter() };
  if (!full()) {
    // The assistant or an earlier visit left some days without an answer: they are proposed, and marked.
    replace(el, h("p", { class: "muted", role: "status" }, "Completando los días que faltan…"));
    context.suggest("days").then(() => context.redraw(), (error) => { if (error.name === "ApiError") replace(el, notice("bad", error.message)); else if (error.name !== "AbortError") throw error; });
    return { el };
  }
  let before = WEEK.map((number) => forEditor(dayIn(draft, number)));
  const editor = createHoursEditor(before, { onChange() {
    const now = editor.days();
    const changed = now.filter((day, i) => day.mode !== before[i].mode || day.opening !== before[i].opening || day.closing !== before[i].closing);
    if (changed.length === 0) return;
    before = now;
    put(now);
    context.settle(...changed.map((day) => `day:${day.week_day}`));
    context.touch();
  } });
  replace(el, suggestions(context, "days", (marks) => `No nos dijiste qué pasa con estos días y pusimos algo razonable: ${list(marks.map((mark) => DAYS[Number(mark.split(":")[1])]))}.`), editor.el);
  return { el, check: () => editor.check() };
}

// --- Areas and their roles ---

const withHours = (area) => ({ ...area, opening_time: area.opening_time ?? MIDNIGHT, closing_time: area.closing_time ?? MIDNIGHT });
/** The areas of the draft as the rest of the app knows them: with a number and always with hours. */
const asAreas = (draft) => draft.areas.map((area, i) => ({ ...withHours(area), id: i + 1, name: area.name || "Sin nombre", minimum_staff: area.minimum_staff ?? 0, maximum_staff: area.maximum_staff ?? 0, peaks: area.peaks ?? [] }));

const suggestedTag = (show) => show && status("info", "Sugerido");

function areaCard(context, area, style) {
  const { draft } = context;
  const id = uid("area");
  const own = context.problems.filter((problem) => problem.key === area.key && problem.code !== "management_area");
  const changed = (...marks) => { context.settle(`area:${area.key}`, ...marks); context.touch(); };

  const numbers = (name, label) => {
    const input = h("input", { type: "text", inputmode: "numeric", maxlength: 4, autocomplete: "off", value: area[name] ?? "", "aria-label": `${label} de personas a la vez en ${place(area)}`, data: { focusKey: `${name}-${area.key}` } });
    input.addEventListener("focus", () => input.select());
    input.addEventListener("input", () => {
      const error = integerError(input.value.trim() || "x", name === "maximum_staff" ? 1 : 0, 1000);
      if (error) input.setAttribute("aria-invalid", "true"); else input.removeAttribute("aria-invalid");
      area[name] = error ? null : Number(input.value);
      tag.hidden = true;
      changed(`staff:${area.key}`);
    });
    return input;
  };
  const tag = h("span", { hidden: !context.isSuggested(`staff:${area.key}`) }, suggestedTag(true));
  const low = numbers("minimum_staff", "Mínimo");
  const high = numbers("maximum_staff", "Máximo");

  const add = h("input", { type: "text", maxlength: 120, autocomplete: "off", placeholder: area.is_management ? "Encargado de turno" : "Agregar un puesto", "aria-label": `Agregar un puesto en ${place(area)}`, data: { focusKey: `role-${area.key}` } });
  const addRole = () => {
    const name = add.value.trim();
    if (!name) return false;
    if (area.roles.some((role) => fold(role) === fold(name))) { toast(`${place(area)} ya tiene el puesto ${name}.`, "bad"); return false; }
    area.roles = [...area.roles.filter(Boolean), name];
    add.value = "";
    changed(`roles:${area.key}`);
    return true;
  };
  add.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); if (addRole()) context.redraw(); } });

  const edit = () => openAreaDialog({ ...withHours(area), minimum_staff: area.minimum_staff ?? 1, maximum_staff: area.maximum_staff ?? 1 }, { management: area.is_management, save(values) {
    const same = values.opening_time === values.closing_time;
    Object.assign(area, { name: values.name, emoji: values.emoji, minimum_staff: values.minimum_staff, maximum_staff: values.maximum_staff, opening_time: same ? null : values.opening_time, closing_time: same ? null : values.closing_time });
    changed(`staff:${area.key}`);
    context.redraw();
  } });
  const remove = () => {
    const at = draft.areas.indexOf(area);
    draft.areas.splice(at, 1);
    if (area.is_management && leadAreas(draft).length === 0) draft.has_management = false;
    context.touch();
    context.redraw();
    context.said = toast(`${place(area)} no va a estar.`, "good", { label: "Deshacer", run: () => { if (context.signal.aborted || draft.areas.includes(area)) return; draft.areas.splice(at, 0, area); if (area.is_management) draft.has_management = true; context.touch(); context.redraw(); } });
  };

  const el = h("li", { class: ["guide-area", style.tone], "aria-labelledby": id },
    h("div", { class: "guide-area-head" }, areaBadge(style), h("div", { class: "grow" }, h("h3", { id }, area.name || "Sin nombre", " ", suggestedTag(context.isSuggested(`area:${area.key}`))), h("p", { class: "muted small" }, area.opening_time ? describeHours(area) : "Abre y cierra con la sucursal")),
      iconButton(`Cambiar el nombre, el emoji o el horario de ${place(area)}`, "edit", edit, { "data-focus-key": `edit-${area.key}` }), iconButton(`Quitar ${place(area)}`, "trash", remove)),
    h("div", { class: "guide-area-row" }, h("span", { class: "guide-label" }, "Puestos ", suggestedTag(context.isSuggested(`roles:${area.key}`))),
      h("div", { class: "chips" }, area.roles.filter(Boolean).map((role) => h("span", { class: "chip" }, role, iconButton(`Quitar el puesto ${role}`, "close", () => { area.roles = area.roles.filter((other) => other !== role); changed(`roles:${area.key}`); context.redraw(); }))),
        h("span", { class: "chip-add" }, add, iconButton(`Agregar el puesto en ${place(area)}`, "plus", () => { if (addRole()) context.redraw(); else add.focus(); })))),
    h("div", { class: "guide-area-row" }, h("span", { class: "guide-label" }, "Gente a la vez ", tag), h("div", { class: "guide-staff" }, "De", low, "a", high, h("span", { class: "muted small" }, area.is_management ? "Si falta gente, la semana se arma igual y te avisa." : "El mínimo se cumple siempre; el máximo, en lo más intenso."))),
    own.length > 0 && h("ul", { class: "guide-missing" }, own.map((problem) => h("li", null, icon("alert", 14), problemText(problem, draft)))));
  /** What was typed and not added yet counts too. */
  return { el, take: () => { if (add.value.trim()) addRole(); } };
}

const cardsOf = (context, areas) => {
  const styled = asAreas(context.draft);
  const styles = styleAreas(styled);
  return areas.map((area) => areaCard(context, area, styles.get(context.draft.areas.indexOf(area) + 1)));
};

const fromTemplate = (draft, template) => ({ key: freeKey(draft), name: template.name, emoji: null, opening_time: null, closing_time: null, minimum_staff: template.minimum_staff, maximum_staff: template.maximum_staff, is_management: template.is_management, roles: [...template.roles], peaks: null });

function areasStep(context) {
  const { draft, existing, templates } = context;
  const areas = plainAreas(draft);
  const taken = new Set([...existing.areas, ...draft.areas.map((area) => area.name)].map(fold));
  const cards = cardsOf(context, areas);
  const include = (area, marks) => { draft.areas.splice(areas.length, 0, area); draft.suggested.push(...marks.map((mark) => `${mark}:${area.key}`)); context.touch(); context.redraw(); };

  const other = h("input", { type: "text", maxlength: 120, autocomplete: "off", placeholder: "Otra: Parrilla, Terraza…", "aria-label": "Otra área", data: { focusKey: "other-area" } });
  const addOther = () => {
    const name = other.value.trim();
    if (!name) return;
    if (taken.has(fold(name))) return void toast(`${name} ya está.`, "bad");
    other.value = "";
    include({ ...fromTemplate(draft, { name, roles: [], minimum_staff: 1, maximum_staff: 3, is_management: false }) }, ["staff"]);
  };
  other.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); addOther(); } });

  const free = templates.filter((template) => !template.is_management && !taken.has(fold(template.name)));
  return {
    el: h("div", { class: "stack-l" },
      existing.areas.length > 0 && h("p", { class: "muted" }, `Ya tenés ${list(existing.areas)}. La guía no las cambia: acá podés sumar otras.`),
      h("div", { class: "chips", role: "group", "aria-label": "Áreas para agregar" }, free.map((template) => button(template.name, { class: "chip-btn", iconName: "plus", "data-focus-key": `t-${template.name}`, onClick: () => include(fromTemplate(draft, template), ["staff", "roles"]) })),
        h("span", { class: "chip-add" }, other, iconButton("Agregar esa área", "plus", addOther))),
      cards.length > 0 && h("ul", { class: "guide-areas" }, cards.map((card) => card.el))),
    check() { addOther(); for (const card of cards) card.take(); return true; },
  };
}

// --- Management ---

function managementStep(context) {
  const { draft, templates } = context;
  const cards = cardsOf(context, leadAreas(draft));
  const choose = (yes) => {
    draft.has_management = yes;
    context.settle("management");
    if (!yes) draft.areas = plainAreas(draft);
    else if (leadAreas(draft).length === 0) {
      const area = fromTemplate(draft, templates.find((template) => template.is_management));
      draft.areas.push(area);
      draft.suggested.push(`staff:${area.key}`, `roles:${area.key}`);
    }
    context.touch();
    context.redraw();
  };
  const answer = choiceField({ name: "management", legend: "¿Tiene que haber siempre alguien a cargo?", value: draft.has_management === null ? "" : draft.has_management ? "yes" : "no", options: [{ value: "yes", label: "Sí, un encargado o jefe de turno" }, { value: "no", label: "No, o no hace falta planificarlo aparte" }] });
  answer.el.addEventListener("change", () => choose(answer.value === "yes"));
  return {
    el: h("div", { class: "stack-l" }, answer.el, context.isSuggested("management") && suggestedTag(true), cards.length > 0 && h("ul", { class: "guide-areas" }, cards.map((card) => card.el))),
    check() { for (const card of cards) card.take(); return true; },
  };
}

// --- How busy each day is ---

const settingsFor = (context) => (context.existing.hours ? context.settings : WEEK.map((number) => { const day = dayIn(context.draft, number); return { week_day: number, is_closed: day?.mode === "closed", opening: day?.opening ?? MIDNIGHT, closing: day?.closing ?? MIDNIGHT }; }));
const isShut = (context, number) => (context.existing.hours ? context.existing.closed.includes(number) : dayIn(context.draft, number)?.mode === "closed");
const levelName = (level) => LEVELS.find((item) => item.id === level)?.label ?? "Sin definir";

function demandStep(context) {
  const { draft } = context;
  const el = h("div", { class: "stack-l" });
  let day = Math.max(0, WEEK.findIndex((number) => !isShut(context, number)));
  let table = null; // {areas, styles, openings, staff}
  let turn = 0;
  const wrong = new Map();
  const report = h("div", { role: "alert" });
  const grid = h("div", { class: "stack" });
  const cards = h("ul", { class: "demand-days" });
  const rushes = h("div", { class: "stack" });

  const ensure = (number) => { let own = dayIn(draft, number); if (!own) { own = { week_day: number, mode: null, opening: null, closing: null, level: null, rush: [] }; draft.days = [...draft.days, own].sort((a, b) => a.week_day - b.week_day); } return own; };

  /** `fresh`: day whose numbers go back to what is proposed for it, also in the areas corrected by hand. */
  async function refresh(fresh = []) {
    const mine = ++turn;
    let answer;
    try { answer = await context.preview(); } catch (error) {
      if (error.name === "AbortError" || mine !== turn) return;
      if (error.name !== "ApiError") throw error;
      return void replace(report, notice("bad", error.message));
    }
    if (mine !== turn || context.signal.aborted) return;
    replace(report);
    const areas = asAreas(draft);
    const settings = settingsFor(context);
    table = { areas, styles: styleAreas(areas), openings: new Map(areas.map((area) => [area.id, openingsByDay(area, settings)])), staff: {} };
    areas.forEach((area, i) => {
      const own = draft.areas[i];
      const found = answer.areas.find((item) => item.key === own.key);
      const staff = staffOf({ ...area, peaks: found?.peaks ?? [] });
      if (own.peaks !== null && found) {
        for (const number of fresh) {
          for (const slot of table.openings.get(area.id)[number].flatMap(slotsOf)) setAt(staff, slot, area.minimum_staff);
          for (const stretch of found.days[number]) for (const slot of slotsOf(stretch)) setAt(staff, slot, stretch.staff);
        }
        if (fresh.length > 0) { own.peaks = peaksFrom(staff, area.minimum_staff); context.touch(); }
      }
      table.staff[area.id] = staff;
    });
    draw();
  }

  const total = (number) => table.areas.reduce((sum, area) => sum + hoursOfDay(table.staff[area.id], table.openings.get(area.id)[number]), 0);
  const forget = (number) => { for (const key of [...wrong.keys()]) if (key.startsWith(`${number}/`)) wrong.delete(key); };

  function setLevel(number, level) {
    ensure(number).level = level;
    context.settle(`level:${number}`);
    forget(number);
    day = number;
    context.touch();
    draw();
    refresh([number]);
  }

  function draw() {
    const key = el.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
    replace(cards, WEEK.map((number) => {
      const shut = isShut(context, number);
      const level = dayIn(draft, number)?.level ?? null;
      const select = h("select", { "aria-label": `Cómo es el ${DAYS[number]}`, disabled: shut, data: { focusKey: `level-${number}` }, on: { change: () => setLevel(number, Number(select.value)) } }, level === null && h("option", { value: "" }, shut ? "No abre" : "Elegir"), LEVELS.map((item) => h("option", { value: item.id }, item.label)));
      select.value = level ?? "";
      return h("li", { class: ["demand-day", number === day && "is-current"] },
        h("button", { type: "button", "aria-pressed": number === day, data: { focusKey: `day-${number}` }, on: { click: () => { day = number; draw(); } } }, h("strong", null, sentence(DAYS[number])), h("span", { data: { total: number } }, shut ? "Cerrado" : table ? hours(total(number)) : "")), select);
    }));
    drawRush();
    drawTable();
    if (key) el.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function drawRush() {
    if (isShut(context, day)) return void replace(rushes);
    const own = ensure(day);
    const save = (list_) => { own.rush = list_; forget(day); context.touch(); refresh([day]); };
    const row = (window, i) => {
      const time = (edge, label) => h("input", { type: "time", step: 1800, value: window[edge].slice(0, 5), "aria-label": `${label} qué hora, ${DAYS[day]}`, data: { focusKey: `rush-${edge}-${i}` }, on: { change: (event) => { const { value } = event.target; if (!value) return; const other = window[edge === "start" ? "end" : "start"].slice(0, 5); if (value === other) return void toast("Tiene que terminar a otra hora de la que empieza.", "bad"); save(own.rush.map((item, at) => (at === i ? { ...item, [edge]: `${value}:00` } : item))); } } });
      return h("li", { class: "peak-times" }, time("start", "Desde"), h("span", { "aria-hidden": "true" }, "a"), time("end", "Hasta"), iconButton("Quitar esas horas", "trash", () => { save(own.rush.filter((_, at) => at !== i)); drawRush(); }));
    };
    const [from, to] = usualRush(context, day);
    const others = WEEK.filter((number) => number !== day && !isShut(context, number));
    replace(rushes, h("h3", null, `¿A qué hora hay más trabajo el ${DAYS[day]}?`),
      own.rush.length === 0 ? h("p", { class: "muted" }, "Como no dijiste otra cosa, contamos el almuerzo (12 a 15) y la cena (19 a 22).") : h("ul", { class: "stack" }, own.rush.map(row)),
      h("div", { class: "actions" }, own.rush.length < MAX_RUSH && button(own.rush.length === 0 ? "Elegir las horas" : "Agregar otras horas", { iconName: "plus", "data-focus-key": "add-rush", onClick: () => { save([...own.rush, { start: from, end: to }]); drawRush(); rushes.querySelectorAll("input")[own.rush.length * 2 - 2]?.focus(); } }),
        own.rush.length > 0 && others.length > 0 && button("Usar las mismas todos los días", { kind: "quiet", "data-focus-key": "same-rush", onClick: () => { for (const number of others) { ensure(number).rush = own.rush.map((item) => ({ ...item })); forget(number); } context.touch(); refresh(others); toast("Los demás días usan las mismas horas."); } })));
  }

  function drawTable() {
    if (!table) return;
    const rows = table.areas.map((area) => ({ area, staff: table.staff[area.id], openings: table.openings.get(area.id)[day] }));
    const shown = demandTable({
      day, rows, styles: table.styles, wrong,
      onWrite(area) { const own = draft.areas[area.id - 1]; own.peaks = peaksFrom(table.staff[area.id], area.minimum_staff); again.hidden = false; context.touch(); },
      onTotal(sum) { const card = cards.querySelector(`[data-total="${day}"]`); if (card) card.textContent = hours(sum); },
    });
    const again = button("Volver a la propuesta", { kind: "quiet", iconName: "wand", "data-focus-key": "again", hidden: draft.areas.every((area) => area.peaks === null), onClick: () => { forget(day); refresh([day]); } });
    replace(grid, h("div", { class: "card-head" }, h("h3", null, `Gente que hace falta el ${DAYS[day]}, hora por hora`), shown && again), shown ?? h("p", { class: "muted" }, isShut(context, day) ? "Ese día no abre." : "Ninguna área abre ese día."),
      shown && h("p", { class: "muted small" }, "Sale del mínimo y el máximo de cada área. Podés corregir cualquier número: son los que va a usar el planificador."));
  }

  if (draft.areas.length === 0) return { el: h("p", { class: "muted" }, context.existing.areas.length > 0 ? "No agregaste áreas, así que no hay nada para calcular acá." : "Primero hace falta al menos un área.") };
  const undecided = WEEK.filter((number) => !isShut(context, number) && !dayIn(draft, number)?.level);
  replace(el, suggestions(context, "demand", (marks) => `Pusimos un nivel a ${list(marks.map((mark) => DAYS[Number(mark.split(":")[1])]))}. Cambialo si no es así.`),
    undecided.length > 1 && h("div", { class: "guide-all" }, h("span", null, "Para empezar, casi todos son"), segmented("Cómo son casi todos los días", LEVELS, null, (level) => { for (const number of undecided) ensure(number).level = level; context.settle(...undecided.map((number) => `level:${number}`)); context.touch(); context.redraw(); }), h("span", { class: "muted small" }, "y después cambiá los que no.")),
    cards, rushes, grid, report);
  draw();
  refresh();
  return {
    el,
    check() {
      if (wrong.size === 0) return true;
      const [key] = wrong.keys();
      day = Number(key.split("/")[0]);
      draw();
      replace(report, notice("bad", "Hay un número que no se entiende. Tiene que ser entero, de 0 a 1000."));
      grid.querySelector(`[data-focus-key="${CSS.escape(`c-${key}`)}"]`)?.focus();
      return false;
    },
  };
}

/** Two hours to start from: the first evening ones that are inside of the opening. */
function usualRush(context, number) {
  const own = settingsFor(context).find((item) => item.week_day === number);
  const open = own && span(own.opening, own.closing);
  const start = open ? Math.max(open[0], Math.min(20 * 60, open[1] - 120)) : 20 * 60;
  const half = Math.floor(start / 30) * 30;
  return [`${clock(half % DAY_MINUTES)}:00`, `${clock((half + 120) % DAY_MINUTES)}:00`];
}

// --- Rules ---

function rulesStep(context) {
  const { draft } = context;
  const value = { ...rules(), ...Object.fromEntries(Object.entries(draft.rules ?? {}).filter(([, item]) => item !== null)) };
  const { fields, layout, validate, read } = ruleFields(value);
  const values = () => Object.fromEntries(fields.map((field) => [field.name, field.value]));
  const form = h("div", { class: "form" }, layout);
  const write = () => {
    const errors = validate(values());
    if (Object.values(errors).some(Boolean)) return errors;
    draft.rules = pick(read(values()));
    context.settle("rules");
    return null;
  };
  const touched = () => { if (!write()) context.touch(); };
  form.addEventListener("change", touched);
  return {
    el: h("div", { class: "stack-l" }, context.isSuggested("rules") && h("div", null, suggestedTag(true)), form, h("p", { class: "muted small" }, "Los valores que ves siguen la ley alemana de jornada. Tu país o tu convenio pueden pedir otra cosa: revisalos con quien te asesora. Los menores de 18 tienen límites más estrictos, que la app aplica sola.")),
    check() {
      const errors = write();
      for (const field of fields) field.setError(errors?.[field.name] ?? null);
      if (errors) fields.find((field) => errors[field.name])?.input.focus();
      return !errors;
    },
  };
}
const RULES = ["min_shift_minutes", "max_shift_minutes", "min_rest_minutes", "max_days_per_week", "max_week_minutes", "notice_days", "breaks_paid"];
const pick = (value) => Object.fromEntries(RULES.map((name) => [name, value[name]]));

// --- The steps ---

/** `applies(existing)`: false when the branch already has it, and then it is only shown. */
export const STEPS = [
  { id: "days", title: "Días y horarios", question: "¿Qué días abrís y a qué hora?", applies: (existing) => !existing.hours, draw: daysStep },
  { id: "areas", title: "Áreas y puestos", question: "¿En qué áreas trabaja tu gente?", help: "Elegí las que tengas. En cada una, qué puestos hay y cuánta gente trabaja al mismo tiempo.", applies: () => true, draw: areasStep },
  { id: "management", title: "Quién dirige el turno", question: "¿Quién queda a cargo de cada turno?", help: "Si marcás que sí, el planificador trata de que siempre haya alguien. No tiene que ver con quién entra a la app.", applies: (existing) => !existing.has_management, draw: managementStep },
  { id: "demand", title: "Días intensos", question: "¿Qué días explota y cuáles son tranquilos?", help: "Con eso calculamos cuánta gente hace falta a cada hora.", applies: () => true, draw: demandStep },
  { id: "rules", title: "Reglas de turnos", question: "¿Qué límites tienen los turnos?", help: "Valen para toda la empresa. Si no tenés nada distinto, dejalos como están.", applies: (existing) => !existing.rules, draw: rulesStep },
  { id: "review", title: "Resumen", applies: () => true },
];

const areaText = (area) => `${place(area)} (${area.minimum_staff === null || area.maximum_staff === null ? "falta cuánta gente" : staffRange(area)})`;
const ruleText = (value) => `Turnos de ${num(value.min_shift_minutes / 60)} a ${num(value.max_shift_minutes / 60)} h, ${num(value.min_rest_minutes / 60)} h de descanso, hasta ${plural(value.max_days_per_week, "día", "días")} por semana`;

function levelText(context) {
  const open = WEEK.filter((number) => !isShut(context, number));
  const parts = [3, 2, 1].map((level) => [level, open.filter((number) => dayIn(context.draft, number)?.level === level)]).filter(([, days]) => days.length > 0);
  return parts.map(([level, days]) => `${daysText(days)}: ${levelName(level).toLowerCase()}`).join(". ");
}

/** One line about a section and how it is: ready | suggested | missing | has (the branch already had it). */
export function summaryOf(id, context) {
  const { draft, existing, problems } = context;
  const missing = problems.some((problem) => problem.section === id);
  const has = { days: existing.hours, management: existing.has_management, rules: existing.rules }[id];
  if (has) return { state: "ready", text: "Ya está cargado" };
  const text = {
    days: () => dayGroups(draft).join(". "),
    areas: () => [...existing.areas, ...plainAreas(draft).map(areaText)].join(", "),
    management: () => (draft.has_management === null ? "" : draft.has_management ? leadAreas(draft).map((area) => (area.roles.length > 0 ? list(area.roles) : place(area))).join(", ") : "Sin nadie aparte"),
    demand: () => (draft.areas.length === 0 && existing.areas.length > 0 ? "Sin áreas nuevas" : levelText(context)),
    rules: () => (draft.rules && !missing ? ruleText(draft.rules) : ""),
  }[id]();
  // Without areas there is nobody to count yet.
  const waiting = id === "demand" && draft.areas.length === 0 && existing.areas.length === 0;
  return { state: missing || waiting || !text ? "missing" : marksOf(draft, id).length > 0 ? "suggested" : "ready", text: text || "Falta" };
}

/** Everything that will be saved, to read it once more and to correct it. */
export function reviewStep(context, { steps, apply, nothingLeft }) {
  const { draft, existing } = context;
  const report = h("div", { role: "alert" });
  const work = h("p", { class: "muted" });
  if (nothingLeft) return { el: h("section", { class: "panel" }, h("h2", null, "Esta sucursal ya está configurada"), h("p", null, "La guía no cambia nada de lo que tenés. Si querés sumar un área, volvé a Áreas y puestos; lo demás se cambia en Ajustes y en el Planificador."), h("div", { class: "actions" }, button("Agregar un área", { onClick: () => context.go("areas") }), h("a", { class: "btn btn-plain", href: link("/ajustes") }, "Ir a Ajustes"))) };

  const problems = context.problems;
  const own = steps.filter((item) => item.id !== "review");
  const line = (text, mark) => h("li", null, text, " ", suggestedTag(mark && context.isSuggested(mark)));
  const byDay = (marked) => [...draft.days].sort((a, b) => a.week_day - b.week_day).filter((day) => day.mode).map((day) => marked(day));
  const content = {
    days: () => byDay((day) => { const shown = forEditor(day); return line(`${sentence(DAYS[day.week_day])}: ${shown.mode === "closed" ? "cerrado" : shown.mode === "free" ? "según cada área" : hoursText(shown)}`, `day:${day.week_day}`); }),
    areas: () => plainAreas(draft).map((area) => h("li", null, h("strong", null, place(area)), " ", suggestedTag(["area", "staff", "roles"].some((kind) => context.isSuggested(`${kind}:${area.key}`))), h("span", { class: "cell-sub" }, [area.roles.length > 0 ? list(area.roles) : "Sin puestos", area.minimum_staff !== null && area.maximum_staff !== null && sentence(`${staffRange(area)} a la vez`), area.opening_time && describeHours(area)].filter(Boolean).join(". ")))),
    management: () => (draft.has_management === null ? [] : draft.has_management ? leadAreas(draft).map((area) => line(`${area.roles.length > 0 ? list(area.roles) : place(area)}, ${area.minimum_staff === null || area.maximum_staff === null ? "falta cuánta gente" : `${staffRange(area)} a la vez`}`, `staff:${area.key}`)) : [line("Nadie aparte", "management")]),
    demand: () => WEEK.filter((number) => !isShut(context, number) && dayIn(draft, number)?.level).map((number) => h("li", null, `${sentence(DAYS[number])}: ${levelName(dayIn(draft, number).level).toLowerCase()} `, h("span", { class: "muted", data: { hours: number } }), " ", suggestedTag(context.isSuggested(`level:${number}`)))),
    rules: () => (draft.rules ? [line(`${ruleText(draft.rules)}. Aviso previo: ${plural(draft.rules.notice_days ?? 0, "día", "días")}. Las pausas ${draft.rules.breaks_paid ? "se pagan" : "no se pagan"}.`, "rules")] : []),
  };
  const cards = own.map((item) => {
    const missing = problems.filter((problem) => problem.section === item.id);
    const rows = content[item.id]();
    if (item.id === "demand" && draft.areas.length === 0 && existing.areas.length > 0) return null;
    return h("section", { class: ["guide-review", missing.length > 0 && "is-missing"], "aria-label": item.title }, h("div", { class: "card-head" }, h("h2", null, item.title), button("Cambiar", { kind: "quiet", "aria-label": `Cambiar ${item.title}`, "data-focus-key": `edit-${item.id}`, onClick: () => context.go(item.id) })),
      rows.length > 0 && h("ul", { class: "plain-lines" }, rows),
      missing.length > 0 && h("ul", { class: "guide-missing" }, missing.map((problem) => h("li", null, icon("alert", 14), problemText(problem, draft)))));
  });

  const fill = button("Completar con lo sugerido", { kind: "primary", "data-focus-key": "fill", onClick: () => context.once(fill, report, async () => { await context.suggest(); context.redraw(); }) });
  const save = button("Confirmar y configurar", { kind: "primary", class: "btn-l", "data-focus-key": "apply", onClick: () => context.once(save, report, apply) });
  const some = draft.suggested.length > 0;
  const el = h("div", { class: "stack-l" },
    problems.length > 0 ? notice("warn", h("div", { class: "stack" }, h("p", null, "Podés contestarlo o dejar que lo completemos con valores habituales, que quedan marcados."), h("div", { class: "actions" }, fill)), { title: `Todavía ${problems.length === 1 ? "falta un dato" : `faltan ${num(problems.length)} datos`}` })
      : some ? notice("info", "Lo que dice Sugerido lo pusimos nosotros porque no lo sabíamos. Miralo antes de confirmar.") : null,
    draft.unclear.length > 0 && notice("warn", h("ul", { class: "points" }, draft.unclear.map((text, i) => h("li", null, text, " ", button("Ya está", { kind: "quiet", "aria-label": `Ya está resuelto: ${text}`, onClick: () => { draft.unclear.splice(i, 1); context.touch(); context.redraw(); } })))), { title: "Quedó sin entender" }),
    h("div", { class: "guide-reviews" }, cards), work, report,
    h("div", { class: "panel-foot" }, problems.length === 0 && save, own.length > 0 && button("Atrás", { "data-focus-key": "back", onClick: () => context.go(own.at(-1).id) }), h("p", { class: "muted small" }, "Se guarda todo junto. Después lo podés cambiar cuando quieras.")));

  if (draft.areas.length > 0) context.preview().then((answer) => {
    const areas = asAreas(draft);
    const settings = settingsFor(context);
    const need = (number) => areas.reduce((sum, area, i) => sum + hoursOfDay(staffOf({ ...area, peaks: answer.areas.find((item) => item.key === draft.areas[i].key)?.peaks ?? [] }), openingsByDay(area, settings)[number]), 0);
    const each = WEEK.map((number) => (isShut(context, number) ? 0 : need(number)));
    for (const item of el.querySelectorAll("[data-hours]")) item.textContent = `(${hours(each[Number(item.dataset.hours)])} de trabajo)`;
    work.textContent = `Son unas ${hours(Math.round(each.reduce((sum, value) => sum + value, 0)))} de trabajo por semana entre todas las áreas.`;
  }, (error) => { if (error.name !== "ApiError" && error.name !== "AbortError") throw error; });
  return { el };
}
