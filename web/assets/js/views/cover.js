// Somebody does not come: ask the team who can, see what they answer, and choose. The shift passes to whoever covers it.
import { del, get, post } from "../api.js";
import { addDays, fullDate, minutesFrom, now, today } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { choiceField, createForm } from "../forms.js";
import { hours, list, sentence } from "../format.js";
import { inside, t, tn } from "../i18n.js";
import { translateMessage } from "../errors.js";
import { icon } from "../icons.js";
import { button, createLoader, notice, status, toast } from "../ui.js";

const EVERY_MS = 15_000;
const time = (moment) => moment.slice(11, 16);
const dayText = (date) => (date === today() ? t("hoy") : date === addDays(today(), 1) ? t("mañana") : inside(fullDate(date)));
/** "Cocina, hoy de 17:00 a 23:00" */
const shiftText = (item) => t("{area}, {day} de {from} a {to}", { area: item.area_name, day: dayText(item.date), from: time(item.start_date_time), to: time(item.end_date_time) });
const said = (request, answer) => request.answers.filter((item) => item.answer === answer);

/** Whether it still makes sense to look for somebody. */
export const canCover = (shift) => minutesFrom(today(), shift.end_date_time) > now().minutes;

/** The whole of it for one shift. `reload`: the week behind has changed. */
export function openCoverDialog({ shiftId, name, reload }) {
  const controller = new AbortController();
  const body = h("div", { class: "stack-l" });
  const load = createLoader(body, { signal: controller.signal, rows: 5 });
  let timer = 0;
  let form = null;
  const dialog = openDialog({ title: t("{name} no viene", { name }), body, isBusy: () => Boolean(form?.busy), onClose: () => { clearInterval(timer); controller.abort(); } });
  /** The week behind is drawn again, and what had the focus may be gone. */
  async function finish() {
    dialog.close({ force: true });
    await reload();
    if (document.activeElement === document.body) document.querySelector("main h1")?.focus({ preventScroll: true });
  }
  const lost = (message) => { toast(message, "bad"); finish(); };
  load((signal) => get(`/shift/${shiftId}/cover`, { signal }), draw);

  function draw(options) {
    if (options.request) return follow(options.request);
    if (!options.is_published) {
      return replace(body, notice("info", t("El equipo todavía no ve esta semana, así que no hay a quién avisarle. Publicala primero, o dale el turno a otra persona a mano."), { title: t("La semana no está publicada") }),
        h("div", { class: "dialog-foot" }, button(t("Entendido"), { kind: "primary", onClick: () => dialog.close() })));
    }
    ask(options);
  }

  const comesAfterAll = async () => {
    const done = await confirmDialog({ title: t("¿{name} viene igual?", { name }), message: t("El turno sigue siendo suyo y ese día queda como estaba antes."), confirmLabel: t("Sí, viene"), cancelLabel: t("Volver"), action: () => del(`/shift/${shiftId}/cover`), onStale: (error) => lost(error.message) });
    if (!done) return;
    toast(t("Listo: el turno sigue siendo de {name}.", { name }));
    finish();
  };

  function ask({ shift, noted, candidates, others }) {
    // It was noted before, here or in the calendar: only somebody to cover it is missing
    const already = noted && notice("info", h("div", { class: "stack" }, h("p", null, t("Ese día ya está bloqueado y sus horas se anotan aparte. El turno sigue sin cubrir.")), h("div", { class: "actions" }, button(t("Al final viene"), { onClick: comesAfterAll }))), { title: t("Ya está anotado que no viene") });
    if (noted && candidates.length === 0) {
      return replace(body, h("p", null, h("strong", null, shiftText(shift))), already, notice("warn", t("Nadie más con ese puesto está libre y descansado para ese turno."), { title: t("No hay a quién preguntarle") }),
        h("div", { class: "dialog-foot" }, button(t("Cerrar"), { onClick: () => dialog.close() })));
    }
    const reason = choiceField({ name: "reason", legend: t("¿Por qué no viene?"), value: noted ?? "", options: [{ value: "sick", label: t("Por enfermedad") }, { value: "other", label: t("Por otro motivo") }], hint: t("Lo ven solo quienes manejan la sucursal y esa persona, no el resto del equipo. Ese día queda bloqueado, y sus horas se anotan aparte.") });
    const detail = (item) => [t("Con este turno tendría {hours} de {contract}", { hours: hours(item.week_hours), contract: hours(item.contracted_hours) }), item.warning && (translateMessage(item.warning) ?? item.warning), !item.can_be_told && t("no usa la app, hay que llamar")].filter(Boolean).map((part) => sentence(part).replace(/\.$/, "")).join(". "); // "Std." already has its own
    const boxes = candidates.map((item) => ({ item, input: h("input", { type: "checkbox", checked: item.can_be_told && !item.warning }) }));
    const chosen = () => boxes.filter(({ input }) => input.checked).map(({ item }) => item);
    const count = () => { form.submit.querySelector(".btn-label").textContent = label(); };
    const label = () => { const told = chosen().filter((item) => item.can_be_told).length; return candidates.length === 0 ? t("Anotar que no viene") : told === 0 ? t("Buscar quién cubra") : tn(told, "Preguntarle a 1 persona", "Preguntarles a {n} personas"); };
    const people = h("fieldset", { class: "field choices" }, h("legend", null, t("A quién le preguntamos")),
      h("ul", { class: "pick-list" }, boxes.map(({ item, input }) => h("li", null, h("label", { class: "toggle-row" }, input, h("span", null, h("strong", null, item.name), h("span", { class: ["cell-sub", item.warning && "text-warn"] }, detail(item))))))));
    people.addEventListener("change", count);

    form = createForm({
      fields: [reason], foot: "dialog-foot", submitLabel: candidates.length === 0 ? t("Anotar que no viene") : t("Buscar quién cubra"), busyLabel: candidates.length === 0 ? t("Guardando…") : t("Avisando…"), onStale: (error) => lost(error.message),
      layout: [
        h("p", null, h("strong", null, shiftText(shift))), already || reason.el,
        candidates.length > 0 ? people : notice("warn", t("Nadie más con ese puesto está libre y descansado para ese turno."), { title: t("No hay a quién preguntarle") }),
        others.length > 0 && h("details", { class: "fold" }, h("summary", null, tn(others.length, "1 persona con ese puesto no puede", "{n} personas con ese puesto no pueden")),
          h("ul", { class: "plain-list" }, others.map((item) => h("li", { class: "line" }, h("span", { class: "grow" }, item.name, h("span", { class: "cell-sub" }, translateMessage(item.detail) ?? item.detail)))))),
        candidates.length > 0 && notice("info", t("Les llega un aviso que dice el área y el horario. No dice quién falta ni por qué. Quien puede contesta que sí, y vos elegís.")),
      ],
      validate: (values) => ({ reason: values.reason ? null : t("Elegí por qué no viene.") }),
      async onSubmit(values) {
        const ids = chosen().map((item) => item.employee_id);
        if (ids.length === 0 && candidates.length > 0) return void form.showErrors({}, t("Elegí al menos a una persona."));
        const request = await post(`/shift/${shiftId}/cover`, { version: shift.version, is_sick: values.reason === "sick", employee_ids: ids });
        form = null;
        if (!request) { toast(t("Quedó anotado. El turno sigue sin cubrir.")); return void finish(); }
        const told = request.answers.filter((item) => item.was_told).length;
        toast(told > 0 ? tn(told, "Le avisamos a 1 persona.", "Les avisamos a {n} personas.") : t("Quedó anotado. Nadie de los que elegiste usa la app: llamalos vos."));
        follow(request);
        dialog.el.querySelector("h2").focus({ preventScroll: true });
        reload();
      },
    });
    replace(body, form.el);
    count();
  }

  function follow(request) {
    clearInterval(timer);
    timer = setInterval(async () => {
      if (document.visibilityState !== "visible" || document.querySelectorAll("dialog[open]").length > 1) return;
      const over = t("Ese turno ya no hace falta cubrirlo.");
      const next = await get(`/shift/${shiftId}/cover`, { signal: controller.signal }).catch((error) => (error.status === 404 ? { request: null } : null));
      if (!next || controller.signal.aborted || document.querySelectorAll("dialog[open]").length > 1) return;
      if (next.request) paint(next.request); else lost(over); // another manager has decided
    }, EVERY_MS);
    paint(request);
  }

  function paint(request) {
    const key = body.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
    replace(body, answers(request, { onDone: finish }));
    if (key) body.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }
}

/** Who said what, and the buttons to decide. */
function answers(request, { onDone }) {
  const order = { yes: 0, null: 1, no: 2 };
  const people = [...request.answers].sort((a, b) => order[a.answer] - order[b.answer]);
  const mark = (item) => (item.answer === "yes" ? status("good", t("Puede"), "check") : item.answer === "no" ? status("plain", t("No puede"), "close") : item.was_told ? status("info", t("Sin responder"), "clock") : status("warn", t("Hay que llamar"), "alert"));
  const yes = said(request, "yes");
  return [
    h("p", null, h("strong", null, shiftText(request)), request.role_name && request.role_name !== request.area_name && `, ${request.role_name}`),
    h("p", { class: "muted", role: "status" }, yes.length === 0 ? t("Todavía nadie dijo que puede. Las respuestas aparecen acá solas, y te avisamos.") : tn(yes.length, "1 persona puede. Confirmala y el turno pasa a ser suyo.", "{n} personas pueden. Elegí a una: a las demás les avisamos que ya está cubierto.")),
    h("ul", { class: "plain-list" }, people.map((item) => h("li", { class: "line" }, h("span", { class: "grow" }, h("strong", null, item.name)), mark(item),
      item.answer !== "no" && button(t("Confirmar"), { kind: item.answer === "yes" ? "primary" : "plain", "data-focus-key": `confirm-${item.employee_id}`, "aria-label": t("Confirmar a {name}", { name: item.name }), onClick: () => confirm(request, item, onDone) })))),
    h("div", { class: "dialog-foot is-spread" },
      button(t("Al final viene"), { kind: "quiet", onClick: () => cancel(request, true, onDone) }), button(t("Dejar de buscar"), { kind: "quiet", onClick: () => cancel(request, false, onDone) })),
  ];
}

async function confirm(request, person, onDone) {
  const done = await confirmDialog({
    title: t("¿Confirmar a {name}?", { name: person.name }), message: t("{shift}. El turno pasa a ser suyo y lo ve en el momento.", { shift: shiftText(request) }),
    points: [person.answer !== "yes" && t("Todavía no contestó en la app: confirmá solo si ya lo hablaron."), t("Las horas que iba a trabajar {name} quedan anotadas aparte.", { name: request.absent_name ?? t("quien falta") }), t("Al resto le avisamos que ya está cubierto.")].filter(Boolean),
    confirmLabel: t("Confirmar"), busyLabel: t("Confirmando…"), action: () => post(`/cover/${request.id}/confirm`, { employee_id: person.employee_id }), onStale: onDone,
  });
  if (!done) return;
  toast(t("Listo: {name} cubre el turno.", { name: person.name }));
  onDone();
}

async function cancel(request, comes, onDone) {
  const name = request.absent_name ?? t("quien falta");
  const done = await confirmDialog({
    title: comes ? t("¿{name} viene igual?", { name }) : t("¿Dejar de buscar?"),
    message: comes ? t("El turno sigue siendo suyo y ese día deja de estar bloqueado. A las demás personas les avisamos que ya no hace falta.") : t("El turno queda sin cubrir y {name} sigue como ausente. A las demás personas les avisamos que ya no hace falta.", { name }),
    confirmLabel: comes ? t("Sí, viene") : t("Dejar de buscar"), cancelLabel: t("Volver"), action: () => post(`/cover/${request.id}/cancel`, { comes_after_all: comes }), onStale: onDone,
  });
  if (!done) return;
  toast(t("Listo, ya no buscamos a nadie."));
  onDone();
}

/** The ones that are open, over the week and the panel: {el, show(covers)}. */
export function coverBoard({ reload }) {
  const el = h("div", { class: "cover-board" });
  const show = (covers) => {
    const open = covers.filter((request) => request.status === "open");
    const key = el.contains(document.activeElement) ? document.activeElement.dataset.focusKey : null;
    replace(el, open.map((request) => {
      const [yes, no] = [said(request, "yes").length, said(request, "no").length];
      return h("section", { class: ["cover-strip", yes > 0 && "has-yes"] }, icon("team", 20),
        h("div", { class: "grow" }, h("strong", null, t("Falta cubrir {shift}", { shift: shiftText(request) })),
          h("span", { class: "cell-sub" }, list([yes > 0 && tn(yes, "1 persona puede", "{n} personas pueden"), no > 0 && tn(no, "1 no puede", "{n} no pueden"), request.answers.length - yes - no > 0 && t("{n} sin responder", { n: request.answers.length - yes - no })].filter(Boolean)))),
        button(yes > 0 ? t("Elegir quién cubre") : t("Ver respuestas"), { kind: yes > 0 ? "primary" : "plain", "data-focus-key": `cover-${request.id}`, onClick: () => openCoverDialog({ shiftId: request.shift_id, name: request.absent_name ?? t("Alguien"), reload }) }));
    }));
    if (key) (el.querySelector(`[data-focus-key="${CSS.escape(key)}"]`) ?? document.querySelector("main h1"))?.focus({ preventScroll: true });
  };
  return { el, show };
}

