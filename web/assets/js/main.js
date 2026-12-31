// Start-up, session guards and the frame around every screen.
import { ApiError, get, listAll, onSessionProblem, patch } from "./api.js";
import { closeAllDialogs, dialogGuard } from "./dialogs.js";
import { h, replace } from "./dom.js";
import { language, t, takeChosen, useLanguage } from "./i18n.js";
import { closeMenu } from "./menu.js";
import { resumePush } from "./push.js";
import { forgetRecent } from "./recent.js";
import { hasUnsavedWork, link, navigate, parseHash, rewrite, setDialogGuard, setLeaveGuard, startRouter } from "./router.js";
import { clearSession, currentBranch, isEmployee, isOwner, rescueDrafts, selectBranch, setBranches, startSession, store } from "./store.js";
import { emptyState, errorState, linkButton, skeleton, toast } from "./ui.js";
import * as auth from "./views/auth.js";

/** Screens with `icon` are the sections of the menu; `main` ones are also in the bar of the phone. Those of employees are `portal`. `view`: which one of `screens`. */
const ROUTES = {
  "/entrar": { title: t("Entrar"), mount: auth.login, public: true },
  "/crear-cuenta": { title: t("Crear cuenta"), mount: auth.signup, public: true },
  "/verificar": { title: t("Verificar correo"), mount: auth.verify, public: true, always: true },
  "/recuperar": { title: t("Recuperar el acceso"), mount: auth.forgot, public: true },
  "/nueva-clave": { title: t("Elegí una contraseña nueva"), mount: auth.newPassword, public: true, always: true },
  "/invitacion": { title: t("Invitación"), mount: auth.invitation, public: true, always: true },
  "/confirmar-email": { title: t("Confirmar la dirección"), mount: auth.confirmEmail, public: true, always: true },
  "/cambiar-clave": { title: t("Cambiar contraseña"), mount: auth.forcedPassword, bare: true },
  "/panel": { title: t("Panel"), view: "panel", icon: "home", branch: true, main: true },
  "/semana": { title: t("Turnos"), view: "week", icon: "week", branch: true, wide: true, main: true },
  "/equipo": { title: t("Equipo"), view: "team", icon: "team", branch: true, main: true },
  "/equipo/persona": { title: t("Ficha"), view: "person", branch: true },
  "/disponibilidad": { title: t("Disponibilidad"), short: t("Ausencias"), view: "availability", icon: "calendar", branch: true, wide: true, main: true },
  "/horas": { title: t("Horas"), view: "hours", icon: "clock", branch: true, wide: true },
  "/areas": { title: t("Áreas"), view: "areas", icon: "areas", branch: true },
  "/areas/detalle": { title: t("Área"), view: "area", branch: true },
  "/analisis": { title: t("Análisis"), view: "analytics", icon: "chart", branch: true, gap: true },
  "/planificador": { title: t("Planificador"), view: "planner", icon: "wand", branch: true },
  "/planificador/demanda": { title: t("Cuánta gente hace falta"), view: "demand", branch: true, wide: true },
  "/guia": { title: t("Guía inicial"), view: "guide", branch: true, wide: true },
  "/ajustes": { title: t("Ajustes"), view: "settings", icon: "settings", branch: true, gap: true },
  "/mis-turnos": { title: t("Mis turnos"), view: "myShifts", portal: true },
  "/mis-horas": { title: t("Mis horas"), view: "myHours", portal: true },
  "/mis-pedidos": { title: t("Mis pedidos"), view: "myRequests", portal: true },
  "/mis-avisos": { title: t("Avisos"), view: "myNews", portal: true },
  "/mi-cuenta": { title: t("Mi cuenta"), view: "myAccount", portal: true },
};
/** Addresses of the previous version, which may be saved as favourites. */
const MOVED = { "/sucursal": "horarios", "/encargados": "permisos", "/cuenta": "cuenta" };
const sections = Object.entries(ROUTES).filter(([, route]) => route.icon).map(([path, route]) => ({ path, ...route }));

const app = document.getElementById("app");
let current = null; // {path, controller, view}
let frame = null;
/** The screens of this kind of account: views/for-managers.js or views/for-employees.js. */
let screens = null;

async function loadScreens(me) {
  const planning = me.role !== "employee";
  window.gsFirst?.side(planning ? "managers" : "employees");
  try {
    screens = await (planning ? import("./views/for-managers.js") : import("./views/for-employees.js"));
  } catch {
    // With connection, these files are of a newer version than the ones that this page opened with.
    if (await get("/auth/config").then(() => true, () => false) && reloadOnce()) await new Promise(() => {});
    throw new ApiError(0, null); // the connection was lost in the middle
  }
  try { sessionStorage.removeItem(RELOADED); } catch { /* private mode */ }
}
const RELOADED = "gs-reloaded";
function reloadOnce() {
  try {
    if (sessionStorage.getItem(RELOADED)) return false;
    sessionStorage.setItem(RELOADED, "1");
    if (!sessionStorage.getItem(RELOADED)) return false;
  } catch { return false; } // private mode: it would never end
  location.reload();
  return true;
}
/** The screen first: the bell uses what that one has read. */
let pulseTimer = 0;
const pulseAfter = () => { clearTimeout(pulseTimer); pulseTimer = setTimeout(() => screens?.refreshPulse?.(), 60); };

/** The owner of a company that has nothing yet starts with the guide. */
const home = () => (isEmployee() ? "/mis-turnos" : isOwner() && store.branches.length === 0 ? "/guia" : "/panel");
/** An address that was saved, or arrived by email, may belong to the other kind of account. */
const isForThisAccount = (route) => Boolean(route.portal) === isEmployee();
function drawFrame() {
  const shell = isEmployee() ? screens.buildPortal() : screens.buildShell(sections, { onLeave: leaveSession });
  const skip = h("a", { class: "skip", href: "#main", on: { click: (event) => { event.preventDefault(); (shell.main.querySelector("h1") ?? shell.main).focus(); } } }, t("Saltar al contenido"));
  replace(app, skip, shell.root);
  frame = { ...shell, owner: store.me.id };
}

const fetchBranches = async (me) => (me.role === "employee" ? [] : listAll("/branch/"));

/** The list after creating, editing or deleting a branch here: no new request that could fail. */
export function updateBranches(branches) {
  setBranches([...branches].sort((a, b) => a.id - b.id));
  const { path, params } = parseHash();
  // With a second branch, the address on screen has to say which one it is showing, or Back could not return to it.
  if (current && ROUTES[path]?.branch && isOwner() && store.branches.length > 1 && !params.sucursal) rewrite(path, { ...params, sucursal: store.branchId });
  if (current && frame) frame.mark(current.path);
  if (store.pulse?.branchId !== store.branchId) pulseAfter();
}

/**
 * Waits for ever if the page is about to open again in the language of the account: nothing else has to be drawn.
 * `byLink`: a link is open, which may be of another person. It is read in its own language, and what is chosen there
 * is not for the account that was already in.
 */
export async function enter(me, asked = null, { byLink = false } = {}) {
  if (!byLink) {
    const chosen = takeChosen();
    if (chosen && chosen !== me.language) me = await patch("/auth/preferences", { language: chosen }).catch(() => me);
    if (useLanguage(me.language, { own: true })) await new Promise(() => {});
  }
  startSession(me);
  resumePush().catch(() => {}); // it is tried again the next time
  const readBranches = async () => (me.must_change_password ? null : (me.role !== "employee" && await asked) || fetchBranches(me));
  try {
    const [branches] = await Promise.all([readBranches(), loadScreens(me)]);
    if (branches) updateBranches(branches);
  } catch (error) {
    clearSession(); // without its screens nobody is in
    throw error;
  }
}

/** Mounts the current screen again from scratch. */
export function refreshScreen() {
  forgetRecent();
  current?.controller.abort();
  if (current) current.path = null;
  onRoute(parseHash());
}

/** Compares this tab with the server and, only if something changed, starts over with the new account or branches. */
let checking = null;
const checkSession = () => { checking ??= compareSession().finally(() => { checking = null; }); };

async function compareSession() {
  if (!store.me || store.me.must_change_password) return;
  const before = store.me;
  try {
    const me = await get("/auth/me");
    if (store.me !== before) return;
    const other = me.id !== before.id || me.role !== before.role || me.branch_id !== before.branch_id;
    if (me.must_change_password) {
      if (other) { clearSession(); startSession(me); frame = null; }
      return onPasswordChange();
    }
    const branches = await fetchBranches(me);
    if (other) await loadScreens(me);
    if (store.me !== before) return;
    const same = branches.length === store.branches.length && branches.every((branch) => store.branches.some((item) => item.id === branch.id));
    if (!other && same) return;
    // Another branch came or went: what is being written on this one can go on.
    if (!other && hasUnsavedWork() && branches.some((branch) => branch.id === store.branchId)) return updateBranches(branches);
    rescueDrafts();
    setLeaveGuard(null);
    closeAllDialogs();
    if (me.id !== before.id) clearSession();
    if (me.id !== before.id && useLanguage(me.language, { own: true })) return;
    startSession(me);
    setBranches(branches);
    frame = null;
    refreshScreen();
    toast(me.id !== before.id ? t("En este navegador ahora entró {email}.", { email: me.email }) : other ? t("Ahora manejás {address}.", { address: currentBranch()?.address }) : t("Las sucursales cambiaron. Actualizamos la pantalla."));
  } catch (error) {
    if (error.name !== "ApiError") throw error; // The screen already shows its own error.
  }
}

/** After entering, back to the screen the user wanted. */
export function goToIntended() {
  const { params } = parseHash();
  const target = parseHash(`#${params.volver?.startsWith("/") ? params.volver : home()}`);
  const route = ROUTES[target.path] ?? (MOVED[target.path] && ROUTES["/ajustes"]);
  if (!route || route.public || route.bare || !isForThisAccount(route)) navigate(home());
  else navigate(target.path, target.params);
}

function toLogin() {
  const { path } = parseHash();
  rescueDrafts();
  const back = ROUTES[path] && !ROUTES[path].public && path !== "/cambiar-clave" ? location.hash.slice(1) : null;
  setLeaveGuard(null);
  closeAllDialogs();
  clearSession();
  screens?.stopPulse?.();
  screens?.removeTour?.();
  frame = null;
  navigate("/entrar", { volver: back });
}

export function leaveSession() {
  setLeaveGuard(null);
  closeAllDialogs();
  clearSession();
  store.drafts.clear();
  screens?.stopPulse?.();
  screens?.removeTour?.();
  frame = null;
  navigate("/entrar");
}

function onPasswordChange() {
  if (!store.me) return;
  store.me.must_change_password = true;
  setLeaveGuard(null);
  closeAllDialogs();
  navigate("/cambiar-clave");
}

onSessionProblem({ unauthorized: () => { if (store.me) toLogin(); }, passwordChange: onPasswordChange, changed: checkSession, written: () => { screens?.pulseSoon?.(); screens?.tourWrote?.(); } });
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") checkSession(); });
setDialogGuard(dialogGuard);

async function onRoute({ path, params }) {
  const route = ROUTES[path];
  closeMenu();
  if (path === "/") return void location.replace(store.me ? `#${home()}` : "#/entrar");
  if (MOVED[path] && !isEmployee()) return void location.replace(link("/ajustes", { ...params, seccion: MOVED[path] }));

  if (!store.me && !route?.public) return void navigate("/entrar", { volver: route ? location.hash.slice(1) : null });
  if (store.me) {
    if (store.me.must_change_password && path !== "/cambiar-clave" && !route?.always) return void navigate("/cambiar-clave");
    if (!store.me.must_change_password && path === "/cambiar-clave") return void navigate(home());
    if (route?.public && !route.always) return void goToIntended();
    if (route && !route.public && !route.bare && !isForThisAccount(route)) return void navigate(home());
    // From the link of somebody else, back to the own account
    if (!route?.always && store.me.language !== language()) { takeChosen(); if (useLanguage(store.me.language, { own: true })) return; }
  }

  // Same screen, other week or filter: the view updates itself. A change of branch mounts it again.
  const wanted = Number(params.sucursal);
  const switching = wanted && wanted !== store.branchId && store.branches.some((item) => item.id === wanted);
  if (switching) { selectBranch(wanted); pulseAfter(); }
  // The branch is always in the address, so that Back also returns to the previous one.
  if (route?.branch && isOwner() && store.branches.length > 1 && wanted !== store.branchId) {
    params = { ...params, sucursal: store.branchId };
    rewrite(path, params);
  }
  if (current?.path === path && !switching && current.view?.onParams && current.branchId === store.branchId) {
    closeAllDialogs(); // they belong to the week or filter that is going away
    current.view.onParams(params);
    return;
  }

  current?.controller.abort();
  closeAllDialogs();
  const controller = new AbortController();
  const first = current === null;
  current = { path, controller, view: null, branchId: store.branchId };
  document.title = `${(route?.title ?? t("Esta pantalla no existe"))} | GastroScheduler`;

  let main;
  if (!store.me || route?.bare || (route?.public && route.always)) {
    frame = null;
    main = h("main", { id: "main", class: "bare", tabIndex: -1 });
    replace(app, main);
  } else {
    if (!frame || frame.owner !== store.me.id) drawFrame();
    main = frame.main;
    main.className = route?.wide ? "wide" : "";
    frame.mark(route ? path : "");
    replace(main);
  }
  window.scrollTo(0, 0);

  if (!route) {
    replace(main, emptyState({ level: "h1", title: t("Esta pantalla no existe"), text: t("Puede que el enlace esté incompleto."), actions: [linkButton(t("Ir al inicio"), `#${home()}`, "primary")] }));
  } else {
    current.view = (route.view ? screens[route.view] : route).mount(main, { params, signal: controller.signal }) ?? null;
  }
  if (!first) focusHeading(main);
  // Not over the guide itself, nor over what is not a screen of the app.
  if (frame && route && path !== "/guia" && !isEmployee()) screens.showTour(); else screens?.removeTour?.();
}

function focusHeading(main) {
  const keep = document.activeElement?.closest?.(".sidebar, .bottom-nav");
  if (keep) return;
  const target = main.querySelector("[data-autofocus]") ?? main.querySelector("h1") ?? main;
  if (target.tagName === "H1") target.tabIndex = -1;
  target.focus({ preventScroll: true });
}

async function boot() {
  replace(app, h("main", { class: "bare" }, skeleton(4)));
  const asked = window.gsFirst?.planning() ? listAll("/branch/", { quiet401: true }).catch(() => null) : null;
  try {
    const [config, me] = await Promise.all([
      get("/auth/config"),
      get("/auth/me", { quiet401: true }).catch((error) => { if (error instanceof ApiError && error.status === 401) return null; throw error; }),
    ]);
    store.config = config;
    if (me) await enter(me, asked, { byLink: Boolean(ROUTES[parseHash().path]?.always) });
    else clearSession(); // it ended while the app was closed
  } catch (error) {
    if (error.status !== 401) {
      if (error.name !== "ApiError") throw error;
      replace(app, h("main", { class: "bare" }, errorState(error, boot)));
      return;
    }
    clearSession();
  }
  startRouter(onRoute);
}

boot();
