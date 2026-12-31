// Files made in the browser with what is on screen. Excel expects the byte order mark.
import { h } from "./dom.js";
import { language } from "./i18n.js";

/** Excel reads a file with the marks of the country: a comma between cells only where decimals have a point. */
const [CELL, DECIMAL] = language() === "en" ? [",", "."] : [";", ","];

/**
 * Text that a spreadsheet could take for a formula is written as text. It also looks after every separator: a
 * program that splits by another one, or ignores the quotes, would start a cell there.
 */
const safe = (value) => (typeof value === "string" ? value.replace(/(^|[;,\t\r\n])(\s*)(?=[=+\-@＝＋－＠])/g, "$1$2'") : value);
const field = (value) => {
  const text = typeof value === "number" ? String(Math.round(value * 100) / 100).replace(".", DECIMAL) : String(safe(value) ?? "");
  return /[";,\t\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
};

export const toCsv = (rows) => `\uFEFF${rows.map((row) => row.map(field).join(CELL)).join("\r\n")}\r\n`;

export function download(name, text, type = "text/csv;charset=utf-8") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = h("a", { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
