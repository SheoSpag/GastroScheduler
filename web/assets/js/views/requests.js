// Disponibilidad, pedidos: what the team asks for. Approving blocks the days; it never moves a shift by itself.
import { listAll, post } from "../api.js";
import { momentText, mondayOf, numericDate, shortDate, today } from "../dates.js";
import { openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { areaField, createForm } from "../forms.js";
import { list } from "../format.js";
import { inside, t, tn } from "../i18n.js";
import { link } from "../router.js";
import { avatar, button, emptyState, notice, status, toast } from "../ui.js";

const KINDS = { vacation: t("Vacaciones"), unavailable: t("No puede trabajar") };
const STATES = { pending: ["warn", t("Sin responder")], approved: ["good", t("Aprobado")], rejected: ["bad", t("No aprobado")], cancelled: ["plain", t("Cancelado")] };
export const requestDays = (request) => (request.first_date === request.last_date ? numericDate(request.first_date) : t("{numeric_date} al {numeric_date2}", { numeric_date: numericDate(request.first_date), numeric_date2: numericDate(request.last_date) }));

/** `toneOf(id)` gives the colour of a person; `reload()` reads the branch and the requests again. */
export function requestsView({ requests, toneOf, shiftsOn, reload }) {
  const pending = requests.filter((item) => item.status === "pending").sort((a, b) => a.first_date.localeCompare(b.first_date));
  const answered = requests.filter((item) => item.status !== "pending").sort((a, b) => b.id - a.id);
  if (requests.length === 0) return emptyState({ title: t("Todavía no hay pedidos"), text: t("Cuando alguien con acceso a la app pida vacaciones o un día libre, lo respondés acá.") });

  const row = (request) => {
    const open = request.status === "pending";
    const working = open ? shiftsOn(request) : [];
    const reopen = request.status === "approved" && request.last_date >= today();
    return h("li", { class: "request-row" }, avatar(request.employee.name, toneOf(request.employee.id), "s"),
      h("div", { class: "grow" }, h("a", { class: "row-link", href: link("/equipo/persona", { id: request.employee.id, ver: "ausencias" }) }, h("strong", null, request.employee.name)), h("p", null, `${KINDS[request.kind] ?? request.kind}, ${requestDays(request)}`),
        request.note && h("p", { class: "request-note" }, request.note), h("span", { class: "cell-sub" }, t("Lo pidió el {moment}", { moment: momentText(request.created_at) })),
        request.answer && h("span", { class: "cell-sub" }, t("Respuesta: {answer}", { answer: request.answer })),
        working.length > 0 && h("p", { class: "text-warn" }, t("Tiene turno el {working}.", { working: list(working.map((shift) => shortDate(shift.date))) }))),
      open ? h("div", { class: "actions" }, button(t("No aprobar"), { "aria-label": t("No aprobar el pedido de {name}", { name: request.employee.name }), "data-focus-key": `no-${request.id}`, onClick: () => answer(request, false, reload) }), button(t("Aprobar"), { kind: "primary", "aria-label": t("Aprobar el pedido de {name}", { name: request.employee.name }), "data-focus-key": `ok-${request.id}`, onClick: () => answer(request, true, reload) }))
        : h("div", { class: "actions" }, status(...STATES[request.status]), reopen && button(t("Retirar"), { kind: "quiet", "aria-label": t("Retirar la aprobación a {name}", { name: request.employee.name }), onClick: () => answer(request, false, reload, true) })));
  };
  return h("div", { class: "stack-l" },
    pending.length === 0 ? notice("good", t("No queda ningún pedido sin responder.")) : h("ul", { class: "panel request-list" }, pending.map(row)),
    answered.length > 0 && h("details", { class: "fold" }, h("summary", null, t("Respondidos ({n})", { n: answered.length })), h("ul", { class: "panel request-list" }, answered.map(row))));
}

function answer(request, approve, reload, withdraw = false) {
  const text = areaField({ name: "answer", label: t("Respuesta"), optional: true, maxlength: 500, hint: t("{name} la va a leer junto con el resultado.", { name: request.employee.name }) });
  const form = createForm({
    fields: [text], foot: "dialog-foot", kind: approve ? "primary" : "danger", submitLabel: approve ? t("Aprobar") : withdraw ? t("Retirar la aprobación") : t("No aprobar"), busyLabel: t("Enviando…"), onStale: reload,
    async onSubmit(values) {
      const { shifts } = await post(`/request/${request.id}/${approve ? "approve" : "reject"}`, { answer: values.answer.trim() || null, seen: request.status });
      reload();
      if (!approve || shifts.length === 0) { dialog.close({ force: true }); return toast(approve ? t("Pedido aprobado. Los días quedaron bloqueados.") : withdraw ? t("Aprobación retirada. Los días vuelven a estar disponibles.") : t("Pedido respondido.")); }
      setTimeout(() => {
        const days = shifts.map((shift) => shift.date).sort();
        replace(body, notice("warn", tn(shifts.length, "Los días quedaron bloqueados, pero {name} todavía tiene {n} turno: {days}. Pasáselos a otra persona y publicá el cambio.", "Los días quedaron bloqueados, pero {name} todavía tiene {n} turnos: {days}. Pasáselos a otra persona y publicá el cambio.", { name: request.employee.name, days: list(days.map(shortDate)) }), { title: t("Pedido aprobado") }),
          h("div", { class: "dialog-foot" }, button(t("Después"), { onClick: () => dialog.close({ force: true }) }), h("a", { class: "btn btn-primary", href: link("/semana", { semana: mondayOf(days[0]) }) }, t("Ir a esos turnos"))));
      });
    },
  });
  const body = h("div", { class: "stack-l" }, h("p", null, h("strong", null, request.employee.name), `: ${inside(KINDS[request.kind] ?? "")}, ${requestDays(request)}.`),
    h("p", { class: "muted" }, approve ? t("Esos días quedan bloqueados: no recibe turnos, ni a mano ni al generar.") : withdraw ? t("Los días que se habían bloqueado por este pedido vuelven a estar disponibles.") : t("Los días siguen disponibles para asignarle turnos.")), form.el);
  const dialog = openDialog({ title: approve ? t("Aprobar el pedido") : withdraw ? t("Retirar la aprobación") : t("No aprobar el pedido"), size: "s", body, isDirty: form.isDirty, isBusy: () => form.busy });
}

export const fetchRequests = (branchId, signal) => listAll(`/branch/${branchId}/requests`, { signal });
