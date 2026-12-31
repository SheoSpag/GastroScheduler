// Every text of the application, in the language of the reader. The Spanish text is the key, so a screen reads like
// any other one and a text without translation still says something. The others are in lang/, one file each, and only
// the one that is needed is loaded.
// The language does not change while the page is open: choosing another one opens it again. This way a text can be
// kept in a constant. tests/test_interface.py checks that nothing is left without translation.
const KEY = "gs-lang";
const CHOSEN = "gs-lang-chosen";
export const LANGUAGES = [["es", "Español"], ["de", "Deutsch"], ["en", "English"], ["tr", "Türkçe"], ["it", "Italiano"]];
/** How each one writes numbers and dates. */
const LOCALES = { es: "es-AR", de: "de-DE", en: "en-GB", tr: "tr-TR", it: "it-IT" };
const known = (code) => LANGUAGES.some(([one]) => one === code);

function first() {
  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch { /* private mode */ }
  if (known(saved)) return saved;
  return (navigator.languages ?? []).map((name) => name.slice(0, 2)).find(known) ?? "en"; // whoever reads none of these may read English
}

let lang = first();
let texts = {};
let missing = null; // the language whose file did not arrive
export const language = () => lang;
export const locale = () => LOCALES[lang];

/** Before anything else is loaded. Without its file, the application still works in Spanish. */
export async function loadLanguage() {
  if (lang !== "es") {
    try { texts = (await import(`./lang/${lang}.js`)).default; } catch { missing = lang; lang = "es"; }
  }
  document.documentElement.lang = lang === "es" ? "es-AR" : lang;
}

/**
 * Opens the page again in that language, unless it is already the one. It answers whether the page is going away: then
 * nothing else should be done. `chosen`: somebody has just asked for it here, so it counts more than the one of the account.
 * `own`: it is only the one of the account. If its file did not arrive, opening the page again and again would not help.
 */
export function useLanguage(code, { chosen = false, own = false } = {}) {
  if (!known(code) || (own && code === missing)) return false;
  try {
    if (chosen) sessionStorage.setItem(CHOSEN, code);
    if (code === lang) return false;
    localStorage.setItem(KEY, code);
    if (localStorage.getItem(KEY) !== code) return false;
  } catch { return false; } // private mode: it cannot be remembered, and opening it again would never end
  location.reload();
  return true;
}

export const hasChosen = () => { try { return known(sessionStorage.getItem(CHOSEN)); } catch { return false; } };
/** The one that was chosen before getting in, only once. */
export function takeChosen() {
  try {
    const code = sessionStorage.getItem(CHOSEN);
    sessionStorage.removeItem(CHOSEN);
    return known(code) ? code : null;
  } catch { return null; }
}

/** "8 Std." at the end of a sentence already has its full stop. */
const fill = (text, values) => text.replace(/\{(\w+)\}(\.(?!\.))?/g, (_, name, stop = "") => {
  const value = values[name] ?? "";
  return stop && lang === "de" && String(value).endsWith(".") ? value : `${value}${stop}`;
});

export const t = (text, values = {}) => fill(texts[text] ?? text, values);
/** One text for one and another for the rest, zero included. {n} is the number. */
export const tn = (n, one, many, values = {}) => t(n === 1 ? one : many, { n: number(n), ...values });
/** A name inside a sentence: German keeps its capital letters. */
export const inside = (text) => (lang === "de" ? text : text.charAt(0).toLocaleLowerCase(lang) + text.slice(1));

const formats = new Map();
function format(kind, options) {
  const key = kind.name + JSON.stringify(options);
  if (!formats.has(key)) formats.set(key, new kind(locale(), options));
  return formats.get(key);
}
/** A "YYYY-MM-DD" as the reader writes it. `options` are those of Intl.DateTimeFormat. */
export const day = (iso, options = { weekday: "long", day: "numeric", month: "long" }) => format(Intl.DateTimeFormat, { ...options, timeZone: "UTC" }).format(new Date(`${iso}T00:00:00Z`));
export const days = (from, to, options) => format(Intl.DateTimeFormat, { ...options, timeZone: "UTC" }).formatRange(new Date(`${from}T00:00:00Z`), new Date(`${to}T00:00:00Z`)).replace(/(^|[^\d.:])0(\d)(?=\D)/g, "$1$2");
export const shortDay = (iso) => day(iso, { weekday: "short", day: "numeric", month: "numeric" }).replace(",", "").replace("-", "/"); // in a list, one comma is enough; Argentina: "dom 10-1"
export const number = (value, options = { maximumFractionDigits: 1 }) => format(Intl.NumberFormat, options).format(value);
export const listOf = (items) => (lang === "es" ? (items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} y ${items.at(-1)}`) : format(Intl.ListFormat, { type: "conjunction" }).format(items.map(String)));
