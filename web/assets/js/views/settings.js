// Ajustes: un menú de secciones y, al lado, la sección elegida. Cada una se monta y se desmonta por separado.
import { ALERT_KINDS, muteKind, mutedKinds } from "../alerts.js";
import { fetchBranch } from "../data.js";
import { styleAreas } from "../area-style.js";
import { h, replace } from "../dom.js";
import { plural } from "../format.js";
import { icon } from "../icons.js";
import { link, navigate, rewrite } from "../router.js";
import { refreshPulse } from "../pulse.js";
import { currentBranch, isOwner, store } from "../store.js";
import { areaMark, button, createLoader, emptyState, linkButton, notice, status } from "../ui.js";
import { accountSection } from "./account.js";
import { announcementsSection } from "./announcements.js";
import { describeHours, staffText } from "./area-dialogs.js";
import { branchesSection, hoursSection } from "./branch.js";
import { clockSection } from "./clock-settings.js";
import { auditSection, companySection, rulesSection } from "./company.js";
import { managersSection } from "./managers.js";
import { startTour } from "./tour.js";

/** `owner`: only the owner sees it. `branch`: it is about the chosen branch. */
const SECTIONS = [
  { id: "empresa", label: "Empresa", icon: "store", owner: true, title: "Empresa", lead: "Los datos generales y la copia de tu información.", draw: companySection },
  { id: "sucursales", label: "Sucursales", icon: "home", owner: true, title: "Sucursales", lead: "Cada una tiene su equipo, sus áreas, sus horarios y su semana.", draw: branchesSection },
  { id: "horarios", label: "Horarios", icon: "clock", branch: true, title: "Horario semanal", lead: "Cuándo está abierta la sucursal. Las áreas y los turnos no pasan de estas horas.", draw: hoursSection },
  { id: "areas", label: "Áreas y puestos", icon: "areas", branch: true, title: "Áreas y puestos", lead: "Cuánta gente necesita cada área y qué puestos tiene.", draw: areasSection },
  { id: "reglas", label: "Reglas de turnos", icon: "rules", title: "Reglas de turnos", lead: "Contestá estas preguntas una vez: la app cuida que cada turno las cumpla, en todas las sucursales.", draw: rulesSection },
  { id: "fichaje", label: "Fichaje", icon: "place", branch: true, title: "Fichaje", lead: "Tu equipo marca desde el teléfono cuándo entra, descansa y sale, solo si está en la sucursal.", draw: clockSection },
  { id: "mensajes", label: "Mensajes al equipo", icon: "team", branch: true, title: "Mensajes al equipo", lead: "Los leen en su teléfono quienes tienen acceso a la app.", draw: announcementsSection },
  { id: "avisos", label: "Avisos", icon: "bell", title: "Avisos", lead: "Qué querés ver en la campana y en el panel. Se guarda en este dispositivo.", draw: alertsSection },
  { id: "permisos", label: "Accesos y permisos", icon: "key", owner: true, title: "Accesos y permisos", lead: "Cada encargado maneja una sola sucursal con su propio correo y contraseña.", draw: managersSection },
  { id: "actividad", label: "Actividad", icon: "history", owner: true, title: "Registro de actividad", lead: "Quién cambió qué, en toda la empresa. Lo más nuevo va primero.", draw: auditSection },
  { id: "guia", label: "Guía y recorrido", icon: "help", branch: true, title: "Guía y recorrido", lead: "Para preparar la sucursal desde cero o volver a ver cómo se usa la app.", draw: guideSection },
  { id: "integraciones", label: "Integraciones", icon: "plug", title: "Integraciones", lead: "Con qué otros sistemas se conecta GastroScheduler.", draw: integrationsSection },
  { id: "cuenta", label: "Tu cuenta", icon: "user", title: "Tu cuenta", lead: "Tus datos, el tema y la contraseña.", draw: accountSection },
];

export function mount(main, { params, signal }) {
  const visible = SECTIONS.filter((section) => isOwner() || !section.owner);
  const nav = h("nav", { class: "settings-nav", "aria-label": "Secciones de Ajustes" });
  const body = h("div", { class: "settings-body" });
  let controller = null;
  signal.addEventListener("abort", () => controller?.abort());
  replace(main, h("div", { class: "settings" }, nav, body));

  function open(next) {
    const section = visible.find((item) => item.id === next.seccion) ?? visible.find((item) => item.id === (store.branches.length > 0 ? "horarios" : isOwner() ? "sucursales" : "cuenta"));
    controller?.abort();
    controller = new AbortController();
    rewrite("/ajustes", { sucursal: isOwner() && store.branches.length > 1 ? store.branchId : null, seccion: section.id });
    document.title = `${section.title} | GastroScheduler`;
    const focused = nav.contains(document.activeElement);
    replace(nav, h("ul", null, visible.map((item) => h("li", null, h("a", { href: link("/ajustes", { sucursal: store.branches.length > 1 ? store.branchId : null, seccion: item.id }), "aria-current": item === section ? "page" : undefined }, icon(item.icon, 18), item.label)))));
    nav.querySelector("[aria-current]").scrollIntoView({ block: "nearest", inline: "center" });
    if (focused) nav.querySelector("[aria-current]").focus({ preventScroll: true });

    // The section can put its own buttons next to the title.
    const actions = h("div", { class: "actions" });
    const content = h("div", { class: "stack-l" });
    const where = section.branch && store.branches.length > 1 ? `${currentBranch().address}. ` : "";
    replace(body, h("header", { class: "page-head" }, h("div", { class: "page-head-text" }, h("h1", { tabIndex: -1 }, section.title), h("p", { class: "lead" }, where, section.lead)), actions), content);
    if (section.branch && !store.branchId) replace(content, emptyState({ title: "Primero hace falta una sucursal", text: isOwner() ? "Con la dirección alcanza." : "Pedile al dueño que te asigne una.", actions: isOwner() ? [linkButton("Crear sucursal", link("/ajustes", { seccion: "sucursales" }), "primary")] : [] }));
    else section.draw(content, { signal: controller.signal, actions });
  }

  open(params);
  return { onParams: open };
}

function areasSection(content, { signal }) {
  const load = createLoader(content, { signal, rows: 4 });
  load((abort) => fetchBranch(store.branchId, abort), ({ areas, roles, employees }) => {
    if (areas.length === 0) return replace(content, emptyState({ title: "Todavía no hay áreas", text: "Cocina, salón, barra: cada una con su mínimo de personas.", actions: [linkButton("Agregar la primera", "#/areas", "primary")] }));
    const styles = styleAreas(areas);
    replace(content, h("section", { class: "panel" }, h("ul", { class: "plain-list" }, areas.map((area) => {
      const own = roles.filter((role) => role.area_id === area.id);
      const people = employees.filter((person) => own.some((role) => person.role_ids.includes(role.id))).length;
      return h("li", { class: "line" }, areaMark(styles.get(area.id)), h("div", { class: "grow" }, h("a", { href: link("/areas/detalle", { id: area.id }) }, h("strong", null, area.name)), h("span", { class: "cell-sub" }, `${staffText(area)}. ${describeHours(area)}. ${own.length > 0 ? own.map((role) => role.name).join(", ") : "Sin puestos"}`)), h("span", { class: "muted nowrap" }, plural(people, "persona", "personas")));
    })), h("div", { class: "panel-foot" }, linkButton("Administrar áreas y puestos", "#/areas"))));
  });
}

function guideSection(content) {
  const row = (title, text, action) => h("li", { class: "integration" }, h("div", null, h("strong", null, title), h("p", { class: "muted" }, text)), action);
  replace(content, h("section", { class: "panel" }, h("ul", { class: "plain-list" },
    isOwner() && row("Guía inicial", "Pregunta cómo funciona la sucursal y carga lo que falta. Nunca cambia ni repite lo que ya existe.", linkButton("Abrir la guía", link("/guia", { sucursal: store.branches.length > 1 ? store.branchId : null }))),
    row("Recorrido por la app", "Cuatro pantallas: qué hay cargado, dónde se cambia, cómo sumar a alguien y cómo generar una semana.", button("Ver el recorrido", { onClick: () => { startTour(); navigate("/panel"); } })))));
}

function alertsSection(content) {
  const muted = mutedKinds();
  replace(content, h("section", { class: "panel" }, h("ul", { class: "plain-list" }, Object.entries(ALERT_KINDS).map(([kind, { label, hint }]) => h("li", null, h("label", { class: "toggle-row" },
    h("input", { type: "checkbox", checked: !muted.has(kind), on: { change: (event) => { muteKind(kind, !event.target.checked); refreshPulse(); } } }), h("span", null, h("strong", null, label), h("span", { class: "cell-sub" }, hint))))))),
  h("p", { class: "muted" }, "Son para vos: se calculan con los datos guardados cuando abrís la app. Al equipo le llegan aparte, cuando publicás."));
}

function integrationsSection(content) {
  const mail = store.config.email_verification;
  const row = (title, text, state) => h("li", { class: "integration" }, h("div", null, h("strong", null, title), h("p", { class: "muted" }, text)), state);
  replace(content, h("section", { class: "panel" }, h("ul", { class: "plain-list" },
    row("Correo", mail ? "Manda las invitaciones, los avisos de turnos nuevos y los enlaces para recuperar la contraseña." : "El servidor no tiene un proveedor de correo: los enlaces se pasan a mano y los avisos se ven solo en la app.", status(mail ? "good" : "plain", mail ? "Activo" : "Sin configurar", mail ? "check" : undefined)),
    row("Planillas (CSV)", "Podés descargar los turnos desde Turnos, las horas trabajadas desde Horas y los totales desde Análisis, y abrirlos en Excel o Google Sheets.", h("a", { href: "#/analisis" }, "Ir a Análisis")))),
  notice("info", "Por ahora no hay conexión con sistemas de sueldos, relojes de fichar de otras marcas, calendarios ni punto de venta. Cuando exista alguna, va a aparecer acá."));
}
