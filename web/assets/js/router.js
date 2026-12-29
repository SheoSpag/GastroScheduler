// Hash routing: "#/semana?sucursal=3&semana=2027-01-04".
export function parseHash(hash = location.hash) {
  const [path, query = ""] = hash.replace(/^#/, "").split("?");
  return { path: path.replace(/\/+$/, "") || "/", params: Object.fromEntries(new URLSearchParams(query)) };
}

export function link(path, params = {}) {
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== null && value !== undefined && value !== "")).toString();
  return `#${path}${query ? `?${query}` : ""}`;
}

let route = () => {};
let viewGuard = null;
let dialogGuard = () => null;
let accepted = "";
// Every history entry carries its position, so that a cancelled Back returns exactly where it was.
let position = 0;
let restoring = false;
let asking = false;

/** A view with unsaved changes registers a function that resolves to true if it can be left. */
export const setLeaveGuard = (fn) => { viewGuard = fn; };
/** `fn` returns null when no dialog minds, or a function like the ones of `setLeaveGuard`. */
export const setDialogGuard = (fn) => { dialogGuard = fn; };

export function navigate(path, params) {
  const hash = link(path, params);
  if (location.hash === hash) accept();
  else location.hash = hash;
}

/** Changes the address without leaving the current view. */
export function rewrite(path, params, { push = false } = {}) {
  const hash = link(path, params);
  if (hash === location.hash) return;
  if (push) position += 1;
  history[push ? "pushState" : "replaceState"]({ position }, "", hash);
  accepted = hash;
}

/** Whether leaving now would lose something that is being written or saved. */
export const hasUnsavedWork = () => Boolean(viewGuard || dialogGuard());

function blocker() {
  const checks = [dialogGuard(), viewGuard].filter(Boolean);
  if (checks.length === 0) return null;
  return async () => {
    for (const check of checks) if (!(await check())) return false;
    return true;
  };
}

function accept() {
  const known = history.state?.position;
  position = typeof known === "number" ? known : position + 1;
  history.replaceState({ position }, "", location.hash);
  viewGuard = null;
  accepted = location.hash;
  route(parseHash());
}

async function onHashChange() {
  if (restoring) { restoring = false; return; }
  const mayLeave = location.hash === accepted ? null : blocker();
  if (!mayLeave) return accept();

  // First back to the entry that is still on screen, then ask.
  const wanted = location.hash;
  const known = history.state?.position;
  const steps = typeof known === "number" ? known - position : null;
  restoring = true;
  history.go(steps === null ? -1 : -steps);
  if (asking) return;
  asking = true;
  const left = await mayLeave().finally(() => { asking = false; });
  if (!left) return;
  viewGuard = null;
  if (steps === null) location.hash = wanted;
  else history.go(steps);
}

export function startRouter(onRoute) {
  route = onRoute;
  window.addEventListener("hashchange", onHashChange);
  // Two entries in a row can have the same address: then there is no hashchange, but the position is another one.
  window.addEventListener("popstate", () => { if (location.hash === accepted) position = history.state?.position ?? position; });
  window.addEventListener("beforeunload", (event) => { if (hasUnsavedWork()) event.preventDefault(); });
  accept();
}
