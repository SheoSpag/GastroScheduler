// Start-up, session guards and the frame around every screen.
import { ApiError, get, listAll, onSessionProblem } from "./api.js";
import { closeAllDialogs, dialogGuard } from "./dialogs.js";
import { h, replace, uid } from "./dom.js";
import { icon } from "./icons.js";
import { hasUnsavedWork, link, navigate, parseHash, rewrite, setDialogGuard, setLeaveGuard, startRouter } from "./router.js";
import { clearSession, currentBranch, isOwner, rescueDrafts, selectBranch, setBranches, startSession, store } from "./store.js";
import { emptyState, errorState, linkButton, skeleton, toast } from "./ui.js";
import * as auth from "./views/auth.js";
import * as account from "./views/account.js";
import * as areas from "./views/areas.js";
import * as branch from "./views/branch.js";
import * as managers from "./views/managers.js";
import * as team from "./views/team.js";
import * as week from "./views/week.js";

const ROUTES = {
  "/entrar": { title: "Entrar", mount: auth.login, public: true },
  "/crear-cuenta": { title: "Crear cuenta", mount: auth.signup, public: true },
  "/verificar": { title: "Verificar correo", mount: auth.verify, public: true, always: true },
  "/cambiar-clave": { title: "Cambiar contraseña", mount: auth.forcedPassword, bare: true },
  "/semana": { title: "Semana", mount: week.mount, icon: "week", branch: true, wide: true },
  "/equipo": { title: "Equipo", mount: team.mount, icon: "team", branch: true },
  "/areas": { title: "Áreas y puestos", short: "Áreas", mount: areas.mount, icon: "areas", branch: true },
  "/sucursal": { title: "Sucursal", mount: branch.mount, icon: "store", branch: true, noBranchOk: true },
  "/encargados": { title: "Encargados", mount: managers.mount, icon: "key", owner: true },
  "/cuenta": { title: "Cuenta", mount: account.mount },
};

const app = document.getElementById("app");
let current = null; // {path, controller, view}
let frame = null;

function brand() {
  return h("a", { class: "brand", href: "#/semana" }, h("span", { class: "brand-mark", "aria-hidden": "true" }, h("i"), h("i"), h("i")), h("span", null, "GastroScheduler"));
}

function branchControl() {
  if (store.branches.length === 0) return null;
  if (!isOwner() || store.branches.length === 1) return h("p", { class: "branch-name" }, icon("store", 18), h("span", null, currentBranch()?.address));
  const id = uid("branch");
  return h("div", { class: "branch-pick" },
    h("label", { for: id, class: "sr-only" }, "Sucursal"), icon("store", 18),
    h("select", { id, on: { change: (event) => {
      const { path, params } = parseHash();
      const { area, ...rest } = params;
      const wanted = event.target.value;
      event.target.value = String(store.branchId); // stays there if leaving is cancelled
      navigate(path, { ...rest, sucursal: wanted });
    } } }, store.branches.map((item) => h("option", { value: item.id, selected: item.id === store.branchId }, item.address))));
}

function navItems() {
  return Object.entries(ROUTES).filter(([, route]) => route.icon && (!route.owner || isOwner()));
}

function drawFrame() {
  const nav = (cls) => h("nav", { class: cls, "aria-label": "Principal" }, h("ul", null, navItems().map(([path, route]) => h("li", null, h("a", { href: link(path), data: { path } }, icon(route.icon, 22), h("span", null, cls === "bottom-nav" ? route.short ?? route.title : route.title))))));
  const main = h("main", { id: "main", tabIndex: -1 });
  const branchSlot = h("div", { class: "branch-slot" });
  const skip = h("a", { class: "skip", href: "#main", on: { click: (event) => { event.preventDefault(); (main.querySelector("h1") ?? main).focus(); } } }, "Saltar al contenido");
  replace(app, skip,
    h("header", { class: "topbar" }, brand(), nav("top-nav"), branchSlot,
      h("a", { class: "account-link", href: "#/cuenta", data: { path: "/cuenta" }, "aria-label": `Cuenta: ${store.me.email}` }, icon("user", 22), h("span", null, "Cuenta"))),
    main, nav("bottom-nav"));
  frame = { main, branchSlot, owner: store.me.id };
}

function markNav(path, showBranch) {
  for (const a of app.querySelectorAll("a[data-path]")) {
    if (a.dataset.path === path) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  const focused = frame.branchSlot.contains(document.activeElement);
  replace(frame.branchSlot, showBranch && branchControl());
  if (focused) frame.branchSlot.querySelector("select")?.focus();
}

const fetchBranches = async (me) => (me.role === "owner" ? listAll("/branch/") : [await get(`/branch/${me.branch_id}`)]);

/** The list after creating, editing or deleting a branch here: no new request that could fail. */
export function updateBranches(branches) {
  setBranches([...branches].sort((a, b) => a.id - b.id));
  const { path, params } = parseHash();
  // With a second branch, the address on screen has to say which one it is showing, or Back could not return to it.
  if (current && ROUTES[path]?.branch && isOwner() && store.branches.length > 1 && !params.sucursal) rewrite(path, { ...params, sucursal: store.branchId });
  if (current && frame) markNav(current.path, ROUTES[current.path]?.branch);
}

export async function enter(me) {
  startSession(me);
  if (!me.must_change_password) updateBranches(await fetchBranches(me));
}

/** Mounts the current screen again from scratch. */
export function refreshScreen() {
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
    if (store.me !== before) return;
    const same = branches.length === store.branches.length && branches.every((branch) => store.branches.some((item) => item.id === branch.id));
    if (!other && same) return;
    // Another branch came or went: what is being written on this one can go on.
    if (!other && hasUnsavedWork() && branches.some((branch) => branch.id === store.branchId)) return updateBranches(branches);
    rescueDrafts();
    setLeaveGuard(null);
    closeAllDialogs();
    if (me.id !== before.id) clearSession();
    startSession(me);
    setBranches(branches);
    frame = null;
    refreshScreen();
    toast(me.id !== before.id ? `En este navegador ahora entró ${me.email}.` : other ? `Ahora manejás ${currentBranch()?.address}.` : "Las sucursales cambiaron. Actualizamos la pantalla.");
  } catch (error) {
    if (error.name !== "ApiError") throw error; // The screen already shows its own error.
  }
}

/** After entering, back to the screen the user wanted. */
export function goToIntended() {
  const { params } = parseHash();
  const back = params.volver?.startsWith("/") && !/^\/(entrar|crear-cuenta|cambiar-clave|verificar)/.test(params.volver) ? params.volver : "/semana";
  const target = parseHash(`#${back}`);
  navigate(target.path, target.params);
}

function toLogin() {
  const { path } = parseHash();
  rescueDrafts();
  const back = ROUTES[path] && !ROUTES[path].public && path !== "/cambiar-clave" ? location.hash.slice(1) : null;
  setLeaveGuard(null);
  closeAllDialogs();
  clearSession();
  frame = null;
  navigate("/entrar", { volver: back });
}

export function leaveSession() {
  setLeaveGuard(null);
  closeAllDialogs();
  clearSession();
  store.drafts.clear();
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

onSessionProblem({ unauthorized: () => { if (store.me) toLogin(); }, passwordChange: onPasswordChange, changed: checkSession });
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") checkSession(); });
setDialogGuard(dialogGuard);

async function onRoute({ path, params }) {
  const route = ROUTES[path];
  if (path === "/") return void location.replace(store.me ? "#/semana" : "#/entrar");

  if (!store.me && !route?.public) return void navigate("/entrar", { volver: route ? location.hash.slice(1) : null });
  if (store.me) {
    if (store.me.must_change_password && path !== "/cambiar-clave" && !route?.always) return void navigate("/cambiar-clave");
    if (!store.me.must_change_password && path === "/cambiar-clave") return void navigate("/semana");
    if (route?.public && !route.always) return void goToIntended();
  }

  // Same screen, other week or filter: the view updates itself. A change of branch mounts it again.
  const wanted = Number(params.sucursal);
  const switching = wanted && wanted !== store.branchId && store.branches.some((item) => item.id === wanted);
  if (switching) selectBranch(wanted);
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
  document.title = `${route?.title ?? "No existe"} · GastroScheduler`;

  let main;
  if (!store.me || route?.bare || (route?.public && route.always)) {
    frame = null;
    main = h("main", { id: "main", class: "bare", tabIndex: -1 });
    replace(app, main);
  } else {
    if (!frame || frame.owner !== store.me.id) drawFrame();
    main = frame.main;
    main.className = route?.wide ? "wide" : "";
    markNav(path, route?.branch);
    replace(main);
  }
  window.scrollTo(0, 0);

  if (!route) {
    replace(main, emptyState({ level: "h1", title: "Esta pantalla no existe", text: "Puede que el enlace esté incompleto.", actions: [linkButton("Ir a la semana", "#/semana", "primary")] }));
  } else if (route.owner && !isOwner()) {
    replace(main, emptyState({ level: "h1", title: "Solo para el dueño", text: "Los encargados los administra la cuenta principal de la empresa.", actions: [linkButton("Ir a la semana", "#/semana", "primary")] }));
  } else {
    current.view = route.mount(main, { params, signal: controller.signal }) ?? null;
  }
  if (!first) focusHeading(main);
}

function focusHeading(main) {
  const keep = document.activeElement?.closest?.(".branch-slot, .top-nav, .bottom-nav");
  if (keep) return;
  const target = main.querySelector("[data-autofocus]") ?? main.querySelector("h1") ?? main;
  if (target.tagName === "H1") target.tabIndex = -1;
  target.focus({ preventScroll: true });
}

async function boot() {
  replace(app, h("main", { class: "bare" }, skeleton(4)));
  try {
    const [config, me] = await Promise.all([
      get("/auth/config"),
      get("/auth/me", { quiet401: true }).catch((error) => { if (error instanceof ApiError && error.status === 401) return null; throw error; }),
    ]);
    store.config = config;
    if (me) await enter(me);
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
