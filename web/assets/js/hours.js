// Mirror of app/utils/shift_rules.py: when each area is open, plus the staff it has at every moment.
import { DAY_MINUTES, minutesFrom, timeToMinutes } from "./dates.js";

export const MAX_SHIFT_MINUTES = 480;
export const MIN_REST_MINUTES = 660;

/** Minutes from midnight, or null when equal times mean "no restriction". Closing earlier is the next day. */
export function span(opening, closing) {
  const start = timeToMinutes(opening);
  const end = timeToMinutes(closing);
  if (start === end) return null;
  return [start, end > start ? end : end + DAY_MINUTES];
}

export function merge(intervals) {
  const merged = [];
  for (const [start, end] of [...intervals].sort((a, b) => a[0] - b[0] || a[1] - b[1])) {
    const last = merged.at(-1);
    if (last && start <= last[1]) last[1] = Math.max(end, last[1]);
    else merged.push([start, end]);
  }
  return merged;
}

/** [{day, start, end}] in minutes from midnight of day 0; `day` is the opening day the interval belongs to. */
export function openIntervals(area, settings, days, firstWeekday = 0) {
  const byWeekday = new Map(settings.map((item) => [item.week_day, item]));
  const settingsOf = (day) => byWeekday.get((((firstWeekday + day) % 7) + 7) % 7);
  const closed = (day) => Boolean(settingsOf(day)?.is_closed);
  const branchSpan = (day) => { const s = settingsOf(day); return s && !s.is_closed ? span(s.opening, s.closing) : null; };
  const absolute = (day, [start, end]) => [day * DAY_MINUTES + start, day * DAY_MINUTES + end];
  const allDay = [0, DAY_MINUTES];
  const own = span(area.opening_time, area.closing_time);
  const result = [];

  if (!own) {
    for (const day of days) {
      if (closed(day)) continue;
      const [start, end] = absolute(day, branchSpan(day) ?? allDay);
      const next = closed(day + 1) ? Infinity : absolute(day + 1, branchSpan(day + 1) ?? allDay)[0];
      result.push({ day, start, end: Math.min(end, next) });
    }
    return result;
  }

  const branch = merge(Array.from({ length: days.at(-1) - days[0] + 5 }, (_, i) => days[0] - 1 + i).filter(branchSpan).map((day) => absolute(day, branchSpan(day))));
  for (const day of days) {
    if (closed(day)) continue;
    const [start, end] = absolute(day, own);
    if (!branchSpan(day)) { result.push({ day, start, end }); continue; }
    for (const [from, to] of branch) if (Math.max(start, from) < Math.min(end, to)) result.push({ day, start: Math.max(start, from), end: Math.min(end, to) });
  }
  return result;
}

/** Staff of an area along one opening: consecutive {start, end, count} segments. */
export function staffing(interval, shifts) {
  const cuts = new Set([interval.start, interval.end]);
  for (const shift of shifts) for (const at of [shift.start, shift.end]) if (at > interval.start && at < interval.end) cuts.add(at);
  const points = [...cuts].sort((a, b) => a - b);
  const segments = [];
  for (let i = 0; i < points.length - 1; i++) {
    const [start, end] = [points[i], points[i + 1]];
    const count = shifts.filter((shift) => shift.start <= start && shift.end >= end).length;
    if (segments.at(-1)?.count === count) segments.at(-1).end = end;
    else segments.push({ start, end, count });
  }
  return segments;
}

/**
 * Everything the week screen measures, in minutes from Monday 00:00.
 * `shifts` includes the Sunday before and the Monday after, which can overlap this week.
 */
export function analyseWeek(monday, { areas, roles, settings, shifts }) {
  const areaOfRole = new Map(roles.map((role) => [role.id, role.area_id]));
  const placed = shifts.map((shift) => ({
    shift,
    areaId: areaOfRole.get(shift.role_id) ?? null,
    start: minutesFrom(monday, shift.start_date_time),
    end: minutesFrom(monday, shift.end_date_time),
    day: Math.floor(minutesFrom(monday, `${shift.date}T00:00`) / DAY_MINUTES),
  }));
  const week = placed.filter((item) => item.day >= 0 && item.day < 7);

  const coverage = new Map();
  let missingHours = 0;
  let first = Infinity;
  let last = -Infinity;
  for (const area of areas) {
    const own = placed.filter((item) => item.areaId === area.id);
    const days = Array.from({ length: 7 }, () => ({ segments: [], missing: 0, required: 0, over: false, open: false }));
    for (const interval of openIntervals(area, settings, [0, 1, 2, 3, 4, 5, 6])) {
      const cell = days[interval.day];
      cell.open = true;
      for (const segment of staffing(interval, own)) {
        cell.segments.push(segment);
        cell.required += (area.minimum_staff * (segment.end - segment.start)) / 60;
        cell.missing += (Math.max(0, area.minimum_staff - segment.count) * (segment.end - segment.start)) / 60;
        if (segment.count > area.maximum_staff) cell.over = true;
      }
      first = Math.min(first, interval.start - interval.day * DAY_MINUTES);
      last = Math.max(last, interval.end - interval.day * DAY_MINUTES);
    }
    missingHours += days.reduce((sum, cell) => sum + cell.missing, 0);
    coverage.set(area.id, days);
  }
  for (const item of week) {
    first = Math.min(first, item.start - item.day * DAY_MINUTES);
    last = Math.max(last, item.end - item.day * DAY_MINUTES);
  }
  const axis = Number.isFinite(first) ? { start: Math.floor(first / 60) * 60, end: Math.ceil(last / 60) * 60 } : { start: 480, end: DAY_MINUTES };
  return { placed: week, around: placed, coverage, missingHours, axis };
}

/** Same rounding as the backend: whole minutes per week. */
export const weeklyHours = (monthly) => Math.floor((monthly * 60 * 12) / 52) / 60;
