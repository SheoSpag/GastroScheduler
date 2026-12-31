// Absences of many days at once: what is already there is said before, one request saves everything or nothing, and
// "Deshacer" puts back exactly what there was.
import { isStale, put } from "../api.js";
import { numericDate, shortDate } from "../dates.js";
import { openDialog } from "../dialogs.js";
import { h } from "../dom.js";
import { choiceField, createForm } from "../forms.js";
import { list, plural } from "../format.js";
import { button, notice, toast } from "../ui.js";
import { undoAction } from "./common.js";
import { LOCK_TEXT, lockText } from "./week-parts.js";

const SHOWN = 6;
const dayCount = (n) => plural(n, "día", "días");
const peopleOf = (picks) => [...new Set(picks.map((pick) => pick.person))];

/** "3 días de Ana" or "12 días, 3 personas" */
export function countText(picks) {
  const people = peopleOf(picks);
  return people.length === 1 ? `${dayCount(picks.length)} de ${people[0].name}` : `${dayCount(picks.length)}, ${people.length} personas`;
}

/** One line for each person, with the days one after another as a period. */
function linesOf(picks, tail = () => "") {
  const people = peopleOf(picks);
  const lines = people.slice(0, SHOWN).map((person) => {
    const own = picks.filter((pick) => pick.person === person).sort((a, b) => a.day.localeCompare(b.day));
    const shown = own.length > 4 ? `${dayCount(own.length)} entre el ${numericDate(own[0].day)} y el ${numericDate(own.at(-1).day)}` : list(own.map((pick) => `${shortDate(pick.day)}${tail(pick)}`));
    return h("li", null, h("strong", null, person.name), `: ${shown}`);
  });
  return h("ul", { class: "points" }, lines, people.length > SHOWN && h("li", null, `y ${plural(people.length - SHOWN, "persona", "personas")} más`));
}

/** `picks`: [{person, day, lock, shifts}], with what is known of each day. `absence`: what they end up with, or null to free them. */
async function send({ branchId, picks, absence, message, reload }) {
  const days = picks.map(({ person, day, lock }) => ({ employee_id: person.id, date: day, seen: lock?.id ?? null, absence }));
  const { undo } = await put(`/branch/${branchId}/absences`, { days, seen_shifts: absence ? picks.flatMap((pick) => (pick.shifts ?? []).map((shift) => shift.id)) : [] });
  toast(message, "good", undoAction({ reload }, () => put(`/branch/${branchId}/absences`, undo)));
  reload();
}

/** What is on screen is old: it is read again, and the days are chosen again. */
const tellFailure = (error, reload) => {
  if (error.name !== "ApiError") throw error;
  toast(isStale(error) ? "Otra persona acaba de cambiar algo en esos días, y no se guardó nada. Ya ves lo último: elegilos de nuevo." : error.message, "bad");
  if (isStale(error)) reload();
};

/** Resolves to true once it is saved. If somebody has a shift or another absence on those days, it asks before. */
export async function blockDays({ branchId, picks, reason, note = null, reload }) {
  const name = LOCK_TEXT[reason];
  const absence = { lock_reason: reason, note };
  const free = picks.filter((pick) => !pick.lock);
  const taken = picks.filter((pick) => pick.lock && (pick.lock.lock_reason !== reason || (note && pick.lock.note !== note)));
  const all = [...free, ...taken];
  const save = (chosen) => send({ branchId, picks: chosen, absence, reload, message: `${name}: ${countText(chosen)}.` });
  if (all.length === 0) { toast(`${picks.length === 1 ? "Ese día ya estaba" : "Esos días ya estaban"} como ${name.toLowerCase()}.`); return true; }

  const busy = all.filter((pick) => pick.shifts?.length > 0);
  if (busy.length === 0 && taken.length === 0) {
    try { await save(all); return true; } catch (error) { tellFailure(error, reload); return false; }
  }
  return new Promise((resolve) => {
    let saved = false;
    const both = free.length > 0 && taken.length > 0;
    const choice = both && choiceField({ name: "existing", legend: "Qué hacemos con esos días", value: "keep", options: [{ value: "keep", label: "Dejar la ausencia que ya tienen" }, { value: "replace", label: `Cambiarla por ${name.toLowerCase()}` }] });
    const form = createForm({
      fields: [choice].filter(Boolean), foot: "dialog-foot", busyLabel: "Guardando…",
      submitLabel: free.length === 0 ? `Cambiar por ${name.toLowerCase()}` : busy.length > 0 ? "Cargar igual" : "Cargar",
      secondary: button("Cancelar", { onClick: () => dialog.tryClose() }),
      layout: [
        busy.length > 0 && notice("warn", [linesOf(busy, (pick) => ` de ${list(pick.shifts.map((shift) => `${shift.start_date_time.slice(11, 16)} a ${shift.end_date_time.slice(11, 16)}`))}`), h("p", null, "Los turnos no se borran. Para cubrirlos, abrí cada uno en Turnos y elegí “No viene”, o pasáselo a otra persona.")], { title: busy.length === 1 ? "Ese día ya tiene turno" : "Ya hay turnos esos días" }),
        taken.length > 0 && notice("warn", [linesOf(taken, (pick) => ` (${lockText(pick.lock.lock_reason).toLowerCase()})`), taken.some((pick) => pick.lock.note) && h("p", null, "Si la cambiás, se pierde la nota que tenía.")], { title: "Ya hay ausencias cargadas" }),
        choice && choice.el,
      ],
      async onSubmit() {
        try { await save(both && choice.value === "keep" ? free : all); } catch (error) {
          if (!isStale(error)) throw error;
          dialog.close({ force: true });
          return tellFailure(error, reload);
        }
        saved = true;
        dialog.close({ force: true });
      },
    });
    const dialog = openDialog({ title: `${name}: ${countText(picks)}`, body: form.el, isBusy: () => form.busy, onClose: () => resolve(saved) });
  });
}

/** It can be undone, so it does not ask. */
export async function freeDays({ branchId, picks, reload }) {
  const own = picks.filter((pick) => pick.lock);
  try { await send({ branchId, picks: own, absence: null, reload, message: `Liberado: ${countText(own)}.` }); return true; } catch (error) { tellFailure(error, reload); return false; }
}
