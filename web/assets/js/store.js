import { setTimeZone, today } from "./dates.js";
import { setCurrency } from "./format.js";
import { forgetRecent } from "./recent.js";

// Session state shared by the views. It is emptied on logout so that nothing survives a change of account.
export const store = {
  config: { signup_enabled: false, email_verification: false },
  me: null,
  branches: [],
  branchId: null,
  /** Form text rescued when the session ended in the middle of saving. */
  drafts: new Map(),
  draftsOwner: null,
  /** Week on screen, {monday, day}: going to another section and back returns to it. */
  week: null,
  /** Weekly generations: `${branchId}/${monday}` -> {state, ...}. They survive moving to another screen. */
  generations: new Map(),
  /** What the bell and the search know about the branch: {branchId, data, alerts}. */
  pulse: null,
};

export const isOwner = () => store.me?.role === "owner";
export const isEmployee = () => store.me?.role === "employee";
/** The subscription ended: everything can be seen and downloaded, but the server accepts no changes. */
export const isReadOnly = () => { const settings = store.me?.settings; return Boolean(settings && settings.subscription !== "none" && settings.paid_until && settings.paid_until < today()); };
export const currentBranch = () => store.branches.find((branch) => branch.id === store.branchId) ?? null;

const key = () => `gs-branch-${store.me?.id}`;

export function selectBranch(id) {
  store.branchId = id;
  try { localStorage.setItem(key(), String(id)); } catch { /* private mode */ }
}

export function setBranches(branches) {
  store.branches = branches;
  if (currentBranch()) return;
  let saved = null;
  try { saved = Number(localStorage.getItem(key())); } catch { /* private mode */ }
  store.branchId = (branches.find((branch) => branch.id === saved) ?? branches[0])?.id ?? null;
}

export function clearSession() {
  forgetRecent();
  window.gsFirst?.forget();
  store.draftsOwner = store.me?.id ?? store.draftsOwner;
  store.me = null;
  store.branches = [];
  store.branchId = null;
  store.week = null;
  store.pulse = null;
  store.generations.clear();
  // Which alerts were seen names people by their number and says something of their hours.
  try { for (const name of Object.keys(localStorage)) if (name.startsWith("gs-alerts-seen-")) localStorage.removeItem(name); } catch { /* private mode */ }
}

/** Elements with typed text that must survive the end of the session, each with the function that saves it. */
const rescuers = new WeakMap();
export function rescueWith(element, save) {
  element.dataset.rescue = "";
  rescuers.set(element, save);
}
export function rescueDrafts() {
  for (const element of document.querySelectorAll("[data-rescue]")) rescuers.get(element)?.();
}

export function startSession(me) {
  if (store.me?.id !== me.id) forgetRecent();
  if (store.draftsOwner !== null && store.draftsOwner !== me.id) store.drafts.clear();
  store.me = me;
  setTimeZone(me.time_zone);
  setCurrency(me.settings?.currency ?? "EUR");
}

/** After changing the settings of the company in this tab. */
export function updateSettings(settings) {
  startSession({ ...store.me, settings, time_zone: settings.time_zone });
}
