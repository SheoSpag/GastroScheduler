import { language, listOf, locale, number, t } from "./i18n.js";

const collator = new Intl.Collator(language(), { sensitivity: "base", numeric: true });

let currencyNow = null;
let moneyFormat;
let moneyRound;
let moneyCompact;
/** The one of the company. Amounts are never converted: this only says which money they are in. */
export let currencySign = "€";
export function setCurrency(currency) {
  if (currency === currencyNow) return;
  currencyNow = currency;
  const format = (options) => new Intl.NumberFormat(locale(), { style: "currency", currency, currencyDisplay: "narrowSymbol", ...options });
  moneyFormat = format();
  moneyRound = format({ maximumFractionDigits: 0 });
  moneyCompact = format({ notation: "compact", maximumFractionDigits: 1 });
  currencySign = moneyRound.formatToParts(0).find((part) => part.type === "currency").value;
}
setCurrency("EUR");

export const num = (value) => number(value);
export const hours = (value) => t("{n} h", { n: number(value) });
/** Minutes as "7 h 30 min", for what was really worked. */
export function duration(minutes) {
  const whole = Math.floor(minutes / 60);
  const rest = Math.round(minutes % 60);
  return whole === 0 ? t("{n} min", { n: rest }) : rest === 0 ? t("{n} h", { n: whole }) : t("{n} h {rest} min", { n: whole, rest });
}
export const money = (value) => (Number.isInteger(value) ? moneyRound : moneyFormat).format(value);
/** For small amounts that are the result of a division. */
export const moneyCents = (value) => money(Math.round(value * 100) / 100);
export const moneyWhole = (value) => moneyRound.format(value);
export const decimalForInput = (value) => (value === null || value === undefined ? "" : number(value, { maximumFractionDigits: 2, useGrouping: false }));
/** Rounded down: 99,6 % covered is not "100 %". */
export const percent = (value) => number(Math.floor(value * 100 + 1e-9) / 100, { style: "percent" });
/** "$ 1,2 M", "$ 350 mil": for the axis of a chart. Browsers write the thousands of Spanish as "350.000". */
export function moneyShort(value) {
  if (value < 1e4) return moneyRound.format(value);
  if (language() !== "es") return moneyCompact.format(value);
  return `${currencySign} ${value >= 1e6 ? `${number(value / 1e6)} M` : `${number(Math.round(value / 1e3))} mil`}`;
}

/** Reads "3.500,50", "3500,5", "3500.50" or "3.500", and "3,500.50" in English. Returns NaN if it is not a number. */
export function parseDecimal(text) {
  let clean = text.replace(/[\s$€£₺]/g, "");
  if (!/^\d[\d.,]*$/.test(clean)) return NaN;
  if (language() === "en") {
    if (/^\d{1,3}(,\d{3})+(\.\d*)?$/.test(clean) || (/^\d+\.\d*$/.test(clean))) return Number(clean.replaceAll(",", ""));
  }
  if (clean.includes(",")) return /^[\d.]+,\d*$/.test(clean) ? Number(clean.replaceAll(".", "").replace(",", ".")) : NaN;
  if (/^\d{1,3}(\.\d{3})+$/.test(clean)) clean = clean.replaceAll(".", "");
  return /^\d+(\.\d*)?$/.test(clean) ? Number(clean) : NaN;
}

export const list = listOf;

export const compareText = (a, b) => collator.compare(String(a ?? ""), String(b ?? ""));
export const byName = (a, b) => compareText(a.name, b.name);

/** For searching: no accents, no case. */
export const fold = (text) => text.normalize("NFD").replace(/\p{Diacritic}/gu, "").replaceAll("ı", "i").toLowerCase();
export const sentence = (text) => text.charAt(0).toLocaleUpperCase(language()) + text.slice(1);
