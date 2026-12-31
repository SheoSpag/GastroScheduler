import { describe } from "./errors.js";
import { forgetRecent } from "./recent.js";

export class ApiError extends Error {
  constructor(status, body, retryAfter) {
    const info = describe(status, body, retryAfter);
    super(info.message);
    this.name = "ApiError";
    this.status = status;
    this.fields = info.fields;
    this.details = info.details;
    this.code = info.code;
  }
}

/** Somebody else deleted or changed it: what is on screen is old. */
export const isStale = (error) => error.status === 404 || /^Someone else has just changed this|^The request was already answered|^This shift no longer needs to be covered/.test(error.code);

export const isAbort = (error) => error?.name === "AbortError";

const listeners = { unauthorized: () => {}, passwordChange: () => {}, changed: () => {}, written: () => {} };
export const onSessionProblem = (handlers) => Object.assign(listeners, handlers);

/**
 * JSON request with the session cookie. `quiet401` is for the login itself, where a 401 is an answer
 * about the credentials and not a lost session. `silent`: it writes nothing that other screens show.
 */
export async function request(method, path, { body, signal, quiet401 = false, silent = false } = {}) {
  const headers = { Accept: "application/json" };
  const writes = method !== "GET";
  if (writes) headers["X-Requested-With"] = "GastroScheduler";
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const changes = writes && !silent;
  if (changes) { forgetRecent(); window.gsFirst?.stop(); }
  let response;
  let data = null;
  try {
    const early = !writes && window.gsFirst?.take(path);
    response = early ? await early.catch(() => null) : null;
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
    response ??= await fetch(path, { method, headers, signal, credentials: "same-origin", cache: "no-store", body: body === undefined ? undefined : JSON.stringify(body) });
    const text = response.status === 204 ? "" : await response.text();
    if (text) {
      try { data = JSON.parse(text); } catch { data = undefined; }
    }
  } catch (error) {
    if (isAbort(error)) throw error;
    throw new ApiError(0, null);
  } finally {
    if (changes) forgetRecent(); // what was read meanwhile may be from before the change
  }

  if (response.ok) {
    if (changes && !path.startsWith("/auth/")) listeners.written();
    // Half an answer, or the page of a network that asks to sign in first: it is not what was asked for.
    if (data === undefined) throw new ApiError(0, null);
    return data;
  }
  const error = new ApiError(response.status, data ?? null, response.headers.get("Retry-After"));
  if (response.status === 401 && !quiet401) listeners.unauthorized();
  if (response.status === 403 && error.code === "You must change your password first") listeners.passwordChange();
  // The branch was deleted, the manager was moved, or another tab entered with another account.
  if (error.code === "Branch not found" || error.code === "You do not have permission to do this") listeners.changed();
  throw error;
}

export const get = (path, options) => request("GET", path, options);
export const post = (path, body, options) => request("POST", path, { ...options, body });
export const patch = (path, body, options) => request("PATCH", path, { ...options, body });
export const put = (path, body, options) => request("PUT", path, { ...options, body });
export const del = (path, options) => request("DELETE", path, options);

const PAGE = 500;

/** Reads a whole list whatever its page limit is; also works with endpoints that do not paginate. */
export async function listAll(path, options) {
  const byId = new Map();
  for (let skip = 0; ; skip += PAGE) {
    const page = (await get(`${path}${path.includes("?") ? "&" : "?"}skip=${skip}&limit=${PAGE}`, options)) ?? [];
    const before = byId.size;
    for (const item of page) byId.set(item.id, item);
    if (page.length !== PAGE || byId.size === before) return [...byId.values()];
  }
}
