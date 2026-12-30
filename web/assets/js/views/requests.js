// Disponibilidad, pedidos: what the team asks for. Approving blocks the days; it never moves a shift by itself.
import { listAll, post } from "../api.js";
import { momentText, mondayOf, numericDate, shortDate, today } from "../dates.js";
import { openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { areaField, createForm } from "../forms.js";
import { list, plural } from "../format.js";
import { icon } from "../icons.js";
import { link } from "../router.js";
import { avatar, button, emptyState, notice, status, toast } from "../ui.js";

const KINDS = { vacation: "Vacaciones", unavailable: "No puede trabajar" };
const STATES = { pending: ["warn", "Sin responder"], approved: ["good", "Aprobado"], rejected: ["bad", "No aprobado"], cancelled: ["plain", "Cancelado"] };
export const requestDays = (request) => (request.first_date === request.last_date ? numericDate(request.first_date) : `${numericDate(request.first_date)} al ${numericDate(request.last_date)}`);

/** `toneOf(id)` gives the colour of a person; `reload()` reads the branch and the requests again. */
export function requestsView({ requests, toneOf, shiftsOn, reload }) {
  const pending = requests.filter((item) => item.status === "pending").sort((a, b) => a.first_date.localeCompare(b.first_date));
  const answered = requests.filter((item) => item.status !== "pending").sort((a, b) => b.id - a.id);
  if (requests.length === 0) return emptyState({ title: "Todavía no hay pedidos", text: "Cuando alguien con acceso a la app pida vacaciones o un día libre, lo respondés acá." });

  const row = (request) => {
    const open = request.status === "pending";
    const working = open ? shiftsOn(request) : [];
    const reopen = request.status === "approved" && request.last_date >= today();
    return h("li", { class: "request-row" }, avatar(request.employee.name, toneOf(request.employee.id), "s"),
      h("div", { class: "grow" }, h("a", { class: "row-link", href: link("/equipo/persona", { id: request.employee.id, ver: "ausencias" }) }, h("strong", null, request.employee.name)), h("p", null, `${KINDS[request.kind] ?? request.kind}, ${requestDays(request)}`),
        request.note && h("p", { class: "request-note" }, request.note), h("span", { class: "cell-sub" }, `Lo pidió el ${momentText(request.created_at)}`),
        request.answer && h("span", { class: "cell-sub" }, `Respuesta: ${request.answer}`),
        working.length > 0 && h("p", { class: "text-warn" }, `Tiene turno el ${list(working.map((shift) => shortDate(shift.date)))}.`)),
      open ? h("div", { class: "actions" }, button("No aprobar", { "aria-label": `No aprobar el pedido de ${request.employee.name}`, "data-focus-key": `no-${request.id}`, onClick: () => answer(request, false, reload) }), button("Aprobar", { kind: "primary", "aria-label": `Aprobar el pedido de ${request.employee.name}`, "data-focus-key": `ok-${request.id}`, onClick: () => answer(request, true, reload) }))
        : h("div", { class: "actions" }, status(...STATES[request.status]), reopen && button("Retirar", { kind: "quiet", "aria-label": `Retirar la aprobación a ${request.employee.name}`, onClick: () => answer(request, false, reload, true) })));
  };
  return h("div", { class: "stack-l" },
    pending.length === 0 ? notice("good", "No queda ningún pedido sin responder.") : h("ul", { class: "panel request-list" }, pending.map(row)),
    answered.length > 0 && h("details", { class: "fold" }, h("summary", null, `Respondidos (${answered.length})`), h("ul", { class: "panel request-list" }, answered.map(row))));
}

function answer(request, approve, reload, withdraw = false) {
  const text = areaField({ name: "answer", label: "Respuesta", optional: true, maxlength: 500, hint: `${request.employee.name} la va a leer junto con el resultado.` });
  const form = createForm({
    fields: [text], foot: "dialog-foot", kind: approve ? "primary" : "danger", submitLabel: approve ? "Aprobar" : withdraw ? "Retirar la aprobación" : "No aprobar", busyLabel: "Enviando…", onStale: reload,
    async onSubmit(values) {
      const { shifts } = await post(`/request/${request.id}/${approve ? "approve" : "reject"}`, { answer: values.answer.trim() || null, seen: request.status });
      reload();
      if (!approve || shifts.length === 0) { dialog.close({ force: true }); return toast(approve ? "Pedido aprobado. Los días quedaron bloqueados." : withdraw ? "Aprobación retirada. Los días vuelven a estar disponibles." : "Pedido respondido."); }
      setTimeout(() => {
        const days = shifts.map((shift) => shift.date).sort();
        replace(body, notice("warn", `Los días quedaron bloqueados, pero ${request.employee.name} todavía tiene ${plural(shifts.length, "turno", "turnos")}: ${list(days.map(shortDate))}. Pasáselos a otra persona y publicá el cambio.`, { title: "Pedido aprobado" }),
          h("div", { class: "dialog-foot" }, button("Después", { onClick: () => dialog.close({ force: true }) }), h("a", { class: "btn btn-primary", href: link("/semana", { semana: mondayOf(days[0]) }) }, "Ir a esos turnos")));
      });
    },
  });
  const body = h("div", { class: "stack-l" }, h("p", null, h("strong", null, request.employee.name), `: ${(KINDS[request.kind] ?? "").toLowerCase()}, ${requestDays(request)}.`),
    h("p", { class: "muted" }, approve ? "Esos días quedan bloqueados: no recibe turnos, ni a mano ni al generar." : withdraw ? "Los días que se habían bloqueado por este pedido vuelven a estar disponibles." : "Los días siguen disponibles para asignarle turnos."), form.el);
  const dialog = openDialog({ title: approve ? "Aprobar el pedido" : withdraw ? "Retirar la aprobación" : "No aprobar el pedido", size: "s", body, isDirty: form.isDirty, isBusy: () => form.busy });
}

export const fetchRequests = (branchId, signal) => listAll(`/branch/${branchId}/requests`, { signal });
