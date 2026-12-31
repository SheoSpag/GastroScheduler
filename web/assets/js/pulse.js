// The bell: alerts of this week and the next one, worked out again after every change made in this tab.
import { get } from "./api.js";
import { alertsOf, coverAlerts, hoursAlert, mutedKinds, requestAlerts, unpublishedAlert } from "./alerts.js";
import { buildModel, fetchWeeks } from "./data.js";
import { addDays, mondayOf, today } from "./dates.js";
import { currentBranch, store } from "./store.js";

const EVERY = 5 * 60 * 1000;
/** While somebody is being looked for, their answers are asked for more often. */
const WAITING = 20 * 1000;
let controller = null;
let timer = null;
let readAt = 0;
let onChange = () => {};
/** The frame of the application, which there is only one of. */
export const onPulse = (fn) => { onChange = fn; };
const followers = new Set();
/** A screen that also wants to know, until it is left. */
export function followPulse(fn, signal) {
  followers.add(fn);
  signal.addEventListener("abort", () => followers.delete(fn));
}
const tell = () => { onChange(); for (const fn of followers) fn(); };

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
/** The shifts of this branch that somebody is being looked for. */
export const openCovers = () => (store.pulse?.branchId === store.branchId ? store.pulse.news.covers.filter((request) => request.status === "open") : []);

const yesOf = (news) => new Map((news?.covers ?? []).filter((request) => request.status === "open").flatMap((request) => request.answers.filter((item) => item.answer === "yes").map((item) => [`${request.id}/${item.employee_id}`, { request, name: item.name }])));

/** Puts together what is known: `models` of the two weeks and the news of the branch. */
function keep(branchId, data, models, news) {
  const before = store.pulse?.branchId === branchId ? yesOf(store.pulse.news) : null;
  // A branch that is still being set up has its own guide: it does not need alerts too.
  const ready = data.areas.length > 0 && data.employees.length > 0;
  const weeks = models.map((model) => ({ week: model.monday, alerts: ready ? [...(!model.isEmpty && !news.published.includes(model.monday) ? [unpublishedAlert(model.monday)] : []), ...alertsOf(model)] : [] }));
  const asked = [...coverAlerts(news.covers), ...requestAlerts(news.requests), ...hoursAlert(news.hours_waiting)];
  store.pulse = { branchId, data, models, news, weeks, asked, alerts: [...asked, ...weeks.flatMap((item) => item.alerts)], arrived: before ? [...yesOf(news)].filter(([key]) => !before.has(key)).map(([, item]) => item) : [] };
  tell();
}

function plan() {
  clearTimeout(timer);
  const looking = openCovers().length > 0;
  timer = setTimeout(looking && Date.now() - readAt < EVERY ? refreshNews : refreshPulse, looking ? WAITING : EVERY);
}

export async function refreshPulse() {
  clearTimeout(timer);
  controller?.abort();
  if (!store.me || store.me.must_change_password || !currentBranch()) { store.pulse = null; return tell(); }
  controller = new AbortController();
  const { signal } = controller;
  const { branchId, me } = store;
  const monday = mondayOf(today());
  try {
    const [data, news] = await Promise.all([fetchWeeks(branchId, monday, 2, signal), get(`/branch/${branchId}/news?week_start=${monday}`, { signal })]);
    if (store.me !== me || store.branchId !== branchId) return;
    readAt = Date.now();
    keep(branchId, data, [monday, addDays(monday, 7)].map((week) => buildModel(week, data)), news);
  } catch (error) {
    if (error.name !== "ApiError" && error.name !== "AbortError") throw error; // The bell keeps what it had.
    if (signal.aborted) return; // another one is on its way, or nobody is in
  }
  plan();
}

/** Only what other people answer: the shifts of this tab are already known. */
async function refreshNews() {
  const { branchId, me, pulse } = store;
  if (document.visibilityState !== "visible") return plan();
  if (pulse?.branchId !== branchId) return refreshPulse();
  controller?.abort();
  controller = new AbortController();
  const { signal } = controller;
  try {
    const news = await get(`/branch/${branchId}/news?week_start=${pulse.models[0].monday}`, { signal });
    if (store.me !== me || store.branchId !== branchId) return;
    keep(branchId, pulse.data, pulse.models, news);
  } catch (error) {
    if (error.name !== "ApiError" && error.name !== "AbortError") throw error;
    if (signal.aborted) return;
  }
  plan();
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
