// The bell: alerts of this week and the next one, worked out again after every change made in this tab.
import { get } from "./api.js";
import { alertsOf, mutedKinds, requestAlerts, unpublishedAlert } from "./alerts.js";
import { buildModel, fetchWeeks } from "./data.js";
import { addDays, mondayOf, today } from "./dates.js";
import { currentBranch, store } from "./store.js";

const EVERY = 5 * 60 * 1000;
let controller = null;
let timer = null;
let onChange = () => {};
export const onPulse = (fn) => { onChange = fn; };

const seenKey = () => `gs-alerts-seen-${store.me?.id}-${store.branchId}`;
function seen() {
  try { return new Set(JSON.parse(localStorage.getItem(seenKey()) ?? "[]")); } catch { return new Set(); }
}

export function visibleAlerts() {
  if (store.pulse?.branchId !== store.branchId) return [];
  const muted = mutedKinds();
  const known = new Set();
  return store.pulse.alerts.filter((alert) => !muted.has(alert.kind) && !known.has(alert.id) && known.add(alert.id));
}
export const unseenCount = () => { const old = seen(); return visibleAlerts().filter((alert) => !old.has(alert.id)).length; };
export function markSeen() {
  try { localStorage.setItem(seenKey(), JSON.stringify(visibleAlerts().map((alert) => alert.id))); } catch { /* private mode */ }
  onChange();
}

export async function refreshPulse() {
  clearTimeout(timer);
  controller?.abort();
  if (!store.me || store.me.must_change_password || !currentBranch()) { store.pulse = null; return onChange(); }
  controller = new AbortController();
  const { branchId, me } = store;
  const monday = mondayOf(today());
  try {
    const { signal } = controller;
    const mondays = [monday, addDays(monday, 7)];
    const [data, requests, ...versions] = await Promise.all([
      fetchWeeks(branchId, monday, 2, signal), get(`/branch/${branchId}/requests?status=pending`, { signal }), ...mondays.map((week) => get(`/branch/${branchId}/schedule/${week}/versions`, { signal })),
    ]);
    if (store.me !== me || store.branchId !== branchId) return;
    // A branch that is still being set up has its own guide: it does not need alerts too.
    const ready = data.areas.length > 0 && data.employees.length > 0;
    const weeks = mondays.map((week, i) => {
      const model = buildModel(week, data);
      return { week, alerts: ready ? [...(!model.isEmpty && versions[i].length === 0 ? [unpublishedAlert(week)] : []), ...alertsOf(model)] : [] };
    });
    const asked = requestAlerts(requests);
    store.pulse = { branchId, data, weeks, asked, alerts: [...asked, ...weeks.flatMap((item) => item.alerts)] };
    onChange();
  } catch (error) {
    if (error.name !== "ApiError" && error.name !== "AbortError") throw error; // The bell keeps what it had.
  }
  timer = setTimeout(refreshPulse, EVERY);
}

/** Several writes in a row, such as blocking a fortnight, count as one. */
export function pulseSoon() {
  clearTimeout(timer);
  timer = setTimeout(refreshPulse, 900);
}
export function stopPulse() {
  clearTimeout(timer);
  controller?.abort();
}
