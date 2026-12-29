const hoursFormat = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 1 });
const moneyFormat = new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS" });
const moneyRound = new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", maximumFractionDigits: 0 });
const decimalInput = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 2, useGrouping: false });

export const num = (value) => hoursFormat.format(value);
export const hours = (value) => `${hoursFormat.format(value)} h`;
export const money = (value) => (Number.isInteger(value) ? moneyRound : moneyFormat).format(value);
export const moneyWhole = (value) => moneyRound.format(value);
export const decimalForInput = (value) => (value === null || value === undefined ? "" : decimalInput.format(value));
export const plural = (n, one, many) => `${hoursFormat.format(n)} ${n === 1 ? one : many}`;

/** Reads "3.500,50", "3500,5", "3500.50" or "3.500". Returns NaN if it is not a number. */
export function parseDecimal(text) {
  const clean = text.replace(/[\s$]/g, "");
  if (!/^\d[\d.,]*$/.test(clean)) return NaN;
  if (clean.includes(",")) return /^[\d.]+,\d*$/.test(clean) ? Number(clean.replaceAll(".", "").replace(",", ".")) : NaN;
  if (/^\d{1,3}(\.\d{3})+$/.test(clean)) return Number(clean.replaceAll(".", ""));
  return Number(clean);
}

export function list(items) {
  if (items.length < 2) return items.join("");
  return `${items.slice(0, -1).join(", ")} y ${items.at(-1)}`;
}

export const byName = (a, b) => a.name.localeCompare(b.name, "es", { sensitivity: "base", numeric: true });

/** For searching: no accents, no case. */
export const fold = (text) => text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
export const sentence = (text) => text.charAt(0).toUpperCase() + text.slice(1);
