// Pieces that several screens repeat.
import { h } from "../dom.js";
import { plural } from "../format.js";
import { link } from "../router.js";
import { isOwner } from "../store.js";
import { areaMark, button, emptyState, linkButton, pageHead, toast } from "../ui.js";
import { closestWeek } from "../data.js";
import { weekLabel } from "../dates.js";

/** What a section shows when the company has no branch yet. */
export const withoutBranch = (title) => [pageHead(title), emptyState({
  title: "Primero hace falta una sucursal", text: isOwner() ? "El equipo, las áreas y los turnos son de cada sucursal." : "Pedile al dueño que te asigne una.",
  actions: isOwner() ? [linkButton("Crear sucursal", link("/ajustes", { seccion: "sucursales" }), "primary")] : [],
})];

export const roleTags = (person, roles, styles, fallback) => h("ul", { class: "tags" }, person.role_ids.map((id) => roles.get(id)).filter(Boolean).map((role) => {
  const style = styles.get(role.area_id) ?? fallback;
  return h("li", { class: "tag" }, areaMark(style), h("span", { title: style.area?.name }, role.name), style.area && h("span", { class: "sr-only" }, `, ${style.area.name}`));
}));

/** For an empty period: a button that jumps to the closest week that does have shifts, once it is known. */
export function jumpToShifts({ branchId, monday, signal, onJump }) {
  const slot = h("div");
  closestWeek(branchId, monday, signal).then((found) => {
    if (found && !signal.aborted) slot.append(button(`Ir a la semana del ${weekLabel(found)}`, { onClick: () => onJump(found) }));
  }, (error) => { if (error.name !== "ApiError" && error.name !== "AbortError") throw error; });
  return slot;
}

/** Who is left out of a labour cost and why, or null when nobody is. */
export function costGaps({ unpriced, gone, baseless }) {
  return [
    unpriced > 0 && `Falta cargar cuánto ${unpriced === 1 ? "gana 1 persona" : `ganan ${unpriced} personas`}.`,
    baseless > 0 && `Faltan las horas de contrato de ${plural(baseless, "persona", "personas")} para calcular su bono en porcentaje.`,
    gone > 0 && `No incluye a ${plural(gone, "persona", "personas")} que ya no ${gone === 1 ? "está" : "están"} en la sucursal.`,
  ].filter(Boolean).join(" ") || null;
}

/** The button of a message that puts back what was there. `context.reload()` reads the screen again. */
export const undoAction = (context, call) => ({ label: "Deshacer", run: async () => {
  let failure = null;
  try { await call(); } catch (error) {
    if (error.name !== "ApiError") throw error;
    failure = error;
  }
  await context.reload(); // it says so when it is on screen: whoever goes on at once would be interrupted
  if (failure) toast(`No se pudo deshacer. ${failure.message}`, "bad"); else toast("Listo, quedó como estaba.");
} });

/** The difference between two figures in words. `good`: whether going up is good; without it, no colour. */
export function deltaText(now, before, write, good) {
  const change = now - before;
  if (Math.abs(change) < 0.05) return { text: "Igual" };
  return { text: `${change > 0 ? "+" : "−"}${write(Math.abs(change))}`, good: good === undefined ? undefined : change > 0 === good };
}
