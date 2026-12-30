// What the people of a week cost. It is worked out only here, so that every screen shows the same total.
import { DAY_MINUTES, diffDays, timeToMinutes } from "./dates.js";
import { paidHours } from "./hours.js";

export const isSalaried = (person) => person.pay_type === "salary";
/** What was typed for them, by the hour or by the month. */
export const amountOf = (person) => (isSalaried(person) ? person.monthly_salary : person.hourly_wage) ?? null;
export const weeklySalary = (person) => (person.monthly_salary * 12) / 52;
/** What one hour of theirs is worth, which is what percentages are of. Null if it cannot be known. */
export function hourBase(person) {
  if (amountOf(person) === null) return null;
  return !isSalaried(person) ? person.hourly_wage : person.monthly_hours > 0 ? person.monthly_salary / person.monthly_hours : null;
}

/** When a bonus applies, as [{day, start, end}] in minutes from Monday 00:00. The day before and the one after can also touch the week. */
function spansOf(bonus, monday) {
  const days = bonus.on_date ? [diffDays(monday, bonus.on_date)].filter((day) => day >= -1 && day <= 7) : [-1, 0, 1, 2, 3, 4, 5, 6, 7].filter((day) => bonus.week_days.includes((day + 7) % 7));
  const start = bonus.start_time ? timeToMinutes(bonus.start_time) : 0;
  const end = bonus.end_time ? timeToMinutes(bonus.end_time) : DAY_MINUTES;
  return days.map((day) => ({ day, start: day * DAY_MINUTES + start, end: day * DAY_MINUTES + (end > start ? end : end + DAY_MINUTES) }));
}

/**
 * What the bonuses add to a shift. Several at once are added up, and percentages are always of the base.
 * By the hour or in percentages, only the hours inside the bonus count; if breaks are not paid, their part is taken off evenly.
 * Those of a shift belong to the day on which it starts.
 */
function bonusOf(person, item, monday) {
  const paidShare = paidHours(item.end - item.start, person) / (item.end - item.start);
  return (person.bonuses ?? []).reduce((sum, bonus) => {
    const spans = spansOf(bonus, monday);
    if (bonus.kind === "per_shift") return sum + (spans.some((span) => span.day === item.day && span.start < item.end && item.start < span.end) ? bonus.amount : 0);
    const minutes = spans.reduce((total, span) => total + Math.max(0, Math.min(span.end, item.end) - Math.max(span.start, item.start)), 0);
    return sum + minutes * paidShare * (bonus.kind === "percent" ? ((hourBase(person) ?? 0) * bonus.amount) / 100 : bonus.amount);
  }, 0);
}

/**
 * `items`: shift → {base, bonus}, or nothing when it is not known what that person earns.
 * A salary does not change with the hours: it is shared out among the shifts of the week, and that of who has none is in `unassigned`.
 * A week without shifts is one that nobody loaded, so it costs nothing.
 */
export function costsOf(monday, placed, people) {
  const items = new Map();
  const worked = new Map();
  for (const item of placed) worked.set(item.shift.employee_id, (worked.get(item.shift.employee_id) ?? 0) + paidHours(item.end - item.start, people.get(item.shift.employee_id)));
  for (const item of placed) {
    const person = people.get(item.shift.employee_id);
    if (!person || person.gone || amountOf(person) === null) continue;
    const paid = paidHours(item.end - item.start, person);
    items.set(item.shift.id, { base: isSalaried(person) ? (weeklySalary(person) * paid) / worked.get(person.id) : paid * person.hourly_wage, bonus: bonusOf(person, item, monday) });
  }
  const unassigned = new Map(placed.length === 0 ? [] : [...people.values()]
    .filter((person) => person.is_active && !person.gone && isSalaried(person) && amountOf(person) !== null && !worked.has(person.id)).map((person) => [person.id, weeklySalary(person)]));
  return { items, unassigned };
}
