// The frame around every screen: side bar, top bar with search, alerts, help and account, and the phone's bar.
import { post } from "./api.js";
import { confirmDialog, openDialog } from "./dialogs.js";
import { h, replace } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { closeMenu, openMenu, openPopover } from "./menu.js";
import { markSeen, onPulse, unseenCount, visibleAlerts } from "./pulse.js";
import { link, navigate, parseHash } from "./router.js";
import { openSearch } from "./search.js";
import { currentBranch, isOwner, isReadOnly, store } from "./store.js";
import { avatar, button, iconButton, toast } from "./ui.js";
import { diffDays, numericDate, shortDate, today, weekLabel } from "./dates.js";
import { refreshScreen } from "./main.js";
import { openCoverDialog } from "./views/cover.js";
import { showTour, startTour } from "./views/tour.js";

export const brandMark = () => h("span", { class: "brand-mark", "aria-hidden": "true" }, h("i"), h("i"), h("i"));
const roleName = () => (isOwner() ? t("Dueño") : t("Encargado"));

const SIDE_KEY = "gs-side";
const wide = window.matchMedia("(min-width: 1200px)");
function isRail() {
  let saved = null;
  try { saved = localStorage.getItem(SIDE_KEY); } catch { /* private mode */ }
  return saved ? saved === "rail" : !wide.matches;
}

/** `sections`: [{path, title, short, icon, gap, main}]. Returns {root, main, mark}. */
export function buildShell(sections, { onLeave }) {
  const main = h("main", { id: "main", tabIndex: -1 });
  const branchSlot = h("div", { class: "branch-slot" });
  const topBranch = h("span", { class: "clip" });
  const bell = iconButton(t("Avisos"), "bell", () => openAlerts(bell), { class: "top-btn", "aria-haspopup": "dialog", "aria-expanded": "false" });
  const count = h("span", { class: "badge-count", hidden: true, "aria-hidden": "true" });
  bell.append(count);

  const item = (section, short) => h("a", { href: link(section.path), title: section.title, data: { path: section.path } }, icon(section.icon, 20), h("span", null, short ? section.short ?? section.title : section.title));
  const toggle = h("button", { type: "button", class: "side-toggle", on: { click: () => {
    try { localStorage.setItem(SIDE_KEY, isRail() ? "open" : "rail"); } catch { /* it lasts until the page is closed */ }
    drawRail(!root.classList.contains("is-rail"));
  } } }, icon("panel", 18), h("span", { class: "sr-only" }, t("Achicar el menú")));

  const search = h("button", { type: "button", class: "search-open", "aria-haspopup": "dialog", "aria-label": t("Buscar"), on: { click: () => openSearch(searchable(sections)) } }, icon("search", 18), h("span", null, t("Buscar personas, áreas o secciones")), h("kbd", null, t("Ctrl K")));
  const help = iconButton(t("Ayuda"), "help", () => openMenu(help, helpItems(), { label: t("Ayuda") }), { class: "top-help", "aria-haspopup": "menu", "aria-expanded": "false" });
  const me = h("button", { type: "button", class: "me-btn", "aria-label": t("Cuenta: {email}", { email: store.me.email }), "aria-haspopup": "menu", "aria-expanded": "false", on: { click: () => openMenu(me, accountItems(onLeave), { label: t("Cuenta") }) } }, avatar(store.me.email, "avatar-me"), icon("down", 16));
  const sideMe = h("button", { type: "button", class: "side-card", title: store.me.email, "aria-label": t("Cuenta: {email}", { email: store.me.email }), "aria-haspopup": "menu", "aria-expanded": "false", on: { click: () => openMenu(sideMe, accountItems(onLeave), { label: t("Cuenta") }) } },
    h("span", { class: "side-card-icon" }, icon("user", 18)), h("span", { class: "side-card-text" }, h("strong", null, store.me.email), h("span", null, roleName())), icon("more", 16));

  const more = h("button", { type: "button", "aria-haspopup": "dialog", data: { more: "" }, on: { click: () => openSections(sections) } }, icon("menu", 20), h("span", null, t("Más")));

  const root = h("div", { class: "shell" },
    h("aside", { class: "sidebar" },
      h("div", { class: "side-top" }, h("a", { class: "brand", href: "#/panel", title: "GastroScheduler" }, brandMark(), h("span", null, "GastroScheduler")), toggle),
      h("nav", { class: "side-nav", "aria-label": t("Principal") }, h("ul", null, sections.map((section) => h("li", { class: section.gap && "gap" }, item(section))))),
      h("div", { class: "side-foot" }, branchSlot, sideMe)),
    h("div", { class: "stage" },
      h("header", { class: "topbar" }, h("a", { class: "top-brand", href: "#/panel", "aria-label": t("Ir al panel") }, brandMark(), topBranch), search, h("div", { class: "top-right" }, help, bell, me)),
      planNote(), main),
    h("nav", { class: "bottom-nav", "aria-label": t("Secciones") }, h("ul", null, sections.filter((section) => section.main).map((section) => h("li", null, item(section, true))), h("li", null, more))));

  function drawRail(rail) {
    root.classList.toggle("is-rail", rail);
    toggle.setAttribute("aria-expanded", String(!rail));
    toggle.lastElementChild.textContent = rail ? t("Agrandar el menú") : t("Achicar el menú");
    toggle.title = toggle.lastElementChild.textContent;
  }
  const followWidth = () => (root.isConnected ? drawRail(isRail()) : wide.removeEventListener("change", followWidth));
  wide.addEventListener("change", followWidth);
  drawRail(isRail());

  function drawCount() {
    const unseen = unseenCount();
    count.hidden = unseen === 0;
    count.textContent = unseen > 9 ? "9+" : unseen;
    bell.setAttribute("aria-label", unseen === 0 ? t("Avisos") : unseen === 1 ? t("Avisos: 1 nuevo") : t("Avisos: {unseen} nuevos", { unseen }));
  }
  onPulse(() => {
    drawCount();
    // Somebody has just said yes. Whoever is choosing already sees it there.
    const [first] = store.pulse?.arrived ?? [];
    if (first && !document.querySelector("dialog[open]")) toast(t("{name} puede cubrir: {area_name}, {short_date}.", { name: first.name, area_name: first.request.area_name, short_date: shortDate(first.request.date) }), "good", { label: t("Ver"), run: () => openCoverDialog({ shiftId: first.request.shift_id, name: first.request.absent_name ?? t("Alguien"), reload: refreshScreen }) });
    // Whoever opened the bell before the alerts were there was told to wait: now they are.
    if (document.querySelector(".popover .is-waiting") && store.pulse) { closeMenu(); openAlerts(bell); }
  });
  drawCount();

  return {
    root, main,
    /** Marks the section on screen; a detail page belongs to its section. */
    mark(path) {
      let inBar = false;
      for (const a of root.querySelectorAll("a[data-path]")) {
        const here = a.dataset.path === path || path.startsWith(`${a.dataset.path}/`);
        if (here) a.setAttribute("aria-current", a.dataset.path === path ? "page" : "true"); else a.removeAttribute("aria-current");
        if (here && a.closest(".bottom-nav")) inBar = true;
      }
      if (inBar) more.removeAttribute("aria-current"); else more.setAttribute("aria-current", "true");
      const focused = branchSlot.contains(document.activeElement);
      replace(branchSlot, branchCard());
      topBranch.textContent = currentBranch()?.address ?? store.me.company.name;
      if (focused) branchSlot.querySelector("button")?.focus();
      drawCount();
    },
  };
}

/** The end of the subscription, or that it is close. */
function planNote() {
  const { subscription, paid_until: until } = store.me.settings;
  const left = until ? diffDays(today(), until) : Infinity;
  if (subscription === "none" || (left > 7 && subscription !== "past_due")) return null;
  const mail = store.config.support_email;
  const text = isReadOnly() ? t("La suscripción terminó el {numeric_date}. Podés ver y descargar todo, pero no cambiar nada.", { numeric_date: numericDate(until) })
    : subscription === "past_due" ? (until ? t("Hay un pago pendiente. La cuenta funciona completa hasta el {numeric_date}.", { numeric_date: numericDate(until) }) : t("Hay un pago pendiente.")) : (subscription === "trial" ? t("La prueba termina el {numeric_date}.", { numeric_date: numericDate(until) }) : t("La suscripción termina el {numeric_date}.", { numeric_date: numericDate(until) }));
  return h("div", { class: ["plan-note", isReadOnly() && "is-bad"], role: "status" }, icon("info", 18), h("p", null, text, mail && isOwner() && [" ", h("a", { href: `mailto:${mail}` }, t("Escribinos")), "."]));
}

export function chooseBranch(id) {
  const { path, params } = parseHash();
  // What the address says about this branch, such as an area or a person, means nothing in another one.
  const { semana, vista, seccion, mes } = params;
  const parent = { "/equipo/persona": "/equipo", "/areas/detalle": "/areas" }[path] ?? path;
  navigate(parent, { semana, vista, seccion, mes, sucursal: id });
}

const branchItems = () => [
  ...store.branches.map((branch) => ({ label: branch.address, checked: branch.id === store.branchId, run: () => branch.id !== store.branchId && chooseBranch(branch.id) })),
  isOwner() && "-", isOwner() && { label: t("Administrar sucursales"), icon: "store", href: link("/ajustes", { seccion: "sucursales" }) },
];

function branchCard() {
  const branch = currentBranch();
  if (!branch) return null;
  const content = [h("span", { class: "side-card-icon" }, icon("store", 18)), h("span", { class: "side-card-text" }, h("strong", null, branch.address), h("span", null, store.me.company.name))];
  if (!isOwner()) return h("div", { class: "side-card", title: branch.address }, content);
  const card = h("button", { type: "button", class: "side-card", title: branch.address, "aria-label": t("Sucursal: {address}. Cambiar", { address: branch.address }), "aria-haspopup": "menu", "aria-expanded": "false", on: { click: () => openMenu(card, branchItems(), { label: t("Sucursales") }) } }, content, icon("down", 16));
  return card;
}

const accountItems = (onLeave) => [
  { note: [h("strong", null, store.me.email), h("br"), t("{role} en {name}", { role: roleName(), name: store.me.company.name })] },
  "-",
  { label: t("Mi cuenta"), icon: "user", href: link("/ajustes", { seccion: "cuenta" }) },
  { label: t("Tema oscuro"), icon: "moon", checked: document.documentElement.dataset.theme === "dark", run: () => window.gsTheme.set(document.documentElement.dataset.theme === "dark" ? "light" : "dark") },
  "-",
  { label: t("Salir"), hint: t("Cierra la sesión en todos los dispositivos"), icon: "logout", run: () => askLogout(onLeave) },
];

export function askLogout(onLeave) {
  confirmDialog({
    title: t("¿Salir de todos los dispositivos?"), message: t("Salir cierra todas las sesiones de esta cuenta, también en otros teléfonos y computadoras."),
    confirmLabel: t("Salir"), busyLabel: t("Saliendo…"), action: () => post("/auth/logout").catch((error) => { if (error.status !== 401) throw error; }),
  }).then((done) => { if (done) onLeave(); });
}

const helpItems = () => [
  { label: t("Cómo se arma una semana"), icon: "wand", run: () => helpDialog(t("Cómo se arma una semana"), [
    t("Cargá los horarios de la sucursal, las áreas con su mínimo de gente y los puestos."),
    t("Sumá a cada persona con sus puestos y las horas de su contrato, y marcá sus ausencias en Disponibilidad."),
    t("En Planificador elegí la semana, mirá la revisión y generala. Queda como borrador."),
    t("En Turnos corregí lo que haga falta y fijá lo que no querés que se mueva si generás de nuevo."),
    t("Publicá la semana: quien tiene acceso a la app recibe un aviso y ve sus turnos. Para el resto, copiá el mensaje para el grupo o imprimí la hoja."),
    t("Si después alguien no viene, abrí su turno y elegí “No viene”: la app le pregunta a quienes pueden cubrirlo."),
  ], true) },
  currentBranch() && { label: t("Recorrido por la app"), icon: "right", run: () => { startTour(); if (parseHash().path === "/panel") showTour(); else navigate("/panel"); } },
  { label: t("Teclado y atajos"), icon: "info", run: () => helpDialog(t("Teclado y atajos"), [
    t("Ctrl + K abre la búsqueda desde cualquier pantalla."),
    t("En la grilla de Turnos, las flechas pasan de celda en celda e Inicio y Fin van a los extremos."),
    t("Enter abre el turno o agrega uno en un día libre. Mayús + F10 abre sus acciones: editar, fijar, copiar, duplicar o borrar."),
    t("Con el mouse, arrastrá un turno a otro día u otra persona. Con Ctrl apretado, lo copia."),
    t("En los gráficos, las flechas recorren los valores."),
  ]) },
  { label: t("Reglas de los turnos"), icon: "rules", href: link("/ajustes", { seccion: "reglas" }) },
  store.config.support_email && { label: t("Escribir a soporte"), hint: store.config.support_email, icon: "help", href: `mailto:${store.config.support_email}` },
];

function helpDialog(title, points, ordered = false) {
  const dialog = openDialog({ title, body: h("div", { class: "stack-l" }, h(ordered ? "ol" : "ul", { class: ordered ? "points is-ordered" : "points" }, points.map((point) => h("li", null, point))), h("div", { class: "dialog-foot" }, button(t("Entendido"), { kind: "primary", onClick: () => dialog.close() }))) });
}

export const alertRow = (alert) => h("li", null, h("a", { class: ["alert-row", `alert-${alert.level}`], href: alert.href }, h("span", { class: "alert-mark" }, icon(alert.icon, 16)), h("span", { class: "grow" }, h("strong", null, alert.title), h("span", { class: "small" }, alert.text))));

const isTeam = (alert) => ["cover", "request", "time"].includes(alert.kind);

function openAlerts(anchor) {
  const alerts = visibleAlerts();
  const weeks = store.pulse?.weeks ?? [];
  openPopover(anchor, { label: t("Avisos"), content: [
    h("div", { class: "pop-head" }, h("h2", null, t("Avisos")), iconButton(t("Elegir qué avisos ver"), "settings", () => { closeMenu(); navigate("/ajustes", { seccion: "avisos" }); })),
    h("div", { class: "pop-body" }, !store.pulse ? h("p", { class: ["pop-empty", currentBranch() && "is-waiting"] }, currentBranch() ? t("Todavía estamos revisando la semana.") : t("Los avisos aparecen cuando la sucursal tiene equipo y turnos."))
      : alerts.length === 0 ? h("p", { class: "pop-empty" }, t("Nada pendiente en esta semana ni en la próxima."))
      : [alerts.some(isTeam) && [h("p", { class: "pop-group" }, t("Del equipo")), h("ul", { class: "alert-list" }, alerts.filter(isTeam).map(alertRow))], weeks.map(({ week, alerts: own }, i) => {
        const shown = own.filter((alert) => alerts.includes(alert));
        return shown.length > 0 && [h("p", { class: "pop-group" }, `${i === 0 ? t("Esta semana") : t("La próxima")}, ${weekLabel(week)}`), h("ul", { class: "alert-list" }, shown.map(alertRow))];
      })]),
  ] });
  markSeen();
}

const searchable = (sections) => [
  ...sections.map((section) => ({ ...section, href: link(section.path) })),
  ...[[t("Horarios de la sucursal"), "horarios", "clock", t("abre cierra feriado")], [t("Fichaje"), "fichaje", "place", t("reloj entrada salida ubicacion wifi marcar")], [t("Sucursales"), "sucursales", "store", t("locales")], [t("Encargados y permisos"), "permisos", "key", t("usuarios accesos")], [t("Reglas de los turnos"), "reglas", "rules", t("descanso limite pausas")], [t("Mensajes al equipo"), "mensajes", "team", t("avisos comunicar")], [t("Registro de actividad"), "actividad", "history", t("auditoria quien cambio")], [t("Guía y recorrido"), "guia", "help", t("asistente configurar empezar ayuda tutorial")], [t("Empresa"), "empresa", "store", t("moneda zona horaria suscripcion exportar")], [t("Mi cuenta"), "cuenta", "user", t("contraseña salir tema")]]
    .filter(([, id]) => isOwner() || !["sucursales", "permisos", "actividad", "empresa"].includes(id)).map(([title, seccion, name, words]) => ({ title, words, icon: name, href: link("/ajustes", { seccion }) })),
];

/** On a phone: every section, the branch and the account. */
function openSections(sections) {
  const { path } = parseHash();
  const current = currentBranch();
  const dialog = openDialog({ title: t("Secciones"), body: h("div", { class: "stack-l" },
    h("nav", { class: "sheet-nav", "aria-label": t("Todas las secciones") }, sections.map((section) => h("a", { href: link(section.path), "aria-current": path === section.path ? "page" : undefined, on: { click: () => dialog.close() } }, icon(section.icon, 20), section.title))),
    isOwner() && store.branches.length > 1 && h("div", { class: "field" }, h("label", { for: "sheet-branch" }, t("Sucursal")), h("select", { id: "sheet-branch", on: { change: (event) => chooseBranch(Number(event.target.value)) } }, store.branches.map((branch) => h("option", { value: branch.id, selected: branch.id === current?.id }, branch.address))))) });
}

document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === "k" && document.querySelector(".search-open")) {
    event.preventDefault();
    closeMenu();
    document.querySelector(".search-open").click();
  }
});
