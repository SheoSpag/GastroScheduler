// First run: what is missing before a week can be generated, in the order in which it is needed.
import { h } from "../dom.js";
import { icon } from "../icons.js";
import { currentBranch, isOwner, store } from "../store.js";
import { linkButton } from "../ui.js";

const hasHours = (settings) => settings.some((day) => day.is_closed || day.opening !== day.closing);

export function setupSteps(data) {
  const branch = currentBranch();
  const { areas = [], roles = [], employees = [], settings = [] } = data ?? {};
  const withoutRole = employees.filter((person) => person.role_ids.length === 0).length;
  const areasWithoutRole = areas.filter((area) => !roles.some((role) => role.area_id === area.id));
  return [
    { title: "Sucursal", done: Boolean(branch), text: branch ? branch.address : isOwner() ? "Cargá la dirección del local." : "La crea el dueño.", href: "#/ajustes?seccion=sucursales", action: "Crear sucursal" },
    { title: "Horarios", done: hasHours(settings), text: hasHours(settings) ? "Horario semanal cargado." : "Decí a qué hora abre y cierra cada día. Sin eso, se planifica como si el local abriera las 24 horas.", href: "#/ajustes?seccion=horarios", action: "Cargar horarios" },
    { title: "Áreas y puestos", done: areas.length > 0 && roles.length > 0 && areasWithoutRole.length === 0, text: areas.length === 0 ? "Por ejemplo Cocina, con un mínimo de 2 personas y los puestos Cocinero y Ayudante." : areasWithoutRole.length > 0 ? `Falta al menos un puesto en ${areasWithoutRole.map((area) => area.name).join(", ")}.` : `${areas.map((area) => area.name).join(", ")}.`, href: "#/areas", action: areas.length ? "Agregar puestos" : "Crear áreas" },
    { title: "Equipo", done: employees.length > 0 && withoutRole < employees.length, text: employees.length === 0 ? "Sumá a cada persona con sus puestos y sus horas por mes." : withoutRole === 0 ? `${employees.length} personas con puesto.` : `Sin puesto asignado: ${withoutRole} de ${employees.length}.`, href: "#/equipo", action: "Sumar personas" },
    { title: "Generar la semana", done: false, text: "Con lo anterior listo, los turnos se generan solos y después los podés ajustar a mano.", href: null },
  ];
}

export const needsSetup = (data) => !currentBranch() || data.areas.length === 0 || data.roles.length === 0 || !data.employees.some((person) => person.role_ids.length > 0);

export function onboarding(data) {
  const steps = setupSteps(data);
  const next = steps.findIndex((step) => !step.done);
  return h("section", { class: "setup", "aria-labelledby": "setup-title" },
    h("h2", { id: "setup-title" }, store.branches.length === 0 ? `Preparemos ${store.me.company.name}` : "Antes de generar la semana"),
    h("ol", { class: "setup-steps" }, steps.map((step, i) => h("li", { class: ["setup-step", step.done && "is-done", i === next && "is-next"], "aria-current": i === next ? "step" : undefined },
      h("span", { class: "setup-mark", "aria-hidden": "true" }, step.done ? icon("check", 18) : i + 1),
      h("div", null, h("h3", null, step.title, step.done && h("span", { class: "sr-only" }, " (listo)")), h("p", null, step.text)),
      step.href && (i === next ? linkButton(step.action, step.href, "primary") : i < next || (currentBranch() && step.title !== "Sucursal") ? linkButton(step.done ? "Revisar" : step.action, step.href, "quiet") : null)))));
}
