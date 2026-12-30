// How many people an area needs in each half hour of the week, which is easier to edit than its list of peaks.
import { DAY_MINUTES, clock } from "./dates.js";
import { openIntervals, peaksOf } from "./hours.js";

export const SLOT = 30;
const DAY_SLOTS = DAY_MINUTES / SLOT;
const WEEK_SLOTS = 7 * DAY_SLOTS;
const WEEK = [0, 1, 2, 3, 4, 5, 6];
/** What the server accepts for one area. */
export const MAX_PEAKS = 200;

/** The place in the week of a moment of any week: Sunday night goes on in the first slots. */
const wrap = (slot) => ((slot % WEEK_SLOTS) + WEEK_SLOTS) % WEEK_SLOTS;

/** The 336 half hours of the week, from Monday 00:00. */
export function staffOf(area) {
  const peaks = peaksOf(area);
  return Array.from({ length: WEEK_SLOTS }, (_, slot) => {
    const busy = peaks.filter((peak) => peak.start < (slot + 1) * SLOT && slot * SLOT < peak.end).map((peak) => peak.staff);
    return busy.length > 0 ? Math.max(...busy) : area.minimum_staff;
  });
}

/** The other way round: every stretch with another number than the minimum is a peak, on the day it starts. */
export function peaksFrom(staff, minimum) {
  const first = staff.findIndex((count, slot) => count !== staff[wrap(slot - 1)]);
  const peaks = [];
  const add = (start, end, count) => peaks.push({ week_day: Math.floor(wrap(start) / DAY_SLOTS), start_time: `${clock(start * SLOT)}:00`, end_time: `${clock(end * SLOT)}:00`, minimum_staff: count });
  for (let start = Math.max(0, first), last = start + WEEK_SLOTS; start < last;) {
    const count = staff[wrap(start)];
    let end = start + 1;
    while (end < last && staff[wrap(end)] === count) end += 1;
    if (count !== minimum) {
      // A peak lasts less than a day, so a longer stretch is written as halves of days.
      const half = DAY_SLOTS / 2;
      if (end - start < DAY_SLOTS) add(start, end, count);
      else for (let from = start, to; from < end; from = to) { to = Math.min(end, (Math.floor(from / half) + 1) * half); add(from, to, count); }
    }
    start = end;
  }
  return peaks.sort((a, b) => a.week_day - b.week_day || a.start_time.localeCompare(b.start_time));
}

/** When it opens, by day: [{start, end}] in minutes from Monday 00:00. */
export function openingsByDay(area, settings) {
  const intervals = openIntervals(area, settings, WEEK);
  return WEEK.map((day) => intervals.filter((item) => item.day === day));
}

/** The slots that an opening touches. */
export function slotsOf({ start, end }) {
  const from = Math.floor(start / SLOT);
  return Array.from({ length: Math.ceil(end / SLOT) - from }, (_, i) => from + i);
}

export const valueAt = (staff, slot) => staff[wrap(slot)];
export const setAt = (staff, slot, count) => { staff[wrap(slot)] = count; };

/** Hours of work that a day needs. */
export const hoursOfDay = (staff, openings) => openings.reduce((sum, opening) => sum + slotsOf(opening).reduce((total, slot) => total + (valueAt(staff, slot) * (Math.min(opening.end, (slot + 1) * SLOT) - Math.max(opening.start, slot * SLOT))) / 60, 0), 0);

/**
 * The columns of a day for some areas, [{start, end}] in slots: hours, or half hours if some number changes at half past.
 * `days`: [{staff, openings}] of each area.
 */
export function columnsOf(days) {
  const open = days.flatMap(({ openings }) => openings.flatMap(slotsOf));
  if (open.length === 0) return [];
  const changes = days.some(({ staff, openings }) => openings.some((opening) => slotsOf(opening).some((slot, i, all) => slot % 2 === 1 && i > 0 && valueAt(staff, slot) !== valueAt(staff, all[i - 1]))));
  const size = changes ? 1 : 2;
  const columns = [];
  for (let start = Math.floor(Math.min(...open) / size) * size; start <= Math.max(...open); start += size) columns.push({ start, end: start + size });
  return columns;
}
