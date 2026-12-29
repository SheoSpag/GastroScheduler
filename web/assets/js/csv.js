// Files made in the browser with what is on screen. Excel in Spanish expects ";" and the byte order mark.
import { h } from "./dom.js";

/** Text that starts like a formula is written as text, so that a spreadsheet never runs it. */
const safe = (value) => (typeof value === "string" && /^[=+\-@\t\r]/.test(value) ? `'${value}` : value);
const field = (value) => {
  const text = typeof value === "number" ? String(Math.round(value * 100) / 100).replace(".", ",") : String(safe(value) ?? "");
  return /[";\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
};

export const toCsv = (rows) => `\uFEFF${rows.map((row) => row.map(field).join(";")).join("\r\n")}\r\n`;

export function download(name, text, type = "text/csv;charset=utf-8") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = h("a", { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
