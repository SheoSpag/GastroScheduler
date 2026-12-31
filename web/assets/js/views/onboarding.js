// What is missing before a week can be generated, in the order in which it is needed. The guide asks for most of it;
// this list is for whoever leaves it, and for the manager, who does not have it.
import { get } from "../api.js";
import { h } from "../dom.js";
import { t, tn } from "../i18n.js";
import { icon } from "../icons.js";
import { link } from "../router.js";
import { currentBranch, isOwner, isReadOnly, store } from "../store.js";
import { linkButton } from "../ui.js";

const hasHours = (settings) => settings.some((day) => day.is_closed || day.opening !== day.closing);

export function setupSteps(data) {
  const branch = currentBranch();
  const { areas = [], roles = [], employees = [], settings = [] } = data ?? {};
  const withoutRole = employees.filter((person) => person.role_ids.length === 0).length;
  const areasWithoutRole = areas.filter((area) => !roles.some((role) => role.area_id === area.id));
  return [
    { title: t("Sucursal"), done: Boolean(branch), text: branch ? branch.address : isOwner() ? t("Cargá la dirección del local.") : t("La crea el dueño."), href: branch ? "#/ajustes?seccion=sucursales" : "#/guia", action: t("Empezar") },
    { title: t("Horarios"), done: hasHours(settings), text: hasHours(settings) ? t("Horario semanal cargado.") : t("Decí a qué hora abre y cierra cada día. Sin eso, se planifica como si el local abriera las 24 horas."), href: "#/ajustes?seccion=horarios", action: t("Cargar horarios") },
    { title: t("Áreas y puestos"), done: areas.length > 0 && roles.length > 0 && areasWithoutRole.length === 0, text: areas.length === 0 ? t("Por ejemplo Cocina, con un mínimo de 2 personas y los puestos Cocinero y Ayudante.") : areasWithoutRole.length > 0 ? t("Falta al menos un puesto en {areas_without_role}.", { areas_without_role: areasWithoutRole.map((area) => area.name).join(", ") }) : `${areas.map((area) => area.name).join(", ")}.`, href: "#/areas", action: areas.length ? t("Agregar puestos") : t("Crear áreas") },
    { title: t("Equipo"), done: employees.length > 0 && withoutRole < employees.length, text: employees.length === 0 ? t("Sumá a cada persona con sus puestos y sus horas por mes.") : withoutRole === 0 ? tn(employees.length, "{n} persona con puesto.", "{n} personas con puesto.") : t("Sin puesto asignado: {without_role} de {n}.", { without_role: withoutRole, n: employees.length }), href: "#/equipo", action: t("Sumar personas") },
    { title: t("Generar la semana"), done: false, text: t("Con lo anterior listo, los turnos se generan solos y después los podés ajustar a mano."), href: null },
  ];
}

export const needsSetup = (data) => !currentBranch() || data.areas.length === 0 || data.roles.length === 0 || !data.employees.some((person) => person.role_ids.length > 0);

/** The first time in a branch without areas the guide opens by itself. After that, only when it is asked for. */
export async function openGuideOnce(branchId, signal) {
  if (!isOwner() || isReadOnly()) return;
  try {
    const guide = await get(`/branch/${branchId}/guide`, { signal });
    if (guide.status === "new" && !signal.aborted) location.replace(link("/guia", { sucursal: store.branches.length > 1 ? branchId : null }));
  } catch (error) {
    if (error.name !== "ApiError" && error.name !== "AbortError") throw error; // the list is there anyway
  }
}

export function onboarding(data) {
  const steps = setupSteps(data);
  const guided = isOwner() && currentBranch() && steps.slice(1, 3).some((step) => !step.done);
  const next = steps.findIndex((step) => !step.done);
  return h("section", { class: "setup", "aria-labelledby": "setup-title" },
    h("h2", { id: "setup-title" }, store.branches.length === 0 ? t("Preparemos {name}", { name: store.me.company.name }) : t("Antes de generar la semana")),
    guided && h("div", { class: "setup-guide" }, h("p", null, t("La guía te hace unas preguntas y carga los horarios, las áreas y los puestos por vos.")), linkButton(t("Abrir la guía"), "#/guia", "primary")),
    h("ol", { class: "setup-steps" }, steps.map((step, i) => h("li", { class: ["setup-step", step.done && "is-done", i === next && "is-next"], "aria-current": i === next ? "step" : undefined },
      h("span", { class: "setup-mark", "aria-hidden": "true" }, step.done ? icon("check", 18) : i + 1),
      h("div", null, h("h3", null, step.title, step.done && h("span", { class: "sr-only" }, ` ${t("(listo)")}`)), h("p", null, step.text)),
      step.href && (i === next ? linkButton(step.action, step.href, guided ? "plain" : "primary") : i < next || (currentBranch() && step.title !== "Sucursal") ? linkButton(step.done ? t("Revisar") : step.action, step.href, "quiet") : null)))));
}
