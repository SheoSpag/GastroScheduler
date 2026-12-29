const hoursFormat = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 1 });
let moneyFormat;
let moneyRound;
/** The one of the company. Amounts are never converted: this only says which money they are in. */
export let currencySign = "€";
export function setCurrency(currency) {
  const format = (options) => new Intl.NumberFormat("es-AR", { style: "currency", currency, currencyDisplay: "narrowSymbol", ...options });
  moneyFormat = format();
  moneyRound = format({ maximumFractionDigits: 0 });
  currencySign = moneyRound.formatToParts(0).find((part) => part.type === "currency").value;
}
setCurrency("EUR");
const decimalInput = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 2, useGrouping: false });

export const num = (value) => hoursFormat.format(value);
export const hours = (value) => `${hoursFormat.format(value)} h`;
export const money = (value) => (Number.isInteger(value) ? moneyRound : moneyFormat).format(value);
/** For small amounts that are the result of a division. */
export const moneyCents = (value) => money(Math.round(value * 100) / 100);
export const moneyWhole = (value) => moneyRound.format(value);
export const decimalForInput = (value) => (value === null || value === undefined ? "" : decimalInput.format(value));
/** Rounded down: 99,6 % covered is not "100 %". */
export const percent = (value) => `${Math.floor(value * 100 + 1e-9)} %`;
/** "$ 1,2 M", "$ 350 mil": for the axis of a chart. */
export const moneyShort = (value) => (value >= 1e6 ? `${currencySign} ${hoursFormat.format(value / 1e6)} M` : value >= 1e4 ? `${currencySign} ${hoursFormat.format(Math.round(value / 1e3))} mil` : moneyRound.format(value));
export const plural = (n, one, many) => `${hoursFormat.format(n)} ${n === 1 ? one : many}`;

/** Reads "3.500,50", "3500,5", "3500.50" or "3.500". Returns NaN if it is not a number. */
export function parseDecimal(text) {
  const clean = text.replace(/[\s$€£]/g, "");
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
