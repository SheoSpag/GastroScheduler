// Calendar dates are plain "YYYY-MM-DD" strings. Arithmetic runs on UTC midnights, where every day lasts
// 24 hours, so neither the time zone nor daylight saving can move a date.
import { day, days, language } from "./i18n.js";

// Spanish is written here because browsers do not agree on it ("sep" or "sept"). The other languages come from the browser.
const SPANISH = {
  MONTHS: ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
  MONTHS_SHORT: ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
  DAYS: ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"],
  DAYS_SHORT: ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"],
};
const spanish = () => language() === "es";
const names = (count, first, options) => Array.from({ length: count }, (_, i) => day(first(i), options).replace(/\.$/, ""));
const { MONTHS, MONTHS_SHORT } = SPANISH;
/** From Monday to Sunday: 4 January 2027 is a Monday. */
export const DAYS = spanish() ? SPANISH.DAYS : names(7, (i) => `2027-01-${String(4 + i).padStart(2, "0")}`, { weekday: "long" });
export const DAYS_SHORT = spanish() ? SPANISH.DAYS_SHORT : names(7, (i) => `2027-01-${String(4 + i).padStart(2, "0")}`, { weekday: "short" });
export const DAY_MINUTES = 1440;
const DAY_MS = 86400000;

const pad = (n) => String(n).padStart(2, "0");

/** The same few dates are asked for thousands of times when the weeks are worked out: each one is only read once. */
function remember(work) {
  let known = new Map();
  return (text) => {
    let value = known.get(text);
    if (value === undefined) {
      if (known.size > 5000) known = new Map();
      known.set(text, value = work(text));
    }
    return value;
  };
}

const toUtc = remember((iso) => {
  const [year, month, day] = iso.split("-").map(Number);
  return Date.UTC(year, month - 1, day);
});

export function isIsoDate(text) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text ?? "")) return false;
  return fromUtc(toUtc(text)) === text;
}

function fromUtc(ms) {
  const d = new Date(ms);
  return `${String(d.getUTCFullYear()).padStart(4, "0")}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
}

let zone;
let clockFormat = null;
/** The time zone of the company: what day it is there, wherever this device is. Without it, the one of the device. */
export function setTimeZone(name) {
  try { new Intl.DateTimeFormat("en", { timeZone: name }); zone = name; } catch { zone = undefined; } // An old browser may not know it.
  clockFormat = null;
}

/** {date, minutes} of this moment on the clock of the company. */
export function now(moment = new Date()) {
  clockFormat ??= new Intl.DateTimeFormat("en-CA", { timeZone: zone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  const parts = Object.fromEntries(clockFormat.formatToParts(moment).map((part) => [part.type, part.value]));
  return { date: `${parts.year}-${parts.month}-${parts.day}`, minutes: Number(parts.hour) * 60 + Number(parts.minute) };
}
export const today = () => now().date;

/** A moment of the API, which are in UTC and without a zone, on the clock of the company. */
export const momentParts = (utc) => now(new Date(/(Z|[+-]\d{2}:\d{2})$/.test(utc) ? utc : `${utc}Z`));
/** "4 ene 2027, 18:30" */
export function momentText(utc) {
  const { date, minutes } = momentParts(utc);
  return `${numericDate(date)}, ${clock(minutes)}`;
}

export const addDays = (iso, days) => fromUtc(toUtc(iso) + days * DAY_MS);
export const diffDays = (from, to) => Math.round((toUtc(to) - toUtc(from)) / DAY_MS);
/** 0 = Monday, as in the API. */
export const weekday = (iso) => (new Date(toUtc(iso)).getUTCDay() + 6) % 7;
export const mondayOf = (iso) => addDays(iso, -weekday(iso));
export const weekDays = (monday) => Array.from({ length: 7 }, (_, i) => addDays(monday, i));

const parts = (iso) => { const [y, m, d] = iso.split("-").map(Number); return { y, m: m - 1, d }; };

/** "4 de enero" */
export const longDate = (iso) => { const { m, d } = parts(iso); return spanish() ? `${d} de ${MONTHS[m]}` : day(iso, { day: "numeric", month: "long" }); };
/** "lunes 4 de enero" */
export const fullDate = (iso) => (spanish() ? `${DAYS[weekday(iso)]} ${longDate(iso)}` : day(iso, { weekday: "long", day: "numeric", month: "long" }));
/** "lun 4 ene" */
export const shortDate = (iso) => { const { m, d } = parts(iso); return spanish() ? `${DAYS_SHORT[weekday(iso)]} ${d} ${MONTHS_SHORT[m]}` : day(iso, { weekday: "short", day: "numeric", month: "short" }).replace(",", ""); };
/** "4 ene 2027" */
export const numericDate = (iso) => { const { y, m, d } = parts(iso); return spanish() ? `${d} ${MONTHS_SHORT[m]} ${y}` : day(iso, { day: "numeric", month: "short", year: "numeric" }); };
export const dayNumber = (iso) => parts(iso).d;
export const monthShort = (iso) => (spanish() ? MONTHS_SHORT[parts(iso).m] : day(iso, { month: "short" }));

/** "28 dic al 3 ene 2027", "4 al 10 ene 2027" */
export function weekLabel(monday) {
  if (!spanish()) return days(monday, addDays(monday, 6), { day: "numeric", month: "short", year: "numeric" });
  const a = parts(monday);
  const b = parts(addDays(monday, 6));
  return `${a.d}${a.m === b.m ? "" : ` ${MONTHS_SHORT[a.m]}`} al ${b.d} ${MONTHS_SHORT[b.m]} ${b.y}`;
}

/** "28 de diciembre al 3 de enero de 2027" */
export function weekLabelLong(monday) {
  if (!spanish()) return days(monday, addDays(monday, 6), { day: "numeric", month: "long", year: "numeric" });
  const a = parts(monday);
  const b = parts(addDays(monday, 6));
  return `${a.d}${a.m === b.m ? "" : ` de ${MONTHS[a.m]}`} al ${b.d} de ${MONTHS[b.m]} de ${b.y}`;
}

/** "2027-01" of a date, the month `n` later, and "enero de 2027". */
export const monthOf = (iso) => iso.slice(0, 7);
export function addMonths(month, n) {
  const [year, number] = month.split("-").map(Number);
  const index = year * 12 + number - 1 + n;
  return `${String(Math.floor(index / 12)).padStart(4, "0")}-${pad((index % 12) + 1)}`;
}
export const monthLabel = (month) => (spanish() ? `${MONTHS[Number(month.slice(5)) - 1]} de ${month.slice(0, 4)}` : day(`${month}-01`, { month: "long", year: "numeric" }));
export const lastOfMonth = (month) => addDays(`${addMonths(month, 1)}-01`, -1);
/** The month a week counts for: the one of its Thursday. */
export const monthOfWeek = (monday) => monthOf(addDays(monday, 3));
export const firstWeekOf = (month) => mondayOf(`${month}-04`);

/** Minutes between midnight of `day` and a naive local "YYYY-MM-DDTHH:MM[:SS]". */
export function minutesFrom(day, dateTime) {
  const [date, time] = dateTime.split("T");
  return diffDays(day, date) * DAY_MINUTES + timeToMinutes(time);
}

/** Naive local datetime, `minutes` after midnight of `day`. */
export function dateTimeAt(day, minutes) {
  const days = Math.floor(minutes / DAY_MINUTES);
  return `${addDays(day, days)}T${clock(minutes)}:00`;
}

export const timeToMinutes = remember((time) => {
  const [hours, minutes] = time.split(":").map(Number);
  return hours * 60 + minutes;
});

/** "18:00" from minutes; anything past midnight wraps to the clock. */
export function clock(minutes) {
  const m = ((Math.round(minutes) % DAY_MINUTES) + DAY_MINUTES) % DAY_MINUTES;
  return `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
}
