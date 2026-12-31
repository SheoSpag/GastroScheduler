// The currencies that the server accepts and the time zones that this browser knows.
import { t } from "./i18n.js";
export const CURRENCIES = [
  ["EUR", t("Euro (€)")], ["CHF", t("Franco suizo (CHF)")], ["ARS", t("Peso argentino ($)")], ["CLP", t("Peso chileno ($)")], ["COP", t("Peso colombiano ($)")], ["MXN", t("Peso mexicano ($)")],
  ["UYU", t("Peso uruguayo ($)")], ["PEN", t("Sol peruano (S/)")], ["GBP", t("Libra esterlina (£)")], ["USD", t("Dólar estadounidense (US$)")],
].map(([value, label]) => ({ value, label }));

const USUAL = [[/^America\/(Argentina|Buenos_Aires)/, "ARS"], [/^America\/Santiago/, "CLP"], [/^America\/Bogota/, "COP"], [/^America\/(Mexico|Monterrey|Tijuana|Cancun|Merida)/, "MXN"], [/^America\/Montevideo/, "UYU"], [/^America\/Lima/, "PEN"], [/^Europe\/Zurich/, "CHF"], [/^Europe\/London/, "GBP"], [/^America\/(New_York|Chicago|Denver|Los_Angeles|Phoenix)/, "USD"]];
export const usualCurrency = (zone) => USUAL.find(([pattern]) => pattern.test(zone ?? ""))?.[1] ?? "EUR";

/** Every time zone, with `current` first even if this browser does not list it. */
export function timeZones(current) {
  const known = Intl.supportedValuesOf?.("timeZone") ?? [];
  return [...new Set([current, ...known])].map((value) => ({ value, label: value.replaceAll("_", " ") }));
}
