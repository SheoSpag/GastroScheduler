// The only way this app builds DOM: text always goes through text nodes, never through HTML parsing.
const PROPERTIES = new Set(["value", "checked", "disabled", "selected", "hidden", "readOnly", "indeterminate", "htmlFor", "tabIndex"]);

function append(parent, children) {
  for (const child of children) {
    if (child === null || child === undefined || child === false || child === true) continue;
    if (Array.isArray(child)) append(parent, child);
    else parent.append(child instanceof Node ? child : String(child));
  }
}

export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value === null || value === undefined) continue;
    if (key === "class") el.className = Array.isArray(value) ? value.filter(Boolean).join(" ") : value;
    else if (key === "on") for (const [type, handler] of Object.entries(value)) el.addEventListener(type, handler);
    else if (key === "data") Object.assign(el.dataset, value);
    else if (key === "vars") setVars(el, value);
    else if (PROPERTIES.has(key)) el[key] = value;
    else if (key.startsWith("aria-")) el.setAttribute(key, String(value));
    else if (value === true) el.setAttribute(key, "");
    else if (value !== false) el.setAttribute(key, String(value));
  }
  append(el, children);
  return el;
}

/** Custom properties through CSSOM, which the CSP allows (style attributes are not). */
export function setVars(el, vars) {
  for (const [name, value] of Object.entries(vars)) el.style.setProperty(`--${name}`, String(value));
}

export function replace(el, ...children) {
  el.replaceChildren();
  append(el, children);
  return el;
}

let counter = 0;
export const uid = (prefix = "id") => `${prefix}-${++counter}`;
