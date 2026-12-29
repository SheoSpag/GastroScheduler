// The currencies that the server accepts and the time zones that this browser knows.
export const CURRENCIES = [
  ["EUR", "Euro (€)"], ["CHF", "Franco suizo (CHF)"], ["ARS", "Peso argentino ($)"], ["CLP", "Peso chileno ($)"], ["COP", "Peso colombiano ($)"], ["MXN", "Peso mexicano ($)"],
  ["UYU", "Peso uruguayo ($)"], ["PEN", "Sol peruano (S/)"], ["GBP", "Libra esterlina (£)"], ["USD", "Dólar estadounidense (US$)"],
].map(([value, label]) => ({ value, label }));

const USUAL = [[/^America\/(Argentina|Buenos_Aires)/, "ARS"], [/^America\/Santiago/, "CLP"], [/^America\/Bogota/, "COP"], [/^America\/(Mexico|Monterrey|Tijuana|Cancun|Merida)/, "MXN"], [/^America\/Montevideo/, "UYU"], [/^America\/Lima/, "PEN"], [/^Europe\/Zurich/, "CHF"], [/^Europe\/London/, "GBP"], [/^America\/(New_York|Chicago|Denver|Los_Angeles|Phoenix)/, "USD"]];
export const usualCurrency = (zone) => USUAL.find(([pattern]) => pattern.test(zone ?? ""))?.[1] ?? "EUR";

/** Every time zone, with `current` first even if this browser does not list it. */
export function timeZones(current) {
  const known = Intl.supportedValuesOf?.("timeZone") ?? [];
  return [...new Set([current, ...known])].map((value) => ({ value, label: value.replaceAll("_", " ") }));
}
