// From the working copy to what the team sees: the bar over the week, the review before publishing, the previous
// versions and the message for whoever does not use the app.
import { get, post } from "../api.js";
import { addDays, fullDate, momentText, shortDate, weekLabel, weekLabelLong } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { translateMessage } from "../errors.js";
import { checkField, createForm } from "../forms.js";
import { compareText, hours, sentence } from "../format.js";
import { number, t, tn } from "../i18n.js";
import { icon } from "../icons.js";
import { openMenu } from "../menu.js";
import { button, iconButton, notice, skeleton, toast } from "../ui.js";
import { forgetGeneration } from "./week-generate.js";

const time = (iso) => iso.slice(11, 16);
const rangeOf = (part) => `${time(part.start_date_time)}–${time(part.end_date_time)}`;
const people = (n) => tn(n, "{n} persona", "{n} personas");
const changesText = ({ added = 0, changed = 0, removed = 0 }) => [added > 0 && tn(added, "{n} turno agregado", "{n} turnos agregados"), changed > 0 && tn(changed, "{n} cambiado", "{n} cambiados"), removed > 0 && tn(removed, "{n} quitado", "{n} quitados")].filter(Boolean).join(", ") || t("Sin cambios");

/** One line for each thing to look at, with who and when. */
function issueLine(issue) {
  const what = translateMessage(issue.detail) ?? issue.detail;
  const text = what.replace(/\.$/, "");
  const when = issue.start && t("{short_date}, {time} a {time2}", { short_date: sentence(shortDate(issue.start.slice(0, 10))), time: time(issue.start), time2: time(issue.end) });
  const detail = {
    "There is less staff than the minimum": () => `${issue.area}: ${issue.count === 1 ? t("falta 1 persona") : t("faltan {count} personas", { count: issue.count })}`,
    "There is less management than you asked for": () => `${issue.area}: ${issue.count === 1 ? t("falta 1 persona") : t("faltan {count} personas", { count: issue.count })}`,
    "Somebody of management covers another role": () => t("Es de management y cubre {area}", { area: issue.area }),
    "The employee works more than their contract": () => t("{text}, por {hours}", { text, hours: hours(issue.count) }),
    "The employee exceeds the weekly limit of hours": () => t("{text}: tiene {hours}", { text, hours: hours(issue.count) }),
    "The employee works too many days in the week": () => `${text}: ${tn(issue.count, "{n} día", "{n} días")}`,
    "Some shifts change with less notice than you set": () => `${text}: ${tn(issue.count, "{n} día", "{n} días")}`,
  }[issue.detail]?.() ?? text;
  return h("li", null, h("strong", null, issue.name ?? when ?? detail), issue.name && when && h("span", { class: "muted" }, ` ${when}`), (issue.name || when) && h("span", { class: "cell-sub" }, detail));
}

/** How many shifts have an error: one can have several. */
const wrongShifts = (issues) => new Set(issues.filter((issue) => issue.level === "error").map((issue) => issue.shift_id)).size;

function changeLine(change) {
  const { before, after } = change;
  const place = (part) => [part.role, part.area].filter(Boolean).join(", ");
  const samePlace = before && after && place(before) === place(after);
  const onlyBreak = samePlace && rangeOf(before) === rangeOf(after);
  return h("li", { class: "line change-line" }, h("div", { class: "grow" }, h("strong", null, change.name), h("span", { class: "muted" }, ` ${shortDate(change.date)}`),
    h("span", { class: "cell-sub" }, before && !onlyBreak && h("del", null, rangeOf(before), !samePlace && ` ${place(before)}`), before && after && !onlyBreak && ` ${t("ahora")} `, after && h("ins", null, `${rangeOf(after)} ${place(after)}`),
      before && after && before.break_minutes !== after.break_minutes && t(", con {break_minutes} minutos de pausa en vez de {break_minutes2}", { break_minutes: after.break_minutes, break_minutes2: before.break_minutes }))),
  h("span", { class: `status status-${{ added: "good", changed: "warn", removed: "bad" }[change.kind]}` }, { added: t("Nuevo"), changed: t("Cambia"), removed: t("Se quita") }[change.kind]));
}

const changeList = (changes, open) => h("details", { class: "fold", open }, h("summary", null, t("Ver los cambios ({n})", { n: changes.length })), h("ul", { class: "plain-list change-list" }, changes.map(changeLine)));

/** The planner does not add shifts to reach a contract, so it is said here. It does not have to be accepted. */
const belowContract = (people) => people.length > 0 && h("details", { class: "fold" }, h("summary", null, t("Por debajo de su contrato ({n})", { n: people.length })), h("p", { class: "muted" }, t("Según el contrato, estas horas pueden tener que pagarse igual.")),
  h("ul", { class: "plain-list" }, people.map((person) => h("li", { class: "line" }, h("span", { class: "grow" }, h("strong", null, person.name), h("span", { class: "cell-sub" }, (person.days_off > 0 ? tn(person.days_off, "{hours} de {hours2}, con {n} día de ausencia", "{hours} de {hours2}, con {n} días de ausencia", { hours: hours(person.hours), hours2: hours(person.contracted_hours) }) : t("{hours} de {hours2}", { hours: hours(person.hours), hours2: hours(person.contracted_hours) })))), h("span", { class: "nowrap" }, t("{hours} menos", { hours: hours(person.contracted_hours - person.hours) }))))));

/** `namesOf()`: id -> person, for the versions, which keep only the id. */
export function createPublisher({ branchId, reload, namesOf, onState = () => {}, onPublished = () => {} }) {
  const el = h("section", { class: "publish-bar", "aria-label": t("Publicación"), hidden: true });
  let monday = null;
  let week = null;
  const path = () => `/branch/${branchId}/schedule/${monday}`;

  /** The bar is a complement: if it fails, the week can still be used and the bar says so. */
  async function refresh(next, signal) {
    if (next !== monday) { monday = next; week = null; el.hidden = true; onState(null); }
    const asked = monday;
    try {
      const answer = await get(path(), { signal });
      if (asked !== monday) return;
      week = answer;
      draw();
    } catch (error) {
      if (error.name === "AbortError" || error.status === 401) return;
      if (error.name !== "ApiError") throw error;
      if (asked !== monday) return;
      el.hidden = false;
      el.className = "publish-bar is-warn";
      replace(el, icon("alert"), h("p", { class: "grow" }, t("No pudimos ver si la semana está publicada. {message}", { message: error.message })), button(t("Reintentar"), { onClick: () => refresh(monday) }));
    }
    onState(week);
  }
  /** Another filter of the same week needs no new request. */
  const show = (next, signal) => { if (next !== monday || !week) refresh(next, signal); };
  function hide() { monday = week = null; el.hidden = true; onState(null); }

  function draw() {
    const { published, shifts, changes, issues } = week;
    el.hidden = !published && shifts === 0;
    if (el.hidden) return;
    const errors = wrongShifts(issues);
    const more = published && iconButton(t("Más sobre la publicación"), "more", () => openMenu(more, [
      { label: t("Versiones publicadas"), hint: t("Quién publicó y qué cambió"), icon: "history", run: openHistory },
      changes.length > 0 && { label: t("Volver a lo publicado"), hint: t("Descarta los cambios sin publicar"), icon: "left", danger: true, run: restore },
    ], { label: t("Publicación") }), { "aria-haspopup": "menu", "aria-expanded": "false" });
    const pending = changes.length > 0;
    el.className = `publish-bar is-${!pending ? "good" : "warn"}`;
    replace(el, icon(!pending ? "check" : "publish"),
      h("div", { class: "grow" },
        h("strong", null, !published ? t("Borrador: el equipo todavía no ve esta semana") : pending ? tn(changes.length, "{n} cambio sin publicar", "{n} cambios sin publicar") : t("Semana publicada")),
        h("span", { class: "cell-sub" }, !published ? t("Cuando esté lista, publicala.") : pending ? t("El equipo sigue viendo lo del {moment}.", { moment: momentText(published.published_at) }) : t("El equipo ve lo del {moment}.", { moment: momentText(published.published_at) }),
          errors > 0 && h("span", { class: "text-bad" }, ` ${errors === 1 ? t("Un turno no cumple una regla.") : t("{errors} turnos no cumplen alguna regla.", { errors })}`))),
      pending && button(published ? t("Revisar y publicar") : t("Publicar semana"), { kind: "primary", iconName: "publish", "data-focus-key": "publish", onClick: openReview }), more);
  }

  function openReview() {
    const body = h("div", { class: "stack-l" });
    let form = null;
    const dialog = openDialog({ title: t("Publicar la semana del {week_label_long}", { week_label_long: weekLabelLong(monday) }), body, isBusy: () => Boolean(form?.busy) });

    async function review(message) {
      form = null;
      replace(body, skeleton(4, t("Revisando la semana…")));
      try { week = await get(path()); } catch (error) {
        if (error.name !== "ApiError") throw error;
        return replace(body, notice("bad", h("div", { class: "stack" }, h("p", null, error.message), h("div", null, button(t("Reintentar"), { onClick: () => review() })))));
      }
      draw();
      onState(week);
      if (week.changes.length === 0) {
        replace(body, notice("good", week.published ? t("El equipo ya ve la semana como está ahora.") : t("La semana no tiene turnos."), { title: t("No hay nada nuevo para publicar"), role: "status" }), h("div", { class: "dialog-foot" }, button(t("Listo"), { kind: "primary", onClick: () => dialog.close() })));
        return void dialog.el.querySelector(".dialog-foot .btn").focus();
      }
      const errors = week.issues.filter((issue) => issue.level === "error");
      const wrong = wrongShifts(week.issues);
      const warnings = week.issues.filter((issue) => issue.level === "warning");
      const accept = checkField({ name: "accept_issues", label: wrong === 1 ? t("Publicar igual, con ese turno así") : t("Publicar igual, con esos turnos así") });
      const affected = new Set(week.changes.map((change) => change.employee_id)).size;
      const first = !week.published;
      form = createForm({
        fields: [accept], submitLabel: t("Publicar"), busyLabel: t("Publicando…"), foot: "dialog-foot",
        layout: errors.length > 0 ? accept.el : [],
        validate: (values) => (errors.length > 0 && !values.accept_issues ? { accept: t("Corregí esos turnos, o marcá la casilla para publicarlos así.") } : {}),
        async onSubmit(values) {
          let result;
          try { result = await post(`${path()}/publish`, { revision: week.revision, accept_issues: values.accept_issues }); } catch (error) {
            if (!error.code?.startsWith("The week changed after")) throw error;
            setTimeout(() => review(t("La semana cambió mientras la mirabas. Esta es la revisión nueva.")));
            throw error;
          }
          setTimeout(() => done(result));
        },
      });
      replace(body, message && notice("warn", message, { role: "status" }),
        h("p", null, first ? tn(week.changes.length, "{n} turno para {people}. Quien tenga acceso recibe un aviso y ve sus turnos en el teléfono.", "{n} turnos para {people}. Quien tenga acceso recibe un aviso y ve sus turnos en el teléfono.", { people: people(affected) }) : t("Cambian los turnos de {people}. Reciben un aviso con los días que cambian.", { people: people(affected) })),
        errors.length > 0 && notice("bad", h("ul", { class: "plain-list issue-list" }, errors.map(issueLine)), { title: wrong === 1 ? (errors.length === 1 ? t("Un turno no cumple una regla") : t("Un turno no cumple varias reglas")) : t("{wrong} turnos no cumplen alguna regla", { wrong }) }),
        warnings.length > 0 && notice("warn", h("ul", { class: "plain-list issue-list" }, warnings.map(issueLine)), { title: t("Para que lo tengas en cuenta") }),
        errors.length + warnings.length === 0 && notice("good", t("No encontramos problemas: respeta las reglas que revisa GastroScheduler y cubre los mínimos.")),
        belowContract(week.below_contract), changeList(week.changes, !first), form.el);
      // Moved here by the skeleton: the keyboard goes on from the title.
      if (!body.contains(document.activeElement)) dialog.el.querySelector("h2").focus();
    }

    function done({ version, affected, notified }) {
      const without = affected - notified;
      replace(body, h("div", { role: "status" }, notice("good", h("div", { class: "stack" },
        h("p", null, affected === 0 ? t("No cambió ningún turno de hoy en adelante, así que no avisamos a nadie.") : notified > 0 ? t("Avisamos a {people}.", { people: people(notified) }) : t("Todavía nadie de los que cambian tiene acceso a la app.")),
        without > 0 && notified > 0 && h("p", null, (without === 1 ? t("Una persona no tiene acceso: avisales por otro lado.") : t("{without} personas no tienen acceso: avisales por otro lado.", { without })))), { title: t("Versión {number} publicada", { number: version.number }) })),
      without > 0 && h("p", { class: "muted" }, t("Podés copiar la semana como mensaje para el grupo, o darles acceso desde Equipo.")),
      h("div", { class: "dialog-foot" }, button(t("Copiar mensaje para el grupo"), { iconName: "copy", onClick: () => { dialog.close(); openMessage(version); } }), button(t("Listo"), { kind: "primary", onClick: () => dialog.close() })));
      dialog.el.querySelector(".dialog-foot .btn-primary")?.focus();
      forgetGeneration(branchId, monday);
      onPublished();
      refresh(monday);
    }
    review();
  }

  async function restore() {
    const { published, changes } = week;
    let left = 0;
    const done = await confirmDialog({
      title: t("¿Volver a lo publicado?"), message: t("La semana queda como la publicaste el {moment}.", { moment: momentText(published.published_at) }),
      points: [tn(changes.length, "Se pierden {n} cambio sin publicar.", "Se pierden {n} cambios sin publicar."), t("El equipo no nota nada: ya estaba viendo esa versión.")], confirmLabel: t("Volver a lo publicado"), busyLabel: t("Volviendo…"), danger: true,
      action: async () => { left = (await post(`${path()}/restore`)).left_out; },
    });
    if (!done) return;
    toast(left > 0 ? (left === 1 ? t("Listo, menos 1 turno que ya no es posible: la persona cambió de puesto, de sucursal o ya no está activa.") : t("Listo, menos {n} turnos que ya no son posibles: la persona cambió de puesto, de sucursal o ya no está activa.", { n: number(left) })) : t("La semana volvió a lo publicado."), left > 0 ? "bad" : "good");
    reload();
  }

  const nameOf = (id) => namesOf().get(id)?.name ?? t("Alguien que ya no está");

  /** The shifts of a version by day: [{date, shifts}] */
  function byDay(shifts) {
    const days = new Map();
    for (const shift of [...shifts].sort((a, b) => a.start_date_time.localeCompare(b.start_date_time) || compareText(nameOf(a.employee_id), nameOf(b.employee_id)))) days.set(shift.date, [...(days.get(shift.date) ?? []), shift]);
    return [...days].map(([date, own]) => ({ date, shifts: own }));
  }

  function openHistory() {
    const body = h("div", { class: "stack-l" }, skeleton(3));
    openDialog({ title: t("Versiones de la semana del {week}", { week: weekLabel(monday) }), body });
    get(`${path()}/versions`).then((versions) => replace(body, h("p", { class: "muted" }, t("Cada vez que publicás se guarda una copia que nadie puede cambiar.")), versions.map((version) => {
      const content = h("div", { class: "stack" });
      return h("details", { class: "fold", on: { toggle: (event) => { if (event.target.open && content.childElementCount === 0) showVersion(version, content); } } },
        h("summary", null, (version.is_current ? t("Versión {number}, la que ve el equipo", { number: version.number }) : t("Versión {number}", { number: version.number })), h("span", { class: "cell-sub" }, `${momentText(version.published_at)}, ${version.published_by?.email ?? t("una cuenta que ya no existe")}. ${changesText(version.changes)}`)), content);
    })), (error) => { if (error.name !== "ApiError") throw error; replace(body, notice("bad", error.message)); });
  }

  async function showVersion(version, content) {
    replace(content, skeleton(3));
    try {
      const { shifts, changes } = await get(`/version/${version.id}`);
      replace(content, version.number > 1 && changes.length > 0 && changeList(changes, false),
        shifts.length === 0 ? h("p", { class: "muted" }, t("Se publicó sin turnos.")) : byDay(shifts).map((day) => h("div", null, h("h3", null, sentence(fullDate(day.date))), h("ul", { class: "plain-list" }, day.shifts.map((shift) => h("li", { class: "line" }, h("span", { class: "grow" }, nameOf(shift.employee_id), h("span", { class: "cell-sub" }, [shift.role_name, shift.area_name].filter(Boolean).join(", "))), h("span", { class: "nowrap" }, rangeOf(shift))))))));
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      replace(content, notice("bad", error.message));
    }
  }

  /** What the team sees, as text for a chat. Only what was published: never the draft. */
  async function openMessage(version = week?.published) {
    const body = h("div", { class: "stack-l" }, skeleton(4));
    openDialog({ title: t("Mensaje para el grupo"), body });
    try {
      const { shifts } = await get(`/version/${version.id}`);
      const text = [t("*Turnos del {week}*", { week: weekLabel(version.week_start) }), ...Array.from({ length: 7 }, (_, i) => addDays(version.week_start, i)).flatMap((date) => {
        const own = byDay(shifts).find((day) => day.date === date)?.shifts;
        return own ? ["", `*${sentence(shortDate(date))}*`, ...own.map((shift) => `${rangeOf(shift)} ${nameOf(shift.employee_id)} (${shift.area_name})`)] : [];
      })].join("\n");
      const area = h("textarea", { readOnly: true, rows: 14, "aria-label": t("Mensaje") });
      area.value = text;
      const state = h("p", { class: "muted", role: "status" });
      const copy = button(t("Copiar"), { kind: "primary", iconName: "copy", onClick: async () => {
        // Without https the browser has no clipboard for pages, but it still copies a selection.
        try { await navigator.clipboard.writeText(text); state.textContent = t("Copiado. Pegalo en el grupo."); } catch {
          area.focus();
          area.select();
          state.textContent = document.execCommand("copy") ? t("Copiado. Pegalo en el grupo.") : t("El navegador no dejó copiarlo. Quedó seleccionado: copialo con el teclado.");
        }
      } });
      replace(body, h("p", { class: "muted" }, t("Es lo que publicaste el {moment}.", { moment: momentText(version.published_at) })), area, h("div", { class: "dialog-foot" }, state, copy));
      copy.focus();
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      replace(body, notice("bad", error.message));
    }
  }

  return { el, refresh, show, hide, openMessage: () => openMessage(), get published() { return week?.published ?? null; } };
}
